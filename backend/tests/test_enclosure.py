import hashlib
import io
import json
import zipfile

import pytest
from test_pcb import needs_kicad, small, tool

from dagsmith import enclosure, pcb


def dimensions(**changes):
    return {"board_thickness": 1.6, "component_height": 12, "standoff_height": 5,
            "side_clearance": 2, "top_clearance": 3, "wall": 2, "floor": 2,
            "mounts": [{"x": 5, "y": 5}, {"x": 95, "y": 55}],
            "post_diameter": 4, "bore_diameter": 2} | changes


def test_enclosure_geometry_and_mounts():
    board = {"id": "b", "project_id": "p", "circuit_version": 2, "status": "rule_checked",
             "files": [], "board": {"width_mm": 100, "height_mm": 60}}
    plan = enclosure.plan(board, enclosure.EnclosureIn(**dimensions()))
    assert plan["dimensions_mm"] == {"board_width": 100, "board_height": 60, "outer_width": 108,
                                     "outer_height": 68, "outer_depth": 23.6, "board_offset": 4}
    assert "translate([9, 59, 2])" in plan["source"]
    assert "cylinder(h=5, d=4)" in plan["source"]
    with pytest.raises(ValueError, match="beyond"):
        enclosure.plan(board, enclosure.EnclosureIn(**dimensions(mounts=[{"x": 1, "y": 5}])))
    with pytest.raises(ValueError, match="overlaps"):
        enclosure.plan(board, enclosure.EnclosureIn(**dimensions(mounts=[{"x": 5, "y": 5}, {"x": 6, "y": 5}])))
    with pytest.raises(ValueError, match="larger"):
        enclosure.plan(board, enclosure.EnclosureIn(**dimensions(bore_diameter=4)))


def test_enclosure_pack_uses_saved_board(client, tmp_path, monkeypatch):
    monkeypatch.setattr(pcb, "_records", lambda: tmp_path)
    board_id = "a" * 32
    folder = tmp_path / board_id
    folder.mkdir()
    raw = b"saved board"
    (folder / "board.kicad_pcb").write_bytes(raw)
    record = {"id": board_id, "project_id": "p", "circuit_version": 2, "status": "rule_checked",
              "board": {"width_mm": 100, "height_mm": 60},
              "files": [{"name": "board.kicad_pcb", "bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}]}
    (folder / "record.json").write_text(json.dumps(record), encoding="utf-8")
    url = f"/api/electronics/boards/{board_id}/enclosure"
    assert client.post(url, json=dimensions(mounts=[{"x": 1, "y": 5}])).status_code == 422
    assert client.post(url, json=dimensions()).json()["board_id"] == board_id
    response = client.post(url + "/pack", json=dimensions())
    assert response.status_code == 200
    with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
        assert set(archive.namelist()) == {"board.kicad_pcb", "enclosure.scad", "enclosure.json", "README.md"}
        assert archive.read("board.kicad_pcb") == raw
        assert json.loads(archive.read("enclosure.json"))["project_id"] == "p"
    (folder / "board.kicad_pcb").write_bytes(b"changed")
    assert client.post(url + "/pack", json=dimensions()).status_code == 409


@pytest.mark.live
@needs_kicad
def test_enclosure_handoff_with_local_kicad(client, tmp_path, monkeypatch):
    monkeypatch.setattr(pcb, "_records", lambda: tmp_path)
    made = pcb.make(small(), tool)
    files = made.pop("files")
    record = pcb._keep({"id": "b" * 32, "project_id": "p", "circuit_version": 1} | made, files)
    response = client.post(f"/api/electronics/boards/{record['id']}/enclosure/pack",
                           json=dimensions(mounts=[], post_diameter=None, bore_diameter=None))
    assert response.status_code == 200
    with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
        assert archive.read("board.kicad_pcb") == files["board.kicad_pcb"]
        assert "gerbers.zip" in archive.namelist()
        assert json.loads(archive.read("enclosure.json"))["board_status"] == "rule_checked"
