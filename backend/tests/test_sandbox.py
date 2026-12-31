"""The sandbox that runs code written by a model or a person, never on this computer itself.

Unit tests use a fake docker and never touch Docker. The live tests, marked `live`, run the real image and skip cleanly when Docker or the image is missing.
They are kept short with a small time limit, so the whole file stays well under a minute.
"""
import re
import socket

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from dagsmith import base, code_lab, db, providers, sandbox
from dagsmith.safety import OUTPUT_LIMIT, ToolResult

GOOD = {"main.py": "def add(a, b):\n    return a + b\n\n\nif __name__ == '__main__':\n    print(add(2, 3))\n",
        "test_main.py": "import unittest\nfrom main import add\n\n\nclass T(unittest.TestCase):\n    def test_add(self):\n        self.assertEqual(add(2, 3), 5)\n"}


# --- files that may not run (no Docker needed) ---

@pytest.mark.parametrize("files,why", [
    ({"main.py": "x=1", "../evil.py": "x=1"}, "not allowed"),
    ({"main.py": "x=1", "C:x.py": "x=1"}, "not allowed"),
    ({"main.py": "x=1", "CON.py": "x=1"}, "not allowed"),
    ({"main.py": "x=1", "Main.py": "x=1"}, "not allowed"),
    ({"main.py": "x=1", "a.exe": "x=1"}, "not allowed"),
    ({"helper.py": "x=1"}, "main.py is missing"),
    ({"main.py": "x=1\n" * 40_000}, "larger"),
    ({f"f{i}.py": "x=1" for i in range(13)} | {"main.py": "x=1"}, "1 to 12"),
    ({"main.py": "def f(:\n    pass\n"}, "not correct Python"),
    ({"main.py": "print('a')\x00"}, "hidden control character"),
    ({"main.py": "print('a')\u200b"}, "hidden control character"),
    ({"main.py": "print('a')\u2060"}, "hidden control character"),
    ({"main.py": "print('a')\U000e0061"}, "hidden control character"),
])
def test_bad_files_are_refused_with_a_reason(files, why):
    with pytest.raises(sandbox.Refused) as e:
        sandbox.check(files)
    assert why in str(e.value)


def test_check_normalises_line_ends_and_keeps_good_files():
    out = sandbox.check({"main.py": "a = 1\r\nb = 2\r"})
    assert out == {"main.py": "a = 1\nb = 2\n"}

def test_sandbox_keeps_joiners_used_by_emoji_and_languages():
    text = "print('👩‍💻 می‌خواهم')"
    assert sandbox.check({"main.py": text})["main.py"].strip() == text


# --- a fake docker: it records every call and answers from a script ---

class FakeDocker:
    def __init__(self, scenario):
        self.scenario, self.calls = scenario, []

    def __call__(self, exe, args, timeout=30, safety_class=None):
        self.calls.append(args)
        verb = next((a for a in args if a in ("image", "ps", "create", "start", "inspect", "rm")), args[0])
        answer = self.scenario.get(verb, ToolResult(exit_code=0, output=""))
        return answer() if callable(answer) else answer


READY_IMAGE = ToolResult(exit_code=0, output="sha256:" + "a" * 64 + " linux {}")
EXITED_OK = ToolResult(exit_code=0, output='{"Status":"exited","ExitCode":0,"OOMKilled":false,"Error":""}')


@pytest.fixture
def fake(monkeypatch):
    """Docker is 'available', the image is here, and a program exits 0. Tests change parts of this."""
    cap = type("C", (), {"status": "available", "path": "docker", "help": ""})()
    monkeypatch.setattr(sandbox.eda, "find", lambda _id: cap)
    scenario = {"image": READY_IMAGE, "ps": ToolResult(exit_code=0, output=""), "create": ToolResult(exit_code=0, output="cid"),
                "start": ToolResult(exit_code=0, output="done"), "inspect": EXITED_OK, "rm": ToolResult(exit_code=0, output="")}
    docker = FakeDocker(scenario)
    monkeypatch.setattr(sandbox, "_docker", docker)
    return docker


