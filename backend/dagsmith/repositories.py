"""Your Git repositories: a look at them, changes on an own branch, tests in the sandbox, approvals and local releases.

Your files, your index, your checked out branch and your existing branches are never touched. A change is made in Dagsmith's own
copy of the repository. Only when you apply an approved change does one new branch dagsmith/... appear in your repository.
Nothing here pushes, publishes or deploys.
"""
import base64
import ctypes
import hashlib
import json
import os
import platform
import re
import secrets
import shutil
import tarfile
import tempfile
import threading
import unicodedata
import xml.etree.ElementTree as ET
import zlib
from collections import Counter
from pathlib import Path
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import AfterValidator, BaseModel, Field, FiniteFloat, StringConstraints, TypeAdapter, field_validator, model_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import config, projects, sandbox, sdlc
from .db import ChangeProposal, Inspection, Project, Release, Repository, Requirement, TestRun, new_id, now, session
from .safety import OUTPUT_LIMIT, NotAuthorized, SafetyClass, ToolResult, audit, is_link, redact, run_tool, without_key

router = APIRouter()
DB = Annotated[Session, Depends(session)]

MAX_CHANGE_FILES, MAX_CHANGE_BYTES = 50, 150_000
MAX_TREE_FILES, MAX_TREE_BYTES = 5000, 50_000_000
MAX_TESTS = 5000
CORE_KEYS = projects.CORE_KEYS | {"autocrlf", "eol", "safecrlf", "longpaths", "quotepath", "abbrev"}  # these only change how text is read or shown
DEVICE = re.compile(r"(?i)(?:con|prn|aux|nul|conin\$|conout\$|clock\$|com[0-9¹²³]|lpt[0-9¹²³])")  # Windows opens a device under these names
LANGUAGES = {".py": "Python", ".js": "JavaScript", ".jsx": "JavaScript", ".mjs": "JavaScript", ".ts": "TypeScript", ".tsx": "TypeScript", ".html": "HTML", ".css": "CSS",
             ".c": "C", ".h": "C", ".cpp": "C++", ".hpp": "C++", ".ino": "C++", ".cs": "C#", ".java": "Java", ".kt": "Kotlin", ".go": "Go", ".rs": "Rust", ".rb": "Ruby",
             ".php": "PHP", ".swift": "Swift", ".sql": "SQL", ".sh": "Shell", ".ps1": "PowerShell", ".bat": "Batch", ".cmd": "Batch", ".md": "Markdown", ".json": "JSON",
             ".yml": "YAML", ".yaml": "YAML", ".toml": "TOML", ".xml": "XML"}
TESTS = re.compile(r"(?:^|/)(?:test[^/]*\.py|[^/]*_test\.(?:py|go)|[^/]*\.(?:test|spec)\.[jt]sx?)$")
# Tests that pytest would run and unittest does not see.
PYTEST_ONLY = re.compile(r"^(?:(?:async )?def test_\w*|class Test\w*(?:\((?:object)?\))?:)", re.M)
SEMVER = r"^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)(-(0|[1-9]\d*|\d*[a-zA-Z-][0-9a-zA-Z-]*)(\.(0|[1-9]\d*|\d*[a-zA-Z-][0-9a-zA-Z-]*))*)?(\+[0-9a-zA-Z-]+(\.[0-9a-zA-Z-]+)*)?$"
CAN_LIE = "The tested code shares its process with the test runner, so it could forge this result. Read the change as well"
# No settings from outside the repository, no stored replacements for commits, no locks for reads, no downloads.
QUIET = {"GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull, "GIT_ATTR_NOSYSTEM": "1", "GIT_OPTIONAL_LOCKS": "0", "GIT_NO_REPLACE_OBJECTS": "1",
         "GIT_NO_LAZY_FETCH": "1", "GIT_TERMINAL_PROMPT": "0", "GIT_GRAFT_FILE": os.devnull, "LC_ALL": "C"}
FIXED = ["-c", "user.name=Dagsmith", "-c", "user.email=dagsmith@localhost", "-c", "core.hooksPath=/dev/null", "-c", "core.fsmonitor=false", "-c", "core.attributesFile=/dev/null",
         "-c", "core.safecrlf=false", "-c", "commit.gpgsign=false", "-c", "gc.auto=0", "-c", "advice.graftFileDeprecated=false", "-c", "maintenance.auto=false", "-c", "protocol.version=2", "--literal-pathspecs"]
# These win over every .gitattributes of the repository, which could leave files out of an export, change their text or hide a diff.
ATTRIBUTES = "* -export-ignore -export-subst -text !eol -ident -filter -working-tree-encoding !diff\n"

_writing = threading.Lock()  # one change to Dagsmith's own copies at a time


class Unfit(ValueError):
    """These files cannot go into the test box."""


# --- Git ---

def _try(place: Path, *args: str, work: Path | None = None, index: Path | None = None, timeout: float = 60, write: bool = False, more: dict | None = None, literal: bool = True) -> ToolResult:
    if not (exe := shutil.which("git")):
        raise HTTPException(409, "Git was not found on this computer")
    fixed = FIXED if literal else FIXED[:-1]
    try:
        return run_tool(exe, [*fixed, f"--git-dir={place}", *([f"--work-tree={work}"] if work else []), *args], cwd=work or place, timeout=timeout,
                        env=QUIET | ({"GIT_INDEX_FILE": str(index)} if index else {}) | (more or {}),
                        safety_class=SafetyClass.FILE_MODIFICATION if write else SafetyClass.READ_ONLY)
    except NotAuthorized as e:
        raise HTTPException(422, f"A name in this request looks like work on a board, so Git was not started. {e}") from e
    except OSError as e:
        raise HTTPException(409, f"Git could not start: {e}") from e


def _git(place: Path, *args: str, **more) -> str:
    done = _try(place, *args, **more)
    if not done.ok:
        raise HTTPException(409, "Git took too long, so it was stopped" if done.timed_out else f"Git could not do this. {done.output.strip()[-400:]}")
    return done.output


def _diff(place: Path, *what: str, **more) -> tuple[str, bool]:
    """The diff with keys hidden, and whether it was cut. It goes through a file, so its real size is known."""
    work = Path(tempfile.mkdtemp(prefix="dagsmith-diff-"))
    try:
        _git(place, "diff", "--no-ext-diff", "--no-textconv", "--no-color", "--no-renames", "--ignore-submodules=all", f"--output={work / 'diff'}", *what, **more)
        with open(work / "diff", "rb") as f:
            raw = f.read(OUTPUT_LIMIT + 1)
        return redact(raw[:OUTPUT_LIMIT].decode("utf-8", "replace")).replace("\0", ""), len(raw) > OUTPUT_LIMIT
    finally:
        shutil.rmtree(work, ignore_errors=True)


