"""The Microfactory's firmware. With the tool environment its logic is compiled for this PC, tested and run in the digital twin, and it is built once for the ESP32. No board takes part."""
import copy
import random
import re
import subprocess
from pathlib import Path

import pytest
from test_microfactory import second_object
from test_specialists import ctx, needs_tools  # noqa: F401 (fixtures)

from dagsmith import capabilities, firmware, microfactory_electronics, microfactory_rules, microfactory_twin_run, quality, simulation, twin
from dagsmith import microfactory_firmware as mf
from dagsmith import microfactory_protocol as protocol
from dagsmith.base import AgentError
from dagsmith.safety import ToolResult

CONTROL = (mf.BASE / "include/control.h").read_text("utf-8")


@pytest.fixture(scope="module")
def circuit():
    return microfactory_electronics.made()


@pytest.fixture
def written(ctx, circuit, monkeypatch):  # noqa: F811
    """The firmware package, with PlatformIO replaced by a stand-in that leaves a file."""
    def tool(what, exe, args, safety_class, timeout, cwd, env):
        assert "upload" not in " ".join(map(str, args))
        binary = cwd / ".pio/build/esp32dev/firmware.bin"
        binary.parent.mkdir(parents=True, exist_ok=True)
        binary.write_bytes(b"image")
        return ToolResult(exit_code=0, output="RAM:   [=  ]   7.6% (used 24992 bytes from 327680 bytes)\nsrc/main.cpp:1: warning: made up\n")
    monkeypatch.setattr(firmware, "TOOLS_PY", Path(__file__))
    ctx.tool = tool
    ctx.artifacts["CircuitDesign"] = circuit
    ctx.artifacts["FirmwarePackage"] = firmware.write_firmware(ctx).content
    del ctx.tool
    monkeypatch.setattr(firmware, "TOOLS_PY", capabilities.TOOLS_PY)
    return ctx


def compiled(folder, circuit, source, control=CONTROL):
    """One of the PC programs, with this version of control.h."""
    for name in mf.TEMPLATE:
        (folder / name).parent.mkdir(parents=True, exist_ok=True)
        (folder / name).write_text((mf.BASE / name).read_text("utf-8"), "utf-8")
    (folder / "include/control.h").write_text(control, "utf-8")
    (folder / "include/config.h").write_text(mf.config_h(circuit), "utf-8")
    exe = folder / "program.exe"
    done = subprocess.run([str(capabilities.TOOLS_PY), "-m", "ziglang", "c++", "-std=c++17", "-O1", "-Wall", "-Wextra", *(["-Werror"] if control == CONTROL else []), str(folder / source), "-o", str(exe)], capture_output=True, text=True, timeout=300)
    assert done.returncode == 0, done.stderr[-2000:]
    return exe


# --- protocol ---

def test_a_frame_comes_back_as_it_was_sent():
    assert protocol.crc("123456789") == 0x29B1
    line = protocol.encode("CLASSIFICATION_RESULT", 42, 7, 3, "red", 98)
    assert line.startswith("~1|CLASSIFICATION_RESULT|42|10|7,3,red,98*") and line.endswith("\n")
    assert protocol.decode(line) == protocol.Frame("CLASSIFICATION_RESULT", 42, ("7", "3", "red", "98"))


def sealed(body):
    return f"~{body}*{protocol.crc(body):04X}"


@pytest.mark.parametrize("line,reason", [
    ("~1|STATUS|1|1|1*0000", "DAMAGED"), ("", "DAMAGED"), (sealed("1|FAULT|1|3|a\0b"), "DAMAGED"), (sealed("1|STATUS|0|1|1"), "DAMAGED"), (sealed("1|STATUS|4294967296|1|1"), "DAMAGED"),
    (sealed("2|STATUS|1|1|1"), "VERSION"), (sealed("1|MOTOR|1|3|100"), "UNKNOWN"), (sealed("1|STATUS|1|2|1"), "LENGTH"), (sealed("1|STATUS|1|3|1,1"), "LENGTH"), (sealed("1|FAULT|1|90|a," + "x" * 88), "LENGTH")])
def test_a_bad_frame_is_refused_with_its_reason(line, reason):
    with pytest.raises(protocol.FrameError) as e:
        protocol.decode(line)
    assert e.value.reason == reason


