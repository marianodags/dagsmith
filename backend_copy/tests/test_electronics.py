"""Circuit simulation. The live tests run KiCad's ngspice library. LTspice and QSPICE are not installed: their tests use files made here, so they prove the reading only."""
import json
import math
import re
import struct
import threading
from array import array
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from test_simulation import needs_dll
from test_specialists import report

from dagsmith import circuit, db, simulation, spice, toolcheck
from dagsmith.safety import SafetyClass, ToolResult
from dagsmith.spice_examples import EXAMPLES

DIVIDER = "Divider\nV1 in 0 DC 12\nR1 in out 10k\nR2 out 0 4.7k\n.end\n"
RC = "RC\nV1 in 0 DC 1 AC 1\nR1 in out 1k\nC1 out 0 1u\n"
OP = {"kind": "op"}
OUT = {"kind": "at", "signal": "v(out)", "name": "Output"}


def refused(netlist: str) -> str:
    with pytest.raises(spice.Refused) as e:
        spice.parse(netlist)
    return str(e.value)


# --- reading a netlist ---

def test_the_circuit_has_one_fixed_form():
    c = spice.parse("My circuit\r\n* a comment\r\nVcc VCC gnd dc 5 ; supply\r\nr1 vcc\r\n+ OUT 4.7K\r\nD1 out 0 LED\r\n.model LED D(IS=1e-18\r\n+ N=2)\r\n.param x=2 y={x*2}\r\n.tran 1u 1m\r\n.end\r\n")
    assert c["title"] == "My circuit" and c["ground"] == "0" and c["parameters"] == {"x": "2", "y": "{x*2}"} and c["analyses"] == [".tran 1u 1m"]
    assert c["components"][1] == {"ref": "R1", "kind": "resistor", "value": "4.7K", "model": "", "pins": {"1": "vcc", "2": "out"}, "line": 4}
    assert c["components"][2]["model"] == "LED" and c["models"] == [{"name": "LED", "kind": "D", "text": ".model LED D(IS=1e-18 N=2)"}]
    assert {n["name"]: n["joins"] for n in c["nets"]} == {"vcc": ["VCC.+", "R1.1"], "0": ["VCC.-", "D1.K"], "out": ["R1.2", "D1.A"]}
    assert c["rails"] == [{"net": "vcc", "volts": 5.0, "source": "VCC"}] and "Line 10 is not used: .tran 1u 1m" in c["warnings"][0]
    assert c["sha256"] == spice.parse("My circuit\n* a comment\nVcc VCC gnd dc 5 ; supply\nr1 vcc\n+ OUT 4.7K\nD1 out 0 LED\n.model LED D(IS=1e-18\n+ N=2)\n.param x=2 y={x*2}\n.tran 1u 1m\n.end\n")["sha256"]


@pytest.mark.parametrize("line,why", [
    (".include secret.txt", "reads another file"), (".INC x", "reads another file"), (".lib models.lib", "reads another file"), (".control", "own shell"), (".endc", "own shell"), (".exec calc", "starts a program"),
    ("*ng_script", "hidden command"), ("*# shell calc", "hidden command"), ("* #quit", "hidden command"), ("A1 in out filesrc", "A parts"), ("V9 a 0 PWL FILE=x", "file"), ("V9 a 0 PWL(0 0 1 data.txt)", ".txt"),
    ("V9 a 0 wavefile=x.wav", "file"), ('V9 a 0 "x"', "Quotes"), ("V9 a 0 C:\\x", "Quotes"), ("B9 a 0 V=x//y", "//"), (".model fs filesource(x=1)", "'file'"), (".model fs d_state(x=1)", "d_state"), (".model q file(x=1)", "file"),
    (".step param r 1 2 1", "variation"), (".wave x", "not on Dagsmith's list"), (".options savecurrents", "savecurrents"), (".global `id`", "Quotes"), (".global a,b", "name of a net"), ("Z9 a 0 1", "not a part"), ("R9 a 0", "not complete"),
    ("R9 a 0 4k7", "4.7k, not 4k7"), ("R9 a 0 1\u00b5", "plain ASCII"), ("R9 a 0 shell", "no value and no model"), ("D9 a 0 NONE", "no .model"), ("X9 a 0 nothing", "not in this netlist"), ("V9 a 0 DC 1 portnum 1", "portnum"),
    ("E9 a 0 LAPLACE {v(a)} {1/s}", "LAPLACE"), ("E9 a 0 in 0 POLY(1) x", "POLY"), ("R9 a/b 0 1", "name of a net"), ("R1 a 0 1", "two parts called R1"), (".ends", "without .subckt"), (".subckt s a\nR1 a 0 1", "no .ends"),
    (".subckt s a\nX1 a s\n.ends\nX1 in s", "contains itself"), (".ic all=5", "write .ic"), (".param x", "name=value"), (".temp 5000", "not possible"), (".end\nR9 a 0 1", "after .end"), ("K1 V1 R1 1", "coils"), ("R9 a 0 {1", "without its other half")])
def test_what_is_not_on_the_list_is_refused_with_a_reason(line, why):
    assert why.lower() in refused(DIVIDER.replace(".end\n", f"{line}\n")).lower()


