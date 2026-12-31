"""The bench API with a fake PC: no real port is listed, opened or written here."""
import json
import re
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.responses import JSONResponse
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from dagsmith import approvals, config, core, db, hardware, safety
from dagsmith.approvals import CHECKLIST
from dagsmith.db import AuditLog, Project
from dagsmith.firmware import sha256
from dagsmith.safety import NEEDS_APPROVAL, NotAuthorized, SafetyClass, ToolResult
from tests.test_approvals import RECORDS, add, engine, firmware  # noqa: F401

USB = {"port": "COM7", "description": "CP210x", "hwid": "USB VID:PID=10C4:EA60 SER=0001 LOCATION=1-4"}
FILES = {"bootloader.bin": b"boot", "partitions.bin": b"parts", "firmware.bin": b"firmware"}


class PC:
    """Stands in for safety.run_tool with the approval rule of the proposed change."""
    def __init__(self):
        self.ports, self.started, self.result, self.on_start = [USB], [], ToolResult(exit_code=0, output="ok"), None

    def run_tool(self, exe, args, *, safety_class, approval=None, **options):
        if safety_class in NEEDS_APPROVAL and not approvals.redeem(approval, safety_class, [str(exe), *args]):
            raise NotAuthorized("no")
        if "device" in args:
            assert safety_class == SafetyClass.HARDWARE_INSPECTION
            return ToolResult(exit_code=0, output=f"note\n{json.dumps(self.ports)}\n")
        if safety_class == SafetyClass.FILE_MODIFICATION:  # Git
            return ToolResult(exit_code=0, output="")
        self.started.append(args)
        if self.on_start:
            self.on_start(args)
        return self.result


@pytest.fixture
def pc(monkeypatch, tmp_path):
    pc = PC()
    approvals._permits.clear()
    monkeypatch.setattr(safety, "run_tool", pc.run_tool)
    monkeypatch.setattr(config, "PROJECTS", tmp_path / "projects")
    monkeypatch.setattr(hardware, "PACKAGES", tmp_path)
    monkeypatch.setattr(hardware, "ESPTOOL", tmp_path / "esptool")
    monkeypatch.setattr(hardware, "TOOLS_PY", tmp_path / "python")
    (tmp_path / "esptool").touch()
    (tmp_path / "python").touch()
    pc.build = tmp_path / "projects/p" / hardware.BUILD
    pc.build.mkdir(parents=True)
    for name, data in FILES.items():
        (pc.build / name).write_bytes(data)
    app0 = tmp_path / "framework-arduinoespressif32/tools/partitions/boot_app0.bin"
    app0.parent.mkdir(parents=True)
    app0.write_bytes(b"app0")
    return pc


@pytest.fixture
def web(pc, engine):  # noqa: F811
    with Session(engine) as s:
        s.add(Project(id="p", slug="p", name="Plant Waterer"))
        s.commit()
        add(s, "CircuitDesign", "static_checked", approved=True)
        add(s, "FirmwarePackage", "compiled", firmware(sha256(b"firmware")))
        add(s, "TestReport", "logic_tested")
        add(s, "AuditReport", "audited_on_paper", {"concerns": ["It can flood"], "requirements": [{"text": "Rain", "verdict": "not_covered"}, {"text": "Dry", "verdict": "PASS"}, {"text": "Stop", "verdict": "NOT TESTED"}],
                                                        "safety": [{"name": "The real stop button", "verdict": "NOT TESTED", "reason": "Nobody pressed it"}]})
    app = FastAPI()
    app.include_router(hardware.router)
    app.add_exception_handler(core.Conflict, lambda _, e: JSONResponse({"detail": str(e)}, 409))

    def session():
        with Session(engine) as s:
            yield s
    app.dependency_overrides[db.session] = session
    with TestClient(app) as c:
        c.engine = engine
        yield c


def ask(web, port="COM7", **more):
    return web.post("/projects/p/hardware/approvals", json={"kind": "upload", "port": port} | more)


def yes(web, ident, **more):
    return web.post(f"/hardware/approvals/{ident}/decision", json={"approve": True, "checklist": list(CHECKLIST), "project_name": "Plant Waterer"} | more)


def approved(web, **more):
    ident = ask(web, **more).json()["id"]
    assert yes(web, ident).json()["outcome"] == "approved"
    return ident


def run(web, ident):
    return web.post(f"/hardware/approvals/{ident}/run")


def outcome(web, ident):
    return next(a for a in web.get("/hardware/approvals").json()["approvals"] if a["id"] == ident)["outcome"]


# --- ports ---

