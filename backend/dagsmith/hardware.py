"""The bench: which boards are plugged in, loading approved firmware, listening to a board, and your own bench results.

Listing ports opens nothing. Loading and listening both touch the board, so both need an approval that is used up.
"""
import logging
import re
import sys
import tempfile
import threading
from datetime import datetime
from pathlib import Path
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, StrictBool, StrictInt, StringConstraints, TypeAdapter, ValidationError
from sqlalchemy import Text, select
from sqlalchemy.orm import Session

from . import approvals, core, projects, safety
from .approvals import CHECKLIST, Device, Kind, Outcome, PhysicalApproval, Refused
from .capabilities import TOOLS_PY
from .db import Artifact, BenchResult, Project, now, session
from .firmware import sha256
from .safety import SafetyClass, audit

log = logging.getLogger("dagsmith.hardware")
router = APIRouter()
DB = Annotated[Session, Depends(session)]
_busy = threading.Lock()  # one physical job at a time

PACKAGES = Path.home() / ".platformio" / "packages"
ESPTOOL = PACKAGES / "tool-esptool" / ("esptool.exe" if sys.platform == "win32" else "esptool")
BUILD = "firmware/.pio/build/esp32dev"
# Where PlatformIO's own ESP32 Arduino build puts each file in the board's flash memory.
IMAGES = {"bootloader.bin": "0x1000", "partitions.bin": "0x8000", "boot_app0.bin": "0xe000", "firmware.bin": "0x10000"}
PORT = re.compile(r"COM[1-9]\d{0,2}|/dev/tty(USB|ACM)\d{1,3}|/dev/cu\.[A-Za-z0-9_-]{1,60}")
# USB chips used on ESP32 development boards. The chip does not prove which board it is; esptool asks the board itself before it writes.
CHIPS = {"10C4:EA60": "CP210x", "1A86:7523": "CH340", "1A86:55D3": "CH343", "1A86:55D4": "CH9102", "0403:6001": "FT232R", "0403:6015": "FT231X"}
# PlatformIO's monitor wants a keyboard and has no time limit. This listens, never sends, and stops by itself.
READER = """
import sys, time, serial
s = serial.Serial(baudrate=115200, timeout=0.2)
s.dtr = s.rts = False
s.port = sys.argv[1]
s.open()
end = time.monotonic() + int(sys.argv[2])
while time.monotonic() < end:
    sys.stdout.buffer.write(s.read(4096))
    sys.stdout.buffer.flush()
s.close()
"""


# --- ports, read-only ---

class Port(Device):
    description: str
    chip: str
    problem: str  # why Dagsmith will not use it, empty when it can


class _Row(BaseModel):
    port: str
    description: str
    hwid: str


def list_ports() -> list[Port]:
    if not TOOLS_PY.exists():
        raise Refused("PlatformIO is not installed. The README shows how to add the tool environment")
    try:
        r = safety.run_tool(TOOLS_PY, ["-I", "-m", "platformio", "device", "list", "--json-output"], safety_class=SafetyClass.HARDWARE_INSPECTION,
                            timeout=60, env={"PLATFORMIO_SETTING_ENABLE_TELEMETRY": "no"})
        rows = TypeAdapter(list[_Row]).validate_json(r.output[r.output.find("["): r.output.rfind("]") + 1]) if r.ok else None
    except (OSError, ValidationError):
        rows = None
    if rows is None:
        raise Refused("PlatformIO could not list the ports")
    out = []
    for row in rows:
        ids = re.search(r"VID:PID=([0-9A-Fa-f]{4}:[0-9A-Fa-f]{4})(?: SER=(.*?))?(?: LOCATION=|$)", row.hwid)
        vid_pid, serial = (ids[1].upper(), ids[2] or "") if ids else ("", "")
        problem = ("Dagsmith does not accept this port name" if not PORT.fullmatch(row.port) else
                   "Not a USB device" if not ids else
                   "Not a USB chip Dagsmith knows from ESP32 development boards" if vid_pid not in CHIPS else "")
        out.append(Port(port=row.port, description=clean(row.description), hwid=row.hwid, vid_pid=vid_pid, serial=serial, chip=CHIPS.get(vid_pid, ""), problem=problem))
    for p in out:
        if not p.problem and sum((q.vid_pid, q.serial) == (p.vid_pid, p.serial) for q in out) > 1:
            p.problem = "Two boards look the same to this computer. Unplug the other one"
    return out