def test_a_netlist_without_ground_or_with_odd_edges_is_refused():
    assert "no ground" in refused("x\nV1 a b 1\nR1 a b 1k\n") and "no parts" in refused("only a title\n") and "no parts" in refused("")
    assert "always its title" in refused("V1 a 0 DC 1\nR1 a 0 1k\n") and "always its title" in refused(".include x\nR1 a 0 1k\n")
    assert "64 kB" in refused("x" * 64_001) and "2000 lines" in refused("\n" * 2001)
    deep = "".join(f".subckt s{i} a\nX1 a s{i + 1}\n.ends\n" for i in range(7)) + ".subckt s7 a\nR1 a 0 1\n.ends\n"
    assert "5 deep" in refused(f"x\nX1 a s0\n{deep}")
    wide = "".join(f".subckt s{i} a\n" + "".join(f"X{k} a s{i + 1}\n" for k in range(20)) + ".ends\n" for i in range(3)) + ".subckt s3 a\nR1 a 0 1\n.ends\n"
    assert "5000 parts" in refused(f"x\nX1 a s0\n{wide}")


def test_the_simulator_gets_only_what_was_understood():
    made = spice.read("quit\n* shell calc\nV1 in 0 1 $ shell calc\nR1 in 0 {2*x}\n.param x=5\n.tran 1u 1m\n.print tran v(in)\n").write([".op"], {"V1": 2.5})
    assert made == "* Written by Dagsmith from a checked netlist\nV1 in 0 2.5\nR1 in 0 {2*x}\n.param x=5\n.op\n.end\n"


def test_numbers_and_traps():
    n = spice.number
    assert [n(x) for x in ("10k", "4.7uF", "1meg", "1MEGohm", "1M", "2mil", "5V", "1e-3", "-.5n")] == [10e3, 4.7e-6, 1e6, 1e6, 1e-3, 50.8e-6, 5, 1e-3, -0.5e-9]
    assert [n(x) for x in ("4k7", "x", "", "1e999", "nan", "1 2")] == [None] * 6
    assert any("milli" in w for w in spice.parse("x\nV1 a 0 1\nR1 a 0 1M\n")["warnings"]) and any("femto" in w for w in spice.parse("x\nV1 a 0 1\nC1 a 0 1F\n")["warnings"])
    assert "only one connection" in spice.parse("x\nV1 a 0 1\nR1 a b 1\n")["warnings"][0]


# --- analyses, measures and variations without a simulator ---

@pytest.mark.parametrize("analysis,why", [
    (None, "Choose an analysis"), ({"kind": ["op"]}, "Choose an analysis"), ({"kind": "op", "command": "shell"}, "no setting"), ({"kind": "tran", "step": 1e-6}, "needs stop"), ({"kind": "tran", "step": 1e-9, "stop": 1}, "points"),
    ({"kind": "tran", "step": float("nan"), "stop": 1}, "number from"), ({"kind": "tran", "step": True, "stop": 1}, "number from"), ({"kind": "tran", "step": 1, "stop": 10**400}, "number from"), ({"kind": "tran", "step": 1e-3, "stop": 1, "uic": "x"}, "true or false"),
    ({"kind": "dc", "source": "V1; quit", "start": 0, "stop": 1, "step": 1}, "source must be"), ({"kind": "dc", "source": "V1", "start": 0, "stop": 1, "step": -1}, "lead from"), ({"kind": "ac", "points": 10, "start": 1, "stop": 10, "sweep": "x"}, "dec, oct or lin"),
    ({"kind": "ac", "points": 10, "start": 1, "stop": 10}, "AC 1"), ({"kind": "noise", "output": "v(nowhere)", "source": "V1", "points": 1, "start": 1, "stop": 10}, "no net called nowhere")])
def test_an_analysis_out_of_bounds_is_refused(analysis, why):
    made = spice.simulate(DIVIDER, analysis, [])
    assert made["status"] == "refused" and why in made["detail"] and made["waveforms"] is None and made["measurements"] == [] and json.dumps(made, allow_nan=False)


@pytest.mark.parametrize("measure,why", [
    ({"kind": "rms", "signal": "v(out)"}, "no measure called"), ({"kind": ["at"], "signal": "v(out)"}, "no measure called"), ({"kind": "at", "signal": "v(x)"}, "no net called x"), ({"kind": "at", "signal": "i(r1)"}, "0 V source"), ({"kind": "at", "signal": 5}, "is a text"),
    ({"kind": "at", "signal": "out"}, "no signal"), (OUT | {"expected": 0}, "expected value of 0"), (OUT | {"expected": "5"}, "must be a number"), (OUT | {"tolerance_percent": 0}, "above 0"), (OUT | {"run": "x"}, "no setting"), (OUT | {"name": "a\nb"}, "short name")])
def test_an_odd_measure_is_refused(measure, why):
    made = spice.simulate(DIVIDER, OP, [measure])
    assert made["status"] == "refused" and why in made["detail"]


