"""HTTP API and static frontend. Listens on this computer only."""
import logging
import re
import secrets
import threading
import time
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import APIRouter, Depends, FastAPI, Header, HTTPException, Query
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import AfterValidator, BaseModel, ConfigDict, Field, SecretStr, StringConstraints, model_validator
from sqlalchemy import func, or_, select, text
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.orm import Session
from starlette.middleware.trustedhost import TrustedHostMiddleware

from . import academic, assistant, backup, camera, capabilities, code_lab, components, config, core, eda_registry, electronics, hardware, knowledge, maturity, microfactory, model_health, parts, pcb, portfolio, projects, providers, registry, reference, repositories, research_notes, sdlc, sdlc_domain, studio, toolcheck, voice
from .db import (AICall, AIProvider, Artifact, AuditLog, Decision, EngineeringTask, ModelConfiguration, Project, ProjectStatus, ProviderKind,
                 Setting, TaskDependency, migrate, session)
from .safety import SafetyClass, audit, without_key

log = logging.getLogger("dagsmith.api")
DB = Annotated[Session, Depends(session)]
_CONFIG_LOCK = threading.RLock()  # serialize first writes and reads of settings and model roles
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
Url = Annotated[str, StringConstraints(strip_whitespace=True, max_length=300), AfterValidator(providers.check_url)]


NO_TOKEN = "Open Dagsmith with the link printed in its terminal window"
BODY_LIMIT = 1_000_000


def _allowed(authorization: bytes) -> bool:
    return secrets.compare_digest(authorization, f"Bearer {config.api_token()}".encode())


def require_token(authorization: Annotated[str, Header()] = ""):
    if not _allowed(authorization.encode()):
        raise HTTPException(401, NO_TOKEN)


# The page loads only its own files, no other page may show it in a frame, and nothing guesses file types.
HEADERS = {b"content-security-policy": b"default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; font-src 'self' data:; "
                                       b"media-src 'self' data: blob:; object-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'",
           b"x-content-type-options": b"nosniff", b"referrer-policy": b"no-referrer"}
UPLOADS = {"/api/knowledge/documents", "/api/voice/transcribe", "/api/vision/look"}  # files, recordings and pictures: these count their own bytes while they read


class Guard:
    """Refuses a request without the token, or with too large a body, before any of the body is kept in memory. Every answer gets HEADERS."""
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        plain = send

        async def send(message):
            if message["type"] == "http.response.start":
                message = {**message, "headers": [*message.get("headers", []), *HEADERS.items()]}
            await plain(message)

        path = scope.get("path", "")
        if scope["type"] != "http" or not path.startswith("/api/") or path == "/api/health":
            return await self.app(scope, receive, send)
        headers = dict(scope["headers"])
        if not _allowed(headers.get(b"authorization", b"")):
            return await JSONResponse({"detail": NO_TOKEN}, 401)(scope, receive, send)
        if path in UPLOADS:
            return await self.app(scope, receive, send)
        size = 0

        async def limited():
            nonlocal size
            message = await receive()
            size += len(message.get("body", b""))
            if size > BODY_LIMIT:
                raise HTTPException(413, "This request is too large")
            return message

        await self.app(scope, limited, send)


@asynccontextmanager
async def lifespan(_):
    migrate()
    core.recover()
    yield


# No /docs or /redoc: they need no token and load programs from another website.
app = FastAPI(title="Dagsmith Engineering Laboratory", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(Guard)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])
api = APIRouter(prefix="/api", dependencies=[Depends(require_token)])


@app.exception_handler(providers.ProviderError)
def provider_failed(_, e: providers.ProviderError):
    return JSONResponse({"detail": str(e)}, 502)


@app.exception_handler(OperationalError)
def database_failed(_, e: OperationalError):
    log.error("Database error: %s", e.orig)
    return JSONResponse({"detail": "Dagsmith's database is busy or cannot be written. Try again in a moment"}, 503)


@app.exception_handler(IntegrityError)
def collided(_, e: IntegrityError):
    log.error("Database rule: %s", e.orig)
    return JSONResponse({"detail": "Something else changed this at the same moment, so nothing was saved. Try again"}, 409)


