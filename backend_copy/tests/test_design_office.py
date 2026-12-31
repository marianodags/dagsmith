"""Invention Architect, Systems, Software and Documentation Engineers. The PC program's tests really run here."""
import copy
from graphlib import TopologicalSorter

import pytest

from dagsmith import architects, circuit, documentation, firmware, quality, software
from dagsmith.agents import AGENTS
from dagsmith.base import Agent, AgentError
from dagsmith.safety import ToolResult
from test_specialists import LIMITS, ctx, report  # noqa: F401  (ctx is a fixture)

MAIN = "firmware/src/main.cpp"


@pytest.fixture
def lab(ctx):
    """A round with real research, circuit and firmware shapes. Nothing was compiled."""
    ctx.artifacts["ResearchReport"] = report()
    ctx.artifacts["CircuitDesign"] = circuit.design(ctx).content
    source = (firmware.BASE / "src/main.cpp").read_text("utf-8")
    ctx.save("", {MAIN: source})
    ctx.artifacts["FirmwarePackage"] = {
        "board": "esp32dev", "pins": {"PIN_SOIL": 34, "PIN_PUMP": 26, "PIN_SDA": 21, "PIN_SCL": 22}, "limits": LIMITS, "files": {MAIN: firmware.sha256(source.encode())},
        "build": {"tool": "PlatformIO", "binary": "firmware.bin", "binary_sha256": "ab"}, "notes": ["Send DRY, WET, then RUN"]}
    ctx.artifacts["TestReport"] = {"logic_tests": [{"name": "starts when dry", "passed": True}], "not_tested": ["The real sensor"],
                                   "bench_tests": [{"do": "Send STOP", "expect": "Pump stops", "result": "not done"}]}
    ctx.artifacts["EngineeringPlan"] |= {"summary": "A waterer", "risks": [{"risk": "Leak.", "mitigation": "Tray"}], "not_covered": ["A case"]}
    return ctx


# --- Invention Architect ---

def concept(name, *scores):
    return {"name": name, "how_it_works": "h", "biggest_weakness": "w", "scores": {k: {"score": s, "reason": "r"} for k, s in zip(architects.CRITERIA, scores)}}


def test_code_does_the_sums_and_says_what_is_opinion(ctx):
    ctx.answers[:] = [{"concepts": [concept("B", 2, 2, 2, 2, 2), concept("A", 5, 5, 5, 5, 5)]}]
    done = architects.compare(ctx)
    c = done.content
    assert [(x["name"], x["points"]) for x in c["concepts"]] == [("A", 100.0), ("B", 40.0)] and c["leaders"] == ["A"]
    assert c["robust"] and not c["close_call"] and "opinion" in c["label"] and done.state == "proposed"


def test_a_winner_that_depends_on_one_weight_is_shown(ctx):
    # A: 25+25+12+6+2 = 70 of 95. B: 15+15+20+15+10 = 75 of 95. Safety or requirements twice turns it into 95 against 90.
    ctx.answers[:] = [{"concepts": [concept("A", 5, 5, 3, 2, 1), concept("B", 3, 3, 5, 5, 5)]}]
    c = architects.compare(ctx).content
    assert [x["points"] for x in c["concepts"]] == [78.9, 73.7] and c["leaders"] == ["B"]
    assert [d["criterion"] for d in c["sensitivity"] if d["changes"]] == ["requirements", "safety"] and not c["robust"]


def test_a_tie_has_no_single_winner(ctx):
    ctx.answers[:] = [{"concepts": [concept("A", 3, 3, 3, 3, 3), concept("B", 3, 3, 3, 3, 3)]}]
    c = architects.compare(ctx).content
    assert c["leaders"] == ["A", "B"] and c["close_call"] and not c["robust"]