@pytest.mark.parametrize("words", [("MOTOR", 1, 5), ("ACK", 0, 1), ("ACK", 2**32, 1), ("ACK", 1), ("FAULT", 1, "E", "a|b"), ("FAULT", 1, "E", "a,b"), ("FAULT", 1, "E", "\u00e4"), ("FAULT", 1, "E", "x" * 90)])
def test_a_frame_that_nobody_could_read_is_not_written(words):
    with pytest.raises(ValueError):
        protocol.encode(*words)


def test_no_frame_orders_a_movement():
    assert set(protocol.KINDS) == {"READY", "CLASSIFICATION_REQUEST", "CLASSIFICATION_RESULT", "FAULT", "STATUS", "RESET_REQUEST", "ACK", "NACK"}


@needs_tools
def test_python_and_cpp_read_the_same_lines_in_the_same_way(circuit, tmp_path):
    rng, lines = random.Random(1), []
    for _ in range(3000):
        kind = rng.choice(list(protocol.KINDS))
        fields = ["".join(rng.choice("abcXYZ019 -._/:{}") for _ in range(rng.randrange(1, 9))) for _ in range(rng.choice(list(protocol.KINDS[kind])))]
        try:
            line = protocol.encode(kind, rng.choice([1, 2**32 - 1, rng.randrange(1, 2**32)]), *fields)[:-1]
        except ValueError:  # too long
            continue
        change = rng.randrange(6)
        at = rng.randrange(len(line))
        if change == 0:  # any byte becomes another one
            line = line[:at] + chr(rng.choice([b for b in range(256) if b != 10])) + line[at + 1:]
        elif change == 1:
            line = line[:at] + line[at + 1:]
        elif change == 2:  # wrong inside, but with a good checksum
            body = line[1:-5]
            at = rng.randrange(len(body))
            line = sealed(body[:at] + rng.choice("|,0159A \x00\x7f") + body[at + rng.randrange(2):])
        elif change == 3:
            line = sealed(line[1:-5] + "x" * rng.randrange(80))
        lines.append(line)

    def python(line):
        try:
            f = protocol.decode(line)
        except protocol.FrameError as e:
            return e.reason
        try:
            again = protocol.encode(f.kind, f.seq, *f.fields).strip("\n")
        except ValueError:
            again = ""
        return f"OK {f.kind} {f.seq} {','.join(f.fields)}| {again}"
    exe = compiled(tmp_path, circuit, "test/test_control.cpp")
    ran = subprocess.run([str(exe), "codec"], input="".join(x.encode("latin-1").hex() + "\n" for x in lines), capture_output=True, text=True, timeout=60)
    cpp, wanted = ran.stdout.split("\n")[:-1], [python(x) for x in lines]
    assert len(cpp) == len(lines) > 2500
    assert [(line, a, b) for line, a, b in zip(lines, cpp, wanted) if a != b] == []
    assert {w.split()[0] for w in wanted} == {"OK", "DAMAGED", "VERSION", "UNKNOWN", "LENGTH"} and sum(w.startswith("OK") for w in wanted) > 800


# --- the package ---

def test_the_pins_come_from_the_circuit(written, circuit):
    made = written.artifacts["FirmwarePackage"]
    controller = next(c for c in circuit["components"] if c["kind"] == "controller")["pins"]
    header = (written.folder / "firmware/include/config.h").read_text("utf-8")
    pins = {k: int(v) for k, v in re.findall(r"#define PIN_(\w+) (\d+)", header)}
    assert pins == {net: int(pin[4:]) for pin, net in controller.items() if pin.startswith("GPIO")} and set(pins) == microfactory_rules.INPUTS | microfactory_rules.OUTPUTS
    assert {n["name"]: str(n["value"]) for n in made["numbers"]}.items() <= dict(re.findall(r"#define (\w+) (\S+)", header)).items() and all(n["source"] for n in made["numbers"])
    main = (mf.BASE / "src/main.cpp").read_text("utf-8")
    assert set(re.findall(r"PIN_(\w+)", main)) == set(pins)
    assert made["build"]["binary_sha256"] == firmware.sha256(b"image") and made["build"]["warnings"] == ["src/main.cpp:1: warning: made up"]
    assert {c["code"] for c in made["fault_codes"]} == set(re.findall(r'"(E_\w+)"', CONTROL)) >= set(twin.CODES)
    assert "never run on a board" in made["notes"][-1] and any("no substitute" in n for n in made["notes"]) and not written.asked  # no model took part


