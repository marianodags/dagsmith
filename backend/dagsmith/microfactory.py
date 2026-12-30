"""The Microfactory: a small machine that looks at objects and sorts them. So far it exists as a design and as a digital twin.

The design below is the one source: the screen shows it, and `design_text` writes docs/microfactory/DESIGN.md from it.
Nothing in this file can reach hardware. A run is arithmetic in this process.
"""
import time
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field, StringConstraints
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import twin
from .db import MicrofactoryRun, Project, session
from .safety import SafetyClass, audit

router = APIRouter(prefix="/microfactory")
DB = Annotated[Session, Depends(session)]

SUMMARY = ("A desktop machine for light, harmless objects. A person puts one on a belt, a camera names its colour, and a chute turns to the right bin. "
           "What it does not know goes to a bin of its own. Low voltage only. Nothing was built or measured.")
# number, what it must do, when that is good, what shows it in the twin
REQUIREMENTS = [
    ("R1", "Notice an object at the entry and take one at a time", "Every object put in is counted once, also when the sensor gives a false pulse. A second one that comes too early is noticed and never recorded as another one", ["normal", "F13", "F18"]),
    ("R2", "Name red, green and blue objects from the picture", "Each reaches the bin of its colour", ["normal"]),
    ("R3", "Never guess", "Other colours, and pictures that are too dark, go to the unknown bin", ["F02", "F03"]),
    ("R4", "Check where the object fell", "A wrong bin stops the machine and is reported", ["F07"]),
    ("R5", "Record every object", "Number, time, wanted bin and real bin are stored", ["normal"]),
    ("R6", "Notice a broken or unplugged sensor", "Reported, and the belt stands still 0.4 s after the report", ["F04", "F05"]),
    ("R7", "Notice a belt that does not move, and an object that does not arrive", "The same", ["F06", "F12"]),
    ("R8", "Stop when the host, its answers or the camera are missing", "The same", ["F01", "F08", "F09"]),
    ("R9", "Cope with a late answer", "It asks again, and the old answer changes nothing", ["F14"]),
    ("R10", "Refuse unknown, damaged and old commands", "Each is refused, and the machine goes on", ["F10"]),
    ("R11", "Stop when the supply voltage is wrong", "Reported under 10.8 V and over 13.2 V", ["F11"]),
    ("R12", "An emergency stop that needs no program", "The belt stops while the controller hangs", ["F15", "F17"]),
    ("R13", "Never start again without a person", "It stays off until the reset button, and refuses a reset while it can see the cause", ["F04", "F05", "F08", "F11", "F15", "F16"]),
    ("R14", "Isolated low voltage only", "12 V DC from a bought, certified supply. No mains work", []),
    ("R15", "Sort at least 8 objects a minute", "Measured in the twin over a full load", ["normal"]),
]
SUBSYSTEMS = [
    ("Entry", "Light beam across the belt, a ready lamp", "Analog value, 0 to 4095. Clear near 2800, blocked near 1000. Under 300 or over 3700 means a fault"),
    ("Belt", "12 V gear motor with encoder, motor driver, two rollers", "On or off, and 2 counted steps for each millimetre. The encoder gives more, so the firmware divides"),
    ("Camera and vision", "Camera over the belt, program on the PC", "Asked with CLASSIFICATION_REQUEST, answers with CLASSIFICATION_RESULT: start, request, colour, how sure in percent"),
    ("Chute", "One servo turns a chute to four bins", "30, 70, 110 or 150 degrees. It gives no feedback, so the bin sensors check it"),
    ("Bins", "Four bins, each with a light beam", "The same analog value as the entry"),
    ("Controller", "ESP32, state machine, watchdog", "Decides alone when a motor moves"),
    ("Host", "Dagsmith on the PC", "Numbered text frames with a checksum over the USB cable"),
    ("Power and stop", "12 V supply, fuse, emergency stop button with two contacts", "The button cuts motor and servo power itself. The controller only reads it"),
]
MESSAGES = [
    ("Host to controller", "STATUS", "1 works, 0 does not", "Every 250 ms. After 1 s without a 1 the machine stops"),
    ("Host to controller", "CLASSIFICATION_RESULT", "start, request, colour, percent", "Counts once, and only for the open request of this start. Under 70 percent means unknown"),
    ("Host to controller", "RESET_REQUEST", "", "Always refused. Only a person at the machine can reset it"),
    ("Controller to host", "READY", "start, firmware version", "After each start, until ACK"),
    ("Controller to host", "CLASSIFICATION_REQUEST", "start, request, object", "Again after 0.8 s, three times at most"),
    ("Controller to host", "STATUS", "state, object, wanted bin, real bin", "Every 250 ms. With COMPLETED it is the record, repeated until ACK"),
    ("Controller to host", "FAULT", "code, detail", "Repeated every 0.5 s until ACK"),
    ("Both ways", "ACK", "frame number", "Ends the repeating"),
    ("Both ways", "NACK", "frame number, reason", "A refused frame, such as DAMAGED, OLD or STALE"),
]
DECISIONS = [
    ("One servo with a chute at the end of the belt", "Four pushers along the belt need four actuators and more sensors", "The fewest moving parts that reach four bins"),
    ("The belt stops under the camera", "A picture of a moving object", "Simple light, no blur. It costs speed, which version 2 can win back"),
    ("Colour rules, no trained model", "A small neural network", "Every answer can be explained, and there is no data set yet"),
    ("The host can only name a colour", "Commands for motor and servo", "Whoever takes over the PC still cannot drive the machine"),
    ("Sensors that give a range, not only on and off", "Switch sensors", "A cut wire looks different from a clear beam"),
    ("USB cable", "Wi-Fi", "Nobody else is on the cable, so no login is needed yet"),
]
ROLLER_MM = 30  # with 25 mm, the slowest motor its maker allows would be too slow
# what, value, where it was read, what it means here
FACTS = [
    ("Motor driver TI DRV8871, supply", "6.5 to 45 V", "https://www.ti.com/lit/ds/symlink/drv8871.pdf", "page 1", "Fits 12 V"),
    ("Motor driver TI DRV8871, peak current", "3.6 A", "https://www.ti.com/lit/ds/symlink/drv8871.pdf", "page 1", "Its limit is set to about 0.8 A, just under what the motor draws when it is blocked"),
    ("Motor driver TI DRV8871, protection", "Undervoltage, overcurrent, overtemperature", "https://www.ti.com/lit/ds/symlink/drv8871.pdf", "page 1", "Helps, but does not replace the fuse"),
    ("Gear motor Pololu 4885 at 12 V", "120 turns a minute, 0.06 A without load, 0.90 A and 0.47 Nm blocked", "https://www.pololu.com/product/4885", "", "Chosen in phase 3 instead of a far stronger one. With a tolerance of 20 % the slowest still reaches the belt speed"),
    ("Light beam pair TT Electronics OPB100, lamp current", "100 mA at most", "https://www.ttelectronics.com/TTElectronics/media/ProductFiles/Datasheet/OPB100.pdf", "page 2", "It runs at about 35 mA with a 100 ohm resistor"),
    ("Servo FEETECH FS5106B", "4 to 8.4 V, 1.8 A blocked at 4.8 V and 2.2 A at 6 V", "https://www.pololu.com/file/0J1432/FS5106B-specs.pdf", "page 3", "Chosen in phase 3, because its maker gives the blocked current. The twin turns at 250 degrees a second"),
]


