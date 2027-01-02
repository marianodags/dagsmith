"""Local software handoff from recorded SDLC evidence. No tools are run."""
from sqlalchemy import select
from sqlalchemy.orm import Session

from .db import ArchitectureDecision, ChangeProposal, Project, Release, TestRun


def line(value) -> str:
    """Keep user-entered text on one Markdown line."""
    return " ".join(str(value or "").split()).replace("\\", "\\\\").replace("`", "\\`").replace("[", "\\[").replace("]", "\\]").replace("<", "\\<").replace(">", "\\>")


def render(db: Session, project: Project, requirements: list, brief) -> str:
    out = [f"# Software handoff — {line(project.name)}", "",
           f"Project: {project.id} · Lifecycle: {project.lifecycle_type} · Type: {project.project_type or 'unspecified'}", "",
           "This is a snapshot of recorded project data. Test outcomes and release manifests are historical records. No tests or release file checks were run for this export.", "", "## Product brief"]
    if brief:
        out += [f"Version {brief.version} · {line(brief.status)}", f"Problem: {line(brief.problem)}", f"Scope: {line(brief.scope)}"]
    else:
        out.append("No product brief recorded.")
    out += ["", "## Requirements"]
    for req in requirements:
        out += [f"- {line(req.key)} v{req.current_version} · {line(req.status)} · {line(req.priority)} · {line(req.title)}",
                f"  - {line(req.description)}"]
        out += [f"  - Criterion ({line(c.verification_method)}): {line(c.text)}" for c in req.acceptance_criteria]
    if not requirements:
        out.append("No requirements recorded.")
    out += ["", "## Architecture decisions"]
    decisions = db.scalars(select(ArchitectureDecision).where(ArchitectureDecision.project_id == project.id)
                           .order_by(ArchitectureDecision.key, ArchitectureDecision.version)).all()
    out += [f"- {line(d.key)} v{d.version} · {line(d.status)} · {line(d.title)} — {line(d.decision)}" for d in decisions]
    if not decisions:
        out.append("No architecture decisions recorded.")
    out += ["", "## Code proposals"]
    changes = db.scalars(select(ChangeProposal).where(ChangeProposal.project_id == project.id)
                         .order_by(ChangeProposal.created_at, ChangeProposal.id)).all()
    for c in changes:
        out += [f"- {line(c.title)} · {line(c.status)} · ID {c.id}",
                f"  - Base: {line(c.base_sha)} · Commit: {line(c.commit_sha)}",
                "  - Linked requirements: " + (", ".join(f"{line(r.get('key'))} v{line(r.get('version'))}" for r in c.requirements) or "none")]
        out += [f"  - {line(f.get('action'))}: {line(f.get('path'))}" for f in c.files]
    if not changes:
        out.append("No code proposals recorded.")
    out += ["", "## Test runs"]
    runs = db.scalars(select(TestRun).where(TestRun.project_id == project.id)
                      .order_by(TestRun.started_at, TestRun.id)).all()
    for r in runs:
        out.append(f"- {r.id} · Commit {line(r.commit_sha)} · {line(r.state)} · {r.started_at.isoformat()}")
    if not runs:
        out.append("No test runs recorded.")
    out += ["", "## Release records"]
    releases = db.scalars(select(Release).where(Release.project_id == project.id)
                          .order_by(Release.created_at, Release.id)).all()
    for r in releases:
        out += [f"- {line(r.version)} · {line(r.channel)} · Commit {line(r.commit_sha)}",
                f"  - Test run: {r.test_run_id} · Release ID: {r.id}", f"  - Notes: {line(r.notes)}"]
    if not releases:
        out.append("No releases recorded.")
    return "\n".join(out) + "\n"
