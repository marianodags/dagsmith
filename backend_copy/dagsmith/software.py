"""Software Engineer: delivers a small PC program that works with the board, and tests it on this computer.

One program for each machine. The program is Dagsmith's own fixed file. No model writes code, and an edited copy is never run.
"""
import re
import sys
import tempfile
from pathlib import Path

from .base import AgentError, Context, Result
from .firmware import sha256
from .quality import _on_disk
from .registry import SORTER
from .safety import SafetyClass

BASE = Path(__file__).parent / "software_base"
PROGRAM, TEST = "moisture_monitor.py", "test_moisture_monitor.py"
SERIAL_LINE = r'"%lu,%d,%s,%s\n"'  # as it is written in the firmware
MAIN = "firmware/src/main.cpp"
HERE = Path(__file__).parent
HOST_PROGRAM, HOST_TEST, PROTOCOL = "microfactory_host.py", "test_microfactory_host.py", "firmware/include/protocol.h"
HOST_FILES = {n: HERE / "microfactory_host" / n for n in (HOST_PROGRAM, "frames.py", HOST_TEST)} | {n: HERE / n for n in ("vision.py", "microfactory_protocol.py")}


def _tested(ctx: Context, template: dict[str, str], test: str) -> list[dict]:
    """Writes the program into the project and runs its own tests on this computer."""
    ctx.save("Write PC program", {f"software/{n}": body for n, body in template.items()})
    # Run the very bytes that were compared, from a private folder, so a file planted in the project cannot run.
    with tempfile.TemporaryDirectory(prefix="dagsmith-software-") as temp:
        for name, body in template.items():
            file = ctx.folder / "software" / name
            data = file.read_bytes() if file.is_file() else b""
            if sha256(data) != sha256(body.encode()):
                raise AgentError(f"software/{name} is not Dagsmith's own version, so it will not run on this computer", "files_changed")
            (Path(temp) / name).write_bytes(data)
        built = ctx.tool("Compile PC program", sys.executable, ["-I", "-B", "-m", "py_compile", *template], SafetyClass.BUILD_OPERATION, 60, cwd=Path(temp))
        if not built.ok:
            raise AgentError(f"The PC program did not compile: {built.output[-500:] or 'no message'}", "compile_failed")
        ran = ctx.tool("Test PC program", sys.executable, ["-I", "-B", test], SafetyClass.SOFTWARE_EXECUTION, 60, cwd=Path(temp))
    tests = [{"name": name, "passed": word == "PASS"} for word, name in re.findall(r"(?m)^(PASS|FAIL) (.+?)\r?$", ran.output)]
    failed = [t["name"] for t in tests if not t["passed"]]
    if not ran.ok or failed or not tests or "RESULT OK" not in ran.output:
        raise AgentError(f"PC program tests failed: {', '.join(failed) or ran.output[-300:] or 'no result'}", "test_failed")
    return tests


def write_software(ctx: Context) -> Result:
    firmware = ctx.artifacts["FirmwarePackage"]
    if firmware.get("family") == SORTER:
        return _microfactory(ctx, firmware)
    if firmware.get("family"):
        raise AgentError("Dagsmith has no tested PC program for this machine yet, so it writes none")
    if MAIN not in firmware["files"] or _on_disk(ctx.folder, {MAIN: firmware["files"][MAIN]}):
        raise AgentError(f"{MAIN} changed after the build, so its serial output is not known", "files_changed")
    if SERIAL_LINE not in (ctx.folder / MAIN).read_text("utf-8"):
        raise AgentError("This firmware does not print the serial line that Dagsmith's PC program reads", "invalid_input")
    template = {name: (BASE / name).read_text("utf-8") for name in (PROGRAM, TEST)}
    tests = _tested(ctx, template, TEST)
    return Result({
        "program": f"software/{PROGRAM}", "purpose": "Reads the board's serial lines, saves them as CSV and shows a summary. It only listens and never sends a command",
        "reads": "CSV lines: seconds since start, raw number, moisture percent (empty when it cannot be trusted), state. Lines with # are messages",
        "files": {f"software/{n}": sha256(body.encode()) for n, body in template.items()},
        "python": ".".join(map(str, sys.version_info[:3])), "tests": tests,
        "usage": [f"python software/{PROGRAM} log.txt --csv readings.csv", f"python software/{PROGRAM} --port COM3 --csv readings.csv",
                  "Reading a port directly needs pyserial. A saved log needs nothing extra", "When the cable is pulled it waits for the board and goes on. Unplug the 5 V supply before you connect USB again", "Log on USB only, with the 5 V supply unplugged. The pump cannot run then", "Press Ctrl+C to stop reading a port and see the summary"],
        "not_tested": ["Reading a real serial port: the test used a stand-in for the port", "Lines from a real board: the test lines were written by hand"],
    }, "logic_tested")


def _microfactory(ctx: Context, firmware: dict) -> Result:
    if PROTOCOL not in firmware["files"] or _on_disk(ctx.folder, {PROTOCOL: firmware["files"][PROTOCOL]}):
        raise AgentError(f"{PROTOCOL} changed after the build, so it is not known if the two programs understand each other", "files_changed")
    if (ctx.folder / PROTOCOL).read_text("utf-8") != (HERE / "microfactory_firmware_base/include/protocol.h").read_text("utf-8"):
        raise AgentError("This firmware speaks another protocol than Dagsmith's PC program")
    template = {name: file.read_text("utf-8") for name, file in HOST_FILES.items()}
    tests = _tested(ctx, template, HOST_TEST)
    return Result({
        "family": SORTER, "program": f"software/{HOST_PROGRAM}",
        "purpose": "Looks at an object when the controller asks, answers with its colour, and writes one record for each object. It has no word that moves a motor, and it offers no reset",
        "reads": "Lines of protocol v1 from the controller, and pictures from a camera or a folder. It writes records.csv with object number, time, wanted bin and real bin, and host.log with messages and faults",
        "files": {f"software/{n}": sha256(body.encode()) for n, body in template.items()},
        "python": ".".join(map(str, sys.version_info[:3])), "tests": tests,
        "usage": [f"python software/{HOST_PROGRAM} --pictures my_photos", f"python software/{HOST_PROGRAM} --cameras", f'python software/{HOST_PROGRAM} --port COM3 --camera "USB Camera"',
                  "The first line tries the colour rules on your own pictures, without a machine. The second lists the cameras and opens none",
                  "It needs numpy and Pillow. A cable needs pyserial too, and a camera needs ffmpeg on Windows", "It starts only when you start it. Press Ctrl+C to stop. The machine then stops by itself after about 1 s",
                  "A picture that is too dark, too bright or blurred is called unknown. No picture at all is called failed, and the machine stops"],
        "not_tested": ["A real serial port and a real controller: the tests used a stand-in", "A real camera: the tests used a stand-in for ffmpeg", "Real photos: the test pictures are drawn by code", "The time from a request to the answer on the real machine"],
    }, "logic_tested")