@app.exception_handler(OSError)
def file_failed(_, e: OSError):
    log.error("File error: %s", e)
    return JSONResponse({"detail": f"A file could not be read or written, so this was not done: {e.strerror or e}"[:500]}, 500)


# --- health and overview ---

@app.get("/api/health")
def health(db: DB):
    db.execute(text("SELECT 1"))
    return {"status": "ok"}


_caps: tuple[float, list[capabilities.Capability]] = (0, [])


@api.get("/capabilities")
def get_capabilities(refresh: bool = False) -> list[capabilities.Capability]:
    global _caps
    if refresh or not _caps[1] or time.monotonic() - _caps[0] > 600:
        _caps = (time.monotonic(), capabilities.discover())
    return _caps[1]


class EventOut(BaseModel):
    id: int
    at: str
    action: str
    safety_class: str
    outcome: str
    detail: str
    project_id: str | None


def iso(value) -> str:  # SQLite drops the zone; every stored time is UTC
    return value.isoformat().removesuffix("+00:00") + "Z"


@api.get("/events")
def events(db: DB, project_id: str | None = None, limit: Annotated[int, Query(ge=1, le=200)] = 30, safety: bool = False) -> list[EventOut]:
    query = select(AuditLog).order_by(AuditLog.id.desc()).limit(limit)
    if project_id:
        query = query.where(AuditLog.project_id == project_id)
    if safety:  # approvals and physical work only, however old
        query = query.where(or_(AuditLog.action.startswith("hardware."), AuditLog.action.startswith("approval.")), AuditLog.action != "hardware.list")
    return [EventOut(id=e.id, at=iso(e.at), action=e.action, safety_class=e.safety_class, outcome=e.outcome, detail=e.detail,
                     project_id=e.project_id) for e in db.scalars(query)]


@api.get("/overview")
def overview(db: DB):
    counts = dict(db.execute(select(Project.status, func.count()).group_by(Project.status)).all())
    calls, tin, tout, cost, unpriced = db.execute(select(
        func.count(), func.coalesce(func.sum(AICall.tokens_in), 0), func.coalesce(func.sum(AICall.tokens_out), 0),
        func.sum(AICall.cost_usd), func.count().filter(AICall.ok, AICall.cost_usd.is_(None)))).one()
    default = db.get(ModelConfiguration, "default")
    return {"projects": counts, "system": capabilities.system(),
            "default_model": f"{default.provider.name}: {default.model}" if default else None,
            "ai_usage": {"calls": calls, "tokens_in": tin, "tokens_out": tout, "cost_usd": cost, "calls_without_price": unpriced}}


# --- projects ---

@app.exception_handler(core.Conflict)
def conflict(_, e: core.Conflict):
    return JSONResponse({"detail": str(e)}, 409)


class ProjectIn(BaseModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120), AfterValidator(without_key)]
    description: Annotated[str, AfterValidator(without_key)] = Field("", max_length=20_000)
    disciplines: list[Name] = Field([], max_length=20)
    lifecycle_type: sdlc_domain.LifecycleType = sdlc_domain.LifecycleType.ENGINEERING
    project_type: sdlc_domain.SoftwareProjectType | None = None

    @model_validator(mode="after")
    def project_kind(self):
        if self.lifecycle_type == sdlc_domain.LifecycleType.ENGINEERING and self.project_type is not None:
            raise ValueError("Engineering projects do not take a software project type")
        if self.lifecycle_type != sdlc_domain.LifecycleType.ENGINEERING and self.project_type is None:
            raise ValueError("Software and hybrid projects need a software project type")
        if self.lifecycle_type == sdlc_domain.LifecycleType.HYBRID and not self.disciplines:
            raise ValueError("Hybrid projects need at least one engineering discipline")
        return self


class ProjectPatch(BaseModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120), AfterValidator(without_key)] | None = None
    description: Annotated[str, AfterValidator(without_key)] | None = Field(None, max_length=20_000)
    disciplines: list[Name] | None = Field(None, max_length=20)
    status: ProjectStatus | None = None


class ProjectOut(BaseModel):
    id: str
    name: str
    description: str
    status: ProjectStatus
    disciplines: list[str]
    lifecycle_type: str
    project_type: str | None
    folder: str
    created_at: str
    updated_at: str


