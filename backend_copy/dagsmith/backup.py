"""Backup and restore. A backup holds the database, projects, library, boards and reference builds. It leaves out the Windows keychain and the access token.
It does hold everything you typed: a key you wrote in a project or a message is in there too, if Dagsmith did not recognise it.

python -m dagsmith.backup                         makes one
python -m dagsmith.backup restore FILE FOLDER     unpacks one into a new, empty folder. Nothing is ever overwritten
"""
import os
import re
import shutil
import sqlite3
import stat
import subprocess
import sys
import tempfile
import zipfile
import zlib
from contextlib import closing, nullcontext
from datetime import datetime
from pathlib import Path

from . import config, pcb, projects, reference, repositories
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
            # Pair the database snapshot with the immutable commits it records.
            with repositories._writing:
                with closing(sqlite3.connect(copy)) as snapshot:
                    has_changes = snapshot.execute(
                        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'change_proposals'"
                    ).fetchone()
                    changes = snapshot.execute(
                        "SELECT id, repository_id, branch, commit_sha FROM change_proposals ORDER BY id"
                    ).fetchall() if has_changes else []
                for change_id, repository_id, branch, commit_sha in changes:
                    if (not re.fullmatch(r"[0-9a-f]{32}", change_id or "") or
                            not re.fullmatch(r"[0-9a-f]{32}", repository_id or "") or
                            not re.fullmatch(r"dagsmith/[0-9a-f]{8}", branch or "") or
                            not re.fullmatch(r"[0-9a-f]{40}", commit_sha or "")):
                        raise RuntimeError(f"Change {change_id!r} has an invalid Git identity; no backup was made")
                    git = config.DATA / "changes" / f"{repository_id}.git"
                    ref = f"refs/heads/{branch}"
                    if not git.is_dir() or not (git / "config").is_file():
                        raise RuntimeError(f"The own Git copy for change {change_id} is missing; no backup was made")
                    if odd := repositories._odd(git):
                        raise RuntimeError(f"The own Git copy for change {change_id} has an unsafe setting ({odd}); no backup was made")
                    try:
                        found = _bundle_git(git, "rev-parse", "--verify", "--quiet", ref)
                        if found != commit_sha:
                            raise RuntimeError(f"Change {change_id} is missing its exact commit in Dagsmith's own Git copy; no backup was made")
                        bundle = Path(temp) / f"{change_id}.bundle"
                        _bundle_git(git, "bundle", "create", str(bundle), ref, timeout=600)
                        if not bundle.is_file():
                            raise RuntimeError(f"Could not back up Git history for change {change_id}")
                        heads = _bundle_git(git, "bundle", "list-heads", str(bundle))
                    except ValueError as e:
                        raise RuntimeError(str(e)) from e
                    if heads.split()[:2] != [commit_sha, ref]:
                        raise RuntimeError(f"The Git bundle for change {change_id} does not identify its recorded commit")
                    z.write(bundle, f"data/change-bundles/{change_id}.bundle")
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
        if odd := [n for n in z.namelist() if n != "data/dagsmith.db" and
                   not n.startswith(("data/library/", "data/boards/", "data/reference/", "data/change-bundles/", "projects/"))]:
            raise ValueError(f"This backup holds a file that Dagsmith never puts there, so it was not unpacked: {odd[0][:100]}")
        bundles = [n for n in z.namelist() if n.startswith("data/change-bundles/")]
        if any(not re.fullmatch(r"data/change-bundles/[0-9a-f]{32}\.bundle", n) for n in bundles):
            raise ValueError("This backup has a Git bundle with an invalid name, so it was not unpacked")
        if any(stat.S_ISLNK(i.external_attr >> 16) for i in z.infolist()):
            raise ValueError("This backup holds a link to another place. Dagsmith never makes one, so it was not unpacked")
        place = home.absolute()
        while not place.exists():
            place = place.parent
        if (size := sum(i.file_size for i in z.infolist())) > shutil.disk_usage(place).free * 0.9:
            raise ValueError(f"This backup unpacks to {size / 1e9:.1f} GB, which does not fit on this disk")
        try:
            z.extractall(home)  # checks every file's checksum
            restored_db = home / "data/dagsmith.db"
            if not _healthy(restored_db):
                raise ValueError("The database in this backup is damaged or empty")
            _restore_change_bundles(restored_db, home / "data/change-bundles", home / "data/changes")
        except (ValueError, OSError, sqlite3.Error, zipfile.BadZipFile, zlib.error):
            shutil.rmtree(home, ignore_errors=True)  # it was new or empty, so everything in it came from this backup
            raise



