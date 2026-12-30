"""Runs the compiled firmware logic in place of the digital twin's own controller, through every fault scenario.

Started as a program of its own: python -I microfactory_twin_run.py <twin_step program> <seed> <normal run as JSON>. It prints one JSON object.
It can reach nothing but that program. The scenarios, the plant and the judge are the twin's own and are not changed for the firmware.
What this file translates, because the firmware is stricter than the twin's own controller:
- The firmware starts in IDLE and waits for a press of the button. A person presses once when the host is there, and after each reset once more.
- The twin's host knows LOOK, CLASS, DONE and BEAT. On the simulated cable they are real frames of protocol v1.
- The twin has no signal for the 12 V behind the stop button. Here it follows the button.
- An object's number begins again when the controller restarts. Like the real host, this one tells the runs apart.
"""
import importlib.util
import json
import subprocess
import sys
from pathlib import Path


def _load(name: str):
    """By its file, because this program must not load the rest of Dagsmith."""
    spec = importlib.util.spec_from_file_location(name, Path(__file__).with_name(f"{name}.py"))
    module = sys.modules[name] = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


twin, protocol = _load("twin"), _load("microfactory_protocol")
CLOCK = 2**32 - 9000  # the firmware's clock starts over nine seconds into every run, as it does after 49 days
COUNTS_PER_MM = 562.2 / (3.14159265 * 30)  # what the real encoder gives with a 30 mm roller. The twin counts 2
PRESS_MS = 100


class Program:
    """The compiled control.h as a process, one line for each step."""

    def __init__(self, exe: str):
        self.process = subprocess.Popen([exe], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, encoding="ascii")

    def ask(self, line: str) -> list[str]:
        self.process.stdin.write(line + "\n")
        self.process.stdin.flush()
        return self.process.stdout.readline().split()

    def close(self) -> None:
        self.process.stdin.close()
        self.process.wait(10)


