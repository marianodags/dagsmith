"""Git and file safety of project folders, with the real Git in temporary folders."""
import random
import subprocess
from pathlib import Path

import pytest

from dagsmith import config, projects
from dagsmith.db import Project
from dagsmith.safety import run_tool


def git(folder, *args):
    return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@localhost", *args], cwd=folder, capture_output=True, text=True, timeout=60)


def join(link: Path, target: Path):
    """A junction on Windows, which needs no special rights, and a symlink elsewhere."""
    if config.os.name == "nt":
        assert subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(target)], capture_output=True).returncode == 0
    else:
        link.symlink_to(target, target_is_directory=True)


@pytest.fixture
def p(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "PROJECTS", tmp_path / "parent/projects")
    project = Project(id="p", slug="p", name="P", description="", disciplines=[], status="IDEA")
    folder = projects.workspace(project)
    folder.mkdir(parents=True)
    projects._git(folder, "init", "-q")
    assert projects.save(project, "First") == "revision saved"
    return project


@pytest.fixture
def folder(p):
    return projects.workspace(p)


def test_a_project_without_its_own_git_never_commits_to_a_parent(p, folder, tmp_path):
    parent = tmp_path / "parent"
    git(parent, "init", "-q")
    git(parent, "commit", "--allow-empty", "-qm", "parent")
    (folder / ".git").rename(tmp_path / "moved")
    note = projects.save(p, "Second", {"research/a.txt": "kept"})
    assert "revision failed" in note and "no Git folder of its own" in note and (folder / "research/a.txt").read_text() == "kept"
    assert git(parent, "log", "--format=%s").stdout.split() == ["parent"] and not git(parent, "ls-files").stdout
    for make in (lambda: (folder / ".git").write_text(f"gitdir: {tmp_path / 'moved'}"), lambda: join(folder / ".git", tmp_path / "moved")):
        make()
        assert "no Git folder of its own" in projects.save(p, "Third")
        (folder / ".git").unlink() if (folder / ".git").is_file() else (folder / ".git").rmdir() if config.os.name == "nt" else (folder / ".git").unlink()


def test_an_ordinary_project_keeps_its_history_and_your_changes(p, folder):
    with (folder / ".git/config").open("a") as f:
        f.write('; a comment\n[remote "origin"] # mine\n\turl = "C:\\\\x y.git"\n\tfetch = +refs/heads/*:refs/remotes/origin/*\n[branch "main"]\n\tremote = origin\n\tvscode-merge-base = origin/main\n')
    (folder / "mine.txt").write_text("x")
    assert projects.save(p, "Second", {"research/a.txt": "a"}) == "revision saved"
    assert git(folder, "log", "--format=%s").stdout.splitlines() == ["Second", "Your changes", "First"]
    assert "worktree" not in (folder / ".git/config").read_text()


ATTACKS = ['[user][filter "a"] clean=CMD\n', '[user] x=1\n[filter "a"] clean=CMD\n', '[user]\n\tx = "\\\n"\n[filter "a"]\n\tclean = CMD\n', '[user]\r[filter "a"]\r\tclean = CMD\n',
           '[user][filter "a"]\n\tclean = CMD\n', '[user]\n\tx = 1 \\\n[core]\n[filter "a"]\n\tclean = CMD\n']


@pytest.mark.parametrize("attack", range(len(ATTACKS)))
def test_a_hidden_filter_never_runs(p, folder, tmp_path, attack):
    ran = tmp_path / "ran.txt"
    with (folder / ".git/config").open("a", newline="") as f:
        f.write(ATTACKS[attack].replace("CMD", f'"echo x > \'{ran.as_posix()}\'; cat"'))
    (folder / ".gitattributes").write_text("*.txt filter=a\n")
    (folder / "a.txt").write_text("a")
    assert "unusual Git setting" in projects.save(p, "Second") and not ran.exists()
    git(folder, "add", "-A")
    assert ran.exists()  # what Git does when it is started


def test_whatever_is_accepted_is_what_git_reads(folder):
    """Random files: if Dagsmith says a config is plain, Git's own reading of it holds nothing else."""
    dice, file, accepted = random.Random(7), folder / ".git/config", 0
    plain = ['[core]\n', '[user]\n', '[remote "x"]\n', '[branch "b"]\n', "bare = true\n", "url = y\n", "name = z\n"]
    parts = [*plain, *plain, '[core]', '[user]', '[remote "x"]', '[filter "a"]', '[include]', '[branch "a\\"]"]', "bare = true", "clean = x", "url = y",
             "promisor = true", "path = z", " ", "\t", "\n", "\n", "\n", "\r", "\r\n", "\\", "\\\n", '"', "#", ";", "=", "]", "\x0b", "\x85", "\u2028"]
    for _ in range(150):
        file.write_bytes("".join([dice.choice(plain[:4]), *dice.choices(parts, k=dice.randint(1, 6))]).encode())
        if projects._odd_setting(folder):
            continue
        r = subprocess.run(["git", "config", "--file", str(file), "--no-includes", "--name-only", "--list", "-z"], capture_output=True, timeout=30)
        names = r.stdout.decode().split("\0")[:-1] if r.returncode == 0 else []
        accepted += bool(names)
        for name in names:
            assert name.split(".")[0] in {"core", "user", "remote", "branch"} and not (name.startswith("remote.") and name.endswith("promisor")), file.read_bytes()
    assert accepted > 20


