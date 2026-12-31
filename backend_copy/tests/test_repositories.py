"""A software project from requirement to local release, with a real throwaway Git repository and a fake Docker.

The one test marked `live` runs the real sandbox and skips when Docker or the image is not here.
"""
import base64
import json
import os
import subprocess
import xml.etree.ElementTree as ET
import zipfile
import zlib
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import inspect, text

from dagsmith import config, db, repositories, sandbox, sdlc
from dagsmith.safety import ToolResult
from test_sandbox import EXITED_OK, FakeDocker, READY_IMAGE
from test_sdlc import baseline, evaluate, make, move

CALC = "def add(a, b):\n    return a + b\n"
TEST = "import unittest\nfrom calc import add\n\n\nclass T(unittest.TestCase):\n    def test_add(self):\n        self.assertEqual(add(2, 3), 5)\n"
NAME = "test_calc.T.test_add"


def git(folder, *args):
    done = subprocess.run(["git", "-c", "user.name=Me", "-c", "user.email=me@x", "-c", "core.autocrlf=false", *args], cwd=folder, capture_output=True, text=True, encoding="utf-8")
    assert done.returncode == 0, done.stderr
    return done.stdout.strip()


@pytest.fixture
def repo(tmp_path):
    folder = tmp_path / "my app"
    folder.mkdir()
    git(folder, "init", "-q", "-b", "main")
    (folder / "calc.py").write_text("def add(a, b):\n    return 0\n", newline="\n")
    (folder / "tests").mkdir()
    (folder / "tests/test_old.py").write_text("import unittest\n", newline="\n")
    git(folder, "add", "-A")
    git(folder, "commit", "-qm", "First")
    return folder


def packed(marker, tests):
    rows = [{"name": n, "state": s, "seconds": 0.1, "detail": d} for n, s, d in tests]
    return f"\n{marker} {base64.b64encode(zlib.compress(json.dumps(rows).encode())).decode()}\n"


@pytest.fixture
def box(monkeypatch):
    """A fake Docker. `box.tests` is what the runner reports and `box.code` how the container ends."""
    monkeypatch.setattr(sandbox.eda, "find", lambda _: type("C", (), {"status": "available", "path": "docker", "help": ""})())
    ok = ToolResult(exit_code=0, output="")

    class Box(FakeDocker):
        tests, code, forged = [(NAME, "passed", "")], 0, None
        seen = None

        def __call__(self, exe, args, *a, **k):
            if args[0] == "create":
                folder = args[args.index("--mount") + 1].split('src=')[1].split('"')[0]
                self.seen = {p.relative_to(folder).as_posix(): p.read_text("utf-8") for p in Path(folder).rglob("*") if p.is_file()}
                out = packed(args[-1], self.tests) if self.forged is None else self.forged(args[-1])
                self.scenario["start"] = ToolResult(exit_code=self.code, output=out)
                self.scenario["inspect"] = ToolResult(exit_code=0, output=EXITED_OK.output.replace('"ExitCode":0', f'"ExitCode":{self.code}'))
            return super().__call__(exe, args, *a, **k)
    docker = Box({"image": READY_IMAGE, "ps": ok, "create": ok, "rm": ok})
    monkeypatch.setattr(sandbox, "_docker", docker)
    return docker


def add(client, pid, folder):
    answer = client.post(f"/api/projects/{pid}/repositories", json={"path": str(folder)})
    assert answer.status_code == 201, answer.text
    return answer.json()


def propose(client, rid, files=None, **more):
    files = files or {"calc.py": CALC, "test_calc.py": TEST}
    return client.post(f"/api/repositories/{rid}/changes", json={"title": "Add numbers", "files": [{"path": p, "text": t} for p, t in files.items()]} | more)


def created_json(response):
    assert response.status_code == 201, f"{response.status_code}: {response.text}"
    return response.json()


def test_created_json_reports_failed_creation():
    import httpx

    response = httpx.Response(409, json={"detail": "Git could not do this"})
    with pytest.raises(AssertionError, match="409:.*Git could not do this"):
        created_json(response)
    assert created_json(httpx.Response(201, json={"id": "example"})) == {"id": "example"}


def test_repository_metadata_with_unicode_and_spaces(client, repo):
    folder = repo.rename(repo.with_name("café 工具"))
    (folder / "tests/test_é.py").write_text("import unittest\n", encoding="utf-8")
    git(folder, "add", "--", "tests/test_é.py")
    git(folder, "commit", "-qm", "Unicode filename")
    project_id = make(client)["id"]
    made = add(client, project_id, folder)
    assert made["name"] == "café 工具"
    assert "tests/test_é.py" in made["tests"]
    assert made["commits"][0]["subject"] == "Unicode filename"


def test_missing_git_reports_unavailable(monkeypatch, tmp_path):
    from fastapi import HTTPException

    monkeypatch.setattr(repositories.shutil, "which", lambda name: None)
    with pytest.raises(HTTPException) as error:
        repositories._try(tmp_path, "status")
    assert error.value.status_code == 409
    assert error.value.detail == "Git was not found on this computer"


def decide(client, change, **more):
    return client.post(f"/api/changes/{change['id']}/decision", json={"commit": change["commit_sha"], "approve": True} | more)


def step(client, change, what):
    return client.post(f"/api/changes/{change['id']}/{what}", json={"commit": change["commit_sha"]})


