"""The digital twin of the Microfactory. No test here, and nothing in the twin, can reach hardware."""
import random
from pathlib import Path

import pytest

from dagsmith import microfactory as m, twin as t

OBJ = t._obj


@pytest.mark.parametrize("seed", [1, 2, 3])
@pytest.mark.parametrize("id", [s[0] for s in t.SCENARIOS])
def test_every_fault_is_noticed_and_handled(id, seed):
    made = t.judge(id, seed)
    assert made["passed"], [c["name"] for c in made["checks"] if not c["passed"]]


def test_a_judge_that_cannot_fail_proves_nothing(monkeypatch):
    """Break the controller on purpose. The scenario that guards the rule must notice."""
    def broken(name, value, id):
        with monkeypatch.context() as x:
            x.setattr(t, name, value)
            assert not t.judge(id)["passed"], (name, id)
    broken("SURE", 0.0, "F02")
    broken("MIN_LIGHT", 0, "F03")
    broken("VALID", (-1, 5000), "F04")
    broken("LINK_LOST", 10**9, "F08")
    broken("TRIES", 1, "F14")
    broken("COMMANDS", {**t.COMMANDS, "MOTOR": 1}, "F10")
    broken("SUPPLY", (0, 99_999), "F11")
    broken("ANSWER", 10**9, "F09")
    broken("EMPTY", 0, "F18")


def second_object(at, controller=t.Controller):
    """A blue object comes while the red one is in work. Whatever happens, no record may be wrong."""
    r = t.simulate([OBJ(1), OBJ(at, "blue", force=True), OBJ(at + 0.5, "green"), OBJ(at + 0.6)], 25, 1, controller)
    fell = [(x["t"], x["text"].split()) for x in r["log"] if x["kind"] == "landed"]
    for x in r["records"]:
        words = [w for when, w in fell if when <= x["t"]][-1]
        assert x["sorted"] and words[1] == x["wanted"] == x["bin"] == words[-1], (at, x, words)
    codes = [f["code"] for f in r["faults"]]
    assert codes == ["E_SORT"] and len(r["records"]) == 1 or not codes and len(r["records"]) == len(fell) == len(r["items"]) == 4, (at, codes, r["records"], fell)
    return codes


def test_a_second_object_is_never_recorded_as_another_one():
    """The entry time in steps of 0.05 s. Before this rule every later object lay in the wrong bin and was recorded as sorted."""
    codes = [second_object(at / 20) for at in range(24, 181)]
    assert codes == sorted(codes, reverse=True) and 60 < codes.count(["E_SORT"]) < 120  # too early is a fault, and after that all is normal


def test_a_beam_that_stays_blocked_in_the_empty_run_is_a_fault():
    r = t.simulate([OBJ(1), {"at": 3.2, "do": "fault", "fault": "glitch"}, {"at": 8, "do": "fault", "fault": "entry_stuck"}], 25)
    assert [f["code"] for f in r["faults"]] == ["E_ENTRY_STUCK"] and "ran empty" in r["faults"][0]["text"] and r["faults"][0]["t"] < 17
    for fault, code in (("stall", "E_STALL"), (None, "E_STOP")):
        event = {"at": 8, "do": "fault", "fault": fault} if fault else {"at": 8, "do": "stop"}
        r = t.simulate([OBJ(1), {"at": 3.2, "do": "fault", "fault": "glitch"}, event], 12)
        before = next(f for f in r["trace"] if f[0] == 7.9)
        assert before[1] == "EMPTYING" and before[4] and [f["code"] for f in r["faults"]] == [code] and not r["trace"][-1][4]


def test_normal_work_sorts_and_records_every_object_once():
    r = t.simulate(m.NORMAL, 60)
    assert [x["where"] for x in r["items"]] == ["red", "green", "blue", "unknown", "blue", "red", "green", "unknown"] and not r["faults"]
    assert [x["number"] for x in r["records"]] == list(range(1, 9)) and all(x["sorted"] for x in r["records"])
    assert r["summary"]["per_minute"] >= 8 and r["trace"] == t.simulate(m.NORMAL, 60)["trace"]  # the same input gives the same run


def test_random_trouble_never_moves_a_stopped_machine_or_hides_a_wrong_bin():
    for seed in range(25):
        rng = random.Random(seed)
        events = [OBJ(round(rng.uniform(0, 20), 1), rng.choice(list(t.COLORS)), rng.choice(t.SHAPES)) for _ in range(4)]
        for _ in range(3):
            at, fault = rng.uniform(0, 18), rng.choice([f for f in t.FAULTS])
            events += [{"at": at, "do": "fault", "fault": fault}, {"at": at + 6, "do": "fix", "fault": fault}, {"at": at + 6.5, "do": "clear"}, {"at": at + 7, "do": "reset"}]
        stop = rng.uniform(3, 15)
        events += [{"at": stop, "do": "stop"}, {"at": stop + 4, "do": "release"}]
        r = t.simulate(events, 30, seed)
        for f in r["trace"]:
            row = dict(zip(r["trace_fields"], f))
            if stop + 0.4 < row["t"] < stop + 4:
                assert row["speed"] == 0, (seed, row)
            if row["state"] in ("FAULT", "EMERGENCY_STOP"):
                assert not row["motor"], (seed, row)
        wrong = [x for x in r["items"] if x["where"] in t.BINS and x["where"] not in (x["color"], "unknown")]
        assert not wrong or any(f["code"] == "E_SORT" for f in r["faults"]), (seed, wrong, r["faults"])


