"""Speech on this computer only. A recording stays in memory for one request and is never written, logged or sent anywhere.

Answers are read aloud by your own KokoroTTS server. Text goes to this computer's address only, and there is no other voice to fall back to.
"""
import io
import logging
import os
import sys
import threading
import wave
from importlib.util import find_spec

import httpx
from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

from . import config

log = logging.getLogger("dagsmith.voice")
MAX_SECONDS = 60
RATE = 16_000
MAX_BYTES = MAX_SECONDS * RATE * 2 + 4096  # room for the header
# Without tokenizer.json faster-whisper would fetch one from the internet.
MODEL_FILES = ("model.bin", "config.json", "tokenizer.json")
KOKORO = f"http://127.0.0.1:{int(os.environ.get('DAGSMITH_KOKORO_PORT', 7860))}"
SPEAKER = os.environ.get("DAGSMITH_KOKORO_VOICE", "am_liam")

router = APIRouter()
_lock = threading.Lock()  # one transcription at a time: it uses the whole CPU
_model = None


class VoiceStatus(BaseModel):
    ready: bool
    engine: bool  # faster-whisper is installed
    model: bool  # a model is in the local folder
    folder: str
    help: str
    max_seconds: int = MAX_SECONDS
    speaks: bool  # KokoroTTS answers
    speaker: str = SPEAKER


def _hearing() -> dict:
    """If speech can become text here. Reading aloud is another program, so this never waits for it."""
    folder = config.DATA / "voice-model"
    engine = find_spec("faster_whisper") is not None
    missing = [f for f in MODEL_FILES if not (folder / f).is_file()]
    steps = []
    if not engine:
        steps.append(f'Install the speech program: "{sys.executable}" -m pip install faster-whisper')
    if missing:
        steps.append(f"Put a faster-whisper model, for example Systran/faster-whisper-small from huggingface.co, in {folder}. Missing: {', '.join(missing)}")
    return {"ready": not steps, "engine": engine, "model": not missing, "folder": str(folder), "help": ". ".join([*steps, "Then restart Dagsmith"]) if steps else ""}


@router.get("/voice/status")
def status() -> VoiceStatus:
    try:
        speaks = httpx.get(f"{KOKORO}/health", timeout=2, trust_env=False).is_success
    except httpx.HTTPError:
        speaks = False
    return VoiceStatus(speaks=speaks, **_hearing())


class Transcript(BaseModel):
    text: str  # empty when no speech was heard
    language: str
    seconds: float


def check_wav(body: bytes) -> float:
    """Length in seconds of a 16 kHz, mono, 16 bit recording. Anything else is refused before the speech program sees it."""
    try:
        with wave.open(io.BytesIO(body)) as w:
            kind = (w.getnchannels(), w.getsampwidth(), w.getframerate(), w.getcomptype())
            frames, data = w.getnframes(), w.readframes(MAX_SECONDS * RATE + 1)
    except (wave.Error, EOFError, ValueError, RuntimeError) as e:
        raise HTTPException(400, "This is not a WAV recording Dagsmith can read") from e
    if kind != (1, 2, RATE, "NONE"):
        raise HTTPException(400, "The recording must be 16 kHz, mono, 16 bit WAV")
    if frames > MAX_SECONDS * RATE:
        raise HTTPException(413, f"The recording is longer than {MAX_SECONDS} seconds")
    if not frames or len(data) != frames * 2:
        raise HTTPException(400, "The recording is empty or damaged")
    return frames / RATE


def _transcribe(body: bytes, seconds: float) -> Transcript:
    global _model
    with _lock:
        if _model is None:
            from faster_whisper import WhisperModel
            _model = WhisperModel(str(config.DATA / "voice-model"), device="cpu", compute_type="int8", local_files_only=True)
        segments, info = _model.transcribe(io.BytesIO(body), vad_filter=True)
        return Transcript(text=" ".join(s.text.strip() for s in segments).strip(), language=info.language, seconds=round(seconds, 1))


@router.post("/voice/transcribe")
async def transcribe(request: Request) -> Transcript:
    """The body is the WAV itself. The text goes back to you to read and correct, nothing is carried out here."""
    if not (state := _hearing())["ready"]:
        raise HTTPException(409, state["help"])
    body = bytearray()
    async for chunk in request.stream():
        body += chunk
        if len(body) > MAX_BYTES:
            raise HTTPException(413, f"The recording is too large. {MAX_SECONDS} seconds is the limit")
    seconds = check_wav(bytes(body))
    try:
        return await run_in_threadpool(_transcribe, bytes(body), seconds)
    except Exception as e:
        log.exception("Transcription failed")
        raise HTTPException(500, f"The speech program failed with {type(e).__name__}. The Dagsmith window has the details") from e


class SpeakIn(BaseModel):
    text: str = Field(min_length=1, max_length=4000)


@router.post("/voice/speak")
def speak(body: SpeakIn) -> Response:
    """Reads one answer aloud. It returns sound and carries out nothing."""
    try:
        r = httpx.post(f"{KOKORO}/v1/audio/speech", json={"model": "kokoro", "input": body.text, "voice": SPEAKER, "response_format": "mp3"}, timeout=httpx.Timeout(120, connect=3),
                       trust_env=False)  # a system proxy must not see the text
    except httpx.TimeoutException as e:
        raise HTTPException(504, "KokoroTTS took too long to read this") from e
    except httpx.HTTPError as e:
        raise HTTPException(409, f"KokoroTTS is not running at {KOKORO}. Start its Docker container, then try again") from e
    if not r.is_success or not r.headers.get("content-type", "").startswith("audio/"):
        raise HTTPException(502, f"KokoroTTS could not read this. It answered {r.status_code}")
    return Response(r.content, media_type="audio/mpeg")
