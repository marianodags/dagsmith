import json
import shutil
import sqlite3
import subprocess
from contextlib import closing
from pathlib import Path

import pytest
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import inspect, text
from sqlalchemy.exc import IntegrityError

from dagsmith import capabilities, config, db, knowledge, projects
from dagsmith.safety import SafetyClass, audit


def test_migrations_match_models_and_run_twice(client):
    db.migrate()
    with db.engine.connect() as c:
        assert compare_metadata(MigrationContext.configure(c, opts={"include_name": knowledge.include_name}), db.Base.metadata) == []
        assert "projects" in inspect(c).get_table_names()


def test_an_update_that_fails_changes_nothing_and_keeps_a_copy(client, monkeypatch):
    with db.engine.begin() as c:
        c.execute(text("INSERT INTO settings (key, value) VALUES ('mine', 'kept')"))
        c.execute(text("UPDATE alembic_version SET version_num = '0010'"))
    before = set((config.HOME / "backups").glob("before-update-*.db"))

    def half_way(cfg, _):
        cfg.attributes["connection"].exec_driver_sql("CREATE TABLE half (x)")
        raise RuntimeError("step failed")
    monkeypatch.setattr(db.command, "upgrade", half_way)
    with pytest.raises(RuntimeError, match="step failed"):
        db.migrate()
    with db.engine.connect() as c:
        assert "half" not in inspect(c).get_table_names() and c.execute(text("PRAGMA foreign_keys")).scalar() == 1
        assert c.execute(text("SELECT version_num FROM alembic_version")).scalar() == "0010"
    copy, = set((config.HOME / "backups").glob("before-update-*.db")) - before
    with closing(sqlite3.connect(copy)) as c:
        assert c.execute("SELECT value FROM settings WHERE key = 'mine'").fetchone() == ("kept",)


def test_database_enforces_status_and_foreign_keys(dbs):
    with pytest.raises(IntegrityError):
        dbs.execute(text("INSERT INTO model_configurations (role, provider_id, model, timeout_s, max_retries) VALUES ('x','nope','m',5,0)"))
    dbs.rollback()
    with pytest.raises(IntegrityError):
        dbs.add(db.Project(slug="a", name="a", status="FLYING"))
        dbs.flush()


def test_token_and_host_are_checked(client):
    assert client.get("/api/health", headers={"Authorization": ""}).json() == {"status": "ok"}
    assert client.get("/api/projects", headers={"Authorization": "Bearer wrong"}).status_code == 401
    assert client.get("/api/projects", headers={"Host": "evil.example"}).status_code == 400


def test_project_lifecycle(client):
    p = client.post("/api/projects", json={"name": "  Robot ../ Arm é ", "description": "Follow my hand", "disciplines": ["Robotics"]}).json()
    folder = Path(p["folder"])
    assert p["name"] == "Robot ../ Arm é" and p["status"] == "IDEA" and p["created_at"].endswith("Z")
    assert folder.parent == config.PROJECTS and (folder / "firmware").is_dir()
    assert client.get(f"/api/projects/{p['id']}").json() == p

    changed = client.patch(f"/api/projects/{p['id']}", json={"status": "PLANNING"}).json()
    assert changed["status"] == "PLANNING" and changed["description"] == "Follow my hand"
    assert json.loads((folder / "project.json").read_text("utf-8"))["status"] == "PLANNING"
    if shutil.which("git"):
        log = subprocess.run(["git", "log", "--oneline"], cwd=folder, capture_output=True, text=True).stdout
        assert len(log.splitlines()) == 2

    client.patch(f"/api/projects/{p['id']}", json={"status": "ARCHIVED"})
    assert client.get("/api/projects").json() == []
    assert len(client.get("/api/projects?archived=true").json()) == 1 and folder.is_dir()
    assert [e["action"] for e in client.get(f"/api/events?project_id={p['id']}").json()] == ["project.update", "project.update", "project.create"]


@pytest.mark.parametrize("name", ["CON", "...", "機械", "../../etc"])
def test_odd_names_stay_inside_the_projects_folder(client, name):
    folder = Path(client.post("/api/projects", json={"name": name}).json()["folder"])
    assert folder.is_dir() and folder.resolve().parent == config.PROJECTS.resolve()


def test_bad_project_input_is_refused(client):
    assert client.post("/api/projects", json={"name": "  "}).status_code == 422
    assert client.get("/api/projects/none").status_code == 404
    p = client.post("/api/projects", json={"name": "x"}).json()
    assert client.patch(f"/api/projects/{p['id']}", json={"status": "FLYING"}).status_code == 422


def test_failed_create_leaves_nothing_behind(client, dbs, monkeypatch):
    before = set(config.PROJECTS.iterdir()) if config.PROJECTS.exists() else set()
    monkeypatch.setattr(projects, "save", lambda *a: (_ for _ in ()).throw(OSError("disk full")))
    with pytest.raises(OSError):
        projects.create(dbs, "x", "", [])
    assert set(config.PROJECTS.iterdir()) == before and dbs.query(db.Project).count() == 0


def test_missing_folder_is_reported_not_recreated(client):
    p = client.post("/api/projects", json={"name": "gone"}).json()
    Path(p["folder"]).rename(p["folder"] + "-moved")
    assert client.patch(f"/api/projects/{p['id']}", json={"status": "PLANNING"}).status_code == 409
    assert client.get(f"/api/projects/{p['id']}").json()["status"] == "IDEA"


def test_settings_round_trip(client):
    assert client.get("/api/settings").json() == {"operator_name": ""}
    client.put("/api/settings", json={"operator_name": "Sam"})
    assert client.get("/api/settings").json() == {"operator_name": "Sam"}


