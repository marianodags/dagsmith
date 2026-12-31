"""Runs a program that a model or a person wrote, in a locked Docker container and never on this computer itself.

Without Docker or without the image nothing runs: there is no second way. A container is a strong wall, not a perfect one:
it shares the Linux kernel of Docker's own virtual machine, so a flaw in that kernel or in Docker could open it.
"""
import ast
import hashlib
import io
import json
import os
import re
import shutil
import tempfile
import threading
import time
import tokenize
import uuid
import warnings
from pathlib import Path

from . import config, eda
from .safety import SafetyClass, ToolResult, run_tool

IMAGE = os.environ.get("DAGSMITH_SANDBOX_IMAGE") or "python:3.13-slim@sha256:8ecf205d1da0963036b80808e1d91b2a92c6eb305ecf9e663b5b4934e33d0f1f"
LIMITS = {"seconds": 60, "memory_mb": 512, "processes": 64, "cpus": 1, "network": "none"}
MAX_FILES, MAX_BYTES = 12, 100_000
NAME = re.compile(r"[a-z][a-z0-9_]{0,40}\.(?:py|txt|csv|json)", re.ASCII)
DEVICE = re.compile(r"(?:con|prn|aux|nul|com\d|lpt\d)\..*")  # Windows opens a device under these names, not a file
HIDDEN = re.compile("[\\x00-\\x08\\x0b\\x0c\\x0e-\\x1f\\x7f\\u061c\\u200b\\u200e\\u200f\\u202a-\\u202e\\u2060\\u2066-\\u2069\\U000e0000-\\U000e007f]")  # text that shows differently from what Python reads
# Only the sandboxes of this installation, so a second Dagsmith does not end the run of the first.
LABEL = f"dagsmith.sandbox={hashlib.sha256(str(config.HOME).encode()).hexdigest()[:16]}"
# -I keeps the image's settings out and also drops the folder of the program from the search path, so it is put back here.
START = {"program": "import sys,runpy; sys.path.insert(0,'/in'); runpy.run_path('/in/main.py',run_name='__main__')",
         "tests": "import sys,unittest; sys.path.insert(0,'/in'); unittest.main(None,argv=['tests','discover','-v','-s','/in','-p','test_*.py'])"}
TREE_SECONDS = 300  # the tests of a whole project take longer than one small program
# Runs every unittest below /in and ends with one line: the marker it was given, then the packed result of each test.
# The code under test lives in the same process, so it could forge that line. Whoever reads it must also look at the exit code, and say so.
START["tree"] = r"""
import base64, json, os, re, sys, time, unittest, zlib
marker, out = sys.argv.pop(), os.dup(1)
os.dup2(1, 2)
sys.dont_write_bytecode = True
sys.path.insert(0, "/in")
RANK = ["not_run", "passed", "expected_failure", "skipped", "failed", "error"]
seen, planned = {}, []

class Result(unittest.TestResult):
    begin = time.perf_counter()
    def startTest(self, test):
        super().startTest(test)
        self.begin = time.perf_counter()
    def note(self, name, state, text=""):
        if RANK.index(state) >= RANK.index(seen.get(name, ["not_run"])[0]):
            seen[name] = [state, round(time.perf_counter() - self.begin, 3), text[-1500:]]
    def addSuccess(self, test):
        self.note(test.id(), "passed")
    def addFailure(self, test, err):
        self.note(test.id(), "failed", self._exc_info_to_string(err, test))
    def addError(self, test, err):
        self.note(test.id(), "error", self._exc_info_to_string(err, test))
    def addSubTest(self, test, sub, err):
        if err:
            self.note(test.id(), "failed", self._exc_info_to_string(err, sub))
    def addExpectedFailure(self, test, err):
        self.note(test.id(), "expected_failure")
    def addUnexpectedSuccess(self, test):
        self.note(test.id(), "failed", "It was expected to fail, but it passed")
    def addSkip(self, test, reason):
        whole = re.fullmatch(r"setUp(?:Class|Module) \((.+)\)", test.id())
        for name in [n for n in planned if n.startswith(whole[1] + ".")] if whole else [test.id()]:
            self.note(name, "skipped", str(reason))

def each(suite):
    for test in suite:
        if isinstance(test, unittest.TestSuite):
            yield from each(test)
        else:
            yield test

starts, found, lost = set(), unittest.TestSuite(), {}
for top, _, names in os.walk("/in"):
    if any(re.fullmatch(r"test.*\.py", n) for n in names):
        while top != "/in" and os.path.isfile(top + "/__init__.py"):
            top = os.path.dirname(top)
        starts.add(top)
for top in sorted(starts):
    try:
        found.addTest(unittest.TestLoader().discover(top, "test*.py", top))
    except Exception as e:  # such as two folders with a test file of the same name. The other folders still count
        lost["discover " + top] = ["error", 0.0, repr(e)[-1500:]]
planned = [test.id() for test in each(found)]
seen = lost | {name: ["not_run", 0.0, ""] for name in planned}
result = Result()
result.buffer = True
try:
    found.run(result)
except BaseException:
    pass
left, rows = 100_000, []
for name, (state, seconds, text) in list(seen.items())[:5000]:
    text = text[:max(left, 0)]
    left -= len(text)
    rows.append({"name": name, "state": state, "seconds": seconds, "detail": text})
with os.fdopen(out, "w") as pipe:
    pipe.write("\n" + marker + " " + base64.b64encode(zlib.compress(json.dumps(rows).encode())).decode() + "\n")
os._exit(1 if any(s in ("not_run", "failed", "error") for s, *_ in seen.values()) else 0)
"""
# Docker copies the proxy settings of the user into every container, and they can hold a password. An empty value keeps them out.
PROXIES = [word for name in ("HTTP_PROXY", "HTTPS_PROXY", "FTP_PROXY", "NO_PROXY", "ALL_PROXY") for each in (name, name.lower()) for word in ("--env", f"{each}=")]

