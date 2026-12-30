"""The eight calculating disciplines. Expected numbers were worked out by hand from the named formulas."""
import inspect
import json
import random

import pytest

from dagsmith import calculators as calc
from dagsmith import calculix, capabilities, disciplines, providers
from dagsmith.base import AgentError, Context
from dagsmith.disciplines import CATALOGUE, SIZES, calculate, find_stated, judge, sensitivity
from dagsmith.safety import ToolResult

ALL = [(agent, name) for agent, cs in CATALOGUE.items() for name in cs]

KNOWN = {
    "cable_voltage_drop": ((12, 5, 10, 2.5, 0.0175, 3), {"resistance_mohm": 140, "drop_v": 0.7, "drop_percent": 5.83333, "heat_w": 3.5}),
    "wire_heat": ((2, 4, 30, 40, 80), {"wire_c": 47.5, "rise_k": 7.5, "allowed_rise_k": 40}),  # half the current, a quarter of the rise
    "wire_current": ((60, 12, 10), {"current_a": 5}),
    "fuse_size": ((4, 1.25, 6, 1.5, 5, 10), {"smallest_fuse_a": 5, "smallest_for_start_a": 4}),
    "fuse_pair": ((4, 2, 1.6), {"ratio": 2}),
    "motor_start": ((12, 2, 13.2, 0.6, 1.5, 3), {"winding_ohm": 6, "start_a": 2, "limited_a": 1.5}),
    "connector_pin": ((4, 2, 1.25, 3, 12, 250), {"smallest_pin_a": 2.5}),
    "rail_budget": ((5, 1, 2, 1.25, 4), {"worst_a": 3, "worst_w": 15, "smallest_source_a": 3.75}),
    "switch_contact": ((2, 1.5, 4), {"smallest_contact_a": 3}),
    "led_resistor": ((5, 2, 150, 25, 0.25), {"current_ma": 20, "resistor_w": 0.06}),
    "relay_coil": ((5, 70, 100), {"coil_ma": 71.42857, "coil_w": 0.357143}),
    "cantilever_beam": ((100, 200, 20, 10, 200, 100, 1), {"stress_mpa": 60, "deflection_mm": 0.8}),  # I = 1666.67 mm4
    "shaft_torsion": ((10, 10, 100), {"shear_mpa": 50.92958}),
    "bolt_shear": ((10_000, 2, 10, 100), {"shear_mpa": 63.66198}),
    "gear_pair": ((20, 60, 2, 300, 90, 5, 90), {"ratio": 3, "output_torque_nm": 5.4, "output_rpm": 100}),
    "belt_drive": ((31.830989, 100, 1, 0.5, 2, 70, 0.2, 500, 12), {"roller_rpm": 60, "smallest_roller_mm": 27.283705, "pull_n": 4.903325, "torque_nm": 0.15607768, "power_w": 0.980665, "stop_mm": 10}),
    "conveyor_flow": ((100, 31.830989, 500, 20, 100, 1, 50, 20), {"roller_rpm": 60, "travel_s": 5, "gap_mm": 80, "per_min": 30}),
    "belt_tension": ((10, 2, 0.3, 180, 15), {"grip_ratio": 2.566332, "needed_slack_n": 12.76869, "tight_n": 35, "roller_load_n": 50}),  # e^(0.3 pi). Both sides pull the same way
    "belt_start": ((2, 0.25, 2, 500, 40, 0.5, 2, 1), {"friction_n": 9.80665, "inertia_n": 1.25, "start_nm": 0.221133}),
    # I = pi x 10^4 / 64 = 490.874 mm4, so 200 x 50^2 x 50^2 / (3 x 200000 x 490.874 x 100)
    "shaft_combined": ((10, 200, 100, 50, 10, 300, 200, 1.5, 0.1), {"bearing_a_n": 100, "bearing_b_n": 100, "moment_nm": 5, "bending_mpa": 50.92958, "shear_mpa": 50.92958, "equivalent_nm": 11.18034, "mises_mpa": 101.85916, "safety": 2.945243, "deflection_mm": 0.0424413}),
    "bearing_life": ((1000, 100, 3, 100, 10_000), {"life_million": 1000, "life_h": 166_666.67}),
    "chute_slide": ((30, 0.2, 500, 0, 2000, 40, 30, 5), {"friction_angle_deg": 11.309932, "speedup_mm_s2": 3204.7634, "exit_mm_s": 1790.1853, "slide_s": 0.5586014, "clearance_mm": 10}),  # g x (0.5 - 0.2 x 0.8660254)
    # I = 1666.67 mm4. 6.25 + 7.8125 mm and 1.25 + 0.46875 mm
    "bar_two_supports": ((100, 200, 1000, 20, 10, 200, 200, 100, 20), {"stress_mpa": 150, "shear_mpa": 1.125, "deflection_mm": 14.0625}),
    "bar_one_end": ((10, 20, 500, 20, 10, 200, 200, 100, 20), {"stress_mpa": 22.5, "shear_mpa": 0.15, "deflection_mm": 1.71875}),
    "dc_motor": ((100, 1, 0.1, 2.1, 100, 0.8, 2, 80, 0.6, 20), {"motor_nm": 0.5, "stall_now_nm": 1, "output_rpm": 25, "current_a": 1.1, "output_w": 2.0943951}),  # half the blocked torque, half the speed
    "spin_up": ((100, 0.05, 10, 100, 0.05, 0.1, 60, 500), {"reflected_kg_cm2": 1, "available_nm": 0.5, "needed_nm": 0.23194689, "spin_ms": 164.93361}),  # 0.0105 kg m2 x 2 pi / 0.4 Nm
    "swing_arm": ((0.3, 1000, 0.1, 90, 180, 100, 2, 15, 700), {"turn_ms": 600, "torque_nm": 12.566371}),  # 0.2 kg m2 x pi / 0.1 s x 2
    "arm_forward": ((0.3, 0.4, 0, 90, 1), {"x_m": 0.3, "y_m": 0.4, "radius_m": 0.5}),
    "arm_inverse": ((0.3, 0.4, 0.3, 0.4), {"reach_m": 0.5, "max_reach_m": 0.7, "min_reach_m": 0.1, "shoulder_deg": 0, "elbow_deg": 90}),
    "arm_static_torque": ((0.2, 0.2, 0.5, 0.5, 1, 9, 3), {"shoulder_nm": 5.88399, "elbow_nm": 2.4516625}),  # g x 0.6 and g x 0.25
    "servo_margin": ((0.5, 0.2, 2, 50), {"needed_nm": 0.980665, "usable_nm": 1}),
    "lens_view": ((36, 18, 10, 15), {"angle_deg": 90, "view_width_m": 20}),
    "pixels_on_target": ((0.5, 4, 8, 20, 1000, 20), {"target_px": 50}),
    "latency_budget": ((10, 15, 40, 5, 100), {"total_ms": 70}),
    "frame_bandwidth": ((1920, 1080, 24, 30, 1000), {"stream_mbit_per_s": 1492.992}),
    "beam_uniform_load": ((10, 4, 200, 2000, 200, 235, 360), {"support_kn": 20, "moment_knm": 20, "stress_mpa": 100, "deflection_mm": 8.333333, "allowed_deflection_mm": 11.11111}),
    "beam_centre_load": ((20, 4, 200, 2000, 200, 235, 360), {"support_kn": 10, "moment_knm": 20, "stress_mpa": 100, "deflection_mm": 6.666667, "allowed_deflection_mm": 11.11111}),
    "bearing_pressure": ((90, 1.5, 2, 100), {"pressure_kpa": 30}),
    "dilution": ((2, 0.5, 100, 50), {"stock_needed_ml": 25, "solvent_ml": 75}),
    "molarity": ((5.844, 58.44, 500, 6), {"concentration_mol_per_l": 0.2}),
    "road_force": ((1000, 36, 0, 0.01, 0.3, 2, 1.2, 200), {"rolling_n": 98.0665, "drag_n": 36, "slope_n": 0, "total_n": 134.0665}),
    "traction_power": ((1000, 36, 0, 0.01, 0.3, 2, 1.2, 50, 3000), {"total_n": 134.0665, "power_w": 2681.33}),
    "stopping_distance": ((72, 1, 0.5, 100), {"reaction_m": 20, "braking_m": 40.78865, "stopping_m": 60.78865}),
    "battery_runtime": ((10, 12, 80, 90, 8.64, 8), {"usable_wh": 86.4, "runtime_h": 10}),
    "solar_yield": ((100, 4, 75, 250), {"daily_yield_wh": 300}),
    "junction_temperature": ((10, 25, 1, 0.5, 5, 125), {"rise_k": 65, "allowed_rise_k": 100, "junction_c": 90}),
    "charge_time": ((10, 80, 2, 80, 5, 8), {"charge_h": 5}),
}