def test_missing_and_broken_tools_are_never_called_available(monkeypatch):
    tool = capabilities.Tool(id="x", name="X", area="a", purpose="p", install="get x", exe="no-such-program-xyz")
    found = capabilities.check(tool)
    assert (found.status, found.help) == ("missing", "get x")
    monkeypatch.setattr(capabilities, "_find", lambda t: shutil.which("python"))
    broken = capabilities.check(tool.model_copy(update={"version_args": ["-c", "raise SystemExit('bad install')"]}))
    assert broken.status == "error" and "bad install" in broken.help


@pytest.mark.live
def test_real_capability_scan(client):
    caps = {c["id"]: c for c in client.get("/api/capabilities").json()}
    assert len(caps) == len(capabilities.TOOLS)
    if shutil.which("git"):
        assert caps["git"]["status"] == "available" and caps["git"]["version"]


def test_the_browser_never_keeps_old_screens(tmp_path):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from dagsmith.main import Frontend
    (tmp_path / "index.html").write_text("new")
    page = FastAPI()
    page.mount("/", Frontend(directory=tmp_path, html=True))
    assert TestClient(page).get("/").headers["cache-control"] == "no-cache"


@pytest.mark.parametrize("settings", ['[core]\n\tfsmonitor = "echo x > ran.txt; false"\n', '[core] fsmonitor = x\n', '[filter "x"]\n\tclean = x\n', '[include]\n\tpath = x\n', '[Core]\n\tWorktree = /x\n'])
def test_git_settings_in_a_project_never_run_a_program(client, monkeypatch, settings):
    folder = Path(client.post("/api/projects", json={"name": "Odd"}).json()["folder"])
    with (folder / ".git/config").open("a") as f:
        f.write(settings)
    monkeypatch.setattr(projects, "run_tool", lambda *a, **k: pytest.fail("git was started"))
    assert "unusual Git setting" in projects.save(db.Project(slug=folder.name, id="x", name="Odd", description="", status="IDEA", disciplines=[]), "m")


def test_a_normal_remote_is_fine(client):
    folder = Path(client.post("/api/projects", json={"name": "Plain"}).json()["folder"])
    with (folder / ".git/config").open("a") as f:
        f.write('[remote "origin"]\n\turl = https://example.com/x.git\n[branch "main"]\n\tremote = origin\n')
    assert projects._odd_setting(folder) == ""


def test_only_text_files_of_the_project_can_be_read(client, tmp_path):
    p = client.post("/api/projects", json={"name": "Files"}).json()
    folder = Path(p["folder"])
    (folder / "firmware/src").mkdir()
    (folder / "firmware/src/main.cpp").write_text("int main() {}")
    (folder / "firmware/.pio").mkdir()
    (folder / "firmware/.pio/x.txt").write_text("hidden")
    (folder / "firmware/tool.exe").write_bytes(b"x")
    url = f"/api/projects/{p['id']}"
    assert [f["path"] for f in client.get(f"{url}/files").json()] == ["firmware/src/main.cpp"]
    assert client.get(f"{url}/file", params={"path": "firmware/src/main.cpp"}).json()["text"] == "int main() {}"
    for bad in ("../../data/api_token", "firmware/.pio/x.txt", "project.json", "firmware/tool.exe", "C:/Windows/win.ini", ".git/config"):
        assert client.get(f"{url}/file", params={"path": bad}).status_code == 404, bad


def test_work_lists_tasks_and_waiting_decisions_without_content(client, dbs):
    pid = client.post("/api/projects", json={"name": "Busy"}).json()["id"]
    dbs.add(db.EngineeringTask(id="t", project_id=pid, round=1, position=0, key="T1", agent="electronics_engineer", title="Draw", status="succeeded"))
    dbs.flush()
    dbs.add(db.Artifact(project_id=pid, task_id="t", type="CircuitDesign", version=1, author="electronics_engineer", model="m", state="static_checked", content={"big": 1}))
    dbs.commit()
    (one,) = client.get("/api/work").json()
    assert one["name"] == "Busy" and one["tasks"][0]["started_at"] is None and one["results"][0]["needs_decision"] and "content" not in one["results"][0]


def test_no_route_answers_without_the_token(client):
    from dagsmith.main import app
    paths = app.openapi()["paths"]
    assert len(paths) > 40
    for path, methods in paths.items():
        if path == "/api/health":
            continue
        for method in methods:
            answer = client.request(method, path.replace("{", "").replace("}", ""), headers={"Authorization": "Bearer wrong"})
            assert answer.status_code == 401, (method, path)


def test_a_stranger_cannot_fill_the_memory(client):
    body = lambda: (b"x" * 100_000 for _ in range(50))

    assert client.post("/api/projects", content=body(), headers={"Authorization": "Bearer wrong"}).status_code == 401
    assert client.post("/api/projects", content=body()).status_code == 413


def test_the_open_api_pages_are_closed(client):
    for path in ("/docs", "/redoc", "/openapi.json"):
        assert "swagger" not in client.get(path).text.lower() and "openapi" not in client.get(path).text.lower()


def test_old_safety_events_stay_findable(client, dbs):
    audit(dbs, "hardware.approve", SafetyClass.PHYSICAL_ACTUATION, "ok")
    for _ in range(250):
        audit(dbs, "tool.run", SafetyClass.READ_ONLY, "ok")
    audit(dbs, "hardware.list", SafetyClass.HARDWARE_INSPECTION, "ok")
    dbs.commit()
    assert "hardware.approve" not in [e["action"] for e in client.get("/api/events?limit=200").json()]
    assert [e["action"] for e in client.get("/api/events?safety=true").json()] == ["hardware.approve"]
