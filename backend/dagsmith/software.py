"""Software Engineer: delivers a small PC program that logs what the board reports, and tests it on this computer.

The program is Dagsmith's own fixed file. No model writes code, and an edited copy is never run.
"""
import re
import sys
import tempfile
from pathlib import Path

from .base import AgentError, Context, Result
from .firmware import sha256
from .quality import _on_disk
from .safety import SafetyClass

BASE = Path(__file__).parent / "software_base"
PROGRAM, TEST = "moisture_monitor.py", "test_moisture_monitor.py"
SERIAL_LINE = r'"t=%lu raw=%d moisture=%d%% state=%s\n"'  # as it is written in the firmware
MAIN = "firmware/src/main.cpp"


def write_software(ctx: Context) -> Result:
    firmware = ctx.artifacts["FirmwarePackage"]
    if MAIN not in firmware["files"] or _on_disk(ctx.folder, {MAIN: firmware["files"][MAIN]}):
        raise AgentError(f"{MAIN} changed after the build, so its serial output is not known")
    if SERIAL_LINE not in (ctx.folder / MAIN).read_text("utf-8"):
        raise AgentError("This firmware does not print the serial line that Dagsmith's PC program reads")
    template = {name: (BASE / name).read_text("utf-8") for name in (PROGRAM, TEST)}
    ctx.save("Write PC program", {f"software/{n}": body for n, body in template.items()})
    # Run the very bytes that were compared, from a private folder, so a file planted in the project cannot run.
    with tempfile.TemporaryDirectory(prefix="dagsmith-software-") as temp:
        for name, body in template.items():
            file = ctx.folder / "software" / name
            data = file.read_bytes() if file.is_file() else b""
            if sha256(data) != sha256(body.encode()):
                raise AgentError(f"software/{name} is not Dagsmith's own version, so it will not run on this computer")
            (Path(temp) / name).write_bytes(data)
        built = ctx.tool("Compile PC program", sys.executable, ["-I", "-B", "-m", "py_compile", PROGRAM, TEST], SafetyClass.BUILD_OPERATION, 60, cwd=Path(temp))
        if not built.ok:
            raise AgentError(f"The PC program did not compile: {built.output[-500:] or 'no message'}")
        ran = ctx.tool("Test PC program", sys.executable, ["-I", "-B", TEST], SafetyClass.SOFTWARE_EXECUTION, 60, cwd=Path(temp))
    tests = [{"name": name, "passed": word == "PASS"} for word, name in re.findall(r"(?m)^(PASS|FAIL) (.+?)\r?$", ran.output)]
    failed = [t["name"] for t in tests if not t["passed"]]
    if not ran.ok or failed or not tests or "RESULT OK" not in ran.output:
        raise AgentError(f"PC program tests failed: {', '.join(failed) or ran.output[-300:] or 'no result'}")
    return Result({
        "program": f"software/{PROGRAM}", "purpose": "Reads the board's serial lines, saves them as CSV and shows a summary. It only listens and never sends a command",
        "reads": "t=<seconds since start> raw=<number> moisture=<percent>% state=<word>",
        "files": {f"software/{n}": sha256(body.encode()) for n, body in template.items()},
        "python": ".".join(map(str, sys.version_info[:3])), "tests": tests,
        "usage": [f"python software/{PROGRAM} log.txt --csv readings.csv", f"python software/{PROGRAM} --port COM3 --csv readings.csv",
                  "Reading a port directly needs pyserial. A saved log needs nothing extra", "When the cable is pulled it waits for the board and goes on. Unplug the 5 V supply before you connect USB again", "Press Ctrl+C to stop reading a port and see the summary"],
        "not_tested": ["Reading a real serial port: the test used a stand-in for the port", "Lines from a real board: the test lines were written by hand"],
    }, "logic_tested")