def _odd(git: Path) -> str:
    """What in a repository could make Git run a program or work in another place. Empty when nothing can. Only known settings are accepted."""
    for name in ("commondir", "config.worktree", "objects/info/alternates"):
        if os.path.lexists(git / name):
            return f"{name}, which points to another place"
    for root, dirs, names in os.walk(git):
        for name in dirs if "objects" in Path(root).relative_to(git).parts else [*dirs, *names]:
            if is_link(os.path.join(root, name)):
                return f"{name}, a link to another place"
    section = ""
    for line in (git / "config").read_bytes().decode("utf-8", "replace").split("\n"):
        if not (found := projects.SETTING.fullmatch(line)):
            return line.strip()[:80]
        header, key = found.groups()
        section = header.lower() if header else section
        allowed = {"core": CORE_KEYS, "remote": projects.REMOTE_KEYS}.get(section)
        if (section or key) and section not in projects.SECTIONS or (key and allowed and key.lower() not in allowed):
            return f"{section}.{key}" if key else section
    return ""


def _open(path: str) -> Path:
    """The checked folder of a repository, or 422 with the reason. Checked again before every use, because it is your folder and can change."""
    if not Path(path).is_absolute() or path.startswith(("\\\\", "//")) or "\0" in path:
        raise HTTPException(422, "Give the full path of a folder on this computer. A network path is not allowed")
    folder = Path(os.path.abspath(path))
    try:
        if any(is_link(str(p)) for p in (folder, *folder.parents)):
            raise HTTPException(422, "This path goes through a link to another place. Give the real folder")
        real = Path(os.path.realpath(folder))
        if str(real).startswith("\\\\") or os.name == "nt" and ctypes.windll.kernel32.GetDriveTypeW(real.anchor) == 4:
            raise HTTPException(422, "This folder is on a network drive. Use a folder on this computer")
        if any(real.is_relative_to(own.resolve()) for own in (config.DATA, config.PROJECTS, config.HOME / "backups")):
            raise HTTPException(422, "This folder belongs to Dagsmith itself")
        git = real / ".git"
        if not git.is_dir() or is_link(str(git)) or not (git / "HEAD").is_file() or not (git / "config").is_file():
            raise HTTPException(422, "This folder has no Git folder of its own. Choose the top folder of a normal Git repository")
        odd = _odd(git)
    except OSError as e:
        raise HTTPException(422, f"This folder cannot be read: {e.strerror or e}") from e
    if odd:
        raise HTTPException(422, f"Git was not started: this repository has the unusual setting {odd}")
    return real


def _here(repo: Repository) -> Path:
    try:
        return _open(repo.path)
    except HTTPException as e:
        raise HTTPException(409, f"The repository cannot be used now. {e.detail}") from e


def _commit(git: Path, revision: str) -> str:
    found = _try(git, "rev-parse", "--verify", "--quiet", "--end-of-options", revision + "^{commit}")
    if not found.ok or not re.fullmatch(r"[0-9a-f]{40}\s*", found.output):
        raise HTTPException(409, f"The repository has no commit {revision}")
    return found.output.strip()


def _copy(repo: Repository) -> Path:
    """Dagsmith's own copy: a bare repository, so none of your files is ever checked out here."""
    place = config.DATA / "changes" / f"{repo.id}.git"
    if not (place / "info/attributes").is_file():
        place.mkdir(parents=True, exist_ok=True)
        _git(place, "init", "--bare", "--quiet", "--template=", write=True)
        (place / "info").mkdir(exist_ok=True)
        (place / "info/attributes").write_text(ATTRIBUTES, encoding="utf-8", newline="\n")
    return place


def _hold(repo: Repository, commit: str) -> Path:
    """The own copy, with this commit in it. It is fetched from your repository when it is missing."""
    with _writing:
        place = _copy(repo)
        if not _try(place, "cat-file", "-e", commit + "^{commit}").ok:
            _git(place, "fetch", "--quiet", "--no-tags", "--no-write-fetch-head", "--no-recurse-submodules", str(_here(repo) / ".git"),
                 f"{commit}:refs/kept/{commit}", write=True, timeout=600)
    return place


# --- names and exports ---

def _bad_path(path: str) -> str:
    """Why this name inside a repository is not allowed. Empty when it is fine on every system."""
    parts = path.split("/")
    if not path or len(path) > 200 or len(parts) > 12:
        return "is empty or too long"
    if re.search(r'[<>:"|?*\\]', path) or any(unicodedata.category(c) in ("Cc", "Cf", "Cs") for c in path):
        return "has a character that is not allowed in a file name"
    for part in parts:
        if part in ("", ".", "..") or part.endswith((".", " ")) or part.startswith(" "):
            return "must be a plain path inside the repository"
        if part.lower() == ".git" or part.lower().startswith("git~"):
            return "goes into a Git folder"
        if DEVICE.fullmatch(part.split(".")[0].rstrip()):
            return "is the name of a Windows device"
    return ""


def _measure(place: Path, commit: str) -> None:
    listed = _git(place, "ls-tree", "-r", "--format=%(objectmode) %(objectsize)", commit)
    rows = re.findall(r"^(\d{6}) +(\d+|-)$", listed, re.M)
    if any(mode in ("120000", "160000") for mode, _ in rows):
        raise Unfit("The commit has a link or a submodule, which may not go into the box")
    if len(rows) > MAX_TREE_FILES or len(listed) >= OUTPUT_LIMIT - 100 or sum(int(size) for _, size in rows) > MAX_TREE_BYTES:
        raise Unfit(f"The commit has more than {MAX_TREE_FILES} files or {MAX_TREE_BYTES // 1_000_000} MB")


def _export(place: Path, commit: str, work: Path) -> tuple[Path, str, dict[str, Path]]:
    """The files of one commit in a new folder, their digest and where each one is. Every name is checked before it is written."""
    _measure(place, commit)
    packed, target = work / "export.tar", work / "in"
    done = _try(place, "archive", "--format=tar", f"--output={packed}", commit, timeout=120)
    if not done.ok:
        raise Unfit(f"Git could not export the commit. {done.output.strip()[-300:]}")
    target.mkdir()
    found, taken, total = {}, set(), 0
    with tarfile.open(packed, "r:") as tar:
        for entry in tar:
            name = entry.name.rstrip("/")
            if why := _bad_path(name):
                raise Unfit(f"The file name {name[:200]!r} {why}")
            if entry.isdir():
                continue
            total += entry.size
            if not entry.isreg() or name.lower() in taken or len(taken) >= MAX_TREE_FILES or total > MAX_TREE_BYTES:
                raise Unfit(f"{name} is a link, differs from another file only in capital letters, or is too large")
            taken.add(name.lower())
            found[name] = target / name
            found[name].parent.mkdir(parents=True, exist_ok=True)
            with tar.extractfile(entry) as source, open(found[name], "xb") as out:
                shutil.copyfileobj(source, out)
    packed.unlink()
    lines = "".join(f"{hashlib.sha256(found[n].read_bytes()).hexdigest()}  {n}\n" for n in sorted(found))
    return target, hashlib.sha256(lines.encode()).hexdigest(), found