def snapshot(folder):
    """Everything of the owner that must never change: files, index, HEAD and branches."""
    return ({p.relative_to(folder).as_posix(): p.read_bytes() for p in folder.rglob("*") if p.is_file() and ".git" not in p.relative_to(folder).parts},
            (folder / ".git/index").read_bytes(), (folder / ".git/HEAD").read_bytes(), git(folder, "for-each-ref", "refs/heads/main"))


@pytest.fixture
def started(client, repo):
    pid = make(client)["id"]
    return pid, add(client, pid, repo)


# --- a look at a repository ---

def test_a_repository_is_only_read(client, repo):
    (repo / "calc.py").write_text("def add(a, b):\n    return 1  # password = hunter2222\n", newline="\n")
    (repo / "new.txt").write_text("x")
    before = snapshot(repo)
    pid = make(client)["id"]
    made = add(client, pid, repo)
    assert made["branch"] == "main" and made["head"] == git(repo, "rev-parse", "HEAD") and made["files_total"] == 2
    assert sorted((c["state"], c["path"]) for c in made["changed"]) == [("??", "new.txt"), ("M", "calc.py")]
    assert made["languages"] == [{"language": "Python", "files": 2}] and made["tests"] == ["tests/test_old.py"]
    assert made["commits"][0]["subject"] == "First" and made["branches"][0]["name"] == "main"
    diff = client.get(f"/api/repositories/{made['id']}/diff").json()
    assert "return 1" in diff["diff"] and "hunter2222" not in diff["diff"] and not diff["capped"]
    assert client.get(f"/api/repositories/{made['id']}").json()["head"] == made["head"]
    assert [r["id"] for r in client.get(f"/api/projects/{pid}/repositories").json()] == [made["id"]]
    assert snapshot(repo) == before
    assert client.post(f"/api/projects/{pid}/repositories", json={"path": str(repo)}).status_code == 409
    repo.rename(repo.with_name("moved"))
    assert "cannot be used now" in client.get(f"/api/repositories/{made['id']}").json()["problem"]
    assert client.get(f"/api/repositories/{made['id']}/diff").status_code == 409


def test_folders_that_may_not_be_added(client, repo, tmp_path):
    pid = make(client)["id"]
    own = config.DATA / "inner"
    own.mkdir(parents=True, exist_ok=True)
    git(own, "init", "-q")
    project = Path(client.get(f"/api/projects/{pid}").json()["folder"])
    bare = tmp_path / "worktree"
    bare.mkdir()
    (bare / ".git").write_text(f"gitdir: {repo / '.git'}")
    link = tmp_path / "link"
    if os.name == "nt":
        subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(repo)], check=True, capture_output=True)
    else:
        link.symlink_to(repo)
    for bad, why in ((own, "Dagsmith itself"), (project, "Dagsmith itself"), (bare, "no Git folder"), (tmp_path, "no Git folder"), (link, "a link"), (repo / "gone", "cannot be read"),
                     ("my app", "full path"), (r"\\server\share\x", "network"), ("//server/share", "network")):
        answer = client.post(f"/api/projects/{pid}/repositories", json={"path": str(bad)})
        assert answer.status_code == 422 and why in answer.json()["detail"], (bad, answer.text)
    engineering = client.post("/api/projects", json={"name": "Pump"}).json()["id"]
    assert client.post(f"/api/projects/{engineering}/repositories", json={"path": str(repo)}).status_code == 409


EVIL = ('[core]\n\tfsmonitor = "touch ran"\n', '[core]\n\thooksPath = x\n', '[filter "x"]\n\tclean = touch ran\n', '[diff "x"]\n\ttextconv = touch ran\n',
                                      '[include]\n\tpath = x\n', '[remote "o"]\n\tuploadpack = touch ran\n', '[core]\n\tworktree = /x\n')


def test_settings_that_could_run_a_program_stop_git(client, repo, monkeypatch):
    pid = make(client)["id"]
    known = add(client, pid, repo)
    plain = (repo / ".git/config").read_text()
    monkeypatch.setattr(repositories, "run_tool", lambda *a, **k: pytest.fail("git was started"))
    for settings in EVIL:
        (repo / ".git/config").write_text(plain + settings)
        assert "unusual setting" in client.post(f"/api/projects/{pid}/repositories", json={"path": str(repo)}).json()["detail"], settings
        assert "unusual setting" in client.get(f"/api/repositories/{known['id']}").json()["problem"]
        assert propose(client, known["id"]).status_code == 409
    (repo / ".git/config").write_text(plain)
    (repo / ".git/objects/info").mkdir(exist_ok=True)
    (repo / ".git/objects/info/alternates").write_text("x")
    assert "another place" in client.get(f"/api/repositories/{known['id']}").json()["problem"]