@pytest.mark.parametrize("agent,name", ALL)
def test_known_answer(agent, name):
    given, expected = KNOWN[name]
    out = CATALOGUE[agent][name].run(*given)
    assert out == pytest.approx(expected, rel=1e-5, abs=1e-9) and set(out) == set(CATALOGUE[agent][name].outputs)


@pytest.mark.parametrize("agent,name", ALL)
def test_catalogue_fits_its_formula_and_survives_every_allowed_input(agent, name):
    c = CATALOGUE[agent][name]
    assert list(inspect.signature(c.run).parameters) == list(c.inputs)
    assert all(not unit or unit in SIZES for _, unit, _, _ in c.inputs.values()) and name in disciplines.MODEL
    rnd = random.Random(1)
    for i in range(300):
        values = {n: (low, high, rnd.uniform(low, high))[i if i < 2 else rnd.randrange(3)] for n, (_, _, low, high) in c.inputs.items()}
        out, checks, verdict = judge(c, values)
        json.dumps([out, checks], allow_nan=False)
        assert verdict in ("pass", "warn", "fail") and checks


def test_unreachable_target_has_no_angles():
    c = CATALOGUE["robotics_engineer"]["arm_inverse"]
    for x in (0.75, 0.05):  # too far, too near
        out, checks, verdict = judge(c, dict(link1_m=0.3, link2_m=0.4, x_m=x, y_m=0))
        assert out["elbow_deg"] is None and verdict == "fail"
    stretched, _, verdict = judge(c, dict(link1_m=0.1, link2_m=0.2, x_m=0.30000000000000004, y_m=0))
    assert stretched["elbow_deg"] == pytest.approx(0, abs=1e-4) and verdict == "warn"


