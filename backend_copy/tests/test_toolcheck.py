"""Self-tests of the tools: the bookkeeping with stand-ins, and every test for real when its tool is here."""
import json
import threading
from datetime import datetime

import httpx
import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from sqlalchemy import text

from dagsmith import capabilities, db, knowledge, toolcheck
from dagsmith.base import AgentError
from dagsmith.safety import NotAuthorized, ToolResult

TOOLS = {t.id: t for t in capabilities.TOOLS}


def found(status="available", id="git", **more):
    return capabilities.Capability(**TOOLS[id].model_dump(include={"id", "name", "area", "purpose"}), status=status, path="x", version="1.2" if status == "available" else "", **more)


@pytest.fixture
def git(monkeypatch):
    """Git is there, and its test passes without running anything."""
    monkeypatch.setattr(capabilities, "check", lambda t: found(id=t.id))
    monkeypatch.setitem(toolcheck.TESTS, "git", lambda exe, folder: "It worked")


def test_every_test_is_described_and_the_others_say_so():
    assert {t.id for t in capabilities.TOOLS if t.test} == set(toolcheck.TESTS)


def test_a_check_is_kept_and_the_newest_is_shown(client, git, monkeypatch):
    assert client.get("/api/tool-checks").json() == []
    first = client.post("/api/tools/git/check").json()
    assert first | {"at": ""} == {"tool": "git", "at": "", "ok": True, "version": "1.2", "what": TOOLS["git"].test, "detail": "It worked"}
    assert first["at"].endswith("Z") and "+" not in first["at"] and datetime.fromisoformat(first["at"])

    def fails(exe, folder):
        raise AgentError("It broke. api_key=abcdefgh12345 " + "x" * 5000)
    monkeypatch.setitem(toolcheck.TESTS, "git", fails)
    second = client.post("/api/tools/git/check").json()
    assert not second["ok"] and second["detail"].startswith("It broke. [redacted]") and len(second["detail"]) == 1000
    assert client.get("/api/tool-checks").json() == [second]
    assert [(e["action"], e["outcome"]) for e in client.get("/api/events").json()][:2] == [("tool.check", "failed"), ("tool.check", "ok")]


def test_unknown_missing_and_untested_tools_are_refused(client, git, monkeypatch):
    assert client.post("/api/tools/hammer/check").status_code == 404
    assert "no self-test" in client.post("/api/tools/ros2/check").json()["detail"]
    monkeypatch.setattr(capabilities, "check", lambda t: found("missing", t.id, help="get it"))
    r = client.post("/api/tools/git/check")
    assert r.status_code == 409 and "not installed. get it" in r.json()["detail"] and client.get("/api/tool-checks").json() == []
    assert not toolcheck._running


def test_a_tool_that_does_not_start_is_a_failed_check(client, git, monkeypatch):
    monkeypatch.setattr(capabilities, "check", lambda t: found("error", t.id, help="bad install"))
    made = client.post("/api/tools/git/check").json()
    assert not made["ok"] and made["detail"] == "bad install" and "not run" in made["what"]


def test_the_same_tool_is_never_tested_twice_at_once(client, git, monkeypatch):
    started, go = threading.Event(), threading.Event()

    def slow(exe, folder):
        started.set()
        assert go.wait(20)
        return "done"
    monkeypatch.setitem(toolcheck.TESTS, "git", slow)
    answers = []
    one = threading.Thread(target=lambda: answers.append(client.post("/api/tools/git/check")))
    one.start()
    assert started.wait(20)
    second = client.post("/api/tools/git/check")
    go.set()
    one.join(20)
    assert second.status_code == 409 and "right now" in second.json()["detail"] and answers[0].json()["ok"] and not toolcheck._running


@pytest.mark.parametrize("id,output", [
    ("git", ""), ("node", "5051"), ("docker", "server  on "), ("zig", "sum=41"),
    ("arduino-cli", '{"platforms": [], "warnings": ["index missing"]}'), ("arduino-cli", "[]"), ("ngspice", "v_tau = 2.0"), ("ngspice", ""), ("calculix", "Job finished"), ("freecad", "VOLUME=5999 VALID=True"),
    ("freecad", "VOLUME=6000 VALID=False"), ("kicad", "")])
def test_a_wrong_answer_is_never_a_pass(monkeypatch, id, output):
    monkeypatch.setattr(toolcheck, "run_tool", lambda *a, **k: ToolResult(exit_code=0, output=output))
    made = toolcheck.check(TOOLS[id], found(id=id))
    assert not made.ok and made.detail


@pytest.mark.parametrize("body,ok", [(None, False), ("no json", False), ('{"name": "espressif32", "version": "1.0.0"}', False), ('{"name": "%s", "version": "%s"}' % tuple(toolcheck.PLATFORM.split("@")), True)])
def test_only_the_platform_that_builds_use_counts(monkeypatch, tmp_path, body, ok):
    folder = tmp_path / ".platformio/platforms/espressif32"
    folder.mkdir(parents=True)
    if body:
        (folder / "platform.json").write_text(body)
    monkeypatch.setattr(toolcheck.Path, "home", lambda: tmp_path)
    monkeypatch.setattr(toolcheck, "run_tool", lambda *a, **k: pytest.fail("a program was started"))
    assert toolcheck.check(TOOLS["platformio"], found(id="platformio")).ok is ok