def test_measures_against_curves_with_a_known_answer():
    x = [i * 1e-3 for i in range(1001)]  # one period of a sine wave with an offset of 1, uneven at the end
    y = [1 + 2 * math.sin(2 * math.pi * t) for t in x]
    get = lambda what, **k: spice.measure({"kind": what, **k}, x, y, "tran")
    assert get("avg") == pytest.approx(1, abs=1e-9) and get("rms") == pytest.approx(math.sqrt(3), rel=1e-5) and get("max") == pytest.approx(3) and get("min_at") == pytest.approx(0.75) and get("pp") == pytest.approx(4)
    assert get("avg", **{"from": 0, "to": 0.5}) == pytest.approx(1 + 4 / math.pi, rel=1e-5) and get("at", at=0.12345) == pytest.approx(1 + 2 * math.sin(2 * math.pi * 0.12345), abs=1e-5)
    assert get("at", at=2) is None and get("max", **{"from": 0.5, "to": 2}) is None and get("max", **{"from": 0.5, "to": 0.5}) is None
    ramp = [0, 1, 2, 3, 4], [0, 0, 10, 10, 0]
    assert spice.measure({"kind": "rise_time"}, *ramp, "tran") == pytest.approx(0.8) and spice.measure({"kind": "fall_time"}, *ramp, "tran") == pytest.approx(0.8)
    assert spice.measure({"kind": "rise_time"}, [0, 1, 2], [1, 1, 1], "tran") is None and spice.measure({"kind": "rise_time"}, [0, 1, 2], [2, 1, 0], "tran") is None
    assert spice.measure({"kind": "avg"}, [2, 1, 0], [4, 2, 0], "dc") == 2  # a sweep may go down
    f = [10 ** (i / 200) for i in range(1001)]
    h = [1 / (1 + 1j * v / 1000) for v in f]
    assert spice.measure({"kind": "freq_3db"}, f, h, "ac") == pytest.approx(1000, rel=1e-4) and spice.measure({"kind": "phase", "at": 1000}, f, h, "ac") == pytest.approx(-45, abs=0.01)
    assert spice.measure({"kind": "freq_3db"}, f, [1 + 0j] * len(f), "ac") is None
    assert spice.measure({"kind": "total"}, [1, 2, 5], [3, 3, 3], "noise") == pytest.approx(6)


def test_fewer_points_keep_every_peak():
    a, b = [0.0] * 100_000, [math.sin(i / 1000) for i in range(100_000)]
    a[54_321], a[77_777] = 9.0, -9.0
    keep = spice._thin([a, b], len(a))
    assert {0, 54_321, 77_777, 99_999} <= set(keep) and len(keep) <= spice.PICTURE + 2 and keep == sorted(keep)


def test_variations_are_bounded_and_repeatable():
    net = spice.read(DIVIDER)
    kind, corners, notes = spice.vary({"kind": "tolerance", "percents": {"R1": 5, "r2": 10}}, net)
    assert [v for _, v in corners] == [{"R1": a, "R2": b} for a in (9500, 10500) for b in (4230, pytest.approx(5170))] and "Only the corners" in notes[0]
    drawn = lambda seed: spice.vary({"kind": "monte_carlo", "percents": {"R1": 5}, "count": 50, "seed": seed}, net)[1]
    assert drawn(1) == drawn(1) != drawn(2) and all(9500 <= v["R1"] <= 10500 for _, v in drawn(1))
    for bad in ({"kind": "sweep", "part": "R1", "values": [0]}, {"kind": "sweep", "part": "R9", "values": [1]}, {"kind": "sweep", "part": "R1", "values": [1] * 201}, {"kind": "monte_carlo", "percents": {"R1": 5}, "count": 201, "seed": 1},
                {"kind": "monte_carlo", "percents": {"R1": 5}, "count": 5, "seed": 1.5}, {"kind": "tolerance", "percents": {"R1": 60}}, {"kind": "tolerance", "percents": {}}, {"kind": ["sweep"]}, {"kind": "sweep"}, {"kind": "tolerance", "percents": {"R1": 1}, "x": 1}):
        with pytest.raises(spice.Refused):
            spice.vary(bad, net)
    many = spice.read("x\nV1 a 0 1\n" + "".join(f"R{i} a 0 1\n" for i in range(7)))
    with pytest.raises(spice.Refused, match="128 runs"):
        spice.vary({"kind": "tolerance", "percents": {f"R{i}": 1 for i in range(7)}}, many)


# --- result files of other simulators, made here ---

def raw(names, rows, flags="real", wide=False, small=False, extra="", command="Command: Linear Technology Corporation LTspice 26.2.1\n"):
    head = f"Title: * x\nDate: today\nPlotname: x\nFlags: {flags}\nNo. Variables: {len(names)}\nNo. Points: {len(rows)}\n{command}{extra}Variables:\n" + "".join(f"\t{i}\t{n}\tvoltage\n" for i, n in enumerate(names)) + "Binary:\n"
    if small:
        body = b"".join(struct.pack(f"<d{len(r) - 1}f", *r) for r in rows)
    elif "complex" in flags:
        body = b"".join(struct.pack(f"<{2 * len(r)}d", *(p for v in r for p in (complex(v).real, complex(v).imag))) for r in rows)
    else:
        body = b"".join(struct.pack(f"<{len(r)}d", *r) for r in rows)
    return head.encode("utf-16-le" if wide else "ascii") + body


