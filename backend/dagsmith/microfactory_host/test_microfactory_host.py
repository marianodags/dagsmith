"""Tests for the Microfactory's PC program. No machine, port or camera: the link and the camera are stand-ins, the pictures are drawn.
Run: python test_microfactory_host.py
"""
import csv
import io
import sys
import tempfile
import time
import types
from concurrent.futures import Future
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from PIL import Image

import frames
import microfactory_host as mh
import vision
from microfactory_protocol import decode, encode

PICTURE = {k: next(n for n in range(200) if vision.drawn(n)[1]["category"] == k) for k in ("red", "green", "blue")}


class Link:
    """Stands in for the cable: lines to read, and what was sent."""
    def __init__(self):
        self.incoming, self.sent, self.seq = [], [], 0

    def read(self):
        lines, self.incoming = self.incoming, []
        return lines

    def write(self, line):
        self.sent.append(decode(line))

    def say(self, kind, *fields):
        self.seq += 1
        self.incoming.append(encode(kind, self.seq, *fields).rstrip("\n"))
        return self.seq

    def got(self, kind):
        return [f.fields for f in self.sent if f.kind == kind]


class Bench:
    """One host with a clock that only moves when a test moves it."""
    def __init__(self, folder, look=None):
        self.now, self.link, self.log, self.asked = 100.0, Link(), [], []
        self.answer = {"category": "red", "confidence": 0.93, "problem": "", "why": "Drawn"}
        self.records, self.takes = mh.Records(folder / "records.csv"), 0

        def one(thing):
            self.asked.append(thing)
            self.now += self.takes
            return look(thing) if look else self.answer

        def work(job, thing):
            done = Future()
            done.set_running_or_notify_cancel()
            try:
                done.set_result(job(thing))
            except Exception as e:
                done.set_exception(e)
            return done
        self.host = mh.Host(self.link, types.SimpleNamespace(look=one), self.records, self.log.append, lambda: self.now, work)

    def rows(self):
        return list(csv.reader(self.records.path.open(newline="")))[1:]


def answers_a_request_and_records_the_object(t):
    b = Bench(t)
    seqs = [b.link.say("READY", 7, "1.0"), b.link.say("CLASSIFICATION_REQUEST", 7, 3, 1)]
    b.host.step()
    assert b.link.got("CLASSIFICATION_RESULT") == [("7", "3", "red", "93")]
    seqs.append(b.link.say("STATUS", "COMPLETED", 1, "red", "red"))
    b.host.step()
    assert b.link.got("ACK") == [(str(s),) for s in seqs]
    (number, when, wanted, landed), = b.rows()
    assert (number, wanted, landed) == ("1", "red", "red") and len(when) == 19


def repeats_are_acknowledged_again_but_counted_once(t):
    b = Bench(t)
    for _ in range(3):
        b.link.say("CLASSIFICATION_REQUEST", 7, 3, 1)
        b.link.say("STATUS", "COMPLETED", 1, "red", "unknown")
        b.link.say("FAULT", "E_SORT", "bin")
        b.host.step()
    assert len(b.link.got("ACK")) == 9 and len(b.rows()) == 1 and len(b.asked) == 1 and sum("FAULT" in x for x in b.log) == 1
    b.link.say("READY", 8, "1.0")  # a new start counts from one again
    b.link.say("STATUS", "COMPLETED", 1, "blue", "blue")
    b.host.step()
    assert [r[2] for r in b.rows()] == ["red", "blue"]


def drops_a_late_answer(t):
    b = Bench(t)
    b.takes = 2
    b.link.say("CLASSIFICATION_REQUEST", 7, 1, 1)
    b.host.step()
    assert b.link.got("CLASSIFICATION_RESULT") == [] and any("Too late" in x for x in b.log)
    b.takes = 0
    b.link.say("CLASSIFICATION_REQUEST", 7, 2, 1)
    b.host.step()
    assert b.link.got("CLASSIFICATION_RESULT") == [("7", "2", "red", "93")]


def forgets_an_open_question_after_a_restart_or_fault(t):
    for news in (("READY", 8, "1.0"), ("FAULT", "E_LINK", "")):
        b = Bench(t)
        b.host.work = lambda *_: Future()  # never ends
        b.link.say("CLASSIFICATION_REQUEST", 7, 1, 1)
        b.host.step()
        assert b.host.job
        b.link.say(*news)
        b.host.step()
        assert b.host.job is None


def beats_four_times_a_second(t):
    b = Bench(t)
    for _ in range(100):
        b.host.step()
        b.now += 0.01
    assert b.link.got("STATUS") == [("1",)] * 4


def says_nothing_that_moves_a_motor(t):
    b = Bench(t)
    for kind in ("RESET_REQUEST", "MOTOR", "READY"):
        try:
            b.host.send(kind)
            raise AssertionError(kind)
        except ValueError:
            pass
    assert b.link.sent == [] and mh.MAY_SAY == {"CLASSIFICATION_RESULT", "STATUS", "ACK", "NACK"}


