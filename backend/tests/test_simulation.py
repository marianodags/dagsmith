"""The soil simulation really compiles and runs when the tool environment is there. Most ngspice answers are faked. The live tests use the ngspice library of KiCad."""
import re
from pathlib import Path

import pytest
from test_eda import cap
from test_specialists import built, ctx, needs_tools, part, report  # noqa: F401 (fixtures)

from dagsmith import capabilities, circuit, eda, simulation, toolcheck
from dagsmith.base import AgentError
from dagsmith.firmware import BASE, Limits, config_h, sha256
from dagsmith.safety import SafetyClass, ToolResult, run_tool

PINS = {"PIN_SOIL": 34, "PIN_PUMP": 26, "PIN_SDA": 21, "PIN_SCL": 22}
CONTROL = (BASE / "include/control.h").read_text("utf-8")


def headers(control=CONTROL, **limits):
    chosen = Limits(**({"dry_percent": 30, "wet_percent": 45, "max_run_seconds": 20, "rest_minutes": 10, "max_daily_seconds": 300, "why": "w"} | limits))
    return {"control.h": control, "config.h": config_h(PINS, chosen)}


def scenario(made, name):
    return next(s for s in made["scenarios"] if s["id"] == name)


# --- firmware logic ---

@needs_tools
def test_the_real_logic_runs_and_the_report_is_honest(built, monkeypatch):  # noqa: F811
    monkeypatch.setattr(eda, "find", lambda tool: cap(tool=tool))
    monkeypatch.setattr(simulation, "TOOLS_PY", capabilities.TOOLS_PY)
    done = simulation.run(built)
    made = done.content
    assert done.state == "logic_simulated" and [s["id"] for s in made["scenarios"]] == list(simulation.SCENARIOS)
    assert all(p["passed"] for s in made["scenarios"] for p in s["properties"]) and all(0 < len(s["series"]) <= 201 for s in made["scenarios"])
    for s in made["scenarios"]:
        assert sum(p["pump_s"] for p in s["series"]) == pytest.approx(s["pump_s"], abs=1) and s["longest_s"] <= 20
    assert scenario(made, "pump_blocked")["end"] == "LOCKED" and scenario(made, "sensor_unplugged")["series"][-1]["reading"] is None
    assert "invented soil" in made["simulated_logic"] and "not a simulation of the circuit" in made["simulated_logic"] and len(made["assumptions"]) == 11
    assert not any("locked during normal watering" in f for f in made["findings"])  # slow but useful watering goes on
    assert made["circuit"]["status"] == "not_run" and made["circuit"]["help"] and made["kicad"]["status"] == "not_checked"
    assert set(done.files) == {"simulation/pump_switch.cir", "electronics/kicad/circuit.kicad_sch", "electronics/kicad/circuit.net"}


@needs_tools
@pytest.mark.parametrize("old,new,rule", [
    ("now - startedAt < cfg.maxRunMs", "now - startedAt < cfg.maxRunMs + 1000", "longer than the limit"),
    ("now - startedAt < cfg.maxRunMs", "now < startedAt + cfg.maxRunMs", "clock starts over"),
    ("now - stoppedAt < cfg.restMs", "now - stoppedAt < cfg.restMs / 2", "rests long enough"),
    ("failedRuns >= cfg.maxFailedRuns", "failedRuns > cfg.maxFailedRuns", "too many failed runs"),
    ("dayMs_ >= cfg.maxDayMs", "false", "daily limit in any 24 hours"),
    ("HOURS = 25", "HOURS = 2", "daily limit in any 24 hours"),
    ("if (percent < 0) {", "if (percent < -1) {", "cannot be trusted"),
    ("percent <= cfg.dryPercent", "percent < cfg.wetPercent", "only when the soil reads dry"),
    ("percent <= cfg.dryPercent", "false", "waters when the soil gets dry")])
def test_broken_logic_is_caught(ctx, old, new, rule):  # noqa: F811
    assert old in CONTROL
    with pytest.raises(AgentError, match=rule):
        simulation.simulate(ctx, headers(CONTROL.replace(old, new), max_run_seconds=30, max_daily_seconds=600))  # so a leak reaches the daily limit, and only by adding up many hours


