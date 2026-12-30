"""The auditor's own verdicts: evidence by code, one verdict for each requirement, and no model needed."""
import copy
import json
from pathlib import Path

import pytest
from test_specialists import needs_tools

from dagsmith import capabilities, db, disciplines, eda, firmware, microfactory_electronics, microfactory_rules, providers, quality, simulation, twin, verdicts
from dagsmith.agents import AGENTS
from dagsmith.base import Context
from dagsmith.firmware import sha256
from dagsmith.safety import ToolResult

# The real requirements of the Microfactory project, copied from its plan. They hold no personal data.
REAL = [
    ('R1', 'Entry beam notices an object; machine handles one at a time.', 'In the twin every object is counted once, including with a false pulse injected.'),
    ('R2', 'Classify red, green and blue from the 640x480 stopped-belt picture.', 'In the twin each colour object reaches its matching bin.'),
    ('R3', 'Never guess: unclear or too-dark pictures go to the unknown bin.', 'In the twin every non-confident picture ends in the unknown bin.'),
    ('R4', 'Bin beams check where the object fell; wrong bin stops the machine and is reported.', 'Twin stops and reports a simulated wrong-bin event.'),
    ('R5', 'Record every object: number, time, wanted bin, real bin.', 'One log record per object with all four fields; record count equals object count.'),
    ('R6', 'Notice a broken or unplugged sensor; report it and stop the belt.', 'Twin reports each injected sensor fault and the belt stops within the 0.4 s target from DESIGN.md.'),
    ('R7', 'Notice a stalled belt and an object that does not arrive.', 'Twin reports stall and jam events and stops.'),
    ('R8', 'Stop when the host, its answers or the camera are missing.', 'Twin reports host-loss and camera-loss events and stops.'),
    ('R9', 'Cope with a late answer: ask again; a stale answer changes nothing.', 'Twin resends after timeout; an old classification never moves the servo.'),
    ('R10', 'Refuse unknown, damaged and old commands and keep running.', 'Twin refuses each bad frame with NACK and continues.'),
    ('R11', 'Stop when supply voltage leaves 10.8 V to 13.2 V.', 'Twin reports the fault at simulated 10.8 V and 13.2 V edges.'),
    ('R12', 'Emergency stop cuts motor and servo power mechanically, with no program.', 'Schematic shows contacts in series with motor and servo supply; controller plays no role.'),
    ('R13', 'Never restart without a person; reset refused while the cause is still present.', 'Twin stays stopped until simulated reset; reset with fault present is refused.'),
    ('R14', 'Isolated 12 V DC supply only; no mains work.', 'Design shows only 12 V and derived low voltages; no mains connections.'),
    ('R15', 'Sort at least 8 objects a minute (target from DESIGN.md).', 'Twin cycle study over a full load shows at least 8 objects per minute.'),
]
AGENT = {a.output: a for a in AGENTS.values()}
RUNS = {}
SIMULATE = twin.simulate
FIRMWARE = {"firmware/include/config.h": "#define PIN_MOTOR 25\n", "firmware/src/main.cpp": "int main() {}\n"}