class Firmware:
    """Looks like twin.Controller from the outside."""
    keeps_sending = ("DONE", "FAULT", "LOOK", "READY")

    def __init__(self, program: Program, now: int = 0, reason: int = 0, before: "Firmware | None" = None):
        self.program, self.now, self.before = program, now, before
        self.boot = 1000 + (before.boot - 999 if before else 0)
        self.state, self.code, self.detail, self.motor, self.chute, self.entry, self.ignored = "IDLE", "", "", False, None, 0, 0
        self.notes, self.sent = [], []
        self.down_until = -1
        self.to_start = True  # a person will press the button to start it
        self.linked, self.objects = False, before.objects if before else 0  # counted over all runs
        self.offset = self.objects  # what to add to the numbers of this run
        self.asked = set()  # the host's memory: requests it saw already
        if program.ask(f"B {self._clock(now)} {reason} {self.boot}") != ["ok"]:
            raise SystemExit("The firmware program did not start")

    @staticmethod
    def _clock(now: int) -> int:
        return (now + CLOCK) % 2**32

    # --- the host's side of the cable ---

    def pack(self, number: int, *words) -> str:
        match words:
            case ("BEAT",):
                return protocol.encode("STATUS", number, 1)
            case ("ACK", seq):
                return protocol.encode("ACK", number, seq)
            case ("CLASS", request, category, percent):
                boot, _, own = request.partition("/")
                return protocol.encode("CLASSIFICATION_RESULT", number, boot, own, category, percent)
        raise ValueError(words)

    def unpack(self, text: str) -> tuple[int, list[str]]:
        f = protocol.decode(text)
        match f.kind, f.fields:
            case "CLASSIFICATION_REQUEST", (boot, request, _):
                seen = (boot, request) in self.asked
                self.asked.add((boot, request))
                return f.seq, ["READY"] if seen else ["LOOK", _Request(f"{boot}/{request}")]
            case "STATUS", ("COMPLETED", number, wanted, landed):
                return f.seq, ["DONE", str(int(number) + self.offset), wanted, landed]
            case "NACK", (_, reason):
                return f.seq, ["NACK", reason]
            case "FAULT", (code, _):
                return f.seq, ["FAULT", code]
            case ("READY" | "STATUS" | "ACK") as kind, _:
                return f.seq, [kind]
        raise ValueError(text)

    def forbidden(self) -> list[str]:
        order = "1|MOTOR|9001|3|100"
        return [f"~{order}*{protocol.crc(order):04X}\n", "~1|CLASSIFICATION_RESULT|9002|13|1000,1,red,99*0000\n", protocol.encode("STATUS", 1, 1)]

    # --- the controller's side ---

    def ready(self) -> bool:
        return self.state == "READY" and self.entry >= twin.BLOCKED

    def say(self, *words, **_) -> None:
        """The twin asks for a sign of life here. The firmware sends its own."""

    def restart(self, now: int) -> "Firmware":
        new = Firmware(self.program, now, 1, self)
        new.to_start = False  # it wakes up in FAULT, and the scenario presses the button
        new.step(now, twin.Inputs(3000, [3000] * 4, 0, 12_000, True, False, []))
        return new

    def _button(self, now: int, reset: bool) -> bool:
        if reset:
            self.down_until = now + PRESS_MS
        elif self.to_start and self.state == "IDLE" and self.linked and now > self.down_until + PRESS_MS:
            self.to_start, self.down_until = False, now + PRESS_MS
            self.notes.append(("start", "A person pressed the button to start it"))
        return now < self.down_until

    def step(self, now: int, i) -> None:
        self.now, self.notes, self.entry = now, [], i.entry
        self.linked = self.linked or bool(i.received)
        button = self._button(now, i.reset)
        received = "".join(i.received).encode().hex() or "-"
        pulses = int(i.pulses * COUNTS_PER_MM / twin.PULSES)
        answer = self.program.ask(f"S {self._clock(now)} {i.entry} {' '.join(map(str, i.bins))} {pulses} {i.supply} {int(i.stop_closed)} {int(i.stop_closed)} {int(button)} {received}")
        if len(answer) != 8:
            raise SystemExit(f"The firmware program gave no answer: {' '.join(answer)[:200]}")
        state, code, duty, servo, angle, ignored, detail, sent = answer
        text = lambda hexed: "" if hexed == "-" else bytes.fromhex(hexed).decode("ascii")
        before, self.state, self.code, self.detail = self.state, state, code.strip("-"), text(detail)
        self.motor, self.chute = int(duty) > 0, int(angle) if servo == "1" else None
        self.sent = text(sent).splitlines(keepends=True)
        self._note(before)
        if int(ignored) > self.ignored:
            self.ignored = int(ignored)
            self.notes.append(("ignored", "The entry beam was blocked again while an object is in work. It is not counted"))

    def _note(self, before: str) -> None:
        """What happened, in the words of the twin's own log, read from the frames that the firmware really sent."""
        for f in map(protocol.decode, self.sent):
            match f.kind, f.fields:
                case "NACK", (_, "STALE"):
                    self.notes.append(("late", "An answer came too late and was ignored"))
                case "NACK", (_, reason):
                    self.notes.append(("rejected", f"Frame refused: {reason.lower()}"))
                case "FAULT", (code, detail) if detail.startswith("Refused:"):
                    self.notes.append(("reset", f"Reset refused: {code}. {detail[9:]}"))
        # Read from the state, because repeats of a frame are not new faults.
        if self.state != before:
            self.notes.append(("state", self.state))
        if self.state in ("FAULT", "EMERGENCY_STOP") and self.state != before:
            meaning = twin.CODES.get(self.code, ("", ""))[0]
            self.notes.append(("fault", f"{self.code}: {meaning}{f'. {self.detail}' if self.detail else ''}" if meaning else self.detail))
        if before in ("FAULT", "EMERGENCY_STOP") and self.state == "IDLE":
            self.to_start = self.now < self.down_until  # only a press counts as a reset by a person
            self.notes.append(("reset", "Reset by the operator" if self.to_start else "The firmware cleared its report by itself"))
        if self.state == "OBJECT_DETECTED" != before:
            self.objects += 1
            self.notes.append(("object", f"Object {self.objects} detected"))
        if self.state == "COMPLETED" != before:
            self.notes.append(("done", f"Object {self.objects} is in its bin"))


class _Request(str):
    """boot/request on the way through the twin's host, which keeps a plain number in its log."""

    def __int__(self) -> int:
        return int(self.partition("/")[2])


def run(exe: str, seed: int, normal: list[dict]) -> dict:
    program = Program(exe)
    try:
        made = lambda: Firmware(program)
        rows = [{k: v for k, v in twin.judge(s[0], seed, made).items() if k != "log"} for s in twin.SCENARIOS]
        whole = twin.simulate(normal, 60, seed, made)
    finally:
        program.close()
    return {"scenarios": rows, "normal": {k: whole[k] for k in ("summary", "faults", "records", "log")}}


if __name__ == "__main__":
    print(json.dumps(run(sys.argv[1], int(sys.argv[2]), json.loads(sys.argv[3]))))