def project_out(p: Project) -> ProjectOut:
    return ProjectOut(id=p.id, name=p.name, description=p.description, status=p.status, disciplines=p.disciplines,
                      lifecycle_type=p.lifecycle_type or "engineering", project_type=p.project_type,
                      folder=str(projects.workspace(p)), created_at=iso(p.created_at), updated_at=iso(p.updated_at))


def find_project(project_id: str, db: DB) -> Project:
    if not (p := db.get(Project, project_id)):
        raise HTTPException(404, "Project not found")
    return p


FoundProject = Annotated[Project, Depends(find_project)]


@api.get("/projects")
def list_projects(db: DB, archived: bool = False) -> list[ProjectOut]:
    query = select(Project).order_by(Project.updated_at.desc())
    if not archived:
        query = query.where(Project.status != ProjectStatus.ARCHIVED)
    return [project_out(p) for p in db.scalars(query)]


@api.post("/projects", status_code=201)
def create_project(body: ProjectIn, db: DB) -> ProjectOut:
    return project_out(projects.create(db, body.name, body.description, body.disciplines,
                                       body.lifecycle_type.value, body.project_type.value if body.project_type else None))


@api.get("/projects/{project_id}")
def get_project(p: FoundProject) -> ProjectOut:
    return project_out(p)


@api.patch("/projects/{project_id}")
def patch_project(p: FoundProject, body: ProjectPatch, db: DB) -> ProjectOut:
    if not projects.workspace(p).is_dir():
        raise HTTPException(409, "The project folder is missing. Restore it, then try again")
    changes = body.model_dump(exclude_none=True)
    if changes.get("status") == ProjectStatus.ARCHIVED and any(t.status in core.ACTIVE for t in core.latest_round(db, p.id)):
        raise HTTPException(409, "Dagsmith is working on this project. Stop it before you archive it")
    if changes.get("disciplines") == [] and p.lifecycle_type == "hybrid":
        raise HTTPException(422, "Hybrid projects need at least one engineering discipline")
    for field, value in changes.items():
        setattr(p, field, value)
    db.flush()
    note = projects.save(p, f"Update {', '.join(changes) or 'nothing'}")
    audit(db, "project.update", SafetyClass.FILE_MODIFICATION, "ok", f"{', '.join(changes)}: {note}", p.id)
    db.commit()
    return project_out(p)


# --- Dagsmith Core ---

class AgentOut(BaseModel):
    id: str
    name: str
    discipline: str
    role: str
    ready: bool
    phase: int
    inputs: list[str]  # artifact types it cannot work without
    uses: list[str]  # artifact types it waits for when the plan makes them
    output: str
    gate: bool  # you must approve its result
    tools: list[str]  # ids from /capabilities
    asks_ai: bool
    level: int | None  # index in the levels of /disciplines


class TaskOut(BaseModel):
    id: str
    key: str
    agent: str
    title: str
    description: str
    acceptance: str
    status: str
    attempts: int
    note: str
    failure: dict | None  # why it failed or waits, see recovery.py
    needs: list[str]
    started_at: str | None
    finished_at: str | None


class DecisionOut(BaseModel):
    approved: bool
    reason: str
    at: str


class ArtifactOut(BaseModel):
    id: str
    task_id: str
    type: str
    version: int
    author: str
    model: str
    state: str
    content: dict
    made_with: dict | None  # versions of the inputs and tools
    created_at: str
    needs_decision: bool  # you must say yes before the next specialist starts
    decision: DecisionOut | None


@api.get("/agents")
def agents() -> list[AgentOut]:
    return [AgentOut(id=a.id, name=a.name, discipline=a.discipline, role=a.role, ready=a.run is not None, phase=a.phase, inputs=a.inputs, uses=a.uses, output=a.output,
                     gate=a.gate, tools=maturity.TOOLS.get(a.id, []), asks_ai=a.id not in maturity.FIXED_RULES, level=maturity.level(a.id)) for a in core.AGENTS.values()]


@api.get("/disciplines")
def disciplines():
    return {"levels": maturity.LEVELS, "disciplines": maturity.DISCIPLINES}