def test_result_files_are_read_exactly_or_refused():
    rows = [(0.0, 1.0, 2.0), (1.0, 3.0, 4.0), (2.0, 5.0, 6.5)]
    names = ["time", "V(out)", "I(V1)"]
    for data in (raw(names, rows), raw(names, rows, wide=True, small=True), raw(names, rows, "real double", wide=True)):
        got, _ = spice.read_raw(data)
        assert list(got["out"]) == [1, 3, 5] and list(got["v1#branch"]) == [2, 4, 6.5] and list(got[""]) == [0, 1, 2]
    got, head = spice.read_raw(raw(["frequency", "V(out)"], [(1, 1 + 2j), (10, 3j)], "complex", wide=True))
    assert got["out"] == [1 + 2j, 3j] and "26.2.1" in head["command"]
    two, _ = spice.read_raw(raw(["frequency", "V(onoise)"], [(1.0, 2.0)]) + raw(["x", "onoise_total"], [(0.0, 7.0)]))
    assert list(two["onoise_spectrum"]) == [2] and list(two["onoise_total"]) == [7]
    for bad in (raw(names, rows)[:-3], raw(names, rows) + b"12345678", raw(names, rows, "real stepped"), raw(names, rows, "real fastaccess"), b"", b"Values:\n", raw(names, rows).replace(b"No. Points: 3", b"No. Points: 9999999"), raw(names, rows).replace(b"No. Variables: 3", b"No. Variables: 2")):
        with pytest.raises(spice.AgentError):
            spice.read_raw(bad)


@pytest.fixture
def stand_in(monkeypatch, tmp_path):
    """A folder that looks like an installed LTspice and QSPICE, and a run_tool that writes what the test wants."""
    for folder, exe in (("ADI/LTspice", "LTspice.exe"), ("QSPICE", "QSPICE64.exe")):
        (tmp_path / folder).mkdir(parents=True)
        (tmp_path / folder / exe).write_bytes(b"")
    monkeypatch.setenv("PROGRAMFILES", str(tmp_path))
    seen = []

    def run(exe, args, *, safety_class, cwd, timeout, **_):
        assert safety_class == SafetyClass.SIMULATION and timeout <= spice.SECONDS
        seen.append((Path(exe).name, args, (cwd / args[-1]).read_text()))
        if run.raw:
            (cwd / "0").with_suffix(".qraw" if "QSPICE" in str(exe) else ".raw").write_bytes(run.raw)
        (cwd / "0.log").write_bytes(run.log.encode("utf-16-le"))
        return run.answer
    run.raw, run.log, run.answer, run.seen = b"", "", ToolResult(exit_code=0, output=""), seen
    monkeypatch.setattr(spice, "run_tool", run)
    return run


TRAN = {"kind": "tran", "step": 1, "stop": 2}
ROWS = [(0.0, 1.0, 2.0), (-1.0, 3.0, 4.0), (2.0, 5.0, 6.0)]


def test_ltspice_and_qspice_are_driven_as_documented_but_never_called_verified(stand_in):
    stand_in.raw = raw(["time", "V(out)", "V(in)"], ROWS, wide=True, small=True)
    want = [{"kind": "max", "signal": "v(out)", "name": "Top"}]
    made = spice.simulate(DIVIDER.replace("V1 in 0 DC 12", "I1 0 in 1"), TRAN, want, None, "ltspice")
    assert made["status"] == "ran" and made["measurements"][0]["value"] == 5 and made["version"] == "26.2.1" and made["waveforms"]["x"]["values"] == [0, 1, 2]
    name, args, deck = stand_in.seen[0]
    assert (name, args) == ("LTspice.exe", ["-b", "0.cir"]) and ".options numdgt=15 plotwinsize=0\n.tran 1 2 0 1\n.end" in deck
    assert "never tested with the real LTspice" in " ".join(made["warnings"])
    made = spice.simulate(DIVIDER.replace("V1 in 0 DC 12", "I1 0 in 1"), TRAN, want, None, "qspice")
    assert stand_in.seen[1][:2] == ("QSPICE64.exe", ["0.cir"]) and made["status"] == "failed"  # a minus in the time is LTspice's own mark
    state = {a["id"]: a for a in spice.adapters()}
    assert state["ngspice"]["verified"] and state["ltspice"]["installed"] and not state["ltspice"]["verified"] and not state["qspice"]["verified"]


@pytest.mark.parametrize("change,status,why", [
    ({"raw": b""}, "failed", "wrote no result file"), ({"log": "Fatal Error: Analysis: Time step too small"}, "failed", "Time step too small"), ({"raw": raw(["time", "V(out)", "V(in)"], ROWS[:2], wide=True, small=True)}, "failed", "before the end"),
    ({"raw": raw(["time", "V(other)"], [(0.0, 1.0), (2.0, 1.0)])}, "failed", "gave no values for"), ({"answer": ToolResult(exit_code=1, output="")}, "failed", "ended with code 1"), ({"answer": ToolResult(exit_code=0, output="", timed_out=True)}, "timed_out", "longer than 120 seconds"),
    ({"raw": raw(["time", "V(out)", "V(in)"], [(0.0, 1.0, 2.0), (2.0, math.nan, 1.0)])}, "failed", "not usable")])
def test_a_run_that_went_wrong_has_no_value(stand_in, change, status, why):
    stand_in.raw = raw(["time", "V(out)", "V(in)"], ROWS, wide=True, small=True)
    vars(stand_in).update(change)
    made = spice.simulate(DIVIDER.replace("V1 in 0 DC 12", "I1 0 in 1"), TRAN, [{"kind": "max", "signal": "v(out)"}], None, "ltspice")
    assert made["status"] == status and why in made["detail"] and made["waveforms"] is None and made["measurements"] == [] and made["family"] is None


