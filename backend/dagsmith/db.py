"""Phase 1 tables. Later phases add theirs through new Alembic migrations."""
import sqlite3
import uuid
from contextlib import closing
from datetime import datetime, timezone
from enum import StrEnum
from pathlib import Path

from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import JSON, CheckConstraint, DateTime, Double, ForeignKey, Index, String, Text, UniqueConstraint, create_engine, event
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, relationship

from . import config
from .sdlc_domain import (AdrStatus, ChangeStatus, GateOutcome, LifecycleType, LinkType, MilestoneStatus, Priority, RecordStatus,
                          ReleaseChannel, RequirementKind, RequirementStatus, RequirementVersionStatus, RiskLevel, RiskStatus,
                          SoftwareProjectType, StageCode, StageStatus, TestState, TransitionKind, TriggerType, VerificationMethod,
                          Workstream)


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
    __table_args__ = (CheckConstraint(_in("status", ProjectStatus), name="ck_projects_status"),
                      CheckConstraint(_in("lifecycle_type", LifecycleType), name="ck_projects_lifecycle_type"),
                      CheckConstraint("project_type IS NULL OR " + _in("project_type", SoftwareProjectType),
                                      name="ck_projects_project_type"))
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    slug: Mapped[str] = mapped_column(String(80), unique=True)
    name: Mapped[str] = mapped_column(String(120))
    description: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(24), default=ProjectStatus.IDEA, index=True)
    disciplines: Mapped[list] = mapped_column(JSON, default=list)
    lifecycle_type: Mapped[str] = mapped_column(String(16), default=LifecycleType.ENGINEERING, server_default="engineering")
    project_type: Mapped[str | None] = mapped_column(String(32))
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
    __table_args__ = (CheckConstraint("kind IN ('technical', 'interface', 'verification', 'release')",
                                      name="ck_task_dependencies_kind"),)
    task_id: Mapped[str] = mapped_column(ForeignKey("engineering_tasks.id"), primary_key=True)
    needs_id: Mapped[str] = mapped_column(ForeignKey("engineering_tasks.id"), primary_key=True, index=True)
    kind: Mapped[str] = mapped_column(String(16), default="technical", server_default="technical")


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


class StageVisit(Base):
    """One entry into a software lifecycle stage. Earlier visits stay as history."""
    __tablename__ = "stage_visits"
    __table_args__ = (
        CheckConstraint(_in("stage_code", StageCode), name="ck_stage_visits_stage_code"),
        CheckConstraint(_in("workstream", Workstream), name="ck_stage_visits_workstream"),
        CheckConstraint(_in("status", StageStatus), name="ck_stage_visits_status"),
        UniqueConstraint("project_id", "stage_code", "workstream", "visit_no", name="uq_stage_visits_no"),
        Index("ix_stage_visits_project_stage", "project_id", "stage_code"),
        Index("ix_stage_visits_project_workstream", "project_id", "workstream"),
    )
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"))
    stage_code: Mapped[str] = mapped_column(String(20))
    workstream: Mapped[str] = mapped_column(String(16))
    visit_no: Mapped[int]
    status: Mapped[str] = mapped_column(String(16), default=StageStatus.PLANNED)
    entered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    exited_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    entered_via_transition_id: Mapped[str | None] = mapped_column(String(32))


