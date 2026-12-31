"""Circuit boards. Most tests use plain numbers and a stand-in for KiCad. The live tests make boards with the real one."""
import io
import json
import math
import re
import zipfile

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select
from test_specialists import report

from dagsmith import circuit, config, db, eda, pcb
from dagsmith.base import AgentError
from dagsmith.capabilities import Capability
from dagsmith.safety import ToolResult, run_tool

RES = "Resistor_THT:R_Axial_DIN0207_L6.3mm_D2.5mm_P10.16mm_Horizontal"


def small(**changes):
    return {"name": "Divider", "width_mm": 40, "height_mm": 30, "notes": ["n"], "nets": {"IN": {"width_mm": 0.8, "why": "1 A"}}, "parts": [
        {"ref": "R1", "value": "10k", "footprint": RES, "pads": {"1": "IN", "2": "OUT"}},
        {"ref": "R2", "value": "10k", "footprint": RES, "pads": {"1": "OUT", "2": "GND"}},
        {"ref": "J1", "value": "Plug", "footprint": "Connector_PinHeader_2.54mm:PinHeader_1x03_P2.54mm_Vertical", "pads": {"1": "IN", "2": "OUT", "3": "GND"}}]} | changes


def part(**changes):
    return small(parts=[small()["parts"][0] | changes, *small()["parts"][1:]])


# --- numbers and spec ---

def test_the_width_follows_the_formula():
    for amps in (0.5, 1, 3):
        area = pcb.width_for(amps) / 0.0254 * pcb.COPPER_MM / 0.0254  # square mils
        assert 0.048 * 10**0.44 * area**0.725 == pytest.approx(amps, rel=0.03)
    assert pcb.width_for(3) == 1.37 and pcb.via_for(1.37) == (1.2, 0.8)
    for bad in (0, -1, 21, math.nan):
        with pytest.raises(AgentError):
            pcb.width_for(bad)


@pytest.mark.parametrize("spec", [
    {}, small(extra=1), small(width_mm=math.nan), small(width_mm=math.inf), small(width_mm=5), small(height_mm=201), small(width_mm="40"), small(width_mm=True), small(parts=[]), small(name="a\nb"),
    small(parts=[{**small()["parts"][0], "ref": f"R{i}"} for i in range(61)]), small(parts=small()["parts"][:1] * 2), small(nets={"LOST": {"width_mm": 1}}), small(nets={"IN": {"width_mm": 9}}),
    part(ref="r1"), part(ref="R1)"), part(ref="H1"), part(footprint="R"), part(footprint="../x:y"), part(footprint="a:../y"), part(footprint="a/b:c"), part(footprint="C:\\x:y"), part(pads={"1": 'a"b'}), part(pads={"1 ": "IN"}),
    small(clearance_mm=0.05), small(nets={"IN": {"width_mm": 1, "thin": ["R1 2"]}}), small(nets={"IN": {"width_mm": 1, "thin": ["R1)"]}}), part(at=[1, 2]), part(at=[1, 2, 45]), part(at=[41, 2, 0]), part(at=[math.nan, 2, 0]), part(at=[-1, 2, 0])])
def test_a_bad_spec_starts_nothing(spec, monkeypatch):
    monkeypatch.setattr(eda, "find", lambda _: pytest.fail("it looked for KiCad"))
    with pytest.raises(AgentError):
        pcb.make(spec, lambda *a, **k: pytest.fail("it ran"))


# --- placing and routing ---

def pad(x, y, net="", h=0.8, back=True):
    return {"x": x, "y": y, "hx": h, "hy": h, "round": True, "hole": 0.8 if back else 0, "hole_x": x, "hole_y": y, "front": True, "back": back, "net": net}


def gap(a, b, c, d):
    """Shortest distance between two line pieces, measured at many points."""
    at = lambda p, q, t: (p[0] + (q[0] - p[0]) * t / 60, p[1] + (q[1] - p[1]) * t / 60)
    return min(math.dist(at(a, b, i), at(c, d, j)) for i in range(61) for j in range(61))


