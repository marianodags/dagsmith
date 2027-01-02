"""Software lifecycle records: stage visits, requirements, decisions and trace links.

These records are metadata and review state. This module never runs code, publishes,
deploys or lets a model approve its own work. A passing gate is written only after the
server checks stored records and the local user sends an explicit approval.
"""
import hashlib
import json
import threading
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from pydantic import AfterValidator, BaseModel, Field, StringConstraints, model_validator
from sqlalchemy import or_, select, update
from sqlalchemy.orm import Session

from . import sdlc_domain as domain
from .db import (AcceptanceCriterion, ArchitectureDecision, Artifact, ChangeProposal, Inspection, Milestone, ProductBrief, Project,
                 Release, Requirement, RequirementVersion, Risk, RiskDecision, Setting, StageGateResult, StageTransition, StageVisit,
                 TestRun, TraceLink, TraceLinkTest, UserStory, UserStoryVersion, now, session)
from .safety import SafetyClass, audit, without_key

router = APIRouter()
DB = Annotated[Session, Depends(session)]

_initialization_lock = threading.RLock()  # held through commit by every caller that may create first visits

Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200), AfterValidator(without_key)]
Short = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120), AfterValidator(without_key)]
TextIn = Annotated[str, StringConstraints(strip_whitespace=True, max_length=8000), AfterValidator(without_key)]
SomeText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=8000), AfterValidator(without_key)]
Role = Annotated[str, StringConstraints(strip_whitespace=True, max_length=80), AfterValidator(without_key)]
Key = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=24, pattern=r"^[A-Z][A-Z0-9_-]*$")]

RequirementKind = Literal["functional", "non_functional", "constraint"]
Priority = Literal["must", "should", "could"]
VerificationMethod = Literal["test", "inspection", "analysis", "demonstration"]
RecordStatus = Literal["proposed", "approved"]


def iso(value) -> str:
    return value.isoformat().removesuffix("+00:00") + "Z" if value else ""


def actor(db: Session) -> str:
    row = db.get(Setting, "operator_name")
    return (row.value.strip() if row and row.value and row.value.strip() else "local user")[:80]


def project_or_404(db: Session, project_id: str) -> Project:
    if not (p := db.get(Project, project_id)):
        raise HTTPException(404, "Project not found")
    return p


def project_to_change(db: Session, project_id: str) -> Project:
    """This write takes the database lock before anything is counted or compared, so two requests cannot pick the same key or version."""
    db.execute(update(Project).where(Project.id == project_id).values(updated_at=now()))
    db.expire_all()
    p = project_or_404(db, project_id)
    if p.status == "ARCHIVED":
        raise HTTPException(409, "This project is archived. Take it out of the archive to change it")
    return p


# --- output records ---

class GateOut(BaseModel):
    id: str
    gate_code: str
    outcome: str
    criteria: list[dict]
    inputs: dict
    evaluator_version: str
    reason: str
    created_by: str
    created_at: str


class StageOut(BaseModel):
    id: str
    project_id: str
    stage_code: str
    name: str
    workstream: str
    visit_no: int
    status: str
    entered_at: str | None
    exited_at: str | None
    entered_via_transition_id: str | None
    latest_gate: GateOut | None = None
    gate_stale: bool = False
    gate_support: Literal["gate_supported", "record_only"]
    evidence: str  # digest of what the gate rests on now. An approval sends it back


class CriterionOut(BaseModel):
    id: str
    requirement_version_id: str
    requirement_version: int
    text: str
    verification_method: str
    status: str
    created_by: str
    created_at: str


class RequirementVersionOut(BaseModel):
    id: str
    version: int
    title: str
    description: str
    kind: str
    priority: str
    verification_method: str
    source: str
    status: str
    created_by: str
    created_at: str
    acceptance_criteria: list[CriterionOut] = Field(default_factory=list)


class RequirementOut(BaseModel):
    id: str
    project_id: str
    key: str
    current_version: int
    status: str
    created_at: str
    updated_at: str
    title: str
    description: str
    kind: str
    priority: str
    verification_method: str
    source: str
    acceptance_criteria: list[CriterionOut] = Field(default_factory=list)
    versions: list[RequirementVersionOut] = Field(default_factory=list)


class ProductBriefOut(BaseModel):
    id: str
    project_id: str
    version: int
    problem: str
    target_users: str
    outcomes: list[str]
    scope: str
    non_goals: str
    assumptions: list[str]
    open_questions: list[str]
    success_measures: list[str]
    status: str
    created_by: str
    created_at: str


class StoryVersionOut(BaseModel):
    id: str
    version: int
    title: str
    persona: str
    action: str
    benefit: str
    priority: str
    status: str
    created_by: str
    created_at: str


class StoryOut(BaseModel):
    id: str
    project_id: str
    key: str
    current_version: int
    status: str
    created_at: str
    updated_at: str
    title: str
    persona: str
    action: str
    benefit: str
    priority: str
    versions: list[StoryVersionOut] = Field(default_factory=list)


class RiskOut(BaseModel):
    id: str
    project_id: str
    key: str
    title: str
    description: str
    likelihood: str
    impact: str
    mitigation: str
    owner_role: str
    status: str
    reason: str = ""  # why it was accepted, closed or lowered last
    created_at: str
    updated_at: str


class AdrOut(BaseModel):
    id: str
    project_id: str
    key: str
    version: int
    title: str
    context: str
    decision: str
    consequences: str
    status: str
    decided_by: str | None
    decided_at: str | None
    created_by: str
    created_at: str


class MilestoneOut(BaseModel):
    id: str
    project_id: str
    stage_code: str | None
    name: str
    description: str
    status: str
    created_at: str
    updated_at: str


class TraceLinkOut(BaseModel):
    id: str
    project_id: str
    from_type: str
    from_id: str
    from_version: int | None
    to_type: str
    to_id: str
    to_version: int | None
    link_type: str
    creator: str
    created_at: str
    evidence_artifact_id: str | None
    test_name: str | None = None
    retired_at: str | None
    retired_reason: str


class SdlcOverviewOut(BaseModel):
    lifecycle_type: str
    project_type: str | None
    stages: list[StageOut]
    requirements: list[RequirementOut]
    brief: ProductBriefOut | None
    summary: dict
    open_gaps: list[str]


# --- conversion helpers ---

def gate_out(row: StageGateResult) -> GateOut:
    return GateOut(id=row.id, gate_code=row.gate_code, outcome=row.outcome, criteria=row.criteria,
                   inputs=row.inputs or {}, evaluator_version=row.evaluator_version, reason=row.reason,
                   created_by=row.created_by, created_at=iso(row.created_at))


def _criteria_out(db: Session, version: RequirementVersion) -> list[CriterionOut]:
    rows = db.scalars(select(AcceptanceCriterion).where(AcceptanceCriterion.requirement_version_id == version.id)
                       .order_by(AcceptanceCriterion.created_at, AcceptanceCriterion.id))
    return [CriterionOut(id=c.id, requirement_version_id=c.requirement_version_id, requirement_version=version.version,
                         text=c.text, verification_method=c.verification_method, status=c.status, created_by=c.created_by,
                         created_at=iso(c.created_at)) for c in rows]


def requirement_out(db: Session, req: Requirement, history: bool = False) -> RequirementOut:
    versions = list(db.scalars(select(RequirementVersion).where(RequirementVersion.requirement_id == req.id)
                               .order_by(RequirementVersion.version)))
    if not versions:
        raise HTTPException(500, "Requirement has no version")
    cur = next((v for v in versions if v.version == req.current_version), versions[-1])
    criteria = _criteria_out(db, cur)
    shown = [RequirementVersionOut(id=v.id, version=v.version, title=v.title, description=v.description, kind=v.kind,
                                   priority=v.priority, verification_method=v.verification_method, source=v.source,
                                   status=v.status, created_by=v.created_by, created_at=iso(v.created_at),
                                   acceptance_criteria=_criteria_out(db, v)) for v in (versions if history else [])]
    return RequirementOut(id=req.id, project_id=req.project_id, key=req.key, current_version=req.current_version,
                          status=req.status, created_at=iso(req.created_at), updated_at=iso(req.updated_at),
                          title=cur.title, description=cur.description, kind=cur.kind, priority=cur.priority,
                          verification_method=cur.verification_method, source=cur.source,
                          acceptance_criteria=criteria, versions=shown)


def brief_out(b: ProductBrief) -> ProductBriefOut:
    return ProductBriefOut(id=b.id, project_id=b.project_id, version=b.version, problem=b.problem,
                           target_users=b.target_users, outcomes=b.outcomes, scope=b.scope, non_goals=b.non_goals,
                           assumptions=b.assumptions, open_questions=b.open_questions,
                           success_measures=b.success_measures, status=b.status, created_by=b.created_by,
                           created_at=iso(b.created_at))