def test_a_simulator_that_is_not_here_or_not_known_is_refused(monkeypatch, tmp_path):
    for name in ("PROGRAMFILES", "LOCALAPPDATA", "USERPROFILE"):
        monkeypatch.setenv(name, str(tmp_path))
    monkeypatch.setattr(spice, "run_tool", lambda *a, **k: pytest.fail("a program was started"))
    assert "not installed" in spice.simulate(DIVIDER, OP, [], None, "ltspice")["detail"] and "cannot use" in spice.simulate(DIVIDER, OP, [], None, "pspice")["detail"]


def test_dialect_differences_are_named():
    b = lambda formula, simulator: spice.dialect(spice.read(f"x\nV1 a 0 1\nB1 b 0 V={formula}\nR1 b 0 1\n"), simulator)
    assert "idt()" in b("idt(v(a))", "ngspice")[0] and b("idt(v(a))", "ltspice") == [] and "a ? b : c" in b("v(a)>1 ? 2 : 3", "ltspice")[0] and "not known here" in b("1", "qspice")[0]


# --- the examples and their formulas ---

def test_every_example_is_complete_and_can_be_read():
    assert {e["id"] for e in EXAMPLES} == {"divider", "rc-charge", "rc-lowpass", "rlc", "opamp", "rectifier", "flyback", "buck", "inverter", "nand", "noise", "mcu-led", "thermistor-relay",
                                         "rc-highpass", "zener", "common-emitter", "boost", "pwm-load", "battery"}
    for e in EXAMPLES:
        net = spice.read(e["netlist"])
        spice.plan(e["analysis"], net)
        assert e["id"] != "mcu-led" or "No firmware runs" in e["assumptions"][0]
        assert e["id"] != "battery" or "battery model is very simple" in e["assumptions"][0]
        assert any("expected" in m for m in spice._measures(e["measures"], net, e["analysis"]["kind"])) and e["formula"] and e["assumptions"], e["id"]


@pytest.mark.live
@needs_dll
@pytest.mark.parametrize("example", EXAMPLES, ids=lambda e: e["id"])
def test_the_real_ngspice_gives_the_known_answer(example):
    made = spice.simulate(example["netlist"], example["analysis"], example["measures"], wait=300)
    assert made["status"] == "ran", made["detail"]
    assert [m for m in made["measurements"] if m["result"] != "pass"] == [] and re.match(r"\d+", made["version"])
    w = made["waveforms"]
    assert 0 < len(w["x"]["values"]) <= spice.PICTURE + 2 and all(len(s["values"]) == len(w["x"]["values"]) for s in w["y"])


@pytest.mark.live
@needs_dll
def test_our_measures_agree_with_those_of_ngspice():
    e = next(e for e in EXAMPLES if e["id"] == "rectifier")
    made = {m["name"]: m["value"] for m in spice.simulate(e["netlist"], e["analysis"], [{"kind": k, "signal": "v(out)", "name": k, "from": 0.02, "to": 0.04} for k in ("avg", "rms", "max")])["measurements"]}
    net = spice.read(e["netlist"])
    cards = [spice.plan(e["analysis"], net)[0], *(f".meas tran m_{k} {k} v(out) from=0.02 to=0.04" for k in made)]
    theirs = simulation.parse_spice(simulation.run_spice(toolcheck._tool, simulation.eda.find("ngspice").path, net.write(cards)), [f"m_{k}" for k in made])
    for k, v in made.items():
        assert v == pytest.approx(theirs[f"m_{k}"], rel=1e-3), k


@pytest.mark.live
@needs_dll
def test_a_family_is_calculated_from_real_runs():
    ratio = lambda a, b: 12 * b / (a + b)
    made = spice.simulate(DIVIDER, OP, [OUT], {"kind": "tolerance", "percents": {"R1": 5, "R2": 5}})
    f = made["family"]
    assert made["status"] == "ran" and len(f["runs"]) == 4 and f["summary"][0]["min"] == pytest.approx(ratio(10500, 4465), rel=1e-6) and f["summary"][0]["max"] == pytest.approx(ratio(9500, 4935), rel=1e-6)
    assert made["measurements"][0]["value"] == pytest.approx(ratio(10e3, 4.7e3)) and [s["name"] for s in made["waveforms"]["y"]][:2] == ["v(out) as drawn", "v(out) [R1 -5%, R2 -5%]"]
    swept = spice.simulate(RC, {"kind": "ac", "points": 50, "start": 0.1, "stop": 1e5}, [{"kind": "freq_3db", "signal": "v(out)", "name": "f"}], {"kind": "sweep", "part": "C1", "values": [1e-6, 1e-7]})
    assert [r["measurements"][0]["value"] for r in swept["family"]["runs"]] == [pytest.approx(1 / (2 * math.pi * 1e3 * c), rel=2e-3) for c in (1e-6, 1e-7)] and swept["family"]["runs"][0]["label"] == "C1 = 1e-06"
    many = lambda: spice.simulate(DIVIDER, OP, [OUT], {"kind": "monte_carlo", "percents": {"R1": 5, "R2": 5}, "count": 200, "seed": 7})
    first, again = many(), many()
    assert first["status"] == "ran" and len(first["family"]["runs"]) == 200 and first["family"] == again["family"] and len(first["waveforms"]["y"]) == spice.CURVES and "12" not in first["waveforms"]["reduced"].split("drawn")[0]
    r = first["family"]["runs"][99]
    assert r["measurements"][0]["value"] == pytest.approx(ratio(r["values"]["R1"], r["values"]["R2"]), rel=1e-6) and "seed 7" in " ".join(first["assumptions"])