def test_hooks_and_attributes_of_a_repository_do_nothing(client, repo, box, tmp_path):
    """Hooks never run, and .gitattributes cannot leave a file out of a test run or hide a diff."""
    ran = (tmp_path / "ran").as_posix()
    for hook in ("reference-transaction", "post-checkout", "pre-auto-gc", "post-index-change"):
        (repo / ".git/hooks").mkdir(exist_ok=True)
        (repo / f".git/hooks/{hook}").write_text(f"#!/bin/sh\necho x >> '{ran}'\n", newline="\n")
        (repo / f".git/hooks/{hook}").chmod(0o755)
    pid = make(client)["id"]
    made = add(client, pid, repo)
    change = propose(client, made["id"], {".gitattributes": "test_calc.py export-ignore\n*.py -diff text eol=crlf\n", "calc.py": CALC, "test_calc.py": TEST}).json()
    assert "return a + b" in change["diff"]
    run = client.post(f"/api/changes/{change['id']}/test-runs").json()
    assert run["state"] == "passed" and box.seen["test_calc.py"] == TEST
    decide(client, change)
    assert step(client, change, "apply").json()["status"] == "applied" and step(client, change, "revert").json()["status"] == "withdrawn"
    assert not Path(ran).exists()


# --- changes ---

def test_a_change_is_tested_approved_applied_and_taken_back(client, repo, started, box):
    pid, made = started
    before = snapshot(repo)
    change = created_json(propose(client, made["id"]))
    assert change["base_sha"] == made["head"] and change["status"] == "proposed" and change["test_state"] == "not_executed" and change["branch"].startswith("dagsmith/")
    assert "+    return a + b" in change["diff"] and [f["action"] for f in change["files"]] == ["write", "write"]
    place = config.DATA / "changes" / f"{made['id']}.git"
    assert not (place / "objects/info/alternates").exists() and git(repo, "for-each-ref", "--format=%(refname)") == "refs/heads/main"

    assert decide(client, change).status_code == 409  # no tests yet
    assert decide(client, change, accept_untested=True).status_code == 422  # no reason
    assert step(client, change, "apply").status_code == 409  # not approved
    run = client.post(f"/api/changes/{change['id']}/test-runs").json()
    assert run["state"] == "passed" and run["commit_sha"] == change["commit_sha"] and run["counts"] == {"passed": 1, "total": 1}
    assert "could forge" in run["detail"] and run["command"][:2] == ["docker", "create"] and len(run["tree_sha256"]) == 64
    assert decide(client, change, commit=made["head"]).status_code == 409  # another commit
    approved = decide(client, change, reason="Read it").json()
    assert approved["status"] == "approved" and approved["decided_on_run"] == run["id"] and not approved["accepted_untested"]
    assert decide(client, change).status_code == 409  # the same approval a second time
    assert snapshot(repo) == before and git(repo, "for-each-ref", "--format=%(refname)") == "refs/heads/main"

    assert step(client, change | {"commit_sha": made["head"]}, "apply").status_code == 409
    assert step(client, change, "apply").json()["status"] == "applied"
    assert step(client, change, "apply").status_code == 409
    assert git(repo, "rev-parse", change["branch"]) == change["commit_sha"] and git(repo, "rev-parse", change["branch"] + "~1") == made["head"]
    assert snapshot(repo) == before and not (repo / ".git/FETCH_HEAD").exists()

    git(repo, "branch", "-f", change["branch"], "main")
    assert step(client, change, "revert").status_code == 409  # the branch moved
    git(repo, "branch", "-f", change["branch"], change["commit_sha"])
    git(repo, "checkout", "-q", change["branch"])
    assert step(client, change, "revert").status_code == 409  # checked out
    git(repo, "checkout", "-q", "main")
    assert step(client, change, "revert").json()["status"] == "withdrawn"
    assert git(repo, "for-each-ref", "--format=%(refname)") == "refs/heads/main"
    actions = [e["action"] for e in client.get(f"/api/events?project_id={pid}&limit=100").json()]
    assert {"repository.add", "change.propose", "tests.run", "change.approve", "change.apply", "change.revert"} <= set(actions)


def test_apply_finishes_an_exact_branch_left_by_a_crash(client, started, repo, box):
    _, made = started
    change = created_json(propose(client, made["id"]))
    run = client.post(f"/api/changes/{change['id']}/test-runs").json()
    assert run["state"] == "passed"
    assert decide(client, change, reason="Reviewed before simulated crash").json()["status"] == "approved"

    ref = f"refs/heads/{change['branch']}"
    # Reproduce the exact point after apply fetched Dagsmith's approved commit
    # into the owner's repository, but before it recorded the database state.
    own_copy = config.DATA / "changes" / f"{made['id']}.git"
    git(repo, "fetch", "--quiet", "--no-tags", "--no-write-fetch-head", "--no-recurse-submodules", str(own_copy), ref)
    git(repo, "update-ref", ref, change["commit_sha"], "0" * 40)

    result = step(client, change, "apply")
    assert result.status_code == 200, result.text
    assert result.json()["status"] == "applied"
    assert git(repo, "rev-parse", ref) == change["commit_sha"]


def test_apply_leaves_a_foreign_branch_untouched(client, started, repo, box):
    _, made = started
    change = created_json(propose(client, made["id"]))
    run = client.post(f"/api/changes/{change['id']}/test-runs").json()
    assert run["state"] == "passed"
    assert decide(client, change, reason="Reviewed").json()["status"] == "approved"

    ref = f"refs/heads/{change['branch']}"
    git(repo, "update-ref", ref, made["head"], "0" * 40)

    result = step(client, change, "apply")
    assert result.status_code == 409
    assert "different commit" in result.text or "another commit" in result.text
    assert git(repo, "rev-parse", ref) == made["head"]
    assert client.get(f"/api/changes/{change['id']}").json()["status"] == "approved"


