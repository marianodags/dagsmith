"""Test Engineer and Independent Auditor. Both work from the files on disk, not from what another agent claimed."""
import json
import re
import tempfile
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

from .base import HONESTY, AgentError, Context, Result, Short, Text
from .capabilities import TOOLS_PY
from .firmware import BASE, sha256
from .safety import SafetyClass

CALCULATORS = ("Electrical", "Mechanical", "Robotics", "Vision", "Civil", "Chemical", "Vehicle", "Energy")  # <name>_engineer makes <Name>Calculation


def _on_disk(folder: Path, files: dict[str, str]) -> list[str]:
    """Names of files that are missing or differ from the recorded hash."""
    return [name for name, digest in files.items() if not (folder / name).is_file() or sha256((folder / name).read_bytes()) != digest]


def run_tests(ctx: Context) -> Result:
    firmware = ctx.artifacts["FirmwarePackage"]
    if changed := _on_disk(ctx.folder, firmware["files"]):
        raise AgentError(f"These files changed after the build, so they were not tested: {', '.join(changed)}")
    # Only Dagsmith's own logic runs on this PC. An edited or generated file never does.
    for name in ("include/control.h", "test/test_control.cpp"):
        if firmware["files"][f"firmware/{name}"] != sha256((BASE / name).read_text("utf-8").encode()):
            raise AgentError(f"{name} is not Dagsmith's own version, so it will not run on this computer")
    with tempfile.TemporaryDirectory(prefix="dagsmith-test-") as temp:
        exe = Path(temp) / "test_control.exe"
        built = ctx.tool("Compile logic tests", TOOLS_PY, ["-m", "ziglang", "c++", "-std=c++17", "-O1", str(ctx.folder / "firmware/test/test_control.cpp"), "-o", str(exe)],
                         SafetyClass.BUILD_OPERATION, 600)
        if not built.ok:
            raise AgentError(f"The logic tests did not compile: {built.output[-500:]}")
        ran = ctx.tool("Run logic tests", exe, [], SafetyClass.SOFTWARE_EXECUTION, 60)
    tests = [{"name": name, "passed": word == "PASS"} for word, name in re.findall(r"(?m)^(PASS|FAIL) (.+?)\r?$", ran.output)]
    failed = [t["name"] for t in tests if not t["passed"]]
    if not ran.ok or failed or not tests or "RESULT OK" not in ran.output:
        raise AgentError(f"Logic tests failed: {', '.join(failed) or ran.output[-300:] or 'no result'}")
    limits, pins = firmware["limits"], firmware["pins"]
    run, rest, pump = limits["max_run_seconds"], limits["rest_minutes"], f"GPIO {pins['PIN_PUMP']}"
    bench = [
        ("No power at all: measure resistance between 5 V and GND", "Not a short circuit"),
        ("USB only for the next steps: 5 V supply unplugged, pump's hand switch OFF. Load the firmware, then measure the 3V3 pin", "3.0 to 3.6 V"),
        (f"Press reset and measure {pump}", "Stays near 0 V, and it says the pump is stopped until RUN"),
        ("Send DRY in dry soil and WET in wet soil", "Both saved, and it says calibration is ready"),
        ("Send RUN, then pull the sensor's signal wire off", "Shows CHECK SENSOR within a second. Put the wire back"),
        (f"Keep the sensor dry and wait. The rest time comes first: {rest} min", f"{pump} goes to about 3.3 V for at most {run} s"),
        (f"Send RUN again, wait {rest} min, and send STOP while {pump} is high", "It drops to 0 V at once. Press reset: still STOPPED"),
        ("Send RUN. Unplug USB, connect the 5 V supply, put the pump in a cup of water and turn its hand switch on", f"After {rest} min it pumps for at most {run} s"),
        ("In the next run, turn the hand switch off while it pumps", "Pump stops, the screen stays on. Turn it on again"),
        ("In the next run, feel the transistor and the supply", "Neither is hot. After three runs that do not wet the soil it shows LOCKED: go back to USB, hand switch off, and send RUN"),
        ("Watch the first full day in a real pot", "No leaks, no flooding, soil reaches the wet limit"),
    ]
    return Result({"logic_tests": tests, "files": {k: v for k, v in firmware["files"].items() if k.endswith((".h", "test_control.cpp"))},
                   "not_tested": ["main.cpp was compiled but not run: reading the sensor, driving the pin, the display and the watchdog need a real board",
                                  "The soil in the last test is made up"],
                   "bench_tests": [{"do": d, "expect": e, "result": "not done"} for d, e in bench]}, "logic_tested")


class Verdict(BaseModel):
    id: Short = Field(description="Requirement id, such as R1")
    verdict: Literal["covered", "partly", "not_covered", "needs_physical_test"]
    reason: Text


