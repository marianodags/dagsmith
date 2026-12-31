"""Project records and their isolated, versioned folders."""
import json
import os
import re
import shutil
import stat
import threading
import unicodedata
from pathlib import Path

from sqlalchemy.orm import Session

from . import config, sdlc
from .db import Project, new_id
from .safety import SafetyClass, ToolResult, audit, is_link, run_tool

FOLDERS = ["requirements", "research", "architecture", "electronics", "mechanical", "firmware", "software",
           "simulation", "tests", "documentation", "logs", "exports"]

TEXT = {".md", ".txt", ".csv", ".json", ".log", ".h", ".c", ".cpp", ".py", ".ini", ".cir", ".net", ".kicad_sch"}
SECTIONS = {"core", "user", "remote", "branch"}
CORE_KEYS = {"repositoryformatversion", "filemode", "bare", "logallrefupdates", "symlinks", "ignorecase", "precomposeunicode"}
REMOTE_KEYS = {"url", "pushurl", "fetch", "push", "tagopt", "prune", "pushdefault", "gh-resolved"}  # others can make Git fetch, and run a program for it, on its own
# One whole line of a Git config: empty, a comment, a header, or a key with a value that ends on this line.
SETTING = re.compile(r'''[ \t]*(?:[#;].*|\[([A-Za-z0-9-]+)(?:[ \t]+"(?:[^"\\]|\\.)*")?\][ \t]*(?:[#;].*)?|([A-Za-z][A-Za-z0-9-]*)[ \t]*(?:=(?:[^"\\]|\\[\\"ntb]|"(?:[^"\\]|\\[\\"ntb])*")*)?)?\r?''')

_saving = threading.Lock()  # one Git commit at a time


def workspace(project: Project) -> Path:
    return config.PROJECTS / project.slug


def readable(project: Project) -> dict[str, Path]:
    """Name -> file, for small text files in the project's own folders. Hidden folders and links are left out."""
    folder, found = workspace(project), {}
    for sub in FOLDERS:
        if not (folder / sub).is_dir() or is_link(str(folder / sub)):
            continue
        for root, dirs, names in os.walk(folder / sub, followlinks=False):
            dirs[:] = sorted(d for d in dirs if not d.startswith(".") and not is_link(os.path.join(root, d)))
            for name in sorted(names):
                file = Path(root) / name
                if file.suffix.lower() in TEXT and not is_link(str(file)) and file.stat().st_size <= 1_000_000:
                    found[file.relative_to(folder).as_posix()] = file
                if len(found) >= 500:
                    return found
    return found


def _odd_setting(folder: Path) -> str:
    """What in this project could make Git run a program or work in another place. Empty when nothing can. Only plain settings are accepted."""
    own = str(folder / ".git").lower()
    for name in ("commondir", "config.worktree", "objects/info/alternates"):
        if os.path.lexists(folder / ".git" / name):
            return f"{name}, which points to another place"
    for root, dirs, names in os.walk(folder):
        inside = (root + os.sep).lower().startswith(own + os.sep)
        for name in [*dirs, *names] if root.lower() == own else dirs:
            path = os.path.join(root, name)
            if is_link(path) and (inside or not os.path.islink(path)):  # Git stores a symlink as a link, but walks through a junction
                return f"{os.path.relpath(path, folder)}, a link to another place"
        if root != str(folder) and any(n.lower() == ".git" for n in [*dirs, *names]):  # Git obeys the settings of a repository inside this one too
            return f"{os.path.relpath(root, folder)}, another Git repository inside it"
    file, section = folder / ".git/config", ""
    for line in file.read_bytes().decode("utf-8", "replace").split("\n") if file.is_file() else []:
        if not (found := SETTING.fullmatch(line)):  # two things on one line, a line that goes on below, or something else Git may read in another way
            return line.strip()[:80]
        header, key = found.groups()
        section = header.lower() if header else section
        allowed = {"core": CORE_KEYS, "remote": REMOTE_KEYS}.get(section)
        if (section or key) and section not in SECTIONS or (key and allowed and key.lower() not in allowed):
            return f"{section}.{key}" if key else section
    return ""


