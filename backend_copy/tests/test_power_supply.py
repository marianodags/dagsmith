"""The reference power supply. Most tests use plain numbers. The live tests run the real ngspice, KiCad and Zig when they are installed."""
import copy
import json
import re
import threading
import time

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select

from dagsmith import config, db, eda, pcb, power_supply, reference, spice
from dagsmith.base import AgentError
from dagsmith.capabilities import TOOLS_PY
from dagsmith.safety import run_tool

URL = "/electronics/reference/power-supply"


def tool(what, exe, args, safety_class, timeout, **options):
    return run_tool(exe, args, safety_class=safety_class, timeout=timeout, **options)


@pytest.fixture
def api(client):
    for old in reference._folder().glob("*"):
        old.unlink()
    app = FastAPI()
    app.include_router(reference.router)
    with TestClient(app) as c:
        yield c


def finished(api, build_id):
    for _ in range(100):
        row = next(r for r in api.get(f"{URL}/builds").json() if r["id"] == build_id)
        if row["state"] != "running":
            return row
        time.sleep(0.05)
    raise AssertionError("The build did not end")


# --- design ---

def test_the_numbers_fit_and_the_formulas_agree_with_each_other():
    rows = {r["name"]: r for r in power_supply.calculations()}
    assert not [r["name"] for r in rows.values() if r["result"] == "fail"]
    assert rows["Would a 12 V adapter do?"]["result"] == "warn" and rows["Heat sink temperature, shorted for hours"]["result"] == "warn"
    assert power_supply.vset(10) * power_supply.V_GAIN - power_supply.V_BIAS == pytest.approx(10)
    # The node equation of the divider, written another way than in the module.
    fb = power_supply.vset(10)
    assert (10 - fb) / 42_200 + (3.3 - fb) / 2_200_000 == pytest.approx(fb / 10_000)
    assert power_supply.ntc_ohm(25) == pytest.approx(10_000)


def test_a_worse_part_makes_a_calculation_fail(monkeypatch):
    monkeypatch.setattr(power_supply, "VIN_LOW", 11.64)  # a 12 V adapter
    assert next(r for r in power_supply.calculations() if r["name"].startswith("Input voltage needed"))["result"] == "fail"
    good, detail, _ = reference.fits(power_supply.calculations())
    assert not good and "1 do not fit" in detail


def test_the_limits_count_every_tolerance():
    rows = {r["name"]: r for r in power_supply.calculations()}
    assert power_supply.MIN_MA == 100 and "from 100 mA to 1 A" in next(r["text"] for r in power_supply.REQUIREMENTS if r["id"] == "R3")
    # Worked out by hand: 5.25 % of the current through R4, and 31.5 mV of offsets at 1.64 V/A.
    assert rows["Error of the limit at 100 mA, the lowest setting"]["value"] == pytest.approx(0.0525 * 121.7 + 31.5 / 1.64, abs=0.05)
    assert rows["Lowest real limit when 1 A is set"]["value"] == pytest.approx(0.927, abs=0.001) and rows["Would a limit of 20 mA work?"]["result"] == "warn"
    # R3 with its tolerance, and the heat at the real case temperature instead of 25 °C.
    assert "1 %" in next(c["name"] for c in power_supply.WIRING if c["ref"] == "R3")
    hot = rows["Second current limit, hot parts"]
    assert hot["value"] == pytest.approx(0.53 / 0.4747, abs=0.001) and hot["value"] > rows["Largest load current in current limit"]["value"]
    heat = rows["Heat in the pass transistor, output shorted"]
    assert heat["limit"].startswith("33.2 W") and heat["result"] == "pass"
    assert rows["Inside the pass transistor on the second limit only"]["result"] == "warn"


def test_the_texts_promise_no_protection_that_is_not_there():
    risks = " ".join(r["risk"] + r["measure"] for r in power_supply.SAFETY["risks"])
    assert "15 V" in power_supply.SAFETY["danger"][0] and "Pull the adapter plug" in power_supply.SAFETY["danger"][0]
    assert "battery" in risks and any("battery" in step for step, _ in power_supply.BENCH) and any("battery" in r["acceptance"] for r in power_supply.REQUIREMENTS)
    everything = json.dumps(power_supply.design(), ensure_ascii=False)
    assert "blows the fuse" not in everything and "against a reversed load" not in everything


def test_the_wiring_rules_notice_mistakes():
    assert all(r["passed"] for r in power_supply.wiring_rules())
    for ref, pin, net, rule in (("R15", "2", "+3V3", "stays off"), ("S1", "2", "GND", "hand switch"), ("R4", "1", "E1", "both resistors"), ("U6", "IN", "VJACK", "fuse"), ("R9", "2", "LOOSE", "at least two")):
        wires = copy.deepcopy(power_supply.WIRING)
        next(c for c in wires if c["ref"] == ref)["pins"][pin] = net
        assert [r for r in power_supply.wiring_rules(wires) if rule in r["name"] and not r["passed"]], ref