@needs_tools
def test_runs_too_short_to_help_are_reported(ctx):  # noqa: F811
    made = simulation.simulate(ctx, headers(max_run_seconds=2))  # adds 0.7% a run, less than the 2% that counts
    assert scenario(made, "normal")["end"] == "LOCKED"
    assert "locked during normal watering" in simulation.findings(made, {"max_run_seconds": 2, "wet_percent": 45, "max_daily_seconds": 300})[0]


@needs_tools
def test_limits_that_fit_the_soil_do_not_lock(ctx):  # noqa: F811
    made = simulation.simulate(ctx, headers(wet_percent=35, max_run_seconds=60))
    assert scenario(made, "normal")["end"] != "LOCKED" and scenario(made, "normal")["runs"] > 3
    found = simulation.findings(made, {"max_run_seconds": 60, "wet_percent": 35, "max_daily_seconds": 300})
    assert not any("normal watering" in f for f in found) and scenario(made, "fast_drying")["end"] == "LOCKED" and scenario(made, "fast_drying")["pump_s"] <= 300
    assert any(f.startswith("With a leak") for f in found)


def test_edited_firmware_is_never_run(built):  # noqa: F811
    built.tool = lambda *a, **k: pytest.fail("it ran")
    file = built.folder / "firmware/include/control.h"
    file.write_text("int system(const char*);")
    with pytest.raises(AgentError, match="changed after the build"):
        simulation.run(built)
    built.artifacts["FirmwarePackage"]["files"]["firmware/include/control.h"] = sha256(file.read_bytes())
    with pytest.raises(AgentError, match="not Dagsmith's own version"):
        simulation.run(built)
    del built.artifacts["FirmwarePackage"]["files"]["firmware/include/config.h"]
    with pytest.raises(AgentError, match="not the ones that were built"):
        simulation.run(built)


def test_no_compiler_is_said_plainly(ctx, monkeypatch, tmp_path):  # noqa: F811
    monkeypatch.setattr(simulation, "TOOLS_PY", tmp_path / "none")
    with pytest.raises(AgentError, match="not installed"):
        simulation.simulate(ctx, headers())


@pytest.mark.parametrize("ran", [
    ToolResult(exit_code=0, output=""), ToolResult(exit_code=0, output="RESULT OK"), ToolResult(exit_code=0, output="", timed_out=True), ToolResult(exit_code=0, output="SCENARIO other\nRESULT OK"),
    ToolResult(exit_code=0, output="PASS before any scenario"), ToolResult(exit_code=0, output="SCENARIO normal\nP a b c d"), ToolResult(exit_code=0, output="SCENARIO normal\nSTAT nonsense"),
    ToolResult(exit_code=1, output="SCENARIO normal\nFAIL x\nRESULT FAILED")])
def test_strange_output_is_not_a_result(ran):
    with pytest.raises(AgentError):
        simulation.parse(ran)


# --- circuit ---

GOOD = """Note: fake
Index   time            v(low)
0       0.000000e+00    5.000000e+00
  Measurements for Transient Analysis
vds_peak            =  5.431200e+00 at=  6.000100e-03
vds_on              =  6.800000e-02
pin_max             =  1.790000e-02 at=  1.000010e-03
pin_min             =  -1.650000e-02 at=  6.000020e-03
"""


@pytest.fixture
def spice(ctx, monkeypatch):  # noqa: F811
    ctx.artifacts |= {"ResearchReport": report(), "CircuitDesign": circuit.build(report())}
    monkeypatch.setattr(eda, "find", lambda tool: cap("available", "C:/x/ngspice.exe", tool))
    ctx.answer = ToolResult(exit_code=0, output=GOOD)

    def tool(what, exe, args, safety_class, timeout, cwd):
        assert args == ["-n", "-b", "pump_switch.cir"] and (cwd / args[-1]).is_file()
        return ctx.answer
    ctx.tool = tool
    return ctx


