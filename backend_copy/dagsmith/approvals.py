"""Your approval for one physical action: bound to exact files, port and board, short-lived, and usable once.

Only `decide` can approve, and only the API calls it. No agent or model may import this. A typed or spoken stop may only use `void_all`.
Any doubt voids the approval; it never comes back.
"""
import threading
from datetime import datetime, timedelta, timezone
from enum import StrEnum
from typing import NoReturn

from pydantic import BaseModel
from sqlalchemy import JSON, CheckConstraint, DateTime, ForeignKey, String, Text, select, update
from sqlalchemy.orm import Mapped, Session, mapped_column

from . import core
from .db import Artifact, Base, Decision, Project, ProjectStatus, TaskStatus, _in, new_id, now
from .safety import SafetyClass, audit

LIFETIME = timedelta(minutes=10)
BOARD = "esp32dev"  # the only board Dagsmith makes firmware for
CHECKLIST = {
    "power_isolated": "The 5 V supply is switched off and unplugged",
    "pump_off": "The pump is unplugged, or its hand switch is off",
    "one_supply": "USB and the 5 V supply are not both connected. Only USB is",
    "wiring_compared": "I compared the wiring with the approved circuit, wire by wire, including the fuse",
    "water_away": "Water is away from the electronics",
    "hands_clear": "I am at the bench, my hands and everything else are clear of moving parts",
    "cut_power": "I can cut the power by hand at once, without this computer",
}


class Kind(StrEnum):
    UPLOAD = "upload"
    MONITOR = "monitor"