def calculations() -> list[dict]:
    """First sizes for the belt. The inputs marked assumed are guesses until a part is chosen."""
    roller, mass, friction, reserve = ROLLER_MM, 0.35, 0.5, 3
    pull = mass * 9.81 * friction
    torque = pull * roller / 2000
    turns = twin.SPEED / (3.14159 * roller) * 60
    row = lambda name, formula, inputs, value, unit, note: {"name": name, "formula": formula, "inputs": inputs, "value": float(f"{value:.3g}"), "unit": unit, "note": note}
    return [
        row("Roller speed", "belt speed / (pi x roller)", f"{twin.SPEED} mm/s design, {ROLLER_MM} mm roller", turns, "turns a minute", "The motor gives 120, and 96 at its worst tolerance"),
        row("Belt pull", "mass x 9.81 x friction", "0.35 kg of belt and objects assumed, friction 0.5 assumed", pull, "N", ""),
        row("Torque with reserve", "3 x pull x roller / 2", "Reserve 3 assumed", reserve * torque, "Nm", f"The motor gives 0.47 Nm when blocked, {0.47 / (reserve * torque):.0f} times as much"),
        row("Power at the belt", "3 x pull x speed", "The same", reserve * pull * twin.SPEED / 1000, "W", "Without losses in gear and driver"),
        row("Way to stop", "speed² / (2 x braking)", f"{twin.ACCEL} mm/s² design", twin.SPEED**2 / (2 * twin.ACCEL), "mm", "Under the 24 mm size of an object"),
    ]


