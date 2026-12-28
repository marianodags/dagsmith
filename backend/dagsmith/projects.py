"""Project records and their isolated, versioned folders."""
import json
import re
import shutil
import threading
import unicodedata
from pathlib import Path

from sqlalchemy.orm import Session

from . import config
from .db import Project, new_id
from .safety import SafetyClass, ToolResult, audit, run_tool

FOLDERS = ["requirements", "research", "architecture", "electronics", "mechanical", "firmware", "software",
           "simulation", "tests", "documentation", "logs", "exports"]

SECTIONS = {"", "core", "user", "remote", "branch"}
CORE_KEYS = {"repositoryformatversion", "filemode", "bare", "logallrefupdates", "symlinks", "ignorecase", "precomposeunicode"}

_saving = threading.Lock()  # one Git commit at a time


def workspace(project: Project) -> Path:
    return config.PROJECTS / project.slug


def _odd_setting(folder: Path) -> str:
    """Git settings in a project can name programs to run, such as filters. Only plain ones are accepted."""
    file, section = folder / ".git/config", ""
    if (folder / ".git").is_file():
        return "its .git is a link to another place"
    for line in file.read_text("utf-8", "replace").splitlines() if file.is_file() else []:
        header, key = re.match(r"\s*(?:\[\s*([^\]\s]*)[^\]]*\])?\s*([\w-]*)", line).groups()
        section = header.lower() if header is not None else section
        if section not in SECTIONS or (section == "core" and key and key.lower() not in CORE_KEYS):
            return f"{section}.{key}" if key else section
    return ""


def _git(folder: Path, *args: str):
    if not (exe := shutil.which("git")):
        return None
    if odd := _odd_setting(folder):
        return ToolResult(exit_code=1, output=f"Git was not started: this project has the unusual Git setting {odd}")
    # Hooks are off: a project folder must never be able to run code just because Dagsmith commits.
    fixed = ["-c", "user.name=Dagsmith", "-c", "user.email=dagsmith@localhost", "-c", "core.hooksPath=/dev/null", "-c", "core.fsmonitor=false",
             "-c", "commit.gpgsign=false", "-c", "core.autocrlf=false"]
    return run_tool(exe, [*fixed, *args], safety_class=SafetyClass.FILE_MODIFICATION, cwd=folder)


def save(project: Project, message: str, files: dict[str, str] | None = None) -> str:
    """Write project.json and any extra files, then commit. Returns a short note for the audit log."""
    with _saving:
        return _save(project, message, files or {})


def _save(project: Project, message: str, files: dict[str, str]) -> str:
    folder = workspace(project)
    if files:  # keep what you changed by hand before writing over it
        _git(folder, "add", "-A")
        _git(folder, "commit", "-m", "Your changes")
    for name, body in files.items():
        (folder / name).parent.mkdir(parents=True, exist_ok=True)
        (folder / name).write_text(body, encoding="utf-8", newline="\n")
    record = {k: getattr(project, k) for k in ("id", "name", "description", "status", "disciplines")}
    (folder / "project.json").write_text(json.dumps(record, indent=2, ensure_ascii=False), encoding="utf-8")
    if (added := _git(folder, "add", "-A")) is None:
        return "git not found, no revision saved"
    done = _git(folder, "commit", "-m", message) if added.ok else added
    return "revision saved" if done.ok or "nothing to commit" in done.output else f"revision failed: {done.output[-300:]}"


def create(db: Session, name: str, description: str, disciplines: list[str]) -> Project:
    pid = new_id()
    ascii_name = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
    base = re.sub(r"[^a-z0-9]+", "-", ascii_name).strip("-")[:50] or "project"
    project = Project(id=pid, slug=f"{base}-{pid[:6]}", name=name, description=description, disciplines=disciplines, status="IDEA")
    folder = workspace(project)
    folder.mkdir(parents=True)
    try:
        for sub in FOLDERS:
            (folder / sub).mkdir()
            (folder / sub / ".gitkeep").touch()
        _git(folder, "init", "-q")
        note = save(project, "Create project")
        db.add(project)
        db.flush()
        audit(db, "project.create", SafetyClass.FILE_MODIFICATION, "ok", f"{name}: {note}", pid)
        db.commit()
    except Exception:
        db.rollback()
        shutil.rmtree(folder, ignore_errors=True)  # only the folder made a moment ago
        raise
    return project