# --- shapes ---

def _out(row, shape: type[BaseModel], **more):
    values = {k: getattr(row, k) for k in shape.model_fields if k not in more}
    return shape(**{k: (sdlc.iso(v) or None) if k.endswith("_at") else v for k, v in values.items()} | more)


def _clean(text: str) -> str:
    if any(unicodedata.category(c) in ("Cc", "Cf", "Cs") for c in text):
        raise ValueError("it has a hidden character")
    return text


Hash = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{40}$")]
Revision = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9_][\w./+-]{0,199}$")]


class RepositoryIn(BaseModel):
    path: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)]


class RepositoryLine(BaseModel):
    id: str
    project_id: str
    name: str
    path: str
    created_by: str
    created_at: str
    has_history: bool = False


class RepositoryOut(RepositoryLine):
    problem: str = ""  # not empty: it cannot be read now, and everything below is empty
    branch: str | None = None  # None: no branch is checked out
    head: str | None = None
    changed: list[dict] = []
    changed_total: int = 0
    branches: list[dict] = []
    commits: list[dict] = []
    files_total: int = 0
    languages: list[dict] = []
    tests: list[str] = []
    tests_total: int = 0
    capped: bool = False


class FileIn(BaseModel):
    path: str = Field(max_length=400)
    text: str | None = Field(None, description="The whole new text. None deletes the file")


class ChangeIn(BaseModel):
    title: sdlc.Title
    requirement_ids: list[str] = Field(default_factory=list, max_length=50)
    files: list[FileIn] = Field(min_length=1, max_length=MAX_CHANGE_FILES)
    base: Revision = "HEAD"

    _title = field_validator("title")(_clean)

    @field_validator("files")
    @classmethod
    def plain(cls, files):
        if len({f.path.lower() for f in files}) != len(files):
            raise ValueError("a file is named twice")
        for f in files:
            if why := _bad_path(f.path):
                raise ValueError(f"{f.path[:200]!r} {why}")
            if f.text is not None and (found := sandbox.HIDDEN.search(f.text) or re.search("\r(?!\n)|[\ud800-\udfff]", f.text)):
                raise ValueError(f"{f.path} has a hidden character (U+{ord(found[0]):04X}), so it could show something else than it does")
        if sum(len((f.text or "").encode()) for f in files) > MAX_CHANGE_BYTES:
            raise ValueError(f"the files are larger than {MAX_CHANGE_BYTES // 1000} kB together")
        return files


class ChangeLine(BaseModel):
    id: str
    project_id: str
    repository_id: str
    title: str
    author: str
    requirements: list[dict]
    files: list[dict]
    base_sha: str
    commit_sha: str
    branch: str
    status: str
    created_at: str
    decided_by: str | None
    decided_at: str | None
    decision_reason: str
    decided_on_run: str | None
    accepted_untested: bool
    applied_at: str | None
    withdrawn_at: str | None
    test_state: str  # of the newest run of this commit, or not_executed
    test_run_id: str | None


class ChangeOut(ChangeLine):
    diff: str
    hidden: int  # how many places of the diff are hidden because they look like a key


class CommitIn(BaseModel):
    commit: Hash


class DecisionIn(CommitIn):
    approve: bool
    accept_untested: bool = False
    reason: sdlc.TextIn = ""

    @model_validator(mode="after")
    def explained(self):
        if self.accept_untested and not (self.approve and self.reason):
            raise ValueError("accept_untested belongs to an approval and needs a reason")
        return self


class RevisionIn(BaseModel):
    revision: Revision = "HEAD"


class TestOut(BaseModel):
    name: str
    state: str
    seconds: float
    detail: str


class TestRunLine(BaseModel):
    id: str
    project_id: str
    repository_id: str
    change_id: str | None
    commit_sha: str
    tree_sha256: str
    image: str
    limits: dict
    started_at: str
    seconds: float
    exit_code: int | None
    timed_out: bool
    state: str
    detail: str
    counts: dict[str, int]


class TestRunOut(TestRunLine):
    command: list[str]
    output: str
    tests: list[TestOut]


class InspectionIn(CommitIn):
    requirement_id: str
    inspector: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80), AfterValidator(without_key)]
    passed: bool
    note: sdlc.SomeText


class InspectionOut(BaseModel):
    id: str
    project_id: str
    requirement_id: str
    requirement_version: int
    commit_sha: str
    inspector: str
    passed: bool
    note: str
    created_at: str


class ReleaseIn(BaseModel):
    change_id: str | None = None
    commit: Hash | None = None
    version: Annotated[str, StringConstraints(max_length=80, pattern=SEMVER)]
    channel: Literal["dev", "alpha", "beta", "rc", "stable"]
    notes: sdlc.TextIn = ""
    confirm_stable: bool = False

    @model_validator(mode="after")
    def one(self):
        if (self.change_id is None) == (self.commit is None):
            raise ValueError("give either change_id or commit")
        if self.channel == "stable" and not self.confirm_stable:
            raise ValueError("a stable release needs confirm_stable")
        if self.channel == "stable" and "-" in self.version.split("+", 1)[0]:
            raise ValueError("a stable release cannot use a prerelease version")
        return self


class ReleaseOut(BaseModel):
    id: str
    project_id: str
    change_id: str
    test_run_id: str
    commit_sha: str
    version: str
    channel: str
    notes: str
    files: dict[str, str]
    manifest: dict
    created_by: str
    created_at: str
    folder: str
    intact: bool
    problem: str


# --- repositories ---

def _software(db: Session, project_id: str) -> Project:
    project = sdlc.project_to_change(db, project_id)
    if project.lifecycle_type == "engineering":
        raise HTTPException(409, "Repositories belong to software or hybrid projects")
    return project


def _row(db: Session, model, ident: str, name: str):
    if not (row := db.get(model, ident)):
        raise HTTPException(404, f"{name} not found")
    return row