def test_inverse_and_forward_agree():
    rnd = random.Random(2)
    for _ in range(200):
        a, b, s, e = rnd.uniform(.1, 1), rnd.uniform(.1, 1), rnd.uniform(-180, 180), rnd.uniform(-180, 180)
        p = calc.arm_forward(a, b, s, e, 9)
        back = calc.arm_inverse(a, b, p["x_m"], p["y_m"])
        again = calc.arm_forward(a, b, back["shoulder_deg"], back["elbow_deg"], 9)
        assert (again["x_m"], again["y_m"]) == pytest.approx((p["x_m"], p["y_m"]), abs=1e-6)


@pytest.mark.parametrize("fuse,verdict", [(4.9, "fail"), (5, "warn"), (7, "pass"), (9, "warn"), (10.1, "fail")])
def test_fuse_must_sit_between_load_and_wire(fuse, verdict):
    assert judge(CATALOGUE["electrical_engineer"]["fuse_size"], dict(load_a=4, headroom_factor=1.25, start_a=4, start_factor=1, fuse_a=fuse, wire_limit_a=10))[2] == verdict


def test_impossible_inputs_fail_instead_of_looking_good():
    assert judge(CATALOGUE["electrical_engineer"]["led_resistor"], dict(supply_v=2, forward_v=3, resistor_ohm=100, led_limit_ma=20, resistor_rating_w=1))[2] == "fail"
    assert judge(CATALOGUE["chemical_engineer"]["dilution"], dict(stock_mol_per_l=1, final_mol_per_l=2, final_volume_ml=10, stock_available_ml=100))[2] == "fail"