def test_untested_reject_and_withdraw(client, started):
    _, made = started
    one, two, three = (propose(client, made["id"], title=t).json() for t in "abc")
    odd = decide(client, one, accept_untested=True, reason="Only a comment").json()
    assert odd["status"] == "approved" and odd["accepted_untested"] and odd["decision_reason"] == "Only a comment"
    assert decide(client, two, approve=False).json()["status"] == "rejected" and step(client, two, "withdraw").status_code == 409
    assert step(client, three, "withdraw").json()["status"] == "withdrawn" and decide(client, three, accept_untested=True, reason="x").status_code == 409


BAD_PATHS = ["../x.py", "/x.py", "a/../../x", "C:/x", "C:x", ".git/config", ".GIT/hooks/x", "a/.git/x", "git~1/x", "a\\b", "con", "aux.py", "a/com1.txt", "x.", "x ", "a//b", "",
                                  "a\u202eb.py", "a*b", "x:stream", "a\nb", "d/" * 13 + "x", "y" * 201]


def test_paths_that_leave_the_repository_are_refused(client, started):
    for path in BAD_PATHS:
        assert propose(client, started[1]["id"], {path: "x"}).status_code == 422, path


def test_files_that_do_not_fit_the_base_are_refused(client, repo, started):
    pid, made = started
    blob = subprocess.run(["git", "hash-object", "-w", "--stdin"], cwd=repo, input=b"C:/Windows", capture_output=True).stdout.decode().strip()
    git(repo, "update-index", "--add", "--cacheinfo", f"120000,{blob},way")
    (repo / "run.sh").write_text("x\n", newline="\n")
    git(repo, "add", "run.sh")
    git(repo, "update-index", "--chmod=+x", "run.sh")
    git(repo, "commit", "-qm", "A link")
    for files, why in (({"way/x.py": "x"}, "file or a link"), ({"WAY/x.py": "x"}, "file or a link"), ({"way": "x"}, "is a link"), ({"calc.py/x": "x"}, "file or a link"),
                       ({"Calc.py": "x"}, "capital"), ({"gone.py": None}, "not in the base"), ({"tests": "x"}, "refused"), ({"calc.py": "def add(a, b):\n    return 0\n"}, "change nothing"),
                       ({"a.py": "x\u202ey"}, "hidden"), ({"a.py": "x\ry"}, "hidden"), ({"a.py": "x" * 150_001}, "larger"), ({"a.py": "x", "A.py": "y"}, "twice"),
                       ({f"f{i}": "x" for i in range(51)}, "50")):
        answer = propose(client, made["id"], files)
        assert answer.status_code == 422 and why in answer.text, (files if len(files) < 9 else "many", answer.text)
    good = propose(client, made["id"], {"run.sh": "y\n", "calc.py": None, "app/[id]/page.tsx": "x\n"})
    assert good.status_code == 201 and "old mode" not in good.json()["diff"] and "deleted file" in good.json()["diff"]
    assert propose(client, made["id"], title="a\u202eb").status_code == 422
    assert propose(client, made["id"], base="nope").status_code == 409 and propose(client, made["id"], base="--all").status_code == 422
    assert client.get(f"/api/projects/{pid}/changes").json()[0]["id"] == good.json()["id"]


def test_apply_stops_when_the_branch_exists_or_the_base_is_gone(client, repo, started, tmp_path):
    _, made = started
    change = propose(client, made["id"]).json()
    decide(client, change, accept_untested=True, reason="x")
    git(repo, "branch", change["branch"])
    assert "already has a branch" in step(client, change, "apply").json()["detail"]
    git(repo, "branch", "-D", change["branch"])
    git(repo, "symbolic-ref", "HEAD", f"refs/heads/{change['branch']}")
    assert step(client, change, "apply").status_code == 409  # it would fill the branch you are on
    git(repo, "symbolic-ref", "HEAD", "refs/heads/main")
    (repo / ".git").rename(tmp_path / "old")
    git(repo, "init", "-q", "-b", "main")
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "Another history")
    assert "no longer in your repository" in step(client, change, "apply").json()["detail"]
    assert client.get(f"/api/changes/{change['id']}").json()["status"] == "approved"


# --- test runs ---

def test_a_run_of_a_revision_is_kept_as_it_was(client, repo, started, box):
    _, made = started
    box.tests, box.code = [("tests.A.x", "passed", ""), ("tests.A.y", "failed", "secret = abcd1234 \x01<"), ("tests.A.z", "skipped", "later")], 1
    run = created_json(client.post(f"/api/repositories/{made['id']}/test-runs", json={"revision": "main"}))
    assert run["state"] == "failed" and run["commit_sha"] == made["head"] and run["change_id"] is None and run["exit_code"] == 1
    assert "abcd1234" not in json.dumps(run) and box.seen["calc.py"] == "def add(a, b):\n    return 0\n"
    assert box.calls and "readonly" in " ".join(next(a for a in box.calls if a[0] == "create"))
    xml = client.get(f"/api/test-runs/{run['id']}/junit.xml")
    suite = ET.fromstring(xml.content)
    assert "attachment" in xml.headers["content-disposition"] and (suite.get("tests"), suite.get("failures"), suite.get("skipped")) == ("3", "1", "1")
    assert [c.get("name") for c in suite.iter("testcase")] == ["x", "y", "z"]
    assert client.get(f"/api/test-runs/{run['id']}").json() == run
    assert client.post(f"/api/repositories/{made['id']}/test-runs", json={"revision": "nope"}).status_code == 409
    assert client.post(f"/api/repositories/{made['id']}/test-runs", json={"revision": "--output=x"}).status_code == 422