def _look(folder: Path) -> dict:
    """Read-only facts. Long lists are cut, and `capped` says so."""
    git = folder / ".git"
    head = _commit(git, "HEAD")
    branch = _try(git, "symbolic-ref", "--short", "--quiet", "HEAD")
    status = _git(git, "status", "--porcelain=v1", "-z", "--no-renames", "--ignore-submodules=all", "--untracked-files=normal", work=folder, more=_newlines(folder))
    changed = [{"state": e[:2].strip(), "path": e[3:]} for e in status.split("\0") if re.match(r"[ MTADRCU?!]{2} ", e)]
    log = _git(git, "log", "--max-count=20", "--no-show-signature", "--no-color", "--format=%H%x1f%an%x1f%aI%x1f%s", head)
    refs = _git(git, "for-each-ref", "--count=101", "--sort=-committerdate", "--format=%(objectname) %(refname:short)", "refs/heads")
    listed = _git(git, "ls-tree", "-r", "-z", "--name-only", head)
    names = [n for n in listed.split("\0") if n]
    tests = [n for n in names if TESTS.search(n)]
    branches = [{"commit": line[:40], "name": line[41:]} for line in refs.splitlines()]
    return {"branch": branch.output.strip() if branch.ok else None, "head": head, "changed": changed[:200], "changed_total": len(changed), "branches": branches[:100],
            "commits": [dict(zip(("commit", "author", "at", "subject"), line.split("\x1f"))) for line in log.splitlines() if line.count("\x1f") == 3],
            "files_total": len(names), "tests": tests[:100], "tests_total": len(tests),
            "languages": [{"language": k, "files": n} for k, n in Counter(LANGUAGES.get(Path(n).suffix.lower(), "Other") for n in names).most_common(20)],
            "capped": len(branches) > 100 or any(len(text) >= OUTPUT_LIMIT - 1000 for text in (status, listed))}


def _newlines(folder: Path) -> dict[str, str]:
    """Your own setting for line ends, or an untouched file could look changed. Reading a setting runs nothing."""
    found = _try(folder / ".git", "config", "--get", "core.autocrlf", more={"GIT_CONFIG_NOSYSTEM": "0", "GIT_CONFIG_GLOBAL": str(Path.home() / ".gitconfig")})
    value = found.output.strip().lower() if found.ok else ""
    return {"GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": "core.autocrlf", "GIT_CONFIG_VALUE_0": value if value in ("true", "input") else "false"}


@router.post("/projects/{project_id}/repositories", status_code=201)
def add_repository(project_id: str, body: RepositoryIn, db: DB) -> RepositoryOut:
    _software(db, project_id)
    db.rollback()  # looking at a large repository takes a while, so the database is not locked
    folder = _open(body.path)
    facts = _look(folder)
    _software(db, project_id)
    if db.scalar(select(Repository.id).where(Repository.project_id == project_id, Repository.path == str(folder))):
        raise HTTPException(409, "This project already has this repository")
    row = Repository(project_id=project_id, name=folder.name[:200] or str(folder), path=str(folder), created_by=sdlc.actor(db))
    db.add(row)
    audit(db, "repository.add", SafetyClass.READ_ONLY, "ok", f"{folder} at {facts['head']}", project_id)
    db.commit()
    return _out(row, RepositoryOut, problem="", has_history=False, **facts)


def _history_ids(db: Session, repository_ids: list[str]) -> set[str]:
    if not repository_ids:
        return set()
    changes = db.scalars(select(ChangeProposal.repository_id).where(ChangeProposal.repository_id.in_(repository_ids)).distinct())
    runs = db.scalars(select(TestRun.repository_id).where(TestRun.repository_id.in_(repository_ids)).distinct())
    return set(changes) | set(runs)


@router.get("/projects/{project_id}/repositories")
def list_repositories(project_id: str, db: DB) -> list[RepositoryLine]:
    sdlc.project_or_404(db, project_id)
    rows = list(db.scalars(select(Repository).where(Repository.project_id == project_id).order_by(Repository.created_at, Repository.id)))
    with_history = _history_ids(db, [r.id for r in rows])
    return [_out(r, RepositoryLine, has_history=r.id in with_history) for r in rows]


@router.get("/repositories/{repository_id}")
def get_repository(repository_id: str, db: DB) -> RepositoryOut:
    row = _row(db, Repository, repository_id, "Repository")
    try:
        facts = _look(_here(row))
    except HTTPException as e:
        facts = {"problem": str(e.detail)}
    return RepositoryOut(**_out(row, RepositoryLine, has_history=bool(_history_ids(db, [row.id]))).model_dump(), **facts)


@router.delete("/repositories/{repository_id}", status_code=204)
def remove_repository(repository_id: str, db: DB) -> Response:
    """Remove only Dagsmith's link. The folder on disk is never touched."""
    row = _row(db, Repository, repository_id, "Repository")
    if _history_ids(db, [row.id]):
        raise HTTPException(409, "This repository has change proposals or test runs. Keep it linked so their history remains available")
    db.delete(row)
    audit(db, "repository.remove", SafetyClass.FILE_MODIFICATION, "ok",
          f"Removed Dagsmith's link to {row.path}. The folder was not changed", row.project_id)
    db.commit()
    return Response(status_code=204)


@router.get("/repositories/{repository_id}/diff")
def working_diff(repository_id: str, db: DB) -> dict:
    """Your changes that are not committed yet. New files that Git does not follow are not in it."""
    folder = _here(_row(db, Repository, repository_id, "Repository"))
    head = _commit(folder / ".git", "HEAD")
    diff, capped = _diff(folder / ".git", head, work=folder, more=_newlines(folder))
    return {"head": head, "diff": diff, "capped": capped}


# --- changes ---

def _change_out(db: Session, row: ChangeProposal, shape: type[ChangeLine] = ChangeOut):
    run = sdlc.newest_run(db, row.repository_id, row.commit_sha)
    more = {"hidden": row.diff.count("[redacted]")} if shape is ChangeOut else {}
    return _out(row, shape, test_state=run.state if run else "not_executed", test_run_id=run.id if run else None, **more)


def _occupied(place: Path, index: Path, files: list[FileIn]) -> dict[str, str]:
    """What the base commit has under these names and on the way to them: path -> mode. Capital letters do not matter, as on Windows."""
    ways = {"/".join(f.path.split("/")[:i]) for f in files for i in range(1, f.path.count("/") + 2)}
    # The star makes it a pattern, so that the name of a folder does not list everything in it. Neighbours with a longer name do no harm.
    patterns = [":(icase,glob)" + way.replace("[", "[[]") + "*" for way in sorted(ways)]
    found = {}
    for i in range(0, len(patterns), 50):
        listed = _git(place, "ls-files", "--stage", "-z", "--", *patterns[i:i + 50], index=index, literal=False)
        found |= {path: mode for mode, path in re.findall(r"(\d{6}) [0-9a-f]{40} 0\t([^\0]+)", listed)}
    return found


