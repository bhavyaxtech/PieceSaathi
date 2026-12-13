import os
from pathlib import Path

from .nlu.lang import Lang, RegisterLang

STATIC_DIR = Path("/app/static")
SAMPLES_DIR = Path(__file__).resolve().parents[2] / "assets" / "samples"


def vosk_model_dir(lang: RegisterLang = "hi") -> Path:
    if lang == "en":
        return Path("/models/vosk-model-small-en-in-0.4")
    if lang == "te":
        return Path("/models/vosk-model-small-te-0.42")
    return Path(os.getenv("VOSK_MODEL_DIR") or "/models/vosk-model-small-hi-0.22")


def piper_voice_path(lang: RegisterLang = "hi") -> Path:
    if lang == "en":
        return Path("/models/piper/en_IN-spicor.onnx")
    if lang == "te":
        return Path("/models/piper/te_IN-padmavathi-medium.onnx")
    return Path(os.getenv("PIPER_VOICE") or "/models/piper/hi_IN-pratham-medium.onnx")


def data_dir() -> Path:
    directory = Path(os.getenv("DATA_DIR") or "/data")
    try:
        directory.mkdir(parents=True, exist_ok=True)
        if os.access(directory, os.W_OK):
            return directory
    except OSError:
        pass
    return Path("data")


def cloud_voice_status() -> str:
    return "configured" if os.getenv("SARVAM_API_KEY") else "key_not_set"
