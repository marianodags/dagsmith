"""The Microfactory's electronics as the specialists hand them over, and as one of Dagsmith's own designs."""
import copy

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from test_specialists import ctx  # noqa: F401, the scripted model

from dagsmith import architects, circuit, config, eda, firmware, microfactory_electronics as own, microfactory_rules, quality, reference, research
from dagsmith.base import AgentError
from dagsmith.microfactory_circuit import WIRING
from dagsmith.safety import run_tool


def tool(what, exe, args, safety_class, timeout, **options):
    return run_tool(exe, args, safety_class=safety_class, timeout=timeout, **options)


@pytest.fixture
def found():
    """A research report whose every quoted line was found."""
    parts, docs = own.catalogue()
    return {"family": "microfactory", "blocks": [], "sources": [], "not_covered": ["Wi-Fi"], "parts": [{"id": i, "name": n, "block": b, "note": note, "facts": {
        k: {"meaning": m, "value": v, "confirmed": bool(pattern), "source": docs[d], "page": page, "quote": "q" if pattern else ""} for k, (m, v, d, page, pattern) in facts.items()}} for i, (n, b, note, facts) in parts.items()]}


# --- research ---

def test_every_quoted_line_is_found_by_its_own_pattern_and_nothing_else(tmp_path):
    parts, docs = own.catalogue()
    pages = {url: tmp_path / f"{i}.html" for i, url in enumerate(docs)}
    for url, page in pages.items():
        quotes = [f["quote"].replace("|", " ") for p in microfactory_rules.PARTS for f in p["facts"] if f["confirmed"] and f.get("url", p["url"]) == url]
        page.write_text("<p>" + "</p>\n<p>".join(q.replace("&", "&amp;").replace("<", "&lt;") for q in quotes) + "</p>", "utf-8")
    checked, sources = research.check_parts(list(parts), lambda url: (pages[url], True), parts, docs)
    said = {p["id"]: [f["confirmed"] for f in p["facts"]] for p in microfactory_rules.PARTS}
    assert not [s for s in sources if s["error"]] and {p["id"]: [f["confirmed"] for f in p["facts"].values()] for p in checked} == said
    empty = tmp_path / "empty.html"
    empty.write_text("<p>Nothing here</p>", "utf-8")
    assert not any(f["confirmed"] for p in research.check_parts(list(parts), lambda url: (empty, True), parts, docs)[0] for f in p["facts"].values())


def test_a_sorting_machine_gets_the_complete_design_and_nothing_is_mixed_in(ctx, monkeypatch):  # noqa: F811
    def offline(url):
        raise httpx.ConnectError("no internet")
    monkeypatch.setattr(research.check_parts, "__defaults__", (offline, *research.check_parts.__defaults__[1:]))
    ctx.answers = [{"blocks": [{"id": "sorting_machine", "why": "It sorts"}, {"id": "water_pump", "why": "No"}], "not_covered": ["A camera"]}]
    made = research.research(ctx)
    c = made.content
    assert c["family"] == "microfactory" and [b["id"] for b in c["blocks"]] == ["sorting_machine"] and "A camera" in c["not_covered"] and any("water pump" in x for x in c["not_covered"])
    assert {p["id"] for p in c["parts"]} == {p["id"] for p in microfactory_rules.PARTS} and made.state == "partly_confirmed" and all(s["error"] for s in c["sources"])


# --- the circuit ---

def test_the_electronics_engineer_hands_over_the_checked_wiring(ctx, found):  # noqa: F811
    ctx.artifacts = {"ResearchReport": found, "EngineeringPlan": {"requirements": []}}
    made = circuit.design(ctx)
    c = made.content
    assert made.state == "static_checked" and c["family"] == "microfactory" and len(c["components"]) == len(WIRING) and not [x for x in c["checks"] if x["result"] == "fail"]
    assert "Wi-Fi" in c["not_covered"] and c["supply"]["needs_ma"] < c["supply"]["gives_ma"] and "Not simulated, not built" in made.files["electronics/wiring.md"]
    assert architects.power_budget(c, found)[0]["total_ma"] == c["supply"]["needs_ma"]
    ctx.artifacts["CircuitDesign"] = {**c, "family": "rocket"}  # a machine that nobody wrote a program for
    with pytest.raises(AgentError, match="no tested firmware"):
        firmware.write_firmware(ctx)