@api.get("/registry")
def skills(db: DB):
    """What each agent can do, and the work of every open plan that needs an ability Dagsmith lacks."""
    rows = [(p, t) for p in db.scalars(select(Project).where(Project.status != ProjectStatus.ARCHIVED).order_by(Project.name)) for t in core.latest_round(db, p.id)]
    return {"levels": registry.MATURITY, "machines": registry.MACHINES, "skills": registry.SKILLS,
            "gaps": [{"project_id": p.id, "project": p.name, "task": t.key, "title": t.title, "agent": t.agent, **t.failure["build"]} for p, t in rows if (t.failure or {}).get("kind") == "missing_ability"]}


def task_list(db: Session, project_id: str) -> list[TaskOut]:
    rows = core.latest_round(db, project_id)
    keys = {t.id: t.key for t in rows}
    needs: dict[str, list[str]] = {}
    for d in db.scalars(select(TaskDependency).where(TaskDependency.task_id.in_(keys))):
        needs.setdefault(d.task_id, []).append(keys[d.needs_id])
    return task_outputs(rows, needs)


def task_outputs(rows: list[EngineeringTask], needs: dict[str, list[str]]) -> list[TaskOut]:
    times = ("started_at", "finished_at")
    return [TaskOut(needs=needs.get(t.id, []), **{f: (v := getattr(t, f)) and iso(v) for f in times},
                    **{f: getattr(t, f) for f in TaskOut.model_fields if f not in ("needs", *times)}) for t in rows]


@api.get("/projects/{project_id}/tasks")
def tasks(p: FoundProject, db: DB) -> list[TaskOut]:
    return task_list(db, p.id)


class ResultOut(BaseModel):
    """An artifact without its content, small enough to ask for often."""
    id: str
    task_id: str
    type: str
    version: int
    author: str
    state: str
    created_at: str
    needs_decision: bool


class WorkOut(BaseModel):
    id: str
    name: str
    status: ProjectStatus
    lifecycle_type: str
    project_type: str | None
    disciplines: list[str]
    updated_at: str
    tasks: list[TaskOut]
    results: list[ResultOut]


@api.get("/work")
def work(db: DB) -> list[WorkOut]:
    """The latest plan of every active project: its tasks and results. One request instead of two per project."""
    projects = list(db.scalars(select(Project).where(Project.status != ProjectStatus.ARCHIVED).order_by(Project.updated_at.desc())))
    if not projects:
        return []
    last = (select(EngineeringTask.project_id, func.max(EngineeringTask.round).label("round"))
            .join(Project, Project.id == EngineeringTask.project_id).where(Project.status != ProjectStatus.ARCHIVED)
            .group_by(EngineeringTask.project_id).subquery())
    latest = (select(EngineeringTask).join(last, (EngineeringTask.project_id == last.c.project_id) & (EngineeringTask.round == last.c.round))
              .order_by(EngineeringTask.position))
    rows = list(db.scalars(latest))
    task_ids = latest.with_only_columns(EngineeringTask.id).order_by(None)
    keys = {t.id: t.key for t in rows}
    needs: dict[str, list[str]] = {}
    for d in db.scalars(select(TaskDependency).where(TaskDependency.task_id.in_(task_ids))):
        if d.needs_id in keys:
            needs.setdefault(d.task_id, []).append(keys[d.needs_id])
    by_project: dict[str, list[EngineeringTask]] = {}
    for t in rows:
        by_project.setdefault(t.project_id, []).append(t)
    gates = {t.id for t in rows if core.AGENTS[t.agent].gate}
    owner = {t.id: t.project_id for t in rows}
    results: dict[str, list[ResultOut]] = {}
    made = db.execute(select(Artifact.id, Artifact.task_id, Artifact.type, Artifact.version, Artifact.author, Artifact.state, Artifact.created_at, Decision.artifact_id)
                      .outerjoin(Decision, Decision.artifact_id == Artifact.id).where(Artifact.task_id.in_(task_ids)).order_by(Artifact.created_at.desc()))
    for i, t, kind, v, a, s, at, decided in made:
        results.setdefault(owner[t], []).append(ResultOut(id=i, task_id=t, type=kind, version=v, author=a, state=s,
                                                          created_at=iso(at), needs_decision=t in gates and decided is None))
    return [WorkOut(id=p.id, name=p.name, status=p.status, lifecycle_type=p.lifecycle_type or "engineering",
                    project_type=p.project_type, disciplines=p.disciplines, updated_at=iso(p.updated_at),
                    tasks=task_outputs(by_project.get(p.id, []), needs), results=results.get(p.id, [])) for p in projects]


