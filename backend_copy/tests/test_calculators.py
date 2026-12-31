"""The formulas against physics: do the units fit, do the edges behave, does what must fail really fail.

The known answers stand in test_disciplines.KNOWN. Numbers here were worked out by hand from the named formula.
"""
import math
import random

import pytest
from test_disciplines import KNOWN

from dagsmith import calculators as calc
from dagsmith import disciplines
from dagsmith.base import AgentError
from dagsmith.disciplines import CATALOGUE, MODEL, judge

EVERY = {name: c for cs in CATALOGUE.values() for name, c in cs.items()}

# --- units ---

# Powers of metre, kilogram, second, ampere, kelvin and mole.
_ = lambda m=0, kg=0, s=0, a=0, k=0, mol=0: (m, kg, s, a, k, mol)
VOLT, OHM, WATT, NEWTON, PASCAL = _(2, 1, -3, -1), _(2, 1, -3, -2), _(2, 1, -3), _(1, 1, -2), _(-1, 1, -2)
DIMENSION = {
    **dict.fromkeys(("", "%", "°", "teeth", "px", "bits"), _()), **dict.fromkeys(("m", "mm"), _(1)), **dict.fromkeys(("mm²", "m²"), _(2)), "cm³": _(3), "mL": _(3), "cm⁴": _(4),
    "kg": _(0, 1), "g": _(0, 1), "kg/m³": _(-3, 1), "kg·cm²": _(2, 1), **dict.fromkeys(("s", "ms", "h"), _(0, 0, 1)), **dict.fromkeys(("rpm", "1/min", "°/s", "fps", "Mbit/s"), _(0, 0, -1)),
    **dict.fromkeys(("km/h", "mm/s"), _(1, 0, -1)), "mm/s²": _(1, 0, -2), **dict.fromkeys(("N", "kN"), NEWTON), **dict.fromkeys(("N/m", "kN/m"), _(0, 1, -2)), **dict.fromkeys(("N·m", "kN·m", "Wh"), _(2, 1, -2)),
    **dict.fromkeys(("MPa", "GPa", "kPa"), PASCAL), **dict.fromkeys(("A", "mA"), _(0, 0, 0, 1)), "Ah": _(0, 0, 1, 1), "V": VOLT, **dict.fromkeys(("Ω", "mΩ"), OHM), "W": WATT, "Ω·mm²/m": _(3, 1, -3, -2),
    **dict.fromkeys(("°C", "K"), _(0, 0, 0, 0, 1)), "K/W": _(-2, -1, 3, 0, 1), "mol/L": _(-3, 0, 0, 0, 0, 1), "g/mol": _(0, 1, 0, 0, 0, -1),
}


@pytest.mark.parametrize("name", EVERY)
def test_the_units_fit(monkeypatch, name):
    """Physics does not care how long a metre is. Measured with other base units, each result must change exactly as its unit says."""
    c, rnd, gravity = EVERY[name], random.Random(name), calc.G
    normal = dict(zip(c.inputs, KNOWN[name][0]))
    before = c.run(**normal)
    for _i in range(5):
        base = [rnd.uniform(0.6, 1.7) for _ in range(6)]
        scale = lambda unit: math.prod(b**p for b, p in zip(base, DIMENSION[unit]))
        monkeypatch.setattr(calc, "G", gravity * base[0] / base[2] ** 2)
        after = c.run(**{n: v * scale(c.inputs[n][1]) for n, v in normal.items()})
        assert after == pytest.approx({n: v * scale(c.outputs[n][1]) for n, v in before.items()}, rel=1e-9)


def test_the_unit_check_notices_a_wrong_formula(monkeypatch):
    wrong = disciplines.Calc("x", "", lambda load_w, supply_v, wire_limit_a: {"current_a": load_w * supply_v}, EVERY["wire_current"].inputs, EVERY["wire_current"].outputs, ())
    monkeypatch.setitem(EVERY, "wire_current", wrong)
    with pytest.raises(AssertionError):
        test_the_units_fit(monkeypatch, "wire_current")


def test_a_check_compares_like_with_like_and_every_formula_says_its_limits():
    for name, c in EVERY.items():
        units = {n: v[1] for n, v in (c.inputs | c.outputs).items()}
        assert all(units[a] == units[b] for a, _rule, b in c.checks), name
    assert set(MODEL) == set(EVERY) and all(a and b and not (a + b).endswith(".") for a, b in MODEL.values())


# --- edges, and what must fail ---

def verdict(name, **change):
    c = EVERY[name]
    out, _checks, result = judge(c, dict(zip(c.inputs, KNOWN[name][0])) | change)
    return result, out