def _git(folder: Path, *args: str):
    if not (exe := shutil.which("git")):
        return None
    own, place = (folder / ".git").absolute(), []
    if args[0] != "init":
        if not own.is_dir() or is_link(str(own)):  # Git would look for a repository in the folders above, and commit there
            return ToolResult(exit_code=1, output="Git was not started: this project has no Git folder of its own")
        place = [f"--git-dir={own}", f"--work-tree={own.parent}"]
    if odd := _odd_setting(folder):
        return ToolResult(exit_code=1, output=f"Git was not started: this project has the unusual Git setting {odd}")
    # Hooks are off: a project folder must never be able to run code just because Dagsmith commits.
    fixed = ["-c", "user.name=Dagsmith", "-c", "user.email=dagsmith@localhost", "-c", "core.hooksPath=/dev/null", "-c", "core.fsmonitor=false",
             "-c", "commit.gpgsign=false", "-c", "core.autocrlf=false"]
    return run_tool(exe, [*fixed, *place, *args], safety_class=SafetyClass.FILE_MODIFICATION, cwd=folder)


def save(project: Project, message: str, files: dict[str, str] | None = None) -> str:
    """Write project.json and any extra files, then commit. Returns a short note for the audit log."""
    with _saving:
        return _save(project, message, files or {})


def _save(project: Project, message: str, files: dict[str, str]) -> str:
    folder = workspace(project)
    for name in [*files, "project.json"]:
        for path in [folder / name, *(folder / name).parents][:len(Path(name).parts)]:
            if os.path.lexists(path) and is_link(str(path)):
                raise OSError(f"{path.relative_to(folder)} in the project is a link to another place, so nothing was written")
    if files:  # keep what you changed by hand before writing over it
        for kept in (_git(folder, "add", "-A"), _git(folder, "commit", "-m", "Your changes")):
            if kept and not kept.ok and "nothing to commit" not in kept.output and (folder / ".git/index.lock").exists():
                raise OSError(f"Git is locked in this project, so your own changes could not be kept and nothing was written. Close other Git programs, or delete {folder / '.git/index.lock'}")
    for name, body in files.items():
        (folder / name).parent.mkdir(parents=True, exist_ok=True)
        (folder / name).write_text(body, encoding="utf-8", newline="\n")
    record = {k: getattr(project, k) for k in ("id", "name", "description", "status", "disciplines",
                                                "lifecycle_type", "project_type")}
    (folder / "project.json").write_text(json.dumps(record, indent=2, ensure_ascii=False), encoding="utf-8")
    if (added := _git(folder, "add", "-A")) is None:
        return "git not found, no revision saved"
    done = _git(folder, "commit", "-m", message) if added.ok else added
    return "revision saved" if done.ok or "nothing to commit" in done.output else f"revision failed: {done.output[-300:]}"


def _writable(remove, path, _) -> None:
    """Git marks its files read-only, and Windows does not delete those."""
    try:
        os.chmod(path, stat.S_IWRITE)
        remove(path)
    except OSError:
        pass  # the reason why the project was not made matters more


def create(db: Session, name: str, description: str, disciplines: list[str], lifecycle_type: str = "engineering",
           project_type: str | None = None) -> Project:
    if lifecycle_type not in ("engineering", "software", "hybrid"):
        raise ValueError("unknown lifecycle_type")
    if lifecycle_type == "engineering" and project_type is not None:
        raise ValueError("engineering projects do not take a software project type")
    if lifecycle_type != "engineering" and not project_type:
        raise ValueError("a software or hybrid project needs a project_type")
    if lifecycle_type == "hybrid" and not disciplines:
        raise ValueError("a hybrid project needs at least one engineering discipline")
    if lifecycle_type == "engineering":
        project_type = None
    pid = new_id()
    ascii_name = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
    base = re.sub(r"[^a-z0-9]+", "-", ascii_name).strip("-")[:50] or "project"
    project = Project(id=pid, slug=f"{base}-{pid[:6]}", name=name, description=description, disciplines=disciplines,
                      status="IDEA", lifecycle_type=str(lifecycle_type), project_type=str(project_type) if project_type else None)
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
        with sdlc._initialization_lock:
            sdlc.initialize(db, project)
            audit(db, "project.create", SafetyClass.FILE_MODIFICATION, "ok", f"{name}: {note}", pid)
            db.commit()
    except Exception:
        db.rollback()
        shutil.rmtree(folder, onerror=_writable)  # only the folder made a moment ago
        raise
    return project