def story_out(db: Session, story: UserStory, history: bool = False) -> StoryOut:
    versions = list(db.scalars(select(UserStoryVersion).where(UserStoryVersion.story_id == story.id)
                               .order_by(UserStoryVersion.version)))
    if not versions:
        raise HTTPException(500, "User story has no version")
    cur = next((v for v in versions if v.version == story.current_version), versions[-1])
    return StoryOut(id=story.id, project_id=story.project_id, key=story.key, current_version=story.current_version,
                    status=story.status, created_at=iso(story.created_at), updated_at=iso(story.updated_at),
                    title=cur.title, persona=cur.persona, action=cur.action, benefit=cur.benefit, priority=cur.priority,
                    versions=[StoryVersionOut(id=v.id, version=v.version, title=v.title, persona=v.persona,
                                              action=v.action, benefit=v.benefit, priority=v.priority, status=v.status,
                                              created_by=v.created_by, created_at=iso(v.created_at))
                              for v in (versions if history else [])])


def _risk_reason(db: Session, risk: Risk) -> str:
    return db.scalar(select(RiskDecision.reason).where(RiskDecision.risk_id == risk.id)
                     .order_by(RiskDecision.created_at.desc(), RiskDecision.id.desc()).limit(1)) or ""


def risk_out(db: Session, r: Risk) -> RiskOut:
    return RiskOut(id=r.id, project_id=r.project_id, key=r.key, title=r.title, description=r.description,
                   likelihood=r.likelihood, impact=r.impact, mitigation=r.mitigation, owner_role=r.owner_role,
                   status=r.status, reason=_risk_reason(db, r), created_at=iso(r.created_at), updated_at=iso(r.updated_at))


def adr_out(a: ArchitectureDecision) -> AdrOut:
    return AdrOut(id=a.id, project_id=a.project_id, key=a.key, version=a.version, title=a.title, context=a.context,
                  decision=a.decision, consequences=a.consequences, status=a.status, decided_by=a.decided_by,
                  decided_at=iso(a.decided_at) if a.decided_at else None, created_by=a.created_by,
                  created_at=iso(a.created_at))


def milestone_out(m: Milestone) -> MilestoneOut:
    return MilestoneOut(id=m.id, project_id=m.project_id, stage_code=m.stage_code, name=m.name,
                        description=m.description, status=m.status, created_at=iso(m.created_at),
                        updated_at=iso(m.updated_at))


def link_out(db: Session, link: TraceLink) -> TraceLinkOut:
    test = db.get(TraceLinkTest, link.id)
    return TraceLinkOut(id=link.id, project_id=link.project_id, from_type=link.from_type, from_id=link.from_id,
                        from_version=link.from_version, to_type=link.to_type, to_id=link.to_id,
                        to_version=link.to_version, link_type=link.link_type, creator=link.creator,
                        created_at=iso(link.created_at), evidence_artifact_id=link.evidence_artifact_id,
                        test_name=test.test_name if test else None,
                        retired_at=iso(link.retired_at) if link.retired_at else None,
                        retired_reason=link.retired_reason)


# --- stages ---

def _next_key(db: Session, model, project_id: str, prefix: str, width: int = 3) -> str:
    rows = db.scalars(select(model.key).where(model.project_id == project_id)).all()
    highest = 0
    for key in rows:
        if key.startswith(prefix + "-"):
            try:
                highest = max(highest, int(key.rsplit("-", 1)[1]))
            except ValueError:
                pass
    return f"{prefix}-{highest + 1:0{width}d}"


def stage_gaps(db: Session, project: Project) -> list[str]:
    if project.lifecycle_type == "engineering":
        return []
    gaps: list[str] = []
    brief = latest_brief(db, project.id)
    if not brief:
        gaps.append("Product brief has not been written.")
    else:
        if not brief.problem.strip():
            gaps.append("Product brief has no problem statement.")
        if not brief.scope.strip():
            gaps.append("Product brief has no scope.")
        if not brief.non_goals.strip():
            gaps.append("Product brief has no non-goals.")
        if not brief.outcomes:
            gaps.append("Product brief has no outcomes.")
    requirements = list(db.scalars(select(Requirement).where(Requirement.project_id == project.id,
                                                             Requirement.status != "retired")
                                   .order_by(Requirement.key)))
    if not requirements:
        gaps.append("No requirements have been recorded yet.")
    for req in requirements:
        version = db.scalar(select(RequirementVersion).where(RequirementVersion.requirement_id == req.id,
                                                              RequirementVersion.version == req.current_version))
        if not version:
            gaps.append(f"{req.key}: current version {req.current_version} is missing.")
            continue
        criteria = list(db.scalars(select(AcceptanceCriterion).where(
            AcceptanceCriterion.requirement_version_id == version.id)))
        if version.priority == "must" and not criteria:
            gaps.append(f"{req.key}: must-have requirement has no acceptance criterion.")
        if any(not c.text.strip() for c in criteria):
            gaps.append(f"{req.key}: an acceptance criterion is empty.")
    for risk in db.scalars(select(Risk).where(Risk.project_id == project.id, Risk.impact == "high",
                                              Risk.status.in_(("open", "mitigated")))):
        if not risk.mitigation.strip() or not risk.owner_role.strip():
            gaps.append(f"{risk.key}: high risk needs an owner and a mitigation.")
    return gaps


def latest_brief(db: Session, project_id: str) -> ProductBrief | None:
    return db.scalar(select(ProductBrief).where(ProductBrief.project_id == project_id)
                     .order_by(ProductBrief.version.desc()).limit(1))


def initialize(db: Session, project: Project) -> list[StageVisit]:
    """Create planned visits once for a software or hybrid project. Engineering is unchanged."""
    existing = list(db.scalars(select(StageVisit).where(StageVisit.project_id == project.id)
                               .order_by(StageVisit.workstream, StageVisit.visit_no)))
    present = {(v.stage_code, v.workstream) for v in existing}
    workstreams: list[tuple[str, str]] = []
    if project.lifecycle_type == "software":
        workstreams = [("software", code) for code in domain.STAGE_CODES]
    elif project.lifecycle_type == "hybrid":
        workstreams = [("software", code) for code in domain.STAGE_CODES]
        workstreams += [("shared", code) for code in domain.HYBRID_SHARED_STAGES]
    added: list[StageVisit] = []
    for workstream, code in workstreams:
        if (code, workstream) in present:
            continue
        visit = StageVisit(project_id=project.id, stage_code=code, workstream=workstream, visit_no=1,
                           status="planned", entered_at=None)
        db.add(visit)
        added.append(visit)
    if added:
        db.flush()
    return added


# --- evidence from changes and test runs ---

def last_change(db: Session, project_id: str, *statuses: str) -> ChangeProposal | None:
    """The change that was approved or applied last."""
    rows = db.scalars(select(ChangeProposal).where(ChangeProposal.project_id == project_id, ChangeProposal.status.in_(statuses)))
    return max(rows, key=lambda c: (c.applied_at or c.decided_at, c.id), default=None)


def newest_run(db: Session, repository_id: str, commit: str) -> TestRun | None:
    return db.scalar(select(TestRun).where(TestRun.repository_id == repository_id, TestRun.commit_sha == commit)
                     .order_by(TestRun.started_at.desc(), TestRun.id.desc()).limit(1))


def _current(db: Session, project_id: str) -> list[tuple[Requirement, RequirementVersion | None]]:
    return [(req, db.scalar(select(RequirementVersion).where(RequirementVersion.requirement_id == req.id,
                                                             RequirementVersion.version == req.current_version)))
            for req in db.scalars(select(Requirement).where(Requirement.project_id == project_id, Requirement.status != "retired")
                                  .order_by(Requirement.key))]


def verified_by_tests(db: Session, project_id: str, change: ChangeProposal | None) -> dict[str, list[str]]:
    """Requirement id -> its linked tests, for each current version whose linked tests all passed in the newest run of this commit.

    A link names a test, so it also counts for a later commit of the same repository, where the same test must pass again.
    """
    run = newest_run(db, change.repository_id, change.commit_sha) if change else None
    if not run or run.state not in ("passed", "failed"):
        return {}
    passed = {t["name"] for t in run.tests if t["state"] == "passed"}
    links = db.execute(select(TraceLink.to_id, TraceLink.to_version, TraceLinkTest.test_name)
                       .join(TraceLinkTest, TraceLinkTest.link_id == TraceLink.id).join(TestRun, TestRun.id == TraceLink.from_id)
                       .where(TraceLink.project_id == project_id, TraceLink.link_type == "verifies", TraceLink.retired_at.is_(None),
                              TestRun.repository_id == change.repository_id)).all()
    found = {}
    for req, version in _current(db, project_id):
        criteria = db.scalars(select(AcceptanceCriterion.id).where(AcceptanceCriterion.requirement_version_id == version.id)).all() if version else []
        direct = [name for to, number, name in links if to == req.id and number == req.current_version]
        parts = [[name for to, _, name in links if to == c] for c in criteria]
        names = {*direct, *(name for part in parts for name in part)}
        if names and names <= passed and (direct or all(parts)):
            found[req.id] = sorted(names)
    return found


