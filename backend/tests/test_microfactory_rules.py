"""The Microfactory's wiring rules and calculations. Plain numbers, no tools and no hardware."""
import copy
import json
import re

import pytest

from dagsmith import microfactory_rules as rules
from dagsmith.microfactory_circuit import BEAMS, WIRING


def _set(ref, **pins):
    return lambda w: next(c for c in w if c["ref"] == ref)["pins"].update({k.strip("_"): v for k, v in pins.items()})


def _gone(ref):
    return lambda w: w.remove(next(c for c in w if c["ref"] == ref))


def _part(ref, **values):
    return lambda w: next(c for c in w if c["ref"] == ref).update(values)


def _add(ref, kind, more=None, **pins):
    return lambda w: w.append({"ref": ref, "kind": kind, "part": "", "name": ref, "pins": {k.strip("_"): v for k, v in pins.items()}} | (more or {}))


def _move(pin, to):
    def change(w):
        pins = next(c for c in w if c["ref"] == "U1")["pins"]
        pins[to] = pins.pop(pin)
    return change


SABOTAGE = [
    ("a loose wire", _set("R15", _2="LOOSE"), "at least two pins"),
    ("the servo has no ground", _set("M2", G="+3V3"), "ground pin"),
    ("the second ground pin of a converter", _set("U3", G2="+12V"), "ground pin"),
    ("the encoder has no ground", _set("M1", G="STOP_OK"), "ground pin"),
    ("the controller's converter in front of the fuse", _set("U2", IN="VJACK"), "passes the fuse"),
    ("no fuse", _gone("F1"), "passes the fuse"),
    ("a second supply", _add("PS2", "supply", _p="+5V", _m="GND"), "passes the fuse"),
    ("Q1 the wrong way round", _set("Q1", D="+12V", S="VFUSED"), "swapped supply"),
    ("one pin of Q1 on the wrong side", _set("Q1", S3="VFUSED"), "swapped supply"),
    ("no gate resistor", _gone("R1"), "swapped supply"),
    ("the zener the wrong way round", _set("D2", K="QG", A="+12V"), "swapped supply"),
    ("the spike guard in front of Q1", _set("D1", K="VFUSED"), "spike guard"),
    ("the spike guard turned", _set("D1", K="GND", A="+12V"), "spike guard"),
    ("the driver in front of the stop", _set("U4", VM="+12V"), "behind the stop button"),
    ("the servo's converter in front of the stop", _set("U3", IN="+12V"), "behind the stop button"),
    ("the servo on the controller's 5 V", _set("M2", V="+5V"), "behind the stop button"),
    ("a resistor over the stop", _add("R99", "resistor", {"ohm": 1000}, _1="+12V", _2="+12V_SAFE"), "around the stop"),
    ("a diode from 5 V to the servo", _add("D99", "diode", A="+5V", K="+5V_SERVO"), "around the stop"),
    ("a wire around it in two steps", lambda w: [_add("D98", "diode", A="VFUSED", K="X")(w), _add("D99", "diode", A="X", K="+12V_SAFE")(w)], "around the stop"),
    ("the stop also kills the controller", _set("U2", IN="+12V_SAFE"), "controller keeps its power"),
    ("no pull-down on the stop signal", _gone("R2"), "cut wire to the stop"),
    ("the stop signal is pulled up", _set("R2", _2="+3V3"), "cut wire to the stop"),
    ("the stop signal works the other way", _set("S1", _21="GND"), "cut wire to the stop"),
    ("the rail is measured in front of the stop", _set("R3", _1="+12V"), "measured behind"),
    ("the clamp the wrong way round", _set("D4", K="RAIL_OK", A="+3V3"), "held near 3.3 V"),
    ("no clamp", _gone("D4"), "held near 3.3 V"),
    ("nothing empties the capacitors", _gone("R16"), "are emptied"),
    ("the bleed resistor in front of the stop", _set("R16", _1="+12V"), "are emptied"),
    ("no resistor on the motor input", _gone("R8"), "motor stays off"),
    ("the motor input pulled up", _set("R8", _2="+3V3"), "motor stays off"),
    ("no resistor on the servo signal", _gone("R13"), "no signal"),
    ("the second motor input is wired", _set("U4", IN2="MOTOR_IN"), "backwards"),
    ("the motor turned", _set("M1", **{"M+": "M-", "M-": "M+"}), "backwards"),
    ("no current limit", _gone("R9"), "current has a limit"),
    ("a beam without its resistor to ground", _gone("R31"), "light beam"),
    ("a beam without a filter", _gone("C12"), "light beam"),
    ("a lamp straight on 5 V", lambda w: [_gone("R23")(w), _set("B4", A="+5V")(w)], "light beam"),
    ("a beam on a pin without ADC1", _move("GPIO32", "GPIO4"), "light beam"),
    ("one pin for two signals", _set("U1", GPIO21="MOTOR"), "pin of its own"),
    ("the lamp on a start pin", _move("GPIO21", "GPIO12"), "while the ESP32 starts, for its flash"),
    ("the serial line on the USB pins", _move("GPIO16", "GPIO3"), "for its flash or its USB"),
    ("the motor on a pin that only reads", lambda w: [_move("GPIO36", "GPIO4")(w), _move("GPIO25", "GPIO36")(w)], "only read"),
    ("the supply on a pin without ADC1", _move("GPIO33", "GPIO13"), "supply divider"),
    ("12 V on the stop signal", _set("S1", _21="+12V"), "sees 5 V or 12 V"),
    ("a beam on 5 V", _set("B2", V="+5V"), "sees 5 V or 12 V"),
    ("no lower resistor at the rail", _gone("R4"), "sees 5 V or 12 V"),
    ("a far too small upper resistor", lambda w: next(c for c in w if c["ref"] == "R5").update(ohm=1000), "sees 5 V or 12 V"),
    ("the encoder straight on the ESP32", _set("U1", GPIO23="ENC_RAW"), "encoder goes through"),
    ("no lower resistor at the encoder", _gone("R11"), "encoder goes through"),
    *((f"{ref} with {ohm} ohm", _part(ref, ohm=ohm), rule) for ref, rule in (("R1", "swapped supply"), ("R2", "cut wire to the stop"), ("R7", "motor stays off"), ("R8", "motor stays off"), ("R12", "no signal"), ("R13", "no signal"),
                                                                              ("R14", "reset wire"), ("R15", "ready lamp")) for ohm in (10_000_000, 10)),
    ("a tiny capacitor at 5 V", _part("C2", farad=1e-6), "has a capacitor"),
    ("a big capacitor at the reset", _part("C7", farad=1e-3), "reset wire"),
    ("a light beam's socket for the stop", _part("S1", footprint=next(c["footprint"] for c in WIRING if c["ref"] == "B1")), "No other plug fits"),
    ("the motor's socket for a beam", _part("B3", footprint=next(c["footprint"] for c in WIRING if c["ref"] == "M1")), "No other plug fits"),
    ("the servo's pins for the serial cable", _part("J12", footprint=next(c["footprint"] for c in WIRING if c["ref"] == "M2")), "No other plug fits"),
    ("no pull-up on the reset", _gone("R14"), "reset wire"),
    ("no serial plug", _gone("J12"), "USB plug"),
    ("the serial plug brings power", _set("J12", V="+5V"), "USB plug"),
    ("no capacitor at the servo", _gone("C6"), "has a capacitor"),
    ("a capacitor the wrong way round", _set("C2", **{"+": "GND", "-": "+5V"}), "has a capacitor"),
    ("the driver without its small capacitor", _gone("C5"), "has a capacitor"),
]