GONE = "Traceback\nModuleNotFoundError: No module named 'pytest'"


REPORTS = [
    ([("a", "passed", "")], 1, "inconclusive"), ([("a", "failed", "")], 0, "inconclusive"), ([("a", "passed", ""), ("b", "not_run", "")], 1, "inconclusive"),
    ([("a", "skipped", ""), ("b", "expected_failure", "")], 0, "skipped"), ([("a", "error", GONE)], 1, "blocked"), ([("a", "error", GONE), ("b", "failed", "")], 1, "failed"),
    ([("a", "error", GONE.replace("pytest", "calc.x"))], 1, "failed"), ([], 0, "not_executed"), ([], 1, "inconclusive")]


def test_the_state_needs_the_exit_code_and_the_report(client, started, box):
    for box.tests, box.code, state in REPORTS:
        assert client.post(f"/api/repositories/{started[1]['id']}/test-runs", json={}).json()["state"] == state, box.tests


FORGED = [lambda m: "Ran 1 test in 0.0s\n\nOK\n", lambda m: packed("0" * 32, [("a", "passed", "")]), lambda m: packed(m, [("a", "passed", "")]) * 2,
                                    lambda m: f"\n{m} rubbish\n", lambda m: f"\n{m} {base64.b64encode(zlib.compress(b'0' * 6_000_000)).decode()}\n", lambda m: packed(m, [("a", "great", "")])]


def test_a_forged_or_broken_report_is_not_a_pass(client, started, box):
    for i, forged in enumerate(FORGED):
        box.forged = forged
        assert client.post(f"/api/repositories/{started[1]['id']}/test-runs", json={}).json()["state"] == "inconclusive", i


def test_what_the_box_cannot_run_is_said(client, repo, started, box, monkeypatch):
    _, made = started

    def state(files):
        change = propose(client, made["id"], files | {"calc.py": CALC}).json()
        run = client.post(f"/api/changes/{change['id']}/test-runs").json()
        return run["state"], run["detail"]
    assert state({"test_p.py": "def test_x():\n    assert 1\n"})[0] == "blocked"  # the box passed, but pytest tests were left out
    assert state({"calc_test.py": TEST})[0] == "blocked"  # the runner looks at test*.py only
    box.calls.clear()
    assert state({"tests/test_old.py": None})[0] == "not_executed"
    assert "npm" in state({"tests/test_old.py": None, "package.json": "{}"})[1] and not box.calls
    box.scenario["image"] = ToolResult(exit_code=1, output="No such image: x")
    assert state({"x": "y"})[0] == "blocked"
    monkeypatch.setattr(sandbox, "run_tree", lambda *a: (_ for _ in ()).throw(sandbox.Busy("busy")))
    assert client.post(f"/api/repositories/{made['id']}/test-runs", json={}).status_code == 409


ODD_NAMES = [("120000", "way", "link"), ("100644", "aux.py", "invalid path"), ("100644", "CALC.py", "capital")]


def test_an_export_is_checked_before_anything_is_written(client, repo, started, box):
    blob = git(repo, "rev-parse", "HEAD:calc.py")
    for mode, name, why in ODD_NAMES:
        git(repo, "read-tree", "main")
        git(repo, "-c", "core.protectNTFS=false", "-c", "core.ignorecase=false", "update-index", "--add", "--cacheinfo", f"{mode},{blob},{name}")
        git(repo, "update-ref", "refs/heads/odd", git(repo, "commit-tree", "-m", "Odd", git(repo, "-c", "core.protectNTFS=false", "write-tree")))
        run = client.post(f"/api/repositories/{started[1]['id']}/test-runs", json={"revision": "odd"}).json()
        assert run["state"] == "blocked" and why in run["detail"] and not box.calls, run


# --- the whole way ---

def to_stage(client, pid, stage):
    return [s for s in client.get(f"/api/projects/{pid}/sdlc").json()["stages"] if s["stage_code"] == stage][-1]


def gate(client, visit, **more):
    return evaluate(client, visit, **more).json()


def link(client, pid, run, req, test=NAME, **more):
    return client.post(f"/api/projects/{pid}/trace-links", json={"from_type": "test_run", "from_id": run["id"], "to_type": "requirement", "to_id": req["id"],
                                                                "link_type": "verifies", "test_name": test} | more)


def verified(client, pid):
    return client.get(f"/api/projects/{pid}/sdlc").json()["summary"]["verified_requirements"]


@pytest.fixture
def tested(client, repo, box):
    """A project in QA, with an applied change that passed its tests."""
    pid, first, req = baseline(client)
    made = add(client, pid, repo)
    planning = move(client, first, "forward", "PLANNING").json()
    assert gate(client, planning)["latest_gate"]["outcome"] == "failed"
    adr = client.post(f"/api/projects/{pid}/adrs", json={"title": "Plain Python", "context": "c", "decision": "d", "consequences": "e"}).json()
    client.post(f"/api/adrs/{adr['id']}/decide", json={"accept": True})
    assert gate(client, planning, approve=False)["latest_gate"]["outcome"] == "pending"
    planning = gate(client, planning)
    assert planning["status"] == "passed"
    development = move(client, planning, "forward", "DEVELOPMENT").json()
    change = created_json(propose(client, made["id"], requirement_ids=[req["id"]]))
    assert change["requirements"] == [{"id": req["id"], "key": "REQ-001", "version": 1}]
    assert gate(client, development)["latest_gate"]["outcome"] == "failed"
    run = client.post(f"/api/changes/{change['id']}/test-runs").json()
    decide(client, change)
    assert gate(client, development)["latest_gate"]["outcome"] == "failed"  # not applied
    step(client, change, "apply")
    development = gate(client, development)
    assert development["status"] == "passed"
    return pid, made, req, change, run, move(client, development, "forward", "QA").json()