_one = threading.Lock()


class Busy(Exception):
    pass


class Refused(ValueError):
    pass


def check(files: dict[str, str]) -> dict[str, str]:
    """The files with plain line ends, or Refused. Python text is only parsed here, never imported or run."""
    if not 1 <= len(files) <= MAX_FILES:
        raise Refused(f"A program has 1 to {MAX_FILES} files")
    if bad := [n for n in files if not NAME.fullmatch(n) or DEVICE.fullmatch(n)]:
        raise Refused(f"This file name is not allowed: {bad[0][:80]!r}. Use small letters, digits and _, with .py, .txt, .csv or .json")
    if "main.py" not in files:
        raise Refused("main.py is missing")
    files = {name: text.replace("\r\n", "\n").replace("\r", "\n") for name, text in files.items()}
    try:
        raw = {name: text.encode() for name, text in files.items()}
    except UnicodeEncodeError as e:
        raise Refused("A file has characters that cannot be saved as UTF-8") from e
    if sum(map(len, raw.values())) > MAX_BYTES:
        raise Refused(f"The files are larger than {MAX_BYTES // 1000} kB together")
    for name, text in files.items():
        if found := HIDDEN.search(text):
            raise Refused(f"{name} has a hidden control character (U+{ord(found[0]):04X}), so it could show something else than it does")
        if not name.endswith(".py"):
            continue
        try:
            if tokenize.detect_encoding(io.BytesIO(raw[name]).readline)[0] not in ("utf-8", "utf-8-sig"):
                raise Refused(f"{name} asks for another encoding than UTF-8, so it could show something else than it does")
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                ast.parse(raw[name], name)
        except SyntaxError as e:
            raise Refused(f"{name} is not correct Python{f', line {e.lineno}' if e.lineno else ''}: {e.msg}") from e
        except (RecursionError, MemoryError) as e:
            raise Refused(f"{name} is nested too deeply to check") from e
    return files


def _docker(exe: str, args: list[str], timeout: float = 30, safety_class: SafetyClass = SafetyClass.SOFTWARE_EXECUTION) -> ToolResult:
    return run_tool(exe, args, safety_class=safety_class, timeout=timeout, env={"DOCKER_CLI_HINTS": "false"})