def test_the_wiring_keeps_every_rule():
    assert [r["name"] for r in rules.wiring_rules() if not r["passed"]] == []


@pytest.mark.parametrize(("change", "rule"), [s[1:] for s in SABOTAGE], ids=[s[0] for s in SABOTAGE])
def test_a_mistake_is_caught_by_the_right_rule(change, rule):
    wires = copy.deepcopy(WIRING)
    change(wires)
    found = [r for r in rules.wiring_rules(wires) if rule in r["name"]]
    assert len(found) == 1 and not found[0]["passed"]


def test_every_rule_can_fail():
    assert all(any(rule in r["name"] for *_, rule in SABOTAGE) for r in rules.wiring_rules())


# --- calculations ---

def _rows():
    return {r["name"]: r for r in rules.calculations()}


def test_the_calculations_say_what_fits_and_what_is_marginal():
    rows = _rows()
    assert len(rows) == len(rules.calculations()) and not [n for n, r in rows.items() if r["result"] == "fail"]
    assert {n for n, r in rows.items() if r["result"] == "warn"} == {
        "Current that our parts take from +3.3 V", "Current through one pin of a plug, worst", "The fuse opens on a dead short", "Light for a clear beam at 76 mm", "Light for a clear beam at 152 mm", "Sensor wire shorted to 3.3 V",
        "Supply signal while D1 holds a spike", "Rail signal at the adapter's worst fault", "Belt rolls on after the stop, fastest motor", "Chute moves on after the stop, belt rolling", "Controller runs on out of C1 when the supply fails", "Encoder pulses for each millimetre"}


