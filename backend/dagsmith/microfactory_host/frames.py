"""Where pictures come from: a camera on this PC, through ffmpeg on Windows, or a folder of picture files.

This is the camera part only. What lies in a picture is the work of vision.py. Listing cameras opens none of them.
"""
import hashlib
import os
import re
import shutil
import subprocess
import threading
import time
from pathlib import Path

import numpy as np

if __package__:  # inside Dagsmith. In your project both files lie side by side
    from .. import vision
else:
    import vision

SUFFIXES = {".png", ".jpg", ".jpeg", ".bmp", ".webp"}
LIST = ["-hide_banner", "-list_devices", "true", "-f", "dshow", "-i", "dummy"]
_CROP = f"scale={vision.WIDTH}:{vision.HEIGHT}:force_original_aspect_ratio=increase,crop={vision.WIDTH}:{vision.HEIGHT}"


def find_ffmpeg() -> str | None:
    """ffmpeg from the path, or from the folder where winget puts its programs."""
    link = Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft/WinGet/Links/ffmpeg.exe"
    return shutil.which("ffmpeg") or (str(link) if link.is_file() else None)


def cameras(text: str) -> list[dict]:
    """The video devices in ffmpeg's list. Windows gives each a second, unique name, which also tells two equal cameras apart."""
    found = []
    for name, kind, unique in re.findall(r'"([^"\r\n]+)" \(([^)\r\n]*)\)(?:\s*\[[^\]\r\n]*\]\s*Alternative name "([^"\r\n]+)")?', text):
        device = unique or name
        if "video" in kind and ":" not in device:  # ffmpeg reads what follows a colon as a second device
            found.append({"id": hashlib.sha256(device.encode()).hexdigest()[:12], "name": name, "device": device})
    return found


def burst(device: str, folder: Path) -> list[str]:
    """Opens the camera for about two seconds and keeps eight pictures. The first ones are often dark, so only the last is used."""
    return ["-hide_banner", "-loglevel", "error", "-f", "dshow", "-i", f"video={device}", "-an", "-vf", f"fps=5,{_CROP}", "-frames:v", "8", str(folder / "%02d.png")]


def why(text: str) -> tuple[str, str]:
    """ffmpeg's message as one word for programs and a sentence for people."""
    low = text.lower()
    if "could not run graph" in low or "in use" in low or "access is denied" in low or "permission denied" in low:
        return "busy", "The camera is in use by another program, or Windows does not allow it. Close the other program and check the camera settings of Windows"
    if "could not find video device" in low or "none found" in low or "no such" in low:
        return "missing", "The camera is not there. Check its cable"
    return "no picture", "The camera gave no picture"


class Folder:
    """Picture files in the order of their names, one for each object."""
    def __init__(self, folder):
        self.files = sorted(f for f in Path(folder).iterdir() if f.suffix.lower() in SUFFIXES and f.is_file())
        if not self.files:
            raise ValueError(f"No PNG, JPEG, BMP or WebP picture in {folder}")
        self.next, self.shown = 0, {}

    def look(self, thing: str = "") -> dict:
        if not thing or thing not in self.shown:  # asked again about the same object: the same picture
            if self.next >= len(self.files):
                return vision.failed("no picture", "The folder has no picture left")
            self.shown = {thing: self.files[self.next]}
            self.next += 1
        file = self.shown[thing]
        try:
            if file.stat().st_size > vision.MAX_BYTES:
                raise vision.BadPicture("The picture is too large")
            return vision.look(vision.load(file.read_bytes()))
        except (vision.BadPicture, OSError) as e:
            return vision.failed("no picture", f"{file.name}: {e}")

    def close(self) -> None:
        pass


class Camera:
    """Keeps one camera open while the program runs, because opening it takes seconds. Always holds the newest picture."""
    SIZE = vision.WIDTH * vision.HEIGHT * 3

    def __init__(self, command: list[str], wait: float = 0.6, still: float = 1.0):
        self.wait, self.still = wait, still
        self.picture, self.at, self.changed, self.said = None, 0.0, 0.0, b""
        self.news = threading.Condition()
        self.program = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        for job in (self._pictures, self._messages):
            threading.Thread(target=job, daemon=True).start()

    @classmethod
    def open(cls, name: str) -> "Camera":
        """Only a camera from Windows' own list, by its full name."""
        exe = find_ffmpeg()
        if not exe:
            raise ValueError("ffmpeg is not installed, and the camera needs it")
        found = [c for c in cameras(listed(exe)) if name in (c["name"], c["id"])]
        if len(found) != 1:
            raise ValueError(f"{'More than one camera has' if found else 'No camera has'} this name. See the list with --cameras, and use the id")
        return cls([exe, "-hide_banner", "-loglevel", "error", "-f", "dshow", "-i", f"video={found[0]['device']}", "-an", "-vf", _CROP, "-f", "rawvideo", "-pix_fmt", "rgb24", "-"])

    def _pictures(self) -> None:
        while len(data := self.program.stdout.read(self.SIZE)) == self.SIZE:
            picture = np.frombuffer(data, np.uint8).reshape(vision.HEIGHT, vision.WIDTH, 3)
            with self.news:
                self.at = time.monotonic()
                if self.picture is None or not np.array_equal(picture, self.picture):
                    self.changed = self.at
                self.picture = picture
                self.news.notify_all()

    def _messages(self) -> None:
        while data := self.program.stderr.read1(4096):
            self.said = (self.said + data)[-4000:]

    def look(self, thing: str = "") -> dict:
        """Judges a picture that was taken after this call, so never one of the object before."""
        asked = time.monotonic() + 0.1  # a picture may sit in the pipe for a moment
        with self.news:
            fresh = self.news.wait_for(lambda: self.at > asked, self.wait)
            picture, frozen = self.picture, self.at - self.changed >= self.still
        if not fresh:
            return vision.failed(*(why(self.said.decode("utf-8", "replace")) if self.program.poll() is not None else ("timeout", "The camera gave no new picture in time")))
        return vision.look(picture, picture if frozen else None)

    def close(self) -> None:
        self.program.kill()
        self.program.wait()


def listed(exe: str) -> str:
    """ffmpeg's own list of devices. It opens none, and always ends with an error code."""
    return subprocess.run([exe, *LIST], stdin=subprocess.DEVNULL, capture_output=True, timeout=20).stderr.decode("utf-8", "replace")
