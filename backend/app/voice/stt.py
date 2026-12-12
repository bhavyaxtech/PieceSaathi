from __future__ import annotations

import json
import logging
import shutil
import subprocess
from functools import lru_cache
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Lock
from typing import TYPE_CHECKING

from ..config import vosk_model_dir
from ..nlu.lang import Lang
from .grammars import checked_grammars, checked_settlement_grammar, resolve_state

if TYPE_CHECKING:
    from vosk import Model

logger = logging.getLogger(__name__)
_model_lock = Lock()


@lru_cache(maxsize=2)
def _load_model(lang: Lang, model_dir: Path) -> tuple[Model, dict[str, str]] | None:
    try:
        if not model_dir.is_dir():
            logger.warning("Vosk model directory (%s) is missing: %s", lang, model_dir)
            return None
        from vosk import Model

        model = Model(str(model_dir))
        return model, checked_grammars(model.vosk_model_find_word, lang=lang)
    except Exception:
        logger.exception("Could not initialize the Vosk model (%s)", lang)
        return None


def _model(lang: Lang) -> tuple[Model, dict[str, str]] | None:
    try:
        model_dir = vosk_model_dir(lang).resolve()
    except (OSError, RuntimeError, ValueError):
        logger.exception("Could not resolve the Vosk model directory (%s)", lang)
        return None
    with _model_lock:
        return _load_model(lang, model_dir)


def is_available(lang: Lang = "hi") -> bool:
    return _model(lang) is not None and shutil.which("ffmpeg") is not None


@lru_cache(maxsize=8)
def _settlement_grammar(model, lang: Lang, state: str) -> str:
    return checked_settlement_grammar(model.vosk_model_find_word, lang, state)


def transcribe(audio_bytes: bytes, grammar_state: str, *, lang: Lang = "hi") -> str:
    try:
        loaded_model = _model(lang)
        ffmpeg = shutil.which("ffmpeg")
        if loaded_model is None or ffmpeg is None:
            logger.info("Transcription unavailable: Vosk model or FFmpeg is missing")
            return ""
        if not audio_bytes:
            return ""

        from vosk import KaldiRecognizer

        retry_count = grammar_state == "SETTLEMENT_COUNT_RETRY"
        filters = ["-af", "atempo=1.25,apad=pad_dur=0.25"] if retry_count else []
        if retry_count:
            grammar_state = "SETTLEMENT_NUMBER"
        # MP4 can put its index at the end, so FFmpeg needs seekable input.
        with TemporaryDirectory(prefix="piecesaathi-stt-") as work_dir:
            pcm = subprocess.run(
                [str(Path(ffmpeg).absolute()), "-v", "error", "-nostdin",
                 "-protocol_whitelist", "cache,pipe", "-read_ahead_limit", "-1",
                 "-i", "cache:pipe:0", "-vn", *filters, "-ac", "1", "-ar", "16000",
                 "-f", "s16le", "pipe:1"],
                cwd=work_dir, input=audio_bytes, capture_output=True, check=True, timeout=15,
            ).stdout
        if not pcm:
            return ""

        model, grammars = loaded_model
        if grammar_state == "SETTLEMENT_DESCRIPTION":
            recognizer = KaldiRecognizer(model, 16000)
        else:
            grammar = (_settlement_grammar(model, lang, grammar_state) if grammar_state.startswith("SETTLEMENT")
                       else grammars[resolve_state(grammar_state, grammars)])
            recognizer = KaldiRecognizer(model, 16000, grammar)
        segments = []
        for offset in range(0, len(pcm), 8000):
            if recognizer.AcceptWaveform(pcm[offset:offset + 8000]):
                segments.append(json.loads(recognizer.Result())["text"])
        segments.append(json.loads(recognizer.FinalResult())["text"])
        return " ".join(word for word in " ".join(segments).split()
                        if word != "[unk]" or grammar_state in {"SETTLEMENT_CONFIRM", "SETTLEMENT_STATEMENT"})
    except subprocess.SubprocessError:
        logger.info("FFmpeg could not decode the uploaded audio")
    except Exception:
        logger.exception("Could not transcribe audio")
    return ""
