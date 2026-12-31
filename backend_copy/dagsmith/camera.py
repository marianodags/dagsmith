"""The physical camera of this PC, and the web addresses for camera and vision.

A camera is opened only by `capture`, after your click in the browser. No agent, task or start of Dagsmith calls it, and no picture is kept:
it goes to your browser and nowhere else. What lies in a picture is judged by vision.py, with fixed rules and no AI model.
"""
import base64
import io
import tempfile
import threading
from pathlib import Path
from typing import Annotated, Literal

import numpy as np
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi import Path as InPath
from PIL import Image
from pydantic import BaseModel, Field, StringConstraints
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from . import vision
from .db import Project, session
from .microfactory_host import frames
from .projects import FOLDERS, workspace
from .safety import SafetyClass, audit, run_tool

router = APIRouter(prefix="/vision")
DB = Annotated[Session, Depends(session)]
_camera, _measuring = threading.Lock(), threading.Lock()
METHOD = "Image processing with fixed rules. No AI model is used, and none was built"


class Look(BaseModel):
    """`picture` is what the rules saw, cut to 640 x 480, so the box and the outline fit on it."""
    category: Literal[vision.CATEGORIES]
    shape: str
    confidence: float
    shape_confidence: float
    box: list[int] | None  # left, top, width, height
    centre: list[int] | None
    area: int
    outline: list[list[int]]
    why: str
    problem: str
    ms: float
    picture: str | None = None


class Sample(Look):
    kind: str
    truth: str
    truth_shape: str


def _look(answer: dict, picture: np.ndarray | None) -> dict:
    if picture is None:
        return answer
    out = io.BytesIO()
    Image.fromarray(picture).save(out, "JPEG", quality=88)
    return answer | {"picture": f"data:image/jpeg;base64,{base64.b64encode(out.getvalue()).decode()}"}


# --- the camera ---

class CameraOut(BaseModel):
    id: str
    name: str


class Cameras(BaseModel):
    ffmpeg: bool
    cameras: list[CameraOut]
    note: str


def _found() -> tuple[str | None, list[dict]]:
    """Asks Windows for its cameras through ffmpeg. This opens none of them."""
    exe = frames.find_ffmpeg()
    if not exe:
        return None, []
    try:
        ran = run_tool(exe, frames.LIST, safety_class=SafetyClass.HARDWARE_INSPECTION, timeout=20)
    except OSError as e:
        raise HTTPException(502, "ffmpeg did not start, so the cameras are not known") from e
    if ran.timed_out:
        raise HTTPException(504, "ffmpeg did not list the cameras in time")
    return exe, frames.cameras(ran.output)


@router.get("/cameras")
def cameras() -> Cameras:
    exe, found = _found()
    return Cameras(ffmpeg=bool(exe), cameras=[CameraOut(id=c["id"], name=c["name"]) for c in found],
                   note="ffmpeg is not installed. It reads the camera" if not exe else "" if found else "Windows lists no camera")


class CaptureIn(BaseModel):
    camera: Annotated[str, StringConstraints(max_length=12, pattern="^[0-9a-f]{12}$")]
    i_want_to_open_the_camera: Literal[True]  # only the button on the page sends it


def _take(exe: str, device: str) -> tuple[dict, np.ndarray | None]:
    """Opens the camera for about two seconds. The pictures lie in a private folder until the last one is read, then they are gone."""
    with tempfile.TemporaryDirectory(prefix="dagsmith-camera-") as temp:
        try:
            ran = run_tool(exe, frames.burst(device, Path(temp)), safety_class=SafetyClass.HARDWARE_INSPECTION, timeout=15)
        except OSError:
            return vision.failed("no picture", "ffmpeg did not start"), None
        files = sorted(Path(temp).glob("*.png"))
        if ran.timed_out:
            return vision.failed("timeout", "The camera gave no picture within 15 seconds"), None
        if not files:
            return vision.failed(*frames.why(ran.output)), None
        try:
            shots = [vision.load(f.read_bytes()) for f in files]
        except vision.BadPicture:
            return vision.failed("no picture", "The camera's picture is damaged"), None
    last = shots[-1]
    frozen = len(shots) > 1 and all(np.array_equal(last, s) for s in shots[:-1])
    return vision.look(last, last if frozen else None), last