def test_crossing_nets_change_the_layer_and_keep_their_distance():
    pads = [pad(1.5, 10, "A"), pad(28.5, 10, "A"), pad(15, 2, "B", back=False), pad(15, 18, "B", back=False)]  # no way around
    tracks, vias, lost = pcb.Router(30, 20, pads, {"A": 0.5, "B": 0.5}).run()
    assert not lost and {t["net"] for t in tracks} == {"A", "B"}
    for t in tracks:
        assert all(0.5 <= v <= limit - 0.5 for p in (t["a"], t["b"]) for v, limit in zip(p, (30, 20)))
        for u in tracks:
            if t["net"] != u["net"] and t["layer"] == u["layer"]:
                assert gap(t["a"], t["b"], u["a"], u["b"]) >= 0.5 + 0.2
        for p in pads:
            if p["net"] != t["net"] and (t["layer"] == 0 or p["back"]):
                assert gap(t["a"], t["b"], (p["x"], p["y"]), (p["x"], p["y"])) >= 0.8 + 0.25 + 0.2
    assert all(v["net"] in "AB" and v["drill"] < v["size"] for v in vias) and any(t["layer"] for t in tracks)


def test_a_net_behind_a_wall_is_reported_as_lost():
    wall = [pad(15, y * 1.2) for y in range(18)]
    assert pcb.Router(30, 20, [pad(5, 10, "A"), pad(25, 10, "A"), *wall], {"A": 0.5}).run()[2] == ["A"]
    assert pcb.Router(30, 20, [pad(5, 10, "A"), pad(25, 10, "A"), *wall[:9]], {"A": 0.5}).run()[2] == []


def test_a_thin_pad_ends_a_branch_and_the_heavy_way_stays_wide():
    pads = [pad(3, 10, "A"), pad(15, 10, "A", h=0.2, back=False) | {"thin": True}, pad(27, 10, "A")]
    tracks, _, lost = pcb.Router(30, 20, pads, {"A": 1}, thin_mm=0.3).run()
    wide = [t for t in tracks if t["width"] == 1]
    assert not lost and {t["width"] for t in tracks} <= {1, 0.3} and min(min(t["a"][0], t["b"][0]) for t in wide) < 4 and max(max(t["a"][0], t["b"][0]) for t in wide) > 26


def test_a_net_in_the_way_is_taken_out_and_routed_again():
    """B is wider, so it goes first and closes the only gap. It has another way, A has not."""
    wall = [pad(15, y * 1.2, h=0.6) for y in range(4, 18)]
    pads = [pad(13, 3, "A", h=0.4), pad(17, 3, "A", h=0.4), pad(5, 3, "B", h=0.4), pad(5, 8, "B", h=0.4), *wall]
    tracks, vias, lost = pcb.Router(30, 20, pads, {"A": 0.3, "B": 0.5}).run()
    assert not lost and {t["net"] for t in tracks} == {"A", "B"}


def test_the_ground_area_joins_what_it_reaches():
    tracks, vias, lost = pcb.Router(30, 20, [pad(5, 10, "GND"), pad(25, 10, "GND"), pad(15, 5, "GND", back=False)], {"GND": 0.8}, zone="GND").run()
    assert not lost and len(vias) == 1 and all(math.dist(t[e], (15, 5)) < 4 for t in tracks for e in "ab")


