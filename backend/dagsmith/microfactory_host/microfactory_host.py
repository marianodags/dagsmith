"""The Microfactory's PC program. It looks at an object when the controller asks, and writes down where each object went.

The controller asks, this program answers. It can name a colour and nothing else: it has no word that moves a motor, and it offers no reset,
because only a person at the machine may do that. It starts nothing by itself and runs only while this window is open.
Needs Python 3.11 or newer with numpy and Pillow. A cable needs pyserial too, and a camera needs ffmpeg on Windows.

  python microfactory_host.py --pictures my_photos                            try the vision on saved pictures, no machine needed
  python microfactory_host.py --cameras                                       list the cameras, this opens none
  python microfactory_host.py --port COM3 --camera "USB Camera"               work with the machine, Ctrl+C to stop
  python microfactory_host.py --port COM3 --pictures my_photos                the machine is real, the pictures come from a folder

Records go to records.csv with four fields: object number, time, wanted bin, real bin. Messages and faults go to host.log.
"""
import argparse
import csv
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

import frames
from microfactory_protocol import CATEGORIES, MAX_BYTES, FrameError, decode, encode

HEADER = ["object", "time", "wanted_bin", "real_bin"]
BEAT, LATE, SILENT = 0.25, 0.75, 3.0  # seconds. The controller waits 0.8 s for an answer
MAY_SAY = {"CLASSIFICATION_RESULT", "STATUS", "ACK", "NACK"}
BINS = ("red", "green", "blue", "unknown")
UNCLEAR = {"dark", "bright", "blur"}  # a picture is there but nobody can judge it: the unknown bin. Every other failure stops the machine


class Records:
    """One line for each finished object. Adds to an earlier file of this program and refuses to touch any other file."""
    def __init__(self, path):
        self.path, self.count = Path(path), 0
        if self.path.exists() and self.path.stat().st_size:
            with self.path.open(newline="", encoding="utf-8", errors="replace") as f:
                if f.readline().strip() != ",".join(HEADER):
                    raise ValueError(f"{self.path} is not a record file of this program, so it was left alone")
        else:
            self._write(HEADER)

    def _write(self, row) -> None:
        with self.path.open("a", newline="", encoding="utf-8") as f:
            csv.writer(f).writerow(row)

    def add(self, number, wanted, landed) -> None:
        self._write([number, datetime.now().isoformat(timespec="seconds"), wanted, landed])
        self.count += 1


class Host:
    """`link` has read() -> lines and write(line). `source` has look(object) -> answer. Call step() again and again."""
    def __init__(self, link, source, records, say, clock=time.monotonic, work=None):
        self.link, self.source, self.records, self.say, self.clock = link, source, records, say, clock
        self.work = work or ThreadPoolExecutor(1).submit  # beside the main loop, so the heartbeat goes on while a picture is judged
        self.seq, self.boot, self.fault, self.done = 0, "", None, set()
        self.open = self.job = None  # (boot, request) that waits for an answer, and the work on it
        self.asked = 0.0
        self.next_beat = self.heard = clock()
        self.well, self.silent = True, False

    def send(self, kind, *fields) -> None:
        if kind not in MAY_SAY:
            raise ValueError(f"This program never sends {kind}")
        self.seq += 1
        self.link.write(encode(kind, self.seq, *fields))

    def step(self) -> None:
        for line in self.link.read():
            if line.startswith("~"):  # the board also prints plain text while it starts
                self.take(line)
        now = self.clock()
        if self.job and self.job.done():
            self.finish(now)
        if now >= self.next_beat:
            self.next_beat = now + BEAT
            self.send("STATUS", int(self.well))
        if now - self.heard > SILENT and not self.silent:
            self.silent = True
            self.say("The controller is silent. Check the cable and the 12 V supply")

    def take(self, line) -> None:
        try:
            frame = decode(line)
        except FrameError as e:
            self.say(f"A damaged line was refused: {e.reason}")
            self.send("NACK", 0, e.reason)
            return
        self.heard = self.clock()
        if self.silent:
            self.silent = False
            self.say("The controller is back")
        kind, f = frame.kind, frame.fields
        if kind == "READY":
            self.restarted(f[0], f" with program {f[1]}")
        elif kind == "CLASSIFICATION_REQUEST":
            self.restarted(f[0])
            if (f[0], f[1]) != self.open:  # a repeat asks for nothing new
                self.open, self.asked = (f[0], f[1]), self.heard
                self.job = self.work(self.source.look, f"{f[0]}/{f[2]}")
        elif kind == "FAULT":
            if f != self.fault:
                self.say(f"FAULT {f[0]}: {f[1]}")
            if f[1].startswith("Refused:"):
                return
            self.fault, self.job = f, None
        elif kind == "STATUS" and len(f) == 4:
            state, number, wanted, landed = f
            if state not in ("FAULT", "EMERGENCY_STOP", "COMPLETED"):  # a repeated record can come after the fault
                self.fault = None
            if state != "COMPLETED":
                return
            if not number.isdigit() or wanted not in BINS or landed not in BINS:
                self.say(f"A record without a known object and bin was refused: {','.join(f)}")
                self.send("NACK", frame.seq, "UNKNOWN")
                return
            if (self.boot, number) not in self.done:
                try:
                    self.records.add(number, wanted, landed)
                except OSError as e:  # no ACK, so the controller sends it again, and it hears that this side is not well
                    if self.well:
                        self.say(f"The record of object {number} could not be written: {e}")
                    self.well = False
                    return
                self.well = True
                self.done.add((self.boot, number))
                self.say(f"Object {number}: wanted {wanted}, landed in {landed}")
        elif kind == "NACK":
            self.say(f"The controller refused line {f[0]}: {f[1]}")
            return
        elif kind == "ACK":
            return
        else:
            self.say(f"The controller sent {kind}, which it never should")
            self.send("NACK", frame.seq, "UNKNOWN")
            return
        self.send("ACK", frame.seq)

    def restarted(self, boot, more="") -> None:
        if boot != self.boot:
            self.boot, self.open, self.job, self.fault = boot, None, None, None
            self.say(f"The controller is ready, start number {boot}{more}")

    def finish(self, now) -> None:
        job, self.job = self.job, None
        boot, request = self.open
        try:
            got = job.result()
        except Exception as e:  # an answer must come, or the machine waits for nothing
            got = {"category": "failed", "problem": "program", "confidence": 0, "why": f"The vision stopped with {type(e).__name__}: {e}"}
        category = "unknown" if got["problem"] in UNCLEAR or got["category"] not in CATEGORIES else got["category"]
        text = f"Request {request}: {category}, {got['confidence']:.0%} sure. {got['why']}"
        if now - self.asked > LATE:
            self.say(f"{text}. Too late after {now - self.asked:.1f} s, so it was not sent")
            return
        self.say(text)
        self.send("CLASSIFICATION_RESULT", boot, request, category, round(100 * got["confidence"]))