NOT_COVERED = ["No part was built, wired or measured. Every number from the twin is simulated", "The twin's camera draws clean pictures with some noise. Real light, shadows and dirt are harder",
               "The motor in the twin follows a simple ramp. It has no current, heat or load", "An object put in while the ready lamp is off is noticed, and the machine stops when it falls. Right behind the first one it can still land in a wrong bin. Two objects that touch look like one",
               "After a reset the controller trusts that a person cleared the belt. It cannot see an object between the beams",
               "The PC program was tested with drawn pictures only. Two objects in one picture are noticed, but sizes and damage are not judged",
               "The Machine page runs the rules in Python. They use shorter frames, and after power-up they start without a press. The ESP32 program waits for a person. Its compiled logic passed the same fault scenarios on this PC, never on a board", "No standard was checked. A person who knows machine safety must review the design before anything is built"]


def design() -> dict:
    keys = lambda names, rows: [dict(zip(names, r)) for r in rows]
    return {"name": "Microfactory", "summary": SUMMARY, "requirements": keys(("id", "text", "acceptance", "shown_by"), REQUIREMENTS), "subsystems": keys(("name", "parts", "interface"), SUBSYSTEMS),
            "messages": keys(("way", "word", "fields", "rule"), MESSAGES), "decisions": keys(("chosen", "instead_of", "why"), DECISIONS), "facts": keys(("what", "value", "url", "page", "meaning"), FACTS),
            "calculations": calculations(), "states": list(twin.STATES), "codes": [{"code": c, "meaning": m, "action": a} for c, (m, a) in twin.CODES.items()], "not_covered": NOT_COVERED,
            "geometry": {"entry": twin.ENTRY, "camera": twin.CAMERA, "end": twin.END, "size": twin.SIZE, "bins": twin.BINS}, "colors": list(twin.COLORS), "shapes": list(twin.SHAPES),
            "faults": twin.FAULTS, "scenarios": [{"id": s[0], "name": s[1], "expect": s[2]} for s in twin.SCENARIOS], "max_seconds": twin.MAX_SECONDS}


