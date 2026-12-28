import sqlite3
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