def test_the_numbers_agree_with_a_second_way_to_work_them_out():
    rows = _rows()
    assert rows["Motor current limit, highest"]["value"] == pytest.approx(69 / 81.18, abs=1e-3)
    # Node equations instead of the divider formula.
    volts = rules.beam_volts(3_900)["dark_low"]
    assert (3.3 * 0.97 - volts) / (30_900 * 1.01) == pytest.approx(volts / 9_900)
    assert rows["Encoder signal, lowest, if it only has a pull-up"]["value"] == pytest.approx(4.8 * 38.61 / (38.61 + 32 * 1.01), abs=1e-3)
    # Power in = power out / efficiency, for the whole machine with everything blocked.
    lamps, volts = 5 * 4.2 / 99, 12 * 0.97 - 0.1
    needs = 0.927 + (1.8 + 0.4 / 1.2 * 0.4 + 0.5 + lamps + 0.01) * 5 / 0.85 / volts + volts / 2_200
    assert rules.supply() == {"needs_ma": pytest.approx(needs * 1000, abs=1), "gives_ma": 5000}


@pytest.mark.parametrize(("name", "value", "row"), [
    ("R_ILIM", 15_000, "Motor current limit, highest"), ("R_ILIM", 220_000, "Current left for the belt under that limit"), ("R_ILIM", 390_000, "Torque left at the lowest limit"), ("R_LED", 47, "Lamp current of a light beam, highest"), ("R_BOTTOM", 4_700, "Clear beam, lowest reading"),
    ("R_HEAD", 470, "Clear beam, highest reading"), ("R_DARK", 5_000, "Blocked beam, highest reading"), ("R_DARK", 100_000, "Blocked beam, lowest reading"), ("R_SUP_BOTTOM", 33_000, "Supply signal at 13.2 V"),
    ("R_RAIL_BOTTOM", 22_000, "Rail signal at the lowest supply"), ("R_ENC_TOP", 47_000, "Encoder signal, lowest, if the encoder drives its wire"), ("R_ENC_TOP", 1_000, "Encoder signal, highest"), ("FUSE_A", 1.0, "The fuse holds"), ("R_BLEED", 1_000, "Heat in R16 at the adapter's worst fault")])
def test_a_worse_value_makes_the_right_calculation_fail(monkeypatch, name, value, row):
    monkeypatch.setattr(rules, name, value)
    assert _rows()[row]["result"] == "fail"


def test_the_values_before_the_fixes_are_noticed(monkeypatch):
    for name, value in (("FUSE_A", 2.5), ("R_ILIM", 47_000), ("R_HEAD", 3_900)):
        monkeypatch.setattr(rules, name, value)
    monkeypatch.setattr(rules.microfactory, "ROLLER_MM", 25)
    rows = _rows()
    for name in ("The fuse opens on a long overload", "Motor current limit against a blocked motor", "Driver chip at its highest current limit", "Clear beam inside the range the ADC measures well", "Motor speed, slowest motor and lowest supply"):
        assert rows[name]["result"] == "warn", name


# --- parts and texts ---

def test_every_number_names_its_fact_and_every_guess_says_so():
    facts = {(p["id"], f["what"]): f for p in rules.PARTS for f in p["facts"]}
    for key, (value, _, part, what) in rules.FACT.items():
        found = facts[part, what]
        numbers = [float(x) for x in re.findall(r"\d+(?:\.\d+)?", found["value"] + " " + found["quote"])]
        assert found["confirmed"] and any(value == pytest.approx(n * scale) for n in numbers for scale in (1, 0.01, 0.001)), key
    assert all(p["url"].startswith("https://") for p in rules.PARTS) and all(len(f["quote"].split()) < 15 for f in facts.values())
    assert {p["id"] for p in rules.PARTS} == {c["part"] for c in WIRING if c["part"]} | {"esp32_chip"}
    text = json.dumps(rules.calculations(), ensure_ascii=False)
    assert all(rules._say(k).endswith("assumed") for k in rules.ASSUMED) and text.count("assumed") > 20