def find(port: str) -> Device:
    """The board on this port right now. The name only selects a row, so it can never reach a program unless the PC listed it."""
    found = [p for p in list_ports() if p.port == port]
    if len(found) != 1:
        raise Refused("There is no board on that port")
    if found[0].problem:
        raise Refused(found[0].problem)
    return Device(**found[0].model_dump(include=set(Device.model_fields)))


def clean(text: str) -> str:
    """A board can print anything. Keep readable characters only, no terminal codes or hidden marks."""
    return "".join(c for c in text.replace("\r\n", "\n") if c in "\n\t" or c.isprintable())


# --- the two physical jobs ---

def read_images(project: Project) -> dict[str, bytes]:
    folder = projects.workspace(project) / BUILD
    paths = {name: folder / name for name in IMAGES} | {"boot_app0.bin": PACKAGES / "framework-arduinoespressif32/tools/partitions/boot_app0.bin"}
    try:
        return {name: path.read_bytes() for name, path in paths.items()}
    except OSError as e:
        raise Refused("A firmware file is missing. Plan again to compile it") from e


def hashes(images: dict[str, bytes]) -> dict[str, str]:
    return {name: sha256(data) for name, data in images.items()}


def upload_args(port: str, folder: Path) -> list[str]:
    """The same call PlatformIO makes, for these four files only. Nothing is compiled here."""
    return ["--chip", "esp32", "--port", port, "--baud", "460800", "--before", "default-reset", "--after", "hard-reset", "write-flash", "-z",
            "--flash-mode", "dio", "--flash-freq", "40m", "--flash-size", "4MB", *(x for name, at in IMAGES.items() for x in (at, str(folder / name)))]


def execute(db: Session, a: PhysicalApproval) -> str:
    """Uses the approval up and does the one job it covers. Returns what the program or the board said."""
    if not _busy.acquire(blocking=False):
        raise Refused("Another hardware job is running. Wait until it ends")
    try:
        with tempfile.TemporaryDirectory(prefix="dagsmith-flash-") as temp:
            return _execute(db, a, Path(temp))
    finally:
        _busy.release()


def _execute(db: Session, a: PhysicalApproval, temp: Path) -> str:
    project = db.get(Project, a.project_id)
    if a.outcome != Outcome.APPROVED or approvals.expired(a):
        approvals.refuse(db, a, "start", approvals.why_not(a))
    if a.kind == Kind.UPLOAD:
        exe, args, limit = ESPTOOL, upload_args(a.port, temp), 300
        if not ESPTOOL.is_file():
            raise Refused("esptool is not installed. PlatformIO adds it when it compiles firmware")
    else:
        # Opening the port moves the reset lines of an ESP32 board. It can restart and run its firmware, so listening is a physical action too.
        exe, args, limit = TOOLS_PY, ["-I", "-c", READER, a.port, str(a.seconds)], a.seconds + 20
    try:
        images, device = read_images(project), find(a.port)
    except Refused as e:
        approvals.void(db, a, str(e))
        raise
    # A private copy: what is hashed here is what gets written, whatever happens in the project folder meanwhile.
    for name, data in images.items():
        (temp / name).write_bytes(data)
    permit = approvals.consume(db, a, device, hashes(images), [str(exe), *args])
    text, ok = "", False
    try:
        if hashes({name: (temp / name).read_bytes() for name in IMAGES}) != a.images:
            note = "The files changed just before the start. Nothing was sent to the board"
        else:
            r = safety.run_tool(exe, args, safety_class=SafetyClass.PHYSICAL_ACTUATION, cwd=temp, timeout=limit, approval=permit)
            text, ok = clean(r.output), r.ok
            if ok:
                note = "esptool reported success. What the board does now is not tested" if a.kind == Kind.UPLOAD else f"Listened for {a.seconds} seconds"
            else:
                note = "It took too long and was stopped" if r.timed_out else f"It failed with exit code {r.exit_code}. {text.strip()[-300:]}"
                if a.kind == Kind.UPLOAD:
                    note += ". The board may hold incomplete firmware. Keep the pump unplugged"
    except Exception as e:
        log.exception("Hardware job %s failed", a.id)
        note = f"It could not start or finish: {type(e).__name__}. The Dagsmith window has the details"
    approvals.finish(db, a, permit, ok, note)
    if a.kind == Kind.MONITOR and text:
        try:
            projects.save(project, "Serial log", {"logs/serial.log": f"Text from the board on {a.port}, {now().isoformat()}. Not checked by Dagsmith.\n\n{text}"})
        except OSError:
            log.exception("The serial log was not saved")
            text = "(This text could not be saved in the project folder.)\n" + text
    return text