def test_ngspice_results_are_checked_against_limits(spice):
    made, _ = simulation.pump_switch(spice)
    assert made["status"] == "ran" and "generic" in made["summary"] and made["values"]["vds_peak"] == 5.4312 and [c["result"] for c in made["checks"]] == ["pass"] * 3


@pytest.mark.parametrize("old,new,why", [("5.431200e+00", "5.4e+02", "voltage peak"), ("-1.65", "-6.5", "gate takes"), ("6.800000e-02", "4.9", "turns on fully")])
def test_a_bad_circuit_result_fails_the_task(spice, old, new, why):
    spice.answer = ToolResult(exit_code=0, output=GOOD.replace(old, new))
    with pytest.raises(AgentError, match=why):
        simulation.pump_switch(spice)


@pytest.mark.parametrize("answer", [
    ToolResult(exit_code=1, output="Error: no such model"), ToolResult(exit_code=0, output=""), ToolResult(exit_code=0, output=GOOD, timed_out=True),
    ToolResult(exit_code=0, output=GOOD.replace("5.431200e+00", "nan")), ToolResult(exit_code=0, output=GOOD.replace("vds_peak            =", "Error: measure vds_peak failed")),
    ToolResult(exit_code=0, output=GOOD + "vds_peak = 1.0\n"), ToolResult(exit_code=0, output=GOOD.replace("6.800000e-02", "6.8e999"))])
def test_a_failed_or_strange_ngspice_run_shows_nothing(spice, answer):
    spice.answer = answer
    made, _ = simulation.pump_switch(spice)
    assert made["status"] == "error" and made["checks"] == [] and made["values"] == {} and "shows nothing" in made["summary"]


def test_a_tool_that_cannot_start_does_not_lose_the_logic_result(spice):
    def broken(*a, **k):
        raise AgentError("ngspice pump switch could not start")
    spice.tool = broken
    assert simulation.pump_switch(spice)[0]["status"] == "error"


def test_the_netlist_follows_the_wiring():
    text, assumptions = simulation.spice(circuit.build(report()), report())
    rows = {x.split()[0]: x.split()[1:] for x in text.splitlines()}
    plus = rows["RM1"][0]
    assert rows["DD1"] == ["low", plus, "GENERIC_SCHOTTKY"] and rows["LM1"][1] == "low" and rows["MQ1"][0] == "low" and rows["MQ1"][2] == "0"
    assert rows["RR1"][:2] == [rows["Vpin"][1], rows["MQ1"][1]] and rows["RR1"][2] == "180" and rows["RS1"][1] == plus and rows["RF1"][1] == rows["RS1"][0]
    assert rows["RM1"][2] == "3.33333" and rows["CC1"][2] == "470u" and "RR3" not in rows and assumptions
    flipped = circuit.build(report())
    part(flipped, "D1")["pins"].update(K="PUMP_LOW", A="PUMP_5V")
    assert f"DD1 {plus} low GENERIC_SCHOTTKY" in simulation.spice(flipped, report())[0]


def test_nothing_from_the_circuit_can_become_a_command():
    c = circuit.build(report())
    for x in c["components"]:
        x["name"] = x["name"] + "\n.control\nshell calc\n.endc"
        x["pins"] = {p: {"GATE": "shell", "PUMP_LOW": ".control"}.get(n, n) for p, n in x["pins"].items()}
    text, _ = simulation.spice(c, report())
    assert not re.search(r"(?i)control|shell|include|\.lib|calc", text)
    for damage in (lambda c: part(c, "R1").update(ohm="1\n.control"), lambda c: part(c, "R1").update(ohm=float("nan")), lambda c: part(c, "R1").update(ohm=-1),
                   lambda c: part(c, "Q1")["pins"].update(G="a\nshell"), lambda c: part(c, "D1").update(ref="D1\n.control"), lambda c: part(c, "C1").update(name="Capacitor")):
        c = circuit.build(report())
        damage(c)
        with pytest.raises(AgentError):
            simulation.spice(c, report())