class Outcome(StrEnum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    VOID = "void"
    STARTED = "started"  # used, no result yet. It stays like this if Dagsmith dies during the work
    DONE = "done"
    FAILED = "failed"


LIVE = (Outcome.PENDING, Outcome.APPROVED)


class Refused(core.Conflict):
    """The API answers 409 with the reason."""


class Device(BaseModel):
    port: str
    vid_pid: str
    serial: str
    hwid: str  # everything the port reports, with the USB socket it is in


class PhysicalApproval(Base):
    __tablename__ = "physical_approvals"
    __table_args__ = (CheckConstraint(_in("kind", Kind), name="ck_physical_approvals_kind"),
                      CheckConstraint(_in("outcome", Outcome), name="ck_physical_approvals_outcome"))
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"), index=True)
    kind: Mapped[str] = mapped_column(String(16))
    firmware_id: Mapped[str] = mapped_column(ForeignKey("artifacts.id"))
    circuit_id: Mapped[str] = mapped_column(ForeignKey("artifacts.id"))
    binary_sha256: Mapped[str] = mapped_column(String(64))
    images: Mapped[dict] = mapped_column(JSON)  # every file that is written to the board: sha256
    port: Mapped[str] = mapped_column(String(80))
    vid_pid: Mapped[str] = mapped_column(String(9))
    serial: Mapped[str] = mapped_column(String(200))
    hwid: Mapped[str] = mapped_column(String(400))
    seconds: Mapped[int] = mapped_column(default=0)  # how long the monitor listens
    checklist: Mapped[list] = mapped_column(JSON, default=list)  # what you ticked
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    outcome: Mapped[str] = mapped_column(String(16), default=Outcome.PENDING)
    note: Mapped[str] = mapped_column(Text, default="")


def expired(a: PhysicalApproval) -> bool:
    return a.expires_at.replace(tzinfo=timezone.utc) <= now()  # SQLite drops the zone; every stored time is UTC


def why_not(a: PhysicalApproval) -> str:
    if a.outcome in LIVE and expired(a):
        return "This approval expired. Ask for a new one"
    return {Outcome.PENDING: "You have not approved this yet", Outcome.APPROVED: "You already approved this", Outcome.REJECTED: "You rejected this",
            Outcome.VOID: f"This approval is void. {a.note}"}.get(a.outcome, "This approval was already used. Each one works once")


def _log(db: Session, a: PhysicalApproval, action: str, outcome: str, detail: str = "") -> None:
    audit(db, f"hardware.{action}", SafetyClass.PHYSICAL_ACTUATION, outcome,
          f"{a.kind} {a.id} on {a.port} ({a.vid_pid}, serial {a.serial or 'none'}), firmware {a.binary_sha256}. {detail}", a.project_id)


def refuse(db: Session, a: PhysicalApproval, action: str, why: str) -> NoReturn:
    """Every refusal leaves a trace, also when nothing changed."""
    _log(db, a, action, "refused", why)
    db.commit()
    raise Refused(why)


def _move(db: Session, a: PhysicalApproval, old: tuple[Outcome, ...], new: Outcome, **values) -> bool:
    """One atomic step in the database, so two requests can never both win."""
    won = db.execute(update(PhysicalApproval).where(PhysicalApproval.id == a.id, PhysicalApproval.outcome.in_(old), PhysicalApproval.expires_at > now())
                     .values(outcome=new, **values).execution_options(synchronize_session=False)).rowcount == 1
    db.expire_all()  # compare with what is in the database now, not with what this request read earlier
    return won


def evidence(db: Session, project: Project, images: dict[str, str]) -> dict[str, str]:
    """What Dagsmith's own records allow to go on a board right now. Refuses unless everything fits."""
    if project.status == ProjectStatus.ARCHIVED:
        raise Refused("This project is archived. Set it active first")
    # A task that is being done again keeps its old result on record, but that result is for the design of before.
    current = {t.id for t in core.latest_round(db, project.id) if t.status == TaskStatus.SUCCEEDED}

    def newest(kind: str, name: str) -> Artifact:
        a = db.scalar(select(Artifact).where(Artifact.project_id == project.id, Artifact.type == kind).order_by(Artifact.version.desc()).limit(1))
        if not a or a.task_id not in current:
            raise Refused(f"The latest plan has no finished {name} yet")
        return a

    circuit, firmware, report = newest("CircuitDesign", "circuit"), newest("FirmwarePackage", "firmware"), newest("AuditReport", "audit report")
    tests = newest("TestReport", "test report")
    if tests.state != "logic_tested" or tests.created_at < firmware.created_at:
        raise Refused("This firmware has not passed its logic tests")
    for a, name, needs in ((firmware, "firmware", (circuit,)), (tests, "test report", (firmware,)), (report, "audit", (circuit, firmware, tests))):
        made_from = (a.made_with or {}).get("inputs", {})
        if old := [n.type for n in needs if made_from.get(n.type) != n.version]:
            raise Refused(f"The {name} was not made from the newest {', '.join(old)}, or that was not recorded. Do that task again, or plan again")
    decision = db.get(Decision, circuit.id)
    if not decision or not decision.approved:
        raise Refused("The newest circuit is not approved")
    if report.state != "audited_on_paper":
        raise Refused("The auditor found problems. Fix them first")
    if report.created_at < max(firmware.created_at, tests.created_at):
        raise Refused("The audit is older than the firmware or its tests")
    if firmware.state != "compiled" or firmware.content["board"] != BOARD:
        raise Refused("This firmware was not compiled for the board Dagsmith knows")
    if family := firmware.content.get("family"):  # the checklist below is about a pump and water
        raise Refused(f"Dagsmith has no safety checklist for loading {family} firmware yet, so it does not load it")
    build = firmware.content["build"]
    if images["firmware.bin"] != build["binary_sha256"] or any(images[k] != v for k, v in build.get("images", {}).items() if k in images):
        raise Refused("The firmware file is not the one Dagsmith compiled")
    return {"firmware_id": firmware.id, "circuit_id": circuit.id, "binary_sha256": images["firmware.bin"]}


def _problem(db: Session, a: PhysicalApproval, device: Device, images: dict[str, str]) -> str | None:
    try:
        facts = evidence(db, db.get(Project, a.project_id), images)
    except Refused as e:
        return str(e)
    if changed := [k for k, v in (facts | {"images": images} | device.model_dump()).items() if getattr(a, k) != v]:
        return f"Changed since the request: {', '.join(changed)}"
    return None


def void(db: Session, a: PhysicalApproval, why: str) -> None:
    if _move(db, a, LIVE, Outcome.VOID, note=why):
        _log(db, a, "void", "refused", why)
    else:
        _log(db, a, "void", "refused", f"{why}. Nothing to take back: {why_not(a)}")
    db.commit()


def void_all(db: Session, why: str) -> int:
    """For a stop command. It can only take approvals back."""
    rows = list(db.scalars(select(PhysicalApproval).where(PhysicalApproval.outcome.in_(LIVE), PhysicalApproval.expires_at > now())))
    for a in rows:
        void(db, a, why)
    return len(rows)


def request(db: Session, project: Project, kind: Kind, device: Device, images: dict[str, str], seconds: int = 0) -> PhysicalApproval:
    """The caller names a project and a port. Every other value is Dagsmith's own."""
    try:
        facts = evidence(db, project, images)
    except Refused as e:
        audit(db, "hardware.request", SafetyClass.PHYSICAL_ACTUATION, "refused", f"{kind} on {device.port}. {e}", project.id)
        db.commit()
        raise
    for old in db.scalars(update(PhysicalApproval).where(PhysicalApproval.outcome.in_(LIVE)).values(outcome=Outcome.VOID, note="Replaced by a newer request")
                          .returning(PhysicalApproval).execution_options(synchronize_session=False, populate_existing=True)).all():
        _log(db, old, "void", "refused", "It had expired" if expired(old) else "Replaced by a newer request")
    a = PhysicalApproval(project_id=project.id, kind=kind, images=images, seconds=seconds, expires_at=now() + LIFETIME, **facts, **device.model_dump())
    db.add(a)
    db.flush()
    _log(db, a, "request", "ok")
    db.commit()
    return a


def reject(db: Session, a: PhysicalApproval) -> None:
    """Also takes back an approval that was not used yet."""
    if not _move(db, a, LIVE, Outcome.REJECTED, decided_at=now()):
        refuse(db, a, "reject", why_not(a))
    _log(db, a, "reject", "ok")
    db.commit()


def decide(db: Session, a: PhysicalApproval, ticked: list[str], typed_name: str, device: Device, images: dict[str, str]) -> None:
    """Your yes. It does not start anything."""
    if a.outcome != Outcome.PENDING or expired(a):
        refuse(db, a, "approve", why_not(a))
    if set(ticked) != set(CHECKLIST):
        refuse(db, a, "approve", "Check every item on the list yourself and tick it. Nothing was approved")
    if typed_name.strip() != db.get(Project, a.project_id).name:
        refuse(db, a, "approve", "The project name does not match. Nothing was approved")
    if why := _problem(db, a, device, images):
        void(db, a, why)
        raise Refused(f"This request is void. {why}")
    if not _move(db, a, (Outcome.PENDING,), Outcome.APPROVED, decided_at=now(), checklist=list(CHECKLIST)):
        refuse(db, a, "approve", why_not(a))
    _log(db, a, "approve", "ok", "Every checklist item ticked by a person")
    db.commit()


class Permit:
    """Proof of a used approval. Making one yourself is useless: only the very objects kept in `_permits` count."""


_permits: dict[Permit, tuple[SafetyClass, tuple[str, ...]]] = {}
_lock = threading.Lock()


def consume(db: Session, a: PhysicalApproval, device: Device, images: dict[str, str], command: list[str]) -> Permit:
    """Use the approval up, then compare everything again. The write lock of the first step holds until the commit."""
    if not _move(db, a, (Outcome.APPROVED,), Outcome.STARTED, used_at=now()):
        db.rollback()
        refuse(db, a, "start", why_not(a))
    if why := _problem(db, a, device, images):
        a.outcome, a.note, a.used_at = Outcome.VOID, why, None
        _log(db, a, "void", "refused", why)
        db.commit()
        raise Refused(f"This approval is void, nothing was started. {why}")
    _log(db, a, "start", "ok")
    db.commit()
    permit = Permit()
    with _lock:
        _permits[permit] = (SafetyClass.PHYSICAL_ACTUATION, tuple(command))
    return permit


def redeem(permit: object, safety_class: SafetyClass, command: list[str]) -> bool:
    """For safety.authorize only: true once, for exactly the approved command."""
    if type(permit) is not Permit:
        return False
    with _lock:
        return _permits.pop(permit, None) == (safety_class, tuple(command))


def finish(db: Session, a: PhysicalApproval, permit: Permit, ok: bool, note: str) -> None:
    with _lock:
        _permits.pop(permit, None)  # if the program never started, nothing may start later either
    db.execute(update(PhysicalApproval).where(PhysicalApproval.id == a.id, PhysicalApproval.outcome == Outcome.STARTED)
               .values(outcome=Outcome.DONE if ok else Outcome.FAILED, note=note[:2000]))
    _log(db, a, "finish", "ok" if ok else "failed", note)
    db.commit()
