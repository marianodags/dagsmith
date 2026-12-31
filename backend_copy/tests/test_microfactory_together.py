"""The delivered PC program and the compiled firmware logic, line by line over one cable. Only the machine around them is made up here."""
import csv
import shutil
from concurrent.futures import Future
from pathlib import Path

import pytest
from test_microfactory_firmware import circuit, written  # noqa: F401 (fixtures)
from test_specialists import ctx, needs_tools  # noqa: F401 (fixtures)

from dagsmith import microfactory_protocol as protocol
from dagsmith import microfactory_twin_run as twin_run
from dagsmith import twin
from dagsmith.capabilities import TOOLS_PY
from dagsmith.safety import SafetyClass, run_tool

HERE = Path(twin_run.__file__).parent


@pytest.fixture
def program(written, tmp_path):  # noqa: F811
    exe = tmp_path / "step.exe"
    made = run_tool(TOOLS_PY, ["-m", "ziglang", "c++", "-std=c++17", "-O1", str(written.folder / "firmware/test/twin_step.cpp"), "-o", str(exe)], safety_class=SafetyClass.BUILD_OPERATION, timeout=300)
    assert made.ok, made.output[-500:]
    running = twin_run.Program(str(exe))
    yield running
    running.close()


class Machine:
    """A belt that moves while the motor is on, and an object that the test puts in. One step is 10 ms."""

    def __init__(self, program, folder, mh, vision, colors):
        self.program, self.now, self.pulses, self.at, self.cable, self.states, self.sent = program, 0, 0.0, None, "", [], []
        self.log, self.colors, self.angle, self.vision, self.falls = [], colors, None, vision, 0
        self.records = mh.Records(folder / "records.csv")
        self.lines = []
        self.host = mh.Host(self, self, self.records, self.log.append, lambda: self.now / 1000, self.work)
        assert program.ask("B 0 0 4711") == ["ok"]

    def read(self):
        lines, self.lines = self.lines, []
        return lines

    def write(self, line):
        self.cable += line

    def look(self, thing):
        """The picture of the object, judged by the real vision code."""
        color = self.colors[int(thing.partition("/")[2]) - 1]
        return self.vision.look(self.vision.drawn(next(n for n in range(300) if self.vision.drawn(n)[1]["category"] == color))[0])

    @staticmethod
    def work(job, thing):
        done = Future()
        done.set_result(job(thing))
        return done

    def step(self, press=False, stop=False, host=True):
        self.now += 10
        bins = [3000] * 4
        entry = 3000
        if self.at is not None:
            entry = 1000 if abs(self.at - twin.ENTRY) < twin.SIZE / 2 else 3000
            if self.at > twin.END:
                bins[list(twin.BINS.values()).index(self.angle)] = 1000
                self.falls += 1
                if self.falls == 10:  # past the beam after 0.1 s, whatever the belt does
                    self.at, self.falls = None, 0
        if host:
            self.host.step()
        received, self.cable = self.cable, ""
        state, code, duty, servo, angle, _, _, sent = self.program.ask(
            f"S {self.now} {entry} {' '.join(map(str, bins))} {int(self.pulses)} 12000 {int(not stop)} {int(not stop)} {int(press)} {received.encode().hex() or '-'}")
        text = "" if sent == "-" else bytes.fromhex(sent).decode("ascii")
        self.lines += text.splitlines()
        self.sent += [protocol.decode(x) for x in text.splitlines(keepends=True)]
        if servo == "1":
            self.angle = int(angle)
        if int(duty):
            self.pulses += twin.SPEED / 100 * twin_run.COUNTS_PER_MM
            if self.at is not None:
                self.at += twin.SPEED / 100
        if not self.states or self.states[-1] != state:
            self.states.append(state)
        self.code = code
        return state

    def until(self, wanted, seconds=20, **more):
        for _ in range(seconds * 100):
            if self.step(**more) == wanted:
                return
        pytest.fail(f"Never {wanted}: {self.states} {self.code} {self.log}")

    def press(self):
        for _ in range(12):
            self.step(press=True)
        self.step()


@pytest.fixture
def machine(program, tmp_path, monkeypatch):
    folder = tmp_path / "pc"
    folder.mkdir()
    for f in (HERE / "microfactory_host/microfactory_host.py", HERE / "microfactory_host/frames.py", HERE / "microfactory_protocol.py", HERE / "vision.py"):
        shutil.copy(f, folder)
    monkeypatch.syspath_prepend(str(folder))
    import microfactory_host
    import vision
    return lambda *colors: Machine(program, tmp_path, microfactory_host, vision, colors)


@needs_tools
def test_three_objects_reach_their_bins_and_the_pc_writes_them_down(machine):
    m = machine("red", "blue", "unknown")
    for _ in range(100):
        assert m.step() == "IDLE"  # nothing moves before a person presses the button
    assert m.pulses == 0
    m.press()
    for _ in m.colors:
        m.until("READY")
        m.at = twin.ENTRY - 5
        m.until("COMPLETED")
    for _ in range(100):
        m.step()
    rows = list(csv.reader(m.records.path.open(newline="")))[1:]
    assert [(r[0], *r[2:4]) for r in rows] == [("1", "red", "red"), ("2", "blue", "blue"), ("3", "unknown", "unknown")], (rows, m.log)
    assert "FAULT" not in m.states, (m.code, m.log)
    assert not [f for f in m.sent if f.kind == "NACK"]


@needs_tools
def test_a_dead_pc_stops_the_machine_and_only_a_person_starts_it_again(machine):
    m = machine("red")
    for _ in range(50):
        m.step()
    m.press()
    m.until("READY")
    m.at = twin.ENTRY - 5
    m.until("OBJECT_DETECTED")
    m.until("FAULT", 3, host=False)
    assert m.code == "E_LINK"
    before = m.pulses
    for _ in range(300):  # the PC is back, but nobody pressed
        assert m.step() == "FAULT"
    assert m.pulses == before
