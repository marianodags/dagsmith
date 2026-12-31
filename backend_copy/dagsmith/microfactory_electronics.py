"""The Microfactory's electronics as one of Dagsmith's own designs, and as what its specialists hand over for a sorting machine."""
import re
from collections.abc import Callable

from . import microfactory_board, microfactory_rules, microfactory_spice, reference
from .microfactory_circuit import WIRING, circuit
from .power_supply import judge

NAME = "Microfactory"
FAMILY = "microfactory"  # the name in reference.DESIGNS
SUMMARY = ("The electronics of the sorting machine: a bought, isolated 12 V adapter, a fuse, an emergency stop that cuts everything that moves, a motor driver, a servo with a supply of its own, "
           "five light beams and an ESP32 board. Nothing here touches mains, and nobody has built it.")
REQUIREMENTS = [
    {"id": "E1", "text": "Isolated low voltage only, with no mains wiring", "acceptance": "Bought, certified 12 V adapter. Every other voltage is made from it", "checks": ["wiring", "calculations"]},
    {"id": "E2", "text": "The input survives swapped wires, a short and spikes", "acceptance": "A fuse as the only way in, a transistor that blocks swapped wires, and a spike guard", "checks": ["wiring", "calculations"]},
    {"id": "E3", "text": "The emergency stop cuts the power of everything that moves, without software", "acceptance": "Its contact sits in the 12 V wire of motor driver and servo. A second contact and a voltage sense tell the controller", "checks": ["wiring", "calculations"]},
    {"id": "E4", "text": "Voltage rails: 12 V, 5 V for the controller, 5 V for the servo, 3.3 V for the signals", "acceptance": "Each rail gives its worst-case current with room to spare", "checks": ["calculations"]},
    {"id": "E5", "text": "The motor current is limited by the driver itself", "acceptance": "The limit lies above the running current, below the motor's stall current and far below what the driver can take. The controller must still see a jammed motor from the encoder", "checks": ["calculations"]},
    {"id": "E6", "text": "A cut or shorted beam wire is told apart from a clear or a blocked beam", "acceptance": "Each of the four cases reads in its own range", "checks": ["calculations", "wiring"]},
    {"id": "E7", "text": "Nothing moves while the controller starts or is missing", "acceptance": "Motor and servo inputs are held low by resistors", "checks": ["wiring"]},
    {"id": "E8", "text": "No pin of the controller sees more than 3.6 V", "acceptance": "Every signal from a higher voltage passes a divider", "checks": ["wiring", "calculations"]},
]
BLOCKS = {
    "blocks": [{"id": "input", "name": "Input and protection", "parts": ["PS1", "F1", "Q1", "R1", "D2", "D1", "C1"]}, {"id": "stop", "name": "Emergency stop", "parts": ["S1", "R2", "R3", "R4", "D4", "R16"]},
               {"id": "logic", "name": "5 V for the controller", "parts": ["U2", "C2"]}, {"id": "controller", "name": "Controller", "parts": ["U1", "R5", "R6", "C3", "J12"]},
               {"id": "belt", "name": "Belt motor and driver", "parts": ["U4", "R7", "R8", "R9", "C4", "C5", "M1", "R10", "R11"]}, {"id": "chute", "name": "Chute servo and its 5 V", "parts": ["U3", "C6", "M2", "R12", "R13"]},
               {"id": "beams", "name": "Five light beams", "parts": [f"{x}{n + i}" for x, n in (("B", 1), ("R", 20), ("R", 30), ("C", 10)) for i in range(5)]}, {"id": "person", "name": "Reset button and lamp", "parts": ["S2", "R14", "C7", "D3", "R15"]}],
    "links": [["input", "stop", "12 V"], ["input", "logic", "12 V, also while the stop is pressed"], ["logic", "controller", "5 V"], ["stop", "belt", "12 V, only while the stop is released"], ["stop", "chute", "12 V, only while the stop is released"],
              ["stop", "controller", "Two signals: button released, and voltage behind the button"], ["controller", "belt", "On, off and speed"], ["belt", "controller", "Turns of the motor"], ["controller", "chute", "Angle"],
              ["beams", "controller", "Five voltages"], ["logic", "beams", "5 V for the lights"], ["person", "controller", "Reset"], ["controller", "person", "Ready lamp"]]}