@pytest.mark.parametrize("change,why", [
    ({"GPIO36": None}, "ENTRY is not wired"), ({"GPIO36": None, "GPIO13": "ENTRY"}, "has no ADC1"), ({"GPIO25": None, "GPIO39": "MOTOR", "GPIO34": "RED", "GPIO35": "GREEN"}, "can only read"),
    ({"GPIO25": None, "GPIO12": "MOTOR"}, "needed for the start"), ({"GPIO13": "LASER"}, "nothing in the firmware uses LASER")])
def test_a_circuit_that_does_not_fit_is_refused(ctx, circuit, change, why):  # noqa: F811
    ctx.artifacts["CircuitDesign"] = changed = copy.deepcopy(circuit)
    pins = next(c for c in changed["components"] if c["kind"] == "controller")["pins"]
    for pin, net in change.items():
        if net:
            pins[pin] = net
        else:
            pins.pop(pin)
    with pytest.raises(AgentError, match=why):
        firmware.write_firmware(ctx)
    assert not (ctx.folder / "firmware").exists()


def test_any_other_machine_gets_no_firmware(ctx, circuit):  # noqa: F811
    ctx.artifacts["CircuitDesign"] = {**circuit, "family": "robot-arm"}
    with pytest.raises(AgentError, match="no tested firmware"):
        firmware.write_firmware(ctx)


@pytest.mark.parametrize("run", [quality.run_tests, simulation.run])
@pytest.mark.parametrize("name", ["include/control.h", "test/test_control.cpp", "include/config.h"])
def test_changed_code_never_runs(written, run, name):
    """Neither a file that changed after the build, nor one whose record was changed with it."""
    if run is simulation.run and name.startswith("test/"):
        name = "test/twin_step.cpp"
    path = written.folder / "firmware" / name
    path.write_text(path.read_text("utf-8") + '#include "evil.h"\n', "utf-8", newline="\n")
    written.tool = lambda *a, **k: pytest.fail("something ran")
    with pytest.raises(AgentError, match="changed after the build"):
        run(written)
    written.artifacts["FirmwarePackage"]["files"][f"firmware/{name}"] = firmware.sha256(path.read_bytes())
    with pytest.raises(AgentError, match="will not run on this computer|holds more than numbers"):
        run(written)


def test_nothing_here_can_load_a_board():
    text = "".join(p.read_text("utf-8") for p in (Path(mf.__file__), mf.RUNNER, Path(protocol.__file__)))
    assert not re.search(r"esptool|\bupload\b|import serial|COM\d|/dev/tty", text)


# --- compiled logic ---

@needs_tools
def test_the_logic_tests_run_and_the_report_is_honest(written):
    done = quality.run_tests(written)
    made = done.content
    assert done.state == "logic_tested" and len(made["logic_tests"]) == len({t["name"] for t in made["logic_tests"]}) > 80 and all(t["passed"] for t in made["logic_tests"])
    assert len(made["bench_tests"]) == len(microfactory_rules.BENCH) + len(mf.STEPS) and {b["result"] for b in made["bench_tests"]} == {"not done"}
    assert set(made["files"]) == {"firmware/include/config.h", "firmware/include/protocol.h", "firmware/include/control.h", "firmware/test/test_control.cpp"} and "real board" in made["not_tested"][0]


@needs_tools
def test_the_compiled_logic_passes_every_scenario_of_the_twin(written):
    done = simulation.run(written)
    made = done.content
    assert done.state == "logic_simulated" and (made["family"], made["controller"], made["level"]) == ("microfactory", "compiled firmware logic", "simulated")
    assert [s["id"] for s in made["scenarios"]] == ["normal", *(s[0] for s in twin.SCENARIOS)] and len(made["scenarios"]) == 19
    for s, wanted in zip(made["scenarios"][1:], twin.SCENARIOS):
        assert s["passed"] and s["checks"] and all(c["passed"] for c in s["checks"]) and s["codes"] == wanted[4]
    assert "no test of a real machine" in made["simulated_logic"] and made["adapted"] and "main.cpp" in made["not_tested"][1]