class Review(BaseModel):
    requirements: list[Verdict] = Field(max_length=40)
    concerns: list[Text] = Field(max_length=10, description="Real gaps or hazards you see. Empty if none")


def audit_facts(folder: Path, artifacts: dict[str, dict]) -> list[dict]:
    """Rechecks that do not use the other agents' own checking code."""
    research, circuit, firmware, tests = (artifacts.get(k) for k in ("ResearchReport", "CircuitDesign", "FirmwarePackage", "TestReport"))
    simulation, software = artifacts.get("SimulationReport"), artifacts.get("SoftwarePackage")
    out = []

    def rule(name, ok, detail):
        out.append({"name": name, "result": "pass" if ok else "fail", "detail": detail})

    if research:
        facts = [f for p in research["parts"] for f in p["facts"].values()]
        missing = [f["meaning"] for f in facts if not f["confirmed"] or not f["quote"]]
        rule("Part numbers have a source line", not missing, f"Unconfirmed: {'; '.join(missing)}" if missing else f"{len(facts)} facts with a quoted line")
    if circuit:
        parts = {c["ref"]: c for c in circuit["components"]}
        ends = {}
        for ref, c in parts.items():
            for pin, net in c["pins"].items():
                ends.setdefault(net, set()).add((ref, pin))
        u1 = parts["U1"]["pins"]
        for ref, m in parts.items():
            if m["kind"] == "motor":
                low = m["pins"]["-"]
                touching = {(parts[r]["kind"], p) for r, p in ends[low]}
                rule("Pump current never passes a controller pin", low not in u1.values() and ("mosfet", "D") in touching, f"The pump returns through {', '.join(sorted(r for r, _ in ends[low] - {(ref, '-')}))}")
                feeds = {parts[r]["kind"] for r, _ in ends[m["pins"]["+"]]}
                rule("The pump has its own hand switch", "switch" in feeds and "supply" not in feeds and "controller" not in feeds, "The pump gets power only through the switch")
                rule("Flyback diode blocks in normal use", any(parts[r]["kind"] == "diode" and p == "K" for r, p in ends[m["pins"]["+"]]) and ("diode", "A") in touching, "Cathode on the pump supply, anode on the switched side")
        grounded = {r for r, _ in ends.get("GND", ())}
        rule("Supply, controller and switch share ground", {"PS1", "U1"} <= grounded and all(r in grounded for r, c in parts.items() if c["kind"] in ("mosfet", "sensor", "display")), f"{len(grounded)} parts on GND")
        if research:
            v = {p["id"]: {k: f["value"] for k, f in p["facts"].items()} for p in research["parts"]}
            worst = v["controller"]["supply_ma"] + 3 * v.get("pump", {}).get("ma", 0) + v.get("oled", {}).get("ma", 0) + v.get("soil_sensor", {}).get("ma", 0)
            rule("Supply current adds up", worst == circuit["supply"]["needs_ma"] and worst < circuit["supply"]["gives_ma"], f"Recalculated {worst} mA of {circuit['supply']['gives_ma']} mA")
    if firmware:
        changed = _on_disk(folder, firmware["files"])
        rule("Firmware files are the ones that were compiled", not changed, f"Changed since: {', '.join(changed)}" if changed else f"{len(firmware['files'])} files match")
        image = folder / firmware["build"]["binary"]
        rule("The compiled file is the recorded one", image.is_file() and sha256(image.read_bytes()) == firmware["build"]["binary_sha256"], firmware["build"]["binary_sha256"][:16])
        header = folder / "firmware/include/config.h"
        defined = dict(re.findall(r"(?m)^#define (\w+) (\d+)", header.read_text("utf-8"))) if header.is_file() else {}
        if circuit:
            wanted = {}
            for net, name in (("SOIL", "PIN_SOIL"), ("PUMP_CTRL", "PIN_PUMP"), ("SDA", "PIN_SDA"), ("SCL", "PIN_SCL")):
                if pin := next((p for p, n in u1.items() if n == net), None):
                    wanted[name] = pin.removeprefix("GPIO")
            rule("Firmware pins match the approved wiring", bool(wanted) and all(defined.get(k) == p for k, p in wanted.items()), ", ".join(f"{k} {p}" for k, p in wanted.items()))
        ms = int(defined.get("MAX_RUN_MS", 0))
        rule("One pump run stays short", 0 < ms <= 120_000, f"{ms / 1000:.0f} s at most")
    if tests and firmware:
        rule("The tested code is the compiled code", all(firmware["files"].get(k) == h for k, h in tests["files"].items()), f"{len(tests['files'])} files compared")
        rule("Every logic test passed", bool(tests["logic_tests"]) and all(t["passed"] for t in tests["logic_tests"]), f"{sum(t['passed'] for t in tests['logic_tests'])} of {len(tests['logic_tests'])}")
    if simulation and firmware:
        rules = [p for s in simulation["scenarios"] for p in s["properties"]]
        rule("The simulated code is the compiled code", all(firmware["files"].get(k) == h for k, h in simulation["files"].items()) and bool(rules) and all(p["passed"] for p in rules),
             f"{len(rules)} rules held in {len(simulation['scenarios'])} situations, with invented soil")
    if software:
        changed = _on_disk(folder, software["files"])
        rule("The PC program is the tested one", not changed, f"Changed since: {', '.join(changed)}" if changed else f"{len(software['files'])} files match")
    return out