def test_a_broken_rule_stops_the_hand_over(ctx, found, monkeypatch):  # noqa: F811
    monkeypatch.setattr(microfactory_rules, "wiring_rules", lambda *_: [{"name": "The stop cuts the motor", "passed": False, "detail": "It does not"}])
    ctx.artifacts = {"ResearchReport": found}
    with pytest.raises(AgentError, match="The stop cuts the motor"):
        circuit.design(ctx)


# --- the auditor, with code of its own ---

def audited(wires):
    facts = quality.audit_facts(None, {"CircuitDesign": {"family": "microfactory", "components": wires}})
    return [f["name"] for f in facts if f["result"] == "fail"]


def wires(ref=None, **pins):
    made = copy.deepcopy(WIRING)
    if ref:
        next(c for c in made if c["ref"] == ref)["pins"].update(pins)
    return made


@pytest.mark.parametrize("change,rule", [
    ({}, None),
    ({"ref": "U3", "IN": "+12V"}, "The emergency stop takes the power from everything that moves"),
    ({"ref": "U4", "VM": "+12V"}, "The emergency stop takes the power from everything that moves"),
    ({"ref": "U2", "IN": "VJACK"}, "The fuse is the only way in"),
    ({"ref": "U1", "GPIO33": "+12V"}, "No controller pin touches a power wire"),
    ({"ref": "M2", "G": "NOWHERE"}, "Supply, controller and drivers share ground")])
def test_the_auditor_finds_a_dangerous_wire(change, rule):
    change = dict(change)
    assert audited(wires(change.pop("ref", None), **change)) == ([rule] if rule else [])


# --- as a design ---

def test_the_design_is_complete_and_served_without_running_anything(client, monkeypatch, tmp_path):
    monkeypatch.setattr(config, "DATA", tmp_path)
    monkeypatch.setattr("dagsmith.safety._contained", lambda *a, **k: pytest.fail("A program was started"))
    app = FastAPI()
    app.include_router(reference.router)
    api = TestClient(app)
    d = api.get("/electronics/reference/microfactory").json()
    assert d["calculations"] and d["simulations"] and d["bom"] and all(b["status"] == "not_run" for b in d["bench"]) and api.get("/electronics/reference/nothing").status_code == 404
    known = {id for id, *_ in own.checks()}
    assert all(r["checks"] and set(r["checks"]) <= known for r in d["requirements"])
    names = {b["id"] for b in d["blocks"]["blocks"]}
    assert all({a, b} <= names for a, b, _ in d["blocks"]["links"])
    reference._save({"id": "a", "design": "microfactory", "created_at": "2026-01-01T00:00:00Z", "state": "done", "items": []})
    reference._save({"id": "b", "created_at": "2026-01-01T00:00:00Z", "state": "done", "items": []})  # from before there were two
    assert [[r["id"] for r in api.get(f"/electronics/reference/{n}/builds").json()] for n in ("microfactory", "power-supply")] == [["a"], ["b"]]


@pytest.mark.live
@pytest.mark.skipif(eda.find("kicad").status != "available", reason="KiCad is not installed")
def test_live_kicad_checks_and_prints_the_schematic():
    good, detail, _ = reference.kicad_check(own.circuit())(tool)
    assert good, detail
    made = eda.drawing(tool, own.circuit())
    assert made["schematic.pdf"].startswith(b"%PDF") and '(paper "A1")' in made["circuit.kicad_sch"]