def _create_args(docker):
    return next(a for a in docker.calls if a and a[0] == "create")


def test_the_container_is_locked_down(fake):
    sandbox.run(GOOD, "program")
    args = _create_args(fake)
    line = " ".join(args)
    for flag in ("--pull=never", "--network none", "--ipc none", "--init", "--read-only", "--cap-drop ALL",
                 "--security-opt no-new-privileges", "--user 65534:65534", "--pids-limit 64", "--log-driver none",
                 "--tmpfs /tmp:size=64m,noexec,nosuid,nodev", "--entrypoint python3"):
        assert flag in line, flag
    assert args[args.index("--memory") + 1] == args[args.index("--memory-swap") + 1] == "512m"
    assert re.fullmatch(r"dagsmith-[0-9a-f]{32}", args[args.index("--name") + 1])
    assert sandbox.LABEL in args and "readonly" in args[args.index("--mount") + 1]
    assert args[-4:] == ["-I", "-u", "-c", sandbox.START["program"]]


def test_a_finished_run_removes_its_own_container(fake):
    out = sandbox.run(GOOD, "program")
    name = _create_args(fake)[_create_args(fake).index("--name") + 1]
    assert out["status"] == "ran" and ["rm", "--force", name] in fake.calls


def test_a_timed_out_run_is_still_removed(fake):
    fake.scenario["start"] = ToolResult(exit_code=None, output="", timed_out=True)
    out = sandbox.run(GOOD, "program", seconds=5)
    assert out["status"] == "timed_out" and any(a[:2] == ["rm", "--force"] for a in fake.calls)


def test_an_error_mid_run_is_still_removed(fake):
    def boom():
        if boom.first:
            boom.first = False
            raise OSError("docker went away")
        return ToolResult(exit_code=0, output="")
    boom.first = True
    fake.scenario["start"] = boom
    out = sandbox.run(GOOD, "program")
    assert out["status"] in ("failed", "refused") and any(a[:2] == ["rm", "--force"] for a in fake.calls)


def test_out_of_memory_is_read_from_dockers_record_not_the_output(fake):
    fake.scenario["start"] = ToolResult(exit_code=0, output="killed")  # the text lies; the record decides
    fake.scenario["inspect"] = ToolResult(exit_code=0, output='{"Status":"exited","ExitCode":137,"OOMKilled":true,"Error":""}')
    assert sandbox.run(GOOD, "program")["status"] == "out_of_memory"


def test_passing_tests_are_counted_from_dockers_output(fake):
    fake.scenario["start"] = ToolResult(exit_code=0, output="test_add ... ok\nRan 1 test in 0.0s\n\nOK\n")
    out = sandbox.run(GOOD, "tests")
    assert out["status"] == "ran" and "1 test" in out["detail"]


def test_tests_that_print_but_never_report_are_not_a_pass(fake):
    fake.scenario["start"] = ToolResult(exit_code=0, output="OK\n")  # no "Ran N tests" line
    assert sandbox.run(GOOD, "tests")["status"] == "failed"


@pytest.mark.parametrize("end, status", [("OK (skipped=1, expected failures=1)", "failed"), ("OK (skipped=1)", "ran"), ("", "failed")])
def test_skipped_tests_do_not_count_as_passed(fake, end, status):
    fake.scenario["start"] = ToolResult(exit_code=0, output=f"Ran 2 tests in 0.0s\n\n{end}\n")
    out = sandbox.run(GOOD, "tests")
    assert out["status"] == status and (status == "failed" or "1 test passed and 1 did not count" in out["detail"])


def test_not_ready_without_the_image_gives_the_pull_command():
    """No fake: the real eda.find runs, but _docker is faked to report the image missing."""
    import dagsmith.sandbox as sb
    cap = type("C", (), {"status": "available", "path": r"C:\Docker\docker.exe", "help": ""})()
    import pytest as _p
    with _p.MonkeyPatch.context() as m:
        m.setattr(sb.eda, "find", lambda _id: cap)
        m.setattr(sb, "_docker", lambda *a, **k: ToolResult(exit_code=1, output="No such image: x"))
        state = sb.status()
    assert not state["ready"] and state["command"] and "docker pull" in state["command"]
    assert r"C:\Docker" in state["command"] and sb.IMAGE in state["command"]


