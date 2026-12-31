import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

from dagsmith import hardware, safety
from dagsmith.safety import NEEDS_APPROVAL, OUTPUT_LIMIT, NotAuthorized, SafetyClass, authorize, redact, run_tool

SW = SafetyClass.SOFTWARE_EXECUTION


@pytest.mark.parametrize("op", sorted(NEEDS_APPROVAL))
def test_physical_operations_never_start(op, monkeypatch):
    monkeypatch.setattr(subprocess, "Popen", lambda *a, **k: pytest.fail("a program was started"))
    with pytest.raises(NotAuthorized):
        run_tool(sys.executable, ["-V"], safety_class=op)


def test_arguments_are_not_a_shell():
    r = run_tool(sys.executable, ["-c", "import sys; print(sys.argv[1])", "a & echo hacked | $(x)"], safety_class=SW)
    assert r.ok and r.output.strip() == "a & echo hacked | $(x)"


def test_child_does_not_see_api_keys(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "abc")
    r = run_tool(sys.executable, ["-c", "import os; print('ANTHROPIC_API_KEY' in os.environ)"], safety_class=SW)
    assert r.output.strip() == "False"


def test_timeout_stops_the_whole_tree():
    code = "import subprocess,sys; subprocess.run([sys.executable,'-c','import time; time.sleep(30)'])"
    start = time.monotonic()
    r = run_tool(sys.executable, ["-c", code], safety_class=SW, timeout=2)
    assert r.timed_out and not r.ok and time.monotonic() - start < 15


# A grandchild that taskkill cannot find: its parent is gone, and it holds the output pipe when `hold` is true. It writes a file while it lives.
def orphan(beat, hold, then):
    child = f"import time\nfor _ in range(600):\n open({str(beat)!r},'a').write('x'); time.sleep(.05)"
    middle = f"import subprocess,sys; subprocess.Popen([sys.executable,'-c',{child!r}],{'' if hold else 'stdout=-3,stderr=-3,'}{'creationflags=0x208' if os.name == 'nt' else ''})"
    return f"import subprocess,sys,time,os; subprocess.run([sys.executable,'-c',{middle!r}]); print('started',flush=True)\nwhile not os.path.exists({str(beat)!r}): time.sleep(.01)\n{then}"


@pytest.mark.parametrize("hold", [True, False])
@pytest.mark.parametrize("then,timeout,code", [("time.sleep(60)", 4, None), ("sys.exit(3)", 60, 3)])
def test_nothing_survives_the_call(tmp_path, hold, then, timeout, code):
    beat, start = tmp_path / "beat", time.monotonic()
    r = run_tool(sys.executable, ["-c", orphan(beat, hold, then)], safety_class=SW, timeout=timeout)
    assert time.monotonic() - start < 20 and r.output.strip() == "started" and r.timed_out == (code is None) and code in (None, r.exit_code)
    size = beat.stat().st_size
    time.sleep(0.5)
    assert size and beat.stat().st_size == size


@pytest.mark.skipif(os.name != "nt", reason="job objects are a Windows feature")
def test_memory_and_process_limits(monkeypatch):
    eat = "x = bytearray(300_000_000); print('fits')"
    assert run_tool(sys.executable, ["-c", eat], safety_class=SW).ok
    monkeypatch.setattr(safety, "MEMORY_LIMIT", 200_000_000)
    r = run_tool(sys.executable, ["-c", eat], safety_class=SW)
    assert not r.ok and "MemoryError" in r.output
    monkeypatch.undo()
    monkeypatch.setattr(safety, "PROCESS_LIMIT", 6)
    # Counts those alive at the end: a Python starter whose own child is refused ends at once and makes room for another.
    many = ("import subprocess,sys,time\nall=[]\ntry:\n for _ in range(20): all.append(subprocess.Popen([sys.executable,'-c','import time; time.sleep(30)']))\n"
            "except OSError: pass\ntime.sleep(2)\nprint('alive', sum(p.poll() is None for p in all))")
    r = run_tool(sys.executable, ["-c", many], safety_class=SW)
    assert 0 < int(r.output.split("alive ")[1].split()[0]) < 6