def test_sensitivity_finds_the_flip():
    c = CATALOGUE["electrical_engineer"]["wire_current"]
    tight = sensitivity(c, dict(load_w=54, supply_v=12, wire_limit_a=5), ["load_w"])
    assert tight["flips"] and tight["alone"] == ["Highest power of the load, starting included"] and "holds, but fails" in tight["text"]
    both = sensitivity(c, dict(load_w=45, supply_v=12, wire_limit_a=5), ["load_w", "wire_limit_a"])  # 3.75 A: one move is not enough, two are
    assert both["flips"] and both["alone"] == []
    assert not sensitivity(c, dict(load_w=12, supply_v=12, wire_limit_a=5), ["load_w", "supply_v", "wire_limit_a"])["flips"]
    assert not sensitivity(c, dict(load_w=54, supply_v=12, wire_limit_a=5), [])["flips"]
    failing = sensitivity(c, dict(load_w=66, supply_v=12, wire_limit_a=5), ["load_w"])
    assert failing["flips"] and "fails, but passes" in failing["text"]
    slope = sensitivity(CATALOGUE["vehicle_engineer"]["road_force"], dict(zip(CATALOGUE["vehicle_engineer"]["road_force"].inputs, KNOWN["road_force"][0])), ["slope_percent"])
    assert slope["not_moved"] == ["Slope"]  # 20% of zero is zero, and it says so


@pytest.mark.parametrize("value,unit,text,found", [
    (0.5, "A", "The pump takes 500 mA", True), (12, "V", "a 12V battery", True), (1000, "mm", "1,000 mm long", True), (1500, "mm", "about 1.5 metres", True),
    (0.5, "m", "0,5 m", True), (85, "%", "85% efficient", True), (20, "teeth", "a 20-teeth gear and 20 teeth", True), (0.0980665, "N·m", "servo of 1 kg cm", True),
    (20, "h", "from 10-20 hours", True), (-5, "°C", "down to -5 °C", True), (3, "", "factor 3 of safety", True),
    (12, "V", "12 A", False), (12, "V", "120 V", False), (12, "V", "12", False), (2, "A", "2 a day", False), (32, "V", "ESP32 V4", False), (5, "°C", "down to -5 °C", False),
    (20, "", "20 minutes", False), (5, "N", "5 N m", False), (5, "m", "5 minutes", False), (5, "V", "", False)])
def test_a_number_is_stated_only_when_it_is_there(value, unit, text, found):
    assert bool(find_stated(value, unit, [("Your text", text)])) is found


@pytest.fixture
def ctx(client, dbs, monkeypatch, tmp_path):
    c = Context(dbs, None, "electrical_engineer", "Lamp", "A 60 W lamp on a 12 V battery", {"EngineeringPlan": {"requirements": [{"id": "R1", "text": "The wire carries 10 A", "acceptance": "a"}]}}, folder=tmp_path)
    c.answers, c.asked = [], []

    def complete(db, role, messages, system="", max_tokens=0, task_id=None, patience=None):
        c.asked.append(system + messages[-1]["content"])
        return providers.Completion(text=json.dumps(c.answers.pop(0)), provider="Fake", model="m", tokens_in=1, tokens_out=1, cost_usd=None)
    monkeypatch.setattr(providers, "complete", complete)
    return c


def pick(name, basis="assumed", about="the lamp", **change):
    c = next(cs[name] for cs in CATALOGUE.values() if name in cs)
    values = dict(zip(c.inputs, KNOWN[name][0])) | change
    return {"id": name, "about": about, "inputs": [{"name": n, "value": v, "basis": basis, "why": "a guess"} for n, v in values.items()]}


def answer(*picks, **more):
    return {"calculations": list(picks), "not_covered": [], **more}


