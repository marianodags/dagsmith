import os
import sqlite3
import stat
import subprocess
import zipfile
import zlib
from contextlib import closing
from pathlib import Path

import pytest
from sqlalchemy.orm import Session

from dagsmith import backup, config, db, pcb, projects, reference, repositories


@pytest.fixture(autouse=True)
def folder(monkeypatch, tmp_path):
    monkeypatch.setattr(backup, "FOLDER", tmp_path / "backups")


def test_a_backup_can_really_be_restored(client, tmp_path):
    p = client.post("/api/projects", json={"name": "Keep me"}).json()
    folder = Path(p["folder"])
    (folder / "firmware/.pio").mkdir()
    (folder / "firmware/.pio/big.bin").write_bytes(b"x")
    config.api_token()
    (config.DATA / "api_token").write_text("secret-token")
    made = backup.create()
    names = zipfile.ZipFile(made).namelist()
    assert not any("api_token" in n or ".pio" in n for n in names) and backup.existing() == [made]
    home = tmp_path / "new"
    backup.restore(made, home)
    with closing(sqlite3.connect(home / "data/dagsmith.db")) as db:
        assert db.execute("SELECT name FROM projects").fetchall() == [("Keep me",)]
    assert (home / "projects" / folder.name / "project.json").read_bytes() == (folder / "project.json").read_bytes()
    assert (home / "projects" / folder.name / ".git/HEAD").exists()
    with pytest.raises(ValueError, match="empty folder"):
        backup.restore(made, home)


@pytest.mark.parametrize("name", ["../evil.txt", "data/../../evil.txt", "C:/evil.txt", "other/x"])
def test_a_strange_archive_is_refused(tmp_path, name):
    bad = tmp_path / "bad.zip"
    with zipfile.ZipFile(bad, "w") as z:
        z.writestr("data/dagsmith.db", "x")
        z.writestr(name, "x")
    with pytest.raises(ValueError, match="not a Dagsmith backup"):
        backup.restore(bad, tmp_path / "home")
    assert not (tmp_path / "home").exists()


def test_a_failed_backup_leaves_no_half_file(client, monkeypatch):
    monkeypatch.setattr(backup, "_healthy", lambda f: False)
    with pytest.raises(RuntimeError, match="damaged"):
        backup.create()
    assert list(backup.FOLDER.iterdir()) == []


def test_a_missing_or_empty_database_gives_no_backup(client, monkeypatch, tmp_path):
    monkeypatch.setattr(config, "DATA", tmp_path / "data")
    config.DATA.mkdir()
    with pytest.raises(RuntimeError, match="missing or cannot be read"):
        backup.create()
    assert list(config.DATA.iterdir()) == []  # looking for it did not make one
    sqlite3.connect(config.DATA / "dagsmith.db").close()  # an empty file
    with pytest.raises(RuntimeError, match="damaged or empty"):
        backup.create()
    assert backup.existing() == []
    old = tmp_path / "old.zip"
    with zipfile.ZipFile(old, "w") as z:
        z.writestr("data/dagsmith.db", b"")
    with pytest.raises(ValueError, match="damaged or empty"):
        backup.restore(old, tmp_path / "home")


def test_the_git_history_works_after_a_restore(client, tmp_path):
    folder = Path(client.post("/api/projects", json={"name": "History"}).json()["folder"])
    git = lambda where, *args: subprocess.run(["git", "-c", "safe.directory=*", f"--git-dir={where / '.git'}", f"--work-tree={where}", *args], cwd=where, capture_output=True, text=True)
    assert git(folder, "gc").returncode == 0 and not any(f.is_file() for f in (folder / ".git/refs").rglob("*"))  # every ref is in packed-refs now
    before = git(folder, "log", "--format=%H %s").stdout
    home = tmp_path / "home"
    backup.restore(backup.create(), home)
    after = git(home / "projects" / folder.name, "log", "--format=%H %s")
    assert after.returncode == 0, after.stderr
    assert "Create project" in before and after.stdout == before


def test_no_project_is_saved_while_its_files_are_copied(client, monkeypatch):
    client.post("/api/projects", json={"name": "Busy"})
    real, held = backup._files, {}

    def look(root):
        held[root] = {config.PROJECTS: projects._saving, config.DATA / "boards": pcb._files, config.DATA / "reference": reference._files}.get(root, projects._saving).locked()
        yield from real(root)
    monkeypatch.setattr(backup, "_files", look)
    backup.create()
    assert held[config.PROJECTS] and held[config.DATA / "boards"] and held[config.DATA / "reference"] and not projects._saving.locked()


