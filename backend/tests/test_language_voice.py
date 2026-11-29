import hashlib
import importlib.util
import json
import sys
import tempfile
import wave
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier, get_ident
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app import config
from app.main import create_app
from app.nlu.lang import hi, te
from app.voice import stt, tts
from app.voice.grammars import checked_grammars


FUSED = set("ఇరవైరెండు ఇరవైనాలుగు ఇరవైఐదు ముప్పైమూడు".split())


def test_exact_grammar_states_and_vocabulary_filter():
    candidates = {
        "IDLE": te.NUM | te.DAYS | te.QUERY | te.CORRECTIONS | te.DEDUCTIONS | te.RECEIVED | te.PIECES
                | te.GIVEN | te.RUPEES | te.CASH | te.YES | te.NO | {"ఉంది", "కి", "కు", "కోసం"},
        "ASK_QTY": te.NUM | te.PIECES,
        "ASK_RATE": te.NUM | te.RUPEES | te.PIECES,
        "ASK_AMOUNT": te.NUM | te.RUPEES,
        "ASK_TYPE": te.DEDUCTIONS | te.RECEIVED | te.CASH | te.PIECES,
        "ASK_DAY": te.DAYS,
        "ASK_NEW_AMOUNT": te.NUM | te.RUPEES,
        "CONFIRM": te.YES | te.NO,
    }
    assert FUSED <= te.NUM
    assert "పీసు" not in candidates["IDLE"]
    assert {"ఈ", "రోజు", "ఈరోజు", "గురువారం"} <= candidates["ASK_DAY"]
    assert {"ఐదు", "అయిదు", "ఇరవై", "ఇరవైఅయిదు", "నూట", "వెయ్యి", "వేలు", "వేల"} <= te.NUM

    for lang, expected, dropped in (("hi", hi.GRAMMARS, {"शुक्रवार"}), ("te", candidates, {"అయిదు", "సరే"})):
        checked = []

        def find_word(word):
            checked.append(word)
            return -1 if word in dropped else 1

        grammar = checked_grammars(find_word, lang=lang)
        assert set(checked) == set().union(*expected.values())
        assert len(checked) == len(set(checked))
        assert {state: json.loads(words) for state, words in grammar.items()} == {
            state: [*sorted(words - dropped), "[unk]"] for state, words in expected.items()
        }
        if lang == "te":
            for state in ("IDLE", "ASK_QTY", "ASK_RATE", "ASK_AMOUNT", "ASK_NEW_AMOUNT"):
                assert FUSED <= set(json.loads(grammar[state]))


@pytest.fixture
def voice_caches():
    stt._load_model.cache_clear()
    tts._load_piper.cache_clear()
    yield
    stt._load_model.cache_clear()
    tts._load_piper.cache_clear()


@pytest.mark.parametrize("failed", [None, "hi", "te"])
def test_two_startup_loads_and_independent_failures(monkeypatch, tmp_path, voice_caches, failed):
    models, voices, lookups = [], [], []
    for lang in ("hi", "te"):
        (tmp_path / lang).mkdir()
        (tmp_path / f"{lang}.onnx").touch()
    monkeypatch.setattr(stt, "vosk_model_dir", lambda lang: tmp_path / lang)
    monkeypatch.setattr(tts, "piper_voice_path", lambda lang: tmp_path / f"{lang}.onnx")
    monkeypatch.setattr(stt.shutil, "which", lambda command: command if command == "ffmpeg" else None)

    class Model:
        def __init__(self, path):
            self.lang = Path(path).name
            models.append(self.lang)
            if self.lang == failed:
                raise ValueError("model failed")

        def vosk_model_find_word(self, word):
            lookups.append((self.lang, word))
            return 1

    def load_voice(path):
        lang = path.stem
        voices.append(lang)
        if lang == failed:
            raise ValueError("voice failed")
        return object()

    monkeypatch.setitem(sys.modules, "vosk", SimpleNamespace(Model=Model))
    monkeypatch.setitem(sys.modules, "piper", SimpleNamespace(PiperVoice=SimpleNamespace(load=load_voice)))
    with TestClient(create_app()) as client:
        assert models == voices == ["hi", "te"]
        for lang, pack in (("hi", hi), ("te", te)):
            status = "unavailable" if lang == failed else "ready"
            health = client.get("/api/health", params={"lang": lang}).json()
            assert (health["stt"], health["tts"]) == (status, status)
            assert {word for checked_lang, word in lookups if checked_lang == lang} == (
                set() if lang == failed else set().union(*pack.GRAMMARS.values())
            )
        assert models == voices == ["hi", "te"]


