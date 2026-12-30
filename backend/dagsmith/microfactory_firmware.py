"""The Microfactory's firmware: written from the approved circuit and the design's numbers, compiled, tested, and run against the digital twin.

No model has a part in this. Nothing here can load firmware onto a board.
"""
import json
import math
import re
import sys
import tempfile
from pathlib import Path

from . import eda, firmware, microfactory, twin
from . import microfactory_circuit as wiring
from . import microfactory_rules as rules
from .base import AgentError, Context, Result
from .microfactory_protocol import VERSION as PROTOCOL
from .registry import SORTER
from .safety import SafetyClass

BASE = Path(__file__).with_name("microfactory_firmware_base")
RUNNER = Path(__file__).with_name("microfactory_twin_run.py")
HEADERS = ["include/protocol.h", "include/control.h"]
TEMPLATE = [*HEADERS, "src/main.cpp", "test/test_control.cpp", "test/twin_step.cpp"]
FIRMWARE_VERSION = "1.1.0"
ANALOG = {*wiring.BEAMS, "SUPPLY"}
CODES = {code: {"meaning": meaning, "action": action} for code, (meaning, action) in twin.CODES.items()} | {
    "E_STOP": {"meaning": "The emergency stop is pressed, or its wire is loose", "action": "Look why it was pressed, clear the belt, turn the button to release it, then press the reset button"},
    "E_STOP_WELD": {"meaning": "12 V stays on behind the pressed stop button", "action": "Pull the adapter plug. Replace the stop button before you use the machine again"},
    "E_PROGRAM": {"meaning": "The program came to a step that its table does not allow, or a signal did not start", "action": "Switch it off and report the software fault"}}


def pins(circuit: dict) -> dict[str, int]:
    """PIN_<net>: GPIO, read from the approved wiring. Refuses a pin that cannot do its work."""
    controller = next((c for c in circuit["components"] if c["kind"] == "controller"), {"pins": {}})
    found = {net: int(pin[4:]) for pin, net in controller["pins"].items() if re.fullmatch(r"GPIO\d{1,2}", pin)}
    wrong = [f"{net} is not wired" for net in sorted((rules.INPUTS | rules.OUTPUTS) - set(found))]
    wrong += [f"nothing in the firmware uses {net}" for net in sorted(set(found) - rules.INPUTS - rules.OUTPUTS)]
    wrong += [f"{net} on GPIO {n}, which {why}" for net, n in found.items() for bad, why in (
        (net in ANALOG and not 32 <= n <= 39, "has no ADC1"), (net in rules.OUTPUTS and n >= 34, "can only read"), (n in {0, 1, 2, 3, 5, 12, 15, *range(6, 12)} or n > 39, "is needed for the start, the flash or the USB plug")) if bad]
    if wrong:
        raise AgentError(f"The circuit does not fit the tested firmware: {'; '.join(wrong)}", "invalid_input")
    return {f"PIN_{net}": found[net] for net in sorted(found)}