@router.post("/capture")
def capture(body: CaptureIn, db: DB) -> Look:
    """Takes one picture after your click. The name in the command comes from Windows' own list, never from the request."""
    if not _camera.acquire(blocking=False):
        raise HTTPException(409, "The camera is already taking a picture")
    try:
        exe, found = _found()
        device = next((c for c in found if c["id"] == body.camera), None)
        if not device:
            answer, picture = vision.failed("missing", "This camera is not in the list any more. Check its cable, then list the cameras again"), None
        else:
            audit(db, "camera.open", SafetyClass.HARDWARE_INSPECTION, "ok", f"{device['name']}: opened for one picture after your click. Nothing is kept")
            db.commit()
            answer, picture = _take(exe, device["device"])
        audit(db, "camera.capture", SafetyClass.HARDWARE_INSPECTION, "failed" if picture is None else "ok", answer["problem"] or "One picture taken, shown in the browser only")
        db.commit()
        return Look(**_look(answer, picture))
    finally:
        _camera.release()


# --- your own picture, the drawn ones, and the measured numbers ---

def _judge(body: bytes) -> dict:
    picture = vision.load(body)
    return _look(vision.look(picture), picture)


@router.post("/look")
async def look(request: Request) -> Look:
    """The body is the picture file itself. It is judged in memory and not kept."""
    body = bytearray()
    async for chunk in request.stream():
        body += chunk
        if len(body) > vision.MAX_BYTES:
            raise HTTPException(413, f"The picture is larger than {vision.MAX_BYTES // 1_000_000} MB")
    try:
        return Look(**await run_in_threadpool(_judge, bytes(body)))
    except vision.BadPicture as e:
        raise HTTPException(422, str(e)) from e


@router.get("/sample/{n}")
def sample(n: Annotated[int, InPath(ge=0, le=9999)]) -> Sample:
    """One drawn picture, what is really in it, and what the rules say."""
    picture, truth = vision.drawn(n)
    return Sample(**_look(vision.look(picture), picture), kind=truth["kind"], truth=truth["category"], truth_shape=truth["shape"])


class EvaluateIn(BaseModel):
    pictures: Literal["tuning", "held_out", "own"] = "held_out"
    count: int = Field(100, ge=20, le=200)
    project_id: str | None = Field(None, max_length=32)
    folder: Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)] = ""  # inside the project's own folder


def _own_files(db: Session, project_id: str | None, name: str) -> list[Path]:
    project = db.get(Project, project_id) if project_id else None
    if not project:
        raise HTTPException(404, "Choose a project. Your pictures must lie in its folder")
    base = workspace(project).resolve()
    folder = (base / name).resolve()  # where it really is, so neither a link nor ".." leads out of the project
    if not folder.is_relative_to(base) or folder == base or folder.relative_to(base).parts[0] not in FOLDERS or not folder.is_dir():
        raise HTTPException(422, "Give a folder inside the project, such as tests/pictures")
    files = sorted(f for f in folder.iterdir() if f.suffix.lower() in frames.SUFFIXES and f.is_file() and f.resolve().is_relative_to(base))
    if not files:
        raise HTTPException(422, "There is no PNG, JPEG, BMP or WebP picture in this folder")
    return files


@router.post("/evaluate")
def evaluate(body: EvaluateIn, db: DB) -> dict:
    """Measures the rules now, for 25 seconds at most. The numbers are worked out from every single answer and never stored ones."""
    files = _own_files(db, body.project_id, body.folder)[:body.count] if body.pictures == "own" else []
    db.rollback()  # hold no old view of the database meanwhile
    if not _measuring.acquire(blocking=False):
        raise HTTPException(409, "A measurement is running. Wait for it")
    try:
        made = vision.evaluate_files(files, 25) if files else vision.evaluate(vision.TUNING if body.pictures == "tuning" else vision.HELD_OUT, body.count, 25)
    finally:
        _measuring.release()
    notes = [METHOD] if files else [METHOD, "These pictures are drawn by code, so they say nothing about real light, dirt or lenses. Real photos are still untested",
                                    "The rules were tuned on this set" if body.pictures == "tuning" else "The rules were not tuned on this set, but the same code draws both sets"]
    return made | {"set": body.pictures, "sure": vision.SURE, "notes": notes}
