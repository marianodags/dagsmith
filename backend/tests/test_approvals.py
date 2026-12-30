"""Tries to break the approval engine. No port, board or program is touched here."""
import threading
from datetime import timedelta

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from dagsmith import approvals, db, safety
from dagsmith.approvals import CHECKLIST, Device, Kind, Outcome, Permit, PhysicalApproval, Refused
from dagsmith.db import Artifact, AuditLog, Decision, EngineeringTask, Project, now
from dagsmith.safety import SafetyClass

IMAGES = {"bootloader.bin": "b" * 64, "partitions.bin": "c" * 64, "boot_app0.bin": "d" * 64, "firmware.bin": "a" * 64}
BOARD = Device(port="COM7", vid_pid="10C4:EA60", serial="0001", hwid="USB VID:PID=10C4:EA60 SER=0001 LOCATION=1-4")
COMMAND = ["esptool.exe", "--port", "COM7"]


def add(s, kind, state="", content=None, round=1, version=1, approved=None):
    task = EngineeringTask(project_id="p", round=round, position=version, key=f"{kind}{version}", agent="x", title=kind, status="succeeded")
    s.add(task)
    s.flush()
    newest = {x.type: x.version for x in s.scalars(select(Artifact).order_by(Artifact.version))}
    a = Artifact(project_id="p", task_id=task.id, type=kind, version=version, author="x", model="m", state=state, content=content or {}, made_with={"inputs": newest, "tools": []})
    s.add(a)
    s.flush()
    if approved is not None:
        s.add(Decision(artifact_id=a.id, approved=approved))
    s.commit()
    return a


def firmware(sha="a" * 64):
    return {"board": "esp32dev", "build": {"binary_sha256": sha}}


@pytest.fixture
def engine(tmp_path):
    engine = db.make_engine(f"sqlite:///{(tmp_path / 't.db').as_posix()}")
    db.Base.metadata.create_all(engine)
    yield engine
    engine.dispose()


@pytest.fixture
def s(engine):
    with Session(engine) as s:
        s.add(Project(id="p", slug="p", name="Plant Waterer"))
        s.commit()
        add(s, "CircuitDesign", "static_checked", approved=True)
        add(s, "FirmwarePackage", "compiled", firmware())
        add(s, "TestReport", "logic_tested")
        add(s, "AuditReport", "audited_on_paper")
        yield s


def ask(s, kind=Kind.UPLOAD):
    return approvals.request(s, s.get(Project, "p"), kind, BOARD, IMAGES)


def approve(s, a, ticked=tuple(CHECKLIST), name="Plant Waterer", device=BOARD, images=IMAGES):
    approvals.decide(s, a, list(ticked), name, device, images)


def approved(s):
    a = ask(s)
    approve(s, a)
    return a


@pytest.mark.parametrize("kind", ["CircuitDesign", "FirmwarePackage", "TestReport", "AuditReport"])
@pytest.mark.parametrize("status", ["pending", "failed", "blocked"])
def test_a_result_that_is_done_again_allows_nothing(s, kind, status):
    s.scalar(select(EngineeringTask).join(Artifact, Artifact.task_id == EngineeringTask.id).where(Artifact.type == kind)).status = status
    s.commit()
    with pytest.raises(Refused, match="no finished"):
        ask(s)


@pytest.mark.parametrize("kind,missing", [("FirmwarePackage", "CircuitDesign"), ("TestReport", "FirmwarePackage"), ("AuditReport", "TestReport")])
@pytest.mark.parametrize("change", [lambda i, k: {**i, k: 9}, lambda i, k: {x: v for x, v in i.items() if x != k}, None])
def test_only_results_made_from_each_other_count(s, kind, missing, change):
    a = s.scalar(select(Artifact).where(Artifact.type == kind))
    a.made_with = change and {"inputs": change(a.made_with["inputs"], missing), "tools": []}
    s.commit()
    with pytest.raises(Refused, match=f"not made from the newest.*{missing}"):
        ask(s)