def test_parts_are_placed_apart_and_on_the_board():
    s = pcb.check_spec(small())
    shapes = {p.footprint: {"box": [-1, -1.5, 11, 1.5], "pads": [{"number": "1", "x": 0, "y": 0}, {"number": "2", "x": 10, "y": 0}]} for p in s.parts} | {pcb.HOLE: {"box": [-3.4] * 2 + [3.4] * 2, "pads": []}}
    at, holes = pcb.place(s, shapes)
    boxes = [pcb._box(shapes[p.footprint], at[p.ref]) for p in s.parts] + [pcb._box(shapes[pcb.HOLE], h) for h in holes]
    assert len(holes) == 4 and all(pcb._apart(a, b, 0.3) for i, a in enumerate(boxes) for b in boxes[:i]) and all(0 <= b[0] and b[2] <= 40 and 0 <= b[1] and b[3] <= 30 for b in boxes)
    with pytest.raises(AgentError, match="no room"):
        pcb.place(pcb.check_spec(small(width_mm=12, height_mm=10)), shapes)


# --- KiCad's report ---

BAD = {"severity": "error", "type": "clearance", "description": "Too close", "items": [{"description": "Pad 1 [IN] of R1"}]}
OPEN = {"severity": "error", "type": "unconnected_items", "description": "Missing connection", "items": [{"description": "Pad 1 [OUT] of R1 on F.Cu"}, {"description": "Pad 2 [OUT] of J1"}]}


def drc(violations=(), unconnected=()):
    return {"kicad_version": "10.0.9", "violations": list(violations), "unconnected_items": list(unconnected)}


@pytest.mark.parametrize("found,open_ends,status", [([], [], "rule_checked"), ([BAD | {"severity": "warning"}], [], "rule_checked"), ([], [OPEN], "not_routed"), ([BAD], [OPEN], "has_errors"), ([BAD | {"severity": "warning"}] * 300 + [BAD], [], "has_errors")])
def test_the_state_follows_the_report(found, open_ends, status):
    read = pcb.parse_drc(json.dumps(drc(found, open_ends)))
    assert pcb.status_of(read) == status and read["unconnected"] == len(open_ends) and read["open_nets"] == (["OUT"] if open_ends else [])


@pytest.mark.parametrize("text", ["", "[]", "{}", '{"violations": []}', '{"violations": [], "unconnected_items": []}', json.dumps(drc() | {"violations": {}}), json.dumps(drc([BAD | {"severity": "odd"}])), json.dumps(drc([{"severity": "error"}])), json.dumps(drc([], [OPEN | {"items": []}]))])
def test_garbage_is_never_a_clean_board(text):
    with pytest.raises(AgentError, match="could not be read"):
        pcb.parse_drc(text)


# --- the project's own board ---

@pytest.mark.parametrize("ids", [None, ("controller", "soil_sensor"), ("controller", "pump", "mosfet", "diode")])
def test_the_carrier_board_has_every_connection_of_the_circuit(ids):
    made = circuit.build(report(ids) if ids else report())
    spec = pcb.irrigation_spec(made)
    pcb.check_spec(spec)
    pads = {p["ref"]: p["pads"] for p in spec["parts"]}
    rows = {**{f"J2.{i}": n for i, n in enumerate(pcb.J2, 1)}, **{f"J3.{i}": n for i, n in enumerate(pcb.J3, 1)}}
    esp = {(rows[f"{r}.{i}"], net) for r in ("J2", "J3") for i, net in pads[r].items()}
    assert esp == set(next(c for c in made["components"] if c["kind"] == "controller")["pins"].items()) and len(pcb.J2) == len(pcb.J3) == 19
    on_board = sorted(n for r, p in pads.items() if r not in ("J2", "J3") for n in p.values())
    assert on_board == sorted(n for c in made["components"] if c["kind"] != "controller" for n in c["pins"].values())
    if "Q1" in pads:
        assert pads["Q1"] == {"1": "GATE", "2": "GND", "3": "PUMP_LOW"} and pads["D1"] == {"1": "PUMP_5V", "2": "PUMP_LOW"} and spec["nets"]["PUMP_5V"]["width_mm"] == pcb.width_for(2.1)