def _look() -> tuple[dict, str, str]:
    """The status for the page, Docker's path and the exact id of the image. No id means not ready."""
    state = {"ready": False, "detail": "", "image": IMAGE[:200], "command": None, "limits": LIMITS}
    if not re.fullmatch(r"[a-z0-9][\w./:@-]*", IMAGE, re.ASCII):
        return state | {"detail": "DAGSMITH_SANDBOX_IMAGE is not the name of an image"}, "", ""
    docker = eda.find("docker")
    if docker.status != "available":
        return state | {"detail": f"Docker was not found or does not work. Generated programs run only inside Docker. {docker.help}".strip()}, "", ""
    try:
        seen = _docker(docker.path, ["image", "inspect", "--format", "{{.Id}} {{.Os}} {{json .Config}}", IMAGE], safety_class=SafetyClass.READ_ONLY)
    except OSError as e:
        return state | {"detail": f"Docker could not start: {e}"}, "", ""
    if not seen.ok:
        if "no such image" not in seen.output.lower():
            return state | {"detail": f"Docker does not answer. Start Docker Desktop, then try again. {seen.output.strip()[-300:]}".strip()}, "", ""
        # Without its folder on the PATH, docker pull does not find its own login helper.
        folder = str(Path(docker.path).parent).replace("'", "''")
        return state | {"detail": "The image for the sandbox is not on this computer. Dagsmith does not download it by itself. Run the command in PowerShell",
                        "command": f"$env:Path = '{folder};' + $env:Path; docker pull {IMAGE}"}, docker.path, ""
    found = re.search(r"^(sha256:[0-9a-f]{64}) (\w+) (\{.*\})$", seen.output, re.M)
    if not found or found[2] != "linux":
        return state | {"detail": "Docker's answer about the image could not be read, or it is not a Linux image"}, "", ""
    if json.loads(found[3]).get("Volumes"):
        return state | {"detail": "This image brings its own writable folders, which have no size limit. Use another image"}, "", ""
    return state | {"ready": True, "detail": "Docker answers and the image is here"}, docker.path, found[1]


def status() -> dict:
    return _look()[0]


def _create(name: str, image: str, folder: str, what: str, seconds: float, *more: str) -> list[str]:
    memory = f"{LIMITS['memory_mb']}m"
    return ["create", "--pull=never", "--name", name, "--label", LABEL, "--network", "none", "--ipc", "none", "--init", "--read-only", "--cap-drop", "ALL",
            "--security-opt", "no-new-privileges", "--user", "65534:65534", "--pids-limit", str(LIMITS["processes"]), "--memory", memory, "--memory-swap", memory,
            "--cpus", str(LIMITS["cpus"]), "--tmpfs", "/tmp:size=64m,noexec,nosuid,nodev", "--log-driver", "none", "--no-healthcheck",
            "--ulimit", f"cpu={int(seconds) + 5}",  # ends a busy loop by itself, should Dagsmith die before it can remove the container
            "--ulimit", "core=1",  # Linux writes no crash file at exactly 1. At 0 Docker's machine writes one to the Temp folder of this computer
            *PROXIES, "--mount", f'type=bind,"src={folder}",dst=/in,readonly', "--workdir", "/in", "--entrypoint", "python3", image, "-I", "-u", "-c", START[what], *more]


def _sweep(exe: str) -> None:
    """Removes what an earlier Dagsmith left behind. Only containers with both our label and our name."""
    left = _docker(exe, ["ps", "--all", "--quiet", "--filter", f"label={LABEL}", "--filter", "name=^/?dagsmith-[0-9a-f]{32}$"])
    if not left.ok or ((ids := re.findall(r"^[0-9a-f]{12,64}$", left.output, re.M)) and not _docker(exe, ["rm", "--force", *ids]).ok):
        raise OSError("An earlier container could not be removed")


def _remove(exe: str, name: str) -> bool:
    """Ending the docker command does not end the container, so it is removed by name and then looked for."""
    for _ in range(2):
        try:
            _docker(exe, ["rm", "--force", name])
            seen = _docker(exe, ["ps", "--all", "--quiet", "--filter", f"name=^/?{name}$"])
            if seen.ok and not seen.output.strip():
                return True
        except OSError:
            pass
    return False