def numbers() -> list[dict]:
    """Every number in config.h with its source. All are design values. Nobody measured one on a machine."""
    turn, roller = rules.FACT["enc_turn"][0], math.pi * microfactory.ROLLER_MM
    rpm = twin.SPEED / roller * 60
    own, inside = "The design, twin.py", "The digital twin's controller"
    row = lambda name, value, unit, source: {"name": name, "value": value, "unit": unit, "source": source}
    return [
        row("STEP_MS", twin.STEP, "ms", own), row("SPEED_MM_S", twin.SPEED, "mm/s", own),
        row("NM_PER_PULSE", round(roller * 1e6 / turn), "nm of belt", f"Roller of {microfactory.ROLLER_MM} mm and {turn} pulses for each turn, one edge of one channel, from the motor's maker"),
        row("MOTOR_DUTY", round(1000 * rpm / rules.FACT["motor_rpm"][0]), "of 1000", f"First guess for {rpm:.0f} turns a minute of {rules.FACT['motor_rpm'][0]}. The firmware then follows the measured speed"),
        row("DUTY_MIN", 400, "of 1000", "Chosen for the firmware, so the motor does not stop by its own control. Not measured"), row("SPEED_EVERY_MS", 100, "ms", "Chosen for the firmware"),
        row("OBJECT_MM", twin.SIZE, "mm", own), row("STUCK_MM", 80, "mm", inside), row("CAMERA_MM", round(twin.CAMERA - twin.ENTRY - twin.SPEED**2 / (2 * twin.ACCEL)), "mm", f"{own}: entry to camera, less the way it rolls out"),
        row("JAM_MM", twin.END - twin.CAMERA + 80, "mm", f"{inside}: camera to the end, and 80 mm more"),
        row("EMPTY_MM", twin.EMPTY, "mm", f"{inside}: entry to the end, and 80 mm more"),
        *(row(f"ANGLE_{b.upper()}", a, "degrees", own) for b, a in twin.BINS.items()),
        row("SERVO_MIN_US", 500, "us", "FEETECH FS5106B data sheet, page 7: 500 to 2500 us for 180 degrees"), row("SERVO_MAX_US", 2500, "us", "The same page"),
        row("VALID_LOW", twin.VALID[0], "counts", own), row("VALID_HIGH", twin.VALID[1], "counts", own), row("BLOCKED_BELOW", twin.BLOCKED, "counts", own),
        row("SUPPLY_LOW_MV", twin.SUPPLY[0], "mV", own), row("SUPPLY_HIGH_MV", twin.SUPPLY[1], "mV", own), row("SUPPLY_TOP_OHM", wiring.R_SUP_TOP, "ohm", "R5 in the circuit"), row("SUPPLY_BOTTOM_OHM", wiring.R_SUP_BOTTOM, "ohm", "R6 in the circuit"),
        row("LINK_LOST_MS", twin.LINK_LOST, "ms", own), row("ANSWER_MS", twin.ANSWER, "ms", own), row("REQUESTS", twin.TRIES, "", own), row("SURE_PERCENT", round(twin.SURE * 100), "%", own),
        row("SETTLE_MS", round(twin.SPEED * 1000 / twin.ACCEL + twin.SETTLE), "ms", f"{own}: time to stand still, and {twin.SETTLE} ms"), row("CHUTE_MS", twin.CHUTE_TIME, "ms", own), row("STALL_MS", 400, "ms", inside), row("DONE_MS", 300, "ms", inside),
        row("BAD_MS", 50, "ms", inside), row("REPEAT_MS", 500, "ms", inside), row("BEAT_MS", 250, "ms", "Protocol v1"), row("RECORD_TRIES", 10, "", "Chosen for the firmware: 5 s without an acknowledgment"), row("BUTTON_MS", 30, "ms", "Chosen for the firmware, so a bouncing contact counts once"),
        row("STOP_SETTLE_MS", wiring.STOP_SETTLE_MS, "ms", "The circuit's calculation of how long the 12 V behind the stop need to fall"), row("PWM_HZ", wiring.PWM_HZ, "Hz", "The circuit"), row("WATCHDOG_MS", 500, "ms", "The digital twin: a hung program is restarted after 0.5 s"),
    ]


def config_h(circuit: dict) -> str:
    rows = {**pins(circuit), **{n["name"]: n["value"] for n in numbers()}}
    if bad := [k for k, v in rows.items() if type(v) is not int or not 0 <= v < 2**31]:
        raise AgentError(f"These numbers do not fit the firmware: {', '.join(bad)}", "invalid_input")
    return ("// Made by Dagsmith from the approved circuit and the design's numbers.\n#pragma once\n" + "".join(f"#define {k} {v}\n" for k, v in rows.items())
            + f'#define FIRMWARE_VERSION "{FIRMWARE_VERSION}"\n')


def write_firmware(ctx: Context) -> Result:
    circuit = ctx.artifacts["CircuitDesign"]
    used = pins(circuit)
    if not firmware.TOOLS_PY.exists():
        raise AgentError("PlatformIO is not installed. The README shows how to add the tool environment", "missing_tool")
    files = {f"firmware/{f}": (BASE / f).read_text("utf-8") for f in TEMPLATE}
    files |= {"firmware/include/config.h": config_h(circuit), "firmware/platformio.ini": firmware.platformio_ini(False), "firmware/.gitignore": ".pio/\n"}
    build = firmware.compile_firmware(ctx, files)
    return Result({
        "family": SORTER, "firmware_version": FIRMWARE_VERSION, "protocol": PROTOCOL, "board": "esp32dev", "platform": firmware.PLATFORM, "libraries": [], "pins": used,
        "limits": {"belt_speed_mm_s": twin.SPEED, "host_silence_ms": twin.LINK_LOST, "questions_to_the_camera": twin.TRIES, "sure_percent": round(twin.SURE * 100), "supply_low_mv": twin.SUPPLY[0], "supply_high_mv": twin.SUPPLY[1],
                   "why": "They are the design's own numbers. No AI model chose them"},
        "numbers": numbers(), "fault_codes": [{"code": k, **v} for k, v in CODES.items()], "files": {k: firmware.sha256(v.encode()) for k, v in files.items()}, "build": build,
        "notes": ["After every start it stands still with motor and servo off. It moves nothing until a person presses the reset button.",
                  "After a fault or an emergency stop, press the button once to clear the report and once more to start. A press is refused while the cause is still there.",
                  "The emergency stop button cuts the power by itself. That the firmware also reads it is an addition and no substitute.",
                  "Clear the belt before you press. The machine cannot see an object that lies between the light beams.",
                  "The PC talks to it at J12, over the isolated serial adapter. No message from the PC can turn the motor or the servo.",
                  "After E_STOP_WELD it stays off until you switch the power off. It forgets that fault then, so replace the stop button first.",
                  "Compiled only. It has never run on a board, and no motor, servo or sensor was ever connected."],
    }, "compiled")