def test_the_simulated_circuit_is_the_drawn_circuit():
    text = power_supply.netlist("RLOAD load 0 11")
    lines = {x.split()[0]: x.split() for x in text.split(".model")[0].splitlines()[1:]}
    for c in power_supply.WIRING:
        if c["ref"] in power_supply.NOT_SIMULATED:
            continue
        assert {c["ref"], f"X{c['ref']}", f"X{c['ref']}A", f"R{c['ref'][0]}{c['ref'][1:]}"} & set(lines), c["ref"]
    assert lines["R5"][1:] == ["out", "fb", "42200"] and lines["XQ1"][1:4] == ["vcc", "bq", "e1"] and lines["Q2"][1:4] == ["base", "e1", "sp"]
    assert "LOPEN out opened" in power_supply.netlist("RLOAD load 0 11", broken="R5")


def test_the_board_has_every_wire_and_only_known_footprints():
    spec = power_supply.board_spec()
    pcb.check_spec(spec)
    assert set(spec) == {"name", "width_mm", "height_mm", "clearance_mm", "parts", "nets", "notes"} and len(spec["parts"]) <= 60
    refs = [p["ref"] for p in spec["parts"]]
    assert len(set(refs)) == len(refs) and all(re.fullmatch(r"[A-Z]{1,3}[0-9]{1,3}", r) and not re.fullmatch(r"H\d+", r) for r in refs)
    on_board = {n for p in spec["parts"] for n in p["pads"].values()}
    assert on_board == set(power_supply._nets(power_supply.WIRING)) and set(spec["nets"]) <= on_board
    assert all(re.fullmatch(r"[A-Za-z0-9+-]{1,8}", pad) for p in spec["parts"] for pad in p["pads"])
    # A thin track may only go to a pad that carries little current, and never in the load's way.
    thin = {pad for net in spec["nets"].values() for pad in net.get("thin", [])}
    assert not {pad.split()[0] for pad in thin} & {"J1", "F1", "Q1", "R3", "R4", "J3", "D3", "D4", "D5", "C1", "C8", "U6"}
    kicad = eda.find("kicad")
    if kicad.status != "available":
        pytest.skip("KiCad is not installed")
    from pathlib import Path
    library = Path(kicad.path).parents[1] / "share/kicad/footprints"
    for p in spec["parts"]:
        folder, name = p["footprint"].split(":")
        text = (library / f"{folder}.pretty" / f"{name}.kicad_mod").read_text("utf-8")
        assert set(p["pads"]) <= set(re.findall(r'\(pad "([^"]+)"', text)), p["ref"]


def test_facts_name_their_source_or_say_that_they_are_not_confirmed():
    for p in power_supply.PARTS:
        for f in p["facts"]:
            assert not f["confirmed"] or p["url"].startswith("https://"), p["name"]
            assert len(f["quote"].split()) < 15
    assert {p["id"] for p in power_supply.PARTS} >= {c["part"] for c in power_supply.WIRING if c["part"]}


def test_every_requirement_names_real_checks():
    known = {id for id, *_ in power_supply.checks()}
    assert all(set(r["checks"]) <= known for r in power_supply.REQUIREMENTS)
    assert "needs_a_qualified_person" in power_supply.SAFETY and "mains" in power_supply.SAFETY["needs_a_qualified_person"][0]


# --- judging ---

def test_a_value_outside_its_limit_fails():
    run = {"measures": [power_supply._measure("Dip", "min", "v(out)", 9.5, 10, "5 %")]}
    result = {"status": "ran", "measurements": [{"name": "Dip", "value": 9.4, "unit": "V"}]}
    assert not power_supply.judge(run, result)[0]["passed"]
    result["measurements"][0]["value"] = None
    assert not power_supply.judge(run, result)[0]["passed"]
    with pytest.raises(AgentError, match="no luck"):
        power_supply.judge(run, {"status": "failed", "detail": "no luck"})


def test_a_loop_with_little_margin_fails():
    waves = {"x": {"values": [10, 100, 1000, 10000]}, "y": [{"name": "v(out)", "values": [40, 20, -1, -6], "phase": [90, 60, 20, -10]}]}
    rows = power_supply.judge({"margin": "v(out)", "measures": []}, {"status": "ran", "waveforms": waves, "measurements": []})
    assert [(r["value"], r["passed"]) for r in rows] == [(20, False), (6, False), (1000, True)]
    waves["y"][0]["values"] = [40, 30, 20, 10]
    with pytest.raises(AgentError):
        power_supply.loop_margins(waves, "v(out)")


