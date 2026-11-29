import json
import shutil
import subprocess
import wave
from pathlib import Path

SAMPLES_DIR = Path(__file__).resolve().parents[1] / "assets" / "samples"
SAMPLES = (
    ("sat_qty", "पच्चीस पीस दिए", "I delivered 25 pieces", "IDLE"),
    ("rate", "बारह रुपये", "Twelve rupees", "ASK_RATE"),
    ("yes", "हाँ", "Yes", "CONFIRM"),
    ("ask_balance", "कितना बाकी है", "How much is due?", "IDLE"),
    ("fix", "गुरुवार की कटौती गलत है", "Thursday's deduction is wrong", "IDLE"),
    ("new_amount", "बीस रुपये", "Twenty rupees", "ASK_NEW_AMOUNT"),
)

TELUGU_SAMPLES = (
    ("sat_qty", "आज पच्चीस पीस दिए", "ఈరోజు ఇరవై ఐదు పీసులు ఇచ్చాను", "I delivered 25 pieces today", "IDLE"),
    ("rate", "बारह रुपये", "పన్నెండు రూపాయలు", "Twelve rupees", "ASK_RATE"),
    ("yes", "हाँ", "అవును", "Yes", "CONFIRM"),
    ("ask_balance", "कितना बाकी है", "ఎంత బాకీ ఉంది", "How much is due?", "IDLE"),
    ("fix", "गुरुवार की कटौती गलत है", "గురువారం కోత తప్పు", "Thursday's deduction is wrong", "IDLE"),
    ("new_amount", "बीस रुपये", "ఇరవై రూపాయలు", "Twenty rupees", "ASK_NEW_AMOUNT"),
)
TELUGU_VOICE = Path("/models/piper/te_IN-padmavathi-medium.onnx")


def _build_hindi_samples() -> None:
    SAMPLES_DIR.mkdir(parents=True, exist_ok=True)
    manifest = []
    for sample_id, label_hi, label_en, for_state in SAMPLES:
        wav = SAMPLES_DIR / f"{sample_id}.wav"
        recorded = SAMPLES_DIR / "recorded" / wav.name
        if recorded.is_file():
            shutil.copyfile(recorded, wav)
        else:
            subprocess.run(
                ["espeak-ng", "-v", "hi", "-s", "130", "-w", str(wav), "--", label_hi],
                check=True,
            )
        manifest.append({
            "id": sample_id,
            "label_hi": label_hi,
            "label_en": label_en,
            "for_state": for_state,
            "url": f"/assets/samples/{wav.name}",
        })

    (SAMPLES_DIR / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8",
    )


def _build_telugu_samples() -> None:
    from piper import PiperVoice
    from piper.config import SynthesisConfig

    voice = PiperVoice.load(TELUGU_VOICE)
    config = SynthesisConfig(length_scale=1.1, noise_scale=0.0, noise_w_scale=0.0)
    directory = SAMPLES_DIR / "te"
    directory.mkdir(parents=True, exist_ok=True)
    manifest = []
    for sample_id, label_hi, label_te, label_en, for_state in TELUGU_SAMPLES:
        wav = directory / f"{sample_id}.wav"
        with wave.open(str(wav), "wb") as audio:
            voice.synthesize_wav(label_te, audio, syn_config=config)
        with wave.open(str(wav), "rb") as audio:
            if not audio.readframes(1):
                raise ValueError(f"Empty Telugu sample: {sample_id}")
        manifest.append({
            "id": sample_id,
            "label_hi": label_hi,
            "label_te": label_te,
            "label_en": label_en,
            "for_state": for_state,
            "url": f"/assets/samples/te/{wav.name}",
        })

    (directory / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8",
    )


def main() -> None:
    _build_hindi_samples()
    _build_telugu_samples()


if __name__ == "__main__":
    main()