class StageTransition(Base):
    """Append-only stage movement. Rollback transitions wait for the deployment subsystem."""
    __tablename__ = "stage_transitions"
    __table_args__ = (
        CheckConstraint(_in("kind", TransitionKind), name="ck_stage_transitions_kind"),
        CheckConstraint(_in("trigger_type", TriggerType), name="ck_stage_transitions_trigger_type"),
        Index("ix_stage_transitions_project", "project_id"),
    )
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"))
    from_visit_id: Mapped[str | None] = mapped_column(ForeignKey("stage_visits.id"))
    to_visit_id: Mapped[str | None] = mapped_column(ForeignKey("stage_visits.id"))
    kind: Mapped[str] = mapped_column(String(16))
    trigger_type: Mapped[str] = mapped_column(String(16), default=TriggerType.HUMAN)
    reason: Mapped[str] = mapped_column(Text, default="")
    created_by: Mapped[str] = mapped_column(String(80), default="local user")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class StageGateResult(Base):
    """A gate evaluation snapshot. Rows are only ever appended."""
    __tablename__ = "stage_gate_results"
    __table_args__ = (
        CheckConstraint(_in("outcome", GateOutcome), name="ck_stage_gate_results_outcome"),
        Index("ix_stage_gate_results_visit", "visit_id"),
    )
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    visit_id: Mapped[str] = mapped_column(ForeignKey("stage_visits.id"))
    gate_code: Mapped[str] = mapped_column(String(60))
    outcome: Mapped[str] = mapped_column(String(16))
    criteria: Mapped[list] = mapped_column(JSON, default=list)
    inputs: Mapped[dict] = mapped_column(JSON, default=dict)
    evaluator_version: Mapped[str] = mapped_column(String(40))
    reason: Mapped[str] = mapped_column(Text, default="")
    created_by: Mapped[str] = mapped_column(String(80), default="local user")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class ProductBrief(Base):
    """Versioned product scope. A newer version does not erase an earlier baseline."""
    __tablename__ = "product_briefs"
    __table_args__ = (CheckConstraint(_in("status", RecordStatus), name="ck_product_briefs_status"),
                      UniqueConstraint("project_id", "version", name="uq_product_briefs_version"),)
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"))
    version: Mapped[int]
    problem: Mapped[str] = mapped_column(Text, default="")
    target_users: Mapped[str] = mapped_column(Text, default="")
    outcomes: Mapped[list] = mapped_column(JSON, default=list)
    scope: Mapped[str] = mapped_column(Text, default="")
    non_goals: Mapped[str] = mapped_column(Text, default="")
    assumptions: Mapped[list] = mapped_column(JSON, default=list)
    open_questions: Mapped[list] = mapped_column(JSON, default=list)
    success_measures: Mapped[list] = mapped_column(JSON, default=list)
    status: Mapped[str] = mapped_column(String(16), default=RecordStatus.PROPOSED)
    created_by: Mapped[str] = mapped_column(String(80), default="local user")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class Requirement(Base):
    """Stable requirement key. Its wording lives in version rows and history is never rewritten."""
    __tablename__ = "requirements"
    __table_args__ = (CheckConstraint(_in("status", RequirementStatus), name="ck_requirements_status"),
                      UniqueConstraint("project_id", "key", name="uq_requirements_key"),)
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"))
    key: Mapped[str] = mapped_column(String(24))
    current_version: Mapped[int] = mapped_column(default=1)
    status: Mapped[str] = mapped_column(String(16), default=RequirementStatus.PROPOSED)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)


class RequirementVersion(Base):
    __tablename__ = "requirement_versions"
    __table_args__ = (
        CheckConstraint(_in("kind", RequirementKind), name="ck_requirement_versions_kind"),
        CheckConstraint(_in("priority", Priority), name="ck_requirement_versions_priority"),
        CheckConstraint(_in("verification_method", VerificationMethod), name="ck_requirement_versions_method"),
        CheckConstraint(_in("status", RequirementVersionStatus), name="ck_requirement_versions_status"),
        UniqueConstraint("requirement_id", "version", name="uq_requirement_versions_no"),
    )
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    requirement_id: Mapped[str] = mapped_column(ForeignKey("requirements.id"))
    version: Mapped[int]
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text, default="")
    kind: Mapped[str] = mapped_column(String(20), default=RequirementKind.FUNCTIONAL)
    priority: Mapped[str] = mapped_column(String(12), default=Priority.MUST)
    verification_method: Mapped[str] = mapped_column(String(20), default=VerificationMethod.TEST)
    source: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(16), default=RequirementVersionStatus.PROPOSED)
    created_by: Mapped[str] = mapped_column(String(80), default="local user")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class AcceptanceCriterion(Base):
    __tablename__ = "acceptance_criteria"
    __table_args__ = (
        CheckConstraint("status IN ('proposed', 'approved')", name="ck_acceptance_criteria_status"),
        CheckConstraint(_in("verification_method", VerificationMethod), name="ck_acceptance_criteria_method"),
        Index("ix_acceptance_criteria_version", "requirement_version_id"),
    )
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    requirement_version_id: Mapped[str] = mapped_column(ForeignKey("requirement_versions.id"))
    text: Mapped[str] = mapped_column(Text)
    verification_method: Mapped[str] = mapped_column(String(20), default=VerificationMethod.TEST)
    status: Mapped[str] = mapped_column(String(16), default=RecordStatus.PROPOSED)
    created_by: Mapped[str] = mapped_column(String(80), default="local user")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class UserStory(Base):
    __tablename__ = "user_stories"
    __table_args__ = (CheckConstraint(_in("status", RecordStatus), name="ck_user_stories_status"),
                      UniqueConstraint("project_id", "key", name="uq_user_stories_key"),)
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"))
    key: Mapped[str] = mapped_column(String(24))
    current_version: Mapped[int] = mapped_column(default=1)
    status: Mapped[str] = mapped_column(String(16), default=RecordStatus.PROPOSED)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)