def _build(place: Path, base: str, branch: str, message: str, files: list[FileIn]) -> tuple[str, str]:
    """A new commit on a new branch of the own copy, made without checking anything out. Returns the commit and its diff."""
    work = Path(tempfile.mkdtemp(prefix="dagsmith-change-"))
    index = work / "index"
    try:
        _git(place, "read-tree", base, index=index, write=True)
        there = _occupied(place, index, files)
        lower = {p.lower(): p for p in there}
        for f in files:
            parts = f.path.split("/")
            for way in ("/".join(parts[:i]) for i in range(1, len(parts))):
                if way.lower() in lower:
                    raise HTTPException(422, f"{lower[way.lower()]} is a file or a link in this repository, so {f.path} cannot be below it")
            same = lower.get(f.path.lower())
            if same and same != f.path:
                raise HTTPException(422, f"The repository has {same}. A name that differs only in capital letters is not allowed")
            if there.get(f.path) in ("120000", "160000"):
                raise HTTPException(422, f"{f.path} is a link in this repository, so it cannot be changed here")
            if f.text is None and not same:
                raise HTTPException(422, f"{f.path} is not in the base commit, so it cannot be deleted")
        gone = [f.path for f in files if f.text is None]
        kept = [f for f in files if f.text is not None]
        if gone:
            _git(place, "update-index", "--force-remove", "--", *gone, index=index, work=work, write=True)
        if kept:
            for i, f in enumerate(kept):
                (work / str(i)).write_bytes(f.text.encode())
            blobs = _git(place, "hash-object", "-w", "--no-filters", "--", *(str(work / str(i)) for i in range(len(kept))), write=True).split()
            entries = [word for f, blob in zip(kept, blobs, strict=True) for word in ("--cacheinfo", f"{there.get(f.path, '100644')},{blob},{f.path}")]
            put = _try(place, "update-index", "--add", *entries, index=index, write=True)
            if not put.ok:
                raise HTTPException(422, f"Git refused a file name. {put.output.strip()[-300:]}")
        tree = _git(place, "write-tree", index=index, write=True).strip()
        if tree == _git(place, "rev-parse", base + "^{tree}").strip():
            raise HTTPException(422, "These files change nothing")
        (work / "message").write_text(message, encoding="utf-8", newline="\n")
        commit = _git(place, "commit-tree", tree, "-p", base, "-F", str(work / "message"), write=True).strip()
        diff, capped = _diff(place, base, commit)
        if capped:
            raise HTTPException(422, "The diff is too large to read in full. Split the change")
        _git(place, "update-ref", f"refs/heads/{branch}", commit, "0" * 40, write=True)
        return commit, diff
    finally:
        shutil.rmtree(work, ignore_errors=True)


@router.post("/repositories/{repository_id}/changes", status_code=201)
def propose(repository_id: str, body: ChangeIn, db: DB) -> ChangeOut:
    repo = _row(db, Repository, repository_id, "Repository")

    def linked() -> list[dict]:
        _software(db, repo.project_id)
        rows = [db.get(Requirement, i) for i in dict.fromkeys(body.requirement_ids)]
        if any(not r or r.project_id != repo.project_id or r.status == "retired" for r in rows):
            raise HTTPException(422, "A requirement does not exist in this project or is retired")
        return [{"id": r.id, "key": r.key, "version": r.current_version} for r in rows]
    keys = ", ".join(r["key"] for r in linked())
    db.rollback()  # Git can take a while, so the database is not locked
    base = _commit(_here(repo) / ".git", body.base)
    ident = new_id()
    branch = f"dagsmith/{ident[:8]}"
    place = _hold(repo, base)
    with _writing:
        commit, diff = _build(place, base, branch, body.title + (f"\n\nRequirements: {keys}" if keys else "") + "\n", body.files)
    row = ChangeProposal(id=ident, project_id=repo.project_id, repository_id=repo.id, title=body.title, requirements=linked(), author=sdlc.actor(db),
                         files=[{"path": f.path, "action": "delete" if f.text is None else "write",
                                 "sha256": None if f.text is None else hashlib.sha256(f.text.encode()).hexdigest()} for f in body.files],
                         base_sha=base, commit_sha=commit, branch=branch, diff=diff)
    db.add(row)
    audit(db, "change.propose", SafetyClass.FILE_MODIFICATION, "ok", f"{row.title}: {commit} on {branch}, from {base}. Only in Dagsmith's own copy", repo.project_id)
    db.commit()
    return _change_out(db, row)


@router.get("/projects/{project_id}/changes")
def list_changes(project_id: str, db: DB) -> list[ChangeLine]:
    sdlc.project_or_404(db, project_id)
    rows = db.scalars(select(ChangeProposal).where(ChangeProposal.project_id == project_id).order_by(ChangeProposal.created_at.desc(), ChangeProposal.id))
    return [_change_out(db, r, ChangeLine) for r in rows]


@router.get("/changes/{change_id}")
def get_change(change_id: str, db: DB) -> ChangeOut:
    return _change_out(db, _row(db, ChangeProposal, change_id, "Change"))


def _step(db: Session, change_id: str, commit: str, *statuses: str) -> ChangeProposal:
    """The change, locked for this write. The commit must be the one the person saw, and the status one that allows the step."""
    row = _row(db, ChangeProposal, change_id, "Change")
    _software(db, row.project_id)
    if commit != row.commit_sha:
        raise HTTPException(409, "This is not the commit of this change. Load it again and read it before you decide")
    if row.status not in statuses:
        raise HTTPException(409, f"This change is {row.status}, so this step is not possible")
    return row


def _own_commit(db: Session, row: ChangeProposal) -> Path:
    """The own copy, where the branch must still be exactly the commit on record."""
    place = _copy(db.get(Repository, row.repository_id))
    found = _try(place, "rev-parse", "--verify", "--quiet", f"refs/heads/{row.branch}")
    if not found.ok or found.output.strip() != row.commit_sha:
        raise HTTPException(409, "Dagsmith's own copy no longer has this commit. Propose the change again")
    return place


@router.post("/changes/{change_id}/decision")
def decide(change_id: str, body: DecisionIn, db: DB) -> ChangeOut:
    row = _step(db, change_id, body.commit, "proposed")
    run = sdlc.newest_run(db, row.repository_id, row.commit_sha)
    tested = bool(run and run.state == "passed")
    if body.approve:
        _own_commit(db, row)
        if not tested and not body.accept_untested:
            raise HTTPException(409, f"The tests of this commit have not passed: {(run.state if run else 'not_executed').replace('_', ' ')}. "
                                     "Run them, or approve it untested and say why")
    row.status = "approved" if body.approve else "rejected"
    row.decided_by, row.decided_at, row.decision_reason = sdlc.actor(db), now(), body.reason
    row.decided_on_run = run.id if run else None
    row.accepted_untested = body.approve and not tested
    audit(db, "change.approve" if body.approve else "change.reject", SafetyClass.FILE_MODIFICATION, "ok",
          f"{row.commit_sha} by {row.decided_by}. Tests: {run.state if run else 'not_executed'}{', accepted without a pass' if row.accepted_untested else ''}. {body.reason}", row.project_id)
    db.commit()
    return _change_out(db, row)


