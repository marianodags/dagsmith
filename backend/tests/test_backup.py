import os
import sqlite3
import subprocess
import zipfile
from contextlib import closing
from pathlib import Path

import pytest

from dagsmith import backup, config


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
