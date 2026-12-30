"""Phase 1 tables. Later phases add theirs through new Alembic migrations."""
import uuid
from datetime import datetime, timezone
from enum import StrEnum
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import JSON, CheckConstraint, DateTime, Double, ForeignKey, Index, String, Text, UniqueConstraint, create_engine, event
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, relationship

from . import config


class ProjectStatus(StrEnum):
    IDEA = "IDEA"
    RESEARCHING = "RESEARCHING"
    FEASIBILITY_REVIEW = "FEASIBILITY_REVIEW"
    PLANNING = "PLANNING"
    DESIGNING = "DESIGNING"
    IMPLEMENTING = "IMPLEMENTING"
    SIMULATING = "SIMULATING"
    TESTING = "TESTING"
    AWAITING_APPROVAL = "AWAITING_APPROVAL"
    REVISING = "REVISING"
    COMPLETED = "COMPLETED"
    BLOCKED = "BLOCKED"
    ARCHIVED = "ARCHIVED"


class ProviderKind(StrEnum):
    ANTHROPIC = "anthropic"
    OPENAI = "openai"
    OLLAMA = "ollama"
    COMPATIBLE = "openai_compatible"


class TaskStatus(StrEnum):
    PENDING = "pending"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    BLOCKED = "blocked"
    CANCELLED = "cancelled"


def new_id() -> str:
    return uuid.uuid4().hex


def now() -> datetime:
    return datetime.now(timezone.utc)


def _in(column: str, enum: type[StrEnum]) -> str:
    return f"{column} IN ({', '.join(repr(str(v)) for v in enum)})"


class Base(DeclarativeBase):
    pass


class Project(Base):
    __tablename__ = "projects"
    __table_args__ = (CheckConstraint(_in("status", ProjectStatus), name="ck_projects_status"),)
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    slug: Mapped[str] = mapped_column(String(80), unique=True)
    name: Mapped[str] = mapped_column(String(120))
    description: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(24), default=ProjectStatus.IDEA, index=True)
    disciplines: Mapped[list] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)


class AIProvider(Base):
    __tablename__ = "ai_providers"
    __table_args__ = (CheckConstraint(_in("kind", ProviderKind), name="ck_ai_providers_kind"),)
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    name: Mapped[str] = mapped_column(String(80), unique=True)
    kind: Mapped[str] = mapped_column(String(24))
    base_url: Mapped[str] = mapped_column(String(300))
    # May Dagsmith pick another model of this provider when the chosen one fails? NULL: only if the provider runs on this computer.
    auto_pick: Mapped[bool | None]


class AIModel(Base):
    """One model of one provider: what the provider says about it, and how it did when it was really asked."""
    __tablename__ = "ai_models"
    provider_id: Mapped[str] = mapped_column(ForeignKey("ai_providers.id", ondelete="CASCADE"), primary_key=True)
    model: Mapped[str] = mapped_column(String(160), primary_key=True)
    name: Mapped[str] = mapped_column(String(200), default="")
    context: Mapped[int | None]  # tokens. NULL: the provider does not say
    abilities: Mapped[dict] = mapped_column(JSON, default=dict)  # only what the provider states, such as {"tools": true, "input": ["text"]}
    listed: Mapped[bool] = mapped_column(default=True)  # False: gone from the provider's newest list, or marked unavailable in it
    checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_ok: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_fail: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    fail_kind: Mapped[str] = mapped_column(String(20), default="")  # of the newest failure. Empty after a good answer
    error: Mapped[str] = mapped_column(Text, default="")
    fails: Mapped[int] = mapped_column(default=0)  # in a row
    rest_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ComponentReview(Base):
    """Your word on one component record, exactly as it was. A changed record needs a new review. Rows are only ever added."""
    __tablename__ = "component_reviews"
    id: Mapped[int] = mapped_column(primary_key=True)
    component_id: Mapped[str] = mapped_column(String(80), index=True)
    record_sha256: Mapped[str] = mapped_column(String(64))
    approved: Mapped[bool]
    reason: Mapped[str] = mapped_column(Text, default="")
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class ModelConfiguration(Base):
    """Which model serves a role. The role "default" is also the fallback for every other role."""
    __tablename__ = "model_configurations"
    role: Mapped[str] = mapped_column(String(60), primary_key=True)
    provider_id: Mapped[str] = mapped_column(ForeignKey("ai_providers.id", ondelete="RESTRICT"), index=True)
    model: Mapped[str] = mapped_column(String(160))
    timeout_s: Mapped[int] = mapped_column(default=300)  # a first load of a local model can take minutes
    max_retries: Mapped[int] = mapped_column(default=2)
    # USD per million tokens, typed in by the user. NULL means unknown, never guessed.
    price_in: Mapped[float | None]
    price_out: Mapped[float | None]
    provider: Mapped[AIProvider] = relationship()