class UserStoryVersion(Base):
    __tablename__ = "user_story_versions"
    __table_args__ = (
        CheckConstraint(_in("priority", Priority), name="ck_user_story_versions_priority"),
        CheckConstraint(_in("status", RecordStatus), name="ck_user_story_versions_status"),
        UniqueConstraint("story_id", "version", name="uq_user_story_versions_no"),
    )
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    story_id: Mapped[str] = mapped_column(ForeignKey("user_stories.id"))
    version: Mapped[int]
    title: Mapped[str] = mapped_column(String(200))
    persona: Mapped[str] = mapped_column(String(120))
    action: Mapped[str] = mapped_column(Text, default="")
    benefit: Mapped[str] = mapped_column(Text, default="")
    priority: Mapped[str] = mapped_column(String(12), default=Priority.SHOULD)
    status: Mapped[str] = mapped_column(String(16), default=RecordStatus.PROPOSED)
    created_by: Mapped[str] = mapped_column(String(80), default="local user")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class Risk(Base):
    __tablename__ = "risks"
    __table_args__ = (
        CheckConstraint(_in("likelihood", RiskLevel), name="ck_risks_likelihood"),
        CheckConstraint(_in("impact", RiskLevel), name="ck_risks_impact"),
        CheckConstraint(_in("status", RiskStatus), name="ck_risks_status"),
        UniqueConstraint("project_id", "key", name="uq_risks_key"),
    )
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"))
    key: Mapped[str] = mapped_column(String(24))
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text, default="")
    likelihood: Mapped[str] = mapped_column(String(10), default=RiskLevel.MEDIUM)
    impact: Mapped[str] = mapped_column(String(10), default=RiskLevel.MEDIUM)
    mitigation: Mapped[str] = mapped_column(Text, default="")
    owner_role: Mapped[str] = mapped_column(String(80), default="")
    status: Mapped[str] = mapped_column(String(16), default=RiskStatus.OPEN)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)


class ArchitectureDecision(Base):
    __tablename__ = "architecture_decisions"
    __table_args__ = (
        CheckConstraint(_in("status", AdrStatus), name="ck_architecture_decisions_status"),
        UniqueConstraint("project_id", "key", "version", name="uq_architecture_decisions_version"),
    )
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"))
    key: Mapped[str] = mapped_column(String(24))
    version: Mapped[int]
    title: Mapped[str] = mapped_column(String(200))
    context: Mapped[str] = mapped_column(Text, default="")
    decision: Mapped[str] = mapped_column(Text, default="")
    consequences: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(16), default=AdrStatus.PROPOSED)
    decided_by: Mapped[str | None] = mapped_column(String(80))
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_by: Mapped[str] = mapped_column(String(80), default="local user")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class Milestone(Base):
    __tablename__ = "milestones"
    __table_args__ = (
        CheckConstraint(_in("status", MilestoneStatus), name="ck_milestones_status"),
        CheckConstraint("stage_code IS NULL OR " + _in("stage_code", StageCode), name="ck_milestones_stage_code"),
        Index("ix_milestones_project", "project_id"),
    )
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"))
    stage_code: Mapped[str | None] = mapped_column(String(20))
    name: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(16), default=MilestoneStatus.PLANNED)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)