def review(ctx: Context) -> Result:
    made = {k: v for k, v in ctx.artifacts.items() if k in ("ResearchReport", "CircuitDesign", "FirmwarePackage", "TestReport", "SimulationReport", "SoftwarePackage")}
    if not made:
        raise AgentError("There is no engineering work to audit yet")
    checks = audit_facts(ctx.folder, made)
    circuit, firmware, tests = made.get("CircuitDesign", {}), made.get("FirmwarePackage", {}), made.get("TestReport", {})
    summary = {
        "parts": [f"{c['ref']} {c['name']}: " + ", ".join(f"{p} to {n}" for p, n in c["pins"].items()) for c in circuit.get("components", [])],
        "datasheet_facts": [f"{p['name']}: {f['meaning']}" + ("" if f["confirmed"] else " (NOT CONFIRMED)") for p in made.get("ResearchReport", {}).get("parts", []) for f in p["facts"].values()],
        "auditor_rule_checks": [f"{c['result']}: {c['name']}. {c['detail']}" for c in checks], "circuit_warnings": circuit.get("warnings", []),
        "not_covered_by_parts": made.get("ResearchReport", {}).get("not_covered", []), "firmware_limits": firmware.get("limits"),
        "firmware_behaviour": ["Waters below dry_percent until wet_percent", "Stops after max_run_seconds, then rests", "Locks after 3 runs that do not help", "After a restart or power cut it rests first. STOP and LOCKED are remembered",
                               "Stops on a sensor fault or the serial command STOP", "Serial commands DRY and WET calibrate the sensor",
                               "Shows moisture and state on serial, and on the display if present", "The pump pin is set low before it becomes an output", "No Wi-Fi, no app, no data logging on the board, no tank level sensing"] if firmware else [],
        "pc_program": made.get("SoftwarePackage", {}).get("purpose", "none"), "simulation_with_invented_soil": made.get("SimulationReport", {}).get("findings", "not run"),
        "logic_tests_passed": [t["name"] for t in tests.get("logic_tests", [])], "physical_tests_done": "none, nothing was built"}
    opinion = ctx.ask(Review, f"{HONESTY} You are the independent auditor. Judge every requirement against the facts given, and trust nothing that is not there. "
                      "Use covered only when the design clearly does it. Use needs_physical_test when only a real test can show it. Use not_covered when nothing does it.",
                      f"{ctx.brief()}\n\nWhat exists:\n{json.dumps(summary, ensure_ascii=False)}")
    given = {v.id: v for v in opinion.requirements}
    wanted = ctx.artifacts.get("EngineeringPlan", {}).get("requirements", [])
    rows = [{"id": r["id"], "text": r["text"], "verdict": given[r["id"]].verdict if r["id"] in given else "not_reviewed",
             "reason": given[r["id"]].reason if r["id"] in given else "The model skipped it"} for r in wanted]
    failed = [c for c in checks if c["result"] == "fail"]
    # A failed calculation can rest on a guessed input, so it is something to read and not a fault in the design.
    sums = [f"{d['name']}, {d['about']}: {c['value']} is {c['is']} {c['unit']}, but must be {c['rule']} {c['limit_is']} {c['unit']}"
            for kind, a in ctx.artifacts.items() if kind.endswith("Calculation") for d in a["calculations"] for c in d["checks"] if c["verdict"] == "fail"]
    planned = {t["agent"] for t in ctx.artifacts.get("EngineeringPlan", {}).get("tasks", [])}
    sums += [f"The {d.lower()} calculations are planned but were not made" for d in CALCULATORS if f"{d.lower()}_engineer" in planned and f"{d}Calculation" not in ctx.artifacts]
    gaps = sum(r["verdict"] in ("not_covered", "not_reviewed") for r in rows)
    end = f". Calculations that failed or are missing: {len(sums)}" * bool(sums) + f". {gaps} of {len(rows)} requirements are not covered or not reviewed" * bool(gaps) + ". Nothing is physically verified"
    return Result({"checks": checks, "requirements": rows, "calculations_failed": sums, "concerns": opinion.concerns,
                   "conclusion": (f"{len(failed)} of {len(checks)} checks found a problem" if failed else f"All {len(checks)} checks passed on paper") + end},
                  "problems_found" if failed else "audited_on_paper")