@router.post("/changes/{change_id}/withdraw")
def withdraw(change_id: str, body: CommitIn, db: DB) -> ChangeOut:
    row = _step(db, change_id, body.commit, "proposed", "approved")
    row.status, row.withdrawn_at = "withdrawn", now()
    audit(db, "change.withdraw", SafetyClass.FILE_MODIFICATION, "ok", f"{row.commit_sha}: {row.title}", row.project_id)
    db.commit()
    return _change_out(db, row)


@router.post("/changes/{change_id}/apply")
def apply(change_id: str, body: CommitIn, db: DB) -> ChangeOut:
    """One new branch in your repository. Safe to retry if the exact approved branch was already created."""
    row = _step(db, change_id, body.commit, "approved")
    place, repo = _own_commit(db, row), db.get(Repository, row.repository_id)
    commit, base, ref = row.commit_sha, row.base_sha, f"refs/heads/{row.branch}"
    db.rollback()  # fetching can take a while. The status is checked again below
    git = _here(repo) / ".git"
    if not _try(git, "cat-file", "-e", base + "^{commit}").ok:
        raise HTTPException(409, "The commit this change started from is no longer in your repository")

    # A crash may happen after update-ref but before the database commit. Finish only
    # when the existing branch points at this exact approved commit; never move a branch.
    existing = _try(git, "rev-parse", "--verify", "--quiet", ref)
    if existing.ok and existing.output.strip() != commit:
        raise HTTPException(409, f"Your repository already has a branch {row.branch} at another commit. It was left alone")
    if not existing.ok:
        if _try(git, "symbolic-ref", "--quiet", "HEAD").output.strip() == ref:
            raise HTTPException(409, f"Your repository already has a branch {row.branch}")
        _git(git, "fetch", "--quiet", "--no-tags", "--no-write-fetch-head", "--no-recurse-submodules", str(place), ref, write=True, timeout=600)
        row = _step(db, change_id, body.commit, "approved")
        made = _try(git, "update-ref", ref, commit, "0" * 40, write=True)
        if not made.ok:
            # Another request may have created it between the check and update-ref.
            existing = _try(git, "rev-parse", "--verify", "--quiet", ref)
            if not existing.ok or existing.output.strip() != commit:
                raise HTTPException(409, f"The branch {row.branch} appeared with a different commit, so it was left alone")

    row = _step(db, change_id, body.commit, "approved")
    row.status, row.applied_at = "applied", now()
    audit(db, "change.apply", SafetyClass.FILE_MODIFICATION, "ok", f"New branch {row.branch} at {commit} in {repo.path}. Nothing was checked out or merged", row.project_id)
    # Do not delete the exact branch if this commit fails: a retry can safely finish the record.
    db.commit()
    return _change_out(db, row)

@router.post("/changes/{change_id}/revert")
def revert(change_id: str, body: CommitIn, db: DB) -> ChangeOut:
    """Takes the branch of an applied change away again, if it is still exactly that commit and is not checked out."""
    row = _step(db, change_id, body.commit, "applied")
    git, ref = _here(db.get(Repository, row.repository_id)) / ".git", f"refs/heads/{row.branch}"
    found = _try(git, "rev-parse", "--verify", "--quiet", ref)
    if not found.ok or found.output.strip() != row.commit_sha:
        raise HTTPException(409, f"The branch {row.branch} is gone or has other commits now, so it was left alone")
    if re.search(rf"^branch {re.escape(ref)}$", _git(git, "worktree", "list", "--porcelain"), re.M):
        raise HTTPException(409, f"The branch {row.branch} is checked out. Switch to another branch first")
    row.status, row.withdrawn_at = "withdrawn", now()
    audit(db, "change.revert", SafetyClass.FILE_MODIFICATION, "ok", f"Branch {row.branch} at {row.commit_sha} was deleted. What you merged from it stays", row.project_id)
    db.flush()
    _git(git, "update-ref", "-d", ref, row.commit_sha, write=True)
    db.commit()
    return _change_out(db, row)


# --- tests ---

class _Result(BaseModel):
    name: str = Field(max_length=1000)
    state: Literal["passed", "failed", "error", "skipped", "expected_failure", "not_run"]
    seconds: FiniteFloat = Field(ge=0)
    detail: str = Field(max_length=2000)


def _report(output: str, marker: str) -> list[dict] | None:
    """The report line of the runner. None when there is not exactly one that can be read."""
    lines = re.findall(rf"^{marker} (\S+)\r?$", output, re.M)
    try:
        packer = zlib.decompressobj()
        raw = packer.decompress(base64.b64decode(lines[0], validate=True), 5_000_000)
        rows = TypeAdapter(list[_Result]).validate_json(raw) if len(lines) == 1 and packer.eof else None
    except (IndexError, ValueError, zlib.error):
        return None
    return rows and [r.model_dump() | {"detail": redact(r.detail)} for r in rows]


def _judge(made: dict, rows: list[dict] | None, names: set[str], unseen: int) -> tuple[str, str]:
    """One state from the exit code and the report together."""
    if made["status"] == "refused":
        return "blocked", made["detail"]
    if made["status"] in ("timed_out", "out_of_memory") or made["exit_code"] is None:
        return "inconclusive", made["detail"]
    if rows is None:
        return "inconclusive", f"The tests ended with exit code {made['exit_code']} but without a readable result. They ended early or printed too much"
    bad = [r for r in rows if r["state"] in ("failed", "error")]
    left = [r for r in rows if r["state"] == "not_run"]
    if not rows and made["exit_code"] == 0 and not unseen:
        return "not_executed", "The test files hold no unittest test"
    if made["exit_code"] != (1 if bad or left else 0):
        return "inconclusive", f"The exit code {made['exit_code']} and the report do not agree"
    if len(rows) >= MAX_TESTS:
        return "inconclusive", f"There are more than {MAX_TESTS} tests, so the report is not complete"
    # A module that the project itself has is a mistake in the project, not something the box lacks.
    lacks = {r["name"]: m[1].split(".")[0] for r in bad if (m := re.search(r"ModuleNotFoundError: No module named '([\w.]+)'\s*$", r["detail"]))}
    lacks = {k: v for k, v in lacks.items() if v not in names}
    if bad and len(lacks) == len(bad):
        return "blocked", f"The box has only Python itself. These modules are missing: {', '.join(sorted(set(lacks.values())))[:300]}"
    if bad:
        return "failed", f"{len(bad)} of {len(rows)} tests failed"
    if left:
        return "inconclusive", f"{len(left)} of {len(rows)} tests did not run"
    if unseen:
        return "blocked", f"{unseen} tests, test classes or *_test.py files need pytest, which the box does not have. The others are listed below"
    passed = sum(r["state"] == "passed" for r in rows)
    if not passed:
        return "skipped", "Every test was skipped or expected to fail"
    return "passed", f"{passed} of {len(rows)} tests passed, the others were skipped or expected to fail" if passed < len(rows) else f"All {passed} tests passed"


