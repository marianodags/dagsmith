import subprocess
import sys
import time

import pytest

from dagsmith.safety import NEEDS_APPROVAL, OUTPUT_LIMIT, NotAuthorized, SafetyClass, redact, run_tool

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


def test_output_is_capped_without_hanging():
    r = run_tool(sys.executable, ["-c", "print('x' * 2_000_000)"], safety_class=SW)
    assert r.ok and len(r.output) == OUTPUT_LIMIT


@pytest.mark.parametrize("text", ["key sk-abcdefgh12345", "Authorization: Bearer abcdefgh123", 'api_key="hunter2222"', "password=hunter2222", "my API key is hunter2222", "AIzaabcdefgh1234567890abcd", "gsk_abcdefgh1234", "ghp_abcdefgh1234", "xai-abcdefgh1234"])
def test_secrets_are_redacted(text):
    assert "[redacted]" in redact(text) and "hunter" not in redact(text) and "abcdefgh" not in redact(text)


@pytest.mark.parametrize("text", ["The token is invalid", "The password is required here", "the pump key is brass", "half_wave_rectifier"])
def test_normal_words_are_not_redacted(text):
    assert redact(text) == text
