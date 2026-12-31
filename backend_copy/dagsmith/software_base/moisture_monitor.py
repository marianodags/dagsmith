"""Reads the watering controller's serial lines, saves them as CSV and prints a summary.

It only listens. It never sends a command to the board. Use it on USB only, with the 5 V supply unplugged:
never connect both. The pump has no power then, so this never runs while the pump does. Needs Python 3.8 or newer and nothing else,
except pyserial when you read a serial port directly (pip install pyserial).

  python moisture_monitor.py log.txt --csv readings.csv     read a saved log
  python moisture_monitor.py --port COM3 --csv readings.csv read the board, Ctrl+C to stop. It waits when the cable is pulled
  some-program | python moisture_monitor.py                 read another program's output
"""
import argparse
import csv
import re
import sys
import time
from collections import Counter
from datetime import datetime
from pathlib import Path

LINE = re.compile(r"(\d{1,10}),(\d{1,4}),(\d{0,3}),([A-Z][A-Z ]{0,30})")
HEADER = ["received_at", "board_seconds", "raw", "moisture_percent", "state"]


def parse(line):
    """(seconds since the board started, raw, moisture or None, state), or None when this is not a complete reading. The board leaves moisture empty when it cannot trust the reading."""
    m = LINE.fullmatch(line.strip())
    if not m:
        return None
    raw, moisture = int(m[2]), int(m[3]) if m[3] else None
    if raw > 4095 or (moisture or 0) > 100:  # more than the board's 12-bit input or 100 percent: a damaged line
        return None
    return int(m[1]), raw, moisture, m[4].strip()


class Summary:
    def __init__(self):
        self.count = self.ignored = self.pump_starts = 0
        self.moisture, self.states, self.last = [], Counter(), None

    def add(self, reading):
        *_, moisture, state = reading
        self.count += 1
        if moisture is not None:
            self.moisture.append(moisture)
        if state == "WATERING" and self.last is not None and self.last != "WATERING":
            self.pump_starts += 1
        self.states[state] += 1
        self.last = state

    def text(self):
        if not self.count:
            return f"No readings found. {self.ignored} other lines were ignored."
        rows = [f"Readings: {self.count}, other lines ignored: {self.ignored}"]
        if self.moisture:
            m = self.moisture
            rows.append(f"Moisture: lowest {min(m)}%, average {sum(m) / len(m):.1f}%, highest {max(m)}%")
        rows += [f"Unusable moisture readings: {self.count - len(self.moisture)}", f"Changes to WATERING seen: {self.pump_starts}",
                 "States: " + ", ".join(f"{k} {n}" for k, n in self.states.most_common()), f"Last state: {self.last}"]
        return "\n".join(rows)


def open_csv(path):
    """Adds to an earlier CSV of this program, and refuses to touch any other file."""
    path = Path(path)
    if path.exists() and path.stat().st_size:
        with path.open(newline="", encoding="utf-8", errors="replace") as f:
            if f.readline().strip() != ",".join(HEADER):
                raise ValueError(f"{path} is not a CSV made by this program, so it was left alone")
        return path.open("a", newline="", encoding="utf-8")
    out = path.open("w", newline="", encoding="utf-8")
    csv.writer(out).writerow(HEADER)
    return out


def collect(lines, summary, out=None, live=False):
    writer = csv.writer(out) if out else None
    for line in lines:
        reading = parse(line)
        if reading is None:
            summary.ignored += bool(line.strip())
            continue
        summary.add(reading)
        if writer:
            seconds, raw, moisture, state = reading
            # A saved log has no times in it, so the column stays empty instead of showing a wrong one.
            writer.writerow([datetime.now().isoformat(timespec="seconds") if live else "", seconds, raw, "" if moisture is None else moisture, state])
            out.flush()
        if live:
            print(line.strip(), flush=True)


def file_lines(path):
    with open(path, "rb") as f:
        wide = f.read(2) in (b"\xff\xfe", b"\xfe\xff")  # Windows PowerShell saves logs as UTF-16
    with open(path, encoding="utf-16" if wide else "utf-8-sig", errors="replace") as f:
        yield from f


def port_lines(port, wait=2):
    try:
        import serial
    except ImportError:
        raise ValueError("Reading a port needs pyserial: pip install pyserial. Or save the output to a file and read that") from None
    opened = connected = False
    while True:
        board = serial.Serial(baudrate=115200, timeout=2)
        board.dtr = board.rts = False  # these lines can restart the board
        board.port = port
        try:
            board.open()
            with board:
                if opened:
                    print(f"{port} is back", file=sys.stderr)
                opened = connected = True
                while True:
                    yield board.readline().decode("utf-8", "replace")
        except (OSError, serial.SerialException) as e:
            if not opened:  # a wrong port name, not a pulled cable
                raise ValueError(f"Cannot open {port}: {e}") from None
            if connected:
                print(f"Lost {port}. Waiting for it, Ctrl+C to stop", file=sys.stderr)
            connected = False
            time.sleep(wait)


def main(argv=None):
    p = argparse.ArgumentParser(description="Reads the watering controller's serial lines, saves them as CSV and prints a summary.")
    p.add_argument("log", nargs="?", help="saved log file. Without it, standard input is read")
    p.add_argument("--port", help="read this serial port instead, such as COM3")
    p.add_argument("--csv", help="add the readings to this CSV file")
    a = p.parse_args(argv)
    if a.log and a.port:
        p.error("give a log file or a port, not both")
    summary, out = Summary(), None
    try:
        if a.port:
            print("USB only: keep the 5 V supply unplugged while this runs. The pump has no power then", file=sys.stderr)
            lines = port_lines(a.port)
        elif a.log:
            lines = file_lines(a.log)
        else:
            lines = (b.decode("utf-8", "replace") for b in sys.stdin.buffer)
        out = open_csv(a.csv) if a.csv else None
        collect(lines, summary, out, live=not a.log)
    except KeyboardInterrupt:
        pass
    except (OSError, ValueError) as e:
        print(f"Stopped: {e}", file=sys.stderr)
        if summary.count:
            print(summary.text())
        return 2
    finally:
        if out:
            out.close()
    print(summary.text())
    return 0 if summary.count else 1


if __name__ == "__main__":
    sys.exit(main())
