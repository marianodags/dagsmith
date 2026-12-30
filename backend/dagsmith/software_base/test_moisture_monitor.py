"""Tests for moisture_monitor.py. Run: python test_moisture_monitor.py"""
import csv
import io
import sys
import tempfile
import types
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import moisture_monitor as mm

GOOD = "t=7 raw=2100 moisture=41% state=IDLE\n"


def run(*args):
    out = io.StringIO()
    with redirect_stdout(out), redirect_stderr(out):
        code = mm.main([str(a) for a in args])
    return code, out.getvalue()


def reads_a_line(t):
    assert mm.parse(GOOD) == (7, 2100, 41, "IDLE")
    assert mm.parse("raw=2100 moisture=41% state=IDLE") == (None, 2100, 41, "IDLE")  # older firmware
    assert mm.parse("raw=0 moisture=-1% state=NOT CALIBRATED\r\n") == (None, 0, None, "NOT CALIBRATED")


def refuses_damaged_lines(t):
    for bad in ("", "raw=21", "raw=5000 moisture=41% state=IDLE", "raw=10 moisture=101% state=IDLE", "raw=10 moisture=-5% state=IDLE",
                "raw=1raw=2100 moisture=41% state=IDLE", "raw=10 moisture=4% state==1+1", "DRY saved: 2800. Calibration ready"):
        assert mm.parse(bad) is None, bad


def summary_counts(t):
    s = mm.Summary()
    mm.collect([GOOD, "boot text\n", "\n", "raw=2500 moisture=20% state=WATERING\n", "raw=2400 moisture=30% state=WATERING\n",
                "raw=0 moisture=-1% state=CHECK SENSOR\n", "raw=2500 moisture=20% state=WATERING\n"], s)
    assert (s.count, s.ignored, s.pump_starts, s.last) == (5, 1, 2, "WATERING")
    text = s.text()
    assert "lowest 20%, average 27.8%, highest 41%" in text and "Unusable moisture readings: 1" in text


def writes_and_extends_csv(t):
    log, out = t / "log.txt", t / "out.csv"
    log.write_text(GOOD + "raw=0 moisture=-1% state=CHECK SENSOR\n", "utf-8")
    assert run(log, "--csv", out)[0] == 0 and run(log, "--csv", out)[0] == 0
    rows = list(csv.reader(out.open(newline="")))
    assert rows == [mm.HEADER] + [["", "7", "2100", "41", "IDLE"], ["", "", "0", "", "CHECK SENSOR"]] * 2


def leaves_other_files_alone(t):
    log = t / "log.txt"
    log.write_text(GOOD, "utf-8")
    code, text = run(log, "--csv", log)
    assert code == 2 and "left alone" in text and log.read_text("utf-8") == GOOD


def reads_powershell_logs(t):
    (t / "log.txt").write_text(GOOD, "utf-16")
    assert run(t / "log.txt")[0] == 0


def says_when_nothing_was_found(t):
    (t / "log.txt").write_bytes(b"\xff\x00garbage\n")
    code, text = run(t / "log.txt")
    assert code == 1 and "No readings found" in text
    assert run(t / "missing.txt")[0] == 2


def reads_a_port_until_stopped(t):
    calls = []

    class Port:
        def __init__(self, **options): calls.append(options)
        def open(self): calls.append((self.port, self.dtr, self.rts))
        def __enter__(self): return self
        def __exit__(self, *_): calls.append("closed")

        def readline(self):
            if len(calls) > 2:
                raise KeyboardInterrupt
            calls.append("read")
            return GOOD.encode()

    before = sys.modules.get("serial")
    try:
        sys.modules["serial"] = types.SimpleNamespace(Serial=Port, SerialException=OSError)
        code, text = run("--port", "COM9", "--csv", t / "live.csv")
        assert code == 0 and "Readings: 1" in text and calls[1] == ("COM9", False, False)
        assert list(csv.reader((t / "live.csv").open(newline="")))[1][0]  # live readings carry a time
        sys.modules["serial"] = None  # makes the import fail, as when pyserial is not installed
        code, text = run("--port", "COM9")
        assert code == 2 and "pip install pyserial" in text
    finally:
        sys.modules.pop("serial")
        if before:
            sys.modules["serial"] = before


def goes_on_after_a_pulled_cable(t):
    events = [GOOD, "pulled", "gone", "gone", "t=2 raw=2200 moisture=38% state=RESTING\n", "stop"]

    class Port:
        def __init__(self, **_): pass

        def open(self):
            if events[0] == "gone":
                events.pop(0)
                raise OSError("no such port")

        def __enter__(self): return self
        def __exit__(self, *_): pass

        def readline(self):
            now = events.pop(0)
            if now == "pulled":
                raise OSError("device removed")
            if now == "stop":
                raise KeyboardInterrupt
            return now.encode()

    before, sleep = sys.modules.get("serial"), mm.time.sleep
    try:
        sys.modules["serial"] = types.SimpleNamespace(Serial=Port, SerialException=OSError)
        mm.time.sleep = lambda _: None
        code, text = run("--port", "COM9", "--csv", t / "live.csv")
        assert code == 0 and text.count("Lost COM9") == 1 and "COM9 is back" in text and "Readings: 2" in text
        assert [r[1] for r in csv.reader((t / "live.csv").open(newline=""))] == ["board_seconds", "7", "2"]  # 2: the board started again
        events[:] = ["gone"]
        assert run("--port", "COM9")[0] == 2  # never there: say so, do not wait
    finally:
        mm.time.sleep = sleep
        sys.modules.pop("serial")
        if before:
            sys.modules["serial"] = before


if __name__ == "__main__":
    failed = 0
    for test in (reads_a_line, refuses_damaged_lines, summary_counts, writes_and_extends_csv, leaves_other_files_alone, reads_powershell_logs,
                 says_when_nothing_was_found, reads_a_port_until_stopped, goes_on_after_a_pulled_cable):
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