class TraceLink(Base):
    """Append-only trace link. Retiring keeps the row visible for history."""
    __tablename__ = "trace_links"
    __table_args__ = (
        CheckConstraint(_in("link_type", LinkType), name="ck_trace_links_link_type"),
        Index("ix_trace_links_project", "project_id"),
    )
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"))
    from_type: Mapped[str] = mapped_column(String(32))
    from_id: Mapped[str] = mapped_column(String(48))
    from_version: Mapped[int | None]
    to_type: Mapped[str] = mapped_column(String(32))
    to_id: Mapped[str] = mapped_column(String(48))
    to_version: Mapped[int | None]
    link_type: Mapped[str] = mapped_column(String(24))
    creator: Mapped[str] = mapped_column(String(80), default="local user")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    evidence_artifact_id: Mapped[str | None] = mapped_column(ForeignKey("artifacts.id"))
    retired_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    retired_reason: Mapped[str] = mapped_column(Text, default="")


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
    head = ScriptDirectory.from_config(cfg).get_current_head()
    with (target or engine).connect() as conn:
        raw = conn.connection.driver_connection
        tables = {n for n, in raw.execute("SELECT name FROM sqlite_master")}
        now_at = raw.execute("SELECT version_num FROM alembic_version").fetchone() if "alembic_version" in tables else None
        if now_at == (head,):
            return
        if now_at and target is None:
            _keep_copy(raw, now_at[0])
        # Rebuilding a table drops the old one, which SQLite refuses while rows point to it. The switch does nothing inside a transaction.
        raw.execute("PRAGMA foreign_keys=OFF")
        try:
            conn.begin()  # Alembic commits by itself unless it sees an open transaction
            raw.execute("BEGIN IMMEDIATE")  # sqlite3 opens no transaction for CREATE or ALTER, so a failed step would stay half done
            # On 30 December 2026 step 0011 failed that way: the changes of 0010 stayed, marked as 0009, and no start worked again.
            if now_at == ("0009",) and {"ai_models", "component_reviews", "ix_component_reviews_component_id"} <= tables:
                raw.execute("UPDATE alembic_version SET version_num = '0010'")
            raw.execute("DROP TABLE IF EXISTS _alembic_tmp_projects")  # the half copy that the same fault left when it began at 0010
            cfg.attributes["connection"] = conn
            command.upgrade(cfg, "head")
            if broken := raw.execute("PRAGMA foreign_key_check").fetchone():
                raise RuntimeError(f"The update would leave a row in {broken[0]} that points to nothing, so nothing was changed")
            conn.commit()
        except BaseException:
            conn.rollback()
            raise
        finally:
            raw.execute("PRAGMA foreign_keys=ON")


def _keep_copy(raw: sqlite3.Connection, version: str) -> None:
    """The database as it was, before an update changes its tables."""
    folder = config.HOME / "backups"
    folder.mkdir(parents=True, exist_ok=True)
    file = folder / f"before-update-from-{version}-{now():%Y%m%d-%H%M%S-%f}.db"
    with closing(sqlite3.connect(file)) as copy:
        raw.backup(copy)


def session():
    with Session(engine) as s:
        yield s


class Repository(Base):
    """A Git work tree of yours that a project may read. Dagsmith only ever adds or removes its own dagsmith/ branches in it."""
    __tablename__ = "repositories"
    __table_args__ = (UniqueConstraint("project_id", "path", name="uq_repositories_path"),)
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"))
    name: Mapped[str] = mapped_column(String(200))
    path: Mapped[str] = mapped_column(Text)
    created_by: Mapped[str] = mapped_column(String(80))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class ChangeProposal(Base):
    """One commit on its own branch, made in Dagsmith's own clone. Base, commit, files and diff never change; the status does."""
    __tablename__ = "change_proposals"
    __table_args__ = (
        CheckConstraint(_in("status", ChangeStatus), name="ck_change_proposals_status"),
        UniqueConstraint("repository_id", "branch", name="uq_change_proposals_branch"),
        Index("ix_change_proposals_project", "project_id"),
    )
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"))
    repository_id: Mapped[str] = mapped_column(ForeignKey("repositories.id"))
    title: Mapped[str] = mapped_column(String(200))
    author: Mapped[str] = mapped_column(String(200))
    requirements: Mapped[list] = mapped_column(JSON)  # id, key and version when the change was made
    files: Mapped[list] = mapped_column(JSON)  # path, action and SHA-256
    base_sha: Mapped[str] = mapped_column(String(40))
    commit_sha: Mapped[str] = mapped_column(String(40))
    branch: Mapped[str] = mapped_column(String(80))
    diff: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(16), default=ChangeStatus.PROPOSED)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    decided_by: Mapped[str | None] = mapped_column(String(80))
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    decision_reason: Mapped[str] = mapped_column(Text, default="")
    decided_on_run: Mapped[str | None] = mapped_column(String(32))  # the newest test run at that moment
    accepted_untested: Mapped[bool] = mapped_column(default=False)
    applied_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    withdrawn_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))  # also when an applied change was taken back


