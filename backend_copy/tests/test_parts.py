"""The parts in KiCad's libraries. The files here are made by hand in KiCad's form. The live test reads the installed ones."""
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from dagsmith import eda, parts


def symbol(name, body="", **fields):
    fields = {"Value": name} | fields
    return f'\t(symbol "{name}"\n{body}' + "".join(f'\t\t(property "{k}" "{v}"\n\t\t\t(at 0 0 0)\n\t\t)\n' for k, v in fields.items())


def pin(number, name="~", kind="passive"):
    return f'\t\t\t(pin {kind} line\n\t\t\t\t(at 0 0 0)\n\t\t\t\t(name "{name}")\n\t\t\t\t(number "{number}")\n\t\t\t)\n'


def library(*symbols):
    return '(kicad_symbol_lib\n\t(version 20251024)\n' + "".join(f"{s}\t)\n" for s in symbols) + ")\n"


AMP = symbol("AMP", **{"Description": 'Dual \\"quiet\\" amplifier (8 pins)', "ki_keywords": "opamp dual", "Datasheet": "https://example.com/a.pdf", "Footprint": "Package_SO:SOIC-8", "Sim.Device": "SUBCKT"}) + (
    f'\t\t(symbol "AMP_1_1"\n{pin(1, kind="output")}{pin("[2,A5-A7]", "-", "input")}\t\t)\n\t\t(symbol "AMP_1_2"\n{pin(1, kind="output")}\t\t)\n\t\t(symbol "AMP_2_1"\n{pin(10, "V+", "power_in")}\t\t)\n')
CHILD = symbol("AMP{slash}B", '\t\t(extends "AMP")\n', Description="Cheaper one", Datasheet="~", Footprint="")


@pytest.fixture
def kicad(monkeypatch, tmp_path):
    folder = tmp_path / "share/kicad/symbols"
    folder.mkdir(parents=True)
    monkeypatch.setattr(eda, "find", lambda _: SimpleNamespace(path=str(tmp_path / "bin/kicad-cli.exe"), help="Install it"))
    monkeypatch.setattr(parts, "_known", None)
    return folder


@pytest.fixture
def web():
    app = FastAPI()
    app.include_router(parts.router, prefix="/api")
    return TestClient(app)


URL = "/api/electronics/parts"


def test_a_part_is_found_with_its_pins_and_nothing_is_invented(kicad, web):
    (kicad / "Amps.kicad_sym").write_text(library(AMP, CHILD, symbol("Hole")))
    found = web.get(URL, params={"q": "DUAL amp"}).json()
    assert [f["name"] for f in found] == ["AMP", "AMP/B"]
    assert found[0] == {"library": "Amps", "name": "AMP", "description": 'Dual "quiet" amplifier (8 pins)', "keywords": "opamp dual", "datasheet": "https://example.com/a.pdf", "footprint": "Package_SO:SOIC-8", "pins": 6, "has_simulation_model": True}
    assert found[1] | {"name": ""} == {"library": "Amps", "name": "", "description": "Cheaper one", "keywords": "opamp dual", "datasheet": "", "footprint": "", "pins": 6, "has_simulation_model": True}  # its own empty field is empty, not that of the parent
    one = web.get(f"{URL}/Amps/AMP%2FB").json()
    assert one["extends"] == "AMP" and one["units"] == [1, 2] and [(p["number"], p["name"], p["type"], p["unit"]) for p in one["pin_list"]] == [
        ("1", "", "output", 1), ("2", "-", "input", 1), ("10", "V+", "power_in", 2), ("A5", "-", "input", 1), ("A6", "-", "input", 1), ("A7", "-", "input", 1)]
    hole = web.get(f"{URL}/Amps/Hole").json()
    assert hole["pins"] == 0 and hole["pin_list"] == [] and hole["datasheet"] == hole["footprint"] == hole["description"] == "" and not hole["has_simulation_model"]


def test_a_folder_and_a_file_with_another_layout_are_read_the_same(kicad, web):
    (kicad / "Split.kicad_symdir").mkdir()
    (kicad / "Split.kicad_symdir/AMP.kicad_sym").write_text(library(AMP))
    (kicad / "Split.kicad_symdir/B.kicad_sym").write_text(library(CHILD))
    (kicad / "Flat.kicad_sym").write_text(" ".join(library(AMP, CHILD).split()))
    (kicad / "Windows.kicad_sym").write_bytes(library(AMP, CHILD).replace("\n", "\r\n").encode())
    rows = web.get(URL, params={"library": "split"}).json()
    assert [r["library"] for r in rows] == ["Split"] * 2
    split, flat, windows = (web.get(f"{URL}/{n}/AMP%2FB").json() for n in ("Split", "Flat", "Windows"))
    assert split | {"library": ""} == flat | {"library": ""} == windows | {"library": ""} and len(flat["pin_list"]) == 6


def test_a_damaged_library_is_left_out_and_a_name_is_never_a_path(kicad, web, tmp_path):
    (kicad / "Good.kicad_sym").write_text(library(AMP))
    (kicad / "Loop.kicad_sym").write_text(library(symbol("A", '\t\t(extends "B")\n'), symbol("B", '\t\t(extends "A")\n')))
    (kicad / "Text.kicad_sym").write_text("hello")
    (tmp_path / "secret.kicad_sym").write_text(library(symbol("S")))
    assert {r["library"] for r in web.get(URL).json()} == {"Good"}
    for path in ("Loop/A", "..%2F..%2F..%2Fsecret/S", "Good/..%2FGood", "Good/none"):
        assert web.get(f"{URL}/{path}").status_code == 404
    assert web.get(URL, params={"limit": 0}).status_code == 422
    for bad in (b"(a", b"(a))(", b'(a "b)', b"(" * 100, b""):
        with pytest.raises(parts.AgentError):
            parts.read(bad)


def test_without_kicad_it_says_what_is_missing(kicad, web, monkeypatch, tmp_path):
    assert "No symbol library" in web.get(URL).json()["detail"]
    kicad.rmdir()
    assert "symbol libraries are not in" in web.get(URL).json()["detail"]
    monkeypatch.setattr(eda, "find", lambda _: SimpleNamespace(path="", help="winget install KiCad.KiCad"))
    answer = web.get(URL)
    assert answer.status_code == 404 and "KiCad is not installed" in answer.json()["detail"] and "winget" in answer.json()["detail"]


@pytest.mark.live
def test_the_installed_libraries(monkeypatch, web):
    if not eda.find("kicad").path:
        pytest.skip("KiCad is not installed")
    monkeypatch.setattr(parts, "_known", None)
    assert web.get(URL, params={"q": "lm358"}).json()[0]["name"] == "LM358"
    index = parts.index()
    assert len(index) == len([f for f in parts._known[0].iterdir() if f.suffix in (".kicad_sym", ".kicad_symdir")])  # none was left out
    one = web.get(f"{URL}/Amplifier_Operational/LM358").json()
    assert one["pins"] == 8 and {p["number"]: p["name"] for p in one["pin_list"]}["8"] == "V+" and one["datasheet"].startswith("http")
    assert len(web.get(f"{URL}/Device/R").json()["pin_list"]) == 2
