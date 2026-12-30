"""Backup and restore. A backup holds the database, projects, library, boards and reference builds. It leaves out the Windows keychain and the access token.
It does hold everything you typed: a key you wrote in a project or a message is in there too, if Dagsmith did not recognise it.

python -m dagsmith.backup                         makes one
python -m dagsmith.backup restore FILE FOLDER     unpacks one into a new, empty folder. Nothing is ever overwritten
"""
import os
import shutil
import sqlite3
import stat
import sys
import tempfile
import zipfile
import zlib
from contextlib import closing, nullcontext
from datetime import datetime
from pathlib import Path

from . import config, pcb, projects, reference
from .safety import is_link

FOLDER = config.HOME / "backups"
SKIP = {".pio", "node_modules", "__pycache__", ".venv"}  # can be made again
TABLES = {"projects", "engineering_tasks", "artifacts", "decisions", "audit_logs"}


def _open(file: Path) -> sqlite3.Connection:
    """Read only, because a plain connect would make an empty database where one is missing."""
    return sqlite3.connect(f"{file.resolve().as_uri()}?mode=ro", uri=True)


def _healthy(file: Path) -> bool:
    try:
        with closing(_open(file)) as db:
            return db.execute("PRAGMA integrity_check").fetchone()[0] == "ok" and TABLES <= {n for n, in db.execute("SELECT name FROM sqlite_master")}
    except sqlite3.Error:
        return False


def _files(root: Path):
    for folder, dirs, names in os.walk(root, followlinks=False):
        dirs[:] = [d for d in dirs if d not in SKIP and not is_link(os.path.join(folder, d))]
        names = [n for n in names if n != "api_token" and not is_link(os.path.join(folder, n))]
        yield from (Path(folder) / n for n in names)
        if not dirs and not names:  # Git cannot read a history whose empty .git/refs is gone
            yield Path(folder)


def create() -> Path:
    FOLDER.mkdir(parents=True, exist_ok=True)
    target = FOLDER / f"dagsmith-{datetime.now():%Y%m%d-%H%M%S-%f}.zip"
    part = target.with_suffix(".part")
    try:
        with tempfile.TemporaryDirectory() as temp, zipfile.ZipFile(part, "w", zipfile.ZIP_DEFLATED) as z:
            copy = Path(temp) / "dagsmith.db"
            try:
                with closing(_open(config.DATA / "dagsmith.db")) as live, closing(sqlite3.connect(copy)) as out:
                    live.backup(out)  # safe while Dagsmith works
            except sqlite3.Error as e:
                raise RuntimeError(f"The database is missing or cannot be read, so no backup was made: {e}") from e
            if not _healthy(copy):
                raise RuntimeError("The database is damaged or empty, so no backup was made")
            z.write(copy, "data/dagsmith.db")
            # shortcut: this holds off Git only inside this process. Take a lock file when backups run beside Dagsmith often.
            for name, root, still in (("projects", config.PROJECTS, projects._saving), ("data/library", config.DATA / "library", nullcontext()),
                                      ("data/boards", config.DATA / "boards", pcb._files), ("data/reference", config.DATA / "reference", reference._files)):
                with still:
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
        # Only what a backup is made of. An access token or a build setting in it would work for whoever put it there.
        if odd := [n for n in z.namelist() if n != "data/dagsmith.db" and not n.startswith(("data/library/", "data/boards/", "data/reference/", "projects/"))]:
            raise ValueError(f"This backup holds a file that Dagsmith never puts there, so it was not unpacked: {odd[0][:100]}")
        if any(stat.S_ISLNK(i.external_attr >> 16) for i in z.infolist()):
            raise ValueError("This backup holds a link to another place. Dagsmith never makes one, so it was not unpacked")
        place = home.absolute()
        while not place.exists():
            place = place.parent
        if (size := sum(i.file_size for i in z.infolist())) > shutil.disk_usage(place).free * 0.9:
            raise ValueError(f"This backup unpacks to {size / 1e9:.1f} GB, which does not fit on this disk")
        try:
            z.extractall(home)  # checks every file's checksum
            if not _healthy(home / "data/dagsmith.db"):
                raise ValueError("The database in this backup is damaged or empty")
        except (ValueError, OSError, zipfile.BadZipFile, zlib.error):
            shutil.rmtree(home, ignore_errors=True)  # it was new or empty, so everything in it came from this backup
            raise


def existing() -> list[Path]:
    return sorted(FOLDER.glob("dagsmith-*.zip"), reverse=True)


if __name__ == "__main__":
    if sys.argv[1:2] == ["restore"] and len(sys.argv) == 4:
        try:
            restore(Path(sys.argv[2]), Path(sys.argv[3]))
        except (ValueError, OSError, zipfile.BadZipFile, zlib.error) as e:
            sys.exit(f"Nothing was restored. {e}")
        print(f'Restored. To use it: set "DAGSMITH_HOME={Path(sys.argv[3]).resolve()}" and run start.cmd. Type your API keys again if this is another computer.')
    elif len(sys.argv) == 1:
        print(create())
    else:
        sys.exit(__doc__)