def test_recognizes_each_language_with_fresh_restricted_grammar(monkeypatch, tmp_path, voice_caches):
    class Model:
        def __init__(self, path):
            self.lang = Path(path).name

        def vosk_model_find_word(self, word):
            return -1 if word in {"कितना", "బాకి"} else 1

    recognizers = []

    class Recognizer:
        def __init__(self, model, rate, grammar):
            self.model = model
            self.rate = rate
            self.grammar = json.loads(grammar)
            self.chunks = []
            recognizers.append(self)

        def AcceptWaveform(self, chunk):
            self.chunks.append(len(chunk))
            return len(self.chunks) == 2

        def Result(self):
            return '{"text": "before [unk]"}'

        def FinalResult(self):
            return '{"text": "after"}'

    def decode(argv, **kwargs):
        assert argv[argv.index("-ar") + 1] == "16000"
        assert argv[argv.index("-ac") + 1] == "1"
        assert argv[argv.index("-f") + 1] == "s16le"
        assert kwargs["input"] == b"wav"
        return SimpleNamespace(stdout=bytes(16002))

    monkeypatch.setitem(sys.modules, "vosk", SimpleNamespace(Model=Model, KaldiRecognizer=Recognizer))
    monkeypatch.setattr(stt, "vosk_model_dir", lambda lang: tmp_path / lang)
    monkeypatch.setattr(stt.shutil, "which", lambda command: command)
    monkeypatch.setattr(stt.subprocess, "run", decode)
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    for lang in ("hi", "te"):
        (tmp_path / lang).mkdir()
    assert stt.transcribe(b"wav", "unknown_state") == "before after"
    assert stt.transcribe(b"wav", "IDLE", lang="te") == "before after"
    assert stt.transcribe(b"wav", "CONFIRM", lang="te") == "before after"

    assert [recognizer.model.lang for recognizer in recognizers] == ["hi", "te", "te"]
    assert recognizers[1].model is recognizers[2].model
    assert len({id(recognizer) for recognizer in recognizers}) == 3
    for recognizer in recognizers:
        assert recognizer.rate == 16000
        assert recognizer.chunks == [8000, 8000, 2]
    assert recognizers[0].grammar == [*sorted(hi.GRAMMARS["IDLE"] - {"कितना"}), "[unk]"]
    assert recognizers[1].grammar == [*sorted(te.GRAMMARS["IDLE"] - {"బాకి"}), "[unk]"]
    assert recognizers[2].grammar == [*sorted(te.GRAMMARS["CONFIRM"]), "[unk]"]


def test_hindi_only_configuration_overrides(monkeypatch, tmp_path):
    monkeypatch.setenv("VOSK_MODEL_DIR", str(tmp_path / "custom-vosk"))
    monkeypatch.setenv("PIPER_VOICE", str(tmp_path / "custom-piper.onnx"))
    assert config.vosk_model_dir() == tmp_path / "custom-vosk"
    assert config.piper_voice_path() == tmp_path / "custom-piper.onnx"
    assert config.vosk_model_dir("te") == Path("/models/vosk-model-small-te-0.42")
    assert config.piper_voice_path("te") == Path("/models/piper/te_IN-padmavathi-medium.onnx")


def test_cache_namespace_legacy_read_and_concurrent_publication(monkeypatch, tmp_path):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    simultaneous_renders = Barrier(6)

    def render(text, *, lang="hi"):
        if lang == "hi":
            return b"hi"
        simultaneous_renders.wait(timeout=10)
        return f"te-{get_ident()}".encode()

    monkeypatch.setattr(tts, "_piper_wav", render)
    monkeypatch.setattr(tts, "_espeak_wav", lambda text: pytest.fail("unexpected eSpeak render"))
    text = "same literal text"
    digest = hashlib.sha1(text.encode()).hexdigest()
    legacy = tmp_path / "tts_cache" / "espeak" / f"{digest}.wav"
    legacy.parent.mkdir(parents=True)
    legacy.write_bytes(b"legacy")
    client = TestClient(create_app())
    assert client.get(f"/api/tts/{digest}.wav").content == b"legacy"
    assert client.get(f"/api/tts/te-{digest}.wav").status_code == 404

    with ThreadPoolExecutor(max_workers=6) as pool:
        results = list(pool.map(lambda _: tts.synthesize(text, lang="te"), range(6)))
    winner = results[0][1]
    assert winner.startswith(b"te-")
    assert results == [(f"te-{digest}", winner)] * 6
    assert tts.synthesize(text) == (digest, b"hi")
    assert (tmp_path / "tts_cache" / "piper" / f"{digest}.wav").read_bytes() == b"hi"
    assert list((tmp_path / "tts_cache" / "te" / "piper").iterdir()) == [
        tmp_path / "tts_cache" / "te" / "piper" / f"{digest}.wav",
    ]
    assert client.get(f"/api/tts/{digest}.wav").content == b"hi"
    assert client.get(f"/api/tts/te-{digest}.wav").content == winner
    assert client.get(f"/api/tts/te-{digest.upper()}.wav").status_code == 404