def _counts(tests: list[dict]) -> dict[str, int]:
    return dict(Counter(t["state"] for t in tests)) | {"total": len(tests)}


def _test(db: Session, repo: Repository, commit: str, change_id: str | None) -> TestRunOut:
    kept = {"project_id": repo.project_id, "repository_id": repo.id, "change_id": change_id, "commit_sha": commit, "started_at": now()}
    _software(db, repo.project_id)
    db.rollback()  # a run can take minutes, so no transaction stays open
    place, work, marker = _hold(repo, commit), Path(tempfile.mkdtemp(prefix="dagsmith-tests-")), secrets.token_hex(16)
    made = {"image": "", "limits": sandbox.LIMITS | {"seconds": sandbox.TREE_SECONDS}, "seconds": 0.0, "exit_code": None, "output": "", "status": "", "command": []}
    digest, tests = "", []
    try:
        try:
            folder, digest, files = _export(place, commit, work)
            python = [n for n in files if re.search(r"(?:^|/)test[^/]*\.py$", n)]
            if python:
                made |= sandbox.run_tree(folder, marker)
                rows = _report(made["output"], marker)
                names = {part.removesuffix(".py") for n in files for part in n.split("/")}
                # pytest also collects *_test.py, which the runner does not look at. A failure in there must not hide behind a pass.
                unseen = sum(len(PYTEST_ONLY.findall(files[n].read_text("utf-8", "replace"))) for n in python) + sum(1 for n in files if n.endswith("_test.py") and n not in python)
                state, detail = _judge(made, rows, names, unseen)
                tests = rows or []
                if made["status"] != "refused":
                    others = sum(1 for n in files if TESTS.search(n) and not n.endswith(".py"))
                    note = f" {others} test files in other languages were not run." if others else ""
                    detail = f"{detail.rstrip('.')}.{note} {CAN_LIE}"
            elif any(n.split("/")[-1] == "package.json" for n in files):
                state, detail = "blocked", "The tests of this project need npm, which the box does not have. Nothing was run"
            else:
                state, detail = "not_executed", "No Python test file (test*.py) was found, so nothing was run"
        except Unfit as e:
            state, detail = "blocked", f"Nothing was run. {e}"
        except (OSError, tarfile.TarError) as e:
            state, detail = "blocked", f"Nothing was run. The files of the commit could not be written: {e}"
        except sandbox.Busy as e:
            raise HTTPException(409, str(e)) from e
    finally:
        shutil.rmtree(work, ignore_errors=True)
    output = re.sub(rf"^{marker} .*$", "", made["output"], flags=re.M).strip()
    sdlc.project_to_change(db, repo.project_id)
    row = TestRun(**kept, tree_sha256=digest, command=made["command"], image=made["image"], limits=made["limits"], seconds=made["seconds"], exit_code=made["exit_code"],
                  timed_out=made["status"] == "timed_out", state=state, detail=detail, output=output, tests=tests)
    db.add(row)
    db.flush()
    audit(db, "tests.run", SafetyClass.SOFTWARE_EXECUTION, {"passed": "ok", "failed": "failed"}.get(state, "note"), f"{commit}: {state}. {detail}. Run {row.id}", repo.project_id)
    db.commit()
    return _run_out(row)


def _run_out(row: TestRun, shape: type[TestRunLine] = TestRunOut):
    return _out(row, shape, counts=_counts(row.tests))


@router.post("/changes/{change_id}/test-runs", status_code=201)
def test_change(change_id: str, db: DB) -> TestRunOut:
    row = _row(db, ChangeProposal, change_id, "Change")
    _own_commit(db, row)
    return _test(db, db.get(Repository, row.repository_id), row.commit_sha, row.id)


@router.post("/repositories/{repository_id}/test-runs", status_code=201)
def test_repository(repository_id: str, body: RevisionIn, db: DB) -> TestRunOut:
    repo = _row(db, Repository, repository_id, "Repository")
    return _test(db, repo, _commit(_here(repo) / ".git", body.revision), None)


@router.get("/projects/{project_id}/test-runs")
def list_test_runs(project_id: str, db: DB, commit: str | None = None) -> list[TestRunLine]:
    sdlc.project_or_404(db, project_id)
    query = select(TestRun).where(TestRun.project_id == project_id).order_by(TestRun.started_at.desc(), TestRun.id.desc()).limit(200)
    return [_run_out(r, TestRunLine) for r in db.scalars(query.where(TestRun.commit_sha == commit) if commit else query)]


@router.get("/test-runs/{run_id}")
def get_test_run(run_id: str, db: DB) -> TestRunOut:
    return _run_out(_row(db, TestRun, run_id, "Test run"))


@router.get("/test-runs/{run_id}/junit.xml")
def junit(run_id: str, db: DB) -> Response:
    row = _row(db, TestRun, run_id, "Test run")

    def plain(text: str) -> str:  # XML has no way to write most control characters
        return re.sub("[^\t\n\r\x20-\ud7ff\ue000-\ufffd\U00010000-\U0010ffff]", "?", text)
    counts = Counter(t["state"] for t in row.tests)
    suite = ET.Element("testsuite", name=row.commit_sha, tests=str(len(row.tests)), failures=str(counts["failed"]), errors=str(counts["error"]),
                       skipped=str(counts["skipped"] + counts["expected_failure"] + counts["not_run"]), time=str(row.seconds), timestamp=row.started_at.strftime("%Y-%m-%dT%H:%M:%S"))
    facts = ET.SubElement(suite, "properties")
    for name, value in (("dagsmith.run", row.id), ("dagsmith.state", row.state), ("dagsmith.detail", row.detail), ("dagsmith.tree_sha256", row.tree_sha256), ("dagsmith.image", row.image)):
        ET.SubElement(facts, "property", name=name, value=plain(value))
    for t in row.tests:
        group, _, name = t["name"].rpartition(".")
        case = ET.SubElement(suite, "testcase", classname=plain(group), name=plain(name), time=str(t["seconds"]))
        if t["state"] != "passed":
            kind = {"failed": "failure", "error": "error"}.get(t["state"], "skipped")
            ET.SubElement(case, kind, message=t["state"].replace("_", " ")).text = plain(t["detail"])
    return Response(ET.tostring(suite, encoding="utf-8", xml_declaration=True), media_type="application/xml",
                    headers={"Content-Disposition": f'attachment; filename="test-run-{row.id}.xml"'})


# --- inspections ---

