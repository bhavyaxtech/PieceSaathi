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
from ..nlu.lang import RegisterLang as Lang
from ..nlu.lang.en import to_words

if TYPE_CHECKING:
    from piper import PiperVoice

logger = logging.getLogger(__name__)
_piper_lock = Lock()
_cache_publish_lock = Lock()
_ENGLISH_RATE = 0.88
_ENGLISH_SENTENCE_PAUSE = 0.23


@lru_cache(maxsize=3)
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
    if lang != "hi":
        directory /= lang
    return directory / engine / f"{digest}.wav"


def cached_wav(key: str) -> Path | None:
    if key.startswith("te-"):
        lang, digest, engines = "te", key[3:], ("piper",)
    elif key.startswith("en-"):
        lang, digest, engines = "en", key[3:], ("piper-en-in",)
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


def _english_speech_text(text: str) -> str:
    def money(match: re.Match[str]) -> str:
        rupees = int(match[1].replace(",", ""))
        paise = int((match[2] or "").ljust(2, "0"))
        currency = "rupee" if rupees == 1 else "rupees"
        coins = f" and {to_words(paise)} {'paisa' if paise == 1 else 'paise'}" if paise else ""
        return f"{to_words(rupees)} {currency}{coins}"

    text = re.sub(r"₹\s*(\d[\d,]*\d|\d)(?:\.(\d{1,2}))?", money, text)
    return re.sub(r"\b(\d{1,9})(?=\s+(?:pieces?|rupees?|paise)\b)",
                  lambda match: to_words(int(match[1])), text, flags=re.IGNORECASE)


@lru_cache(maxsize=16)
def _english_wav(text: str, *, example: bool = False) -> bytes:
    voice = _voice("en")
    if voice is None:
        return b""
    from piper.config import SynthesisConfig

    config = SynthesisConfig(length_scale=voice.config.length_scale / _ENGLISH_RATE,
                             noise_scale=0.0 if example else voice.config.noise_scale,
                             noise_w_scale=0.0 if example else voice.config.noise_w_scale)
    audio = io.BytesIO()
    pause = b"\0\0" * round(voice.config.sample_rate * _ENGLISH_SENTENCE_PAUSE)
    with wave.open(audio, "wb") as wav:
        wav.setparams((1, 2, voice.config.sample_rate, 0, "NONE", "not compressed"))
        for index, chunk in enumerate(voice.synthesize(_english_speech_text(text), syn_config=config)):
            if index:
                wav.writeframesraw(pause)
            wav.writeframesraw(chunk.audio_int16_bytes)
    return audio.getvalue() if audio.getbuffer().nbytes > 44 else b""


def _engines(lang: Lang):
    if lang == "en":
        return (("piper-en-in", _english_wav),)
    return (("piper", _piper_wav), ("espeak", _espeak_wav)) if lang == "hi" else (
        ("piper", lambda local_text: _piper_wav(local_text, lang=lang)),
    )


def render_private(text: str, *, lang: Lang, example: bool = False) -> bytes:
    for engine, render in _engines(lang):
        try:
            if example and engine == "piper-en-in":
                wav = _english_wav(text, example=True)
            elif example and engine == "piper":
                wav = _piper_wav(text, lang=lang, example=True)
            else:
                wav = render(text)
            if wav:
                return wav
        except Exception:
            logger.warning("Could not synthesize private readback (%s) with %s", lang, engine)
    return b""


def synthesize(text: str, *, lang: Lang = "hi") -> tuple[str, bytes]:
    digest = hashlib.sha1(text.encode("utf-8")).hexdigest()
    key = digest if lang == "hi" else f"{lang}-{digest}"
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