def _git(args: list[str], *, timeout: int = 120, doing: str = "restore proposed changes") -> str:
    """Run a fixed Git command without reading caller or repository configuration."""
    exe = shutil.which("git")
    if not exe:
        raise ValueError(f"Git is needed to {doing}, but it was not found")
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update({"GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull,
                "GIT_TERMINAL_PROMPT": "0", "GIT_NO_REPLACE_OBJECTS": "1",
                "GIT_OPTIONAL_LOCKS": "0"})
    try:
        done = subprocess.run([exe, "-c", "core.hooksPath=/dev/null",
                               "-c", "protocol.file.allow=always", *args],
                              capture_output=True, text=True, encoding="utf-8",
                              errors="replace", timeout=timeout, env=env)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise ValueError(f"Git could not {doing}: {e}") from e
    if done.returncode:
        raise ValueError(f"Git could not {doing}: {done.stderr.strip()[-300:]}")
    return done.stdout.strip()


def _bundle_git(git: Path, *args: str, timeout: int = 120) -> str:
    return _git(["--git-dir", str(git), *args], timeout=timeout, doing="back up proposed changes")


def _restore_change_bundles(database: Path, bundle_folder: Path, changes_folder: Path) -> None:
    """Rebuild only recorded change refs. Bundle content is data, never Git configuration."""
    try:
        with closing(sqlite3.connect(f"{database.resolve().as_uri()}?mode=ro", uri=True)) as db:
            has_changes = db.execute(
                "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'change_proposals'"
            ).fetchone()
            rows = db.execute("SELECT id, repository_id, branch, commit_sha FROM change_proposals ORDER BY id").fetchall() if has_changes else []
    except sqlite3.Error as e:
        raise ValueError(f"The change records in this backup cannot be read: {e}") from e
    expected = {f"{ident}.bundle" for ident, *_ in rows}
    actual = {p.name for p in bundle_folder.glob("*.bundle")} if bundle_folder.exists() else set()
    if actual != expected:
        raise ValueError("The backup's Git bundles do not match its change records; nothing was restored")
    for change_id, repository_id, branch, commit_sha in rows:
        if (not re.fullmatch(r"[0-9a-f]{32}", change_id or "") or
                not re.fullmatch(r"[0-9a-f]{32}", repository_id or "") or
                not re.fullmatch(r"dagsmith/[0-9a-f]{8}", branch or "") or
                not re.fullmatch(r"[0-9a-f]{40}", commit_sha or "")):
            raise ValueError(f"Change {change_id!r} has an invalid Git identity; nothing was restored")
        bundle = bundle_folder / f"{change_id}.bundle"
        advertised = _git(["bundle", "list-heads", str(bundle)])
        if advertised.splitlines() != [f"{commit_sha} refs/heads/{branch}"]:
            raise ValueError(f"The bundle for change {change_id} does not match its recorded commit; nothing was restored")
        git = changes_folder / f"{repository_id}.git"
        if not git.exists():
            git.parent.mkdir(parents=True, exist_ok=True)
            _git(["init", "--bare", "--template=", str(git)])
            (git / "info").mkdir(exist_ok=True)
            (git / "info" / "attributes").write_text(
                "* -export-ignore -export-subst -text !eol -ident -filter -working-tree-encoding !diff\n",
                encoding="utf-8", newline="\n")
        _git(["--git-dir", str(git), "fetch", "--no-tags", "--no-recurse-submodules",
              "--no-write-fetch-head", str(bundle),
              f"refs/heads/{branch}:refs/heads/{branch}"], timeout=600)
        restored = _git(["--git-dir", str(git), "rev-parse", "--verify", "--quiet",
                         f"refs/heads/{branch}"])
        if restored != commit_sha:
            raise ValueError(f"Restored change {change_id} does not match its recorded commit; nothing was restored")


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
        try:
            print(create())
        except (RuntimeError, OSError) as e:
            sys.exit(f"No backup was made. {e}")
    else:
        sys.exit(__doc__)
