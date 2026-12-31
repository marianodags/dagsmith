"""Documentation Engineer: puts this round's results into four documents.

No model writes here. Every line comes from an artifact, every section names it, and a missing one is said to be missing.
"""
import re

from .base import AgentError, Context, Result

WORK = ("ResearchReport", "CircuitDesign", "FirmwarePackage", "TestReport", "SimulationReport", "SoftwarePackage", "SystemsReport", "ConceptReport", "AuditReport")
NOT_BUILT = "Dagsmith has no record that anyone built or measured this. Nothing here is physically verified."


def flat(text) -> str:
    """One line of plain text. Model and document text must not add headings, links or HTML to a manual."""
    return re.sub(r"([\\`\[\]<>])", r"\\\1", " ".join(str(text).split()))


def section(artifacts: dict, title: str, source: str, lines) -> dict:
    if source not in artifacts:
        return {"title": title, "source": source, "available": False, "lines": [f"Not available. This round has no {source}."]}
    return {"title": title, "source": source, "available": True, "lines": [" ".join(str(x).split()) for x in lines(artifacts[source])] or ["Nothing was recorded."]}


def cautions(artifacts: dict) -> list[str]:
    out = [NOT_BUILT]
    audit = artifacts.get("AuditReport")
    if not audit:
        out.append("This design was not audited. Do not build from this document yet.")
    elif failed := [c["name"] for c in audit["checks"] if c["result"] == "fail"] + [x["name"] for x in audit.get("safety", []) if x["verdict"] == "FAIL"] + [f"requirement {r['id']}" for r in audit["requirements"] if r["verdict"] == "FAIL"]:
        out.append(f"The auditor found problems. Do not build this yet: {'; '.join(failed)}.")
    return out


def limits(f: dict) -> list[str]:
    x = f["limits"]
    if f.get("family") == "microfactory":
        return [f"The belt runs at {x['belt_speed_mm_s']} mm a second", f"It stops when the PC is silent for {x['host_silence_ms']} ms", f"It asks the camera {x['questions_to_the_camera']} times, then stops",
                f"Under {x['sure_percent']}% sure, an object goes to the unknown bin", f"It stops below {x['supply_low_mv'] / 1000:g} V and above {x['supply_high_mv'] / 1000:g} V", x["why"]]
    return [f"Watering starts at {x['dry_percent']}% moisture and stops at {x['wet_percent']}%", f"One pump run lasts at most {x['max_run_seconds']} seconds",
            f"The pump rests {x['rest_minutes']} minutes between runs",
            *([f"It locks after {x['max_daily_seconds']} seconds of pumping in 24 hours, until a person sends RUN"] if "max_daily_seconds" in x else []), f"Why these limits, in the AI model's opinion: {x['why']}"]


def bench(t: dict) -> list[str]:
    return [f"{b['do']}. Expect: {b['expect']}. Result: {b['result']}" for b in t["bench_tests"]]


def facts(r: dict) -> list[str]:
    return [f"{p['name']}: {f['meaning']}. " + (f"Found in {f['source']}" + (f", page {f['page']}" if f["page"] else "") if f["confirmed"] else "NOT CONFIRMED, check it yourself")
            for p in r["parts"] for f in p["facts"].values()]


def passed(tests: list[dict]) -> list[str]:
    return [f"{'Passed' if t['passed'] else 'FAILED'}: {t['name']}" for t in tests]


def checks(x: dict) -> list[str]:
    return [f"{c['result'].upper()}: {c['name']}. {c['detail']}" for c in x["checks"]]


def judged(a: dict) -> list[str]:
    """One line for each requirement. Reports from before the rules judged have a model's opinion here."""
    out = []
    for r in a["requirements"]:
        line = f"{r['id']}: {r['verdict'].replace('_', ' ')}" + (f", {r['level']}" if r.get("level") else "") + f". {r['reason']}"
        if r.get("quote"):
            line += f" Quote from {r['source']}: {r['quote']}"
        out.append(line + (". An AI model or a finding lowers the trust in this" if r.get("confidence") == "lowered" else ""))
    return out + ([a["ai_review"]["reason"]] if "ai_review" in a else [])


def protections(a: dict) -> list[str]:
    return [f"{x['name']}: {x['verdict']}, {x['level']}. {x['reason']}" for x in a.get("safety", [])]


def concepts(c: dict) -> list[str]:
    return [c["label"], *(f"{x['name']}, {x['points']} of 100 points. Weakness: {x['biggest_weakness']}" for x in c["concepts"]),
            f"In front: {', '.join(c['leaders'])}. " + ("A clear lead" if c["robust"] else "Not a clear lead, choose it yourself")]


def library(quoted: dict[str, list[dict]]) -> dict:
    page = lambda q: f", page {q['page']}" if q["page"] else ""
    lines = [" ".join(f"{kind} quotes {q['title']}{page(q)}: \u201c{q['quote']}\u201d. Used for, in the AI model's words: {q['used_for']}".split()) for kind, quotes in quoted.items() for q in quotes]
    return {"title": "Quotes from your own documents", "source": "your library", "available": True,
            "lines": [*lines, "Dagsmith checked that the words are in the document, not that they are true or fit this design."] if lines else ["No specialist quoted your library in this round."]}