@pytest.mark.skipif(os.name != "nt", reason="job objects are a Windows feature")
@pytest.mark.parametrize("broken", ["CreateJobObjectW", "SetInformationJobObject", "AssignProcessToJobObject"])
def test_without_limits_nothing_runs(monkeypatch, tmp_path, broken):
    real = safety.ctypes.WinDLL

    def dll(name, **k):
        lib = real(name, **k)
        if name == "kernel32":
            setattr(lib, broken, lambda *a: None)
        return lib
    monkeypatch.setattr(safety.ctypes, "WinDLL", dll)
    with pytest.raises(OSError, match="could not limit"):
        run_tool(sys.executable, ["-c", f"open({str(tmp_path / 'ran')!r}, 'w')"], safety_class=SW)
    time.sleep(0.5)
    assert not (tmp_path / "ran").exists()


def test_a_real_compile_works_inside_the_limits(tmp_path):
    if not hardware.TOOLS_PY.exists():
        pytest.skip("the tool environment is not installed")
    (tmp_path / "a.cpp").write_text('#include <cstdio>\nint main() { puts("built"); return 7; }')
    exe = tmp_path / "a.exe"
    built = run_tool(hardware.TOOLS_PY, ["-m", "ziglang", "c++", str(tmp_path / "a.cpp"), "-o", str(exe)], safety_class=SafetyClass.BUILD_OPERATION, timeout=300)
    assert built.ok, built.output
    ran = run_tool(exe, [], safety_class=SW)
    assert ran.output.strip() == "built" and ran.exit_code == 7


# --- the class is only what the caller says ---

@pytest.mark.parametrize("claim", ["READ_ONLY", "PHYSICAL_ACTUATION", "", None, True])
def test_only_a_real_safety_class_counts(claim):
    with pytest.raises(NotAuthorized):
        run_tool(sys.executable, ["-V"], safety_class=claim)


PIO = ["python.exe", "-I", "-m", "platformio"]
BOARD_WORK = [[str(hardware.ESPTOOL), *hardware.upload_args("COM7", Path("x"))], ["python.exe", "-I", "-c", hardware.READER, "COM7", "5"], ["python", "-m", "esptool", "version"], ["python", "-mesptool"],
              ["python", "C:\\x\\esptool.py"], ["cmd", "/c", "ESPTOOL.EXE"], [*PIO, "run", "-t", "upload"], [*PIO, "run", "--target", "upload"], [*PIO, "run", "--target=upload"], [*PIO, "run", "-tupload"],
              [*PIO, "device", "monitor"], [*PIO, "test"], [*PIO, "debug"], ["pio.exe", "run", "-t", "monitor"], ["python", "-m", "serial.tools.miniterm"], ["pyserial-miniterm.exe"],
              ["python", "-c", "import time; from serial import Serial"], ["python", "moisture_monitor.py", "--port", "COM3"], ["python", "x.py", "--port=/dev/ttyUSB0"], ["arduino-cli", "upload"]]


@pytest.mark.parametrize("command", BOARD_WORK)
@pytest.mark.parametrize("claim", sorted(set(SafetyClass) - NEEDS_APPROVAL))
def test_board_work_cannot_hide_behind_a_harmless_class(command, claim):
    with pytest.raises(NotAuthorized, match="looks like work on a board"):
        authorize(claim, command)


def test_the_calls_dagsmith_makes_still_pass():
    authorize(SafetyClass.HARDWARE_INSPECTION, [*PIO, "device", "list", "--json-output"])
    authorize(SafetyClass.BUILD_OPERATION, [*PIO, "run"])
    authorize(SafetyClass.READ_ONLY, ["python.exe", "-m", "platformio", "--version"])
    authorize(SafetyClass.FILE_MODIFICATION, ["git.exe", "commit", "-m", "Serial log"])
    authorize(SafetyClass.SOFTWARE_EXECUTION, ["python.exe", "-I", "-B", "test_moisture_monitor.py"])
    with pytest.raises(NotAuthorized):
        authorize(SafetyClass.READ_ONLY, [*PIO, "device", "list", "--json-output"])