def design_text() -> str:
    d = design()
    table = lambda head, rows: ["| " + " | ".join(head) + " |", "|" + "---|" * len(head), *("| " + " | ".join(str(c) for c in r) + " |" for r in rows), ""]
    return "\n".join(["# Microfactory: requirements and architecture", "", "Written by `backend/dagsmith/microfactory.py`. Change it there.", "", d["summary"], "",
                      "## Requirements", "", *table(("Number", "It must", "Good when", "Shown by"), [(r["id"], r["text"], r["acceptance"], ", ".join(r["shown_by"]) or "Not shown yet") for r in d["requirements"]]),
                      "## Architecture", "", "```", "person -> entry beam -> belt -> camera -> belt -> chute -> four bins with beams", "                |        ^        |                 ^          |",
                      "                v        |        v                 |          v", "             controller (ESP32) <==USB frames==> host (Dagsmith, vision, records)",
                      "emergency stop: cuts motor and servo power itself, the controller only reads it", "```", "",
                      *table(("Part", "Made of", "What it gives or takes"), [tuple(r.values()) for r in d["subsystems"]]), "States: " + ", ".join(d["states"]) + ".", "",
                      "## Frames", "", "`~version|type|number|length|fields*checksum`, one line of plain text, CRC-16. There is no word that moves a motor or servo.", "", *table(("Way", "Word", "Fields", "Rule"), [tuple(r.values()) for r in d["messages"]]),
                      "## Faults", "", *table(("Code", "Meaning", "What a person does"), [tuple(r.values()) for r in d["codes"]]),
                      "## Decisions", "", *table(("Chosen", "Instead of", "Why"), [tuple(r.values()) for r in d["decisions"]]),
                      "## Numbers from makers and shops", "", "Read on 2026-12-30. These are candidates, not a parts list.", "", *table(("What", "Value", "Source", "Page", "Meaning here"), [tuple(r.values()) for r in d["facts"]]),
                      "## First calculations", "", *table(("What", "Formula", "Inputs", "Value", "Note"), [(c["name"], c["formula"], c["inputs"], f"{c['value']} {c['unit']}", c["note"]) for c in d["calculations"]]),
                      "## Not covered", "", *(f"- {x}" for x in d["not_covered"]), ""])


# --- runs ---

NORMAL = [{"at": 1 + i / 10, "do": "object", "color": c, "shape": s} for i, (c, s) in enumerate(
    (("red", "disc"), ("green", "square"), ("blue", "disc"), ("yellow", "square"), ("blue", "square"), ("red", "triangle"), ("green", "disc"), ("white", "disc")))]


class Event(BaseModel):
    at: float = Field(ge=0, le=twin.MAX_SECONDS, allow_inf_nan=False)
    do: Literal["object", "fault", "fix", "stop", "release", "clear", "reset"]
    color: Literal[tuple(twin.COLORS)] | None = None
    shape: Literal[twin.SHAPES] | None = None
    fault: Literal[tuple(twin.FAULTS)] | None = None


class RunIn(BaseModel):
    """A known scenario, or your own list of events."""
    name: Annotated[str, StringConstraints(strip_whitespace=True, max_length=120)] = ""
    scenario: Annotated[str, StringConstraints(max_length=10)] | None = None
    events: list[Event] = Field([], max_length=100)
    seconds: float = Field(60, ge=1, le=twin.MAX_SECONDS, allow_inf_nan=False)
    seed: int = Field(1, ge=0, le=1_000_000)
    project_id: str | None = Field(None, max_length=32)


class RunLine(BaseModel):
    id: str
    project_id: str | None
    kind: Literal["run", "check"]
    name: str
    scenario: str | None
    at: str
    took: float
    summary: dict


class Run(RunLine):
    result: dict


def _out(row, shape: type[RunLine]) -> RunLine:
    values = {k: getattr(row, k) for k in shape.model_fields}
    return shape(**values | {"at": row.at.isoformat().removesuffix("+00:00") + "Z"})


def _keep(db: Session, project_id: str | None, kind: str, name: str, scenario: str | None, began: float, summary: dict, result: dict, ok: bool) -> Run:
    row = MicrofactoryRun(project_id=project_id, kind=kind, name=name, scenario=scenario, took=round(time.monotonic() - began, 2), summary=summary, result=result)
    db.add(row)
    audit(db, f"microfactory.{kind}", SafetyClass.SIMULATION, "ok" if ok else "failed", f"{name}: digital twin only", project_id)
    db.commit()
    return _out(row, Run)


def _known(db: Session, project_id: str | None) -> None:
    if project_id and not db.get(Project, project_id):
        raise HTTPException(404, "Project not found")
    db.rollback()  # hold no old view of the database while the twin runs


@router.get("/design")
def get_design() -> dict:
    return design()