def test_a_run_is_refused_when_docker_is_missing(monkeypatch):
    cap = type("C", (), {"status": "missing", "path": "", "help": "Install Docker"})()
    monkeypatch.setattr(sandbox.eda, "find", lambda _id: cap)
    out = sandbox.run(GOOD, "program")
    assert out["status"] == "refused" and "Docker" in out["detail"]


def test_a_bad_image_name_is_refused(monkeypatch):
    monkeypatch.setattr(sandbox, "IMAGE", "Not An Image!")
    assert sandbox.status()["ready"] is False


def test_a_folder_tree_runs_in_the_same_box(fake, tmp_path):
    sandbox.run(GOOD, "program")
    flat = _create_args(fake)
    fake.calls.clear()
    out = sandbox.run_tree(tmp_path, "f" * 32)
    tree = _create_args(fake)
    assert out["status"] == "ran" and out["command"] == ["docker", *tree] and tree[-2:] == [sandbox.START["tree"], "f" * 32]
    same = lambda args: [a for a in args[:args.index("-c")] if not a.startswith(("dagsmith-", "type=bind", "cpu="))]
    assert same(tree) == same(flat) and f'src={tmp_path}"' in tree[tree.index("--mount") + 1] and "readonly" in tree[tree.index("--mount") + 1]
    assert tmp_path.is_dir()  # the folder belongs to the caller
    with pytest.raises(sandbox.Refused):
        sandbox.run(GOOD, "tree")


# --- the router: hashes, 409s and the scripted model ---

@pytest.fixture
def api(monkeypatch):
    from dagsmith import config
    config.DATA.mkdir(parents=True, exist_ok=True)
    db.Base.metadata.drop_all(db.engine)
    with db.engine.begin() as c:
        c.exec_driver_sql("DROP TABLE IF EXISTS alembic_version")
    db.Base.metadata.create_all(db.engine)
    app = FastAPI()
    app.include_router(code_lab.router)
    monkeypatch.setattr(sandbox.eda, "find", lambda _id: type("C", (), {"status": "available", "path": "docker", "help": ""})())
    with TestClient(app) as c:
        yield c


def test_a_program_from_files_runs_in_the_sandbox(api, monkeypatch):
    made = {}
    monkeypatch.setattr(sandbox, "run", lambda files, what, *a: made.update(files=files, what=what) or
                        {"image": "img", "limits": sandbox.LIMITS, "seconds": 0.1, "status": "ran", "exit_code": 0, "detail": "ok", "output": "5"})
    r = api.post("/code/programs", json={"name": "Adder", "files": GOOD})
    assert r.status_code == 201 and r.json()["author"] == "you" and len(r.json()["sha256"]) == 64
    program = r.json()
    run = api.post(f"/code/programs/{program['id']}/runs", json={"what": "program", "sha256": program["sha256"]})
    assert run.status_code == 201 and run.json()["status"] == "ran"
    assert made["files"] == GOOD and set(run.json()["files"]) == set(GOOD)  # stored files are hashes, not text


def test_the_wrong_hash_does_not_run(api):
    program = api.post("/code/programs", json={"name": "A", "files": GOOD}).json()
    r = api.post(f"/code/programs/{program['id']}/runs", json={"what": "program", "sha256": "0" * 64})
    assert r.status_code == 409


def test_two_runs_at_once_give_409(api, monkeypatch):
    def busy(*a, **k):
        raise sandbox.Busy("Another program is running in the sandbox")
    monkeypatch.setattr(sandbox, "run", busy)
    program = api.post("/code/programs", json={"name": "A", "files": GOOD}).json()
    r = api.post(f"/code/programs/{program['id']}/runs", json={"what": "program", "sha256": program["sha256"]})
    assert r.status_code == 409