def refuses_damaged_and_foreign_lines(t):
    b = Bench(t)
    good = encode("STATUS", 1, "COMPLETED", 1, "red", "red").rstrip()
    b.link.incoming += ["ets Jun  8 2016 rst:0x1", good.replace("red", "rad", 1), "~", "~\ufffd" + good]
    b.link.say("RESET_REQUEST")
    b.link.say("STATUS", "COMPLETED", "=1+1", "red", "red")
    b.link.say("STATUS", "COMPLETED", 5, "red", "sofa")
    b.host.step()
    assert [f[1] for f in b.link.got("NACK")] == ["DAMAGED"] * 3 + ["UNKNOWN"] * 3 and b.rows() == [] and b.link.got("ACK") == []


def a_refused_press_is_logged_and_needs_no_answer(t):
    b = Bench(t)
    b.link.say("FAULT", "E_SENSOR", "Refused: still there")
    b.host.step()
    assert b.link.got("ACK") == [] and any("Refused" in x for x in b.log)


def unclear_pictures_go_to_the_unknown_bin_and_no_picture_stops(t):
    for category, problem, want in (("failed", "dark", "unknown"), ("failed", "blur", "unknown"), ("several", "several", "unknown"), ("failed", "frozen", "failed"), ("failed", "timeout", "failed"), ("failed", "blank", "failed"), ("none", "", "none")):
        b = Bench(t)
        b.answer = {"category": category, "confidence": 0.0, "problem": problem, "why": "x"}
        b.link.say("CLASSIFICATION_REQUEST", 7, 1, 1)
        b.host.step()
        assert b.link.got("CLASSIFICATION_RESULT") == [("7", "1", want, "0")], problem

    def broken(_):
        raise RuntimeError("boom")
    b = Bench(t, broken)
    b.link.say("CLASSIFICATION_REQUEST", 7, 1, 1)
    b.host.step()
    assert b.link.got("CLASSIFICATION_RESULT") == [("7", "1", "failed", "0")]


def a_record_that_cannot_be_written_is_not_acknowledged(t):
    b = Bench(t)
    path, b.records.path = b.records.path, t / "gone" / "records.csv"
    b.link.say("STATUS", "COMPLETED", 1, "red", "red")
    b.host.step()
    assert b.link.got("ACK") == [] and b.link.got("STATUS") == [("0",)]
    b.records.path = path
    b.now += 1
    b.link.say("STATUS", "COMPLETED", 1, "red", "red")
    b.host.step()
    assert len(b.link.got("ACK")) == 1 and b.link.got("STATUS")[-1] == ("1",) and len(b.rows()) == 1


def leaves_other_files_alone(t):
    (t / "mine.csv").write_text("my,own,data\n", "utf-8")
    try:
        mh.Records(t / "mine.csv")
        raise AssertionError("it was accepted")
    except ValueError:
        assert (t / "mine.csv").read_text("utf-8") == "my,own,data\n"
    mh.Records(t / "new.csv").add(1, "red", "red")
    mh.Records(t / "new.csv").add(2, "blue", "blue")
    assert len((t / "new.csv").read_text("utf-8").splitlines()) == 3


def notices_a_silent_controller(t):
    b = Bench(t)
    b.now += 4
    b.host.step()
    b.host.step()
    b.link.say("STATUS", "IDLE", 0, "", "")
    b.host.step()
    assert [x for x in b.log if "silent" in x or "back" in x] == ["The controller is silent. Check the cable and the 12 V supply", "The controller is back"]


def names_colours_from_640x480_picture_files(t):
    for i, color in enumerate(("green", "red", "blue")):
        Image.fromarray(vision.drawn(PICTURE[color])[0]).save(t / f"{i}.png")
    (t / "3.png").write_bytes(b"no picture")
    folder = frames.Folder(t)
    b = Bench(t, folder.look)
    for number in (1, 1, 2, 3, 4, 5):  # object 1 is asked twice and must be the same picture
        b.link.say("CLASSIFICATION_REQUEST", 7, len(b.asked) + 1, number)
        b.host.step()
        b.now += 1
    assert [f[2] for f in b.link.got("CLASSIFICATION_RESULT")] == ["green", "green", "red", "blue", "failed", "failed"], b.log
    out = io.StringIO()
    with redirect_stdout(out):
        assert mh.main(["--pictures", str(t)]) == 0
    assert "0.png: green" in out.getvalue() and "3.png: failed" in out.getvalue()


def a_live_camera_gives_only_new_pictures(t):
    size = frames.Camera.SIZE
    fake = [sys.executable, "-I", "-c", f"import sys,time,os\nfor i in range(400):\n    sys.stdout.buffer.write(os.urandom(3000)*({size}//3000)+bytes({size}%3000)); sys.stdout.flush(); time.sleep(0.03)"]
    camera = frames.Camera(fake, wait=5)
    try:
        first = camera.look()
        began = camera.at
        camera.look()
        assert first["problem"] not in ("timeout", "frozen", "blank") and camera.at > began
    finally:
        camera.close()