@pytest.mark.live
@needs_dll
@pytest.mark.parametrize("netlist,analysis", [
    ("Two sources against each other\nV1 a 0 1\nV2 a 0 2\nR1 a 0 1\n", OP), ("No such function\nV1 a 0 1\nB1 b 0 V=idt(v(a))\nR1 b 0 1\n", OP), ("A parameter that is not there\nV1 a 0 1\nR1 a 0 {nothing}\n", OP)])
def test_what_ngspice_cannot_solve_is_a_failure_with_a_reason(netlist, analysis):
    made = spice.simulate(netlist, analysis, [{"kind": "at", "signal": "v(a)"}])
    assert made["status"] == "failed" and made["detail"] and made["log"] and made["waveforms"] is None and made["measurements"] == []


@pytest.mark.live
@needs_dll
def test_the_self_test_notices_a_wrong_answer(monkeypatch):
    from dagsmith import spice_examples
    e = next(e for e in EXAMPLES if e["id"] == "divider")
    monkeypatch.setattr(spice_examples, "EXAMPLES", [e, e | {"id": "wrong", "measures": [OUT | {"expected": 5}]}, e | {"id": "nothing to compare", "measures": [OUT]}])
    assert [(k["example"], k["ok"]) for k in spice.known_answers()] == [("divider", True), ("wrong", False), ("nothing to compare", False)]


# --- the API and what is kept ---

@pytest.fixture
def quick(monkeypatch):
    """Answers like ngspice, without starting it."""
    monkeypatch.setattr(spice, "find", lambda s: ("ngspice.dll", "47"))

    def run(exe, args, *, cwd, **_):
        job = json.loads((cwd / "job.json").read_text())
        for r in job["runs"]:
            (cwd / r["file"]).with_suffix(".bin").write_bytes(array("d", [run.value] * len(r["want"])).tobytes())
        (cwd / "result.json").write_text(json.dumps([{"error": "", "vectors": [{"name": n, "length": 1, "complex": False} for n in r["want"]]} for r in job["runs"]]))
        return ToolResult(exit_code=0, output=f"in {cwd} with token=abcdef123456")
    run.value = 4.0
    monkeypatch.setattr(spice, "run_tool", run)
    return run


def job(**more):
    return {"name": "Try", "netlist": DIVIDER, "analysis": OP, "measures": [OUT | {"expected": 4, "tolerance_percent": 1}]} | more


def test_a_run_is_kept_with_everything_and_audited(client, quick):
    pid = client.post("/api/projects", json={"name": "Lab"}).json()["id"]
    made = client.post("/api/electronics/runs", json=job(project_id=pid)).json()
    assert made["status"] == "ran" and made["at"].endswith("Z") and made["measurements"][0] == {"name": "Output", "value": 4.0, "unit": "V", "expected": 4, "tolerance_percent": 1, "result": "pass"}
    assert client.get(f"/api/electronics/runs/{made['id']}").json() == made and made["netlist_sha256"] == spice.parse(DIVIDER)["sha256"]
    assert "abcdef123456" not in made["log"] and "(folder)" in made["log"]
    second = client.post("/api/electronics/runs", json=job(name="Two")).json()
    lines = client.get("/api/electronics/runs").json()
    assert [x["id"] for x in lines] == [second["id"], made["id"]] and "netlist" not in lines[0] and "waveforms" not in lines[0]
    assert [x["id"] for x in client.get(f"/api/electronics/runs?project_id={pid}&limit=1").json()] == [made["id"]] and client.get("/api/electronics/runs?limit=0").status_code == 422
    (event,) = [e for e in client.get(f"/api/events?project_id={pid}").json() if e["action"] == "electronics.run"]
    assert event["safety_class"] == "SIMULATION" and event["outcome"] == "ok" and "ngspice 47" in event["detail"]


def test_refused_and_failed_runs_are_kept_without_values(client, quick, monkeypatch):
    bad = client.post("/api/electronics/runs", json=job(netlist=DIVIDER.replace("R2", ".include x\nR2"))).json()
    odd = client.post("/api/electronics/runs", content=json.dumps(job(analysis={"kind": "tran", "stop": "long" * 99, "step": float("nan"), "x": {"y": 1}})), headers={"Content-Type": "application/json"}).json()
    assert client.post("/api/electronics/runs", content=json.dumps(job(analysis={"kind": "\ud800"})), headers={"Content-Type": "application/json"}).json()["analysis"] == {}
    monkeypatch.setattr(spice, "run_tool", lambda *a, **k: ToolResult(exit_code=1, output="Error: it broke\n"))
    broke = client.post("/api/electronics/runs", json=job()).json()
    monkeypatch.setattr(spice, "run_tool", lambda *a, **k: ToolResult(exit_code=None, output="", timed_out=True))
    slow = client.post("/api/electronics/runs", json=job()).json()
    assert [r["status"] for r in client.get("/api/electronics/runs").json()] == ["timed_out", "failed", "refused", "refused", "refused"]
    assert "reads another file" in bad["detail"] and odd["analysis"] == {"kind": "tran"} and "it broke" in broke["detail"] and all(r["waveforms"] is None and r["measurements"] == [] and r["family"] is None for r in (bad, odd, broke, slow))
    long = client.post("/api/electronics/runs", json=job(netlist="x\n" + "* y\n" * 50_000)).json()
    assert long["status"] == "refused" and len(long["netlist"]) == spice.MAX_BYTES and "Only the start" in long["warnings"][0]