def test_the_whole_path_binds_everything_and_leaves_a_record(s):
    a = approved(s)
    assert (a.binary_sha256, a.port, a.vid_pid, a.serial, a.outcome) == ("a" * 64, "COM7", "10C4:EA60", "0001", "approved")
    assert set(a.checklist) == set(CHECKLIST) and a.expires_at - a.created_at <= timedelta(minutes=10, seconds=1)
    permit = approvals.consume(s, a, BOARD, IMAGES, COMMAND)
    assert a.used_at and a.outcome == "started"
    assert approvals.redeem(permit, SafetyClass.PHYSICAL_ACTUATION, COMMAND)
    approvals.finish(s, a, permit, True, "fine")
    assert a.outcome == "done"
    assert [e.action for e in s.query(AuditLog)] == ["hardware.request", "hardware.approve", "hardware.start", "hardware.finish"]


@pytest.mark.parametrize("missing", CHECKLIST)
def test_every_item_must_be_ticked(s, missing):
    a = ask(s)
    with pytest.raises(Refused, match="every item"):
        approve(s, a, [x for x in CHECKLIST if x != missing])
    with pytest.raises(Refused, match="every item"):
        approve(s, a, [*(x for x in CHECKLIST if x != missing), "made_up"])
    assert a.outcome == "pending"


@pytest.mark.parametrize("name", ["", "plant waterer", "Plant", "Plant Waterer 2"])
def test_the_name_must_be_typed(s, name):
    a = ask(s)
    with pytest.raises(Refused, match="name"):
        approve(s, a, name=name)
    assert a.outcome == "pending"


def test_no_use_without_a_yes(s):
    a = ask(s)
    with pytest.raises(Refused, match="not approved"):
        approvals.consume(s, a, BOARD, IMAGES, COMMAND)
    approvals.reject(s, a)
    for act in (lambda: approve(s, a), lambda: approvals.reject(s, a), lambda: approvals.consume(s, a, BOARD, IMAGES, COMMAND)):
        with pytest.raises(Refused, match="rejected"):
            act()


def test_an_approval_can_be_taken_back(s):
    a = approved(s)
    approvals.reject(s, a)
    with pytest.raises(Refused, match="rejected"):
        approvals.consume(s, a, BOARD, IMAGES, COMMAND)


@pytest.mark.parametrize("ok", [True, False])
def test_works_once_even_after_a_failure(s, ok):
    a = approved(s)
    approvals.finish(s, a, approvals.consume(s, a, BOARD, IMAGES, COMMAND), ok, "")
    for act in (lambda: approvals.consume(s, a, BOARD, IMAGES, COMMAND), lambda: approve(s, a), lambda: approvals.reject(s, a)):
        with pytest.raises(Refused, match="already used"):
            act()
    assert a.outcome == ("done" if ok else "failed")


def test_expiry_before_the_yes_and_after_it(s):
    a = ask(s)
    a.expires_at = now() - timedelta(seconds=1)
    s.commit()
    with pytest.raises(Refused, match="expired"):
        approve(s, a)
    b = approved(s)
    b.expires_at = now() - timedelta(seconds=1)
    s.commit()
    with pytest.raises(Refused, match="expired"):
        approvals.consume(s, b, BOARD, IMAGES, COMMAND)
    assert b.used_at is None