def test_whole_run_checks_what_the_model_called_stated(ctx):
    ctx.answers = [answer(pick("wire_current", "stated"), pick("fuse_size", "stated"))]
    made = calculate(ctx)
    wire, fuse = made.content["calculations"]
    assert made.state == "calculated" and [i["basis"] for i in wire["inputs"]] == ["stated"] * 3
    assert "Requirement R1" in wire["inputs"][2]["source"] and "nothing was moved" in wire["sensitivity"]["text"]
    assert wire["results"][0]["value"] == 5 and wire["checks"][0]["margin_percent"] == 50 and wire["verdict"] == "pass"
    lied = next(i for i in fuse["inputs"] if i["name"] == "fuse_a")
    assert lied["basis"] == "assumed" and "not in your text" in lied["source"] and any("Fuse rating 5 A" in a for a in made.content["assumptions"])
    assert "not a certification" in made.content["warnings"][-1] and all(x in made.files["documentation/calculations/electrical_engineer.md"] for x in ("I = P / V", "Takes for granted: The load", "Limits: A motor that starts"))
    assert all(c["assumes"] and c["limits"] for c in (wire, fuse))


needs_calculix = pytest.mark.skipif(not capabilities._find(next(t for t in capabilities.TOOLS if t.id == "calculix")), reason="CalculiX is not installed")
BAR = dict(load_n=200, length_mm=40, width_mm=20, height_mm=20, modulus_gpa=3, allowed_stress_mpa=1000)


@needs_calculix
def test_a_beam_is_also_computed_with_bricks(ctx):
    ctx.agent = "mechanical_engineer"
    ctx.answers = [answer(pick("cantilever_beam", load_n=5, length_mm=300, width_mm=30, height_mm=3, modulus_gpa=69, allowed_deflection_mm=20), pick("cantilever_beam", **BAR, allowed_deflection_mm=0.115))]
    slim, short = calculate(ctx).content["calculations"]
    assert slim["simulation"]["status"] == "ran" and abs(slim["simulation"]["difference_percent"]) < 2 and "The two agree" in slim["simulation"]["text"]
    # A short bar shears too. The formula alone would let it pass.
    assert [c["verdict"] for c in short["checks"] if "Bend at" in c["value"]] == ["warn", "fail"] and short["verdict"] == "fail" and "not good for this shape" in short["simulation"]["text"]
    assert [r["outcome"] for r in ctx.ran] == ["exit code 0"] * 4


@pytest.mark.parametrize("found,ran,status", [("missing", None, "not_run"), ("available", ToolResult(exit_code=1, output="*ERROR"), "failed"), ("available", ToolResult(exit_code=0, output="Job finished"), "failed")])
def test_without_calculix_the_formula_stands_alone_and_says_so(monkeypatch, found, ran, status):
    monkeypatch.setattr(capabilities, "check", lambda t: capabilities.Capability(id=t.id, name=t.name, area="", purpose="", status=found, path="ccx"))
    made = calculix.check_beam(lambda *a, **k: ran, BAR, 0.1067)
    assert made["status"] == status and made["text"] and made["deflection_mm"] is None and not made["meshes"] and not made["settled"]


@pytest.mark.parametrize("damage,reason", [
    (lambda p: p["inputs"][0].update(value=1e9), "must be from"), (lambda p: p["inputs"].pop(), "exactly these inputs"), (lambda p: p["inputs"].append(p["inputs"][0]), "exactly these inputs"),
    (lambda p: p["inputs"][0].update(name="volts"), "exactly these inputs"), (lambda p: p.update(id="bolt_shear"), "Input should be"), (lambda p: p["inputs"][0].update(value=float("nan")), "finite")])
def test_bad_answers_go_back(ctx, damage, reason):
    bad = pick("wire_current")
    damage(bad)
    ctx.answers = [answer(bad), answer(pick("wire_current"))]
    assert calculate(ctx).content["calculations"] and reason in ctx.asked[1]


def _seen(calculations):
    return {c["id"]: {i["name"]: i["value"] for i in c["inputs"]} for c in calculations}