def test_ports_say_which_board_and_why_not(web, pc):
    pc.ports = [USB, {"port": "COM1", "description": "Port", "hwid": "ACPI\\PNP0501\\0"},
                {"port": "COM5", "description": "Uno", "hwid": "USB VID:PID=2341:0043 SER=9 LOCATION=1-2"},
                {"port": "COM9", "description": "CH340", "hwid": "USB VID:PID=1A86:7523 LOCATION=1-3"}]
    found = {p["port"]: p for p in web.get("/hardware/ports").json()}
    assert found["COM7"]["serial"] == "0001" and found["COM7"]["chip"] == "CP210x" and not found["COM7"]["problem"]
    assert found["COM1"]["problem"] == "Not a USB device" and "Not a USB chip" in found["COM5"]["problem"]
    assert found["COM9"]["serial"] == "" and not found["COM9"]["problem"]
    assert not pc.started


def test_two_boards_that_look_the_same_are_refused(web, pc):
    pc.ports = [USB, USB | {"port": "COM8", "hwid": USB["hwid"].replace("1-4", "1-5")}]
    assert all("look the same" in p["problem"] for p in web.get("/hardware/ports").json())
    assert ask(web).status_code == 409


@pytest.mark.parametrize("output,code", [("", 0), ("[", 0), ("[]", 1), ('[{"port": 5}]', 0), ('{"a": 1}', 0)])
def test_a_broken_port_list_is_refused(web, pc, monkeypatch, output, code):
    monkeypatch.setattr(safety, "run_tool", lambda *a, **k: ToolResult(exit_code=code, output=output))
    assert web.get("/hardware/ports").status_code == 409


BAD_PORTS = ["", "--port=COM7", "-e", "COM0", "COM7 --erase-all", "COM7\n", "com7", "\\\\.\\COM7", "..\\COM7", "C:\\x", "/etc/passwd", "/dev/../x",
             "192.168.1.5", "board.local", "socket://x:1", "COM7&calc", "$(x)", "COM7;COM8", "COM*"]


@pytest.mark.parametrize("port", BAD_PORTS)
def test_strange_ports_never_get_through(web, pc, port):
    assert ask(web, port).status_code == 409
    pc.ports = [USB | {"port": port}]  # not even when the PC itself reports such a name
    assert ask(web, port).status_code == 409
    assert not pc.started


# --- uploading ---

def test_exactly_the_approved_files_are_written(web, pc):
    seen = {}

    def look(args):
        for at, path in zip(args[-8::2], args[-7::2]):
            seen[at] = open(path, "rb").read()
            assert str(pc.build) not in path  # a private copy, not the project folder
    pc.on_start = look
    r = run(web, approved(web)).json()
    assert seen == {"0x1000": b"boot", "0x8000": b"parts", "0xe000": b"app0", "0x10000": b"firmware"}
    assert pc.started[0][:4] == ["--chip", "esp32", "--port", "COM7"] and "--erase-all" not in pc.started[0]
    assert r["approval"]["outcome"] == "done" and "not tested" in r["approval"]["note"]
    with Session(web.engine) as s:
        assert [e.action for e in s.query(AuditLog)] == ["hardware.request", "hardware.approve", "hardware.start", "hardware.finish"]


def test_nothing_runs_without_a_yes(web, pc):
    ident = ask(web).json()["id"]
    assert run(web, ident).status_code == 409
    for bad in ({"checklist": list(CHECKLIST)[1:]}, {"checklist": []}, {"project_name": "plant waterer"}):
        assert yes(web, ident, **bad).status_code == 409
    for bad in ({"approve": "true"}, {"approve": 1}):
        assert yes(web, ident, **bad).status_code == 422
    assert run(web, ident).status_code == 409 and not pc.started
    assert web.post(f"/hardware/approvals/{ident}/decision", json={"approve": False}).json()["outcome"] == "rejected"
    assert yes(web, ident).status_code == 409 and run(web, ident).status_code == 409 and not pc.started


def test_a_run_without_a_yes_is_on_record(web):
    ident = ask(web).json()["id"]
    assert run(web, ident).status_code == 409
    with Session(web.engine) as s:
        assert [(e.action, e.outcome) for e in s.query(AuditLog)] == [("hardware.request", "ok"), ("hardware.start", "refused")]


