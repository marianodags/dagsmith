"""The simulated circuits of the Microfactory. The live tests run the real ngspice when it is installed."""
import copy
import re

import pytest

from dagsmith import eda, spice, twin
from dagsmith import microfactory_circuit as circuit
from dagsmith import microfactory_spice as micro
from dagsmith.power_supply import judge


def run(id):
    return next(r for r in micro.simulations() if r["id"] == id)


def bad(r, variation=None):
    if eda.find("ngspice").status != "available":
        pytest.skip("ngspice is not installed")
    return {row["name"] for row in judge(r, spice.simulate(r["netlist"], r["analysis"], [m["measure"] for m in r["measures"]], variation, wait=120)) if not row["passed"]}


def lines(text):
    return {x.split()[0]: x.split()[1:] for x in text.split(".model")[0].splitlines()[1:]}


@pytest.fixture
def wires(monkeypatch):
    """A copy of the wiring that a test may spoil."""
    made = copy.deepcopy(circuit.WIRING)
    monkeypatch.setattr(micro, "WIRING", made)
    return {c["ref"]: c for c in made}


# --- netlists ---

def test_the_simulated_parts_are_the_drawn_parts():
    found = lines(run("beam_clear")["netlist"])
    for i, net in enumerate(circuit.BEAMS):
        assert found[f"R{30 + i}"] == [net.lower(), "0", "10000"] and found[f"C{10 + i}"] == [net.lower(), "0", "1e-07"] and found[f"R{20 + i}"] == ["p5v", f"led{i + 1}", "100"]
    motor = lines(run("motor_start")["netlist"])
    assert motor["MQ1"][:4] == ["vfused", "qg", "p12v", "p12v"] and motor["S1"][:2] == ["p12v", "p12v_safe"] and motor["R9"] == ["ilim", "0", "82000"]
    used = {ref for r in micro.simulations() for ref in lines(r["netlist"])}
    assert {"R3", "R4", "R5", "R6", "R10", "R11", "R16", "D1", "D2", "D4", "C1", "C3", "C4", "C5", "C6"} <= used


def test_a_changed_part_or_wire_changes_the_simulation_but_not_the_formula(wires):
    before = {r["id"]: r for r in micro.simulations()}
    wires["R31"]["ohm"] = 12_345
    wires["C4"]["farad"] = 1e-6
    wires["R10"]["pins"]["2"] = "ELSEWHERE"
    after = {r["id"]: r for r in micro.simulations()}
    changed = {id for id in before if before[id]["netlist"] != after[id]["netlist"]}
    assert {"beam_clear", "beam_blocked", "stop_loaded", "stop_running", "encoder"} <= changed and not {"supply_sense", "servo_step", "filter_clear"} & changed
    assert all((a["low"], a["high"]) == (b["low"], b["high"]) for id in before for a, b in zip(before[id]["measures"], after[id]["measures"], strict=True))


def test_every_run_is_understood_and_explained():
    runs = micro.simulations()
    assert len({r["id"] for r in runs}) == len(runs)
    for r in runs:
        net = spice.read(r["netlist"])
        spice.plan(r["analysis"], net)
        spice._measures([m["measure"] for m in r["measures"]], net, r["analysis"]["kind"])
        assert all(m["low"] < m["high"] and m["expected"] for m in r["measures"]), r["id"]
    assert "not a physical motor" in micro.MODEL_NOTE and "generic" in micro.MODEL_NOTE and any("assumed" in a for a in micro.ASSUMPTIONS)


# --- formulas and judging ---

def test_the_formulas_agree_with_numbers_worked_out_by_hand():
    assert micro.beam_volts(True) == pytest.approx(3.1 * 10 / 14.3) and micro.beam_volts(False) == pytest.approx(3.3 * 10 / 41.3)
    assert twin.VALID[0] < micro._counts(micro.beam_volts(False)) < twin.BLOCKED < micro._counts(micro.beam_volts(True)) < twin.VALID[1]
    assert micro.spike_peak(1, 1e-3, 1.0001e-3) == pytest.approx(0.3679, abs=1e-3)  # equal times give 1/e
    assert micro.servo_dip(1, 1) == pytest.approx(0.1, abs=2e-3)  # a huge capacitor: at first the coil blocks, so only its own 0.1 ohm counts