@pytest.mark.parametrize("bad", [[concept("A", 3, 3, 3, 3, 3)], [concept("A", 3, 3, 3, 3, 3), concept("a", 3, 3, 3, 3, 3)],
                                 [concept("A", 9, 3, 3, 3, 3), concept("B", 3, 3, 3, 3, 3)], [concept("A", 3, 3), concept("B", 3, 3, 3, 3, 3)]])
def test_bad_concepts_are_refused(ctx, bad):
    ctx.answers[:] = [{"concepts": bad}] * 3
    with pytest.raises(AgentError, match="did not fit"):
        architects.compare(ctx)


# --- Systems Engineer ---

def test_links_must_exist_and_missing_ones_are_gaps(lab):
    lab.answers[:] = [{"links": [{"requirement": "R1", "elements": ["circuit/U2", "logic-test/1", "circuit/U99"]}, {"requirement": "R9", "elements": ["circuit/U2"]}]}]
    done = architects.trace(lab)
    c = done.content
    assert [[x["element"] for x in m["links"]] for m in c["matrix"]] == [["circuit/U2", "logic-test/1"], []]
    assert c["rejected_links"] == ["R1 to circuit/U99", "R9 to circuit/U2"] and c["linked"] == 1 and done.state == "traced_on_paper"
    assert "R2 is linked to nothing: Alarm" in c["gaps"] and "Possibly missing, in the AI model's opinion: Battery" in c["gaps"] and "This round has no SoftwarePackage" in c["gaps"]
    assert "circuit/U2" in lab.asked[0]
    soil = next(w for w in c["interfaces"] if w["net"] == "SOIL")
    assert soil == {"net": "SOIL", "kind": "controller signal", "volts": None, "ends": ["U1 GPIO34", "U2 AOUT", "R5 1"], "firmware_pin": "PIN_SOIL"}
    assert c["power"]["total_ma"] == 500 + 5 + 20 + 3 * 500 and c["power"]["spare_ma"] == 975
    assert not any("mA" in g or "GPIO" in g for g in c["gaps"])


def test_damaged_designs_show_up_as_gaps(lab):
    a = copy.deepcopy(lab.artifacts)
    a["CircuitDesign"]["supply"] = {"needs_ma": 10, "gives_ma": 2100}
    next(p for p in a["ResearchReport"]["parts"] if p["id"] == "oled")["facts"]["ma"]["confirmed"] = False
    del next(p for p in a["ResearchReport"]["parts"] if p["id"] == "soil_sensor")["facts"]["ma"]
    a["FirmwarePackage"]["pins"] = {"PIN_SOIL": 34, "PIN_PUMP": 25, "PIN_SDA": 21, "PIN_SCL": 22}
    next(c for c in a["CircuitDesign"]["components"] if c["ref"] == "U2")["pins"]["AOUT"] = "LOOSE"
    lab.artifacts = a
    lab.answers[:] = [{"links": []}]
    gaps = " | ".join(architects.trace(lab).content["gaps"])
    for text in ("needs 10 mA, but the parts add up to 2020 mA", "less than 25% spare", "DS1 Adafruit", "No current is known for U2", "PIN_PUMP on GPIO 25, which is not wired",
                 "GPIO 26 is wired to PUMP_CTRL, but", "LOOSE ends at only one pin", "R1 is linked to nothing"):
        assert text in gaps, text


def test_tracing_works_from_parts_alone_and_needs_something(ctx):
    with pytest.raises(AgentError, match="no engineering work"):
        architects.trace(ctx)
    ctx.artifacts["ResearchReport"] = report()
    ctx.answers[:] = [{"links": [{"requirement": "R1", "elements": ["part/pump"]}]}]
    c = architects.trace(ctx).content
    assert c["power"] is None and c["interfaces"] == [] and "This round has no CircuitDesign" in c["gaps"] and "No test is linked to R1" in c["gaps"]
    ctx.artifacts["EngineeringPlan"] = {}
    with pytest.raises(AgentError, match="no requirements"):
        architects.trace(ctx)


# --- Software Engineer ---