def test_missing_telugu_voice_does_not_use_hindi_fallback(monkeypatch, tmp_path):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.setattr(tts, "_voice", lambda lang: None)
    monkeypatch.setattr(tts, "_espeak_wav", lambda text: pytest.fail("Telugu tried eSpeak"))
    monkeypatch.setattr(tts.shutil, "which", lambda command: command)
    assert tts.active_engine("hi") == "espeak"
    assert not tts.is_available("te")
    client = TestClient(create_app())
    client.post("/api/reset", json={"lang": "te"})
    reply = client.post("/api/turn", data={"text": "ఎంత బాకీ"}).json()["reply"]
    assert reply["text_te"].endswith("నూట యాభై రూపాయలు.")
    assert reply["audio_url"] is None


def test_sample_builder_preserves_hindi_and_requires_nonempty_telugu(monkeypatch, tmp_path):
    script = Path(__file__).resolve().parents[2] / "scripts" / "make_samples.py"
    spec = importlib.util.spec_from_file_location("sample_builder", script)
    builder = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(builder)
    monkeypatch.setattr(builder, "SAMPLES_DIR", tmp_path)
    recorded = tmp_path / "recorded"
    recorded.mkdir()
    (recorded / "sat_qty.wav").write_bytes(b"original")
    espeak_calls = []

    def espeak(argv, *, check):
        espeak_calls.append(argv)
        Path(argv[6]).write_bytes(b"fallback")

    monkeypatch.setattr(builder.subprocess, "run", espeak)
    loads, texts = [], []

    class PiperVoice:
        empty = True

        @classmethod
        def load(cls, path):
            loads.append(path)
            return cls()

        def synthesize_wav(self, text, output, *, syn_config):
            assert syn_config.length_scale == 1.1
            assert syn_config.noise_scale == syn_config.noise_w_scale == 0.0
            texts.append(text)
            output.setnchannels(1)
            output.setsampwidth(2)
            output.setframerate(22050)
            output.writeframes(b"" if self.empty else bytes(2))

    monkeypatch.setitem(sys.modules, "piper", SimpleNamespace(PiperVoice=PiperVoice))
    monkeypatch.setitem(sys.modules, "piper.config", SimpleNamespace(SynthesisConfig=SimpleNamespace))
    with pytest.raises(ValueError, match="Empty Telugu sample: sat_qty"):
        builder.main()
    assert not (tmp_path / "te" / "manifest.json").exists()
    assert (tmp_path / "sat_qty.wav").read_bytes() == b"original"
    assert len(espeak_calls) == 5
    assert espeak_calls[0][:6] == ["espeak-ng", "-v", "hi", "-s", "130", "-w"]
    hi_manifest = (tmp_path / "manifest.json").read_bytes()

    texts.clear()
    PiperVoice.empty = False
    builder.main()
    assert (tmp_path / "manifest.json").read_bytes() == hi_manifest
    assert loads == [Path("/models/piper/te_IN-padmavathi-medium.onnx")] * 2
    manifest = json.loads((tmp_path / "te" / "manifest.json").read_text(encoding="utf-8"))
    assert [sample["id"] for sample in manifest] == ["sat_qty", "rate", "yes", "ask_balance", "fix", "new_amount"]
    assert {sample["id"]: sample["for_state"] for sample in manifest} == {
        "sat_qty": "IDLE", "rate": "ASK_RATE", "yes": "CONFIRM",
        "ask_balance": "IDLE", "fix": "IDLE", "new_amount": "ASK_NEW_AMOUNT",
    }
    assert manifest[0]["label_hi"] == "आज पच्चीस पीस दिए"
    assert [sample["label_te"] for sample in manifest] == texts
    for sample in manifest:
        assert set(sample) == {"id", "label_hi", "label_te", "label_en", "for_state", "url"}
        assert sample["url"] == f"/assets/samples/te/{sample['id']}.wav"
        with wave.open(str(tmp_path / "te" / f"{sample['id']}.wav"), "rb") as clip:
            assert (clip.getnchannels(), clip.getframerate(), clip.getnframes()) == (1, 22050, 1)