def _own(ctx: Context, names: list[str], what: str) -> dict[str, bytes]:
    """The bytes of these firmware files. What is checked here is what gets compiled, whatever happens in the project folder meanwhile."""
    recorded, out = ctx.artifacts["FirmwarePackage"]["files"], {}
    if changed := [n for n, digest in recorded.items() if not (ctx.folder / n).is_file() or firmware.sha256((ctx.folder / n).read_bytes()) != digest]:
        raise AgentError(f"These files changed after the build, so they were not {what}: {', '.join(changed)}", "files_changed")
    for name in names:
        body = (ctx.folder / "firmware" / name).read_bytes()
        if firmware.sha256(body) != recorded.get(f"firmware/{name}"):
            raise AgentError(f"These files changed after the build, so they were not {what}: firmware/{name}", "files_changed")
        if name != "include/config.h" and body != (BASE / name).read_text("utf-8").encode():
            raise AgentError(f"{name} is not Dagsmith's own version, so it will not run on this computer", "files_changed")
        out[name] = body
    # config.h is generated, so it may only hold numbers and one version text.
    if not re.fullmatch(r'// [^\n]*\n#pragma once\n(#define [A-Z0-9_]+ (\d+|"[\d.]+")\n)+', out["include/config.h"].decode("utf-8", "replace")):
        raise AgentError("config.h holds more than numbers, so it will not run on this computer", "files_changed")
    return out


def _compile(ctx: Context, what: str, files: dict[str, bytes], source: str, folder: Path) -> Path:
    for name, body in files.items():
        (folder / name).parent.mkdir(parents=True, exist_ok=True)
        (folder / name).write_bytes(body)
    exe = folder / (Path(source).stem + ".exe")
    built = ctx.tool(f"Compile {what}", firmware.TOOLS_PY, ["-m", "ziglang", "c++", "-std=c++17", "-O1", "-Wall", str(folder / source), "-o", str(exe)], SafetyClass.BUILD_OPERATION, 600)
    if not built.ok:
        raise AgentError(f"The {what} did not compile: {built.output[-500:]}", "compile_failed")
    return exe


# --- logic tests ---

STEPS = [
    ("Machine complete, belt empty, host program running. Switch on the 12 V and do not touch the button for a minute", "State IDLE on the PC. Motor and servo stay still, the ready lamp is off"),
    ("Keep the reset button pressed and switch the 12 V on. Hold it for ten seconds, then release it", "It stays in IDLE. A press counts only after the button was released"),
    ("Press the button once", "State READY and the lamp is on. The chute may turn to the unknown bin: keep your fingers out"),
    ("Press the emergency stop in READY, then while an object moves, then while the chute turns. Release it each time and wait ten seconds", "State EMERGENCY_STOP each time. Nothing moves after the release until you press the button twice"),
    ("Pull the plug of the entry beam, put it in again and wait ten seconds", "FAULT E_SENSOR. It stays, although the reading is good again"),
    ("Stop the host program while the belt runs", "FAULT E_LINK after about 1 s, and the belt stops"),
    ("Pull the 12 V plug while the belt runs and put it in again", "It starts in IDLE or in FAULT E_POWER. The belt does not go on"),
    ("Mark the belt and film it next to a ruler. Compare the speed with the design", f"About {twin.SPEED} mm a second after the first second"),
]