class SerialLink:
    """The cable. When it is pulled, this waits for it and goes on. The controller stops the machine by itself meanwhile."""
    def __init__(self, port, say):
        try:
            import serial
        except ImportError:
            raise ValueError("The cable needs pyserial: pip install pyserial") from None
        self.serial, self.port, self.say, self.rest, self.board, self.again = serial, port, say, b"", None, 0.0
        try:
            self._open()
        except (OSError, serial.SerialException) as e:
            raise ValueError(f"Cannot open {port}: {e}") from None

    def _open(self) -> None:
        board = self.serial.Serial(baudrate=115200, timeout=0.02, write_timeout=1)
        board.dtr = board.rts = False  # these lines can restart the board
        board.port = self.port
        board.open()
        self.board, self.rest = board, b""

    def _lost(self) -> None:
        if self.board:
            self.say(f"Lost {self.port}. Waiting for it, Ctrl+C to stop")
            self.board.close()
        self.board, self.again = None, time.monotonic() + 2

    def read(self) -> list:
        try:
            if not self.board:
                if time.monotonic() < self.again:
                    time.sleep(0.02)
                    return []
                self._open()
                self.say(f"{self.port} is back")
            self.rest += self.board.read(max(1, self.board.in_waiting))
        except (OSError, self.serial.SerialException):
            self._lost()
            return []
        *lines, rest = self.rest.split(b"\n")
        self.rest = rest[-MAX_BYTES:]  # noise without a line end must not fill the memory
        return [x.rstrip(b"\r").decode("ascii", "replace") for x in lines]

    def write(self, line) -> None:
        try:
            if self.board:
                self.board.write(line.encode("ascii"))
        except (OSError, self.serial.SerialException):
            self._lost()

    def close(self) -> None:
        if self.board:
            self.board.close()


def try_out(source) -> int:
    """No machine: say what is in every picture of the folder."""
    for file in source.files:
        got = source.look()
        print(f"{file.name}: {got['category']}, {got['confidence']:.0%} sure, shape {got['shape']}. {got['why']}")
    return 0


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description="Looks at objects for the Microfactory's controller and records where they went.")
    p.add_argument("--port", help="the controller's serial port, such as COM3")
    p.add_argument("--camera", help="name or id of the camera from --cameras")
    p.add_argument("--pictures", help="take pictures from this folder instead of a camera")
    p.add_argument("--cameras", action="store_true", help="list the cameras of this PC and stop")
    p.add_argument("--records", default="records.csv", help="add one line for each object to this file")
    p.add_argument("--log", default="host.log", help="add messages and faults to this file")
    a = p.parse_args(argv)
    source = link = None
    try:
        if a.cameras:
            exe = frames.find_ffmpeg()
            if not exe:
                raise ValueError("ffmpeg is not installed, and the camera needs it")
            for c in frames.cameras(frames.listed(exe)):
                print(f"{c['id']}  {c['name']}")
            return 0
        if bool(a.camera) == bool(a.pictures) or (a.camera and not a.port):
            p.error("give --port and one of --camera or --pictures, or --pictures alone to try the vision")
        if not a.port:
            return try_out(frames.Folder(a.pictures))
        records = Records(a.records)
        with open(a.log, "a", encoding="utf-8") as log:
            def say(text):
                line = f"{datetime.now().isoformat(timespec='seconds')} {text}"
                print(line, flush=True)
                try:
                    print(line, file=log, flush=True)
                except OSError:  # a full disk must not stop the heartbeat. The records say it themselves
                    pass
            source = frames.Folder(a.pictures) if a.pictures else frames.Camera.open(a.camera)
            link = SerialLink(a.port, say)
            host = Host(link, source, records, say)
            say(f"Started on {a.port}. This program names colours. It moves nothing. Ctrl+C to stop")
            try:
                while True:
                    host.step()
            except KeyboardInterrupt:
                say(f"Stopped by you. {records.count} objects recorded")
        return 0
    except KeyboardInterrupt:
        return 0
    except (OSError, ValueError) as e:
        print(f"Stopped: {e}", file=sys.stderr)
        return 2
    finally:
        for x in (link, source):
            if x:
                x.close()


if __name__ == "__main__":
    sys.exit(main())