WARNINGS = [
    "Load firmware over USB only while the ESP32 board is out of its sockets. USB and the 5 V of this board must never feed it at the same time.",
    "The emergency stop cuts motor and servo. The controller and its 5 V stay on, so pull the adapter plug before you touch a wire.",
    "Keep fingers, hair and loose clothes away from belt and chute. After a stop the belt still runs out for a moment.",
    "This was checked by rules, sums and a simulator. Nothing was built or measured.",
]
NOT_COVERED = [*microfactory_rules.NOT_COVERED, microfactory_spice.MODEL_NOTE]
board_spec = microfactory_board.board_spec


def design() -> dict:
    """Everything that is known without running a program."""
    return {"name": NAME, "summary": SUMMARY, "requirements": REQUIREMENTS, "blocks": BLOCKS, "parts": microfactory_rules.PARTS, "circuit": circuit(), "calculations": microfactory_rules.calculations(),
            "wiring_rules": microfactory_rules.wiring_rules(), "simulations": [{k: s[k] for k in ("id", "name", "netlist", "analysis")} for s in microfactory_spice.simulations()], "assumptions": microfactory_spice.ASSUMPTIONS,
            "board_spec": board_spec(), "bom": microfactory_rules.bom(), "bench": [{"step": a, "expect": b, "status": "not_run"} for a, b in microfactory_rules.BENCH],
            "safety": microfactory_rules.SAFETY, "not_covered": NOT_COVERED}


def checks() -> list[tuple[str, str, str, Callable | None]]:
    """(id, name, the word for a good result, the check), as reference.build wants them."""
    return [("calculations", "Calculations", "calculated", lambda tool: reference.fits(microfactory_rules.calculations())), ("wiring", "Wiring rules", "calculated", lambda tool: reference.holds(microfactory_rules.wiring_rules())),
            ("kicad", "KiCad electrical rule check", "calculated", reference.kicad_check(circuit())), *((s["id"], s["name"], "simulated", reference.simulation_check(s, judge)) for s in microfactory_spice.simulations()),
            ("board", "Circuit board", "not_run", None), ("bench", "Bench test by a person", "not_run", None)]


# --- for the specialists ---

def _pattern(quote: str) -> str:
    """The same characters in the same order. Makers' PDFs put spaces inside words, and there are two signs for ohm."""
    return r"\s*".join("[\u03a9\u2126]" if c in "\u03a9\u2126" else re.escape(c) for c in re.sub(r"[\s|]", "", quote))


def catalogue() -> tuple[dict, dict]:
    """The parts in the form research.check_parts reads, so every quoted line is looked up again in the maker's document."""
    parts, docs = {}, {}
    for p in microfactory_rules.PARTS:
        # No quote, no pattern, and the fact stays unconfirmed. A document is known by its address, because one part can have two.
        rows = [(f, f.get("url", p["url"])) for f in p["facts"]]
        docs |= {url: url for _, url in rows}
        parts[p["id"]] = (p["name"], FAMILY, p["job"], {str(i): (f"{f['what']}: {f['value']}", f["value"], url, int(f["page"] or 1), _pattern(f["quote"]) if f["confirmed"] else "") for i, (f, url) in enumerate(rows)})
    return parts, docs


SPECIALISTS = {"electrical_engineer": microfactory_rules.electrical, "mechanical_engineer": microfactory_rules.mechanical}  # agent: the numbers it hands over


def results() -> list[dict]:
    """Rules and calculations as one list of pass, warn or fail."""
    return [*({"name": r["name"], "result": "pass" if r["passed"] else "fail", "detail": r["detail"]} for r in microfactory_rules.wiring_rules()),
            *({"name": c["name"], "result": c["result"], "detail": f"{c['value']:.4g} {c['unit']}, limit {c['limit']}" + (f". {c['note']}" if c["note"] else "")} for c in microfactory_rules.calculations())]


def made() -> dict:
    """What the Electronics Engineer hands over."""
    return {"family": FAMILY, **circuit(), "supply": microfactory_rules.supply(), "warnings": WARNINGS}


assert {c["ref"] for c in WIRING} == {r for b in BLOCKS["blocks"] for r in b["parts"]}  # a new part must find its block