def test_output_is_capped_without_hanging():
    r = run_tool(sys.executable, ["-c", "print('x' * 2_000_000)"], safety_class=SW)
    assert r.ok and len(r.output) == OUTPUT_LIMIT


@pytest.mark.parametrize("text", ["key sk-abcdefgh12345", "Authorization: Bearer abcdefgh123", 'api_key="hunter2222"', "password=hunter2222", "my API key is hunter2222", "AIzaabcdefgh1234567890abcd", "gsk_abcdefgh1234", "ghp_abcdefgh1234", "xai-abcdefgh1234", "xoxb-12345678-abcdefgh", "npm_123456789012345678901234567890123456", "glpat-12345678901234567890", "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjMifQ.signature123", "https://alice:password123@example.com/path", "-----BEGIN RSA PRIVATE KEY-----\\nMIIEowIBAAKCAQEA1234567890\\n-----END RSA PRIVATE KEY-----"])
def test_secrets_are_redacted(text):
    assert "[redacted]" in redact(text) and "hunter" not in redact(text) and "abcdefgh" not in redact(text)


def test_the_values_of_our_own_keys_are_redacted(monkeypatch):
    monkeypatch.setenv("SOME_API_KEY", "plain-words-only")
    monkeypatch.setenv("SOME_LONGER_SECRET", "plain-words-only-and-more")
    monkeypatch.setenv("SHORT_TOKEN", "pump")
    monkeypatch.setenv("SOME_PATH", "ordinary-value")
    assert redact("a plain-words-only-and-more b plain-words-only c pump ordinary-value") == "a [redacted] b [redacted] c pump ordinary-value"


@pytest.mark.parametrize("text", ["The token is invalid", "The password is required here", "the pump key is brass", "half_wave_rectifier"])
def test_normal_words_are_not_redacted(text):
    assert redact(text) == text


@pytest.mark.parametrize("text", ["a risk-assessment table", "task-management", "disk-encryption is on", "desk-mounted lamp"])
def test_common_words_are_not_taken_for_keys(text):
    assert safety.redact(text) == text == safety.without_key(text)


def test_a_key_is_not_kept_in_a_project(client):
    r = client.post("/api/projects", json={"name": "Pump", "description": "use sk-abcdefgh12345 for it"})
    assert r.status_code == 422 and "looks like a key" in r.text and client.get("/api/projects").json() == []


def test_every_answer_has_the_browser_rules(client):
    for path in ("/api/health", "/api/projects", "/api/nothing", "/"):
        headers = client.get(path).headers
        assert "frame-ancestors 'none'" in headers["content-security-policy"] and headers["x-content-type-options"] == "nosniff"


@pytest.mark.parametrize("path", ["/api/knowledge/ask", "/api/voice/speak", "/api/vision/evaluate"])
def test_only_uploads_may_be_large(client, path):
    assert client.post(path, content=b"x" * 1_100_000, headers={"Content-Type": "application/json"}).status_code == 413


def test_testserver_is_not_an_allowed_runtime_host(client):
    response = client.get("/api/health", headers={"host": "testserver"})
    assert response.status_code == 400


@pytest.mark.parametrize("hidden", ["zero\u200bwidth", "word\u2060joiner", "tag\U000e0061character", "right\u200emark", "left\u200fmark", "embed\u202atext",
                                     "override\u202etext", "isolate\u2066text\u2069", "arabic\u061cmark"])
def test_invisible_characters_are_refused_in_saved_text(hidden):
    with pytest.raises(ValueError, match="invisible formatting character"):
        safety.without_key(hidden)


def test_language_and_emoji_joiners_are_preserved():
    assert safety.without_key("emoji 👩‍💻 and Persian می‌خواهم") == "emoji 👩‍💻 and Persian می‌خواهم"
