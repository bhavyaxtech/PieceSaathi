import hashlib
import io
import json
import subprocess
import wave
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import config
from app.main import create_app
from app.voice import stt, tts


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Iterator[TestClient]:
    monkeypatch.setenv("VOSK_MODEL_DIR", str(tmp_path / "missing-model"))
    monkeypatch.setenv("DATA_DIR", str(tmp_path / "data"))
    monkeypatch.delenv("SARVAM_API_KEY", raising=False)
    monkeypatch.setattr(config, "STATIC_DIR", tmp_path / "static")
    monkeypatch.setattr(config, "SAMPLES_DIR", tmp_path / "samples")
    monkeypatch.setattr(tts, "_piper_voice", lambda: None)
    monkeypatch.setattr(tts.shutil, "which", lambda program: None)
    with TestClient(create_app()) as client:
        yield client


def test_health_and_html(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json() == {
        "ok": True,
        "lang": "hi",
        "stt": "unavailable",
        "tts": "unavailable",
        "cloud_voice": "key_not_set",
    }
    monkeypatch.setenv("SARVAM_API_KEY", "test-value")
    assert client.get("/api/health").json()["cloud_voice"] == "configured"

    for path in ("/", "/index.html", "/some/frontend/path"):
        response = client.get(path)
        assert response.status_code == 200
        assert response.headers["content-type"].startswith("text/html")
        assert response.headers["cache-control"] == "no-store"
        assert "PieceSaathi" in response.text
        assert "frontend isn't built" in response.text
    assert client.get("/api/missing").status_code == 404

    config.STATIC_DIR.mkdir()
    html = "<!doctype html><html><title>PieceSaathi</title><div id='root'></div></html>"
    (config.STATIC_DIR / "index.html").write_text(html, encoding="utf-8")
    for path in ("/", "/index.html", "/some/frontend/path"):
        response = client.get(path)
        assert response.status_code == 200
        assert response.headers["content-type"].startswith("text/html")
        assert response.headers["cache-control"] == "no-store"
        assert response.text == html


def test_text_turn(client: TestClient) -> None:
    response = client.post("/api/turn", files={"session": (None, "smoke"), "text": (None, "बारह रुपये")})
    assert response.status_code == 200
    turn = response.json()
    assert turn["heard"] == {"transcript": "बारह रुपये", "grammar_state": "IDLE", "source": "text"}
    assert turn["parse"] == {"intent": "UNKNOWN", "slots": {}}
    assert turn["reply"] == {
        "text_hi": "समझ नहीं आया। आज पच्चीस पीस दिए",
        "text_en": "I didn't understand. Today I delivered 25 pieces",
        "audio_url": None,
    }
    assert turn["committed_event_id"] is None
    assert turn["already_committed"] is False
    assert turn["state"]["session"] == "smoke"
    assert turn["state"]["balance_paise"] == 15000
    assert turn["state"]["dialog"]["state"] == "IDLE"

    empty = client.post("/api/turn", files={"text": (None, "")})
    assert empty.status_code == 200
    assert empty.json()["heard"]["transcript"] == ""
    assert empty.json()["state"]["session"] == "demo"


def test_garbage_audio(client: TestClient) -> None:
    response = client.post("/api/turn", files={"text": (None, "आज पच्चीस पीस दिए")})
    assert response.status_code == 200
    initial_state = response.json()["state"]
    assert initial_state["dialog"] == {
        "state": "ASK_RATE", "prompt_hi": "एक पीस का कितना?", "prompt_en": "How much per piece?",
        "pending": None, "retries": 0,
    }

    for retries, text_hi, text_en in (
        (1, "एक पीस का कितना?", "How much per piece?"),
        (2, "एक पीस का कितना? नीचे बटन भी दबा सकती हैं",
         "How much per piece? you can also press the buttons below"),
    ):
        response = client.post("/api/turn", files={"audio": ("garbage.wav", b"garbage", "audio/wav")})
        assert response.status_code == 200
        turn = response.json()
        assert turn["heard"] == {"transcript": "", "grammar_state": "ASK_RATE", "source": "audio"}
        assert turn["parse"] == {"intent": "UNKNOWN", "slots": {}}
        assert turn["reply"] == {"text_hi": text_hi, "text_en": text_en, "audio_url": None}
        assert turn["committed_event_id"] is None
        assert turn["state"] == {
            **initial_state,
            "dialog": {"state": "ASK_RATE", "prompt_hi": text_hi, "prompt_en": text_en,
                       "pending": None, "retries": retries},
        }


@pytest.mark.parametrize("piper_raises", [False, True])
def test_tts_url_serves_cached_wav(client: TestClient, monkeypatch: pytest.MonkeyPatch, piper_raises: bool) -> None:
    audio = io.BytesIO()
    with wave.open(audio, "wb") as wav:
        wav.setparams((1, 2, 22050, 0, "NONE", "not compressed"))
        wav.writeframes(b"\x00\x01" * 32)
    commands = []

    def run(command: list[str], **kwargs: object) -> subprocess.CompletedProcess:
        commands.append(command)
        return subprocess.CompletedProcess(command, 0, stdout=audio.getvalue())

    monkeypatch.setattr(tts.shutil, "which", lambda program: program if program == "espeak-ng" else None)
    monkeypatch.setattr(tts.subprocess, "run", run)
    assert client.get("/api/health").json()["tts"] == "ready"
    if piper_raises:
        def fail_piper(text: str) -> bytes:
            raise RuntimeError("Piper synthesis failed")

        monkeypatch.setattr(tts, "_piper_wav", fail_piper)

    text = "बारह"
    text_hi = "समझ नहीं आया। आज पच्चीस पीस दिए"
    key = hashlib.sha1(text_hi.encode("utf-8")).hexdigest()
    for _ in range(2):
        response = client.post("/api/turn", files={"text": (None, text)})
        assert response.status_code == 200
        turn = response.json()
        assert turn["reply"]["text_hi"] == text_hi
        assert turn["reply"]["audio_url"] == f"/api/tts/{key}.wav"
        response = client.get(turn["reply"]["audio_url"])
        assert response.status_code == 200
        assert response.headers["content-type"] == "audio/wav"
        assert response.content == audio.getvalue()
    assert commands == [["espeak-ng", "-v", "hi", "--stdout", "--", text_hi]]
    assert (config.data_dir() / "tts_cache" / "espeak" / f"{key}.wav").read_bytes() == audio.getvalue()


def test_sample_and_upload_share_transcriber(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    sample = {
        "id": "yes", "label_hi": "हाँ", "label_en": "Yes",
        "for_state": "CONFIRM", "url": "/assets/samples/yes.wav",
    }
    config.SAMPLES_DIR.mkdir()
    (config.SAMPLES_DIR / "manifest.json").write_text(json.dumps([sample]), encoding="utf-8")
    (config.SAMPLES_DIR / "yes.wav").write_bytes(b"sample audio")
    transcriptions = []

    def transcribe(audio: bytes, state: str) -> str:
        transcriptions.append((audio, state))
        return "हाँ"

    monkeypatch.setattr(stt, "transcribe", transcribe)
    assert client.get("/api/samples").json() == [sample]
    assert client.get(sample["url"]).content == b"sample audio"
    for fields, source in (
        ({"sample_id": (None, "yes")}, "sample"),
        ({"audio": ("yes.wav", b"sample audio", "audio/wav")}, "audio"),
    ):
        proposal = client.post("/api/turn", files={"text": (None, "पच्चीस पीस दिए बारह रुपये पीस")})
        assert proposal.status_code == 200
        assert proposal.json()["state"]["dialog"]["state"] == "CONFIRM"
        response = client.post("/api/turn", files=fields)
        assert response.status_code == 200
        turn = response.json()
        assert turn["heard"] == {"transcript": "हाँ", "grammar_state": "CONFIRM", "source": source}
        assert turn["committed_event_id"]
        assert turn["state"]["dialog"]["state"] == "IDLE"
    assert transcriptions == [(b"sample audio", "CONFIRM")] * 2
