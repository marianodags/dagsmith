"""Project portfolios assembled from saved records, with a study view."""
from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import select
from sqlalchemy.orm import Session
from typing import Annotated

from .db import (ArchitectureDecision, Artifact, BenchResult, Project, Requirement, TestRun, session)
from .research_notes import ResearchNote
from .software_report import line

router = APIRouter()
DB = Annotated[Session, Depends(session)]


def portfolio(db: Session, project: Project) -> dict:
    sections, study = [], []
    artifacts = {}
    for a in db.scalars(select(Artifact).where(Artifact.project_id == project.id)
                        .order_by(Artifact.version.desc(), Artifact.created_at.desc())):
        artifacts.setdefault(a.type, a)

    def ref(a):
        return f"{a.type} v{a.version} · {a.state} · {a.id}"

    def add(title, lines, source, explanation=None):
        sections.append({"title": title, "lines": [str(x) for x in lines] or ["No records available."], "source": source})
        if explanation:
            study.append({"topic": title, "explanation": explanation, "source": source})

    add("Project proposal", [project.description or "No project description recorded."], f"Project {project.id}",
        "Use the project description to identify the problem and intended outcome. Missing details need a proposal from the author.")
    if plan := artifacts.get("EngineeringPlan"):
        add("Engineering proposal", [plan.content.get("summary") or "No summary recorded."], ref(plan))
    reqs = db.scalars(select(Requirement).where(Requirement.project_id == project.id).order_by(Requirement.key)).all()
    from .sdlc import requirement_out
    specs = [requirement_out(db, r) for r in reqs]
    plan_requirements = plan.content.get("requirements", []) if plan else []
    add("Technical specification", [*(f"{r.key} v{r.current_version} ({r.status}): {r.title} — {r.description}" for r in specs),
                                     *(f"{r.get('id', '')}: {r.get('text', '')} · Acceptance: {r.get('acceptance', '')}"
                                       for r in plan_requirements)], "Project requirements" + (f" · {ref(plan)}" if plan else ""))
    decisions = db.scalars(select(ArchitectureDecision).where(ArchitectureDecision.project_id == project.id)
                           .order_by(ArchitectureDecision.key, ArchitectureDecision.version)).all()
    example = max(decisions, key=lambda d: d.created_at) if decisions else None
    add("Architecture and decisions", [f"{d.key} v{d.version} ({d.status}): {d.title}. {d.decision}. Consequences: {d.consequences}"
                                       for d in decisions], "Architecture decision records",
        "Recorded decisions connect the chosen approach to its consequences. " +
        (f"{example.key}: {example.context} Decision: {example.decision} Consequences: {example.consequences}"
         if example else "No decision context recorded."))
    research = artifacts.get("ResearchReport")
    if research:
        parts = research.content.get("parts", [])
        add("Component selection", [f"{p.get('name', '')}: {p.get('note') or 'No rationale recorded.'}" for p in parts], ref(research),
            "Selection rationale comes from the research record. " + " ".join(str(p.get('note', '')) for p in parts if p.get('note'))[:2000])
        sources = research.content.get("sources", [])
        if sources:
            add("Component source records", [f"{s.get('id', '')}: {s.get('url', '')} · saved {s.get('saved_at') or 'not recorded'}"
                                               for s in sources], ref(research))
    circuit = artifacts.get("CircuitDesign")
    if circuit:
        c = circuit.content
        nets = ", ".join(f"{w.get('net', '')} joins {', '.join(w.get('joins', []))}" for w in c.get("wiring", []))
        add("Circuit and bill of materials", [*(f"{p.get('ref', '')}: {p.get('name', '')}" for p in c.get("components", [])),
            *(f"{w.get('net', '')}: {', '.join(w.get('joins', []))}" for w in c.get("wiring", [])),
            *(f"Recorded warning: {w}" for w in c.get("warnings", []))], ref(circuit),
            "The recorded nets describe which terminals share a connection. " +
            (f"In this design, {nets[:2000]}. " if nets else "No net connections are recorded. ") +
            "Compare the net names with the component pin labels. This describes the design record only.")
    firmware, software = artifacts.get("FirmwarePackage"), artifacts.get("SoftwarePackage")
    if firmware:
        c = firmware.content
        pins = ", ".join(f"{k}: {v}" for k, v in c.get("pins", {}).items())
        add("Firmware design", [f"Board: {c.get('board', 'not recorded')}", f"Pin mapping: {pins or 'not recorded'}",
                                *[f"{k}: {v}" for k, v in c.get("limits", {}).items()]], ref(firmware),
            f"The firmware record maps signals to board pins: {pins}. " + str(c.get("limits", {}).get("why", ""))
            if pins else "No firmware pin mapping is recorded. Compare the firmware and circuit records when available.")
    files = []
    for a in (firmware, software):
        if a:
            files += [f"{name} · SHA-256 {sha}" for name, sha in a.content.get("files", {}).items()]
    add("Source files", files, "; ".join(ref(a) for a in (firmware, software) if a) or "No source artifact")
    if software:
        c = software.content
        study.append({"topic": "Firmware and host communication", "source": ref(software),
                      "explanation": " ".join(str(c[k]) for k in ("purpose", "reads") if c.get(k)) or "No communication description recorded."})
    tests = db.scalars(select(TestRun).where(TestRun.project_id == project.id).order_by(TestRun.started_at, TestRun.id)).all()
    add("Test and validation records", [f"Run {r.id} · commit {r.commit_sha} · {r.state}" for r in tests], "Stored test runs",
        "A run records the result for its stated commit. Review the linked requirement and test procedure before drawing conclusions.")
    report = artifacts.get("TestReport")
    if report:
        c = report.content
        add("Recorded test procedures", [*(f"{x.get('do', '')} · expected: {x.get('expect', '')} · reported: {x.get('result', '')}"
                                             for x in c.get("bench_tests", [])),
            *(f"Logic test {x.get('name', '')}: {'reported pass' if x.get('passed') else 'reported fail'}" for x in c.get("logic_tests", [])),
            *(f"Not tested: {x}" for x in c.get("not_tested", []))], ref(report))
        for b in db.scalars(select(BenchResult).where(BenchResult.artifact_id == report.id).order_by(BenchResult.at, BenchResult.id)):
            add("Recorded bench observation", [f"Item {b.item}: {b.result}. {b.note}" +
                (f" · {b.value} {b.unit}" if b.value is not None else "")], f"User record {b.id} · {ref(report)}")
    if simulation := artifacts.get("SimulationReport"):
        c = simulation.content
        add("Simulation record", [str(c.get("simulated_logic") or "No logic summary recorded."),
                                  *c.get("findings", [])], ref(simulation))
    if audit := artifacts.get("AuditReport"):
        c = audit.content
        add("Validation report", [str(c.get("conclusion") or "No conclusion recorded."),
                                  *(f"{x.get('name', '')}: {x.get('result', '')} · {x.get('detail', '')}"
                                    for x in c.get("checks", []))], ref(audit))
    notes = db.scalars(select(ResearchNote).where(ResearchNote.project_id == project.id)
                       .order_by(ResearchNote.created_at, ResearchNote.id)).all()
    add("Research sources", [f"{n.title} · {n.url or 'local document ' + str(n.document_id)} · {n.retrieved_on} · "
                               f"{n.verification} · {n.claim}" for n in notes], "Project research notes")
    add("Demonstration and presentation guide", ["Introduce the project problem and requirements.",
        "Show the recorded architecture and design decisions.", "Review available test results and their scope.",
        "State remaining limitations and identify the next evidence needed."], "Suggested presentation outline",
        "Use the recorded evidence to support each statement. A demonstration is a plan until a result is recorded.")
    return {"project_id": project.id, "project_name": project.name, "sections": sections, "study": study,
            "notice": "This portfolio summarizes stored records. Generated, compiled, simulated and physical results have different meanings. No new tests or measurements were performed."}


@router.get("/projects/{project_id}/portfolio")
def get_portfolio(project_id: str, db: DB):
    project = db.get(Project, project_id)
    if not project:
        raise HTTPException(404, "Project not found")
    return portfolio(db, project)


@router.get("/projects/{project_id}/portfolio/markdown")
def download_portfolio(project_id: str, db: DB):
    data = get_portfolio(project_id, db)
    out = [f"# Engineering portfolio — {line(data['project_name'])}", "", data['notice'], ""]
    for section in data['sections']:
        out += [f"## {section['title']}", "", *(f"- {line(x)}" for x in section['lines']),
                f"Source: {line(section['source'])}", ""]
    out += ["## Study guide", ""]
    for item in data['study']:
        out += [f"### {item['topic']}", line(item['explanation']), f"Source: {line(item['source'])}", ""]
    return Response("\n".join(out), media_type="text/markdown", headers={"Content-Disposition": 'attachment; filename="engineering-portfolio.md"'})