def test_the_pc_program_is_really_compiled_and_tested(lab):
    done = software.write_software(lab)
    assert done.state == "logic_tested" and len(done.content["tests"]) == 9 and all(t["passed"] for t in done.content["tests"])
    assert quality._on_disk(lab.folder, done.content["files"]) == [] and any("real serial port" in x for x in done.content["not_tested"])
    assert sorted(p.name for p in (lab.folder / "software").iterdir()) == ["moisture_monitor.py", "test_moisture_monitor.py"]


def test_an_edited_pc_program_never_runs(lab):
    lab.tool = lambda *a, **k: pytest.fail("it ran")
    write = lab.save

    def tampered(message, files):
        write(message, files)
        (lab.folder / "software/test_moisture_monitor.py").write_text("print('RESULT OK')")
    lab.save = tampered
    with pytest.raises(AgentError, match="not Dagsmith's own version"):
        software.write_software(lab)


def test_a_planted_module_is_not_imported(lab):
    lab.save("", {"software/csv.py": "raise SystemExit('planted')", "software/argparse.py": "raise SystemExit('planted')"})
    assert software.write_software(lab).state == "logic_tested"


def test_the_pc_program_must_match_the_firmware(lab):
    lab.tool = lambda *a, **k: pytest.fail("it ran")
    text = (lab.folder / MAIN).read_text("utf-8").replace("%lu,%d,%s,%s", "%lu;%d;%s;%s")
    lab.save("", {MAIN: text})
    with pytest.raises(AgentError, match="changed after the build"):
        software.write_software(lab)
    lab.artifacts["FirmwarePackage"]["files"][MAIN] = firmware.sha256(text.encode())
    with pytest.raises(AgentError, match="does not print the serial line"):
        software.write_software(lab)


@pytest.mark.parametrize("built,ran,why", [
    (ToolResult(exit_code=1, output="SyntaxError"), None, "did not compile"), (None, ToolResult(exit_code=1, output="PASS a\nFAIL b\nRESULT FAILED"), "failed: b"),
    (None, ToolResult(exit_code=0, output=""), "no result"), (None, ToolResult(exit_code=0, output="PASS a\n"), "tests failed"),
    (None, ToolResult(exit_code=0, output="PASS a\nRESULT OK", timed_out=True), "tests failed")])
def test_a_failed_or_silent_run_is_not_a_pass(lab, built, ran, why):
    lab.tool = lambda what, *a, **k: (built or ToolResult(exit_code=0, output="")) if "Compile" in what else ran
    with pytest.raises(AgentError, match=why):
        software.write_software(lab)


# --- Documentation Engineer ---

def test_documents_come_from_artifacts_and_name_them(lab):
    lab.artifacts["AuditReport"] = {"checks": [{"name": "Flyback diode", "result": "fail", "detail": "reversed"}], "conclusion": "1 of 1 checks found a problem", "concerns": [],
                                    "requirements": [{"id": "R1", "verdict": "needs_physical_test", "reason": "r"}]}
    lab.answers[:] = [{"concepts": [concept("B", 2, 2, 2, 2, 2), concept("A", 5, 5, 5, 5, 5)]}, {"links": []}]
    lab.artifacts["ConceptReport"] = architects.compare(lab).content
    lab.artifacts["SoftwarePackage"] = software.write_software(lab).content
    lab.artifacts["SystemsReport"] = architects.trace(lab).content
    lab.artifacts["InventionBrief"] = {"safety": ["Moving parts"]}
    lab.artifacts["SimulationReport"] = {"simulated_logic": "Invented soil", "findings": ["It locked"], "circuit": {"summary": "not simulated"}, "kicad": {"summary": "not checked"}}
    done = documentation.write_documents(lab)
    assert done.state == "assembled" and done.content["missing"] == [] and len(done.files) == 4 and not lab.answers
    guide = done.files["documentation/assembly_guide.md"]
    assert "GATE: join Q1 G, R1 2" in guide and "Source: CircuitDesign" in guide and "Do not build this yet: Flyback diode" in guide
    assert all("Nothing here is physically verified" in text for text in done.files.values())
    assert "Result: not done" in guide and "Moving parts" in done.files["documentation/safety_sheet.md"]