@pytest.mark.parametrize("id", sorted(set(toolcheck.TESTS) - {"ollama", "platformio"}))
@pytest.mark.parametrize("answer", [ToolResult(exit_code=1, output="crashed"), ToolResult(exit_code=0, output="", timed_out=True), OSError("cannot start"), NotAuthorized("refused")])
def test_a_tool_that_fails_is_never_a_pass(monkeypatch, id, answer):
    def run(*a, **k):
        if isinstance(answer, Exception):
            raise answer
        return answer
    monkeypatch.setattr(toolcheck, "run_tool", run)
    made = toolcheck.check(TOOLS[id], found(id=id))
    assert not made.ok and made.detail


def test_kicad_must_notice_the_wrong_schematic(monkeypatch):
    monkeypatch.setattr(toolcheck.eda, "rule_check", lambda *a: [])
    assert "not noticed" in toolcheck.check(TOOLS["kicad"], found(id="kicad")).detail
    monkeypatch.setattr(toolcheck.eda, "rule_check", lambda *a: [{"severity": "error", "text": "odd"}])
    assert "was refused: odd" in toolcheck.check(TOOLS["kicad"], found(id="kicad")).detail


def test_ollama_is_only_asked_never_started(monkeypatch):
    monkeypatch.setattr(toolcheck, "run_tool", lambda *a, **k: pytest.fail("a program was started"))
    asked = []

    def get(url, **k):
        asked.append(url)
        return httpx.Response(200, json={"version": "9.9"} if url.endswith("version") else {"models": [{"name": "small:1b"}]}, request=httpx.Request("GET", url))
    monkeypatch.setattr(toolcheck.httpx, "get", get)
    made = toolcheck.check(TOOLS["ollama"], found(id="ollama"))
    assert made.ok and "version 9.9, 1 models: small:1b" in made.detail and [u.rsplit("/", 1)[1] for u in asked] == ["version", "tags"]

    def down(url, **k):
        raise httpx.ConnectError("refused")
    monkeypatch.setattr(toolcheck.httpx, "get", down)
    assert "did not answer" in toolcheck.check(TOOLS["ollama"], found(id="ollama")).detail


def test_a_tool_without_a_version_is_not_ready(monkeypatch):
    monkeypatch.setattr(capabilities, "_find", lambda t: "x")
    monkeypatch.setattr(capabilities, "run_tool", lambda *a, **k: ToolResult(exit_code=0, output="hello"))
    made = capabilities.check(TOOLS["git"])
    assert made.status == "error" and "could not read a version" in made.help
    monkeypatch.setattr(capabilities, "run_tool", lambda *a, **k: ToolResult(exit_code=0, output="ngspice-45.2 : Circuit level simulation program"))
    assert capabilities.check(TOOLS["ngspice"]).version == "45.2"


# --- the table ---

@pytest.mark.parametrize("start", [None, "0004"])
def test_the_new_table_from_empty_and_from_the_version_before(tmp_path, start):
    engine = db.make_engine(f"sqlite:///{(tmp_path / 'old.db').as_posix()}")
    if start:
        cfg = Config()
        cfg.set_main_option("script_location", str(capabilities.Path(db.__file__).parent / "migrations").replace("%", "%%"))
        with engine.begin() as c:
            cfg.attributes["connection"] = c
            command.upgrade(cfg, start)
        with engine.begin() as c:
            c.execute(text("INSERT INTO projects (id, slug, name, description, status, disciplines, created_at, updated_at) VALUES ('p', 's', 'Mine', 'd', 'IDEA', '[]', '2026-01-01', '2026-01-01')"))
            c.execute(text("INSERT INTO audit_logs (at, project_id, action, safety_class, outcome, detail) VALUES ('2026-01-01', 'p', 'a', 'READ_ONLY', 'ok', 'kept')"))
            assert not c.dialect.has_table(c, "tool_checks")
    db.migrate(engine)
    with engine.connect() as c:
        assert compare_metadata(MigrationContext.configure(c, opts={"include_name": knowledge.include_name}), db.Base.metadata) == []
        assert c.execute(text("SELECT count(*) FROM tool_checks")).scalar() == 0 and c.execute(text("SELECT version_num FROM alembic_version")).scalar() >= "0005"
        if start:
            assert c.execute(text("SELECT name FROM projects")).scalar() == "Mine" and c.execute(text("SELECT detail FROM audit_logs")).scalar() == "kept"
    engine.dispose()


# --- for real ---

@pytest.mark.live
@pytest.mark.parametrize("id", sorted(toolcheck.TESTS))
def test_the_real_tool(client, id):
    r = client.post(f"/api/tools/{id}/check")
    if r.status_code == 409 and "not installed" in r.json()["detail"]:
        pytest.skip(f"{id} is not installed")
    made = r.json()
    if id in ("docker", "ollama") and "did not answer" in made["detail"]:
        pytest.skip(f"the {id} server is not running")
    assert made["ok"], json.dumps(made)


@pytest.mark.live
def test_a_first_start_of_arduino_cannot_download(monkeypatch, tmp_path):
    here = capabilities.check(TOOLS["arduino-cli"])
    if here.status != "available":
        pytest.skip("Arduino CLI is not installed")
    real = toolcheck.run_tool
    monkeypatch.setattr(toolcheck, "run_tool", lambda *a, env, **k: real(*a, env=env | {"ARDUINO_DIRECTORIES_DATA": str(tmp_path / "a"), "ARDUINO_DIRECTORIES_DOWNLOADS": str(tmp_path / "d")}, **k))
    made = toolcheck.check(TOOLS["arduino-cli"], here)
    assert not made.ok and "first-time setup" in made.detail and sum(f.stat().st_size for f in tmp_path.rglob("*") if f.is_file()) < 10_000