# --- building ---

def test_a_check_that_breaks_is_shown_and_the_others_still_run(monkeypatch):
    def broken(tool):
        raise AgentError("It broke")
    monkeypatch.setattr(power_supply, "checks", lambda: [("a", "A", "simulated", broken), ("b", "B", "compiled", lambda t: (True, "fine", {})), ("c", "C", "calculated", lambda t: (None, "no tool", {})),
                                                        ("d", "D", "simulated", lambda t: (False, "too high", {})), ("e", "E", "not_run", None)])
    made = reference.build(power_supply, None)
    assert [i["status"] for i in made["items"]] == ["failed", "compiled", "not_run", "failed", "not_run"] and made["failed"] == 2
    assert made["items"][0]["detail"] == "It broke"


def test_only_one_build_at_a_time_and_it_is_recorded(api, dbs, monkeypatch):
    go = threading.Event()
    monkeypatch.setattr(power_supply, "checks", lambda: [("a", "A", "simulated", lambda t: (go.wait(5), "fine", {}))])
    first = api.post(f"{URL}/build")
    assert first.status_code == 202 and first.json()["state"] == "running"
    assert api.post(f"{URL}/build").status_code == 409
    assert api.get(f"{URL}/builds").json()[0]["state"] == "running"
    go.set()
    done = finished(api, first.json()["id"])
    assert done["state"] == "done" and done["items"][0]["status"] == "simulated"
    for _ in range(100):
        dbs.expire_all()
        rows = dbs.scalars(select(db.AuditLog.outcome).where(db.AuditLog.action == "reference.build")).all()
        if len(rows) == 2:
            break
        time.sleep(0.05)
    assert sorted(rows) == ["ok", "started"]


def test_a_stopped_app_leaves_no_false_success(api):
    reference._save({"id": "old", "created_at": "2026-01-01T00:00:00Z", "state": "running", "items": [{"id": "a", "status": "simulated"}], "error": ""})
    row = api.get(f"{URL}/builds").json()[0]
    assert row["state"] == "interrupted" and "proves nothing" in row["error"]


def test_a_crash_ends_as_failed_and_frees_the_place(api, monkeypatch):
    def crash(*_):
        raise RuntimeError("boom")
    monkeypatch.setattr(reference, "build", crash)
    row = finished(api, api.post(f"{URL}/build").json()["id"])
    assert row["state"] == "failed" and row["error"] == "boom"
    for _ in range(100):
        if reference._one.acquire(blocking=False):
            reference._one.release()
            break
        time.sleep(0.05)
    else:
        raise AssertionError("The place stayed taken")


def test_the_design_is_served_without_running_anything(api, monkeypatch):
    monkeypatch.setattr("dagsmith.safety._contained", lambda *a, **k: pytest.fail("A program was started"))
    body = api.get(URL).json()
    assert body["calculations"] and body["not_covered"] and all(b["status"] == "not_run" for b in body["bench"])
    assert "Users" not in json.dumps(body)


# --- live ---

def test_live_logic_tests_pass():
    if not TOOLS_PY.exists():
        pytest.skip("The tool environment is not installed")
    tests = power_supply.logic_tests(tool)
    assert not [t["name"] for t in tests if not t["passed"]] and len(tests) > 25


def test_live_kicad_finds_no_errors():
    if eda.find("kicad").status != "available":
        pytest.skip("KiCad is not installed")
    good, detail, more = reference.kicad_check(power_supply.circuit())(tool)
    assert good, more


@pytest.mark.parametrize("run", power_supply.simulations(), ids=lambda r: r["id"])
def test_live_simulation_is_inside_its_limits(run):
    if eda.find("ngspice").status != "available":
        pytest.skip("ngspice is not installed")
    good, detail, more = reference.simulation_check(run, power_supply.judge)(tool)
    assert good, more


def test_live_a_design_without_its_base_stopper_is_noticed(monkeypatch):
    """The checks must be able to fail: this circuit really oscillated before R2 was added."""
    if eda.find("ngspice").status != "available":
        pytest.skip("ngspice is not installed")
    wires = copy.deepcopy(power_supply.WIRING)
    next(c for c in wires if c["ref"] == "R2")["ohm"] = 0.1
    monkeypatch.setattr(power_supply, "WIRING", wires)
    results = [reference.simulation_check(r, power_supply.judge)(tool)[0] for r in power_supply.simulations() if r["id"] in ("short", "step", "step_slow")]
    assert not all(results)