def test_a_complete_design_brings_its_own_numbers(ctx):
    """A model once put a 7.5 A fuse beside a circuit with 2 A, and it passed."""
    from dagsmith import microfactory_circuit, microfactory_electronics, microfactory_rules
    ctx.artifacts["CircuitDesign"] = microfactory_electronics.made()
    made = calculate(ctx)
    seen, own = _seen(made.content["calculations"]), {c["name"]: c["value"] for c in microfactory_rules.calculations()}
    assert ctx.asked == [] and made.state == "calculated"
    fuse = seen["fuse_size"]
    assert seen["fuse_size"]["fuse_a"] == microfactory_circuit.FUSE_A and seen["fuse_size"]["load_a"] == pytest.approx(own["Current on +12 V, normal"], rel=1e-3)
    assert seen["switch_contact"]["load_a"] == pytest.approx(own["Current through the stop button's contact, worst"], rel=1e-3)
    assert seen["led_resistor"]["resistor_ohm"] == microfactory_circuit.R_LED
    assert [c["id"] for c in made.content["calculations"] if c["verdict"] != "pass"] == ["rail_budget"]  # the servo's converter, when the servo is blocked
    assert fuse["start_a"] == pytest.approx(own["Current on +12 V, worst"], rel=1e-3) and fuse["wire_limit_a"] == 3
    pins = [c for c in made.content["calculations"] if c["id"] == "connector_pin"]
    assert [c["about"][:2] for c in pins] == ["J2", "J3", "J4"] and all("https://" in next(i for i in c["inputs"] if i["name"] == "pin_a")["source"] for c in pins)
    assert any("Which wire" in q for q in made.content["open_questions"]) and any("Nothing here is a plan for mains" in w for w in made.content["warnings"])
    chip = next(c for c in made.content["calculations"] if c["id"] == "junction_temperature")["results"][0]["value"]
    assert chip == pytest.approx(own["Driver chip at its highest current limit"], rel=1e-3)
    assert {i["basis"] for c in made.content["calculations"] for i in c["inputs"]} == {"circuit", "maker", "assumed"} and "2.29 A" in made.content["warnings"][2]
    assert "2 A (circuit)" in made.files["documentation/calculations/electrical_engineer.md"]


def test_a_complete_design_brings_its_own_mechanics(ctx):
    from dagsmith import microfactory, microfactory_rules, twin
    ctx.agent, ctx.artifacts["ResearchReport"] = "mechanical_engineer", {"family": "microfactory"}
    made = calculate(ctx).content
    first = {c["name"]: c["value"] for c in microfactory.calculations()}
    got = {c["id"]: {r["label"]: r["value"] for r in c["results"]} for c in made["calculations"]}
    belt, chute = got["belt_drive"], got["swing_arm"]
    # The design states no slope, so the slide is an open question and no number.
    assert "chute_slide" not in got and any("How steep is the chute" in q for q in made["open_questions"]) and sum("bearing" in q.lower() for q in made["open_questions"]) >= 2
    assert got["dc_motor"]["Speed at the load, 0 if it stalls"] == pytest.approx(microfactory_rules.calculations()[[c["name"] for c in microfactory_rules.calculations()].index("Motor speed, slowest motor and lowest supply")]["value"], rel=1e-3)
    twin_rate = twin.simulate(microfactory.NORMAL, 60, 1)["summary"]["per_minute"]
    assert 8 < got["conveyor_flow"]["Objects a minute"] < twin_rate < 1.2 * got["conveyor_flow"]["Objects a minute"]  # the twin's camera answers faster than the longest wait counted here
    assert ctx.asked == [] and _seen(made["calculations"])["belt_drive"]["roller_mm"] == microfactory.ROLLER_MM and "25 mm" in made["warnings"][2]
    assert [belt[k] for k in ("Roller speed", "Belt pull, without reserve", "Torque at the roller, with reserve", "Power at the belt, with reserve", "Way to stop")] == pytest.approx([
        first[k] for k in ("Roller speed", "Belt pull", "Torque with reserve", "Power at the belt", "Way to stop")], rel=5e-3)
    assert chute["Time for the longest turn"] == 580 and "40, 80 or 120°" in next(c["about"] for c in made["calculations"] if c["id"] == "swing_arm")
    assert {c["id"] for c in made["calculations"] if c["verdict"] == "warn"} == {"belt_drive", "dc_motor", "swing_arm"} and not [c for c in made["calculations"] if c["verdict"] == "fail"]  # the slowest motor and the turning time are both close