def test_two_uses_at_once_give_one_permit(s, engine):
    ident, start, won, lost = approved(s).id, threading.Barrier(8), [], []

    def use():
        with Session(engine) as mine:
            a = mine.get(PhysicalApproval, ident)
            assert a.outcome == "approved"
            mine.commit()
            start.wait()
            try:
                won.append(approvals.consume(mine, a, BOARD, IMAGES, COMMAND))
            except Refused as e:
                lost.append(str(e))
    threads = [threading.Thread(target=use) for _ in range(8)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert len(won) == 1 and len(lost) == 7 and all("already used" in x for x in lost)


CHANGES = {
    "firmware file": (BOARD, IMAGES | {"firmware.bin": "e" * 64}),
    "bootloader file": (BOARD, IMAGES | {"bootloader.bin": "e" * 64}),
    "port": (BOARD.model_copy(update={"port": "COM8"}), IMAGES),
    "serial": (BOARD.model_copy(update={"serial": "0002"}), IMAGES),
    "chip": (BOARD.model_copy(update={"vid_pid": "1A86:7523"}), IMAGES),
    "socket": (BOARD.model_copy(update={"hwid": "USB VID:PID=10C4:EA60 SER=0001 LOCATION=1-5"}), IMAGES),
}


@pytest.mark.parametrize("what", CHANGES)
@pytest.mark.parametrize("when", ["before the yes", "after the yes"])
def test_any_other_board_or_file_voids_it_for_good(s, what, when):
    device, images = CHANGES[what]
    a = ask(s) if when == "before the yes" else approved(s)
    act = (lambda d, i: approve(s, a, device=d, images=i)) if when == "before the yes" else (lambda d, i: approvals.consume(s, a, d, i, COMMAND))
    with pytest.raises(Refused, match="void"):
        act(device, images)
    assert a.outcome == "void" and a.used_at is None
    with pytest.raises(Refused, match="void"):  # putting the old one back does not bring it to life
        act(BOARD, IMAGES)


RECORDS = {
    "newer firmware": lambda s: add(s, "FirmwarePackage", "compiled", firmware("f" * 64), version=2),
    "same firmware compiled again": lambda s: add(s, "FirmwarePackage", "compiled", firmware(), version=2),
    "newer circuit, no decision": lambda s: add(s, "CircuitDesign", version=2),
    "newer circuit, rejected": lambda s: add(s, "CircuitDesign", version=2, approved=False),
    "newer circuit, approved": lambda s: add(s, "CircuitDesign", version=2, approved=True),
    "audit found problems": lambda s: add(s, "AuditReport", "problems_found", version=2),
    "a new plan started": lambda s: add(s, "InventionBrief", round=2),
}


@pytest.mark.parametrize("what", RECORDS)
def test_newer_work_voids_it(s, engine, what):
    waiting = ask(s)
    with Session(engine) as other:  # another request, so this one still remembers the old state
        RECORDS[what](other)
    with pytest.raises(Refused, match="void"):
        approve(s, waiting)
    assert waiting.outcome == "void"


@pytest.mark.parametrize("what", RECORDS)
def test_newer_work_voids_an_approved_one(s, engine, what):
    a = approved(s)
    with Session(engine) as other:
        RECORDS[what](other)
    with pytest.raises(Refused, match="void"):
        approvals.consume(s, a, BOARD, IMAGES, COMMAND)
    assert a.outcome == "void"


def test_a_withdrawn_decision_voids_it(s):
    a = approved(s)
    s.get(Decision, a.circuit_id).approved = False
    s.commit()
    with pytest.raises(Refused, match="not approved"):
        approvals.consume(s, a, BOARD, IMAGES, COMMAND)


@pytest.mark.parametrize("gone", ["CircuitDesign", "FirmwarePackage", "AuditReport"])
def test_no_request_without_all_the_evidence(s, gone):
    s.query(Decision).delete() if gone == "CircuitDesign" else s.query(Artifact).filter_by(type=gone).delete()
    s.commit()
    with pytest.raises(Refused):
        ask(s)
    assert s.query(PhysicalApproval).count() == 0


def test_a_new_request_replaces_the_old_one(s):
    old = approved(s)
    ask(s)
    s.refresh(old)
    assert old.outcome == "void"


# --- the permit that opens safety.run_tool ---

def test_a_permit_cannot_be_made_copied_or_used_for_something_else(s):
    class Fake(Permit):
        __hash__ = lambda self: 0
        __eq__ = lambda self, other: True
    physical = SafetyClass.PHYSICAL_ACTUATION
    a = approved(s)
    permit = approvals.consume(s, a, BOARD, IMAGES, COMMAND)
    assert not any(approvals.redeem(x, physical, COMMAND) for x in (None, True, "yes", a, a.id, Permit(), Fake()))
    assert not approvals.redeem(permit, physical, [*COMMAND, "--erase-all"])
    assert not approvals.redeem(permit, physical, COMMAND)  # a wrong try uses it up too


@pytest.mark.parametrize("other", [SafetyClass.POWER_CONTROL, SafetyClass.HIGH_RISK_OPERATION])
def test_a_permit_covers_one_safety_class(s, other):
    assert not approvals.redeem(approvals.consume(s, approved(s), BOARD, IMAGES, COMMAND), other, COMMAND)


def test_a_finished_job_leaves_no_permit(s):
    a = approved(s)
    permit = approvals.consume(s, a, BOARD, IMAGES, COMMAND)
    approvals.finish(s, a, permit, False, "never started")
    assert not approvals.redeem(permit, SafetyClass.PHYSICAL_ACTUATION, COMMAND)


def test_run_tool_opens_for_a_permit_only(s, monkeypatch):
    """Needs the lead's change in safety.py."""
    if "approval" not in safety.run_tool.__kwdefaults__:
        pytest.skip("safety.run_tool does not take an approval yet")
    import sys
    harmless = [sys.executable, "-c", "print('ran')"]
    run = lambda permit, cls=SafetyClass.PHYSICAL_ACTUATION, args=harmless[1:]: safety.run_tool(harmless[0], args, safety_class=cls, approval=permit)
    a = approved(s)
    permit = approvals.consume(s, a, BOARD, IMAGES, harmless)
    for forged in (None, Permit(), "yes"):
        with pytest.raises(safety.NotAuthorized):
            run(forged)
    assert run(permit).output.strip() == "ran"
    with pytest.raises(safety.NotAuthorized):
        run(permit)


def test_outcomes_are_the_known_ones(s):
    a = ask(s)
    a.outcome = "maybe"
    with pytest.raises(Exception, match="ck_physical_approvals_outcome"):
        s.commit()
    assert Outcome.VOID not in approvals.LIVE


@pytest.mark.parametrize("damage", [lambda s, t: s.delete(t), lambda s, t: setattr(t, "state", "failed"), lambda s, t: setattr(t, "created_at", t.created_at - timedelta(hours=1))])
def test_untested_firmware_is_refused(s, damage):
    damage(s, s.scalar(select(Artifact).where(Artifact.type == "TestReport")))
    s.commit()
    with pytest.raises(Refused, match="test"):
        ask(s)


def test_an_archived_project_is_refused(s):
    s.get(Project, "p").status = "ARCHIVED"
    s.commit()
    with pytest.raises(Refused, match="archived"):
        ask(s)


def test_stop_takes_back_an_approval(s):
    a = approved(s)
    assert approvals.void_all(s, "You said stop") == 1 and a.outcome == "void"
    with pytest.raises(Refused, match="void"):
        approvals.consume(s, a, BOARD, IMAGES, COMMAND)


# --- every no leaves a trace ---

def trail(s):
    return [(e.action.removeprefix("hardware."), e.outcome) for e in s.query(AuditLog).order_by(AuditLog.id)]


def test_a_replaced_and_an_expired_request_are_on_record(s):
    old = approved(s)
    middle = ask(s)
    middle.expires_at = now() - timedelta(seconds=1)
    s.commit()
    ask(s)
    log = [e.detail for e in s.query(AuditLog).filter_by(action="hardware.void", outcome="refused").order_by(AuditLog.id)]
    assert len(log) == 2 and old.id in log[0] and "Replaced by a newer request" in log[0] and middle.id in log[1] and "expired" in log[1]


def test_every_refused_decision_and_use_is_on_record(s):
    a = ask(s)
    for act in (lambda: approve(s, a, []), lambda: approve(s, a, name="my secret typing"), lambda: approvals.consume(s, a, BOARD, IMAGES, COMMAND)):
        with pytest.raises(Refused):
            act()
    a.expires_at = now() - timedelta(seconds=1)
    s.commit()
    for act in (lambda: approve(s, a), lambda: approvals.reject(s, a), lambda: approvals.consume(s, a, BOARD, IMAGES, COMMAND)):
        with pytest.raises(Refused, match="expired"):
            act()
    approvals.void(s, a, "The board is gone")
    assert trail(s) == [("request", "ok"), ("approve", "refused"), ("approve", "refused"), ("start", "refused"), ("approve", "refused"), ("reject", "refused"), ("start", "refused"), ("void", "refused")]
    assert not any("my secret typing" in e.detail for e in s.query(AuditLog))


def test_a_refused_request_is_on_record(s):
    s.query(Decision).delete()
    s.commit()
    with pytest.raises(Refused):
        ask(s)
    assert trail(s) == [("request", "refused")]


def test_a_machine_without_its_own_checklist_is_never_loaded(s):
    """The checklist is about a pump. Ticking it says nothing about a belt, a servo and a stop button."""
    made = s.scalar(select(Artifact).where(Artifact.type == "FirmwarePackage"))
    made.content = {**firmware(), "family": "microfactory"}
    s.commit()
    with pytest.raises(Refused, match="no safety checklist"):
        ask(s)