def build(artifacts: dict, quoted: dict[str, list[dict]] | None = None) -> list[dict]:
    s = lambda title, source, lines: section(artifacts, title, source, lines)
    missing = s("Possibly missing, in the AI model's opinion", "ResearchReport", lambda r: r["not_covered"])
    by_rules = "reviewer" in artifacts.get("AuditReport", {})
    sorter = artifacts.get("CircuitDesign", {}).get("family") == "microfactory"
    warnings = s("Electrical warnings", "CircuitDesign", lambda c: c["warnings"])
    return [
        {"id": "user_manual", "title": "User manual", "sections": [
            s("What it is meant to do", "EngineeringPlan", lambda p: [p["summary"]]),
            s("Before first use", "FirmwarePackage", lambda f: f["notes"]),
            s("How it works" if sorter else "How it waters", "FirmwarePackage", limits),
            s("PC program", "SoftwarePackage", lambda x: [x["purpose"], *x["usage"]]),
            warnings, missing]},
        {"id": "assembly_guide", "title": "Assembly guide", "sections": [
            warnings,
            s("Parts", "CircuitDesign", lambda c: [f"{x['ref']}: {x['name']}" for x in c["components"]]),
            s("Notes about the parts", "ResearchReport", lambda r: [f"{p['name']}: {p['note']}" for p in r["parts"] if p["note"]]),
            s("Wiring", "CircuitDesign", lambda c: [f"{w['net']}: join {', '.join(w['joins'])}" for w in c["wiring"]]),
            s("Tests for you to do, in this order", "TestReport", bench)]},
        {"id": "safety_sheet", "title": "Safety sheet", "sections": [
            s("Safety topics", "InventionBrief", lambda b: b.get("safety", [])),
            warnings,
            s("Protection in the circuit", "CircuitDesign", lambda c: [f"{x['ref']}: {x['name']}" for x in c["components"] if x["kind"] in ("fuse", "switch", "diode", "power_diode", "stop", "pmos", "zener")]
              + [f"Needs {c['supply']['needs_ma']:.0f} mA at worst on paper. The supply gives {c['supply']['gives_ma']} mA"]),
            s("Limits in the firmware", "FirmwarePackage", limits),
            s("Risks, in the AI model's opinion", "EngineeringPlan", lambda p: [f"{x['risk']} What to do: {x['mitigation']}" for x in p.get("risks", [])]),
            s("Audit checks", "AuditReport", checks),
            *([s("Each protection, judged by Dagsmith's own rules", "AuditReport", protections)] if by_rules else []),
            s("Not tested", "TestReport", lambda t: t["not_tested"])]},
        {"id": "project_report", "title": "Project report", "sections": [
            s("Summary", "EngineeringPlan", lambda p: [p["summary"]]),
            s("Requirements", "EngineeringPlan", lambda p: [f"{r['id']}: {r['text']} Accepted when: {r['acceptance']}" for r in p["requirements"]]),
            s("Concepts compared", "ConceptReport", concepts),
            s("Part numbers and their sources", "ResearchReport", facts),
            library(quoted or {}),
            s("Circuit rules, checked on paper", "CircuitDesign", checks),
            s("Firmware build", "FirmwarePackage", lambda f: [f"{f['build']['tool']} compiled it for {f['board']}. It has never run on a board", f"File {f['build']['binary']}, SHA-256 {f['build']['binary_sha256']}"]),
            s("Firmware logic tests on this computer", "TestReport", lambda t: passed(t["logic_tests"])),
            s("The firmware's logic in the digital twin" if sorter else "Simulation with invented soil", "SimulationReport", lambda x: [x["simulated_logic"], *x["findings"], x["circuit"]["summary"], x["kicad"]["summary"]]),
            s("PC program tests on this computer", "SoftwarePackage", lambda x: passed(x["tests"]) + [f"Not tested: {n}" for n in x["not_tested"]]),
            s("Gaps found by the Systems Engineer", "SystemsReport", lambda x: x["gaps"]),
            s("Audit", "AuditReport", lambda a: [a["conclusion"], *checks(a)]),
            s("Requirements, judged by Dagsmith's own rules" if by_rules else "Requirements, in the AI auditor's opinion", "AuditReport", judged),
            s("Calculations that failed or are missing", "AuditReport", lambda a: a.get("calculations_failed", [])),
            s("Concerns, in the AI auditor's opinion", "AuditReport", lambda a: a["concerns"]),
            s("Tests on the real thing", "TestReport", bench),
            missing,
            s("Work nobody covers", "EngineeringPlan", lambda p: p.get("not_covered", []))]},
    ]


def markdown(name: str, doc: dict) -> str:
    out = [f"# {doc['title']}: {flat(name)}", "", *(f"**{flat(c)}**\n" for c in doc["cautions"])]
    for s in doc["sections"]:
        out += [f"## {s['title']}", "", *(f"- {flat(x)}" for x in s["lines"]), "", f"Source: {s['source']}" if s["available"] else f"Missing source: {s['source']}", ""]
    return "\n".join(out)


def write_documents(ctx: Context) -> Result:
    if not any(k in ctx.artifacts for k in WORK):
        raise AgentError("There is nothing to document yet: this round has no engineering results", "missing_data")
    docs = build(ctx.artifacts, ctx.quoted)
    for d in docs:
        d |= {"file": f"documentation/{d['id']}.md", "cautions": cautions(ctx.artifacts)}
    missing = sorted({s["source"] for d in docs for s in d["sections"] if not s["available"]})
    return Result({"documents": docs, "missing": missing}, "assembled", {d["file"]: markdown(ctx.name, d) for d in docs})