def release(client, pid, change, **more):
    return client.post(f"/api/projects/{pid}/releases", json={"change_id": change["id"], "version": "1.0.0", "channel": "dev", "notes": "First"} | more)


def test_from_requirement_to_release(client, repo, tested, box):
    pid, made, req, change, run, qa = tested
    failed = gate(client, qa)["latest_gate"]
    assert failed["outcome"] == "failed" and "REQ-001" in failed["reason"] and verified(client, pid) == 0
    assert link(client, pid, run, req, "no.such.test").status_code == 422 and link(client, pid, run, req, None).status_code == 422
    made_link = link(client, pid, run, req)
    assert made_link.status_code == 201 and made_link.json()["test_name"] == NAME and link(client, pid, run, req).status_code == 409
    assert verified(client, pid) == 1
    assert release(client, pid, change).status_code == 409  # QA has not passed
    qa = gate(client, qa)
    assert qa["status"] == "passed" and qa["latest_gate"]["inputs"]["commit"] == change["commit_sha"]

    assert release(client, pid, change, channel="stable").status_code == 422
    assert release(client, pid, change, version="1.0").status_code == 422 and release(client, pid, change, version="../1.0.0").status_code == 422
    building = move(client, qa, "forward", "BUILD_RELEASE").json()
    assert gate(client, building)["latest_gate"]["outcome"] == "failed"
    assert release(client, pid, change, version="1.0.0-rc.1", channel="stable", confirm_stable=True).status_code == 422
    done = release(client, pid, change, channel="stable", confirm_stable=True).json()
    assert done["intact"] and done["manifest"]["test_run"] == run["id"] and done["manifest"]["requirements"][0]["tests"] == [NAME]
    folder = Path(done["folder"])
    assert folder.is_relative_to(config.PROJECTS) and folder.parts[-3:-1] == ("exports", "releases")
    zipped, = folder.glob("*.zip")
    assert (folder / f"{zipped.name}.sha256").read_text() == f"{repositories._hash(zipped)}  {zipped.name}\n"
    with zipfile.ZipFile(zipped) as z:
        assert z.read(f"{zipped.stem}/calc.py").decode() == CALC
    assert not list((config.DATA / "changes").glob("release-*"))
    assert release(client, pid, change).status_code == 409  # the version exists
    building = gate(client, building)
    assert building["status"] == "passed" and not building["gate_stale"]

    zipped.write_bytes(zipped.read_bytes() + b"x")
    (listed,) = client.get(f"/api/projects/{pid}/releases").json()
    assert not listed["intact"] and "was changed" in listed["problem"] and to_stage(client, pid, "BUILD_RELEASE")["gate_stale"]
    assert not [path for path in client.app.openapi()["paths"] if "deploy" in path or "push" in path]


def test_orphaned_release_folder_is_reported_and_never_deleted(client, tested):
    pid, made, req, change, run, qa = tested
    assert link(client, pid, run, req).status_code == 201
    assert gate(client, qa)["status"] == "passed"

    project_folder = Path(client.get(f"/api/projects/{pid}").json()["folder"])
    orphan = project_folder / "exports" / "releases" / "1.0.0"
    orphan.mkdir(parents=True)
    marker = orphan / "owner-note.txt"
    marker.write_text("leave this folder alone", encoding="utf-8")

    response = release(client, pid, change)
    assert response.status_code == 409
    detail = response.json()["detail"]
    assert "unrecorded release folder" in detail and "Move it yourself" in detail
    reported_path = detail.split("in the way: ", 1)[1].split(". Move it yourself", 1)[0]
    # Windows may report an 8.3 alias; compare filesystem identity, not spelling.
    assert Path(reported_path).samefile(orphan)
    assert marker.read_text(encoding="utf-8") == "leave this folder alone"


@pytest.mark.parametrize("what", ["run", "requirement", "change", "link"])
def test_qa_is_stale_when_its_evidence_changes(client, tested, box, what):
    pid, made, req, change, run, qa = tested
    linked = link(client, pid, run, req).json()
    assert gate(client, qa)["status"] == "passed"
    if what == "run":  # the newest run counts, not the best one
        box.tests, box.code = [(NAME, "failed", "")], 1
        client.post(f"/api/changes/{change['id']}/test-runs")
    elif what == "requirement":
        client.patch(f"/api/requirements/{req['id']}", json={"description": "Something else"})
    elif what == "link":
        client.post(f"/api/trace-links/{linked['id']}/retire", json={"reason": "wrong"})
    else:
        newer = propose(client, made["id"], {"calc.py": CALC + "\n"}).json()
        assert to_stage(client, pid, "DEVELOPMENT")["gate_stale"]
        decide(client, newer, accept_untested=True, reason="x")
        step(client, newer, "apply")
    assert to_stage(client, pid, "QA")["gate_stale"] and verified(client, pid) == 0
    assert release(client, pid, change).status_code == 409