class FileOut(BaseModel):
    path: str
    bytes: int


@api.get("/projects/{project_id}/files")
def project_files(p: FoundProject) -> list[FileOut]:
    """Text files in the project folder that can be shown."""
    return [FileOut(path=name, bytes=f.stat().st_size) for name, f in projects.readable(p).items()]


@api.get("/projects/{project_id}/file")
def project_file(p: FoundProject, path: str) -> dict[str, str]:
    # The name is looked up in the list Dagsmith made itself, never turned into a path.
    if not (f := projects.readable(p).get(path)):
        raise HTTPException(404, "File not found")
    return {"path": path, "text": f.read_text("utf-8", "replace")}


@api.get("/projects/{project_id}/artifacts")
def artifacts(p: FoundProject, db: DB) -> list[ArtifactOut]:
    """Every version, newest first."""
    rows = db.scalars(select(Artifact).where(Artifact.project_id == p.id).order_by(Artifact.created_at.desc(), Artifact.version.desc()))
    rows = list(rows)
    made = {d.artifact_id: DecisionOut(approved=d.approved, reason=d.reason, at=iso(d.at))
            for d in db.scalars(select(Decision).join(Artifact, Artifact.id == Decision.artifact_id).where(Artifact.project_id == p.id))}
    current = {t.id for t in core.latest_round(db, p.id) if core.AGENTS[t.agent].gate}
    return [ArtifactOut(created_at=iso(a.created_at), decision=made.get(a.id), needs_decision=a.task_id in current and a.id not in made,
                        **{f: getattr(a, f) for f in ("id", "task_id", "type", "version", "author", "model", "state", "content", "made_with")}) for a in rows]


class DecisionIn(BaseModel):
    approve: bool
    reason: Annotated[str, StringConstraints(strip_whitespace=True, max_length=2000)] = ""


@api.post("/artifacts/{artifact_id}/decision", status_code=202)
def decide(artifact_id: str, body: DecisionIn, db: DB):
    if not (a := db.get(Artifact, artifact_id)):
        raise HTTPException(404, "Document not found")
    core.decide(db, a, body.approve, body.reason)


@api.post("/projects/{project_id}/plan", status_code=202)
def plan(p: FoundProject, db: DB):
    if not projects.workspace(p).is_dir():
        raise HTTPException(409, "The project folder is missing. Restore it, then try again")
    if not db.get(ModelConfiguration, "default"):
        raise HTTPException(409, "Choose a default model in Settings first")
    core.begin(db, p)


@api.post("/projects/{project_id}/cancel", status_code=202)
def cancel(p: FoundProject, db: DB):
    core.cancel(db, p)


@api.post("/tasks/{task_id}/retry", status_code=202)
def retry(task_id: str, db: DB):
    if not (t := db.get(EngineeringTask, task_id)):
        raise HTTPException(404, "Task not found")
    core.retry(db, t)


class RedoIn(BaseModel):
    reason: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]


@api.post("/tasks/{task_id}/redo", status_code=202)
def redo(task_id: str, body: RedoIn, db: DB):
    if not (t := db.get(EngineeringTask, task_id)):
        raise HTTPException(404, "Task not found")
    core.redo(db, t, body.reason)


# --- AI providers and models ---

class ProviderIn(BaseModel):
    name: Name
    kind: ProviderKind
    base_url: Url
    api_key: SecretStr | None = Field(None, max_length=1000)


class ProviderPatch(BaseModel):
    name: Name | None = None
    base_url: Url | None = None
    api_key: SecretStr | None = Field(None, max_length=1000)  # empty text removes the stored key
    auto_pick: bool | None = None  # may Dagsmith use another model of it when the chosen one fails


class ProviderOut(BaseModel):
    id: str
    name: str
    kind: ProviderKind
    base_url: str
    key_source: str  # keychain | environment | none
    auto_pick: bool