def passed_gate(db: Session, project_id: str, stage: str) -> StageGateResult | None:
    """The gate of the newest software visit of this stage, if it passed and nothing it rests on has changed."""
    visit = db.scalar(select(StageVisit).where(StageVisit.project_id == project_id, StageVisit.stage_code == stage,
                                               StageVisit.workstream == "software").order_by(StageVisit.visit_no.desc()).limit(1))
    gate = _latest_gate(db, visit) if visit and visit.status == "passed" else None
    return gate if gate and gate.outcome == "passed" and not _gate_stale(db, visit, gate) else None


def _planning(db: Session, project_id: str) -> tuple[dict, list[tuple]]:
    decisions = db.scalars(select(ArchitectureDecision).where(ArchitectureDecision.project_id == project_id, ArchitectureDecision.status == "accepted")
                           .order_by(ArchitectureDecision.key, ArchitectureDecision.version)).all()
    must = [(req, v) for req, v in _current(db, project_id) if not v or v.priority == "must"]
    open_ = [req.key for req, v in must if not v or req.status != "approved" or v.status != "approved"]
    inception = passed_gate(db, project_id, "INCEPTION")
    return ({"inception": _baseline(db, project_id), "inception_gate": inception.id if inception else None,
             "decisions": [{"id": a.id, "version": a.version} for a in decisions],
             "must": [{"requirement_id": req.id, "version": req.current_version, "status": req.status} for req, _ in must]},
            [("architecture_decision", bool(decisions), f"{len(decisions)} architecture decision(s) accepted.", "Accept at least one architecture decision."),
             ("must_requirements_approved", bool(must) and not open_, "Every must requirement is at its approved version.",
              f"Not at an approved version: {', '.join(open_)}." if open_ else "There is no must requirement."),
             ("inception_current", bool(inception), "The inception gate passed and is up to date.", "The inception gate has not passed, or records changed since.")])


def _development(db: Session, project_id: str) -> tuple[dict, list[tuple]]:
    changes = db.scalars(select(ChangeProposal).where(ChangeProposal.project_id == project_id, ChangeProposal.status.in_(("proposed", "approved", "applied")))
                         .order_by(ChangeProposal.created_at, ChangeProposal.id)).all()
    current = {req.id: req.current_version for req, _ in _current(db, project_id)}
    linked = [c for c in changes if c.status == "applied" and any(r["id"] in current for r in c.requirements)]
    waiting = [c.title for c in changes if c.status == "proposed"]
    return ({"changes": [{"id": c.id, "status": c.status, "commit": c.commit_sha,
                          "requirements": [{"id": r["id"], "version": current.get(r["id"])} for r in c.requirements]} for c in changes]},
            [("change_applied", bool(linked), f"{len(linked)} applied change(s) linked to a requirement.",
              "Approve and apply at least one change that is linked to a requirement."),
             ("no_open_proposals", not waiting, "No change waits for a decision.", f"Decide these changes first: {', '.join(waiting)[:500]}.")])


def _qa(db: Session, project_id: str) -> tuple[dict, list[tuple]]:
    change = last_change(db, project_id, "applied")
    run = newest_run(db, change.repository_id, change.commit_sha) if change else None
    tested, evidence, missing = verified_by_tests(db, project_id, change), [], []
    must = [req for req, v in _current(db, project_id) if not v or v.priority == "must"]
    for req in must:
        seen = db.scalar(select(Inspection).where(Inspection.requirement_id == req.id, Inspection.requirement_version == req.current_version,
                                                  Inspection.commit_sha == change.commit_sha)
                         .order_by(Inspection.created_at.desc(), Inspection.id.desc()).limit(1)) if change else None
        # A failed inspection is not covered up by a passed test.
        ok = seen.passed if seen else req.id in tested
        evidence.append({"requirement_id": req.id, "key": req.key, "version": req.current_version, "met": ok,
                         "tests": tested.get(req.id, []), "inspection": seen.id if seen else None})
        if not ok:
            missing.append(req.key)
    return ({"change": change.id if change else None, "commit": change.commit_sha if change else None,
             "run": {"id": run.id, "state": run.state} if run else None, "requirements": evidence},
            [("tests_passed", bool(run and run.state == "passed"), "The newest test run of the applied commit passed.",
              "No change has been applied." if not change else f"The newest test run of the applied commit is {run.state.replace('_', ' ')}." if run
              else "The tests of the applied commit have not been run."),
             ("must_requirements_verified", bool(must) and not missing, "Every must requirement has a passed test or a passed inspection for this commit.",
              f"No passed test or inspection for this commit: {', '.join(missing)}." if missing else "There is no must requirement.")])


def _build_release(db: Session, project_id: str) -> tuple[dict, list[tuple]]:
    from . import repositories  # it imports this module
    qa = passed_gate(db, project_id, "QA")
    commit = qa.inputs["commit"] if qa else None
    rows = db.scalars(select(Release).where(Release.project_id == project_id, Release.commit_sha == commit)
                      .order_by(Release.created_at, Release.id)).all()
    good = [r for r in rows if not repositories.release_problem(db, r)]
    return ({"qa_gate": qa.id if qa else None, "commit": commit, "releases": [r.id for r in good]},
            [("qa_current", bool(qa), "The QA gate passed and is up to date.", "The QA gate has not passed, or something changed since."),
             ("release_exists", bool(good), "A release of the tested commit exists and its files are unchanged.",
              "Make a release of the tested commit. A release whose files changed does not count.")])


CHECKS = {"PLANNING": _planning, "DEVELOPMENT": _development, "QA": _qa, "BUILD_RELEASE": _build_release}


def _baseline(db: Session, project_id: str) -> dict:
    """Everything the inception gate rests on. A gate keeps it, and is out of date as soon as it reads differently."""
    pinned = []
    for req in db.scalars(select(Requirement).where(Requirement.project_id == project_id,
                                                    Requirement.status != "retired").order_by(Requirement.key)):
        version = db.scalar(select(RequirementVersion).where(RequirementVersion.requirement_id == req.id,
                                                              RequirementVersion.version == req.current_version))
        criteria = sorted(c.id for c in db.scalars(select(AcceptanceCriterion)
                                                   .where(AcceptanceCriterion.requirement_version_id == version.id))) if version else []
        pinned.append({"requirement_id": req.id, "version": req.current_version, "criteria": criteria})
    brief = latest_brief(db, project_id)
    risks = db.scalars(select(Risk).where(Risk.project_id == project_id, Risk.impact == "high").order_by(Risk.key))
    return {"requirements": pinned, "brief": {"id": brief.id, "version": brief.version} if brief else None,
            "high_risks": [{"id": r.id, "status": r.status, "mitigation": r.mitigation, "owner_role": r.owner_role}
                           | ({"reason": reason} if (reason := _risk_reason(db, r)) else {}) for r in risks]}


def _inputs(db: Session, visit: StageVisit) -> dict:
    """What the gate of this visit rests on now. Empty for a stage without checks."""
    if visit.workstream != "software":
        return {}
    if visit.stage_code == "INCEPTION":
        return _baseline(db, visit.project_id)
    return CHECKS[visit.stage_code](db, visit.project_id)[0] if visit.stage_code in CHECKS else {}


def _gate_stale(db: Session, visit: StageVisit, gate: StageGateResult | None) -> bool:
    return bool(gate and gate.outcome == "passed" and gate.inputs != _inputs(db, visit))


def _latest_gate(db: Session, visit: StageVisit) -> StageGateResult | None:
    return db.scalar(select(StageGateResult).where(StageGateResult.visit_id == visit.id)
                     .order_by(StageGateResult.created_at.desc(), StageGateResult.id.desc()).limit(1))