@router.post("/projects/{project_id}/inspections", status_code=201)
def inspect(project_id: str, body: InspectionIn, db: DB) -> InspectionOut:
    _software(db, project_id)
    req = db.get(Requirement, body.requirement_id)
    if not req or req.project_id != project_id or req.status == "retired":
        raise HTTPException(422, "The requirement does not exist in this project or is retired")
    if not db.scalar(select(ChangeProposal.id).where(ChangeProposal.project_id == project_id, ChangeProposal.commit_sha == body.commit)):
        raise HTTPException(422, "No change of this project has this commit")
    row = Inspection(project_id=project_id, requirement_id=req.id, requirement_version=req.current_version, commit_sha=body.commit, inspector=body.inspector,
                     passed=body.passed, note=body.note)
    db.add(row)
    audit(db, "sdlc.inspection", SafetyClass.READ_ONLY, "ok" if body.passed else "failed", f"{req.key} version {req.current_version} on {body.commit} by {body.inspector}: {body.note}", project_id)
    db.commit()
    return _out(row, InspectionOut)


@router.get("/projects/{project_id}/inspections")
def list_inspections(project_id: str, db: DB) -> list[InspectionOut]:
    sdlc.project_or_404(db, project_id)
    return [_out(r, InspectionOut) for r in db.scalars(select(Inspection).where(Inspection.project_id == project_id).order_by(Inspection.created_at.desc(), Inspection.id))]


# --- releases ---

def _release_folder(project: Project, version: str) -> Path:
    return projects.workspace(project) / "exports" / "releases" / version


def _hash(file: Path) -> str:
    with open(file, "rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def release_problem(db: Session, row: Release) -> str:
    """What is wrong with the files of a release. Empty when each still has its checksum."""
    folder = _release_folder(db.get(Project, row.project_id), row.version)
    for name, sha in row.files.items():
        try:
            if any(is_link(str(p)) for p in (folder.parent.parent, folder.parent, folder, folder / name)):
                return f"{name} is behind a link"
            if _hash(folder / name) != sha:
                return f"{name} was changed after the release"
        except OSError:
            return f"{name} is missing or cannot be read"
    return ""


def _release_out(db: Session, row: Release) -> ReleaseOut:
    problem = release_problem(db, row)
    return _out(row, ReleaseOut, folder=str(_release_folder(db.get(Project, row.project_id), row.version)), intact=not problem, problem=problem)


@router.post("/projects/{project_id}/releases", status_code=201)
def make_release(project_id: str, body: ReleaseIn, db: DB) -> ReleaseOut:
    def ready():
        project = _software(db, project_id)
        change = db.get(ChangeProposal, body.change_id) if body.change_id else db.scalar(
            select(ChangeProposal).where(ChangeProposal.project_id == project_id, ChangeProposal.commit_sha == body.commit, ChangeProposal.status == "applied"))
        if not change or change.project_id != project_id:
            raise HTTPException(404, "This project has no such applied change")
        if change.status != "applied":
            raise HTTPException(409, "Only an applied change can be released")
        gate = sdlc.passed_gate(db, project_id, "QA")
        if not gate or gate.inputs["commit"] != change.commit_sha:
            raise HTTPException(409, "The QA gate has not passed for this commit, or something changed since")
        folder = _release_folder(project, body.version)
        if db.scalar(select(Release.id).where(Release.project_id == project_id, Release.version == body.version)):
            raise HTTPException(409, f"Version {body.version} already has a release record. A release is never replaced")
        if folder.exists():
            raise HTTPException(409, f"An unrecorded release folder is in the way: {folder}. Move it yourself; Dagsmith will not delete or replace it")
        return project, change, gate, folder

    project, change, gate, folder = ready()
    commit, repo, slug = change.commit_sha, db.get(Repository, change.repository_id), project.slug
    db.rollback()  # packing takes a while. Everything is checked again below
    place = _hold(repo, commit)
    work = Path(tempfile.mkdtemp(prefix="release-", dir=config.DATA / "changes"))  # on the same drive, so the finished folder can be moved in one step
    moved = False
    try:
        name = f"{slug}-{body.version}.zip"
        try:
            _measure(place, commit)
        except Unfit as e:
            raise HTTPException(409, str(e)) from e
        _git(place, "archive", "--format=zip", f"--prefix={slug}-{body.version}/", f"--output={work / name}", commit, timeout=120)
        files = {name: _hash(work / name)}
        (work / f"{name}.sha256").write_text(f"{files[name]}  {name}\n", encoding="utf-8", newline="\n")
        tool = _git(place, "--version").strip()
        project, change, gate, folder = ready()
        run = db.get(TestRun, gate.inputs["run"]["id"])
        made_at = now()
        manifest = {"project": project.name, "version": body.version, "channel": body.channel, "commit": commit, "base": change.base_sha, "change": change.id, "source_zip_sha256": files[name],
                    "test_run": run.id, "qa_gate": gate.id, "requirements": [{k: r[k] for k in ("key", "version", "tests", "inspection")} for r in gate.inputs["requirements"]],
                    "created_at": sdlc.iso(made_at), "tools": {"git": tool, "python": platform.python_version(), "test_image": run.image}, "notes": body.notes,
                    "limits": "A package of source code on this computer. It was not built, uploaded or deployed"}
        (work / "manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8", newline="\n")
        files |= {n: _hash(work / n) for n in (f"{name}.sha256", "manifest.json")}
        if any(os.path.lexists(p) and is_link(str(p)) for p in (folder.parent.parent.parent, folder.parent.parent, folder.parent)):
            raise HTTPException(409, "The exports folder of the project is a link to another place, so nothing was written")
        folder.parent.mkdir(parents=True, exist_ok=True)
        with projects._saving:  # not in the middle of a backup or a saved revision
            os.replace(work, folder)
        moved = True
        row = Release(project_id=project_id, change_id=change.id, test_run_id=run.id, commit_sha=commit, version=body.version, channel=body.channel, notes=body.notes,
                      files=files, manifest=manifest, created_by=sdlc.actor(db), created_at=made_at)
        db.add(row)
        audit(db, "release.create", SafetyClass.FILE_MODIFICATION, "ok", f"{body.version} ({body.channel}) from {commit}, SHA-256 {files[name]}. Nothing was uploaded", project_id)
        db.commit()
    except Exception as e:
        if moved:
            shutil.rmtree(folder, ignore_errors=True)  # only the folder made a moment ago
        if isinstance(e, OSError):
            raise HTTPException(409, f"No release was made. {e}") from e
        raise
    finally:
        shutil.rmtree(work, ignore_errors=True)
    return _release_out(db, row)


@router.get("/projects/{project_id}/releases")
def list_releases(project_id: str, db: DB) -> list[ReleaseOut]:
    sdlc.project_or_404(db, project_id)
    return [_release_out(db, r) for r in db.scalars(select(Release).where(Release.project_id == project_id).order_by(Release.created_at.desc(), Release.id))]
