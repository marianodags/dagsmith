"""The Microfactory's board. Most tests read the spec only. The live one makes the board with the real KiCad."""
import copy
import math

import pytest
from test_pcb import needs_kicad, tool

from dagsmith import pcb
from dagsmith.base import AgentError
from dagsmith.microfactory_board import board_spec
from dagsmith.microfactory_circuit import BEAMS, WIRING
from dagsmith.power_supply import _ROW_LEFT, _ROW_RIGHT


def wires(spec: dict) -> list[tuple[str, str, str]]:
    """Every pad that has a net, with the ESP32's pin names put back for its two sockets."""
    rows = {"J20": _ROW_LEFT, "J21": _ROW_RIGHT}
    return sorted(("U1", rows[p["ref"]][int(pad) - 1], net) if p["ref"] in rows else (p["ref"], pad, net) for p in spec["parts"] for pad, net in p["pads"].items())


def wanted() -> list[tuple[str, str, str]]:
    """The ESP32 has three GND pins, and all of them are joined."""
    return sorted((c["board"] or c["ref"], c["pads"].get(pin, pin), net) for c in WIRING for pin, net in c["pins"].items() for _ in range(3 if (c["ref"], pin) == ("U1", "GND") else 1))


SPEC = board_spec()
AT = {p["ref"]: p["at"] for p in SPEC["parts"]}


def test_every_wire_is_on_the_board_exactly_once():
    pcb.check_spec(SPEC)
    assert len(wanted()) == sum(len(c["pins"]) for c in WIRING) + 2 > 100 and wires(SPEC) == wanted()
    refs = [p["ref"] for p in SPEC["parts"]]
    assert sorted(refs) == sorted([c["board"] or c["ref"] for c in WIRING if c["ref"] != "U1"] + ["J20", "J21"]) and len(set(refs)) == len(refs)
    assert len(_ROW_LEFT) == len(_ROW_RIGHT) == 19 and AT["J21"][0] - AT["J20"][0] == pytest.approx(pcb.ROWS_MM) and AT["J20"][1:] == AT["J21"][1:]


def test_a_broken_spec_is_caught():
    lost, swapped, away, thin = (copy.deepcopy(SPEC) for _ in range(4))
    part = lambda spec, ref: next(p for p in spec["parts"] if p["ref"] == ref)
    del part(lost, "C5")["pads"]["2"]
    part(swapped, "J20")["pads"] |= {"9": "SERVO", "10": "MOTOR"}
    assert wires(lost) != wanted() and wires(swapped) != wanted()
    part(away, "J1")["at"] = [119, 10, 0]
    thin["nets"]["M+"]["thin"] = ["U4 8"]
    for spec in (away, thin):
        with pytest.raises(AgentError):
            pcb.check_spec(spec)


def pad(ref: str, x: float = 0, y: float = 0) -> tuple[float, float]:
    dx, dy = pcb._turn(x, y, AT[ref][2])
    return AT[ref][0] + dx, AT[ref][1] + dy


def test_the_places_make_sense():
    u4 = {n: pad("U4", 2.475 * (1 if n > 4 else -1), y) for n, y in ((4, 1.905), (5, 1.905), (6, 0.635), (8, -1.905))}
    assert math.dist(u4[5], pad("C5")) < 4 and math.dist(u4[5], pad("C4")) < 12 and math.dist(u4[4], pad("R9")) < 6
    assert math.dist(u4[6], pad("J3")) < 16 and math.dist(pad("U3", y=10.16), pad("C6")) < 12 and math.dist(pad("C6"), pad("J4", y=2.54)) < 8
    assert math.dist(pad("D4"), pad("J20", y=0)) < 25 and math.dist(pad("D4", 7.62), pad("J20", y=11 * 2.54)) < 6
    # The sensors stay left of the ESP32, everything with motor or servo current right of it.
    beams = [f"{kind}{first + i}" for i in range(len(BEAMS)) for kind, first in (("J", 5), ("R", 20), ("R", 30), ("C", 10))]
    assert len(beams) == 20 and all(AT[r][0] < AT["J20"][0] for r in beams)
    assert all(AT[r][0] > AT["J21"][0] + 5 for r in ("J1", "F1", "Q1", "D1", "C1", "J2", "U4", "C4", "C5", "R9", "J3", "U3", "C6", "J4"))
    # Connectors at an edge, and pin 1 of the ESP32 (its antenna end) at the top one.
    wide, high = SPEC["width_mm"], SPEC["height_mm"]
    assert all(min(x, y, wide - x, high - y) <= 6 for r, (x, y, _) in AT.items() if r[0] == "J") and AT["J20"][1] < 6
    # C10 to C14 are at the pins of the ESP32 that measure.
    for i in range(len(BEAMS)):
        assert math.dist(pad(f"C{10 + i}"), pad("J20", y=(2 + i) * 2.54)) < 10


@pytest.mark.parametrize("ref", ["U2", "U3"])
def test_nothing_stands_under_a_converter_module(ref):
    """17.8 x 20.3 mm. The pins are 1.27 mm from their edge, and VOUT is 1.27 mm from the side, by the maker's drawing."""
    (x1, y1), (x2, y2) = pad(ref, -1.27, 11.43 - 17.8), pad(ref, 20.3 - 1.27, 11.43)
    left, right, top, bottom = min(x1, x2), max(x1, x2), min(y1, y2), max(y1, y2)
    assert 0 < left and right < SPEC["width_mm"] and 0 < top and bottom < SPEC["height_mm"]
    # Both ends of a part count: 10.16 mm is the longest lead distance of the small parts, and the sockets are 45.72 mm long.
    span = {"R": (10.16, 0), "D": (7.62, 0), "C": (5, 0), "J": (0, 45.72)}
    for r in AT:
        if r != ref and r != "D1":
            dx, dy = span.get(r[0], (0, 0)) if r in ("J20", "J21") or r[0] != "J" else (0, 0)
            for x, y in (pad(r), pad(r, dx, dy)):
                assert not (left - 1 < x < right + 1 and top - 1 < y < bottom + 1), r


def test_the_widths_fit_their_currents_and_thin_pads_are_named():
    width = {net: t["width_mm"] for net, t in SPEC["nets"].items()}
    assert width["M+"] == width["M-"] >= pcb.width_for(69 / 47) and width["+5V_SERVO"] >= pcb.width_for(3) and width["+5V"] >= pcb.width_for(1)
    assert width["+12V_SAFE"] >= pcb.width_for(2.5) and width["VJACK"] == width["VFUSED"] == width["+12V"] >= pcb.width_for(5)
    thin = [p for t in SPEC["nets"].values() for p in t["thin"]]
    assert thin and all(p in SPEC["notes"][0] for p in thin) and not {p.split()[0] for p in thin} & {"J1", "F1", "D1", "C1", "J2", "C4", "C5", "J3", "U3", "C6", "J4"}
    assert not {"U4 5", "U4 6", "U4 7", "U4 8", "U4 9", "Q1 1", "Q1 2"} & set(thin)


@pytest.mark.live
@needs_kicad
def test_the_board_is_clean_and_fully_routed():
    made = pcb.make(SPEC, tool)
    assert (made["status"], made["routed"], made["nets"], made["drc"]["errors"], made["drc"]["unconnected"], made["board"]["holes"]) == ("rule_checked", 36, 36, [], 0, 4), made["drc"]
    assert {"gerbers.zip", "positions.csv", "bom.csv"} <= set(made["files"]) and made["drc"]["warnings"] == []
