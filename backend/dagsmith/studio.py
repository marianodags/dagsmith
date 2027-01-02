"""Guided, digital-only embedded reference designs."""
import csv
import io
import json
import zipfile
from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field
from sqlalchemy import JSON, DateTime, ForeignKey, String, UniqueConstraint, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Mapped, Session, mapped_column

from .db import Base, Project, new_id, now, session
from .engineering_validation import validate_reference

router = APIRouter(prefix="/studio")
DB = Annotated[Session, Depends(session)]

PROFILES = {
    "esp32dev": {
        "name": "ESP32 Dev Module", "revision": 1, "volts": 3.3, "platform": "espressif32@9.0.0",
        "board": "esp32dev", "default_led": "18", "default_button": "19",
        "pins": {str(n): {"output": n < 34, "pullup": n < 34} for n in (18, 19, 21, 22, 23, 25, 26, 27, 32, 33, 34, 35, 36, 39)},
        "source": "https://docs.espressif.com/projects/arduino-esp32/en/latest/boards/ESP32-DevKitC-1.html",
        "tool_source": "https://docs.platformio.org/en/stable/boards/espressif32/esp32dev.html",
        "limits": "Curated digital pins for the classic ESP32. Board variants may differ. GPIO34–39 are input-only without internal pull-ups.",
    },
    "nanoatmega328": {
        "name": "Arduino Nano ATmega328P", "revision": 1, "volts": 5.0, "platform": "atmelavr@5.1.0",
        "board": "nanoatmega328", "default_led": "5", "default_button": "4",
        "pins": {str(n): {"output": True, "pullup": True} for n in range(2, 13)},
        "source": "https://docs.arduino.cc/resources/datasheets/A000005-datasheet.pdf",
        "tool_source": "https://docs.platformio.org/en/stable/boards/atmelavr/nanoatmega328.html",
        "limits": "Classic Nano only. Curated digital pins exclude serial pins and the onboard LED pin.",
    },
}


class StudioDesign(Base):
    __tablename__ = "studio_designs"
    __table_args__ = (UniqueConstraint("project_id", "version", name="uq_studio_design_version"),)
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"), index=True)
    version: Mapped[int]
    snapshot: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class DesignIn(BaseModel):
    board: Literal["esp32dev", "nanoatmega328"]
    led_pin: str = Field(max_length=4)
    button_pin: str = Field(max_length=4)
    resistor_ohms: int = Field(ge=100, le=10000)


def evaluate(spec: DesignIn) -> dict:
    p = PROFILES[spec.board]
    wiring = [
        ["Board", spec.led_pin, "Resistor", "1", "LED output"],
        ["Resistor", "2", "LED", "Anode", "Series resistor"],
        ["LED", "Cathode", "Board", "GND", "Return"],
        ["Board", spec.button_pin, "Button", "1", "Input pull-up"],
        ["Button", "2", "Board", "GND", "Return"],
    ]
    findings = validate_reference(spec.model_dump(), p, wiring)
    checks = [{"name": f["name"], "passed": f["status"] == "passed"}
              for f in findings if f["status"] in ("passed", "failed")]
    result = {"spec": spec.model_dump(), "profile_revision": p["revision"], "nominal_volts": p["volts"],
              "assumed_led_v": 1.8, "checks": checks,
              "findings": findings, "estimated_ma": round((p["volts"] - 1.8) / spec.resistor_ohms * 1000, 2),
              "passed": all(c["passed"] for c in checks), "evidence": "digital rules only"}
    if not result["passed"]:
        return result
    table = io.StringIO(newline="")
    writer = csv.writer(table, lineterminator="\n")
    writer.writerow(["From part", "From pin", "To part", "To pin", "Purpose"])
    writer.writerows(wiring)
    bom = io.StringIO(newline="")
    parts = csv.writer(bom, lineterminator="\n")
    parts.writerow(["Part", "Quantity", "Notes"])
    parts.writerows([
        [p["name"], 1, "Confirm exact board variant"],
        ["Indicator LED", 1, "Assumed 1.8 V forward drop"],
        ["Series resistor", 1, f"{spec.resistor_ohms} ohms; verify rating"],
        ["Momentary button", 1, "Normally open; confirm pinout"],
    ])
    source = ("#include <Arduino.h>\n"
              f"constexpr int LED_PIN = {spec.led_pin};\nconstexpr int BUTTON_PIN = {spec.button_pin};\n"
              "void setup() { pinMode(LED_PIN, OUTPUT); pinMode(BUTTON_PIN, INPUT_PULLUP); }\n"
              "void loop() { digitalWrite(LED_PIN, digitalRead(BUTTON_PIN) == LOW ? HIGH : LOW); }\n")
    files = {
        "platformio.ini": f"[env:{spec.board}]\nplatform = {p['platform']}\nboard = {p['board']}\nframework = arduino\n",
        "src/main.cpp": source,
        "wiring.csv": table.getvalue(),
        "bom.csv": bom.getvalue(),
        "README.md": ("# Button and LED reference\n\nDigital design only. Review the exact board, LED polarity, "
                      "resistor rating and button pinout before assembly. The current estimate assumes a 1.8 V LED "
                      "forward drop and nominal board voltage. Use a suitable series resistor.\n\n"
                      f"Build with PlatformIO for `{spec.board}` using `pio run`. Compilation and physical behavior "
                      "have not been verified by Dagsmith. No upload is performed.\n\n"
                      f"Board source: {p['source']}\n\nTool source: {p['tool_source']}\n"),
    }
    return result | {"wiring": wiring, "files": files, "sources": [p["source"], p["tool_source"]]}