def test_odd_requests_are_refused(client, quick):
    post = lambda path, body: client.post(f"/api/electronics/{path}", json=body)
    assert post("runs", job(project_id="none")).status_code == 404 and post("runs", job(example="none")).status_code == 422 and post("runs", job(name=" ")).status_code == 422 and post("runs", job(simulator="../x")).status_code == 422
    assert client.get("/api/electronics/runs/none").status_code == 404
    answer = post("parse", {"netlist": "x\nV1 a b 1\nR1 a b 1\n"})
    assert answer.status_code == 422 and "no ground" in answer.json()["detail"] and post("parse", {"netlist": DIVIDER}).json()["ground"] == "0"
    assert [e["id"] for e in client.get("/api/electronics/examples").json()] == [e["id"] for e in EXAMPLES]


def test_a_changed_example_is_no_example_any_more(client, quick):
    same = client.post("/api/electronics/runs", json=job(example="divider", netlist=EXAMPLES[0]["netlist"])).json()
    other = client.post("/api/electronics/runs", json=job(example="divider")).json()
    assert same["example"] == "divider" and EXAMPLES[0]["assumptions"][0] in same["assumptions"] and other["example"] is None and "may not fit" in other["warnings"][-1]


def test_only_one_simulation_at_a_time(client, quick, monkeypatch):
    real, started, go, answers = spice.run_tool, threading.Event(), threading.Event(), []

    def slow(*a, **k):
        started.set()
        assert go.wait(30)
        return real(*a, **k)
    monkeypatch.setattr(spice, "run_tool", slow)
    simulate = spice.simulate
    monkeypatch.setattr(spice, "simulate", lambda *a: simulate(*a, wait=0.05))
    one = threading.Thread(target=lambda: answers.append(client.post("/api/electronics/runs", json=job())))
    one.start()
    assert started.wait(30)
    second = client.post("/api/electronics/runs", json=job())
    go.set()
    one.join(30)
    assert second.status_code == 409 and "Another simulation" in second.json()["detail"] and answers[0].json()["status"] == "ran"
    assert client.post("/api/electronics/runs", json=job()).json()["status"] == "ran"


def test_compare_never_calls_agreement_a_proof(client, quick):
    a = client.post("/api/electronics/runs", json=job()).json()["id"]
    quick.value = 5.0
    b = client.post("/api/electronics/runs", json=job(netlist=DIVIDER.replace("4.7k", "5k"), measures=[OUT, {"kind": "at", "signal": "v(in)", "name": "Input"}])).json()["id"]
    made = client.post("/api/electronics/compare", json={"a": a, "b": b}).json()
    assert made["rows"] == [{"name": "Output", "unit": "V", "a": 4.0, "b": 5.0, "difference_percent": 25.0}, {"name": "Input", "unit": "V", "a": None, "b": 5.0, "difference_percent": None}]
    assert not made["same_netlist"] and made["same_simulator"] and "no proof of the real circuit" in made["notes"][0] and "one does not check the other" in made["notes"][1]
    assert client.post("/api/electronics/compare", json={"a": a, "b": "none"}).status_code == 404


def test_the_pump_switch_of_the_newest_plan(client, dbs, quick):
    pid = client.post("/api/projects", json={"name": "Waterer"}).json()["id"]
    url = f"/api/electronics/projects/{pid}/pump-switch"
    assert client.get(url).status_code == 404 and client.get("/api/electronics/projects/none/pump-switch").status_code == 404
    for n, (kind, content) in enumerate((("ResearchReport", report()), ("CircuitDesign", circuit.build(report())))):
        dbs.add(db.EngineeringTask(id=f"t{n}", project_id=pid, round=1, position=n, key=f"T{n}", agent="a", title="x", status="succeeded"))
        dbs.flush()
        dbs.add(db.Artifact(project_id=pid, task_id=f"t{n}", type=kind, version=1, author="a", model="m", state="static_checked", content=content))
    dbs.commit()
    made = client.get(url).json()
    assert spice.parse(made["netlist"])["analyses"] == [] and "GENERIC_NMOS" in made["netlist"] and any("Pump coil" in a for a in made["assumptions"])
    run = client.post("/api/electronics/runs", json={k: made[k] for k in ("name", "netlist", "analysis", "measures")} | {"project_id": pid}).json()
    assert run["status"] == "failed" and "before the end" in run["detail"]  # the stand-in has one point only
    dbs.add(db.EngineeringTask(id="new", project_id=pid, round=2, position=0, key="T0", agent="a", title="x", status="pending"))
    dbs.commit()
    assert client.get(url).status_code == 404  # an older plan's circuit is not the newest one's


@pytest.mark.live
@needs_dll
def test_the_real_pump_switch_gives_the_same_as_the_projects_own_simulation():
    netlist, _ = simulation.spice(circuit.build(report()), report())
    theirs = simulation.parse_spice(simulation.run_spice(toolcheck._tool, simulation.eda.find("ngspice").path, netlist))
    made = spice.simulate(netlist, {"kind": "tran", "step": 5e-5, "stop": 1e-2, "max_step": 5e-7}, [
        {"kind": "max", "signal": "v(low)", "name": "vds_peak"}, {"kind": "at", "signal": "v(low)", "name": "vds_on", "at": 5.9e-3}, {"kind": "max", "signal": "i(vpin)", "name": "pin_max"}, {"kind": "min", "signal": "i(vpin)", "name": "pin_min"}])
    assert made["status"] == "ran" and {m["name"]: m["value"] for m in made["measurements"]} == {k: pytest.approx(v, rel=1e-4) for k, v in theirs.items()}