def test_the_texts_promise_no_protection_that_is_not_there():
    text = json.dumps([rules.SAFETY, rules.BENCH, rules.NOT_COVERED, rules.calculations(), rules.wiring_rules()], ensure_ascii=False)
    assert not re.search(r"blows the fuse|fail-?safe|cannot fail|always stops|guarantees that|is safe\b|certified stop", text)
    assert "Pull the adapter plug" in rules.SAFETY["danger"][0] and "may never open" in text and "does not brake" in text
    assert "mains" in rules.SAFETY["needs_a_qualified_person"][0] and any("machine safety" in x for x in rules.SAFETY["needs_a_qualified_person"])
    assert all(set(r) == {"risk", "effect", "measure"} for r in rules.SAFETY["risks"])
    # The current-limited lab supply comes before the adapter, and the adapter comes last.
    steps = [s for s, _ in rules.BENCH]
    assert "Only now use the 12 V adapter" in steps[-1] and any("limit 100 mA" in s for s in steps[:5]) and "No power" in steps[0]


def test_the_shopping_list_has_every_part_once():
    rows = rules.bom()
    refs = [r for row in rows for r in row["refs"]]
    assert all(refs.count(c["ref"]) == 1 for c in WIRING) and all(row["count"] == len(row["refs"]) for row in rows if row["refs"][0] in {c["ref"] for c in WIRING})
    assert sum(row["count"] for row in rows if row["refs"] == ["Beam heads"]) == 2 * len(BEAMS)


def test_a_jammed_motor_is_left_to_the_firmware():
    limit = next(r for r in rules.calculations() if r["name"] == "Motor current limit against a blocked motor")
    risk = next(r for r in rules.SAFETY["risks"] if r["risk"] == "The motor is blocked")
    assert limit["result"] == "pass" and "does not switch it off" in limit["note"] and f"{64 / 82:.2f} A" in risk["effect"] and "firmware must see it" in risk["measure"]


def test_the_calculations_read_the_small_parts_from_the_wiring(monkeypatch):
    for ref, values, row in (("R7", {"ohm": 10_000}, "Signal level at driver and servo"), ("R12", {"ohm": 10_000}, "Signal level at driver and servo"), ("C12", {"farad": 1e-6}, "Light beam filter, time to settle"), ("C3", {"farad": 1e-6}, "Supply filter, time to settle")):
        wires = copy.deepcopy(WIRING)
        _part(ref, **values)(wires)
        monkeypatch.setattr(rules, "WIRING", wires)
        assert _rows()[row]["result"] == "fail", ref


def test_the_rolling_belt_is_counted_after_a_stop(monkeypatch):
    rows = _rows()
    coast = 144 * 1.03 / 60 * 3.14159 * rules.microfactory.ROLLER_MM / 400
    assert rows["Rail stays over 6.1 V after the stop, belt rolling"]["value"] == pytest.approx(1000 * coast * (1 - 6.1 / 12.36), rel=1e-3)
    # The chute's time, step by step instead of by formula: friction and servo empty the belt's energy and C4.
    volts, seconds, farad = 12.36, 0.0, 0.06 * coast / 12.36 + 264e-6
    while volts > 5.3:
        volts -= (0.06 + 0.16 * 5 / 0.85 / volts) / farad * 1e-5
        seconds += 1e-5
    assert rows["Chute moves on after the stop, belt rolling"]["value"] == pytest.approx(1000 * (seconds + 564e-6 * 5.2**2 / 2 / 0.8), rel=0.01)
    monkeypatch.setattr(rules, "STOP_SETTLE_MS", 500)
    assert _rows()["Rail signal after the stop is pressed"]["result"] == "fail"


def test_the_bench_steps_leave_nothing_unplugged_and_the_33_volts_come_first():
    steps = [s for s, _ in rules.BENCH]
    at = lambda text: next(i for i, s in enumerate(steps) if text in s)
    assert at("3.3 V from a second lab supply") < at("the right way round") < at("holes of GPIO33")
    assert at("loosen the wire") < at("Fasten that wire again") < at("Plug in the motor") < at("Plug in the servo") < at("while the servo moves") < at("Put the ESP32 in, plug in motor, servo and beams")
    assert "12 V, and the motor stands still" == rules.BENCH[at("Plug in the motor")][1]
    # Without the 3.3 V supply D4 feeds R2, R14 and the beams' nets: 12 V through R3 and D4 into R2, beside R4.
    amps = lambda pin: (12 - pin) / 100_000 - pin / 33_000 - (pin - 0.24) / 10_000
    assert amps(0.8) > 0 > amps(1.1)


def test_shorted_power_parts_are_named_as_risks():
    risks = {r["risk"]: r for r in rules.SAFETY["risks"]}
    for part in ("U4", "U3"):
        found = next(r for name, r in risks.items() if part in name)
        assert "Only the stop button or the adapter plug" in found["measure"]