@pytest.mark.parametrize("name", ["commondir", "config.worktree", "objects/info/alternates"])
def test_git_folders_that_point_elsewhere_are_refused(p, folder, name):
    (folder / ".git" / name).write_text("../elsewhere")
    assert "unusual Git setting" in projects.save(p, "Second")


def test_a_repository_inside_the_project_cannot_run_a_program(p, folder, tmp_path):
    inner, ran = folder / "firmware/lib", tmp_path / "ran.txt"
    inner.mkdir(parents=True)
    git(inner, "init", "-q")
    (inner / "a.txt").write_text("1")
    git(inner, "add", "-A")
    git(inner, "commit", "-qm", "x")
    git(folder, "add", "-A")
    git(folder, "commit", "-qm", "with a library")
    with (inner / ".git/config").open("a") as f:
        f.write(f'[filter "a"]\n\tclean = "echo x > \'{ran.as_posix()}\'; cat"\n')
    (inner / ".gitattributes").write_text("* filter=a\n")
    (inner / "a.txt").write_text("2")
    assert "another Git repository" in projects.save(p, "Second") and not ran.exists()
    git(folder, "add", "-A")
    assert ran.exists()  # what Git does when it is started


@pytest.mark.parametrize("where", ["electronics", ".git/refs", ".git/objects/zz"])
def test_git_never_walks_through_a_link(p, folder, tmp_path, where):
    outside = tmp_path / "outside"
    outside.mkdir()
    if where == ".git/refs":
        (folder / where).rename(tmp_path / "old")
    join(folder / where, outside)
    (outside / "secret.txt").write_text("s")
    assert "a link to another place" in projects.save(p, "Second")
    assert "secret" not in git(folder, "ls-files").stdout


@pytest.mark.parametrize("name", ["electronics/x.json", "electronics/new/x.json"])
def test_nothing_is_written_through_a_link(p, folder, tmp_path, name):
    outside = tmp_path / "outside"
    outside.mkdir()
    join(folder / "electronics", outside)
    with pytest.raises(OSError, match="link to another place"):
        projects.save(p, "Second", {"a.txt": "a", name: "x"})
    assert not list(outside.iterdir()) and not (folder / "a.txt").exists()


def test_git_starts_with_its_place_spelled_out(p, folder, monkeypatch):
    seen = []
    monkeypatch.setattr(projects, "run_tool", lambda exe, args, **k: seen.append(args) or run_tool(exe, args, **k))
    projects.save(p, "Second")
    assert seen and all(f"--git-dir={folder / '.git'}" in a and f"--work-tree={folder}" in a for a in seen)


def test_your_changes_are_not_written_over_while_git_is_locked(p, folder):
    (folder / "software").mkdir()
    (folder / "software/note.txt").write_text("mine", encoding="utf-8")
    (folder / ".git/index.lock").touch()  # what a Git that was ended hard leaves behind
    with pytest.raises(OSError, match="index.lock"):
        projects.save(p, "Result", {"software/note.txt": "theirs"})
    assert (folder / "software/note.txt").read_text("utf-8") == "mine"
    (folder / ".git/index.lock").unlink()
    assert projects.save(p, "Result", {"software/note.txt": "theirs"}) == "revision saved"
    assert git(folder, "show", "HEAD~1:software/note.txt").stdout == "mine"


def test_missing_folders_are_no_error_in_the_file_list(p, folder):
    assert not (folder / "logs").exists()
    projects.save(p, "One", {"software/a.txt": "a"})
    assert list(projects.readable(p)) == ["software/a.txt"]


def test_a_project_that_could_not_be_made_leaves_no_folder(client, monkeypatch):
    def full(*_):
        raise OSError(28, "No space left on device")
    monkeypatch.setattr(projects.sdlc, "initialize", full)  # after Git made its read-only files
    r = client.post("/api/projects", json={"name": "Never"})
    assert r.status_code == 500 and "No space left" in r.json()["detail"]
    assert not list(config.PROJECTS.glob("never-*")) and client.get("/api/projects").json() == []
