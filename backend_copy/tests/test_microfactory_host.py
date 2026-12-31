"""The Microfactory's PC program as the Software Engineer delivers it. Its own 17 tests run inside, in a private folder."""
import copy
from pathlib import Path

import pytest

from dagsmith import software
from dagsmith.base import AgentError
from dagsmith.firmware import sha256
from dagsmith.safety import run_tool
from dagsmith.base import Context

PROTOCOL = (Path(software.__file__).parent / "microfactory_firmware_base/include/protocol.h").read_text("utf-8")


@pytest.fixture
def lab(tmp_path):
    def save(_, files):
        for name, body in files.items():
            (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
            (tmp_path / name).write_text(body, "utf-8", newline="\n")
    ctx = Context(None, "t", "software_engineer", "Microfactory", "", folder=tmp_path, save=save)
    ctx.tool = lambda what, exe, args, safety_class, timeout, **o: run_tool(exe, args, safety_class=safety_class, timeout=timeout, **o)
    save("", {software.PROTOCOL: PROTOCOL})
    ctx.artifacts["FirmwarePackage"] = {"family": "microfactory", "files": {software.PROTOCOL: sha256(PROTOCOL.encode())}}
    return ctx


def test_the_program_is_written_compiled_and_tested(lab):
    (lab.folder / "software").mkdir()
    (lab.folder / "software/csv.py").write_text("raise SystemExit('planted')")
    done = software.write_software(lab)
    c = done.content
    assert done.state == "logic_tested" and c["family"] == "microfactory" and len(c["tests"]) == 17 and all(t["passed"] for t in c["tests"])
    assert {"program", "purpose", "reads", "files", "python", "tests", "usage", "not_tested"} <= set(c) and all(sha256((lab.folder / n).read_bytes()) == h for n, h in c["files"].items())
    assert any("camera" in x for x in c["not_tested"]) and any("photos" in x for x in c["not_tested"])


def test_nothing_runs_when_a_file_or_the_firmware_was_changed(lab):
    lab.tool = lambda *a, **k: pytest.fail("it ran")
    write = lab.save

    def tampered(message, files):
        write(message, files)
        (lab.folder / "software/vision.py").write_text("print('RESULT OK')")
    lab.save = tampered
    with pytest.raises(AgentError, match="not Dagsmith's own version"):
        software.write_software(lab)
    lab.save = write
    write("", {software.PROTOCOL: PROTOCOL + "// other"})
    with pytest.raises(AgentError, match="changed after the build"):
        software.write_software(lab)
    lab.artifacts["FirmwarePackage"]["files"][software.PROTOCOL] = sha256((PROTOCOL + "// other").encode())
    with pytest.raises(AgentError, match="another protocol"):
        software.write_software(lab)


def test_an_unknown_machine_gets_no_program(lab):
    lab.artifacts = copy.deepcopy(lab.artifacts)
    lab.artifacts["FirmwarePackage"]["family"] = "crane"
    with pytest.raises(AgentError, match="no tested PC program"):
        software.write_software(lab)