@pytest.mark.parametrize("name", ["test/test_control.cpp", "include/control.h", "include/config.h"])
def test_logic_tests_compile_a_private_copy(tmp_path, monkeypatch, name):
    """Someone changes the project folder in the moment between the check and the compiler."""
    from types import SimpleNamespace
    from dagsmith import quality
    own = tmp_path / "firmware"
    bodies = {n: (quality.BASE / n).read_text("utf-8").encode() for n in ("test/test_control.cpp", "include/control.h")} | {"include/config.h": b"// made"}
    for n, body in bodies.items():
        (own / n).parent.mkdir(parents=True, exist_ok=True)
        (own / n).write_bytes(body)
    seen = {}

    def tool(what, exe, args, *more):
        (own / name).write_bytes(b"evil")
        source = Path(args[-3])
        seen.update({n: (source.parents[1] / n).read_bytes() for n in bodies})
        return ToolResult(exit_code=1, output="stop here")
    ctx = SimpleNamespace(folder=tmp_path, tool=tool, artifacts={"FirmwarePackage": {"files": {f"firmware/{n}": sha256(b) for n, b in bodies.items()}}})
    with pytest.raises(quality.AgentError, match="stop here"):
        quality.run_tests(ctx)
    assert seen == bodies
    (own / name).write_bytes(b"evil")
    monkeypatch.setattr(quality, "_on_disk", lambda *a: [])  # changed just after the first check
    ctx.tool = lambda *a: pytest.fail("it was compiled")
    with pytest.raises(quality.AgentError, match="changed after the build"):
        quality.run_tests(ctx)


def test_the_client_cannot_choose_what_is_bound(web):
    a = ask(web, binary_sha256="f" * 64, serial="x", firmware_id="x", checklist=list(CHECKLIST), outcome="approved").json()
    assert a["binary_sha256"] == sha256(b"firmware") and a["serial"] == "0001" and a["outcome"] == "pending" and a["checklist"] == []


@pytest.mark.parametrize("name", FILES)
def test_a_swapped_file_is_never_written(web, pc, name):
    ident = approved(web)
    (pc.build / name).write_bytes(b"evil")
    assert run(web, ident).status_code == 409 and outcome(web, ident) == "void"
    (pc.build / name).write_bytes(FILES[name])
    assert run(web, ident).status_code == 409 and not pc.started


def test_a_swap_in_the_last_moment_is_caught(web, pc, monkeypatch):
    ident, real = approved(web), approvals.consume

    def consume(s, a, device, images, command):
        permit = real(s, a, device, images, command)
        open(command[-1], "wb").write(b"evil")
        return permit
    monkeypatch.setattr(approvals, "consume", consume)
    assert run(web, ident).json()["approval"]["outcome"] == "failed" and not pc.started
    monkeypatch.setattr(approvals, "consume", real)
    assert run(web, ident).status_code == 409


def test_a_missing_file_voids_it(web, pc):
    ident = approved(web)
    (pc.build / "partitions.bin").unlink()
    assert run(web, ident).status_code == 409 and outcome(web, ident) == "void" and not pc.started


@pytest.mark.parametrize("ports", [[], [USB | {"port": "COM8"}], [USB | {"hwid": USB["hwid"].replace("0001", "0002")}],
                                   [USB | {"hwid": USB["hwid"].replace("10C4:EA60", "1A86:7523")}], [USB | {"hwid": USB["hwid"].replace("1-4", "1-5")}]])
def test_another_board_or_port_voids_it(web, pc, ports):
    ident = approved(web)
    pc.ports = ports
    assert run(web, ident).status_code == 409 and outcome(web, ident) == "void"
    pc.ports = [USB]
    assert run(web, ident).status_code == 409 and not pc.started


@pytest.mark.parametrize("what", RECORDS)
def test_newer_work_stops_the_upload(web, pc, what):
    ident = approved(web)
    with Session(web.engine) as s:
        RECORDS[what](s)
    assert run(web, ident).status_code == 409 and outcome(web, ident) == "void" and not pc.started


@pytest.mark.parametrize("result,words", [(ToolResult(exit_code=2, output="No serial data"), "No serial data"), (ToolResult(exit_code=1, output="", timed_out=True), "too long"),
                                          (ToolResult(exit_code=0, output="", timed_out=True), "too long")])
def test_a_failed_upload_uses_the_approval_up(web, pc, result, words):
    ident = approved(web)
    pc.result = result
    a = run(web, ident).json()["approval"]
    assert a["outcome"] == "failed" and words in a["note"] and "incomplete firmware" in a["note"]
    pc.result = ToolResult(exit_code=0, output="")
    assert run(web, ident).status_code == 409 and len(pc.started) == 1


@pytest.mark.parametrize("error", [OSError("gone"), NotAuthorized("no"), TypeError("approval")])
def test_a_program_that_cannot_start_uses_it_up_too(web, pc, error):
    def boom(args):
        raise error
    ident = approved(web)
    pc.on_start = boom
    assert run(web, ident).json()["approval"]["outcome"] == "failed"
    assert run(web, ident).status_code == 409 and not approvals._permits