def run_tests(ctx: Context) -> Result:
    files = _own(ctx, ["include/config.h", *HEADERS, "test/test_control.cpp"], "tested")
    with tempfile.TemporaryDirectory(prefix="dagsmith-test-") as temp:
        exe = _compile(ctx, "logic tests", files, "test/test_control.cpp", Path(temp))
        ran = ctx.tool("Run logic tests", exe, [], SafetyClass.SOFTWARE_EXECUTION, 60)
    tests = [{"name": name, "passed": word == "PASS"} for word, name in re.findall(r"(?m)^(PASS|FAIL) (.+?)\r?$", ran.output)]
    failed = [t["name"] for t in tests if not t["passed"]]
    if not ran.ok or failed or not tests or "RESULT OK" not in ran.output:
        raise AgentError(f"Logic tests failed: {', '.join(failed) or ran.output[-300:] or 'no result'}", "test_failed")
    return Result({"family": SORTER, "logic_tests": tests, "files": {f"firmware/{k}": firmware.sha256(v) for k, v in files.items()},
                   "not_tested": ["main.cpp was compiled but not run: reading the sensors, the encoder's interrupt, the motor and servo signals, the serial port and the watchdog need a real board",
                                  "The emergency stop button itself. It works without this program, and only a test on the real machine can show it",
                                  "The motor in the speed test is made up"],
                   "bench_tests": [{"do": d, "expect": e, "result": "not done"} for d, e in (*rules.BENCH, *STEPS)]}, "logic_tested")


# --- against the digital twin ---

NOT_TESTED = ["No board, motor, servo, sensor or camera took part. The machine around the program exists only in the digital twin",
              "main.cpp: its loop is imitated here, one step every 10 ms", "A stop in the twin is no proof of the real emergency stop. Test that one on the machine",
              "The motor's speed control: the twin's belt always runs at the design's speed", "The voltage behind the stop button. The twin has no such signal, so here it follows the button"]


def simulate(ctx: Context) -> Result:
    files = _own(ctx, ["include/config.h", *HEADERS, "test/twin_step.cpp"], "simulated")
    seed = 1
    with tempfile.TemporaryDirectory(prefix="dagsmith-sim-") as temp:
        exe = _compile(ctx, "firmware logic for the twin", files, "test/twin_step.cpp", Path(temp))
        ran = ctx.tool("Run firmware logic in the digital twin", sys.executable, ["-I", str(RUNNER), str(exe), str(seed), json.dumps(microfactory.NORMAL)], SafetyClass.SIMULATION, 300)
    try:
        if not ran.ok:
            raise ValueError
        made = json.loads(ran.output)
        rows = [microfactory.normal_row(made["normal"], seed), *made["scenarios"]]
        if [r["id"] for r in rows] != ["normal", *(s[0] for s in twin.SCENARIOS)]:
            raise ValueError
    except (ValueError, KeyError, TypeError) as e:
        raise AgentError("The digital twin took too long" if ran.timed_out else f"The digital twin did not finish: {ran.output[-300:] or 'no result'}") from e
    if failed := [f"{r['id']} {r['name']}: {c['name']}" for r in rows for c in r["checks"] if not c["passed"]]:
        raise AgentError(f"The firmware logic failed in the digital twin. {'; '.join(failed)}", "test_failed")
    scenarios = [{k: r[k] for k in ("id", "name", "expect", "passed", "checks", "codes", "noticed_after_s", "action")} for r in rows]
    summary = made["normal"]["summary"]
    kicad, drawings = eda.export(ctx)
    return Result({
        "family": SORTER, "controller": "compiled firmware logic", "level": "simulated", "seed": seed,
        "simulated_logic": "This ran the project's real decisions (control.h, protocol.h and config.h) on this computer, in place of the controller in the digital twin. The machine, the objects and the camera are simulated. It is no test of a real machine.",
        "files": {f"firmware/{k}": firmware.sha256(v) for k, v in files.items()}, "scenarios": scenarios,
        "adapted": ["The firmware waits in IDLE for a press of the button, which the twin's own controller does not. So a simulated person presses it once at the start, and once more after each reset.",
                    "The states have other names than in the twin. The twin's checks and limits are unchanged."],
        "findings": [f"All {len(scenarios) - 1} fault scenarios and the normal run passed: {sum(len(s['checks']) for s in scenarios)} checks.", f"In normal work it sorted {summary['per_minute']} objects a minute, all simulated.",
                     f"The slowest report came {max(s['noticed_after_s'] or 0 for s in scenarios)} s after the cause."],
        "not_tested": NOT_TESTED, "not_simulated": NOT_TESTED,
        "circuit": {"status": "not_run", "tool": "", "values": {}, "checks": [], "assumptions": [], "help": "", "not_modelled": [], "summary": "No circuit was simulated in this report. The Electronics section of the Microfactory page does that."}, "kicad": kicad,
    }, "logic_simulated", drawings)