@needs_tools
def test_the_compiled_logic_never_records_a_second_object_as_another_one(circuit, tmp_path):
    program = microfactory_twin_run.Program(str(compiled(tmp_path, circuit, "test/twin_step.cpp")))
    try:
        codes = [second_object(at / 4, lambda: microfactory_twin_run.Firmware(program)) for at in range(5, 37)]
    finally:
        program.close()
    assert codes == sorted(codes, reverse=True) and 12 < codes.count(["E_SORT"]) < 24


@needs_tools
@pytest.mark.parametrize("old,new,scenario", [
    ("go(extra_ ? State::Emptying : State::Ready);", "go(State::Ready);", "F18"),
    ("if (landed_ != wanted_) {", "if (false) {", "F07"),
    ("if (!pressed || !permitted(i)) return;", "if (!permitted(i)) return;", "F04"),
    ("if (tries_ >= REQUESTS) {", "if (tries_ > REQUESTS) {", "F09"),
    ("if (boot != boot_ || request != request_ || !request)", "if (false)", "F14"),
    ("now_ - movedAt_ > STALL_MS", "false", "F06"),
    ("linked_ && now - heardAt_ > LINK_LOST_MS", "linked_ && now > heardAt_ + LINK_LOST_MS", "F02"),  # the clock starts over in every run
    ("if (f.seq <= lastSeq_) {", "if (false) {", "F10"),
    ("if (!i.stopClosed && state_ != State::EmergencyStop)", "if (false)", "F15")])
def test_the_twin_catches_broken_logic(circuit, tmp_path, old, new, scenario):
    assert CONTROL.count(old) == 1
    program = microfactory_twin_run.Program(str(compiled(tmp_path, circuit, "test/twin_step.cpp", CONTROL.replace(old, new))))
    try:
        assert not twin.judge(scenario, 1, lambda: microfactory_twin_run.Firmware(program))["passed"]
    finally:
        program.close()


@needs_tools
@pytest.mark.parametrize("old,new,name", [
    ("percent < SURE_PERCENT", "false", "not sure enough"),
    ("dropped >= 0 && binsClearMs_ >= BAD_MS", "false", "two objects in a row"),
    ("mark_ = i.pulses;  // one more object", ";  // one more object", "one more pulse"),
    ("mm(i.pulses - emptyFrom_) > 2 * EMPTY_MM", "false", "stays blocked"),
    ("{1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0},  // EMERGENCY_STOP", "{1, 1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0},  // EMERGENCY_STOP", "leads only to IDLE"),
    ("return sane(counts) && counts", "return counts", "unplugged on the way"),
    ("bool fresh_ = true, linked_ = false, locked_ = false, belt_ = false, clear_ = false, extra_ = false, button_ = true", "bool fresh_ = true, linked_ = false, locked_ = false, belt_ = false, clear_ = false, extra_ = false, button_ = false", "held from the start"),
    ("code_ = Code::StopWeld;", "", "welded"),
    ("now_ - k.at >= REPEAT_MS", "false", "sent again")])
def test_the_logic_tests_catch_broken_logic(circuit, tmp_path, old, new, name):
    assert CONTROL.count(old) == 1
    exe = compiled(tmp_path, circuit, "test/test_control.cpp", CONTROL.replace(old, new))
    ran = subprocess.run([str(exe)], capture_output=True, text=True, timeout=60)
    assert ran.returncode == 1 and re.search(rf"(?m)^FAIL .*{name}", ran.stdout), ran.stdout[-1500:]


# --- the real compiler ---

@needs_tools
def test_it_really_compiles_for_the_esp32(ctx, circuit):  # noqa: F811
    ctx.artifacts["CircuitDesign"] = circuit
    done = firmware.write_firmware(ctx)
    build = done.content["build"]
    print("\nBUILD", {k: v for k, v in build.items()})
    assert done.state == "compiled" and build["exit_code"] == 0 and build["errors"] == [] and build["warnings"] == []
    assert build["binary_sha256"] == firmware.sha256((ctx.folder / build["binary"]).read_bytes()) and 0 < build["flash"][0] < build["flash"][1] and 0 < build["ram"][0] < build["ram"][1]