def test_the_judge_catches_a_value_outside():
    r = run("rail_sense")
    result = {"status": "ran", "measurements": [{"name": m["measure"]["name"], "value": (m["low"] + m["high"]) / 2, "unit": "V"} for m in r["measures"]]}
    assert all(row["passed"] for row in judge(r, result))
    result["measurements"][0]["value"] = 2.4
    assert [row["passed"] for row in judge(r, result)] == [False, True, True]


# --- live ---

@pytest.mark.parametrize("r", micro.simulations(), ids=lambda r: r["id"])
def test_live_simulation_gives_what_the_design_says(r):
    assert bad(r) == set()


@pytest.mark.parametrize("ref, key, value, id", [
    ("R30", "ohm", 1000, "beam_clear"), ("R20", "ohm", 10_000, "beam_clear"), ("R11", "ohm", 18_000, "encoder_pullup"), ("R4", "ohm", 22_000, "rail_sense"),
    ("R9", "ohm", 4700, "motor_limit"), ("C4", "farad", 22e-6, "stop_loaded"), ("R16", "ohm", 22_000, "stop_settle"), ("R16", "ohm", 3300, "stop_backfeed"), ("C6", "farad", 1000e-6, "stop_backfeed")])
def test_live_a_wrong_value_is_noticed(wires, ref, key, value, id):
    assert not bad(run(id))
    wires[ref][key] = value
    assert bad(run(id))


def test_live_the_runs_follow_the_motor_when_the_limit_is_higher(monkeypatch, wires):
    monkeypatch.setattr(micro, "R_ILIM", 47_000)
    wires["R9"]["ohm"] = 47_000
    assert "does not act" in run("motor_start")["measures"][0]["expected"] and not bad(run("motor_start")) and not bad(run("stop_loaded"))


@pytest.mark.parametrize("ref, id", [("C10", "filter_blocked"), ("C10", "beam_edge"), ("C3", "pins_spike"), ("C6", "servo_step"), ("D2", "gate_spike"), ("R16", "stop_rail")])
def test_live_a_missing_part_is_noticed(wires, ref, id):
    micro.WIRING.remove(wires[ref])
    assert bad(run(id))


@pytest.mark.parametrize("id", ["pins_over", "pins_spike"])
def test_live_a_clamp_in_backwards_is_noticed(wires, id):
    pins = wires["D4"]["pins"]
    pins["K"], pins["A"] = pins["A"], pins["K"]
    assert bad(run(id))


def test_live_the_board_must_take_the_current_of_the_clamp(monkeypatch):
    monkeypatch.setattr(micro, "BOARD_A", 1e-6)
    assert "3.3 V of the board" in bad(run("pins_over"))


def test_live_a_swapped_transistor_is_noticed(wires):
    pins = wires["Q1"]["pins"]
    pins["S"], pins["D"] = pins["D"], pins["S"]
    assert bad(run("reverse"))


def test_live_random_resistors_stay_between_the_corner_runs():
    if eda.find("ngspice").status != "available":
        pytest.skip("ngspice is not installed")
    corners = {m["measure"]["name"]: (m["low"], m["high"]) for m in run("beam_corners")["measures"]}
    for id, name, spread in (("beam_clear", "ENTRY clear", ("Lowest clear", "Highest clear")), ("beam_blocked", "ENTRY blocked", ("Lowest blocked", "Highest blocked"))):
        r = run(id)
        result = spice.simulate(r["netlist"], r["analysis"], [r["measures"][0]["measure"]], {"kind": "monte_carlo", "percents": {"R30": 1, "RB1H": 1, "RB1D": 1}, "count": 60, "seed": 1}, wait=120)
        values = [x["measurements"][0]["value"] for x in result["family"]["runs"]]
        assert len(values) == 60 and re.match(name, r["measures"][0]["measure"]["name"])
        assert corners[spread[0]][0] <= min(values) < max(values) <= corners[spread[1]][1]