def evaluate_gate(db: Session, visit: StageVisit, approve: bool, qa_reviewed: bool, reason: str) -> StageGateResult:
    project = db.get(Project, visit.project_id)
    if not project:
        raise HTTPException(404, "Project not found")
    criteria: list[dict] = []
    gaps: list[str] = []
    # A shared stage also needs engineering evidence, and no check for that exists yet.
    if visit.stage_code == "INCEPTION" and visit.workstream == "software":
        brief = latest_brief(db, project.id)
        brief_ok = bool(brief and brief.problem.strip() and brief.scope.strip() and brief.non_goals.strip()
                        and brief.outcomes and brief.success_measures)
        criteria.append({"code": "product_brief", "met": brief_ok, "blocking": True,
                         "detail": "Product brief states problem, scope, non-goals, outcomes and success measures."
                         if brief_ok else "Write a complete product brief first."})
        if not brief_ok:
            gaps.append("Product brief is missing or incomplete.")
        requirements = list(db.scalars(select(Requirement).where(Requirement.project_id == project.id,
                                                                 Requirement.status != "retired")
                                       .order_by(Requirement.key)))
        all_have_criteria = bool(requirements)
        all_criteria_present = bool(requirements)
        if not requirements:
            gaps.append("No requirements have been recorded.")
        for req in requirements:
            version = db.scalar(select(RequirementVersion).where(RequirementVersion.requirement_id == req.id,
                                                                  RequirementVersion.version == req.current_version))
            if not version:
                all_have_criteria = False
                gaps.append(f"{req.key}: current version missing.")
                continue
            ac = list(db.scalars(select(AcceptanceCriterion).where(
                AcceptanceCriterion.requirement_version_id == version.id).order_by(AcceptanceCriterion.created_at,
                                                                                   AcceptanceCriterion.id)))
            if version.priority == "must" and not ac:
                all_have_criteria = False
                gaps.append(f"{req.key}: must-have requirement has no acceptance criterion.")
            if not version.title.strip() or not version.description.strip():
                all_criteria_present = False
                gaps.append(f"{req.key}: title and description are required.")
            if any(not c.text.strip() or not c.verification_method for c in ac):
                all_criteria_present = False
                gaps.append(f"{req.key}: every acceptance criterion needs text and a verification method.")
        criteria.append({"code": "requirements_recorded", "met": bool(requirements), "blocking": True,
                         "detail": f"{len(requirements)} requirement(s) recorded." if requirements else "No requirements recorded."})
        criteria.append({"code": "must_have_acceptance_criteria", "met": all_have_criteria, "blocking": True,
                         "detail": "Every must-have requirement has an acceptance criterion." if all_have_criteria
                         else "A must-have requirement has no acceptance criterion."})
        criteria.append({"code": "criteria_complete", "met": all_criteria_present, "blocking": True,
                         "detail": "Requirement text and criteria are complete." if all_criteria_present
                         else "Some requirement text or acceptance criteria are incomplete."})
        high_risks = list(db.scalars(select(Risk).where(Risk.project_id == project.id, Risk.impact == "high",
                                                        Risk.status.in_(("open", "mitigated")))))
        risk_ok = all(r.mitigation.strip() and r.owner_role.strip() for r in high_risks)
        if not risk_ok:
            gaps.append("A high risk has no owner or mitigation.")
        criteria.append({"code": "high_risks_owned", "met": risk_ok, "blocking": True,
                         "detail": "High risks have owners and mitigations." if risk_ok else "A high risk lacks an owner or mitigation."})
        settled = [(r, _risk_reason(db, r)) for r in db.scalars(select(Risk).where(
            Risk.project_id == project.id, Risk.impact == "high", Risk.status.in_(("accepted", "closed"))).order_by(Risk.key))]
        silent = [r.key for r, why in settled if not why]
        if silent:
            gaps.append(f"High risks accepted or closed without a reason: {', '.join(silent)}.")
        criteria.append({"code": "high_risks_explained", "met": not silent, "blocking": True,
                         "detail": "; ".join(f"{r.key} {r.title} is {r.status}: {why or 'no reason given'}" for r, why in settled)
                         or "No high risk was accepted or closed."})
        inputs = _baseline(db, project.id)
    elif visit.stage_code in CHECKS and visit.workstream == "software":
        inputs, checks = CHECKS[visit.stage_code](db, project.id)
        for code, met, good, bad in checks:
            criteria.append({"code": code, "met": met, "blocking": True, "detail": good if met else bad})
            if not met:
                gaps.append(bad)
    else:
        criteria.append({"code": "gate_template", "met": False, "blocking": True,
                         "detail": f"No gate template is implemented for {visit.workstream} {visit.stage_code} yet."})
        gaps.append(f"Gate evaluation for {visit.workstream} {visit.stage_code} is not implemented yet.")
        inputs = {}
    objective_ok = all(c["met"] for c in criteria)
    if inputs:  # a stage without checks asks for no signature
        criteria.append({"code": "qa_review", "met": bool(qa_reviewed), "blocking": True,
                         "detail": "QA review was confirmed by the user." if qa_reviewed else "QA review has not been confirmed."})
        criteria.append({"code": "human_approval", "met": bool(approve), "blocking": True,
                         "detail": "Human baseline approval was given." if approve else "Human baseline approval is required."})
    outcome = "failed" if not objective_ok else "passed" if approve and qa_reviewed else "pending"
    gate = StageGateResult(visit_id=visit.id, gate_code=f"{visit.stage_code}_GATE", outcome=outcome, criteria=criteria,
                           inputs=inputs, evaluator_version=domain.EVALUATOR_VERSION,
                           reason="; ".join([*gaps, *([f"Note: {reason.strip()}"] if reason.strip() else [])]),
                           created_by=actor(db))
    db.add(gate)
    db.flush()
    if outcome == "passed":
        visit.status = "passed"
        visit.exited_at = now()
        if visit.stage_code == "INCEPTION":
            if (brief := latest_brief(db, project.id)):
                brief.status = "approved"
            for req in db.scalars(select(Requirement).where(Requirement.project_id == project.id,
                                                             Requirement.status != "retired")):
                version = db.scalar(select(RequirementVersion).where(RequirementVersion.requirement_id == req.id,
                                                                      RequirementVersion.version == req.current_version))
                if version:
                    version.status = "approved"
                    req.status = "approved"
                    for c in db.scalars(select(AcceptanceCriterion).where(
                            AcceptanceCriterion.requirement_version_id == version.id)):
                        c.status = "approved"
    elif outcome == "pending":
        visit.status = "gate_pending"
    elif outcome == "blocked":
        visit.status = "blocked"
    else:
        visit.status = "active"
    return gate


def _digest(inputs: dict) -> str:
    return hashlib.sha256(json.dumps(inputs, sort_keys=True).encode()).hexdigest()[:32]


def _stage_visit_out(db: Session, visit: StageVisit) -> StageOut:
    gate, inputs = _latest_gate(db, visit), _inputs(db, visit)
    return StageOut(id=visit.id, project_id=visit.project_id, stage_code=visit.stage_code,
                    name=domain.STAGE_NAMES[visit.stage_code], workstream=visit.workstream, visit_no=visit.visit_no,
                    status=visit.status, entered_at=iso(visit.entered_at) if visit.entered_at else None,
                    exited_at=iso(visit.exited_at) if visit.exited_at else None,
                    entered_via_transition_id=visit.entered_via_transition_id,
                    latest_gate=gate_out(gate) if gate else None, gate_stale=bool(gate and gate.outcome == "passed" and gate.inputs != inputs),
                    gate_support="gate_supported" if visit.workstream == "software" and visit.stage_code in {"INCEPTION", *CHECKS} else "record_only",
                    evidence=_digest(inputs))


def _visit_transition(db: Session, visit: StageVisit, kind: str, target_stage: str, reason: str,
                      creator: str) -> tuple[StageTransition, StageVisit]:
    if target_stage not in domain.STAGE_CODES:
        raise HTTPException(422, "Unknown stage code")
    if visit.project_id and (project := db.get(Project, visit.project_id)) and project.lifecycle_type == "engineering":
        raise HTTPException(409, "Engineering projects use the existing engineering workflow")
    stages = domain.HYBRID_SHARED_STAGES if visit.workstream == "shared" else domain.STAGE_CODES
    if target_stage not in stages:
        raise HTTPException(422, "This workstream does not have that stage")
    here, there = stages.index(visit.stage_code), stages.index(target_stage)
    visits = list(db.scalars(select(StageVisit).where(StageVisit.project_id == visit.project_id, StageVisit.workstream == visit.workstream)))
    if kind == "forward":
        if visit.status != "passed":
            raise HTTPException(409, "A stage must pass its gate before moving forward")
        if there != here + 1:
            raise HTTPException(422, "Moving forward goes to the next stage only")
        if any(v.stage_code == visit.stage_code and v.visit_no > visit.visit_no for v in visits):
            raise HTTPException(409, "This stage was opened again later. Move forward from its newest visit")
        if _gate_stale(db, visit, _latest_gate(db, visit)):
            raise HTTPException(409, "Records changed since this gate passed. Reopen the stage and check it again")
    elif kind == "return":
        if visit.status not in domain.OPEN_STAGE_STATUSES:
            raise HTTPException(409, "Only an open stage can return to an earlier one")
        if there >= here:
            raise HTTPException(422, "A return goes to an earlier stage")
    elif there != here or visit.status != "passed":
        raise HTTPException(409, "Only a passed stage can be reopened, as itself")
    if any(v.id != visit.id and v.status in domain.OPEN_STAGE_STATUSES for v in visits):
        raise HTTPException(409, "Another stage in this workstream is open. Finish it or return from it first")
    planned = db.scalar(select(StageVisit).where(
        StageVisit.project_id == visit.project_id, StageVisit.stage_code == target_stage,
        StageVisit.workstream == visit.workstream, StageVisit.status == "planned")
        .order_by(StageVisit.visit_no).limit(1))
    if kind == "forward" and planned:
        target = planned
        target.status = "active"
        target.entered_at = now()
    else:
        numbers = list(db.scalars(select(StageVisit.visit_no).where(StageVisit.project_id == visit.project_id,
                                                                     StageVisit.stage_code == target_stage,
                                                                     StageVisit.workstream == visit.workstream)))
        target = StageVisit(project_id=visit.project_id, stage_code=target_stage, workstream=visit.workstream,
                            visit_no=(max(numbers) + 1) if numbers else 1, status="active", entered_at=now())
        db.add(target)
        db.flush()
    if kind == "return":
        visit.status = "returned"
        if not visit.exited_at:
            visit.exited_at = now()
    transition = StageTransition(project_id=visit.project_id, from_visit_id=visit.id, to_visit_id=target.id,
                                 kind=kind, trigger_type="human", reason=reason.strip() or f"{kind} to {target_stage}",
                                 created_by=creator)
    db.add(transition)
    db.flush()
    if kind == "forward":
        target.entered_via_transition_id = transition.id
        if not target.entered_at:
            target.entered_at = now()
    else:
        target.entered_via_transition_id = transition.id
    return transition, target