def provider_out(p: AIProvider) -> ProviderOut:
    return ProviderOut(id=p.id, name=p.name, kind=p.kind, base_url=p.base_url, key_source=providers.get_key(p)[1], auto_pick=providers.may_pick(p))


def find_provider(provider_id: str, db: DB) -> AIProvider:
    if not (p := db.get(AIProvider, provider_id)):
        raise HTTPException(404, "Provider not found")
    return p


FoundProvider = Annotated[AIProvider, Depends(find_provider)]


def store_key(provider: AIProvider, key: SecretStr) -> None:
    try:
        if value := key.get_secret_value().strip():
            if not re.fullmatch(r"[!-~]+", value):  # it goes into a header, and a broken one would show up in error texts
                raise HTTPException(422, "A key has only plain letters, digits and signs, without spaces or line breaks. Copy it again")
            providers.set_key(provider, value)
        else:
            providers.delete_key(provider.id)
    except providers.KeyringError as e:
        raise HTTPException(500, "The system keychain refused to store the key. Use an environment variable") from e


@api.get("/providers")
def list_providers(db: DB) -> list[ProviderOut]:
    return [provider_out(p) for p in db.scalars(select(AIProvider).order_by(AIProvider.name))]


@api.post("/providers", status_code=201)
def create_provider(body: ProviderIn, db: DB) -> ProviderOut:
    p = AIProvider(name=body.name, kind=body.kind, base_url=body.base_url)
    db.add(p)
    try:
        db.flush()
    except IntegrityError as e:
        raise HTTPException(409, "A provider with this name already exists") from e
    if body.api_key:
        store_key(p, body.api_key)
    audit(db, "provider.create", SafetyClass.FILE_MODIFICATION, "ok", p.name)
    db.commit()
    return provider_out(p)


@api.patch("/providers/{provider_id}")
def patch_provider(p: FoundProvider, body: ProviderPatch, db: DB) -> ProviderOut:
    moved = body.base_url and body.base_url != p.base_url
    p.name, p.base_url = body.name or p.name, body.base_url or p.base_url
    try:
        db.flush()
    except IntegrityError as e:
        raise HTTPException(409, "A provider with this name already exists") from e
    if moved:
        model_health.forget(db, p.id)  # another address has other models
        p.auto_pick = p.auto_pick and None  # a yes was for the old address only, a no stays
    if body.auto_pick is not None:
        p.auto_pick = body.auto_pick
    if body.api_key is not None:
        store_key(p, body.api_key)
        model_health.release(db, p.id)  # a new key has its own limits
    elif moved:
        providers.delete_key(p.id)  # a key saved for one address must not be sent to another
    audit(db, "provider.update", SafetyClass.FILE_MODIFICATION, "ok", p.name)
    db.commit()
    return provider_out(p)


@api.delete("/providers/{provider_id}", status_code=204)
def delete_provider(p: FoundProvider, db: DB):
    if db.scalar(select(ModelConfiguration).where(ModelConfiguration.provider_id == p.id).limit(1)):
        raise HTTPException(409, "A model role still uses this provider. Change that role first")
    provider_id = p.id
    db.delete(p)
    audit(db, "provider.delete", SafetyClass.FILE_MODIFICATION, "ok", p.name)
    db.commit()
    providers.delete_key(provider_id)


@api.get("/providers/{provider_id}/models")
def provider_models(p: FoundProvider) -> list[str]:
    return providers.list_models(p)


class RetryIn(BaseModel):
    model: str | None = Field(None, max_length=160)  # none: every model of the provider


@api.get("/providers/health")
def provider_health(db: DB) -> list[dict]:
    """How each provider and its models did when they were really asked. Sends nothing itself."""
    chosen: dict[str, set[str]] = {}
    for c in db.scalars(select(ModelConfiguration)):
        chosen.setdefault(c.provider_id, set()).add(c.model)
    return [provider_out(p).model_dump() | model_health.summary(db, p.id, p.name, chosen.get(p.id, set()))
            for p in db.scalars(select(AIProvider).order_by(AIProvider.name))]


@api.post("/providers/{provider_id}/refresh")
def refresh_provider(p: FoundProvider, db: DB):
    return {"offered": providers.refresh(db, p)}