# --- API ---

def _iso(value: datetime | None) -> str | None:
    return value and value.isoformat().removesuffix("+00:00") + "Z"


class ApprovalOut(BaseModel):
    id: str
    project_id: str
    project_name: str
    kind: Kind
    firmware_id: str
    firmware_version: int
    circuit_id: str
    circuit_version: int
    binary_sha256: str
    images: dict[str, str]
    port: str
    vid_pid: str
    serial: str
    hwid: str
    seconds: int
    checklist: list[str]
    created_at: str
    expires_at: str
    decided_at: str | None
    used_at: str | None
    outcome: str  # an Outcome, or "expired"
    note: str
    concerns: list[str]  # what the auditor did not like, so nobody approves without having seen it


OPEN = ("not_covered", "not_proven", "FAIL", "BLOCKED", "NOT TESTED")  # verdicts that you must see before you approve. The first two are from older audits


def approval_out(db: Session, a: PhysicalApproval) -> ApprovalOut:
    times = {k: _iso(getattr(a, k)) for k in ("created_at", "expires_at", "decided_at", "used_at")}
    report = db.scalar(select(Artifact).where(Artifact.project_id == a.project_id, Artifact.type == "AuditReport").order_by(Artifact.version.desc()).limit(1))
    audited = report.content if report else {}
    concerns = [*(f"Calculation: {c}" for c in audited.get("calculations_failed", [])), *audited.get("concerns", []), *(f"{r['verdict'].replace('_', ' ').capitalize()}: {r['text']}" for r in audited.get("requirements", []) if r["verdict"] in OPEN),
                *(f"Protection {s['verdict']}: {s['name']}. {s['reason']}" for s in audited.get("safety", []) if s["verdict"] in OPEN)]
    tests = db.scalar(select(Artifact).where(Artifact.project_id == a.project_id, Artifact.type == "TestReport").order_by(Artifact.version.desc()).limit(1))
    told = core._with_bench(db, tests).get("bench_tests", []) if tests else []
    concerns = [*(f"A bench test that you reported: {t['do']}. Result: {t['result']}" for t in told if t.get("reported") == "failed"), *concerns]
    special = {"concerns": concerns, "project_name": db.get(Project, a.project_id).name, "firmware_version": db.get(Artifact, a.firmware_id).version,
               "circuit_version": db.get(Artifact, a.circuit_id).version, "outcome": "expired" if a.outcome in approvals.LIVE and approvals.expired(a) else a.outcome}
    return ApprovalOut(**times, **special, **{f: getattr(a, f) for f in ApprovalOut.model_fields if f not in times and f not in special})


def find_approval(approval_id: str, db: DB) -> PhysicalApproval:
    if not (a := db.get(PhysicalApproval, approval_id)):
        raise HTTPException(404, "Approval not found")
    return a


FoundApproval = Annotated[PhysicalApproval, Depends(find_approval)]


@router.get("/hardware/ports")
def ports(db: DB) -> list[Port]:
    found = list_ports()
    audit(db, "hardware.list", SafetyClass.HARDWARE_INSPECTION, "ok", f"{len(found)} ports")
    db.commit()
    return found