def test_files_for_other_programs(client):
    post = lambda form, netlist: client.post("/api/electronics/export", json={"netlist": netlist, "format": form})
    made = post("spice", DIVIDER.replace(".end", "* note\n.tran 1 2\n.end")).json()
    assert spice.parse(made["text"])["components"][1]["value"] == "10k" and made["name"] == "divider.cir" and "same parts" in made["record"]["validation"] and any(".tran 1 2" in x for x in made["record"]["unsupported"])
    lt = post("ltspice", "x\nV1 a 0 1\nB1 b 0 V=v(a)>1 ? 2 : 3\nR1 b 0 1\n").json()
    assert "did not open it" in lt["record"]["validation"] and any("a ? b : c" in w for w in lt["record"]["warnings"])
    bom = post("bom_csv", "x\nV1 a 0 1\nR1 a b 1k\nR2 b 0 1k\nR3 b 0 {-1*y}\nR4 b 0 -5\n.param y=-1\n").json()
    assert bom["text"].splitlines() == ["References,Quantity,Kind,Value,Model", "R1 R2,2,resistor,1k,", "R3,1,resistor,{-1*y},", "R4,1,resistor,'-5,"] and bom["record"]["unsupported"] == ["V1 (voltage source) is not a part to buy"] and "4 listed, 1 left out" in bom["record"]["validation"]
    assert post("spice", "x\n.include y\n").status_code == 422 and post("pdf", DIVIDER).status_code == 422


@pytest.mark.parametrize("start", ["base", "0005"])
def test_the_new_table_comes_without_losing_data(tmp_path, start):
    engine = create_engine(f"sqlite:///{(tmp_path / 'x.db').as_posix()}")
    if start != "base":
        cfg = Config()
        cfg.set_main_option("script_location", str(Path(db.__file__).parent / "migrations").replace("%", "%%"))
        with engine.begin() as c:
            cfg.attributes["connection"] = c
            command.upgrade(cfg, start)
            c.execute(text("INSERT INTO tool_checks (tool, at, ok, version, what, detail) VALUES ('git', '2026-12-01', 1, '2', 'w', 'kept')"))
    db.migrate(engine)
    with engine.connect() as c:
        assert c.execute(text("SELECT count(*) FROM electronics_runs")).scalar() == 0 and c.execute(text("SELECT version_num FROM alembic_version")).scalar() >= "0006"
        assert start == "base" or c.execute(text("SELECT detail FROM tool_checks")).scalar() == "kept"
    engine.dispose()


# --- found by the audit: lines that ngspice reads differently from the drawing ---

@pytest.mark.parametrize("line", ["I1 0 out 1A", "V1 out 0 5a", "V1 out 0 PULSE(0 5A 0 1n 1n 1 2)", ".param i=1A", ".param i={2*1A}", ".model DX D(IS=1A)", "B1 out 0 V={v(5a)*3amp}",
                                  "R2 out 0 1k r=9k", "R2 out 0 1k 9k", "R2 out 0 1k m = 9", "C1 out 0 1u c=2u", "L1 out 0 1m l=2m",
                                  "R2 time 0 1k", "R2 frequency 0 1k", "R2 TEMPER 0 1k", "R2 x1.mid 0 1k", "R2 v-sweep 0 1k", "R2 onoise_spectrum 0 1k"])
def test_a_line_that_would_mean_something_else_in_the_simulator_is_refused(line):
    with pytest.raises(spice.Refused):
        spice.read(f"t\nR1 out 0 1k\n{line}\n.end\n")


@pytest.mark.parametrize("line", ["R2 out 0 1k tc1=0.001 tc2 = 1u", "C1 out 0 1u IC=0", "I1 0 out 1mA", "V1 out 0 5V", "R2 out 0 1k RM\n.model RM R(TC1=0)", "B1 out 0 V={v(5a)*3}\nR3 5a 0 1", "Q1 out out 0 2N2222A\n.model 2N2222A NPN(BF=200)"])
def test_common_lines_are_still_read(line):
    assert spice.read(f"t\nR1 out 0 1k\n{line}\n.end\n").circuit["components"]


def test_a_source_with_a_waveform_has_no_supply_voltage_to_show_or_vary():
    net = spice.read("t\nV1 a 0 5 PULSE(0 1 0 1n 1n 1 2)\nR1 a 0 1k\n.end\n")
    assert not net.circuit["rails"] and "V1" not in net.values and "PULSE" in net.circuit["components"][0]["value"]


@pytest.mark.live
def test_a_model_setting_that_ngspice_does_not_know_is_named():
    made = spice.simulate("t\nV1 a 0 5\nR1 a b 1k\nD1 b 0 DX\n.model DX D(IS=1e-14 BOGUS=3)\n.end\n", {"kind": "op"}, [])
    assert made["status"] == "ran" and any("bogus" in w.lower() for w in made["warnings"]), made["warnings"]