# --- schemas and endpoints ---

class BriefIn(BaseModel):
    problem: TextIn
    target_users: TextIn = ""
    outcomes: list[SomeText] = Field(default_factory=list, max_length=20)
    scope: TextIn
    non_goals: TextIn
    assumptions: list[TextIn] = Field(default_factory=list, max_length=20)
    open_questions: list[TextIn] = Field(default_factory=list, max_length=20)
    success_measures: list[SomeText] = Field(default_factory=list, max_length=20)

    @model_validator(mode="after")
    def required_text(self):
        for name in ("problem", "scope", "non_goals"):
            if not getattr(self, name).strip():
                raise ValueError(f"{name.replace('_', ' ')} cannot be empty")
        if not self.outcomes:
            raise ValueError("at least one outcome is required")
        if not self.success_measures:
            raise ValueError("at least one success measure is required")
        return self


class RequirementIn(BaseModel):
    title: Title
    description: TextIn
    kind: RequirementKind = "functional"
    priority: Priority = "must"
    verification_method: VerificationMethod = "test"
    source: TextIn = ""


class RequirementPatch(BaseModel):
    title: Title | None = None
    description: TextIn | None = None
    kind: RequirementKind | None = None
    priority: Priority | None = None
    verification_method: VerificationMethod | None = None
    source: TextIn | None = None

    @model_validator(mode="after")
    def any_change(self):
        if not self.model_dump(exclude_none=True):
            raise ValueError("at least one field must change")
        return self


class CriterionIn(BaseModel):
    text: TextIn
    verification_method: VerificationMethod = "test"

    @model_validator(mode="after")
    def nonempty(self):
        if not self.text.strip():
            raise ValueError("criterion text cannot be empty")
        return self


class RiskIn(BaseModel):
    title: Title
    description: TextIn = ""
    likelihood: Literal["low", "medium", "high"] = "medium"
    impact: Literal["low", "medium", "high"] = "medium"
    mitigation: TextIn = ""
    owner_role: Role = ""


class RiskPatch(BaseModel):
    title: Title | None = None
    description: TextIn | None = None
    likelihood: Literal["low", "medium", "high"] | None = None
    impact: Literal["low", "medium", "high"] | None = None
    mitigation: TextIn | None = None
    owner_role: Role | None = None
    status: Literal["open", "mitigated", "accepted", "closed"] | None = None
    reason: SomeText | None = Field(None, description="Needed when a high risk is accepted, closed or lowered")


class AdrIn(BaseModel):
    title: Title
    context: SomeText
    decision: SomeText
    consequences: SomeText
    key: Key | None = None


class AdrDecisionIn(BaseModel):
    accept: bool
    reason: TextIn = ""


class MilestoneIn(BaseModel):
    name: Title
    description: TextIn = ""
    stage_code: str | None = None

    @model_validator(mode="after")
    def stage(self):
        if self.stage_code is not None and self.stage_code not in domain.STAGE_CODES:
            raise ValueError("unknown stage code")
        return self


class MilestonePatch(BaseModel):
    name: Title | None = None
    description: TextIn | None = None
    stage_code: str | None = None
    status: Literal["planned", "active", "done", "blocked"] | None = None


class TraceLinkIn(BaseModel):
    from_type: str
    from_id: str
    from_version: int | None = Field(None, ge=1)
    to_type: str
    to_id: str
    to_version: int | None = Field(None, ge=1)
    link_type: str
    evidence_artifact_id: str | None = None
    test_name: Annotated[str, StringConstraints(max_length=1000), AfterValidator(without_key)] | None = None


class RetireIn(BaseModel):
    reason: SomeText


class GateIn(BaseModel):
    approve: bool = False
    qa_reviewed: bool = False
    reason: TextIn = ""
    evidence: str | None = Field(None, max_length=64, description="The evidence digest of the stage as the person saw it. Needed to approve")

    @model_validator(mode="after")
    def seen(self):
        if self.approve and not self.evidence:
            raise ValueError("an approval needs the evidence digest of the stage you saw")
        return self


class TransitionIn(BaseModel):
    kind: Literal["forward", "return", "reopen"]
    target_stage: str
    reason: TextIn = ""


@router.get("/projects/{project_id}/sdlc", response_model=SdlcOverviewOut)
def sdlc_overview(project_id: str, db: DB) -> SdlcOverviewOut:
    p = project_or_404(db, project_id)
    if p.lifecycle_type != "engineering":
        with _initialization_lock:
            added = initialize(db, p)
            if added:
                db.commit()
    visits = list(db.scalars(select(StageVisit).where(StageVisit.project_id == p.id)
                             .order_by(StageVisit.workstream, StageVisit.visit_no, StageVisit.stage_code)))
    # show the software and shared visits in stage order
    visits.sort(key=lambda v: (domain.STAGE_CODES.index(v.stage_code), v.workstream, v.visit_no))
    stages = [_stage_visit_out(db, v) for v in visits]
    reqs = list(db.scalars(select(Requirement).where(Requirement.project_id == p.id)
                           .order_by(Requirement.key)))
    req_outs = [requirement_out(db, r) for r in reqs]
    brief = latest_brief(db, p.id)
    gaps = stage_gaps(db, p) if p.lifecycle_type != "engineering" else []
    verified = len(verified_by_tests(db, p.id, last_change(db, p.id, "approved", "applied")))
    summary = {
        "stages_total": len(stages), "stages_passed": sum(s.status == "passed" for s in stages),
        "stages_active": sum(s.status in ("active", "gate_pending") for s in stages),
        "stages_planned": sum(s.status == "planned" for s in stages),
        "requirements_total": len(req_outs),
        "requirements_approved": sum(r.status == "approved" for r in req_outs),
        "requirements_proposed": sum(r.status == "proposed" for r in req_outs),
        "must_without_criteria": sum(1 for r in req_outs if r.priority == "must" and not r.acceptance_criteria),
        "verified_requirements": verified,
        "stale_gates": sum(1 for s in stages if s.gate_stale),
    }
    return SdlcOverviewOut(lifecycle_type=p.lifecycle_type, project_type=p.project_type, stages=stages,
                           requirements=req_outs, brief=brief_out(brief) if brief else None,
                           summary=summary, open_gaps=gaps)


@router.get("/projects/{project_id}/sdlc/handoff")
def software_handoff(project_id: str, db: DB) -> Response:
    from .software_report import render

    project = project_or_404(db, project_id)
    if project.lifecycle_type == "engineering":
        raise HTTPException(409, "This handoff is for software and hybrid projects")
    reqs = db.scalars(select(Requirement).where(Requirement.project_id == project.id).order_by(Requirement.key)).all()
    brief = latest_brief(db, project.id)
    content = render(db, project, [requirement_out(db, r) for r in reqs], brief)
    return Response(content, media_type="text/markdown", headers={"Content-Disposition": 'attachment; filename="software-handoff.md"'})


@router.get("/projects/{project_id}/sdlc/plan")
def lifecycle_plan(project_id: str, db: DB):
    from . import lifecycle_plan as plan

    project = project_or_404(db, project_id)
    supported = {"INCEPTION", *CHECKS}
    streams = {}
    if project.lifecycle_type in ("software", "hybrid"):
        streams["software"] = plan.describe(domain.STAGE_CODES, supported, "software")
    if project.lifecycle_type == "hybrid":
        streams["shared"] = plan.describe(domain.HYBRID_SHARED_STAGES, supported, "shared")
    return {"workstreams": streams, "proposed": [{"stage": name, "current_stage": current} for name, current in plan.EXPANSION],
            "note": "Proposed stages are planning references. They do not create visits or enable gates."}