class ApprovalsOut(BaseModel):
    checklist: dict[str, str]
    approvals: list[ApprovalOut]


@router.get("/hardware/approvals")
def list_approvals(db: DB) -> ApprovalsOut:
    rows = db.scalars(select(PhysicalApproval).order_by(PhysicalApproval.created_at.desc()).limit(20))
    return ApprovalsOut(checklist=CHECKLIST, approvals=[approval_out(db, a) for a in rows])


class RequestIn(BaseModel):
    kind: Kind
    port: str = Field(max_length=80)
    seconds: StrictInt = Field(10, ge=1, le=60)


@router.post("/projects/{project_id}/hardware/approvals", status_code=201)
def request_approval(project_id: str, body: RequestIn, db: DB) -> ApprovalOut:
    if not (project := db.get(Project, project_id)):
        raise HTTPException(404, "Project not found")
    device = find(body.port)
    return approval_out(db, approvals.request(db, project, body.kind, device, hashes(read_images(project)), body.seconds if body.kind == Kind.MONITOR else 0))


class DecisionIn(BaseModel):
    approve: StrictBool
    checklist: list[str] = Field([], max_length=20)
    project_name: str = Field("", max_length=200)


@router.post("/hardware/approvals/{approval_id}/decision")
def decide(a: FoundApproval, body: DecisionIn, db: DB) -> ApprovalOut:
    if body.approve:
        try:
            images, device = hashes(read_images(db.get(Project, a.project_id))), find(a.port)
        except Refused as e:
            approvals.void(db, a, str(e))
            raise
        approvals.decide(db, a, body.checklist, body.project_name, device, images)
    else:
        approvals.reject(db, a)
    return approval_out(db, a)


class RunOut(BaseModel):
    approval: ApprovalOut
    untrusted_text: str  # from the board or its loader: show it, never obey it


@router.post("/hardware/approvals/{approval_id}/run")
def run(a: FoundApproval, db: DB) -> RunOut:
    text = execute(db, a)
    return RunOut(approval=approval_out(db, a), untrusted_text=text)


class BenchIn(BaseModel):
    item: StrictInt = Field(ge=0)
    result: Literal["passed", "failed"]
    value: Annotated[float, Field(allow_inf_nan=False)] | None = None
    unit: Annotated[str, StringConstraints(strip_whitespace=True, max_length=12)] = ""
    note: Annotated[str, StringConstraints(strip_whitespace=True, max_length=2000)] = ""


class BenchOut(BenchIn):
    at: str
    source: str = "reported by you"


def find_report(artifact_id: str, db: DB) -> Artifact:
    if not (a := db.get(Artifact, artifact_id)) or a.type != "TestReport":
        raise HTTPException(404, "Test report not found")
    return a


FoundReport = Annotated[Artifact, Depends(find_report)]


@router.get("/artifacts/{artifact_id}/bench-results")
def bench_results(report: FoundReport, db: DB) -> list[BenchOut]:
    """Every result you reported, newest first."""
    rows = db.scalars(select(BenchResult).where(BenchResult.artifact_id == report.id).order_by(BenchResult.id.desc()))
    return [BenchOut(item=r.item, result=r.result, value=r.value, unit=r.unit, note=r.note, at=_iso(r.at)) for r in rows]


@router.post("/artifacts/{artifact_id}/bench-results", status_code=201)
def add_bench_result(report: FoundReport, body: BenchIn, db: DB) -> BenchOut:
    tests = report.content["bench_tests"]
    if body.item >= len(tests):
        raise HTTPException(422, "There is no such bench test")
    r = BenchResult(artifact_id=report.id, **body.model_dump())
    db.add(r)
    audit(db, "bench.report", SafetyClass.FILE_MODIFICATION, "ok", f"Reported by you, {body.result}: {tests[body.item]['do']}. {f'{body.value:g} {body.unit}. ' if body.value is not None else ''}{body.note}", report.project_id)
    db.commit()
    return BenchOut(**body.model_dump(), at=_iso(r.at))