def a_frozen_dead_or_busy_camera_is_a_failure(t):
    size = frames.Camera.SIZE
    still = [sys.executable, "-I", "-c", f"import sys,time\nfor i in range(400):\n    sys.stdout.buffer.write(bytes(range(200))*({size}//200)); sys.stdout.flush(); time.sleep(0.02)"]
    camera = frames.Camera(still, wait=5, still=0.3)
    try:
        camera.look()
        time.sleep(0.5)
        assert camera.look()["problem"] == "frozen"
    finally:
        camera.close()
    for text, problem in (("Could not run graph (sometimes caused by a device already in use by other application)", "busy"), ("Could not find video device with name [x]", "missing"), ("", "no picture")):
        camera = frames.Camera([sys.executable, "-I", "-c", f"import sys; sys.exit({text!r})"], wait=0.2)
        camera.program.wait(10)
        time.sleep(0.2)
        assert camera.look()["problem"] == problem
        camera.close()
    camera = frames.Camera([sys.executable, "-I", "-c", "import time; time.sleep(30)"], wait=0.2)
    assert camera.look()["problem"] == "timeout"
    camera.close()


def finds_cameras_in_the_list_and_only_there(t):
    text = '[in#0 @ 01] "USB Camera" (video)\n[in#0 @ 01]   Alternative name "@device_pnp_a"\n[in#0 @ 01] "USB Camera" (video)\n[in#0 @ 01]   Alternative name "@device_pnp_b"\n[in#0 @ 01] "Mic" (audio)\n[in#0 @ 01]   Alternative name "@device_cm_c"\n'
    found = frames.cameras(text)
    assert [c["device"] for c in found] == ["@device_pnp_a", "@device_pnp_b"] and len({c["id"] for c in found}) == 2
    keep = frames.listed, frames.find_ffmpeg
    try:
        frames.listed, frames.find_ffmpeg = lambda _: text, lambda: "ffmpeg"
        for name in ("Mic", "USB Camera", "x:audio=Mic"):
            try:
                frames.Camera.open(name)
                raise AssertionError(name)
            except ValueError:
                pass
    finally:
        frames.listed, frames.find_ffmpeg = keep


def works_over_a_port_and_after_a_pulled_cable(t):
    events, opened = [encode("STATUS", 1, "COMPLETED", 1, "red", "red").encode(), "pulled", encode("STATUS", 2, "COMPLETED", 2, "blue", "blue").encode() + b"\r\n", "stop"], []

    class Port:
        in_waiting = 0
        def __init__(self, **_): pass
        def open(self): opened.append((self.port, self.dtr, self.rts))
        def close(self): pass
        def write(self, _): pass

        def read(self, _):
            now = events.pop(0)
            if now == "pulled":
                raise OSError("device removed")
            if now == "stop":
                raise KeyboardInterrupt
            return now
    before, sleep, clock = sys.modules.get("serial"), mh.time.sleep, mh.time.monotonic
    moved = [0.0]
    Image.fromarray(vision.drawn(PICTURE["red"])[0]).save(t / "a.png")
    args = ["--port", "COM9", "--pictures", str(t), "--records", str(t / "r.csv"), "--log", str(t / "h.log")]
    out = io.StringIO()
    try:
        sys.modules["serial"] = types.SimpleNamespace(Serial=Port, SerialException=OSError)
        mh.time.sleep = lambda s: moved.__setitem__(0, moved[0] + s)
        mh.time.monotonic = lambda: clock() + moved[0]
        with redirect_stdout(out), redirect_stderr(out):
            assert mh.main(args) == 0
            sys.modules["serial"] = None  # as when pyserial is not installed
            assert mh.main(args) == 2
    finally:
        mh.time.sleep, mh.time.monotonic = sleep, clock
        sys.modules.pop("serial")
        if before:
            sys.modules["serial"] = before
    assert opened == [("COM9", False, False)] * 2 and "COM9 is back" in out.getvalue() and "pip install pyserial" in out.getvalue()
    assert [r[0] for r in csv.reader((t / "r.csv").open(newline=""))] == ["object", "1", "2"] and "Object 2" in (t / "h.log").read_text("utf-8")


if __name__ == "__main__":
    failed = 0
    for test in (answers_a_request_and_records_the_object, repeats_are_acknowledged_again_but_counted_once, drops_a_late_answer, forgets_an_open_question_after_a_restart_or_fault, beats_four_times_a_second,
                 says_nothing_that_moves_a_motor, refuses_damaged_and_foreign_lines, a_refused_press_is_logged_and_needs_no_answer, unclear_pictures_go_to_the_unknown_bin_and_no_picture_stops,
                 a_record_that_cannot_be_written_is_not_acknowledged, leaves_other_files_alone, notices_a_silent_controller, names_colours_from_640x480_picture_files, a_live_camera_gives_only_new_pictures,
                 a_frozen_dead_or_busy_camera_is_a_failure, finds_cameras_in_the_list_and_only_there, works_over_a_port_and_after_a_pulled_cable):
        name = test.__name__.replace("_", " ")
        try:
            with tempfile.TemporaryDirectory() as folder:
                test(Path(folder))
            print("PASS", name)
        except Exception as e:
            failed += 1
            print("FAIL", name)
            print(f"  {type(e).__name__}: {e}")
    print("RESULT FAILED" if failed else "RESULT OK")
    sys.exit(bool(failed))