def test_bad_files_from_the_api_give_422(api):
    r = api.post("/code/programs", json={"name": "A", "files": {"helper.py": "x=1"}})
    assert r.status_code == 422 and "main.py" in r.text


def test_the_model_writes_the_program_when_no_files_are_given(api, monkeypatch):
    draft = '{"files": ' + __import__("json").dumps(GOOD) + ', "notes": ["No input is read."]}'
    monkeypatch.setattr(base.providers, "complete", lambda *a, **k:
                        providers.Completion(text=draft, provider="p", model="m", tokens_in=1, tokens_out=1, cost_usd=None))
    r = api.post("/code/programs", json={"name": "Adder", "request": "add two numbers"})
    assert r.status_code == 201 and r.json()["author"] == "p: m" and r.json()["files"] == GOOD
    assert r.json()["notes"] == ["No input is read."]


def test_a_request_may_hold_the_old_code_and_a_lot_of_output(api, monkeypatch):
    monkeypatch.setattr(base.providers, "complete", lambda *a, **k:
                        providers.Completion(text='{"files": ' + __import__("json").dumps(GOOD) + ', "notes": ["x"]}',
                                                      provider="p", model="m", tokens_in=1, tokens_out=1, cost_usd=None))
    r = api.post("/code/programs", json={"name": "Fix", "request": "here is the output:\n" + "x" * 120_000})
    assert r.status_code == 201


# --- live: the real image. Short limits keep the whole file well under a minute ---

def _ready():
    return sandbox.status().get("ready")


live = pytest.mark.skipif(not _ready(), reason="Docker or the sandbox image is not here")


def _ps_names():
    exe = sandbox.eda.find("docker").path
    seen = sandbox._docker(exe, ["ps", "--all", "--filter", f"label={sandbox.LABEL}", "--format", "{{.Names}}"])  # another home may have its own
    return [n for n in seen.output.splitlines() if n.startswith("dagsmith-")]


@live
def test_live_a_normal_program_and_its_tests_pass():
    assert sandbox.run(GOOD, "program", 15)["status"] == "ran"
    out = sandbox.run(GOOD, "tests", 15)
    assert out["status"] == "ran" and "1 test" in out["detail"]
    assert not _ps_names()  # every container is gone


@live
def test_live_the_code_runs_as_nobody():
    out = sandbox.run({"main.py": "import os\nprint('uid', os.getuid())\n"}, "program", 15)
    assert out["status"] == "ran" and "uid 65534" in out["output"]


@live
def test_live_there_is_no_network_and_no_way_to_the_host():
    probe = ("import socket\n"
             "for host in ('example.com', 'host.docker.internal', '192.168.65.254'):\n"
             "    try:\n"
             "        socket.create_connection((host, 80), 2); print(host, 'REACHED')\n"
             "    except OSError as e:\n"
             "        print(host, 'blocked')\n")
    out = sandbox.run({"main.py": probe}, "program", 15)
    assert out["status"] == "ran" and "REACHED" not in out["output"]


@live
def test_live_it_cannot_write_the_root_or_its_own_folder():
    probe = ("for path in ('/x', '/in/x'):\n"
             "    try:\n"
             "        open(path, 'w'); print(path, 'WROTE')\n"
             "    except OSError:\n"
             "        print(path, 'blocked')\n")
    out = sandbox.run({"main.py": probe}, "program", 15)
    assert out["status"] == "ran" and "WROTE" not in out["output"]


@live
def test_live_it_cannot_see_other_host_files_or_env_secrets():
    probe = ("import os\n"
             "print('files', sorted(os.listdir('/in')))\n"
             "secret = [k for k in os.environ if any(w in k.upper() for w in ('KEY', 'TOKEN', 'SECRET', 'PASSWORD'))]\n"
             "print('env', [k for k in secret if k != 'GPG_KEY'])\n"
             "print('proxy', [k for k, v in os.environ.items() if 'PROXY' in k.upper() and v])\n")
    out = sandbox.run({"main.py": probe, "secret.txt": "nope"}, "program", 15)
    assert out["status"] == "ran"
    assert "files ['main.py', 'secret.txt']" in out["output"] and "env []" in out["output"] and "proxy []" in out["output"]