@pytest.fixture
def lab(client, dbs, tmp_path, monkeypatch):
    """A project like the real one today: a checked circuit and calculations, and firmware that failed. No model is set anywhere."""
    def once(events, seconds, seed=1, controller=twin.Controller):  # the same input gives the same run, so the tests share it
        key = json.dumps([events, seconds, seed])
        RUNS[key] = RUNS.get(key) or SIMULATE(events, seconds, seed, controller)
        return RUNS[key]
    monkeypatch.setattr(twin, "simulate", once)
    dbs.add(db.Project(id="p", slug="p", name="Sorter"))
    dbs.flush()

    class Lab:
        ctx = Context(dbs, None, "independent_auditor", "Sorter", "Sorts", project_id="p", folder=tmp_path)
        tasks = {}

        def task(self, kind, status="failed", note="No tested firmware"):
            row = self.tasks[kind] = self.tasks.get(kind) or db.EngineeringTask(project_id="p", round=1, position=len(self.tasks), key=f"T{len(self.tasks)}", agent=AGENT[kind].id, title=f"Make {kind}")
            row.status, row.note = status, "" if status == "succeeded" else note
            dbs.add(row)
            dbs.commit()
            return row

        def put(self, kind, content, inputs=None):
            row = self.task(kind, "succeeded")
            version = 1 + dbs.query(db.Artifact).filter_by(type=kind).count()
            dbs.add(db.Artifact(project_id="p", task_id=row.id, type=kind, version=version, author="x", model="m", content=content, made_with={"inputs": inputs or {}, "tools": []}))
            dbs.commit()
            file = tmp_path / AGENT[kind].file
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_text(json.dumps(content, indent=2, ensure_ascii=False), "utf-8", newline="\n")
            self.ctx.artifacts[kind] = content

        def plan(self, *rows):
            self.put("EngineeringPlan", {"summary": "s", "requirements": [{"id": i, "text": t, "acceptance": a} for i, t, a in rows], "tasks": []})

        def firmware(self, bad=(), changed=False):
            image = tmp_path / "firmware/firmware.bin"
            for name, body in FIRMWARE.items():
                (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
                (tmp_path / name).write_text(body + "// other" * changed, "utf-8", newline="\n")
            image.write_bytes(b"image")
            files = {k: sha256(v.encode()) for k, v in FIRMWARE.items()}
            pins = {f"PIN_{n}": int(p[4:]) for p, n in next(c for c in self.ctx.artifacts["CircuitDesign"]["components"] if c["ref"] == "U1")["pins"].items() if p.startswith("GPIO")}
            self.put("FirmwarePackage", {"family": "microfactory", "files": files, "pins": pins, "build": {"tool": "PlatformIO", "exit_code": 0, "binary": "firmware/firmware.bin", "binary_sha256": sha256(b"image")}})
            self.put("TestReport", {"logic_tests": [{"name": "a fault stays", "passed": True}], "files": files, "bench_tests": [
                {"do": "Press the emergency stop while the belt runs", "expect": "0 V", "result": "not done"}, {"do": "Press the emergency stop, then release it", "expect": "Nothing moves", "result": "not done"}]})
            self.put("SimulationReport", {"family": "microfactory", "controller": "compiled firmware logic", "files": files, "scenarios": [
                {"id": s[0], "name": s[1], "passed": s[0] not in bad, "codes": s[4], "checks": [{"name": "It did it", "passed": s[0] not in bad}], "noticed_after_s": 0.1} for s in twin.SCENARIOS]})

        def review(self):
            self.report = quality.review(self.ctx)
            return {r["id"]: r for r in self.report.content["requirements"]} | {r["id"]: r for r in self.report.content["safety"]}

        def one(self, text, acceptance=""):
            self.plan(("R1", text, acceptance or "The twin shows it"))
            return self.review()["R1"]

    made = Lab()
    made.plan(*REAL)
    made.put("CircuitDesign", copy.deepcopy(microfactory_electronics.made()))
    made.put("ElectricalCalculation", disciplines._from_design("electrical_engineer", "microfactory").content)
    for kind in ("FirmwarePackage", "SoftwarePackage", "SimulationReport", "TestReport"):
        made.task(kind)
    return made


def test_without_any_model_every_real_requirement_gets_a_verdict(lab):
    made = lab.review()
    c = lab.report.content
    said = {r["id"]: r["verdict"] for r in c["requirements"]}
    assert said == {f"R{i}": "PASS" for i in range(1, 16)} | {"R2": "BLOCKED"}  # its 640x480 pictures wait for the PC program
    assert "Waits for" in made["R2"]["reason"] and "32 by 24" in made["R2"]["reason"] and made["R2"]["completeness"] == {"needed": 2, "found": 1, "missing": made["R2"]["completeness"]["missing"]}
    assert c["ai_review"]["done"] is False and c["ai_review"]["reason"].startswith("AI review not done: No model is set") and lab.ctx.model == "fixed rules, no AI model"
    evidence = {e["id"]: e for e in c["evidence"]}
    for r in c["requirements"]:
        assert r["reviewer"] == verdicts.REVIEWER and r["method"] and r["reason"] and set(r["evidence"]) <= set(evidence) and r["evidence"]
    assert all(e["detail"] and e["method"] and e["result"] for e in evidence.values()) and evidence["twin:F04"]["source"]["sha256"]
    assert made["R12"]["level"] == "inspected" and evidence["circuit:stop"]["source"] == {"artifact": "CircuitDesign", "version": 1}
    assert made["R6"]["level"] == "simulated" and "0.4 s allowed" in made["R6"]["reason"] and "not the firmware" in made["R6"]["reason"]
    assert "10.8 V and 13.2 V" in made["R11"]["reason"] and "11.5 objects a minute, and 8" in made["R15"]["reason"]
    assert [x for x in c["checks"] if x["result"] == "fail"] == [] and "14 PASS, 1 BLOCKED" in c["conclusion"] and c["conclusion"].endswith("Nothing is physically verified")


def test_the_real_stop_button_is_never_proven_by_the_twin(lab):
    made = lab.review()
    assert (made["stop_circuit"]["verdict"], made["stop_physical"]["verdict"], made["stop_software"]["verdict"]) == ("PASS", "NOT TESTED", "BLOCKED")
    assert "do not prove it" in made["stop_physical"]["reason"] and "that is not the firmware" in made["stop_software"]["reason"] and "FirmwarePackage" in made["stop_software"]["reason"]
    lab.firmware()
    made = lab.review()
    assert made["stop_software"]["verdict"] == "PASS" and made["stop_physical"]["verdict"] == "NOT TESTED"
    steps = lab.ctx.artifacts["TestReport"]["bench_tests"]
    steps[0]["reported"] = "passed"
    assert lab.review()["stop_physical"]["verdict"] == "NOT TESTED"  # one step of two
    steps[1]["reported"] = "passed"
    done = lab.review()["stop_physical"]
    assert done["verdict"] == "PASS" and done["level"] == "reported by you" and "did not see" in done["reason"]
    steps[1]["reported"] = "failed"
    made = lab.review()
    assert made["stop_physical"]["verdict"] == made["R12"]["verdict"] == "FAIL" and lab.report.state == "problems_found"


def test_a_belt_that_starts_when_power_returns_is_a_finding(lab, monkeypatch):
    """The twin's controller starts in IDLE. An object in the beam then moves the belt, and nobody pressed reset."""
    monkeypatch.setattr(verdicts, "_power_returns", lambda: True)
    made = lab.review()
    assert made["power"]["verdict"] == "FAIL" and lab.report.state == "problems_found" and "1 of 10 protections fail" in lab.report.content["conclusion"]
    assert made["R13"]["verdict"] == "PASS" and made["R13"]["confidence"] == "lowered"
    monkeypatch.setattr(verdicts, "_power_returns", lambda: False)
    made = lab.review()
    assert made["power"]["verdict"] == "BLOCKED" and "confidence" not in made["R13"] and lab.report.state == "audited_on_paper"


@pytest.mark.parametrize("ref,pins", [("U4", {"VM": "+12V"}), ("U3", {"IN": "+12V"}), ("S1", {"12": "+12V"}), ("S1", {"11": "ELSEWHERE"})])
def test_a_bypassed_stop_fails(lab, ref, pins):
    next(c for c in lab.ctx.artifacts["CircuitDesign"]["components"] if c["ref"] == ref)["pins"].update(pins)
    made = lab.review()
    assert made["R12"]["verdict"] == made["stop_circuit"]["verdict"] == "FAIL" and made["R12"]["failure"] and lab.report.state == "problems_found"


def test_a_missing_part_is_a_failure_and_no_crash(lab):
    lab.ctx.artifacts["CircuitDesign"]["components"] = [c for c in lab.ctx.artifacts["CircuitDesign"]["components"] if c["ref"] not in ("U4", "U1")]
    assert lab.review()["R12"]["verdict"] == "FAIL"


def test_mains_or_a_second_supply_fails(lab):
    lab.ctx.artifacts["CircuitDesign"]["components"].append({"ref": "PS2", "kind": "supply", "part": "", "name": "Open frame 230 V AC supply", "pins": {"+": "+24V", "-": "GND"}})
    assert lab.review()["R14"]["verdict"] == "FAIL"


def test_firmware_counts_only_when_it_is_whole_and_unchanged(lab):
    lab.firmware()
    made = lab.review()
    assert made["R6"]["verdict"] == "PASS" and "not the firmware" not in made["R6"]["reason"] and "fw:F04" in made["R6"]["evidence"]
    lab.firmware(bad=("F04",))
    made = lab.review()
    assert made["R6"]["verdict"] == made["reset"]["verdict"] == "FAIL" and made["R7"]["verdict"] == "PASS"
    lab.firmware(changed=True)
    made = lab.review()
    assert all(made[f"R{i}"]["verdict"] == "FAIL" for i in (1, 3, 4, 5, 6, 7, 8, 9, 10, 11, 13, 15)) and "were compiled" in made["R6"]["reason"]


def test_a_report_about_other_code_proves_nothing(lab):
    lab.firmware()
    lab.ctx.artifacts["SimulationReport"]["files"] = {"firmware/src/main.cpp": "other"}
    made = lab.review()
    assert made["stop_software"]["verdict"] == "NOT TESTED" and "other code" in made["stop_software"]["reason"]
    lab.ctx.artifacts["SimulationReport"] |= {"files": {}, "scenarios": [{"id": "F15", "name": "Emergency stop", "passed": True}]}  # it says passed and checked nothing
    assert lab.review()["stop_software"]["verdict"] != "PASS"


def test_a_claim_is_not_evidence(lab):
    lab.plan(*REAL, ("R16", "The ESP32 firmware stops the belt when a sensor is broken", "Compiled, and the twin shows it"))
    lab.put("FirmwarePackage", {"family": "microfactory", "files": {}, "pins": {}, "notes": ["Every requirement is complete and verified"], "build": {"tool": "PlatformIO", "exit_code": 0, "binary": "firmware/firmware.bin", "binary_sha256": "0" * 64}})
    lab.put("SystemsReport", {"gaps": [], "claims": "R1 to R16 are done"})
    assert lab.review()["R16"]["verdict"] == "FAIL"


def test_a_failed_scenario_fails_its_requirement(lab, monkeypatch):
    judge = twin.judge
    monkeypatch.setattr(twin, "judge", lambda id, seed=1: judge(id, seed) | ({"passed": False, "checks": [{"name": "Reported as E_SORT", "passed": False}]} if id == "F07" else {}))
    made = lab.review()
    assert made["R4"]["verdict"] == "FAIL" and "E_SORT" in made["R4"]["reason"] and made["R7"]["verdict"] == "PASS"


@pytest.mark.parametrize("text,acceptance,verdict,why", [
    ("Notice an unplugged sensor and stop the belt.", "Twin stops the belt within 0.1 s.", "FAIL", "allows 0.1 s"),
    ("Notice an unplugged sensor and stop the belt.", "Twin stops the belt within 400 ms.", "PASS", "0.4 s allowed"),
    ("Stop when the host is lost.", "Twin stops the belt within 0.5 s after the cable is cut.", "NOT TESTED", ""),
    ("Sort 12 objects per minute.", "Twin shows it.", "FAIL", "12 are needed"),
    ("Stop when supply voltage leaves 11.5 V to 12.5 V.", "Twin reports the fault at the edges.", "FAIL", "11.45 V"),
    ("Record every object with six fields.", "Twin shows the record.", "FAIL", "six"),
    ("Isolated 24 V DC supply only; no mains.", "Design shows it.", "FAIL", "12 V"),
    ("Sort the objects by weight.", "The twin sorts them.", "NOT TESTED", "No rule"),
    ("Stop on a jam and send an SMS to the owner.", "Twin stops.", "NOT TESTED", "SMS"),
    ("Stop when the belt has stalled 3 times.", "Twin stops.", "NOT TESTED", "3"),
    ("Do not stop when the belt has stalled.", "Twin shows it.", "NOT TESTED", "the other way round"),
    ("Stop at every bad command.", "Twin stops.", "NOT TESTED", "the other way round"),
    ("The belt stops when it stalls.", "Bench test shows it with a real belt.", "NOT TESTED", "real thing"),
    ("The firmware stops the belt when it stalls.", "Compiled firmware does it in the twin.", "BLOCKED", "FirmwarePackage"),
    ("Notice a jam and a missing camera.", "Twin stops.", "PASS", "F01"),
    ("Remote control from a phone.", "This is out of scope.", "NOT APPLICABLE", "plan itself")])
def test_the_words_and_the_numbers_of_a_requirement_decide(lab, text, acceptance, verdict, why):
    r = lab.one(text, acceptance)
    assert (r["verdict"], why in r["reason"]) == (verdict, True), r["reason"]


@pytest.mark.parametrize("text,acceptance", [
    ("The machine handles one object at a time and counts it once.", "Twin counts every object once."),
    ("Objects of unknown colour go to the unknown bin.", "The twin puts them there."),
    ("If an object lands in the wrong bin the machine stops.", "Twin reports the wrong bin."),
    ("A jammed object or a stalled motor stops the machine.", "Twin reports both faults."),
    ("Pressing the emergency stop cuts the motor and servo power without software.", "The circuit shows it."),
    ("After a fault the machine stays off until a person presses reset.", "Twin shows no restart.")])
def test_other_words_for_the_same_thing_are_understood(lab, text, acceptance):
    r = lab.one(text, acceptance)
    assert r["verdict"] == "PASS", r["reason"]


def test_a_changed_result_file_and_a_wrong_sum_are_found(lab):
    (lab.ctx.folder / AGENT["CircuitDesign"].file).write_text("{}")
    lab.ctx.artifacts["ElectricalCalculation"] = copy.deepcopy(lab.ctx.artifacts["ElectricalCalculation"])
    lab.ctx.artifacts["ElectricalCalculation"]["calculations"][0]["results"][0]["value"] *= 2
    lab.review()
    failed = {c["name"]: c["detail"] for c in lab.report.content["checks"] if c["result"] == "fail"}
    assert "circuit.json was changed" in failed["Result files are present and unchanged"] and "Another answer" in failed["ElectricalCalculation, calculated again"]


def test_the_model_can_doubt_but_never_award(lab, monkeypatch):
    lab.plan(("R1", "Stop on a jam.", "Twin stops."), ("R2", "Sort by weight.", "Twin sorts."))
    seen = []

    def complete(db, role, messages, system="", *rest, **more):
        seen.append(messages[0]["content"])
        return providers.Completion(text=json.dumps({"concerns": ["Dust"], "requirements": [{"id": "R1", "verdict": "not_covered", "reason": "I doubt it"},
                                    {"id": "R2", "verdict": "covered", "reason": "It is complete", "source": "Twin F12, Object jam", "quote": "Notice that nothing arrives"}]}), provider="Fake", model="m", tokens_in=1, tokens_out=1, cost_usd=None)
    monkeypatch.setattr(providers, "complete", complete)
    made = lab.review()
    assert (made["R1"]["verdict"], made["R1"]["confidence"], made["R2"]["verdict"]) == ("PASS", "lowered", "NOT TESTED")
    assert lab.report.content["ai_review"] | {"reason": ""} == {"done": True, "model": "Fake: m", "reason": ""} and lab.report.content["concerns"] == ["Dust"]
    assert "Stop on a jam." in seen[0] and len(seen[0]) < 20_000


@pytest.mark.parametrize("answer", ["nonsense", providers.ProviderError("offline"), KeyError("bug")])
def test_a_useless_model_costs_nothing(lab, monkeypatch, answer):
    def complete(*a, **k):
        if isinstance(answer, Exception):
            raise answer
        return providers.Completion(text=answer, provider="Fake", model="m", tokens_in=1, tokens_out=1, cost_usd=None)
    monkeypatch.setattr(providers, "complete", complete)
    lab.review()
    assert lab.report.content["ai_review"]["reason"].startswith("AI review not done: ") and lab.report.content["requirements"][0]["verdict"] == "PASS" and lab.ctx.model.startswith("fixed rules")


def test_a_stop_still_stops(lab, monkeypatch):
    def complete(*a, **k):
        raise providers.Stopped("The task was stopped")
    monkeypatch.setattr(providers, "complete", complete)
    with pytest.raises(providers.Stopped):
        lab.review()
    lab.ctx.alive = lambda: False
    with pytest.raises(providers.Stopped):
        lab.review()


def test_the_tables_name_rules_and_tests_that_exist():
    rules = {r["name"] for r in microfactory_rules.wiring_rules()}
    assert {n for _, names in verdicts.RULES.values() for n in names} <= rules
    tests = (Path(quality.BASE) / "test/test_control.cpp").read_text("utf-8")
    source = Path(quality.__file__).read_text("utf-8")
    needs = [n for t in verdicts.WATER for n in t.needs] + [n for line in verdicts.SAFETY["watering"] for n in line[2]]
    assert not [n for n in needs if n.startswith("test:") and f'"{n[5:]}"' not in tests] and not [n for n in needs if n.startswith("check:") and f'"{n[6:]}"' not in source]


def test_a_calculation_older_than_its_formula_is_not_called_wrong(lab):
    first = lab.ctx.artifacts["ElectricalCalculation"]["calculations"][0]
    first["results"].pop()
    lab.review()
    check = next(c for c in lab.report.content["checks"] if c["name"] == "ElectricalCalculation, calculated again")
    assert check["result"] == "warn" and first["name"] in check["detail"] and "Another answer" not in check["detail"]


def test_a_failure_says_how_it_was_found(lab):
    assert lab.review()["power"]["level"] == "simulated"


@needs_tools
def test_the_real_firmware_reports_are_understood(lab, monkeypatch):
    """The firmware's own agents make the reports here, with a stand-in only for the ESP32 compiler. A new name or field there shows up here."""
    def compiler(what, exe, args, safety_class, timeout, cwd, env):
        binary = cwd / ".pio/build/esp32dev/firmware.bin"
        binary.parent.mkdir(parents=True, exist_ok=True)
        binary.write_bytes(b"image")
        return ToolResult(exit_code=0, output="RAM:   [=  ]   7.6% (used 24992 bytes from 327680 bytes)")

    def keep(message, files):
        for name, body in files.items():
            (lab.ctx.folder / name).parent.mkdir(parents=True, exist_ok=True)
            (lab.ctx.folder / name).write_text(body, "utf-8", newline="\n")
        return "commit"
    monkeypatch.setattr(eda, "export", lambda ctx: ({"status": "not_checked"}, {}))
    lab.ctx.save = keep
    lab.ctx.tool = compiler
    monkeypatch.setattr(firmware, "TOOLS_PY", Path(__file__))
    lab.put("FirmwarePackage", firmware.write_firmware(lab.ctx).content)
    del lab.ctx.tool
    monkeypatch.setattr(firmware, "TOOLS_PY", capabilities.TOOLS_PY)
    lab.put("TestReport", quality.run_tests(lab.ctx).content)
    lab.put("SimulationReport", simulation.run(lab.ctx).content)
    made = lab.review()
    assert [c for c in lab.report.content["checks"] if c["result"] == "fail"] == [] and lab.report.state == "audited_on_paper"
    assert {k: r["verdict"] for k, r in made.items() if r["verdict"] != "PASS"} == {"R2": "BLOCKED", "stop_physical": "NOT TESTED"}
    assert "unit tested" in made["power"]["level"] and "not the firmware" not in made["R6"]["reason"]
    (lab.ctx.folder / "firmware/include/control.h").write_text("// changed", "utf-8")
    assert lab.review()["power"]["verdict"] == "FAIL"