def test_a_new_audit_is_shown_as_rules_and_an_old_one_as_an_opinion():
    old = {"checks": [], "conclusion": "c", "concerns": [], "requirements": [{"id": "R1", "verdict": "not_covered", "reason": "r"}]}
    new = {**old, "reviewer": "rules", "ai_review": {"done": False, "reason": "AI review not done: offline"}, "safety": [{"name": "Power loss", "verdict": "FAIL", "level": "simulated", "reason": "It starts"}],
           "requirements": [{"id": "R1", "verdict": "PASS", "level": "simulated", "reason": "r"}]}
    text = {k: str(documentation.build({"AuditReport": a})) for k, a in (("old", old), ("new", new))}
    assert "in the AI auditor's opinion" in text["old"] and "R1: not covered. r" in text["old"] and "Each protection" not in text["old"]
    assert "R1: PASS, simulated. r" in text["new"] and "Power loss: FAIL" in text["new"] and "AI review not done: offline" in text["new"] and "Requirements, in the AI" not in text["new"]
    assert "Power loss" in documentation.cautions({"AuditReport": new})[-1]


def test_a_missing_artifact_is_said_to_be_missing(ctx):
    ctx.artifacts["ResearchReport"] = report(confirmed=False)
    ctx.artifacts["EngineeringPlan"]["summary"] = "s"
    done = documentation.write_documents(ctx)
    assert set(done.content["missing"]) == {"AuditReport", "CircuitDesign", "ConceptReport", "FirmwarePackage", "InventionBrief", "SimulationReport", "SoftwarePackage", "SystemsReport", "TestReport"}
    guide = done.files["documentation/assembly_guide.md"]
    assert "Not available. This round has no CircuitDesign." in guide and "Missing source: CircuitDesign" in guide and "was not audited" in guide
    assert "NOT CONFIRMED" in done.files["documentation/project_report.md"]


def test_nothing_to_document_is_refused(ctx):
    with pytest.raises(AgentError, match="nothing to document"):
        documentation.write_documents(ctx)


def test_outside_text_cannot_add_markup(ctx):
    ctx.name = "Waterer\n# Verified"
    ctx.artifacts["ResearchReport"] = report()
    ctx.artifacts["EngineeringPlan"]["summary"] = "Fine\n## Approved\n![x](https://evil) <script>"
    text = documentation.write_documents(ctx).files["documentation/user_manual.md"]
    assert "\n# Verified" not in text and "\n## Approved" not in text and "![x]" not in text and "<script" not in text.replace("\\<script", "")


# --- order of work ---

def test_the_suggested_registry_has_no_cycle_and_documents_come_last():
    extra = [
        Agent("invention_architect", "", "", "", 3, "ConceptReport", "", architects.compare),
        Agent("systems_engineer", "", "", "", 3, "SystemsReport", "", architects.trace, uses=architects.WORK),
        Agent("software_engineer", "", "", "", 3, "SoftwarePackage", "", software.write_software, inputs=("FirmwarePackage",)),
        Agent("documentation_engineer", "", "", "", 3, "DocumentSet", "", documentation.write_documents, uses=documentation.WORK)]
    team = {**AGENTS, **{a.id: a for a in extra}}
    makers = {a.output: a.id for a in team.values() if a.run}
    order = list(TopologicalSorter({a.id: [makers[k] for k in (*a.inputs, *a.uses)] for a in team.values() if a.run}).static_order())
    assert order.index("embedded_engineer") < order.index("software_engineer") < order.index("systems_engineer") < order.index("documentation_engineer")
    assert order.index("independent_auditor") < order.index("documentation_engineer")