@pytest.mark.parametrize("name", ["data/api_token", "data/build/platformio.ini", "data/dagsmith.db-wal"])
def test_an_archive_cannot_plant_a_token_or_a_setting(client, tmp_path, name):
    bad = backup.create()
    with zipfile.ZipFile(bad, "a") as z:
        z.writestr(name, "planted")
    with pytest.raises(ValueError, match="never puts there"):
        backup.restore(bad, tmp_path / "home")
    assert not (tmp_path / "home").exists()


def test_a_link_in_an_archive_is_refused(tmp_path):
    bad, link = tmp_path / "bad.zip", zipfile.ZipInfo("projects/x")
    link.create_system, link.external_attr = 3, (stat.S_IFLNK | 0o777) << 16
    with zipfile.ZipFile(bad, "w") as z:
        z.writestr("data/dagsmith.db", "x")
        z.writestr(link, "C:/Windows")
    with pytest.raises(ValueError, match="link to another place"):
        backup.restore(bad, tmp_path / "home")
    assert not (tmp_path / "home").exists()


def test_backup_over_the_api(client):
    assert client.get("/api/backups").json()["files"] == []
    made = client.post("/api/backups").json()
    assert made["name"].endswith(".zip") and made["bytes"] > 0
    assert client.get("/api/backups").json()["files"] == [made]


@pytest.mark.skipif(os.name != "nt", reason="junctions are a Windows thing")
def test_a_junction_is_not_followed(client, tmp_path):
    made = client.post("/api/projects", json={"name": "Linked"}).json()
    folder, pid = Path(made["folder"]), made["id"]
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "private.txt").write_text("x")
    subprocess.run(["cmd", "/c", "mklink", "/J", str(folder / "link"), str(outside)], check=True, capture_output=True)
    names = zipfile.ZipFile(backup.create()).namelist()
    assert any(n.endswith("project.json") for n in names) and not any("private" in n for n in names)
    (folder / "documentation").rename(folder / "old")
    subprocess.run(["cmd", "/c", "mklink", "/J", str(folder / "documentation"), str(outside)], check=True, capture_output=True)
    assert client.get(f"/api/projects/{pid}/files").json() == []  # the screen does not follow one either


def test_a_backup_that_does_not_fit_is_not_unpacked(client, tmp_path, monkeypatch):
    made = backup.create()
    monkeypatch.setattr(backup.shutil, "disk_usage", lambda _: type("Use", (), {"free": 1000}))
    with pytest.raises(ValueError, match="does not fit"):
        backup.restore(made, tmp_path / "home")
    assert not (tmp_path / "home").exists()


def test_a_damaged_backup_leaves_nothing_behind(client, tmp_path):
    made = backup.create()
    raw = bytearray(made.read_bytes())
    raw[500:510] = b"\xff" * 10  # inside the packed database, which comes first
    bad = tmp_path / "bad.zip"
    bad.write_bytes(raw)
    with pytest.raises((ValueError, zipfile.BadZipFile, zlib.error)):
        backup.restore(bad, tmp_path / "home")
    assert not (tmp_path / "home").exists()