def _judge(what: str, ran: ToolResult, state: dict, seconds: float) -> dict:
    """What happened, from Docker's own record. Only the number of tests comes from the text, which the program itself can write."""
    code = state.get("ExitCode")
    if ran.timed_out:
        return {"status": "timed_out", "exit_code": None, "detail": f"It did not end within {seconds:g} seconds, so it was stopped"}
    if state.get("Error") or state.get("Status") != "exited" or not isinstance(code, int):
        return {"status": "failed", "exit_code": None, "detail": f"Docker could not run it. {state.get('Error') or ran.output.strip()[-300:]}".strip()}
    if state.get("OOMKilled"):
        return {"status": "out_of_memory", "exit_code": code, "detail": f"It needed more than {LIMITS['memory_mb']} MB of memory, so it was stopped"}
    if code:
        return {"status": "failed", "exit_code": code, "detail": "No test was found, or the tests failed" if what == "tests" else f"It ended with exit code {code}"}
    if what in ("program", "tree"):  # the reader of a tree looks at the report as well
        return {"status": "ran", "exit_code": 0, "detail": "It ended with exit code 0. That does not prove that its results are right"}
    if not (count := re.findall(r"^Ran (\d+) tests? in ", ran.output, re.M)) or count[-1] == "0":
        return {"status": "failed", "exit_code": 0, "detail": "It ended early or printed too much, so there is no test result"}
    end = re.findall(r"^OK(?: \((.*)\))?\r?$", ran.output, re.M)
    idle = sum(map(int, re.findall(r"(?:skipped|expected failures)=(\d+)", end[-1]))) if end else 0
    passed = int(count[-1]) - idle
    if not end or passed < 1:
        return {"status": "failed", "exit_code": 0, "detail": "No test passed. All of them were skipped or expected to fail" if end else "It ended early, so there is no test result"}
    return {"status": "ran", "exit_code": 0, "detail": f"Its output says that {passed} {'test' if passed == 1 else 'tests'} passed{f' and {idle} did not count' if idle else ''}. The program writes this output itself and brought its own tests, so read them"}


def run(files: dict[str, str], what: str, seconds: float = LIMITS["seconds"]) -> dict:
    """One run in a new container. Busy when another one is going on, Refused for files that may not run."""
    files = check(files)
    if what not in ("program", "tests"):
        raise Refused("Only the program or its tests can run")
    return _run(what, seconds, files)


def run_tree(folder: Path, marker: str, seconds: float = TREE_SECONDS) -> dict:
    """The unittest tests of a folder that the caller has made and checked. Same box, same limits. The answer also holds the exact command."""
    return _run("tree", seconds, {}, folder, marker)


def _run(what: str, seconds: float, files: dict[str, str], tree: Path | None = None, *more: str) -> dict:
    if not _one.acquire(blocking=False):
        raise Busy("Another program is running in the sandbox. Wait until it ends")
    made = {"image": IMAGE[:200], "limits": LIMITS | {"seconds": seconds}, "seconds": 0.0, "status": "refused", "exit_code": None, "detail": "", "output": ""}
    exe = name = ""
    folder = None
    try:
        state, exe, image = _look()
        if not image:
            return made | {"detail": f"Nothing was run. {state['detail']}"}
        made["image"] = f"{image} ({IMAGE})"[:200]
        _sweep(exe)
        folder = None if tree else tempfile.mkdtemp(prefix="dagsmith-sandbox-")
        for file, text in files.items():
            (Path(folder) / file).write_bytes(text.encode())
        name = f"dagsmith-{uuid.uuid4().hex}"
        command = _create(name, image, str(tree or folder), what, seconds, *more)
        if tree:
            made["command"] = ["docker", *command]
        created = _docker(exe, command, 60)
        if not created.ok:
            return made | {"detail": f"Nothing was run. Docker could not make the container. {created.output.strip()[-300:]}".strip()}
        begin = time.monotonic()
        ran = _docker(exe, ["start", "--attach", name], seconds)
        made["seconds"] = round(time.monotonic() - begin, 3)
        made |= {"status": "failed", "detail": "Docker did not say how it ended", "output": ran.output.replace("\0", "")}
        seen = _docker(exe, ["inspect", "--type", "container", "--format", "{{json .State}}", name])
        found = re.search(r"^\{.*\}$", seen.output, re.M) if seen.ok else None
        made |= _judge(what, ran, json.loads(found[0]) if found else {}, seconds)
    except OSError as e:
        made["detail"] = f"{'Nothing was run. ' if made['status'] == 'refused' else ''}{e}"
    finally:
        try:
            if name and not _remove(exe, name):
                made["detail"] += ". Its container could not be removed. Dagsmith tries again before the next run, and runs nothing until it is gone"
            if folder:
                shutil.rmtree(folder, ignore_errors=True)
        finally:
            _one.release()
    return made