@router.get("/stage-visits/{visit_id}/history")
def stage_history(visit_id: str, db: DB):
    visit = db.get(StageVisit, visit_id)
    if not visit:
        raise HTTPException(404, "Stage visit not found")
    gates = db.scalars(select(StageGateResult).where(StageGateResult.visit_id == visit.id)
                       .order_by(StageGateResult.created_at, StageGateResult.id)).all()
    transitions = db.scalars(select(StageTransition).where(StageTransition.project_id == visit.project_id,
                             or_(StageTransition.from_visit_id == visit.id, StageTransition.to_visit_id == visit.id))
                             .order_by(StageTransition.created_at, StageTransition.id)).all()
    return {"gates": [gate_out(g) for g in gates], "transitions": [
        {"id": t.id, "from_visit_id": t.from_visit_id, "to_visit_id": t.to_visit_id, "kind": t.kind,
         "reason": t.reason, "created_by": t.created_by, "created_at": iso(t.created_at)} for t in transitions]}


@router.post("/projects/{project_id}/sdlc/initialize", status_code=201)
def sdlc_initialize(project_id: str, db: DB):
    p = project_to_change(db, project_id)
    if p.lifecycle_type == "engineering":
        raise HTTPException(409, "Engineering projects use the existing engineering workflow")
    with _initialization_lock:
        added = initialize(db, p)
        db.commit()
    return {"created": len(added)}


@router.post("/projects/{project_id}/product-briefs", response_model=ProductBriefOut, status_code=201)
def create_brief(project_id: str, body: BriefIn, db: DB):
    p = project_to_change(db, project_id)
    if p.lifecycle_type == "engineering":
        raise HTTPException(409, "Software briefs belong to software or hybrid projects")
    last = latest_brief(db, p.id)
    brief = ProductBrief(project_id=p.id, version=(last.version + 1) if last else 1, problem=body.problem.strip(),
                         target_users=body.target_users.strip(), outcomes=[x.strip() for x in body.outcomes if x.strip()],
                         scope=body.scope.strip(), non_goals=body.non_goals.strip(),
                         assumptions=[x.strip() for x in body.assumptions if x.strip()],
                         open_questions=[x.strip() for x in body.open_questions if x.strip()],
                         success_measures=[x.strip() for x in body.success_measures if x.strip()],
                         status="proposed", created_by=actor(db))
    db.add(brief)
    db.flush()
    audit(db, "sdlc.brief.create", SafetyClass.FILE_MODIFICATION, "ok", f"version {brief.version}", p.id)
    db.commit()
    return brief_out(brief)


@router.get("/projects/{project_id}/product-briefs", response_model=list[ProductBriefOut])
def list_briefs(project_id: str, db: DB):
    project_or_404(db, project_id)
    rows = db.scalars(select(ProductBrief).where(ProductBrief.project_id == project_id)
                      .order_by(ProductBrief.version.desc()))
    return [brief_out(b) for b in rows]


@router.post("/projects/{project_id}/requirements", response_model=RequirementOut, status_code=201)
def create_requirement(project_id: str, body: RequirementIn, db: DB):
    p = project_to_change(db, project_id)
    if p.lifecycle_type == "engineering":
        raise HTTPException(409, "Structured software requirements belong to software or hybrid projects")
    req = Requirement(project_id=p.id, key=_next_key(db, Requirement, p.id, "REQ"), current_version=1,
                      status="proposed")
    db.add(req)
    db.flush()
    db.add(RequirementVersion(requirement_id=req.id, version=1, title=body.title, description=body.description.strip(),
                              kind=body.kind, priority=body.priority, verification_method=body.verification_method,
                              source=body.source.strip(), status="proposed", created_by=actor(db)))
    db.flush()
    audit(db, "sdlc.requirement.create", SafetyClass.FILE_MODIFICATION, "ok", req.key, p.id)
    db.commit()
    return requirement_out(db, req)


@router.get("/projects/{project_id}/requirements", response_model=list[RequirementOut])
def list_requirements(project_id: str, db: DB, include_history: bool = False):
    project_or_404(db, project_id)
    rows = db.scalars(select(Requirement).where(Requirement.project_id == project_id)
                      .order_by(Requirement.key))
    return [requirement_out(db, r, history=include_history) for r in rows]


@router.get("/requirements/{requirement_id}", response_model=RequirementOut)
def get_requirement(requirement_id: str, db: DB):
    if not (req := db.get(Requirement, requirement_id)):
        raise HTTPException(404, "Requirement not found")
    return requirement_out(db, req, history=True)


@router.patch("/requirements/{requirement_id}", response_model=RequirementOut)
def revise_requirement(requirement_id: str, body: RequirementPatch, db: DB):
    req = db.get(Requirement, requirement_id)
    p = project_to_change(db, req.project_id) if req else None
    if not req or not p:
        raise HTTPException(404, "Requirement not found")
    if req.status == "retired":
        raise HTTPException(409, "A retired requirement cannot be revised")
    old = db.scalar(select(RequirementVersion).where(RequirementVersion.requirement_id == req.id,
                                                      RequirementVersion.version == req.current_version))
    if not old:
        raise HTTPException(409, "Current requirement version is missing")
    changes = body.model_dump(exclude_none=True)
    values = {field: getattr(old, field) for field in ("title", "description", "kind", "priority",
                                                        "verification_method", "source")}
    values.update(changes)
    if values == {field: getattr(old, field) for field in values}:
        raise HTTPException(409, "Nothing changed")
    version_no = req.current_version + 1
    db.add(RequirementVersion(requirement_id=req.id, version=version_no, title=values["title"],
                              description=values["description"].strip(), kind=values["kind"],
                              priority=values["priority"], verification_method=values["verification_method"],
                              source=values["source"].strip(), status="proposed", created_by=actor(db)))
    db.flush()
    new = db.scalar(select(RequirementVersion.id).where(RequirementVersion.requirement_id == req.id, RequirementVersion.version == version_no))
    for c in db.scalars(select(AcceptanceCriterion).where(AcceptanceCriterion.requirement_version_id == old.id)
                        .order_by(AcceptanceCriterion.created_at, AcceptanceCriterion.id)).all():
        db.add(AcceptanceCriterion(requirement_version_id=new, text=c.text, verification_method=c.verification_method,
                                   status="proposed", created_by=c.created_by))
    req.current_version = version_no
    req.status = "proposed"
    req.updated_at = now()
    db.flush()
    audit(db, "sdlc.requirement.revise", SafetyClass.FILE_MODIFICATION, "ok", f"{req.key} version {version_no}", p.id)
    db.commit()
    return requirement_out(db, req)


@router.post("/requirements/{requirement_id}/acceptance-criteria", response_model=RequirementOut, status_code=201)
def add_criterion(requirement_id: str, body: CriterionIn, db: DB):
    req = db.get(Requirement, requirement_id)
    p = project_to_change(db, req.project_id) if req else None
    if not req or not p:
        raise HTTPException(404, "Requirement not found")
    if req.status == "retired":
        raise HTTPException(409, "A retired requirement cannot be changed")
    version = db.scalar(select(RequirementVersion).where(RequirementVersion.requirement_id == req.id,
                                                          RequirementVersion.version == req.current_version))
    if not version:
        raise HTTPException(409, "Current requirement version is missing")
    db.add(AcceptanceCriterion(requirement_version_id=version.id, text=body.text.strip(),
                               verification_method=body.verification_method, status="proposed",
                               created_by=actor(db)))
    version.status = "proposed"
    req.status = "proposed"
    req.updated_at = now()
    db.flush()
    audit(db, "sdlc.criterion.add", SafetyClass.FILE_MODIFICATION, "ok", f"{req.key} version {version.version}", p.id)
    db.commit()
    return requirement_out(db, req)


@router.post("/requirements/{requirement_id}/retire", response_model=RequirementOut)
def retire_requirement(requirement_id: str, body: RetireIn, db: DB):
    req = db.get(Requirement, requirement_id)
    if not req:
        raise HTTPException(404, "Requirement not found")
    p = project_to_change(db, req.project_id)
    if req.status == "retired":
        raise HTTPException(409, "This requirement is already retired")
    req.status = "retired"
    req.updated_at = now()
    audit(db, "sdlc.requirement.retire", SafetyClass.FILE_MODIFICATION, "ok", f"{req.key}: {body.reason}", p.id)
    db.commit()
    return requirement_out(db, req)


class UserStoryIn(BaseModel):
    title: Title
    persona: Short
    action: SomeText
    benefit: SomeText
    priority: Priority = "should"


class UserStoryPatch(BaseModel):
    title: Title | None = None
    persona: Short | None = None
    action: TextIn | None = None
    benefit: TextIn | None = None
    priority: Priority | None = None

    @model_validator(mode="after")
    def any_change(self):
        if not self.model_dump(exclude_none=True):
            raise ValueError("at least one field must change")
        return self