def test_another_circuit_is_refused():
    for change in ({"kind": "relay"}, {"ref": "R9"}, {"pins": {"1": "A"}}):
        made = circuit.build(report())
        next(c for c in made["components"] if c["ref"] == "R1").update(change)
        with pytest.raises(AgentError):
            pcb.irrigation_spec(made)


# --- API ---

@pytest.fixture
def api(client, dbs, monkeypatch, tmp_path):
    monkeypatch.setattr(config, "DATA", tmp_path)
    app = FastAPI()
    app.include_router(pcb.router, prefix="/api")
    dbs.add(db.Project(id="p", slug="p", name="Waterer"))
    dbs.flush()
    dbs.add(db.EngineeringTask(id="t", project_id="p", round=1, position=1, key="T1", agent="a", title="x", status="succeeded"))
    dbs.flush()
    dbs.add(db.Artifact(id="a", project_id="p", task_id="t", type="CircuitDesign", version=1, author="a", model="m", content=circuit.build(report())))
    dbs.commit()
    return TestClient(app)


def test_a_board_is_kept_and_only_its_own_files_come_out(api, dbs, monkeypatch, tmp_path):
    made = {"files": {"board.kicad_pcb": "(kicad_pcb)", "preview.png": b"\x89PNG"}, "drc": {"errors": [], "warnings": [], "unconnected": 0}, "status": "rule_checked", "routed": 1, "nets": 1, "board": {}, "version": "KiCad 10", "not_covered": ["x"]}
    monkeypatch.setattr(pcb, "make", lambda spec, tool: dict(made))
    monkeypatch.setattr(eda, "drawing", lambda tool, circuit: {"schematic.pdf": b"%PDF"})
    url = "/api/electronics/boards"
    first = api.post(f"{url}/p").json()
    assert first["approved"] is False and [f["name"] for f in first["files"]] == ["board.kicad_pcb", "preview.png", "schematic.pdf"]
    dbs.add(db.Decision(artifact_id="a", approved=True))
    dbs.commit()
    second = api.post(f"{url}/p").json()
    assert second["approved"] is True and api.get(f"{url}/{first['id']}").json() == first and [b["id"] for b in api.get(url).json()] == [second["id"], first["id"]] and api.get(f"{url}?project_id=q").json() == []
    got = api.get(f"{url}/{first['id']}/files/board.kicad_pcb")
    assert got.content == b"(kicad_pcb)" and "attachment" in got.headers["content-disposition"] and api.get(f"{url}/{first['id']}/preview").headers["content-type"] == "image/png"
    (tmp_path / "secret").write_text("s")
    for path in ("files/record.json", "files/..%5C..%5Csecret", "files/%2e%2e%2f%2e%2e%2fsecret", "files/other"):
        assert api.get(f"{url}/{first['id']}/{path}").status_code == 404
    for odd in ("..", "%2e%2e", "x", first["id"].upper() + "0", "..%5Cboards"):
        assert api.get(f"{url}/{odd}/files/board.kicad_pcb").status_code == 404
    assert api.post(f"{url}/nobody").status_code == 404
    assert len(dbs.scalars(select(db.AuditLog).where(db.AuditLog.action == "board.make", db.AuditLog.outcome == "ok")).all()) == 2


def test_a_failed_run_is_on_record_and_two_do_not_run_together(api, dbs, monkeypatch):
    monkeypatch.setattr(eda, "find", lambda _: Capability(id="kicad", name="k", area="a", purpose="p", status="missing", help="winget install it"))
    answer = api.post("/api/electronics/boards/p")
    assert answer.status_code == 502 and "winget install it" in answer.json()["detail"] and api.get("/api/electronics/boards").json() == []
    assert dbs.scalar(select(db.AuditLog.outcome).where(db.AuditLog.action == "board.make")) == "failed"
    with pcb._one:
        assert api.post("/api/electronics/boards/p").status_code == 409


# --- the real KiCad ---

