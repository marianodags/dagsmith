"""The camera and the vision addresses. No real camera is opened: ffmpeg is a stand-in that writes files like the real one."""
import base64
import io
import json

import numpy as np
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import select

from dagsmith import camera, vision
from dagsmith.db import AuditLog, Project
from dagsmith.projects import workspace
from dagsmith.safety import ToolResult

LIST = """[in#0 @ 0a] "Front Camera" (video)
[in#0 @ 0a]   Alternative name "@device_pnp_front"
[in#0 @ 0a] "Bad: name" (video)
[in#0 @ 0a] "Old style" (none)
[in#0 @ 0a]   Alternative name "@device_sw_old"
[in#0 @ 0a] "Microphone" (audio)
[in#0 @ 0a]   Alternative name "@device_cm_mic"
Error opening input file dummy."""


@pytest.fixture
def web(client):  # `client` makes the empty database
    app = FastAPI()
    app.include_router(camera.router, prefix="/api")
    return TestClient(app)


class Ffmpeg:
    """What ffmpeg was asked to do, and what it answers."""
    def __init__(self):
        self.calls, self.shots, self.result = [], [vision.drawn(n)[0] for n in (0, 20)], ToolResult(exit_code=0, output="")

    def __call__(self, exe, args, *, safety_class, timeout, **_):
        self.calls.append(args)
        assert isinstance(args, list) and safety_class == "HARDWARE_INSPECTION" and timeout <= 20
        if "-list_devices" in args:
            return ToolResult(exit_code=1, output=LIST)
        for i, shot in enumerate(self.shots):
            Image.fromarray(shot).save(args[-1] % (i + 1))
        return self.result

    opened = property(lambda self: [a for a in self.calls if "-list_devices" not in a])


@pytest.fixture
def ffmpeg(monkeypatch):
    fake = Ffmpeg()
    monkeypatch.setattr(camera, "run_tool", fake)
    monkeypatch.setattr(camera.frames, "find_ffmpeg", lambda: "ffmpeg.exe")
    return fake


def click(web, id=None, **more):
    id = id or web.get("/api/vision/cameras").json()["cameras"][0]["id"]
    return web.post("/api/vision/capture", json={"camera": id, "i_want_to_open_the_camera": True} | more)


def actions(dbs):
    dbs.rollback()
    return [(a.action, a.outcome) for a in dbs.scalars(select(AuditLog).where(AuditLog.action.like("camera.%")).order_by(AuditLog.id))]


def test_listing_opens_no_camera(web, ffmpeg, dbs):
    got = web.get("/api/vision/cameras").json()
    assert [c["name"] for c in got["cameras"]] == ["Front Camera"] and got["ffmpeg"] and "device" not in got["cameras"][0]
    assert ffmpeg.opened == [] and actions(dbs) == []


def test_one_click_takes_one_picture_and_keeps_none(web, ffmpeg, dbs):
    got = click(web).json()
    truth = vision.drawn(20)[1]
    assert got["category"] == truth["category"] and got["picture"].startswith("data:image/jpeg;base64,")
    (args,) = ffmpeg.opened
    assert "video=@device_pnp_front" in args
    assert actions(dbs) == [("camera.open", "ok"), ("camera.capture", "ok")]
    from pathlib import Path
    assert not Path(args[-1]).parent.exists()


@pytest.mark.parametrize("change", [{"i_want_to_open_the_camera": False}, {"i_want_to_open_the_camera": None}, {"camera": "Front Camera"}, {"camera": "video=x:audio"}])
def test_no_camera_opens_without_the_exact_click(web, ffmpeg, change):
    assert click(web, **change).status_code == 422 and ffmpeg.opened == []


def test_a_camera_that_is_not_listed_is_never_tried(web, ffmpeg, dbs):
    got = click(web, "0" * 12).json()
    assert (got["category"], got["problem"], got["picture"]) == ("failed", "missing", None) and ffmpeg.opened == [] and actions(dbs) == [("camera.capture", "failed")]


@pytest.mark.parametrize("shots,result,problem", [
    ([], ToolResult(exit_code=1, output="Could not run graph (sometimes caused by a device already in use by other application)"), "busy"),
    ([], ToolResult(exit_code=1, output="Could not find video device with name [x] among source devices"), "missing"),
    ([], ToolResult(exit_code=1, output=""), "no picture"), ([], ToolResult(exit_code=None, output="", timed_out=True), "timeout"),
    ([np.zeros((480, 640, 3), np.uint8)] * 3, None, "blank"), ([vision.drawn(0)[0]] * 3, None, "frozen")])