@router.post("/projects/{project_id}/user-stories", response_model=StoryOut, status_code=201)
def create_story(project_id: str, body: UserStoryIn, db: DB):
    p = project_to_change(db, project_id)
    if p.lifecycle_type == "engineering":
        raise HTTPException(409, "User stories belong to software or hybrid projects")
    story = UserStory(project_id=p.id, key=_next_key(db, UserStory, p.id, "US"), current_version=1,
                      status="proposed")
    db.add(story)
    db.flush()
    db.add(UserStoryVersion(story_id=story.id, version=1, title=body.title, persona=body.persona,
                            action=body.action.strip(), benefit=body.benefit.strip(), priority=body.priority,
                            status="proposed", created_by=actor(db)))
    db.flush()
    audit(db, "sdlc.story.create", SafetyClass.FILE_MODIFICATION, "ok", story.key, p.id)
    db.commit()
    return story_out(db, story)


@router.get("/projects/{project_id}/user-stories", response_model=list[StoryOut])
def list_stories(project_id: str, db: DB, include_history: bool = False):
    project_or_404(db, project_id)
    rows = db.scalars(select(UserStory).where(UserStory.project_id == project_id).order_by(UserStory.key))
    return [story_out(db, s, history=include_history) for s in rows]


@router.patch("/user-stories/{story_id}", response_model=StoryOut)
def revise_story(story_id: str, body: UserStoryPatch, db: DB):
    story = db.get(UserStory, story_id)
    p = project_to_change(db, story.project_id) if story else None
    if not story or not p:
        raise HTTPException(404, "User story not found")
    old = db.scalar(select(UserStoryVersion).where(UserStoryVersion.story_id == story.id,
                                                    UserStoryVersion.version == story.current_version))
    if not old:
        raise HTTPException(409, "Current story version is missing")
    values = {field: getattr(old, field) for field in ("title", "persona", "action", "benefit", "priority")}
    values.update(body.model_dump(exclude_none=True))
    if values == {field: getattr(old, field) for field in values}:
        raise HTTPException(409, "Nothing changed")
    version_no = story.current_version + 1
    db.add(UserStoryVersion(story_id=story.id, version=version_no, title=values["title"], persona=values["persona"],
                            action=values["action"].strip(), benefit=values["benefit"].strip(),
                            priority=values["priority"], status="proposed", created_by=actor(db)))
    story.current_version = version_no
    story.status = "proposed"
    story.updated_at = now()
    db.flush()
    audit(db, "sdlc.story.revise", SafetyClass.FILE_MODIFICATION, "ok", f"{story.key} version {version_no}", p.id)
    db.commit()
    return story_out(db, story)


@router.post("/projects/{project_id}/risks", response_model=RiskOut, status_code=201)
def create_risk(project_id: str, body: RiskIn, db: DB):
    p = project_to_change(db, project_id)
    if p.lifecycle_type == "engineering":
        raise HTTPException(409, "Structured software risks belong to software or hybrid projects")
    risk = Risk(project_id=p.id, key=_next_key(db, Risk, p.id, "RISK"), title=body.title,
                description=body.description.strip(), likelihood=body.likelihood, impact=body.impact,
                mitigation=body.mitigation.strip(), owner_role=body.owner_role.strip(), status="open")
    db.add(risk)
    db.flush()
    audit(db, "sdlc.risk.create", SafetyClass.FILE_MODIFICATION, "ok", risk.key, p.id)
    db.commit()
    return risk_out(db, risk)


@router.get("/projects/{project_id}/risks", response_model=list[RiskOut])
def list_risks(project_id: str, db: DB):
    project_or_404(db, project_id)
    return [risk_out(db, r) for r in db.scalars(select(Risk).where(Risk.project_id == project_id).order_by(Risk.key))]


@router.patch("/risks/{risk_id}", response_model=RiskOut)
def update_risk(risk_id: str, body: RiskPatch, db: DB):
    risk = db.get(Risk, risk_id)
    if not risk:
        raise HTTPException(404, "Risk not found")
    project_to_change(db, risk.project_id)
    changes = body.model_dump(exclude_none=True, exclude={"reason"})
    was_high = risk.impact == "high"
    for field, value in changes.items():
        if isinstance(value, str):
            value = value.strip()
        setattr(risk, field, value)
    settled = ("status" in changes or "impact" in changes) and (
        risk.status in ("accepted", "closed") if risk.impact == "high" else was_high)
    if settled and not body.reason:
        raise HTTPException(422, "Say why this high risk is accepted, closed or lowered")
    if body.reason and not settled:
        raise HTTPException(422, "A reason belongs to a high risk that is accepted, closed or lowered")
    if settled:
        db.add(RiskDecision(risk_id=risk.id, status=risk.status, impact=risk.impact, reason=body.reason, decided_by=actor(db)))
    risk.updated_at = now()
    audit(db, "sdlc.risk.update", SafetyClass.FILE_MODIFICATION, "ok",
          f"{risk.key}: {risk.status}, impact {risk.impact}. {body.reason}" if settled else risk.key, risk.project_id)
    db.commit()
    return risk_out(db, risk)


@router.post("/projects/{project_id}/adrs", response_model=AdrOut, status_code=201)
def create_adr(project_id: str, body: AdrIn, db: DB):
    p = project_to_change(db, project_id)
    if p.lifecycle_type == "engineering":
        raise HTTPException(409, "Architecture decision records belong to software or hybrid projects")
    if body.key:
        key = body.key
        versions = list(db.scalars(select(ArchitectureDecision.version).where(
            ArchitectureDecision.project_id == p.id, ArchitectureDecision.key == key)))
        version = (max(versions) + 1) if versions else 1
    else:
        key = _next_key(db, ArchitectureDecision, p.id, "ADR")
        version = 1
    adr = ArchitectureDecision(project_id=p.id, key=key, version=version, title=body.title,
                               context=body.context.strip(), decision=body.decision.strip(),
                               consequences=body.consequences.strip(), status="proposed", created_by=actor(db))
    db.add(adr)
    db.flush()
    audit(db, "sdlc.adr.create", SafetyClass.FILE_MODIFICATION, "ok", f"{key} version {version}", p.id)
    db.commit()
    return adr_out(adr)


@router.get("/projects/{project_id}/adrs", response_model=list[AdrOut])
def list_adrs(project_id: str, db: DB):
    project_or_404(db, project_id)
    rows = db.scalars(select(ArchitectureDecision).where(ArchitectureDecision.project_id == project_id)
                      .order_by(ArchitectureDecision.key, ArchitectureDecision.version))
    return [adr_out(a) for a in rows]


@router.post("/adrs/{adr_id}/decide", response_model=AdrOut)
def decide_adr(adr_id: str, body: AdrDecisionIn, db: DB):
    adr = db.get(ArchitectureDecision, adr_id)
    if not adr:
        raise HTTPException(404, "Architecture decision not found")
    project_to_change(db, adr.project_id)
    if adr.status != "proposed":
        raise HTTPException(409, "This architecture decision was already decided")
    if body.accept and db.scalar(select(ArchitectureDecision.id).where(
            ArchitectureDecision.project_id == adr.project_id, ArchitectureDecision.key == adr.key,
            ArchitectureDecision.version > adr.version, ArchitectureDecision.status == "accepted")):
        raise HTTPException(409, "A newer version of this decision is already accepted")
    adr.status = "accepted" if body.accept else "rejected"
    adr.decided_by = actor(db)
    adr.decided_at = now()
    if body.accept:
        for old in db.scalars(select(ArchitectureDecision).where(
                ArchitectureDecision.project_id == adr.project_id, ArchitectureDecision.key == adr.key,
                ArchitectureDecision.id != adr.id, ArchitectureDecision.status == "accepted",
                ArchitectureDecision.version < adr.version)):
            old.status = "superseded"
    audit(db, "sdlc.adr.decide", SafetyClass.FILE_MODIFICATION, "ok",
          f"{adr.key} version {adr.version}: {adr.status}. {body.reason.strip()}", adr.project_id)
    db.commit()
    return adr_out(adr)


@router.post("/projects/{project_id}/milestones", response_model=MilestoneOut, status_code=201)
def create_milestone(project_id: str, body: MilestoneIn, db: DB):
    p = project_to_change(db, project_id)
    if p.lifecycle_type == "engineering":
        raise HTTPException(409, "Software milestones belong to software or hybrid projects")
    ms = Milestone(project_id=p.id, stage_code=body.stage_code, name=body.name,
                   description=body.description.strip(), status="planned")
    db.add(ms)
    db.flush()
    audit(db, "sdlc.milestone.create", SafetyClass.FILE_MODIFICATION, "ok", ms.name, p.id)
    db.commit()
    return milestone_out(ms)


@router.get("/projects/{project_id}/milestones", response_model=list[MilestoneOut])
def list_milestones(project_id: str, db: DB):
    project_or_404(db, project_id)
    rows = db.scalars(select(Milestone).where(Milestone.project_id == project_id).order_by(Milestone.created_at,
                                                                                           Milestone.id))
    return [milestone_out(m) for m in rows]