class AICall(Base):
    __tablename__ = "ai_calls"
    id: Mapped[int] = mapped_column(primary_key=True)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, index=True)
    role: Mapped[str] = mapped_column(String(60))
    provider: Mapped[str] = mapped_column(String(80))
    model: Mapped[str] = mapped_column(String(160))
    ok: Mapped[bool]
    tokens_in: Mapped[int] = mapped_column(default=0)
    tokens_out: Mapped[int] = mapped_column(default=0)
    cost_usd: Mapped[float | None]
    latency_ms: Mapped[int]
    error: Mapped[str | None] = mapped_column(Text)
    task_id: Mapped[str | None] = mapped_column(ForeignKey("engineering_tasks.id", name="fk_ai_calls_task"), index=True)


class EngineeringTask(Base):
    """One unit of agent work. Each new plan of a project starts a new round; old rounds stay as history."""
    __tablename__ = "engineering_tasks"
    __table_args__ = (CheckConstraint(_in("status", TaskStatus), name="ck_engineering_tasks_status"),
                      UniqueConstraint("project_id", "round", "key", name="uq_engineering_tasks_key"))
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"))
    round: Mapped[int]
    position: Mapped[int]
    key: Mapped[str] = mapped_column(String(60))
    agent: Mapped[str] = mapped_column(String(60))
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text, default="")
    acceptance: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(16), default=TaskStatus.PENDING, index=True)
    attempts: Mapped[int] = mapped_column(default=0)
    note: Mapped[str] = mapped_column(Text, default="")
    failure: Mapped[dict | None] = mapped_column(JSON)  # why it failed, sorted by recovery.py
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class TaskDependency(Base):
    __tablename__ = "task_dependencies"
    task_id: Mapped[str] = mapped_column(ForeignKey("engineering_tasks.id"), primary_key=True)
    needs_id: Mapped[str] = mapped_column(ForeignKey("engineering_tasks.id"), primary_key=True, index=True)


class Artifact(Base):
    """Versions are only ever added. No agent can overwrite another agent's work."""
    __tablename__ = "artifacts"
    __table_args__ = (UniqueConstraint("project_id", "type", "version", name="uq_artifacts_version"),)
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"))
    task_id: Mapped[str] = mapped_column(ForeignKey("engineering_tasks.id"))
    type: Mapped[str] = mapped_column(String(60))
    version: Mapped[int]
    author: Mapped[str] = mapped_column(String(60))
    model: Mapped[str] = mapped_column(String(260))
    state: Mapped[str] = mapped_column(String(32), default="proposed")
    content: Mapped[dict] = mapped_column(JSON)
    made_with: Mapped[dict | None] = mapped_column(JSON(none_as_null=True))  # versions of the inputs and tools. Empty for results from before this was recorded
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class BenchResult(Base):
    """What you saw at the bench. Only ever added, so an earlier failure stays on record."""
    __tablename__ = "bench_results"
    __table_args__ = (CheckConstraint("result IN ('passed', 'failed')", name="ck_bench_results_result"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    artifact_id: Mapped[str] = mapped_column(ForeignKey("artifacts.id"), index=True)
    item: Mapped[int]
    result: Mapped[str] = mapped_column(String(8))
    value: Mapped[float | None] = mapped_column(Double)  # what you measured, if it was a number
    unit: Mapped[str] = mapped_column(String(12), default="", server_default="")
    note: Mapped[str] = mapped_column(Text, default="")
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class Decision(Base):
    """Your yes or no to exactly one version of a document. Never changed afterwards."""
    __tablename__ = "decisions"
    artifact_id: Mapped[str] = mapped_column(ForeignKey("artifacts.id"), primary_key=True)
    approved: Mapped[bool]
    reason: Mapped[str] = mapped_column(Text, default="")
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class AuditLog(Base):
    __tablename__ = "audit_logs"
    __table_args__ = (Index("ix_audit_logs_project_at", "project_id", "at"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, index=True)
    project_id: Mapped[str | None] = mapped_column(ForeignKey("projects.id"))
    action: Mapped[str] = mapped_column(String(80))
    safety_class: Mapped[str] = mapped_column(String(24))
    outcome: Mapped[str] = mapped_column(String(16))
    detail: Mapped[str] = mapped_column(Text, default="")


class ToolCheck(Base):
    """One run of a tool's self-test. Rows are only ever added."""
    __tablename__ = "tool_checks"
    id: Mapped[int] = mapped_column(primary_key=True)
    tool: Mapped[str] = mapped_column(String(40), index=True)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    ok: Mapped[bool]
    version: Mapped[str] = mapped_column(String(60))
    what: Mapped[str] = mapped_column(Text)
    detail: Mapped[str] = mapped_column(Text)


class ElectronicsRun(Base):
    """One circuit simulation, also when it was refused or failed. Rows are only ever added."""
    # shortcut: every run is kept, add a clean-up when the database gets large (a run takes up to about 300 kB)
    __tablename__ = "electronics_runs"
    __table_args__ = (CheckConstraint("status IN ('ran', 'failed', 'refused', 'timed_out')", name="ck_electronics_runs_status"),)
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    project_id: Mapped[str | None] = mapped_column(ForeignKey("projects.id"), index=True)
    name: Mapped[str] = mapped_column(String(120))
    example: Mapped[str | None] = mapped_column(String(40))
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, index=True)
    simulator: Mapped[str] = mapped_column(String(40))
    version: Mapped[str] = mapped_column(String(80))
    status: Mapped[str] = mapped_column(String(16))
    detail: Mapped[str] = mapped_column(Text)
    analysis: Mapped[dict] = mapped_column(JSON)
    netlist: Mapped[str] = mapped_column(Text)
    netlist_sha256: Mapped[str] = mapped_column(String(64))
    measurements: Mapped[list] = mapped_column(JSON)
    waveforms: Mapped[dict | None] = mapped_column(JSON(none_as_null=True))
    family: Mapped[dict | None] = mapped_column(JSON(none_as_null=True))
    warnings: Mapped[list] = mapped_column(JSON)
    assumptions: Mapped[list] = mapped_column(JSON)
    log: Mapped[str] = mapped_column(Text)
    seconds: Mapped[float]


class CodeProgram(Base):
    """Program text from a model or from you. It is data: only the sandbox may run it. A change is a new row with a parent."""
    __tablename__ = "code_programs"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    project_id: Mapped[str | None] = mapped_column(ForeignKey("projects.id"), index=True)
    parent_id: Mapped[str | None] = mapped_column(ForeignKey("code_programs.id"))
    name: Mapped[str] = mapped_column(String(120))
    request: Mapped[str] = mapped_column(Text)
    author: Mapped[str] = mapped_column(String(200))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, index=True)
    files: Mapped[dict] = mapped_column(JSON)  # name -> text
    sha256: Mapped[str] = mapped_column(String(64))
    notes: Mapped[list] = mapped_column(JSON)


class SandboxRun(Base):
    """One run in a locked container, also when it was refused. Rows are only ever added."""
    __tablename__ = "sandbox_runs"
    __table_args__ = (CheckConstraint("status IN ('ran', 'failed', 'timed_out', 'out_of_memory', 'refused')", name="ck_sandbox_runs_status"),)
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    program_id: Mapped[str] = mapped_column(ForeignKey("code_programs.id"), index=True)
    project_id: Mapped[str | None] = mapped_column(ForeignKey("projects.id"), index=True)
    author: Mapped[str] = mapped_column(String(200))  # who wrote the code
    what: Mapped[str] = mapped_column(String(16))  # program or tests
    files: Mapped[dict] = mapped_column(JSON)  # name -> SHA-256
    image: Mapped[str] = mapped_column(String(200))
    limits: Mapped[dict] = mapped_column(JSON)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, index=True)
    seconds: Mapped[float]
    status: Mapped[str] = mapped_column(String(16))
    exit_code: Mapped[int | None]
    detail: Mapped[str] = mapped_column(Text)
    output: Mapped[str] = mapped_column(Text)