class TestRun(Base):
    """The tests of one exact commit in the sandbox, also when they could not run. Rows are only ever added."""
    __tablename__ = "test_runs"
    __table_args__ = (
        CheckConstraint(_in("state", TestState), name="ck_test_runs_state"),
        Index("ix_test_runs_project", "project_id"),
        Index("ix_test_runs_commit", "repository_id", "commit_sha"),
    )
    __test__ = False  # not a test class for pytest
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"))
    repository_id: Mapped[str] = mapped_column(ForeignKey("repositories.id"))
    change_id: Mapped[str | None] = mapped_column(ForeignKey("change_proposals.id"))
    commit_sha: Mapped[str] = mapped_column(String(40))
    tree_sha256: Mapped[str] = mapped_column(String(64))  # of the exported files. Empty when they could not be exported
    command: Mapped[list] = mapped_column(JSON)
    image: Mapped[str] = mapped_column(String(200))
    limits: Mapped[dict] = mapped_column(JSON)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    seconds: Mapped[float]
    exit_code: Mapped[int | None]
    timed_out: Mapped[bool]
    state: Mapped[str] = mapped_column(String(16))
    detail: Mapped[str] = mapped_column(Text)
    output: Mapped[str] = mapped_column(Text)
    tests: Mapped[list] = mapped_column(JSON)  # name, state, seconds and detail


class TraceLinkTest(Base):
    """Which test of a run a trace link means."""
    __tablename__ = "trace_link_tests"
    link_id: Mapped[str] = mapped_column(ForeignKey("trace_links.id"), primary_key=True)
    test_name: Mapped[str] = mapped_column(Text)


class Inspection(Base):
    """What a person saw when checking one requirement version on one commit. Rows are only ever added."""
    __tablename__ = "inspections"
    __table_args__ = (Index("ix_inspections_requirement", "requirement_id"),)
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"))
    requirement_id: Mapped[str] = mapped_column(ForeignKey("requirements.id"))
    requirement_version: Mapped[int]
    commit_sha: Mapped[str] = mapped_column(String(40))
    inspector: Mapped[str] = mapped_column(String(80))
    passed: Mapped[bool]
    note: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class RiskDecision(Base):
    """Why a high risk was accepted, closed or lowered. Rows are only ever added."""
    __tablename__ = "risk_decisions"
    __table_args__ = (Index("ix_risk_decisions_risk", "risk_id"),)
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    risk_id: Mapped[str] = mapped_column(ForeignKey("risks.id"))
    status: Mapped[str] = mapped_column(String(16))
    impact: Mapped[str] = mapped_column(String(16))
    reason: Mapped[str] = mapped_column(Text)
    decided_by: Mapped[str] = mapped_column(String(80))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class Release(Base):
    """A local source package of one tested commit. Nothing is uploaded. Rows are only ever added."""
    __tablename__ = "releases"
    __table_args__ = (
        CheckConstraint(_in("channel", ReleaseChannel), name="ck_releases_channel"),
        UniqueConstraint("project_id", "version", name="uq_releases_version"),
    )
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"))
    change_id: Mapped[str] = mapped_column(ForeignKey("change_proposals.id"))
    test_run_id: Mapped[str] = mapped_column(ForeignKey("test_runs.id"))
    commit_sha: Mapped[str] = mapped_column(String(40))
    version: Mapped[str] = mapped_column(String(80))
    channel: Mapped[str] = mapped_column(String(16))
    notes: Mapped[str] = mapped_column(Text)
    files: Mapped[dict] = mapped_column(JSON)  # name -> SHA-256
    manifest: Mapped[dict] = mapped_column(JSON)
    created_by: Mapped[str] = mapped_column(String(80))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