def test_the_console_build_of_ngspice_is_preferred(spice, monkeypatch, tmp_path):
    (tmp_path / "ngspice_con.exe").write_bytes(b"")
    monkeypatch.setattr(eda, "find", lambda tool: cap("error", str(tmp_path / "ngspice.exe"), tool))
    used = []
    spice.tool = lambda what, exe, *a, **k: used.append(exe) or spice.answer
    assert simulation.pump_switch(spice)[0]["status"] == "ran" and used == [tmp_path / "ngspice_con.exe"]


# --- the real ngspice library ---

DLL = next((str(p) for p in Path.home().glob("AppData/Local/Programs/KiCad/*/bin/ngspice.dll")), "") or next((str(p) for p in Path("C:/Program Files").glob("KiCad/*/bin/ngspice.dll")), "")
needs_dll = pytest.mark.skipif(not DLL, reason="KiCad's ngspice library is not installed")


@pytest.fixture
def library(ctx, monkeypatch):  # noqa: F811
    ctx.artifacts |= {"ResearchReport": report(), "CircuitDesign": circuit.build(report())}
    found = capabilities.check(capabilities.Tool(id="ngspice", name="n", area="a", purpose="p", install="i", exe=DLL, version_pattern=r"ngspice-(\d+(?:\.\d+)*)"))
    monkeypatch.setattr(eda, "find", lambda _: found)
    return ctx


@pytest.mark.live
@needs_dll
def test_the_real_library_simulates_the_pump_switch(library):
    made, _ = simulation.pump_switch(library)
    assert made["status"] == "ran" and re.fullmatch(r"ngspice \d+[\d.]* \(comes with KiCad\)", made["tool"]) and [c["result"] for c in made["checks"]] == ["pass"] * 3, made
    assert made["values"]["vds_peak"] == pytest.approx(5.5, abs=0.3) and made["tool"] in made["summary"] and "does not prove your exact parts" in made["summary"]


@pytest.mark.live
@needs_dll
def test_the_real_library_catches_a_missing_diode(library):
    c = library.artifacts["CircuitDesign"]
    c["components"].remove(part(c, "D1"))
    with pytest.raises(AgentError, match="voltage peak at switch-off") as e:
        simulation.pump_switch(library)
    assert float(re.search(r"([\d.]+) V at most", str(e.value))[1]) > 200


@pytest.mark.live
@needs_dll
@pytest.mark.parametrize("text", [
    "* x\nV1 a 0 5\nM1 a a 0 0 NO_SUCH_MODEL\n.tran 1u 1m\n.end\n", "* x\nV1 a 0 1\nV2 a 0 2\n.tran 1u 1m\n.end\n", "nonsense(((\n", ""])
def test_what_the_real_library_refuses_is_an_error(text):
    with pytest.raises(AgentError):
        simulation.run_spice(toolcheck._tool, DLL, text)


@pytest.mark.live
@needs_dll
def test_settings_of_the_user_never_reach_the_library(tmp_path):
    (tmp_path / "home").mkdir()
    (tmp_path / "home/.spiceinit").write_text("echo READ_MY_SETTINGS\n")
    home = str(tmp_path / "home")
    ran = run_tool(capabilities.sys.executable, ["-I", str(capabilities.NGSPICE_RUN), DLL], safety_class=SafetyClass.SIMULATION, cwd=tmp_path, env={"HOME": home, "USERPROFILE": home})
    assert ran.ok and "ngspice-" in ran.output and "READ_MY_SETTINGS" not in ran.output


def test_a_library_that_cannot_load_is_an_error_with_a_reason(spice, monkeypatch, tmp_path):
    broken = tmp_path / "ngspice.dll"
    broken.write_bytes(b"not a library")
    monkeypatch.setattr(eda, "find", lambda tool: cap("available", str(broken), tool))
    spice.tool = toolcheck._tool
    made, _ = simulation.pump_switch(spice)
    assert made["status"] == "error" and made["values"] == {} and "shows nothing" in made["summary"] and "Error" in made["summary"]
    tool = next(t for t in capabilities.TOOLS if t.id == "ngspice").model_copy(update={"exe": str(broken)})
    assert capabilities.check(tool).status == ("error" if capabilities.sys.platform == "win32" else "missing")