def test_backup_restores_proposed_and_approved_change_commits_for_testing_and_apply(client, tmp_path, monkeypatch):
    project = client.post("/api/projects", json={
        "name": "Bundle recovery", "lifecycle_type": "software", "project_type": "web_app"
    }).json()
    source = tmp_path / "source"
    source.mkdir()
    subprocess.run(["git", "init", "-q", "-b", "main"], cwd=source, check=True)
    (source / "app.py").write_text("def value():\n    return 0\n", encoding="utf-8")
    subprocess.run(["git", "add", "-A"], cwd=source, check=True)
    subprocess.run(["git", "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
                    "commit", "-qm", "Initial"], cwd=source, check=True)
    original_head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=source, check=True,
                                   capture_output=True, text=True).stdout.strip()
    linked = client.post(f"/api/projects/{project['id']}/repositories", json={"path": str(source)}).json()
    first = client.post(f"/api/repositories/{linked['id']}/changes", json={
        "title": "Proposed edit", "files": [{"path": "app.py", "text": "def value():\n    return 1\n"}]
    }).json()
    second = client.post(f"/api/repositories/{linked['id']}/changes", json={
        "title": "Approved edit", "files": [{"path": "app.py", "text": "def value():\n    return 2\n"}]
    }).json()
    approved = client.post(f"/api/changes/{second['id']}/decision", json={
        "commit": second["commit_sha"], "approve": True, "accept_untested": True,
        "reason": "Backup recovery regression test"
    })
    assert approved.status_code == 200, approved.text

    made = backup.create()
    with zipfile.ZipFile(made) as archive:
        names = set(archive.namelist())
        assert f"data/change-bundles/{first['id']}.bundle" in names
        assert f"data/change-bundles/{second['id']}.bundle" in names

    restored_home = tmp_path / "restored"
    backup.restore(made, restored_home)
    restored_git = restored_home / "data" / "changes" / f"{linked['id']}.git"
    for change in (first, second):
        branch_ref = f"refs/heads/dagsmith/{change['id'][:8]}"
        found = subprocess.run(["git", f"--git-dir={restored_git}", "rev-parse", "--verify", branch_ref],
                               check=True, capture_output=True, text=True).stdout.strip()
        assert found == change["commit_sha"]

    # Use the restored database and own Git copy to apply the approved change.
    monkeypatch.setattr(config, "DATA", restored_home / "data")
    monkeypatch.setattr(config, "HOME", restored_home)
    restored_engine = db.make_engine(f"sqlite:///{(restored_home / 'data/dagsmith.db').as_posix()}")
    try:
        with Session(restored_engine) as restored_session:
            result = repositories.apply(second["id"], repositories.CommitIn(commit=second["commit_sha"]), restored_session)
            assert result.status == "applied"
    finally:
        restored_engine.dispose()

    after_head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=source, check=True,
                                capture_output=True, text=True).stdout.strip()
    assert after_head == original_head  # apply adds only a branch; it does not check out or merge it
    applied_ref = f"refs/heads/dagsmith/{second['id'][:8]}"
    applied = subprocess.run(["git", "rev-parse", "--verify", applied_ref], cwd=source, check=True,
                              capture_output=True, text=True).stdout.strip()
    assert applied == second["commit_sha"]

def test_restoring_a_backup_from_before_repositories_keeps_working(client, tmp_path):
    old_db = tmp_path / "old.db"
    with closing(sqlite3.connect(old_db)) as con:
        for table in backup.TABLES:
            con.execute(f'CREATE TABLE "{table}" (id TEXT)')
    old = tmp_path / "old.zip"
    with zipfile.ZipFile(old, "w") as z:
        z.write(old_db, "data/dagsmith.db")
    home = tmp_path / "home"
    backup.restore(old, home)
    assert (home / "data/dagsmith.db").is_file()
    assert not (home / "data/changes").exists()


def test_an_unreadable_change_table_leaves_no_half_restore(client, tmp_path):
    damaged_db = tmp_path / "damaged.db"
    with closing(sqlite3.connect(damaged_db)) as con:
        for table in backup.TABLES:
            con.execute(f'CREATE TABLE "{table}" (id TEXT)')
        con.execute("CREATE TABLE change_proposals (id TEXT)")
    damaged = tmp_path / "damaged.zip"
    with zipfile.ZipFile(damaged, "w") as z:
        z.write(damaged_db, "data/dagsmith.db")
    home = tmp_path / "home"
    with pytest.raises(ValueError, match="change records"):
        backup.restore(damaged, home)
    assert not home.exists()


def test_a_backup_that_cannot_find_git_reports_clearly_and_leaves_no_half_file(client, tmp_path, monkeypatch):
    project = client.post("/api/projects", json={
        "name": "Git backup", "lifecycle_type": "software", "project_type": "web_app"
    }).json()
    source = tmp_path / "source"
    source.mkdir()
    subprocess.run(["git", "init", "-q", "-b", "main"], cwd=source, check=True)
    (source / "app.py").write_text("value = 0\n", encoding="utf-8")
    subprocess.run(["git", "add", "-A"], cwd=source, check=True)
    subprocess.run(["git", "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
                    "commit", "-qm", "Initial"], cwd=source, check=True)
    linked = client.post(f"/api/projects/{project['id']}/repositories", json={"path": str(source)}).json()
    change = client.post(f"/api/repositories/{linked['id']}/changes", json={
        "title": "Change", "files": [{"path": "app.py", "text": "value = 1\n"}]
    })
    assert change.status_code == 201, change.text

    monkeypatch.setattr(backup.shutil, "which", lambda _: None)
    with pytest.raises(RuntimeError, match="Git is needed to back up proposed changes"):
        backup.create()
    assert backup.existing() == []
    response = client.post("/api/backups")
    assert response.status_code == 500 and "No backup was made. Git is needed" in response.text