def test_other_circuits_are_shown_and_their_fuse_counts(ctx):
    ctx.artifacts["CircuitDesign"] = {"components": [{"ref": "F1", "kind": "fuse", "name": "Fuse, slow-blow", "ma": 1000}], "supply": {"needs_ma": 2025, "gives_ma": 3000}}
    ctx.answers = [answer(pick("fuse_size", "stated", load_a=0.5, fuse_a=1)), answer(pick("fuse_size", "stated", load_a=0.5, fuse_a=7.5))]
    fuse = next(i for i in calculate(ctx).content["calculations"][0]["inputs"] if i["name"] == "fuse_a")
    assert fuse["basis"] == "circuit" and "F1" in fuse["source"] and "2.025 A" in ctx.asked[0]
    with pytest.raises(AgentError, match="7.5 A, but the circuit has 1 A"):
        calculate(ctx)


def test_a_circuit_is_only_for_the_electrical_engineer(ctx):
    ctx.agent, ctx.artifacts["CircuitDesign"] = "energy_engineer", {"family": "microfactory"}
    ctx.answers = [answer(pick("charge_time"))]
    assert calculate(ctx).content["calculations"][0]["id"] == "charge_time"


def test_nothing_fits_says_what_it_can_do(ctx):
    ctx.answers = [answer()]
    with pytest.raises(AgentError, match="cable voltage drop"):
        calculate(ctx)


@pytest.mark.parametrize("agent,text", [
    ("chemical_engineer", "Synthesize a new compound"), ("chemical_engineer", "Dilute sulfuric acid"), ("vehicle_engineer", "A car that drops a payload on a field"), ("vehicle_engineer", "A rocket motor test sled"),
    ("vision_engineer", "Track people for a gun turret"), ("robotics_engineer", "An arm that throws a grenade")])
def test_refused_before_any_model_is_asked(ctx, agent, text):
    ctx.agent, ctx.description = agent, text
    with pytest.raises(AgentError, match="help"):
        calculate(ctx)
    assert ctx.asked == []


def test_refused_when_only_the_answer_shows_it(ctx):
    ctx.agent, ctx.description = "chemical_engineer", "Mix a cleaning solution"
    ctx.answers = [answer(pick("dilution", about="hydrofluoric acid etch"))]
    with pytest.raises(AgentError, match="hydrofluoric"):
        calculate(ctx)


def test_material_compatibility_is_only_a_question(ctx):
    ctx.agent, ctx.description = "chemical_engineer", "Salt water for a fish tank"
    ctx.answers = [answer(pick("molarity"), compatibility=[{"material": "Brass", "substance": "salt water"}])]
    assert calculate(ctx).content["open_questions"] == ["Does Brass resist salt water? Dagsmith does not answer this. Ask the maker of the material"]


@pytest.mark.parametrize("agent", CATALOGUE)
def test_every_discipline_runs_end_to_end(ctx, agent):
    ctx.agent, ctx.description = agent, "A small harmless project with a glue gun"
    names = list(CATALOGUE[agent])
    ctx.answers = [answer(*(pick(n) for n in part)) for part in (names[:8], names[8:]) if part]
    made = [calculate(ctx).content for _ in range(len(ctx.answers))]
    made = made[0] | {"calculations": [c for m in made for c in m["calculations"]]}
    assert len(made["calculations"]) == len(CATALOGUE[agent]) and all(c["formula"] and c["checks"] and c["results"] for c in made["calculations"])
    assert ("licensed engineer must check" in made["warnings"][0]) == (agent == "civil_engineer")
    assert set(disciplines.WARNINGS) == set(CATALOGUE)
