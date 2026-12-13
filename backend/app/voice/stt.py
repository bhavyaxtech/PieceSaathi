from __future__ import annotations

import json
import logging
import shutil
import subprocess
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Lock
from typing import TYPE_CHECKING

from ..config import vosk_model_dir
from ..nlu.lang import RegisterLang as Lang
from .name_spelling import SPELLING_WORDS
from .grammars import checked_grammars, checked_settlement_grammar, resolve_state

if TYPE_CHECKING:
    from vosk import Model

logger = logging.getLogger(__name__)
_model_lock = Lock()
_NAME_CONFIDENCE = {"en": 0.82, "hi": 0.82, "te": 0.78}


@lru_cache(maxsize=3)
def _load_model(lang: Lang, model_dir: Path) -> tuple[Model, dict[str, str]] | None:
    try:
        if not model_dir.is_dir():
            logger.warning("Vosk model directory (%s) is missing: %s", lang, model_dir)
            return None
        import vosk

        if set_log_level := getattr(vosk, "SetLogLevel", None):
            set_log_level(-1)
        model = vosk.Model(str(model_dir))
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


def _decode(audio_bytes, filters):
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg or not audio_bytes:
        return b""
    # MP4 can put its index at the end, so FFmpeg needs seekable input.
    with TemporaryDirectory(prefix="piecesaathi-stt-") as work_dir:
        return subprocess.run(
            [str(Path(ffmpeg).absolute()), "-v", "error", "-nostdin",
             "-protocol_whitelist", "cache,pipe", "-read_ahead_limit", "-1",
             "-i", "cache:pipe:0", "-vn", *filters, "-ac", "1", "-ar", "16000",
             "-f", "s16le", "pipe:1"],
            cwd=work_dir, input=audio_bytes, capture_output=True, check=True, timeout=15,
        ).stdout


def _recognize(model, pcm, grammar=None, *, word_scores=False):
    from vosk import KaldiRecognizer

    recognizer = KaldiRecognizer(model, 16000) if grammar is None else KaldiRecognizer(model, 16000, grammar)
    if word_scores:
        recognizer.SetWords(True)
    results = []
    for offset in range(0, len(pcm), 8000):
        if recognizer.AcceptWaveform(pcm[offset:offset + 8000]):
            results.append(json.loads(recognizer.Result()))
    results.append(json.loads(recognizer.FinalResult()))
    text = " ".join(result["text"] for result in results if result["text"])
    words = [word for result in results for word in result.get("result", [])]
    return text, min((word.get("conf", 0.0) for word in words), default=0.0)


@dataclass(frozen=True)
class NameRecognition:
    text: str = ""
    certain: bool = False
    suggestion: str | None = None


@lru_cache(maxsize=3)
def _spelling_grammar(model):
    return json.dumps([word for word in SPELLING_WORDS
                       if word == "[unk]" or all(model.vosk_model_find_word(token) != -1 for token in word.split())])


def recognize_name(audio_bytes: bytes, *, lang: Lang, saved_names=(), spelling=False) -> NameRecognition:
    try:
        loaded = _model("en" if spelling else lang)
        if not loaded:
            return NameRecognition()
        pcm = _decode(audio_bytes, ["-af", "adelay=200:all=1,apad=pad_dur=0.45"])
        if not pcm:
            return NameRecognition()
        model, _ = loaded
        if spelling:
            text, confidence = _recognize(model, pcm, _spelling_grammar(model), word_scores=True)
            return NameRecognition(text, bool(text and "[unk]" not in text and confidence >= 0.48))

        # Always decode the complete utterance against the unrestricted language graph first.
        text, confidence = _recognize(model, pcm, word_scores=True)
        if text and "[unk]" not in text and confidence >= _NAME_CONFIDENCE[lang]:
            return NameRecognition(text, True)
        # A saved-name pass can suggest an existing profile without replacing the open transcript.
        # Only use phrases fully supported by this model's lexicon. Unknown speech can still win.
        phrases = sorted({name for name in saved_names if name and all(
            model.vosk_model_find_word(word) != -1 for word in name.split()
        )})[:32]
        if phrases:
            candidate, score = _recognize(model, pcm, json.dumps([*phrases, "[unk]"]), word_scores=True)
            if candidate in phrases and score >= 0.88:
                return NameRecognition(text, suggestion=candidate)
        return NameRecognition(text)
    except subprocess.SubprocessError:
        logger.info("FFmpeg could not decode the contractor recording")
    except Exception:
        logger.exception("Could not recognize a contractor name")
    return NameRecognition()


def transcribe(audio_bytes: bytes, grammar_state: str, *, lang: Lang = "hi") -> str:
    try:
        loaded_model = _model(lang)
        if loaded_model is None or not audio_bytes:
            return ""
        retry_count = grammar_state == "SETTLEMENT_COUNT_RETRY"
        filters = ["-af", "atempo=1.25,apad=pad_dur=0.25"] if retry_count else []
        if lang == "en" and grammar_state == "SETTLEMENT_DESCRIPTION":
            filters = ["-af", "adelay=150:all=1,apad=pad_dur=0.25"]
        if retry_count:
            grammar_state = "SETTLEMENT_NUMBER"
        pcm = _decode(audio_bytes, filters)
        if not pcm:
            return ""
        model, grammars = loaded_model
        grammar = None
        if grammar_state != "SETTLEMENT_DESCRIPTION":
            grammar = (_settlement_grammar(model, lang, grammar_state) if grammar_state.startswith("SETTLEMENT")
                       else grammars[resolve_state(grammar_state, grammars)])
        text, _ = _recognize(model, pcm, grammar)
        return " ".join(word for word in text.split()
                        if word != "[unk]" or grammar_state in {"SETTLEMENT_CONFIRM", "SETTLEMENT_STATEMENT"})
    except subprocess.SubprocessError:
        logger.info("FFmpeg could not decode the uploaded audio")
    except Exception:
        logger.exception("Could not transcribe audio")
    return ""