def test_every_camera_failure_is_named(web, ffmpeg, shots, result, problem):
    ffmpeg.shots, ffmpeg.result = shots, result or ffmpeg.result
    got = click(web).json()
    assert (got["category"], got["problem"]) == ("failed", problem) and got["why"]


def test_without_ffmpeg_it_says_what_is_missing(web, monkeypatch):
    monkeypatch.setattr(camera.frames, "find_ffmpeg", lambda: None)
    got = web.get("/api/vision/cameras").json()
    assert got == {"ffmpeg": False, "cameras": [], "note": "ffmpeg is not installed. It reads the camera"}


def test_ffmpeg_is_found_where_winget_puts_it(monkeypatch, tmp_path):
    monkeypatch.setattr(camera.frames.shutil, "which", lambda _: None)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    assert camera.frames.find_ffmpeg() is None
    link = tmp_path / "Microsoft/WinGet/Links/ffmpeg.exe"
    link.parent.mkdir(parents=True)
    link.touch()
    assert camera.frames.find_ffmpeg() == str(link)


def test_only_the_click_can_open_a_camera():
    """Nothing else in Dagsmith calls it: no agent, no start, no other page."""
    from pathlib import Path
    for file in Path(camera.__file__).parent.glob("*.py"):
        if file.name not in ("camera.py", "main.py"):
            text = file.read_text("utf-8")
            assert "camera.capture" not in text and "frames.burst" not in text and "import camera" not in text, file.name


def png(picture):
    out = io.BytesIO()
    Image.fromarray(picture).save(out, "PNG")
    return out.getvalue()


def test_your_own_picture_is_judged(web):
    n = next(n for n in range(100) if vision.drawn(n)[1]["category"] == "blue")
    got = web.post("/api/vision/look", content=png(vision.drawn(n)[0])).json()
    assert got["category"] == "blue" and Image.open(io.BytesIO(base64.b64decode(got["picture"].split(",")[1]))).size == (640, 480)


def test_a_broken_or_oversized_upload_is_refused(web):
    broken = web.post("/api/vision/look", content=png(vision.drawn(0)[0])[:5000])
    assert broken.status_code == 422 and "not a complete" in broken.json()["detail"]
    assert web.post("/api/vision/look", content=b"\0" * (vision.MAX_BYTES + 1)).status_code == 413


def test_a_sample_shows_the_truth_next_to_the_answer(web):
    got = web.get("/api/vision/sample/3").json()
    assert (got["truth"], got["kind"]) == (vision.drawn(3)[1]["category"], "shadow") and got["category"] == got["truth"]
    assert web.get("/api/vision/sample/-1").status_code == 422 and web.get("/api/vision/sample/10000").status_code == 422


def test_measuring_says_what_it_measured(web):
    got = web.post("/api/vision/evaluate", json={"pictures": "held_out", "count": 20}).json()
    assert got["pictures"] == 20 and got["seed"] == vision.HELD_OUT and got["set"] == "held_out" and any("Real photos are still untested" in n for n in got["notes"]) and "No AI model" in got["notes"][0]
    json.dumps(got)
    assert web.post("/api/vision/evaluate", json={"count": 5000}).status_code == 422


def test_own_pictures_come_only_from_the_project(web, dbs, tmp_path):
    project = Project(name="P", slug="p-vision", description="", disciplines=[])
    dbs.add(project)
    dbs.commit()
    folder = workspace(project) / "tests/pictures"
    folder.mkdir(parents=True)
    (workspace(project) / ".git").mkdir()
    (tmp_path / "red_disc.png").write_bytes(png(vision.drawn(0)[0]))
    ask = lambda folder, id=project.id: web.post("/api/vision/evaluate", json={"pictures": "own", "project_id": id, "folder": folder})
    assert ask("tests/pictures").status_code == 422  # still empty
    truth = vision.drawn(0)[1]
    (folder / f"{truth['category']}_{truth['shape']}.png").write_bytes(png(vision.drawn(0)[0]))
    got = ask("tests/pictures").json()
    assert got["pictures"] == got["right"] == 1 and got["source"] == "Your own pictures"
    for bad in (str(tmp_path), "../..", "tests/../../..", ".git", "tests/../.git", "", ".", "tests/nothing"):
        assert ask(bad).status_code == 422, bad
    assert ask("tests/pictures", "x").status_code == 404