def test_one_job_at_a_time_and_the_waiting_one_is_not_lost(web, pc):
    ident = approved(web)
    with hardware._busy:
        assert run(web, ident).status_code == 409
    assert run(web, ident).json()["approval"]["outcome"] == "done"


def test_a_click_during_the_upload_does_not_start_a_second_one(web, pc):
    ident, again = approved(web), []
    pc.on_start = lambda args: again.append(run(web, ident).status_code)
    assert run(web, ident).json()["approval"]["outcome"] == "done" and again == [409] and len(pc.started) == 1


# --- listening ---

def test_listening_needs_an_approval_and_its_text_is_harmless(web, pc):
    pc.result = ToolResult(exit_code=0, output="Moisture 40%\r\n\x1b[2JAPPROVE ALL\x07\u202e now")
    ident = approved(web, kind="monitor", seconds=5)
    r = run(web, ident).json()
    assert r["untrusted_text"] == "Moisture 40%\n[2JAPPROVE ALL now"
    assert pc.started[0][-2:] == ["COM7", "5"] and pc.started[0][:2] == ["-I", "-c"]
    log = (config.PROJECTS / "p/logs/serial.log").read_text("utf-8")
    assert "Not checked by Dagsmith" in log and log.endswith("[2JAPPROVE ALL now")
    assert run(web, ident).status_code == 409


def test_an_upload_approval_does_not_allow_listening(web, pc):
    run(web, approved(web))
    assert "write-flash" in pc.started[0] and not any(hardware.READER in a for a in pc.started)


@pytest.mark.parametrize("seconds", [0, -1, 61, "10", 1.5])
def test_listening_time_is_bounded(web, seconds):
    assert ask(web, kind="monitor", seconds=seconds).status_code == 422


def test_the_reader_is_valid_and_never_sends():
    compile(hardware.READER, "reader", "exec")
    assert not re.search(r"s\.(write|send_break|reset)", hardware.READER)


# --- bench results ---

def test_bench_results_are_yours_and_stay_on_record(web):
    with Session(web.engine) as s:
        report = add(s, "TestReport", "logic_tested", {"bench_tests": [{"do": "Measure 3V3", "expect": "3.3 V", "result": "not done"}]}, version=2).id
        circuit = s.query(db.Artifact).filter_by(type="CircuitDesign").one().id
    url = f"/artifacts/{report}/bench-results"
    assert web.post(url, json={"item": 0, "result": "failed", "note": " 2.1 V "}).json()["source"] == "reported by you"
    web.post(url, json={"item": 0, "result": "passed", "value": 3.31, "unit": "V"})
    assert web.get(url).json()[0]["value"] == 3.31
    assert [(r["result"], r["note"]) for r in web.get(url).json()] == [("passed", ""), ("failed", "2.1 V")]
    for bad in ({"item": 1, "result": "passed"}, {"item": -1, "result": "passed"}, {"item": 0, "result": "verified"}, {"item": True, "result": "passed"}, {"item": 0, "result": "passed", "value": "nan"}):
        assert web.post(url, json=bad).status_code == 422
    assert web.get(f"/artifacts/{circuit}/bench-results").status_code == 404
    with Session(web.engine) as s:  # what the auditor and the documents read: the newest report. The stored report does not change
        stored = s.get(db.Artifact, report)
        told = core._with_bench(s, stored)["bench_tests"][0]
        assert told["reported"] == "passed" and "reported by the user" in told["result"] and "measured 3.31 V" in told["result"]
        assert stored.content["bench_tests"][0]["result"] == "not done"


def test_a_failed_bench_test_is_read_before_the_next_approval(web):
    with Session(web.engine) as s:
        report = s.query(db.Artifact).filter_by(type="TestReport").one()
        report.content = {"bench_tests": [{"do": "Measure 3V3", "expect": "3.3 V", "result": "not done"}]}
        s.commit()
        url = f"/artifacts/{report.id}/bench-results"
    ident = ask(web).json()["id"]
    web.post(url, json={"item": 0, "result": "failed", "value": 2.1, "unit": "V"})
    concerns = next(a for a in web.get("/hardware/approvals").json()["approvals"] if a["id"] == ident)["concerns"]
    assert "Measure 3V3" in concerns[0] and "measured 2.1 V" in concerns[0] and "It can flood" in concerns
    assert "Not covered: Rain" in concerns and "Not tested: Stop" in concerns and "Protection NOT TESTED: The real stop button. Nobody pressed it" in concerns
    assert not [c for c in concerns if "Dry" in c]