@router.patch("/milestones/{milestone_id}", response_model=MilestoneOut)
def update_milestone(milestone_id: str, body: MilestonePatch, db: DB):
    ms = db.get(Milestone, milestone_id)
    if not ms:
        raise HTTPException(404, "Milestone not found")
    project_to_change(db, ms.project_id)
    changes = body.model_dump(exclude_none=True)
    if "stage_code" in changes and changes["stage_code"] is not None and changes["stage_code"] not in domain.STAGE_CODES:
        raise HTTPException(422, "Unknown stage code")
    for field, value in changes.items():
        setattr(ms, field, value.strip() if isinstance(value, str) else value)
    ms.updated_at = now()
    audit(db, "sdlc.milestone.update", SafetyClass.FILE_MODIFICATION, "ok", ms.name, ms.project_id)
    db.commit()
    return milestone_out(ms)


@router.post("/stage-visits/{visit_id}/start", response_model=StageOut)
def start_visit(visit_id: str, db: DB):
    visit = db.get(StageVisit, visit_id)
    if not visit:
        raise HTTPException(404, "Stage visit not found")
    project_to_change(db, visit.project_id)
    if visit.status != "planned":
        raise HTTPException(409, "Only a planned stage can be started")
    if visit.stage_code != domain.STAGE_CODES[0]:
        raise HTTPException(409, "This stage opens when the stage before it has passed")
    visit.status = "active"
    visit.entered_at = now()
    audit(db, "sdlc.stage.start", SafetyClass.FILE_MODIFICATION, "ok", visit.stage_code, visit.project_id)
    db.commit()
    return _stage_visit_out(db, visit)


@router.post("/stage-visits/{visit_id}/evaluate-gate", response_model=StageOut)
def evaluate_stage_gate(visit_id: str, body: GateIn, db: DB):
    visit = db.get(StageVisit, visit_id)
    if not visit:
        raise HTTPException(404, "Stage visit not found")
    project_to_change(db, visit.project_id)
    if visit.status in ("planned", "passed", "returned", "cancelled"):
        raise HTTPException(409, "This stage visit cannot be evaluated in its current state")
    if body.approve and body.evidence != _digest(_inputs(db, visit)):
        raise HTTPException(409, "Records changed since you opened this page. Load it again and read it before you approve")
    gate = evaluate_gate(db, visit, body.approve, body.qa_reviewed, body.reason)
    audit(db, "sdlc.gate.evaluate", SafetyClass.FILE_MODIFICATION, "ok" if gate.outcome == "passed" else "note",
          f"{visit.stage_code}: {gate.outcome}", visit.project_id)
    db.commit()
    return _stage_visit_out(db, visit)


@router.post("/stage-visits/{visit_id}/transition", response_model=StageOut)
def transition_visit(visit_id: str, body: TransitionIn, db: DB):
    visit = db.get(StageVisit, visit_id)
    if not visit:
        raise HTTPException(404, "Stage visit not found")
    project_to_change(db, visit.project_id)
    if visit.status in ("planned", "cancelled"):
        raise HTTPException(409, "Start this stage before moving from it")
    transition, target = _visit_transition(db, visit, body.kind, body.target_stage, body.reason, actor(db))
    audit(db, "sdlc.stage.transition", SafetyClass.FILE_MODIFICATION, "ok",
          f"{visit.stage_code} -> {target.stage_code} ({transition.kind})", visit.project_id)
    db.commit()
    return _stage_visit_out(db, target)


# --- trace links ---

def _target(db: Session, project_id: str, kind: str, ident: str, version: int | None):
    allowed = {"requirement": Requirement, "acceptance_criterion": AcceptanceCriterion, "user_story": UserStory,
               "risk": Risk, "architecture_decision": ArchitectureDecision, "milestone": Milestone,
               "artifact": Artifact, "test_run": TestRun}
    if kind not in allowed:
        raise HTTPException(422, f"Unsupported trace target type: {kind}")
    row = db.get(allowed[kind], ident)
    if not row:
        raise HTTPException(422, "Trace link target does not exist")
    if kind == "acceptance_criterion":
        req_version = db.get(RequirementVersion, row.requirement_version_id)
        req = db.get(Requirement, req_version.requirement_id) if req_version else None
        if not req or req.project_id != project_id:
            raise HTTPException(422, "Trace link target belongs to another project")
        if version is not None and version != req_version.version:
            raise HTTPException(422, "Trace link version does not match the acceptance criterion")
        return row, req_version.version
    if getattr(row, "project_id", None) != project_id:
        raise HTTPException(422, "Trace link target belongs to another project")
    if kind in ("requirement", "user_story"):
        if version is not None and version != row.current_version:
            raise HTTPException(422, "Trace link version is not the current record version")
        return row, row.current_version
    if kind == "architecture_decision":
        if version is not None and version != row.version:
            raise HTTPException(422, "Trace link version does not match the decision record")
        return row, row.version
    if version is not None:
        raise HTTPException(422, "This target type does not take a version")
    return row, None


LINK_RULES = {
    "verifies": {("test_run", "requirement"), ("test_run", "acceptance_criterion")},
    "satisfies": {("user_story", "requirement")},
    "derives_from": {("requirement", "user_story")},
    "affects": {("architecture_decision", "requirement"), ("risk", "requirement")},
    "supersedes": {("architecture_decision", "architecture_decision")},
}


@router.post("/projects/{project_id}/trace-links", response_model=TraceLinkOut, status_code=201)
def create_trace_link(project_id: str, body: TraceLinkIn, db: DB):
    p = project_to_change(db, project_id)
    if p.lifecycle_type == "engineering":
        raise HTTPException(409, "Trace links belong to software or hybrid projects")
    if body.link_type not in domain.LINK_TYPES:
        raise HTTPException(422, "Unknown link type")
    if (body.from_type, body.to_type) not in LINK_RULES.get(body.link_type, set()):
        raise HTTPException(422,
                           f"Link type '{body.link_type}' is not valid from {body.from_type} to {body.to_type} yet")
    from_row, from_version = _target(db, p.id, body.from_type, body.from_id, body.from_version)
    to_row, to_version = _target(db, p.id, body.to_type, body.to_id, body.to_version)
    if from_row.id == to_row.id:
        raise HTTPException(422, "A record cannot link to itself")
    if body.from_type == "test_run":
        if body.test_name not in {t["name"] for t in from_row.tests}:
            raise HTTPException(422, "Name one of the tests of this run")
    elif body.test_name:
        raise HTTPException(422, "Only a link from a test run names a test")
    if db.scalar(select(TraceLink.id).outerjoin(TraceLinkTest, TraceLinkTest.link_id == TraceLink.id).where(
            TraceLinkTest.test_name.is_not_distinct_from(body.test_name or None),
            TraceLink.project_id == p.id, TraceLink.link_type == body.link_type, TraceLink.retired_at.is_(None),
            TraceLink.from_id == from_row.id, TraceLink.from_version.is_not_distinct_from(from_version),
            TraceLink.to_id == to_row.id, TraceLink.to_version.is_not_distinct_from(to_version))):
        raise HTTPException(409, "This link already exists")
    if body.evidence_artifact_id:
        art = db.get(Artifact, body.evidence_artifact_id)
        if not art or art.project_id != p.id:
            raise HTTPException(422, "Evidence artifact does not belong to this project")
    link = TraceLink(project_id=p.id, from_type=body.from_type, from_id=from_row.id, from_version=from_version,
                     to_type=body.to_type, to_id=to_row.id, to_version=to_version, link_type=body.link_type,
                     creator=actor(db), evidence_artifact_id=body.evidence_artifact_id)
    db.add(link)
    db.flush()
    if body.test_name:
        db.add(TraceLinkTest(link_id=link.id, test_name=body.test_name))
    audit(db, "sdlc.trace.create", SafetyClass.FILE_MODIFICATION, "ok",
          f"{body.from_type} -> {body.to_type}: {body.link_type}", p.id)
    db.commit()
    return link_out(db, link)


@router.get("/projects/{project_id}/trace-links", response_model=list[TraceLinkOut])
def list_trace_links(project_id: str, db: DB, active_only: bool = False):
    project_or_404(db, project_id)
    query = select(TraceLink).where(TraceLink.project_id == project_id).order_by(TraceLink.created_at, TraceLink.id)
    if active_only:
        query = query.where(TraceLink.retired_at.is_(None))
    return [link_out(db, link) for link in db.scalars(query)]


@router.post("/trace-links/{link_id}/retire", response_model=TraceLinkOut)
def retire_trace_link(link_id: str, body: RetireIn, db: DB):
    link = db.get(TraceLink, link_id)
    if not link:
        raise HTTPException(404, "Trace link not found")
    project_to_change(db, link.project_id)
    if link.retired_at:
        raise HTTPException(409, "Trace link is already retired")
    link.retired_at = now()
    link.retired_reason = body.reason.strip()
    audit(db, "sdlc.trace.retire", SafetyClass.FILE_MODIFICATION, "ok", link.retired_reason, link.project_id)
    db.commit()
    return link_out(db, link)