@live
def test_live_a_memory_bomb_is_stopped():
    out = sandbox.run({"main.py": "x = []\nwhile True:\n    x.append(bytearray(10 ** 7))\n"}, "program", 15)
    assert out["status"] == "out_of_memory" and not _ps_names()


@live
def test_live_a_fork_bomb_is_contained_and_then_gone():
    out = sandbox.run({"main.py": "import os\nwhile True:\n    try:\n        os.fork()\n    except OSError:\n        pass\n"}, "program", 5)
    assert out["status"] == "timed_out" and not _ps_names()


@live
def test_live_an_endless_loop_times_out_and_the_container_is_really_gone():
    out = sandbox.run({"main.py": "while True:\n    pass\n"}, "program", 5)
    assert out["status"] == "timed_out" and not _ps_names()


@live
def test_live_endless_printing_is_capped():
    out = sandbox.run({"main.py": "while True:\n    print('A' * 1000)\n"}, "program", 5)
    assert out["status"] == "timed_out" and len(out["output"]) <= OUTPUT_LIMIT and not _ps_names()


@live
def test_live_a_tree_reports_each_test_by_itself(tmp_path):
    import base64
    import json
    import zlib
    (tmp_path / "pkg/sub").mkdir(parents=True)
    (tmp_path / "pkg/__init__.py").write_text("")
    (tmp_path / "pkg/test_a.py").write_text("import unittest\nclass A(unittest.TestCase):\n    def test_ok(self): pass\n    def test_sub(self):\n        with self.subTest(i=1): self.fail('one')\n"
                                            "    @unittest.expectedFailure\n    def test_x(self): self.fail()\n"
                                            "class B(unittest.TestCase):\n    @classmethod\n    def setUpClass(cls): raise unittest.SkipTest('no')\n    def test_b(self): pass\n"
                                            "class C(unittest.TestCase):\n    @classmethod\n    def setUpClass(cls): raise ValueError('bad')\n    def test_c(self): pass\n")
    (tmp_path / "pkg/sub/test_b.py").write_text("import unittest, pkg\nclass D(unittest.TestCase):\n    def test_d(self): raise SystemExit(0)\n")
    marker = "a" * 32
    out = sandbox.run_tree(tmp_path, marker, 20)
    line, = re.findall(rf"^{marker} (\S+)", out["output"], re.M)
    states = {t["name"]: t["state"] for t in json.loads(zlib.decompress(base64.b64decode(line)))}
    assert out["exit_code"] == 1 and states == {"pkg.test_a.A.test_ok": "passed", "pkg.test_a.A.test_sub": "failed", "pkg.test_a.A.test_x": "expected_failure",
                                                "pkg.test_a.B.test_b": "skipped", "pkg.test_a.C.test_c": "not_run", "setUpClass (pkg.test_a.C)": "error", "test_b.D.test_d": "error"}
    assert not _ps_names()


@live
def test_live_one_folder_that_cannot_be_loaded_does_not_hide_the_others(tmp_path):
    import base64
    import json
    import zlib
    for folder in ("a", "b"):
        (tmp_path / folder).mkdir()
        (tmp_path / folder / "test_x.py").write_text("import unittest\nclass T(unittest.TestCase):\n    def test_ok(self): pass\n")
    marker = "b" * 32
    out = sandbox.run_tree(tmp_path, marker, 20)
    line, = re.findall(rf"^{marker} (\S+)", out["output"], re.M)
    rows = {t["name"]: t for t in json.loads(zlib.decompress(base64.b64decode(line)))}
    assert out["exit_code"] == 1 and rows["test_x.T.test_ok"]["state"] == "passed"
    assert rows["discover /in/b"]["state"] == "error" and "incorrectly imported" in rows["discover /in/b"]["detail"]