@router.post("/runs", status_code=201)
def run(body: RunIn, db: DB) -> Run:
    _known(db, body.project_id)
    known = next((s for s in twin.SCENARIOS if s[0] == body.scenario), None)
    if body.scenario and body.scenario != "normal" and not known:
        raise HTTPException(422, "There is no scenario with this name")
    if not body.scenario and not body.events:
        raise HTTPException(422, "Choose a scenario or add an event")
    events = known[3] if known else NORMAL if body.scenario else [e.model_dump(exclude_none=True) for e in body.events]
    began = time.monotonic()
    try:
        made = twin.simulate(events, twin.SCENARIO_SECONDS if known else body.seconds, body.seed)
    except twin.Refused as e:
        raise HTTPException(422, str(e)) from e
    summary = made["summary"] | {"end_state": made["end_state"], "end_code": made["end_code"], "codes": [f["code"] for f in made["faults"]], "seconds": made["seconds"], "seed": made["seed"]}
    return _keep(db, body.project_id, "run", body.name or (f"{known[0]} {known[1]}" if known else "Normal work" if body.scenario else "My own run"), body.scenario, began, summary, made, True)


def normal_row(normal: dict, seed: int) -> dict:
    """The verdict on one run of NORMAL, in the shape of twin.judge."""
    s = normal["summary"]
    row = {"id": "normal", "name": "Normal work", "expect": "Eight objects, each into its own bin, at 8 a minute or more", "codes": [f["code"] for f in normal["faults"]], "noticed_after_s": None, "action": "", "seed": seed,
           "checks": [{"name": "All eight are in the right bin", "passed": s["in_the_right_bin"] == 8}, {"name": "Eight records, each once", "passed": sorted(r["number"] for r in normal["records"]) == list(range(1, 9))},
                      {"name": f"{s['per_minute']} objects a minute, 8 needed", "passed": (s["per_minute"] or 0) >= 8}, {"name": "No fault was reported", "passed": not normal["faults"]}],
           "log": [x for x in normal["log"] if x["kind"] != "state"]}
    return row | {"passed": all(c["passed"] for c in row["checks"])}


class CheckIn(BaseModel):
    seed: int = Field(1, ge=0, le=1_000_000)
    project_id: str | None = Field(None, max_length=32)


@router.post("/checks", status_code=201)
def check(body: CheckIn, db: DB) -> Run:
    """Every fault scenario, and what its log proves. The logs are kept, so each verdict can be read again."""
    _known(db, body.project_id)
    began = time.monotonic()
    rows = [twin.judge(s[0], body.seed) for s in twin.SCENARIOS]
    normal = twin.simulate(NORMAL, 60, body.seed)
    rows.insert(0, normal_row(normal, body.seed))
    good = {r["id"] for r in rows if r["passed"]}
    needs = [{"id": r[0], "text": r[1], "shown_by": r[3], "state": "not shown" if not r[3] else "shown in the twin" if set(r[3]) <= good else "failed"} for r in REQUIREMENTS]
    summary = {"passed": len(good), "of": len(rows), "failed": [r["id"] for r in rows if not r["passed"]], "seed": body.seed, "per_minute": normal["summary"]["per_minute"]}
    return _keep(db, body.project_id, "check", "All fault scenarios", None, began, summary, {"scenarios": rows, "requirements": needs}, len(good) == len(rows))


@router.get("/runs")
def runs(db: DB, limit: Annotated[int, Query(ge=1, le=200)] = 50) -> list[RunLine]:
    return [_out(r, RunLine) for r in db.execute(select(*(getattr(MicrofactoryRun, k) for k in RunLine.model_fields)).order_by(MicrofactoryRun.at.desc()).limit(limit))]


@router.get("/runs/{run_id}")
def one_run(run_id: str, db: DB) -> Run:
    if not (found := db.get(MicrofactoryRun, run_id)):
        raise HTTPException(404, "Run not found")
    return _out(found, Run)