@api.post("/providers/{provider_id}/models/retry", status_code=204)
def retry_models(p: FoundProvider, body: RetryIn, db: DB):
    model_health.release(db, p.id, body.model)
    db.commit()


class ModelIn(BaseModel):
    provider_id: str
    model: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160)]
    timeout_s: int = Field(300, ge=5, le=1800)
    max_retries: int = Field(2, ge=0, le=5)
    price_in: float | None = Field(None, ge=0)
    price_out: float | None = Field(None, ge=0)


class ModelOut(ModelIn):
    model_config = ConfigDict(from_attributes=True)
    role: str


Role = Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_]{0,59}$")]


@api.get("/models")
def list_model_configs(db: DB) -> list[ModelOut]:
    with _CONFIG_LOCK:
        return db.scalars(select(ModelConfiguration).order_by(ModelConfiguration.role)).all()


@api.put("/models/{role}")
def put_model(role: Role, body: ModelIn, db: DB) -> ModelOut:
    with _CONFIG_LOCK:
        if not db.get(AIProvider, body.provider_id):
            raise HTTPException(422, "Choose an existing provider")
        cfg = db.merge(ModelConfiguration(role=role, **body.model_dump()))
        audit(db, "model.set", SafetyClass.FILE_MODIFICATION, "ok", f"{role}: {body.model}")
        db.commit()
        return cfg


@api.delete("/models/{role}", status_code=204)
def delete_model(role: Role, db: DB):
    with _CONFIG_LOCK:
        if not (cfg := db.get(ModelConfiguration, role)):
            raise HTTPException(404, "Role not found")
        db.delete(cfg)
        audit(db, "model.delete", SafetyClass.FILE_MODIFICATION, "ok", role)
        db.commit()


@api.post("/models/{role}/test")
def test_model(role: Role, db: DB) -> providers.Completion:
    """A real, very small request, so a green result means the model answered. You asked for it, so a resting model is asked too."""
    if cfg := db.get(ModelConfiguration, role):
        model_health.release(db, cfg.provider_id, cfg.model)
        db.commit()
    return providers.complete(db, role, [{"role": "user", "content": "Reply with the single word READY."}], max_tokens=512)


# --- settings ---

class Settings(BaseModel):
    operator_name: str = Field("", max_length=80)


@api.get("/settings")
def get_settings(db: DB) -> Settings:
    with _CONFIG_LOCK:
        return Settings(**{s.key: s.value for s in db.scalars(select(Setting)) if s.key in Settings.model_fields})


@api.put("/settings")
def put_settings(body: Settings, db: DB) -> Settings:
    with _CONFIG_LOCK:
        for key, value in body.model_dump().items():
            db.merge(Setting(key=key, value=value))
        audit(db, "settings.update", SafetyClass.FILE_MODIFICATION, "ok")
        db.commit()
        return body


# --- backups ---

class BackupOut(BaseModel):
    name: str
    bytes: int


def backup_out(f) -> BackupOut:
    return BackupOut(name=f.name, bytes=f.stat().st_size)


@api.get("/backups")
def backups():
    return {"folder": str(backup.FOLDER), "files": [backup_out(f) for f in backup.existing()]}


@api.post("/backups", status_code=201)
def make_backup(db: DB) -> BackupOut:
    try:
        made = backup.create()
    except (OSError, RuntimeError) as e:
        raise HTTPException(500, f"No backup was made. {e}") from e
    audit(db, "backup.create", SafetyClass.FILE_MODIFICATION, "ok", made.name)
    db.commit()
    return backup_out(made)


for part in (assistant, voice, knowledge, hardware, toolcheck, electronics, eda_registry, pcb, parts, reference, code_lab, microfactory, camera, components, sdlc, repositories, academic, studio, research_notes, portfolio):
    api.include_router(part.router)
app.include_router(api)


class Frontend(StaticFiles):
    def file_response(self, *args, **kwargs):
        response = super().file_response(*args, **kwargs)
        response.headers["Cache-Control"] = "no-cache"  # ask every time, or an updated Dagsmith keeps showing its old screens
        return response


if config.FRONTEND.is_dir():
    app.mount("/", Frontend(directory=config.FRONTEND, html=True))