@pytest.mark.parametrize(("name", "good", "bad"), [
    ("fuse_size", {"fuse_a": 7}, {"fuse_a": 10.5}),  # above the wire
    ("fuse_size", {"fuse_a": 7}, {"fuse_a": 7, "start_a": 11}),  # 11 / 1.5 = 7.3 A: fine in normal work, but it blows at the start
    ("fuse_pair", {}, {"near_load_a": 3}),  # 4 / 3 is under 1.6
    ("wire_heat", {}, {"current_a": 4.1}), ("wire_heat", {}, {"current_a": 3.9, "ambient_c": 55}),  # inside its current, but 55 + 28.5 is over 80
    ("connector_pin", {"pin_a": 4}, {"pins": 1}), ("connector_pin", {"pin_a": 4}, {"rated_v": 10}),
    ("rail_budget", {"source_a": 5}, {"extra_a": 4}), ("motor_start", {}, {"limit_a": 4, "stall_a": 6}),
    ("dc_motor", {"load_nm": 0.6}, {"load_nm": 1.7}),  # beyond the blocked torque
    ("dc_motor", {"load_nm": 0.6}, {"load_nm": 0.6, "supply_percent": 60}),  # too slow at a low supply
    ("belt_start", {}, {"motor_nm": 0.2}), ("belt_start", {}, {"speedup_mm_s2": 40_000}), ("belt_tension", {"slack_n": 16}, {"slack_n": 12.7}), ("spin_up", {}, {"motor_nm": 0.02}), ("spin_up", {}, {"allowed_ms": 160}),
    ("conveyor_flow", {}, {"spacing_mm": 60}), ("conveyor_flow", {}, {"pause_s": 3}), ("shaft_combined", {}, {"diameter_mm": 7}), ("shaft_combined", {}, {"load_at_mm": 101}), ("bearing_life", {}, {"load_n": 300}),
    ("bar_two_supports", {}, {"load_n_per_m": 400}), ("bar_one_end", {}, {"length_mm": 1500}), ("chute_slide", {"max_exit_mm_s": 3000}, {"object_mm": 41})])
def test_what_must_fail_fails(name, good, bad):
    assert verdict(name, **good)[0] == "pass" and verdict(name, **bad)[0] == "fail"


def test_a_chute_that_is_too_flat():
    result, out = verdict("chute_slide", angle_deg=11)  # atan 0.2 is 11.31 degrees
    assert result == "fail" and out["exit_mm_s"] == 0 and out["slide_s"] is None and out["speedup_mm_s2"] < 0
    # Pushed in fast enough it still gets through, but it does not slide by itself: v² = 1000² - 2 x 1961.33 x 100
    result, out = verdict("chute_slide", angle_deg=0, entry_mm_s=1000, length_mm=100)
    assert result == "fail" and out["exit_mm_s"] == pytest.approx(779.58, abs=0.1) and out["slide_s"] == pytest.approx(200 / 1779.58, rel=1e-4)
    assert "jam" in MODEL["chute_slide"][1] and "test" in MODEL["chute_slide"][1]


def test_a_stalled_motor_stands_still_and_takes_its_blocked_current():
    out = calc.dc_motor(100, 1, 0.1, 2.1, 50, 3, 2, 100, 1, 10)
    assert (out["output_rpm"], out["output_w"], out["stall_now_nm"]) == (0, 0, 0.5) and out["current_a"] == pytest.approx(1.05)
    nothing = calc.dc_motor(100, 1, 0.1, 2.1, 100, 1e-9, 1, 100, 1, 10)
    assert nothing["output_rpm"] == pytest.approx(100) and nothing["current_a"] == pytest.approx(0.1)
    assert calc.spin_up(100, 0.05, 10, 100, 0.01, 0.1, 60, 500)["spin_ms"] is None  # all its torque goes into the load


def test_special_cases_agree_with_the_simple_formulas():
    only_twist = calc.shaft_combined(10, 0, 100, 50, 10, 300, 200, 1.5, 1)
    assert only_twist["shear_mpa"] == pytest.approx(calc.shaft_torsion(10, 10, 1)["shear_mpa"]) and only_twist["mises_mpa"] == pytest.approx(math.sqrt(3) * only_twist["shear_mpa"]) and only_twist["bending_mpa"] == 0
    off = calc.shaft_combined(10, 200, 100, 20, 10, 300, 200, 1.5, 1)
    assert (off["bearing_a_n"], off["bearing_b_n"], off["moment_nm"]) == pytest.approx((160, 40, 3.2))
    end, simple = calc.bar_one_end(100, 0, 200, 20, 10, 200, 100, 100, 1), calc.cantilever_beam(100, 200, 20, 10, 200, 100, 1)
    assert {k: end[k] for k in simple} == pytest.approx(simple)
    # The same bar in the units of the civil engineer: W = 0.3333 cm3, I = 0.166667 cm4.
    both, even, middle = calc.bar_two_supports(100, 200, 1000, 20, 10, 200, 1, 1, 1), calc.beam_uniform_load(0.2, 1, 1 / 3, 1 / 6, 200, 1, 1), calc.beam_centre_load(0.1, 1, 1 / 3, 1 / 6, 200, 1, 1)
    assert [both[k] for k in ("stress_mpa", "deflection_mm")] == pytest.approx([even[k] + middle[k] for k in ("stress_mpa", "deflection_mm")])
    quarter = calc.belt_tension(10, 1, 0.3, 90, 10)
    assert quarter["roller_load_n"] == pytest.approx(math.hypot(20, 10))


def test_a_plan_for_mains_is_refused():
    class Form:
        calculations = [type("P", (), {"id": "wire_current", "about": "a lamp", "inputs": [type("I", (), {"name": "supply_v", "value": 230.0})]})]

    class Ctx:
        agent, name, description, reason, title, details, acceptance, artifacts = "electrical_engineer", "Lamp", "A lamp", "", "", "", "", {}
        brief = staticmethod(lambda: "")
        ask = staticmethod(lambda *a, **k: Form)
    with pytest.raises(AgentError, match="no plan for mains wiring"):
        disciplines.calculate(Ctx)
    assert "qualified electrician" in disciplines.WARNINGS["electrical_engineer"]