class MicrofactoryRun(Base):
    """One run of the Microfactory's digital twin, or one round of all its fault scenarios. Rows are only ever added."""
    # shortcut: every run is kept with its trace, add a clean-up when the database gets large (90 seconds take up to about 500 kB)
    __tablename__ = "microfactory_runs"
    __table_args__ = (CheckConstraint("kind IN ('run', 'check')", name="ck_microfactory_runs_kind"),)
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    project_id: Mapped[str | None] = mapped_column(ForeignKey("projects.id"), index=True)
    kind: Mapped[str] = mapped_column(String(8))
    name: Mapped[str] = mapped_column(String(120))
    scenario: Mapped[str | None] = mapped_column(String(10))
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, index=True)
    took: Mapped[float]
    summary: Mapped[dict] = mapped_column(JSON)
    result: Mapped[dict] = mapped_column(JSON)


class Setting(Base):
    __tablename__ = "settings"
    key: Mapped[str] = mapped_column(String(60), primary_key=True)
    value: Mapped[str] = mapped_column(Text)


def make_engine(url: str = config.DATABASE_URL):
    engine = create_engine(url)
    if engine.dialect.name == "sqlite":
        @event.listens_for(engine, "connect")
        def _pragmas(conn, _):  # SQLite ignores foreign keys unless asked
            conn.execute("PRAGMA foreign_keys=ON")
            conn.execute("PRAGMA busy_timeout=5000")
    return engine


engine = make_engine()


def migrate(target=None) -> None:
    config.DATA.mkdir(parents=True, exist_ok=True)
    cfg = Config()
    cfg.set_main_option("script_location", str(Path(__file__).parent / "migrations").replace("%", "%%"))
    with (target or engine).begin() as conn:
        cfg.attributes["connection"] = conn
        command.upgrade(cfg, "head")


def session():
    with Session(engine) as s:
        yield s