def test_an_inspection_counts_for_one_commit_and_one_version(client, tested):
    pid, _, req, change, _, qa = tested
    seen = {"requirement_id": req["id"], "commit": change["commit_sha"], "inspector": "Sam", "passed": True, "note": "Watched the pump start"}
    url = f"/api/projects/{pid}/inspections"
    assert client.post(url, json=seen | {"inspector": " "}).status_code == 422 and client.post(url, json=seen | {"note": ""}).status_code == 422
    assert client.post(url, json=seen | {"commit": "0" * 40}).status_code == 422
    assert client.post(url, json=seen).status_code == 201 and verified(client, pid) == 0  # only tests count there
    assert gate(client, qa)["status"] == "passed"
    client.post(url, json=seen | {"passed": False, "note": "It stopped"})
    assert to_stage(client, pid, "QA")["gate_stale"] and len(client.get(url).json()) == 2


def test_criteria_verify_a_requirement_only_together(client, tested):
    pid, _, req, _, run, _ = tested
    both = client.post(f"/api/requirements/{req['id']}/acceptance-criteria", json={"text": "It stops too"}).json()["acceptance_criteria"]
    for i, c in enumerate(both):
        assert verified(client, pid) == 0
        assert link(client, pid, run, c, to_type="acceptance_criterion").status_code == 201
    assert verified(client, pid) == 1


def test_a_project_cannot_use_the_work_of_another(client, repo, tested):
    pid, made, req, change, run, qa = tested
    link(client, pid, run, req)
    gate(client, qa)
    other = make(client, name="Other")["id"]
    theirs = client.post(f"/api/projects/{other}/requirements", json={"title": "x", "description": "y"}).json()
    assert propose(client, made["id"], requirement_ids=[theirs["id"]]).status_code == 422
    assert link(client, other, run, theirs).status_code == 422 and link(client, pid, run, theirs).status_code == 422
    assert release(client, other, change).status_code == 404 and release(client, other, change, change_id=None, commit=change["commit_sha"]).status_code == 404
    assert client.post(f"/api/projects/{other}/inspections", json={"requirement_id": theirs["id"], "commit": change["commit_sha"], "inspector": "S", "passed": True, "note": "n"}).status_code == 422
    for what in ("repositories", "changes", "test-runs", "releases", "inspections"):
        assert client.get(f"/api/projects/{other}/{what}").json() == []
    client.patch(f"/api/projects/{pid}", json={"status": "ARCHIVED"})
    assert propose(client, made["id"]).status_code == 409 and release(client, pid, change).status_code == 409 and step(client, change, "revert").status_code == 409


def test_a_release_that_cannot_be_kept_leaves_nothing(client, tested, monkeypatch):
    pid, _, req, change, run, qa = tested
    link(client, pid, run, req)
    gate(client, qa)
    exports = Path(client.get(f"/api/projects/{pid}").json()["folder"]) / "exports/releases"
    moved = []

    def full(*a, **k):
        raise OSError("disk full")

    def late(*a, **k):  # the files are in place, then the record cannot be written
        moved.append((exports / "1.0.0/manifest.json").is_file())
        raise OSError("disk full")
    for place, name, broken in ((Path, "write_text", full), (os, "replace", full), (repositories, "audit", late)):
        with monkeypatch.context() as m:
            m.setattr(place, name, broken)
            failed = release(client, pid, change)
        assert failed.status_code == 409 and "disk full" in failed.json()["detail"], name
        assert not list(exports.glob("*")) and not list((config.DATA / "changes").glob("release-*"))
        assert client.get(f"/api/projects/{pid}/releases").json() == []
    assert moved == [True]
    assert release(client, pid, change).status_code == 201


def test_a_key_is_not_kept_as_an_inspector(client, started):
    pid, made = started
    change = created_json(propose(client, made["id"]))
    req = client.post(f"/api/projects/{pid}/requirements", json={"title": "x", "description": "y"}).json()
    r = client.post(f"/api/projects/{pid}/inspections", json={"requirement_id": req["id"], "commit": change["commit_sha"], "inspector": "sk-abcdefgh12345", "passed": True, "note": "n"})
    assert r.status_code == 422 and "looks like a key" in r.text


def test_migration_0012_adds_tables_and_keeps_rows(tmp_path):
    engine = db.make_engine(f"sqlite:///{(tmp_path / 'old.db').as_posix()}")
    cfg = Config()
    cfg.set_main_option("script_location", str(Path(db.__file__).parent / "migrations").replace("%", "%%"))
    with engine.begin() as conn:
        cfg.attributes["connection"] = conn
        command.upgrade(cfg, "0011")
        conn.execute(text("INSERT INTO projects (id, slug, name, description, status, disciplines, created_at, updated_at, lifecycle_type, project_type) "
                          "VALUES ('p', 'p', 'App', '', 'IDEA', '[]', '2026-01-01', '2026-01-01', 'software', 'web_app')"))
        conn.execute(text("INSERT INTO trace_links (id, project_id, from_type, from_id, to_type, to_id, link_type, creator, created_at, retired_reason) "
                          "VALUES ('l', 'p', 'user_story', 's', 'requirement', 'r', 'satisfies', 'me', '2026-01-01', '')"))
        before = {n: s for n, s in conn.execute(text("SELECT name, sql FROM sqlite_master WHERE type = 'table'"))}
    db.migrate(engine)
    with engine.connect() as conn:
        after = {n: s for n, s in conn.execute(text("SELECT name, sql FROM sqlite_master WHERE type = 'table'"))}
        assert {n: after[n] for n in before} == before  # no old table was rebuilt
        assert conn.execute(text("SELECT count(*) FROM trace_links")).scalar() == 1
    assert {"repositories", "change_proposals", "test_runs", "trace_link_tests", "inspections", "risk_decisions", "releases"} <= set(inspect(engine).get_table_names())
    engine.dispose()