@router.get("/profiles")
def profiles():
    return PROFILES


@router.post("/preview")
def preview(spec: DesignIn):
    return evaluate(spec)


def project_exists(db: Session, project_id: str):
    if not db.get(Project, project_id):
        raise HTTPException(404, "Project not found")


def design_out(row: StudioDesign):
    return {"id": row.id, "project_id": row.project_id, "version": row.version,
            "created_at": row.created_at.isoformat(), "snapshot": row.snapshot}


@router.get("/projects/{project_id}/designs")
def designs(project_id: str, db: DB):
    project_exists(db, project_id)
    return [design_out(row) for row in db.scalars(select(StudioDesign).where(StudioDesign.project_id == project_id)
                                                    .order_by(StudioDesign.version.desc()))]


@router.post("/projects/{project_id}/designs", status_code=201)
def save_design(project_id: str, spec: DesignIn, db: DB):
    project_exists(db, project_id)
    snapshot = evaluate(spec)
    if not snapshot["passed"]:
        raise HTTPException(422, "Design checks failed. Review the preview.")
    version = (db.scalar(select(func.max(StudioDesign.version)).where(StudioDesign.project_id == project_id)) or 0) + 1
    row = StudioDesign(project_id=project_id, version=version, snapshot=snapshot)
    db.add(row)
    try:
        db.commit()
    except IntegrityError as e:
        db.rollback()
        raise HTTPException(409, "Another version was saved. Try again.") from e
    return design_out(row)


@router.get("/designs/{design_id}/pack")
def pack(design_id: str, db: DB):
    row = db.get(StudioDesign, design_id)
    if not row:
        raise HTTPException(404, "Design not found")
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, content in row.snapshot["files"].items():
            archive.writestr(name, content)
        manifest = {k: v for k, v in row.snapshot.items() if k != "files"}
        manifest.update(id=row.id, project_id=row.project_id, version=row.version, created_at=row.created_at.isoformat())
        archive.writestr("design.json", json.dumps(manifest, indent=2))
    return Response(data.getvalue(), media_type="application/zip",
                    headers={"Content-Disposition": f'attachment; filename="studio-v{row.version}.zip"'})


def simulation_plan(row: StudioDesign) -> dict:
    """Prepare a DC estimate from the saved snapshot, with the button omitted."""
    snapshot = row.snapshot
    spec = snapshot["spec"]
    profile = PROFILES[spec["board"]]
    if "nominal_volts" not in snapshot and snapshot.get("profile_revision") != profile["revision"]:
        raise HTTPException(409, "The saved board profile revision is unavailable.")
    volts = snapshot.get("nominal_volts", profile["volts"])
    drop = snapshot.get("assumed_led_v", 1.8)
    ohms = spec["resistor_ohms"]
    netlist = (f"Studio LED v{row.version}\n* Studio design {row.id}, profile revision {snapshot.get('profile_revision')}\n"
               f"V1 supply 0 DC {volts:g}\nR1 supply led {ohms}\nVLED led 0 DC {drop:g}\n.end\n")
    return {
        "name": f"Studio LED v{row.version}", "project_id": row.project_id, "netlist": netlist,
        "analysis": {"kind": "op"},
        "measures": [{"kind": "at", "signal": "i(v1)", "name": "Supply current",
                      "expected": -(volts - drop) / ohms, "tolerance_percent": 0.1}],
        "assumptions": [f"Source: Studio design {row.id}, version {row.version}, project {row.project_id}.",
                        f"Nominal board voltage {volts:g} V and fixed LED drop {drop:g} V.",
                        "LED is an ideal fixed voltage drop in the on state. Button, GPIO impedance, temperature and tolerances are omitted.",
                        "This DC estimate does not establish physical behavior."],
    }


def saved_design(db: Session, design_id: str) -> StudioDesign:
    if not (row := db.get(StudioDesign, design_id)):
        raise HTTPException(404, "Design not found")
    return row


@router.get("/designs/{design_id}/simulation")
def prepare_simulation(design_id: str, db: DB):
    return simulation_plan(saved_design(db, design_id))


@router.post("/designs/{design_id}/simulation", status_code=201)
def simulate_design(design_id: str, db: DB):
    from . import electronics

    plan = simulation_plan(saved_design(db, design_id))
    assumptions = tuple(plan.pop("assumptions"))
    return electronics.execute_run(electronics.RunIn(**plan), db, assumptions)
