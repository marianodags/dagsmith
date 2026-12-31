import io
import struct
import sys
import wave
from types import SimpleNamespace

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from dagsmith import config, voice


def wav(seconds=1.0, channels=1, width=2, rate=16000):
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setparams((channels, width, rate, 0, "NONE", ""))
        w.writeframes(bytes(int(seconds * rate) * channels * width))
    return out.getvalue()


@pytest.fixture
def web():
    app = FastAPI()
    app.include_router(voice.router)
    return TestClient(app)


@pytest.fixture
def whisper(monkeypatch, tmp_path):
    """A stand-in for faster-whisper and its model folder."""
    calls = []

    class WhisperModel:
        def __init__(self, path, **options):
            calls.append((path, options))

        def transcribe(self, audio, **options):
            calls.append((len(audio.read()), options))
            return iter([SimpleNamespace(text=" Plan the"), SimpleNamespace(text=" waterer. ")]), SimpleNamespace(language="en")
    monkeypatch.setitem(sys.modules, "faster_whisper", SimpleNamespace(WhisperModel=WhisperModel))
    monkeypatch.setattr(voice, "find_spec", lambda name: object())
    monkeypatch.setattr(voice, "_model", None)
    monkeypatch.setattr(config, "DATA", tmp_path)
    (tmp_path / "voice-model").mkdir()
    for name in voice.MODEL_FILES:
        (tmp_path / "voice-model" / name).write_text("x")
    return calls


def test_speech_becomes_text_offline_and_leaves_no_file(web, whisper, tmp_path):
    before = sorted(tmp_path.rglob("*"))
    assert web.get("/voice/status").json()["ready"] is True
    for _ in range(2):
        assert web.post("/voice/transcribe", content=wav(1.5)).json() == {"text": "Plan the waterer.", "language": "en", "seconds": 1.5}
    assert whisper[0] == (str(tmp_path / "voice-model"), {"device": "cpu", "compute_type": "int8", "local_files_only": True})
    assert len(whisper) == 3  # the model is loaded once
    assert sorted(tmp_path.rglob("*")) == before


def test_missing_engine_or_model_gives_help(web, whisper, monkeypatch, tmp_path):
    (tmp_path / "voice-model" / "tokenizer.json").unlink()
    r = web.post("/voice/transcribe", content=wav())
    assert r.status_code == 409 and "tokenizer.json" in r.json()["detail"]
    monkeypatch.setattr(voice, "find_spec", lambda name: None)
    r = web.post("/voice/transcribe", content=wav())
    assert r.status_code == 409 and "pip install faster-whisper" in r.json()["detail"]
    s = web.get("/voice/status").json()
    assert (s["ready"], s["engine"], s["model"]) == (False, False, False) and whisper == []


def test_bad_recordings_never_reach_the_engine(web, whisper):
    good = wav()
    cases = [(b"", 400), (b"hello", 400), (b"OggS" + good[4:], 400), (good[:30], 400), (good[:-100], 400), (wav(0), 400),
             (wav(channels=2), 400), (wav(width=1), 400), (wav(rate=44100), 400), (wav(61), 413), (wav(60) + bytes(5000), 413),
             (good[:40] + struct.pack("<I", 0xFFFFFFF0) + good[44:], 413),  # claims to be 4 GB
             (good[:22] + b"\0\0" + good[24:], 400), (good[:34] + b"\0\0" + good[36:], 400)]
    for body, code in cases:
        assert web.post("/voice/transcribe", content=body).status_code == code, (len(body), code)
    for cut in range(44):
        assert web.post("/voice/transcribe", content=good[:cut]).status_code == 400
    for at in range(44):  # one damaged header byte: refused or harmless, never a crash
        body = bytearray(good)
        body[at] ^= 0xFF
        assert web.post("/voice/transcribe", content=bytes(body)).status_code in (200, 400, 413)


def test_too_large_is_stopped_while_reading(web, whisper):

    def endless():
        for _ in range(100):
            yield bytes(200_000)
    assert web.post("/voice/transcribe", content=endless()).status_code == 413 and whisper == []


def test_engine_failure_is_reported(web, whisper, monkeypatch):
    def broken(*_, **__):
        raise RuntimeError("secret path")
    monkeypatch.setattr(sys.modules["faster_whisper"], "WhisperModel", broken)
    r = web.post("/voice/transcribe", content=wav())
    assert r.status_code == 500 and "RuntimeError" in r.json()["detail"] and "secret" not in r.json()["detail"]


def test_reading_aloud_uses_only_your_own_kokoro(web, monkeypatch):
    sent = []

    def post(url, json, timeout, trust_env):
        assert trust_env is False  # no system proxy
        sent.append((url, json))
        return httpx.Response(200, content=b"sound", headers={"content-type": "audio/mpeg"})
    monkeypatch.setattr(voice.httpx, "post", post)
    r = web.post("/voice/speak", json={"text": "Hello"})
    assert r.content == b"sound" and r.headers["content-type"] == "audio/mpeg"
    assert sent[0][0].startswith("http://127.0.0.1:") and sent[0][1]["voice"] == "am_liam"
    monkeypatch.setattr(voice.httpx, "post", lambda *a, **k: httpx.Response(200, text="<html>", headers={"content-type": "text/html"}))
    assert web.post("/voice/speak", json={"text": "Hello"}).status_code == 502

    def down(*a, **k):
        raise httpx.ConnectError("no")
    monkeypatch.setattr(voice.httpx, "post", down)
    monkeypatch.setattr(voice.httpx, "get", down)
    r = web.post("/voice/speak", json={"text": "Hello"})
    assert r.status_code == 409 and "KokoroTTS is not running" in r.json()["detail"] and web.get("/voice/status").json()["speaks"] is False