def test_the_host_has_no_word_for_a_motor_and_a_bad_frame_changes_nothing():
    assert set(t.COMMANDS) == {"BEAT", "CLASS", "ACK"}
    for text in ("", "*", "1|BEAT*0000", "x|BEAT*FFFF", "1|" + "A" * 90, t.frame(1, "BEAT")[:-1], "²|BEAT*" + f"{t.crc('²|BEAT'):04X}"):
        assert t.unframe(text) is None, text
    assert t.unframe(t.frame(7, "CLASS", 1, "red", 99)) == (7, ["CLASS", "1", "red", "99"]) and t.crc("123456789") == 0x29B1  # the known check value
    con = t.Controller(linked=True, state="CLASSIFYING", request=3)
    good = lambda *frames: t.Inputs(3000, [3000] * 4, 0, 12_000, True, False, list(frames))  # noqa: E731
    con.asked = con.heard = 0
    con.step(10, good(t.frame(1, "CLASS", 2, "red", 99)))
    assert con.state == "CLASSIFYING" and not con.answer  # an answer to another question
    con.step(20, good(t.frame(2, "CLASS", 3, "purple", 99)))
    assert con.wanted == "unknown"
    for sure in ("999", "-5", "69", "abc", "²"):
        c = t.Controller(linked=True, state="CLASSIFYING", request=3)
        c.step(10, good(t.frame(1, "CLASS", 3, "red", sure)))
        assert c.wanted == "unknown" and not c.motor, sure


def test_vision_reads_pixels_and_says_when_it_does_not_know():
    rng = random.Random(4)
    hits = {}
    for color in t.COLORS:
        for shape in t.SHAPES:
            for light in (0.6, 0.8, 1, 1.2):
                got = t.classify(t.picture(color, shape, rng, light, 10))
                hits.setdefault((color, got["category"]), 0)
                hits[color, got["category"]] += 1
    assert set(hits) == {("red", "red"), ("green", "green"), ("blue", "blue"), ("yellow", "unknown"), ("white", "unknown")}
    assert t.classify(t.picture(None, "disc", rng))["category"] == "none" and t.classify(t.picture("red", "disc", rng, 0.2))["category"] == "unknown"


def test_api_keeps_runs_and_refuses_nonsense(client):
    made = client.post("/api/microfactory/runs", json={"scenario": "F06"}).json()
    assert made["summary"]["codes"] == ["E_STALL"] and made["result"]["trace"] and made["name"] == "F06 Belt stalled"
    own = client.post("/api/microfactory/runs", json={"name": "Two", "seconds": 20, "events": [{"at": 1, "do": "object", "color": "red"}, {"at": 2, "do": "object", "color": "green", "shape": "square"}]}).json()
    assert own["summary"]["in_the_right_bin"] == 2 and own["scenario"] is None
    lines = client.get("/api/microfactory/runs").json()
    assert [x["name"] for x in lines] == ["Two", "F06 Belt stalled"] and "result" not in lines[0]
    assert client.get(f"/api/microfactory/runs/{own['id']}").json() == own and client.get("/api/microfactory/runs/no").status_code == 404
    for body in ({}, {"scenario": "F99"}, {"events": [{"at": 1, "do": "object"}]}, {"events": [{"at": 1, "do": "motor"}]}, {"events": [{"at": 1, "do": "fault"}]}, {"scenario": "F06", "seed": -1},
                 {"events": [{"at": 50, "do": "stop"}], "seconds": 10}, {"scenario": "normal", "seconds": 9999}, {"events": [{"at": 1, "do": "stop"}] * 101}):
        assert client.post("/api/microfactory/runs", json=body).status_code == 422, body
    assert client.post("/api/microfactory/runs", json={"scenario": "F06", "project_id": "nope"}).status_code == 404
    assert client.get("/api/events").json()[0]["safety_class"] == "SIMULATION"


def test_the_check_round_ties_requirements_to_scenarios(client):
    made = client.post("/api/microfactory/checks", json={}).json()
    assert made["summary"]["passed"] == made["summary"]["of"] == len(t.SCENARIOS) + 1
    states = {r["id"]: r["state"] for r in made["result"]["requirements"]}
    assert states["R14"] == "not shown" and set(states.values()) == {"not shown", "shown in the twin"}
    known = {"normal", *(s[0] for s in t.SCENARIOS)}
    assert all(set(r[3]) <= known for r in m.REQUIREMENTS) and {x for r in m.REQUIREMENTS for x in r[3]} == known


def test_the_twin_cannot_reach_the_outside():
    text = Path(t.__file__).read_text("utf-8") + Path(m.__file__).read_text("utf-8")
    assert not any(word in text for word in ("import serial", "subprocess", "run_tool", "from . import hardware", "socket", "providers"))


def test_the_document_is_the_design():
    doc = Path(t.__file__).parents[2] / "docs/microfactory/DESIGN.md"
    assert doc.read_text("utf-8") == m.design_text(), "Write it again: python -c \"from dagsmith import microfactory as m; print(m.design_text(), end='')\""