# --- live: the real sandbox ---

@pytest.mark.live
def test_live_the_real_box_runs_the_tests_of_a_commit(client, started):
    if not sandbox.status()["ready"]:
        pytest.skip("Docker or the sandbox image is not here")
    _, made = started
    more = ("import os, socket, unittest\nfrom calc import add\n\n\nclass T(unittest.TestCase):\n    def test_add(self):\n        self.assertEqual(add(2, 3), 5)\n"
            "    def test_closed(self):\n        with self.assertRaises(OSError):\n            open('/in/x', 'w')\n        with self.assertRaises(OSError):\n"
            "            socket.create_connection(('1.1.1.1', 53), 2)\n\n\n@unittest.skip('later')\nclass Later(unittest.TestCase):\n    def test_x(self):\n        pass\n")
    change = propose(client, made["id"], {"calc.py": CALC, "tests/test_new.py": more}).json()
    run = client.post(f"/api/changes/{change['id']}/test-runs").json()
    assert run["state"] == "passed", run
    assert {t["name"]: t["state"] for t in run["tests"]} == {"test_new.T.test_add": "passed", "test_new.T.test_closed": "passed", "test_new.Later.test_x": "skipped"}
    assert run["image"].startswith("sha256:") and run["exit_code"] == 0 and run["seconds"] > 0

    lie = propose(client, made["id"], {"test_lie.py": "import os\nprint('Ran 9 tests in 0.1s\\n\\nOK', flush=True)\nos._exit(0)\n"}).json()
    assert client.post(f"/api/changes/{lie['id']}/test-runs").json()["state"] == "inconclusive"
    wrong = propose(client, made["id"], {"test_calc.py": TEST}).json()  # add() still returns 0
    run = client.post(f"/api/changes/{wrong['id']}/test-runs").json()
    assert run["state"] == "failed" and "0 != 5" in run["tests"][0]["detail"]
    lacks = propose(client, made["id"], {"pkg/__init__.py": "", "pkg/test_p.py": "import pytest\n"}).json()
    run = client.post(f"/api/changes/{lacks['id']}/test-runs").json()
    assert run["state"] == "blocked" and "pytest" in run["detail"]


def test_an_unused_repository_can_be_unlinked_without_touching_its_folder(client, repo):
    project = make(client)
    linked = add(client, project["id"], repo)
    before = git(repo, "rev-parse", "HEAD")
    response = client.delete(f"/api/repositories/{linked['id']}")
    assert response.status_code == 204, response.text
    assert repo.is_dir() and git(repo, "rev-parse", "HEAD") == before
    assert client.get(f"/api/projects/{project['id']}/repositories").json() == []


def test_a_repository_with_change_history_cannot_be_unlinked(client, repo):
    project = make(client)
    linked = add(client, project["id"], repo)
    change = created_json(propose(client, linked["id"]))
    response = client.delete(f"/api/repositories/{linked['id']}")
    assert response.status_code == 409 and "history" in response.text.lower()
    assert repo.is_dir() and git(repo, "rev-parse", "HEAD")
    assert client.get(f"/api/changes/{change['id']}").status_code == 200


def test_repositories_report_history_outside_the_200_newest_test_runs(client, repo, tmp_path, dbs):
    project = make(client)
    linked = add(client, project["id"], repo)
    other_folder = tmp_path / "other"
    other_folder.mkdir()
    git(other_folder, "init", "-q", "-b", "main")
    (other_folder / "app.py").write_text("value = 0\n", encoding="utf-8")
    git(other_folder, "add", "-A")
    git(other_folder, "commit", "-qm", "First")
    other = add(client, project["id"], other_folder)
    now = datetime.now(timezone.utc)
    common = {"project_id": project["id"], "change_id": None, "commit_sha": "a" * 40, "tree_sha256": "", "command": [], "image": "",
              "limits": {}, "seconds": 0.0, "exit_code": 0, "timed_out": False, "state": "passed", "detail": "", "output": "", "tests": []}
    dbs.add_all([db.TestRun(id=f"new{i:03d}", repository_id=other["id"], started_at=now + timedelta(seconds=i), **common) for i in range(200)])
    dbs.add(db.TestRun(id="old", repository_id=linked["id"], started_at=now - timedelta(days=1), **common))
    dbs.commit()
    runs = client.get(f"/api/projects/{project['id']}/test-runs").json()
    assert len(runs) == 200 and all(run["repository_id"] == other["id"] for run in runs)
    listed = {item["id"]: item for item in client.get(f"/api/projects/{project['id']}/repositories").json()}
    assert listed[linked["id"]]["has_history"] is True
    assert client.delete(f"/api/repositories/{linked['id']}").status_code == 409
