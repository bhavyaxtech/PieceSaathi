from __future__ import annotations

import hashlib
import io
import logging
import re
import shutil
import subprocess
import tempfile
import wave
from functools import lru_cache
from pathlib import Path
from threading import Lock
from typing import TYPE_CHECKING

from ..config import data_dir, piper_voice_path
from ..nlu.lang import Lang

if TYPE_CHECKING:
    from piper import PiperVoice

logger = logging.getLogger(__name__)
_piper_lock = Lock()
_cache_publish_lock = Lock()


@lru_cache(maxsize=2)
def _load_piper(voice_path: Path) -> PiperVoice | None:
    try:
        if not voice_path.is_file():
            return None
        from piper import PiperVoice

        return PiperVoice.load(voice_path)
    except Exception:
        logger.warning("Could not initialize the Piper voice at %s", voice_path, exc_info=True)
        return None


def _piper_voice() -> PiperVoice | None:
    return _voice("hi")


def _voice(lang: Lang) -> PiperVoice | None:
    with _piper_lock:
        return _load_piper(piper_voice_path(lang))


def active_engine(lang: Lang = "hi") -> str | None:
    voice = _piper_voice() if lang == "hi" else _voice(lang)
    if voice is not None:
        return "piper"
    if lang == "hi" and shutil.which("espeak-ng") is not None:
        return "espeak"
    return None


def is_available(lang: Lang = "hi") -> bool:
    return active_engine(lang) is not None


def _cache_path(engine: str, digest: str, lang: Lang) -> Path:
    directory = data_dir() / "tts_cache"
    if lang == "te":
        directory /= "te"
    return directory / engine / f"{digest}.wav"


def cached_wav(key: str) -> Path | None:
    if key.startswith("te-"):
        lang, digest, engines = "te", key[3:], ("piper",)
    else:
        lang, digest, engines = "hi", key, ("piper", "espeak")
    if re.fullmatch(r"[0-9a-f]{40}", digest):
        for engine in engines:
            path = _cache_path(engine, digest, lang)
            if path.is_file():
                return path
    return None


def _piper_wav(text: str, *, lang: Lang = "hi", example: bool = False) -> bytes:
    voice = _piper_voice() if lang == "hi" else _voice(lang)
    if voice is None:
        return b""
    from piper.config import SynthesisConfig

    audio = io.BytesIO()
    config = SynthesisConfig(length_scale=1.1, noise_scale=0.0, noise_w_scale=0.0) if example else SynthesisConfig(length_scale=1.1)
    with wave.open(audio, "wb") as wav:
        voice.synthesize_wav(text, wav, syn_config=config)
    return audio.getvalue()


def _wav_with_frame_count(streamed_wav: bytes) -> bytes:
    # eSpeak's stdout uses placeholder lengths that only work for streaming.
    wav = io.BytesIO()
    with wave.open(io.BytesIO(streamed_wav), "rb") as source, wave.open(wav, "wb") as target:
        target.setparams(source.getparams())
        target.writeframes(source.readframes(source.getnframes()))
    return wav.getvalue()


def _espeak_wav(text: str) -> bytes:
    espeak = shutil.which("espeak-ng")
    if espeak is None:
        return b""
    result = subprocess.run(
        [espeak, "-v", "hi", "--stdout", "--", text],
        capture_output=True, check=True, timeout=15,
    )
    return _wav_with_frame_count(result.stdout)


def _engines(lang: Lang):
    return (("piper", _piper_wav), ("espeak", _espeak_wav)) if lang == "hi" else (
        ("piper", lambda local_text: _piper_wav(local_text, lang=lang)),
    )


def render_private(text: str, *, lang: Lang, example: bool = False) -> bytes:
    for engine, render in _engines(lang):
        try:
            wav = _piper_wav(text, lang=lang, example=True) if example and engine == "piper" else render(text)
            if wav:
                return wav
        except Exception:
            logger.warning("Could not synthesize private readback (%s) with %s", lang, engine)
    return b""


def synthesize(text: str, *, lang: Lang = "hi") -> tuple[str, bytes]:
    digest = hashlib.sha1(text.encode("utf-8")).hexdigest()
    key = f"te-{digest}" if lang == "te" else digest
    for engine, render in _engines(lang):
        try:
            path = _cache_path(engine, digest, lang)
            if path.is_file():
                return key, path.read_bytes()

            wav = render(text)
            if not wav:
                continue
            path.parent.mkdir(parents=True, exist_ok=True)
            with _cache_publish_lock:
                # A concurrent render may already have published this key while we synthesized.
                if path.is_file():
                    return key, path.read_bytes()
                with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as temporary_file:
                    temporary_path = Path(temporary_file.name)
                try:
                    temporary_path.write_bytes(wav)
                    temporary_path.replace(path)
                finally:
                    temporary_path.unlink(missing_ok=True)
            return key, wav
        except Exception:
            logger.warning("Could not synthesize or cache readback (%s) with %s", lang, engine)
    return key, b""