def tool(what, exe, args, safety_class, timeout, **options) -> ToolResult:
    return run_tool(exe, args, safety_class=safety_class, timeout=timeout, **options)


needs_kicad = pytest.mark.skipif(eda.find("kicad").status != "available", reason="KiCad is not installed")


@pytest.mark.live
@needs_kicad
def test_the_real_kicad_passes_a_good_board_and_stops_a_broken_one():
    made = pcb.make(small(), tool)
    assert made["status"] == "rule_checked" and made["routed"] == made["nets"] == 3 and made["drc"]["errors"] == [] and made["drc"]["unconnected"] == 0, made["drc"]
    assert set(made["files"]) == {"board.kicad_pcb", "drc.json", "preview.png", "gerbers.zip", "positions.csv", "layers.pdf", "bom.csv"}
    packed = zipfile.ZipFile(io.BytesIO(made["files"]["gerbers.zip"]))
    assert {"board-F_Cu.gtl", "board-B_Cu.gbl", "board-Edge_Cuts.gm1", "board-PTH.drl"} <= set(packed.namelist()) and b"%FSLAX" in packed.read("board-F_Cu.gtl") and b"M48" in packed.read("board-PTH.drl")
    broken = small(clearance_mm=0.15)  # the project file with this gap must not switch the other rules off
    for i, p in enumerate(broken["parts"][:2]):
        p["at"] = [10 + i, 10, 0]  # two resistors on top of each other
    made = pcb.make(broken, tool)
    assert made["status"] == "has_errors" and "shorting_items" in {v["type"] for v in made["drc"]["errors"]} and set(made["files"]) == {"board.kicad_pcb", "board.kicad_pro", "drc.json", "preview.png"}
    assert any("gaps of 0.15 mm" in n for n in made["board"]["notes"])


@pytest.mark.live
@needs_kicad
def test_the_real_library_decides_what_exists():
    with pytest.raises(AgentError, match="no footprint"):
        pcb.make(part(footprint="Resistor_THT:Nothing"), tool)
    with pytest.raises(AgentError, match="has no pad 9"):
        pcb.make(part(pads={"9": "IN"}), tool)


@pytest.mark.live
@needs_kicad
def test_the_irrigation_board_is_clean_and_fully_routed(api, dbs):
    made = api.post("/api/electronics/boards/p").json()
    assert (made["status"], made["routed"], made["nets"], made["drc"]["errors"], made["drc"]["unconnected"], made["board"]["holes"]) == ("rule_checked", 12, 12, [], 0, 4), made["drc"]
    assert api.get(f"/api/electronics/boards/{made['id']}/preview").content.startswith(b"\x89PNG") and api.get(f"/api/electronics/boards/{made['id']}/files/schematic.pdf").content.startswith(b"%PDF") and "gerbers.zip" in [f["name"] for f in made["files"]]
    assert len(dbs.scalars(select(db.AuditLog).where(db.AuditLog.action == "tool.run", db.AuditLog.outcome == "ok")).all()) == 9


@pytest.mark.live
@needs_kicad
def test_the_reference_power_supply_is_clean_and_fully_routed(api):
    made = api.post("/api/electronics/boards/power-supply").json()
    assert (made["status"], made["routed"], made["nets"], made["drc"]["errors"], made["drc"]["unconnected"]) == ("rule_checked", 32, 32, [], 0), made["drc"]
    assert made["approved"] is False and made["project_id"] is None and made["circuit_version"] is None and api.get("/api/electronics/boards").json()[0]["id"] == made["id"]


@pytest.mark.live
@needs_kicad
def test_copies_of_one_footprint_have_ids_of_their_own():
    text = pcb.make(small(), tool)["files"]["board.kicad_pcb"].decode()
    ids = re.findall(r'\(uuid "([^"]+)"\)', text)
    assert len(ids) == len(set(ids)) > 50  # with shared ids, KiCad's report names the wrong part
