"""Backup and restore. A backup holds the database, projects and library. It leaves out the Windows keychain and the access token.
It does hold everything you typed: a key you wrote in a project or a message is in there too, if Dagsmith did not recognise it.

python -m dagsmith.backup                         makes one
python -m dagsmith.backup restore FILE FOLDER     unpacks one into a new, empty folder. Nothing is ever overwritten
"""
import os
import sqlite3
import stat
import sys
import tempfile
import zipfile
from contextlib import closing
from datetime import datetime
from pathlib import Path

from . import config

FOLDER = config.HOME / "backups"
SKIP = {".pio", "node_modules", "__pycache__", ".venv"}  # can be made again


def _healthy(file: Path) -> bool:
    with closing(sqlite3.connect(file)) as db:
        return db.execute("PRAGMA integrity_check").fetchone()[0] == "ok"


def _is_link(path: str) -> bool:
    """Also true for a Windows junction. Cloud placeholders are reparse points too, but they are your real files."""
    info = os.lstat(path)
    return stat.S_ISLNK(info.st_mode) or getattr(info, "st_reparse_tag", 0) == stat.IO_REPARSE_TAG_MOUNT_POINT


def _files(root: Path):
    for folder, dirs, names in os.walk(root, followlinks=False):
        dirs[:] = [d for d in dirs if d not in SKIP and not _is_link(os.path.join(folder, d))]
        yield from (Path(folder) / n for n in names if n != "api_token" and not _is_link(os.path.join(folder, n)))


def create() -> Path:
    FOLDER.mkdir(parents=True, exist_ok=True)
    target = FOLDER / f"dagsmith-{datetime.now():%Y%m%d-%H%M%S-%f}.zip"
    part = target.with_suffix(".part")
    try:
        with tempfile.TemporaryDirectory() as temp, zipfile.ZipFile(part, "w", zipfile.ZIP_DEFLATED) as z:
            copy = Path(temp) / "dagsmith.db"
            with closing(sqlite3.connect(config.DATA / "dagsmith.db")) as live, closing(sqlite3.connect(copy)) as out:
                live.backup(out)  # safe while Dagsmith works
            if not _healthy(copy):
                raise RuntimeError("The database is damaged, so no backup was made")
            z.write(copy, "data/dagsmith.db")
            for name, root in (("projects", config.PROJECTS), ("data/library", config.DATA / "library")):
                for f in _files(root):
                    z.write(f, f"{name}/{f.relative_to(root).as_posix()}")
        with zipfile.ZipFile(part) as z:
            if bad := z.testzip():
                raise RuntimeError(f"The backup could not be read back: {bad}")
        part.replace(target)
    finally:
        part.unlink(missing_ok=True)
    return target


def restore(file: Path, home: Path) -> None:
    if home.exists() and any(home.iterdir()):
        raise ValueError("Choose a new or empty folder. A restore never writes over anything")
    with zipfile.ZipFile(file) as z:
        if "data/dagsmith.db" not in z.namelist() or any(not n.startswith(("data/", "projects/")) or ".." in n.split("/") for n in z.namelist()):
            raise ValueError("This is not a Dagsmith backup")
        z.extractall(home)  # checks every file's checksum
    if not _healthy(home / "data/dagsmith.db"):
        raise ValueError("The database in this backup is damaged")


def existing() -> list[Path]:
    return sorted(FOLDER.glob("dagsmith-*.zip"), reverse=True)


if __name__ == "__main__":
    if sys.argv[1:2] == ["restore"] and len(sys.argv) == 4:
        restore(Path(sys.argv[2]), Path(sys.argv[3]))
        print(f'Restored. To use it: set "DAGSMITH_HOME={Path(sys.argv[3]).resolve()}" and run start.cmd. Type your API keys again if this is another computer.')
    elif len(sys.argv) == 1:
        print(create())
    else:
        sys.exit(__doc__)
