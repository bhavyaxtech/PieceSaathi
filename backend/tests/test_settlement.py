from datetime import date
from importlib.util import find_spec
import re
import shutil

from fastapi.testclient import TestClient
import pytest

from app.main import create_app
from app.settlement.domain import reconcile
from app.settlement.language import extract
from app.voice import stt, tts

phrases = {
    "hi": {"job": "पच्चीस पीस बारह रुपये शनिवार कढ़ाई", "handover": "पच्चीस पीस दिए", "account": "बीस मंजूर पाँच पेंडिंग तीस रुपये कटौती",
           "correct": "असल में तेईस मंजूर", "remaining": "दो पेंडिंग", "review": "कटौती गलत है", "payment": "दो सौ छियालीस रुपये मिले",
           "yes": "हाँ जी", "no": "नहीं", "summary": "कितना बाकी है"},
    "te": {"job": "ఇరవై ఐదు పీసులు పన్నెండు రూపాయలు శనివారం కుట్టుపని", "handover": "ఈరోజు ఇరవై ఐదు పీసులు ఇచ్చాను",
           "account": "ఇరవై అంగీకరించారు ఐదు పెండింగ్ ముప్పై రూపాయలు కోత", "correct": "నిజానికి ఇరవై మూడు అంగీకరించారు",
           "remaining": "రెండు పెండింగ్", "review": "కోత తప్పు", "payment": "రెండు వందల నలభై ఆరు రూపాయలు వచ్చాయి",
           "yes": "అవును", "no": "కాదు", "summary": "ఎంత బాకీ ఉంది"},
}


def ok(response):
    assert response.is_success, response.text
    return response.json()


class Desk:
    def __init__(self, client, lang):
        self.client, self.lang = client, lang
        result = ok(client.post("/api/settlement/sessions", json={"lang": lang}))
        self.auth, self.state = {"Authorization": f'Bearer {result["token"]}'}, result["state"]

    def post(self, path, **args):
        self.state = ok(self.client.post(f"/api/settlement/{path}", headers=self.auth, **args))
        return self.state

    def say(self, text, *, real=False):
        data = {"revision": (None, str(self.state["revision"]))}
        if real:
            wav = tts.render_private(text, lang=self.lang, example=True)
            assert wav.startswith(b"RIFF")
            data["audio"] = ("speech.wav", wav, "audio/wav")
        else:
            data["text"] = (None, text)
        return self.post("turn", files=data)

    def action(self, command, batch=None):
        return self.post("action", json={"revision": self.state["revision"], "command": command, "batch": batch})


@pytest.mark.parametrize("lang", ("hi", "te"))
def test_complete_settlement_keeps_roles_and_history(monkeypatch, tmp_path, lang):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    client = TestClient(create_app())
    desk, p = Desk(client, lang), phrases[lang]
    assert desk.state["guide"] == "job"
    draft = desk.say(p["job"])
    assert draft["guide"] == "job" and draft["dialog"]["proposal_id"] and draft["summary"]["events"] == []
    assert ("दर्ज कर दूँ?" if lang == "hi" else "నమోదు చేయనా?") in draft["reply"][lang]
    retry = desk.say("")
    assert retry["dialog"]["proposal_id"] == draft["dialog"]["proposal_id"]
    assert draft["reply"]["en"] in retry["reply"]["en"]
    assert desk.say(p["no"])["batch"] is None
    desk.say(p["job"])
    assigned = desk.say(p["yes"])
    assert assigned["summary"]["expected_paise"] == 30000
    assert assigned["guide"] == "handover" and assigned["example"] == p["handover"]
    batch = desk.state["batch"]
    assert desk.say(p["handover"])["guide"] == "handover"
    assert desk.say(p["yes"])["guide"] == "assessment"
    assert desk.say(p["account"])["summary"]["accepted"] is None
    desk.action("contractor")
    first = desk.say(p["account"])
    assert first["guide"] == "assessment" and first["dialog"]["proposal_id"], first
    saved = desk.say(p["yes"])
    assert saved["guide"] == "summary" and saved["example"] == p["summary"]
    discrepancy = saved["summary"]
    assert (discrepancy["accepted"], discrepancy["pending"], discrepancy["deduction_paise"]) == (20, 5, 3000)
    assert discrepancy["received_paise"] is None
    desk.action("worker")
    desk.say(p["review"])
    desk.say(p["yes"])
    desk.action("contractor")
    correction = desk.say(p["correct"])
    assert correction["dialog"]["ask"] == "pending", correction
    assert ("बाकी" if lang == "hi" else "ఇంకా తేలనివి") in correction["reply"][lang]
    assert correction["summary"]["accepted"] == 20
    desk.say(p["remaining"])
    after = desk.say(p["yes"])["summary"]
    assert (after["accepted"], after["pending_paise"], after["deduction_paise"], after["deduction_status"]) == (23, 2400, 3000, "disputed")
    corrected = [e for e in after["events"] if e["replaces"]]
    assert len(corrected) == 1 and corrected[0]["role"] == "contractor"
    desk.action("worker")
    desk.say(p["payment"])
    final = desk.say(p["yes"])["summary"]
    assert final["received_paise"] == final["contractor_net_paise"] == 24600
    readback = desk.say("हिसाब सुनाएँ" if lang == "hi" else "లెక్క వివరించండి")
    assert ("आपने" if lang == "hi" else "పూర్తి చేసిన పీసులు") in readback["reply"][lang]
    assert desk.say("हिसाब की पर्ची" if lang == "hi" else "లెక్కల చీటీ")["reply"]["destination"] == "slip"
    reopened = TestClient(create_app())
    slip = ok(reopened.get("/api/settlement/slip", headers=desk.auth, params={"batch": batch["id"]}))
    assert slip["summary"] == final and "₹24" in slip["readback"]["en"]
    stranger = Desk(client, lang)
    assert client.get("/api/settlement/slip", headers=stranger.auth, params={"batch": batch["id"]}).status_code == 404
    assert client.get("/api/settlement/state").status_code == 401
    desk.action("contractor")
    new_draft = desk.action("new")
    assert new_draft["guide"] == "job" and new_draft["dialog"]["role"] == "worker"
    desk.say(p["job"])
    another = desk.say(p["yes"])
    assert another["batch"]["number"] == 2 and another["summary"]["handover"] is None
    desk.action("select", batch["id"])
    assert desk.state["summary"] == final

    other_script = r"[A-Za-z\u0C00-\u0C7F]" if lang == "hi" else r"[A-Za-z\u0900-\u097F]"
    for local_prompt in (draft["reply"][lang], correction["reply"][lang], readback["reply"][lang], slip["readback"][lang]):
        assert not re.search(other_script, local_prompt), local_prompt

    def render_prompt(text, *, lang):
        assert lang == desk.lang
        return text.encode("utf-8")

    monkeypatch.setattr(tts, "render_private", render_prompt)
    revision = desk.state["revision"]
    audio = client.get("/api/settlement/audio", headers=desk.auth, params={"revision": revision})
    assert audio.content.decode("utf-8") == desk.state["reply"][lang]
    slip_audio = client.get("/api/settlement/audio", headers=desk.auth, params={"revision": revision, "batch": batch["id"]})
    assert slip_audio.content.decode("utf-8") == slip["readback"][lang]


def test_switch_language_preserves_saved_cards_and_current_draft(monkeypatch, tmp_path):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    desk = Desk(TestClient(create_app()), "te")
    desk.say(phrases["te"]["job"])
    first = desk.say("అవును")
    assert first["reply"]["te"] == "పని చీటీ #1 సేవ్ అయింది"

    desk.action("new")
    draft = desk.say("పది పీసులు పన్నెండు రూపాయలు శనివారం కుట్టుపని")
    second = desk.post("confirm", json={
        "revision": draft["revision"], "proposal_id": draft["dialog"]["proposal_id"], "answer": "yes",
    })
    assert second["reply"]["te"] == "పని చీటీ #2 సేవ్ అయింది"
    assert second["batch"]["number"] == 2

    desk.client = TestClient(create_app())
    reloaded = ok(desk.client.get("/api/settlement/state", headers=desk.auth))
    assert reloaded == second
    hindi = desk.post("language", json={"lang": "hi", "revision": reloaded["revision"]})
    assert hindi["lang"] == "hi" and hindi["guide"] == "handover" and hindi["example"] == phrases["hi"]["handover"]
    assert hindi["reply"]["hi"] == "काम की पर्ची #2 दर्ज हो गई"
    for key in ("batch", "batches", "summary", "dialog"):
        assert hindi[key] == reloaded[key]

    def render_prompt(text, *, lang):
        assert lang == "hi"
        return text.encode("utf-8")

    monkeypatch.setattr(tts, "render_private", render_prompt)
    audio = desk.client.get("/api/settlement/audio", headers=desk.auth, params={"revision": hindi["revision"]})
    assert audio.content.decode("utf-8") == hindi["reply"]["hi"]
    for card in (first, second):
        reopened = desk.action("select", card["batch"]["id"])
        assert reopened["batch"] == card["batch"] and reopened["summary"] == card["summary"]
        assert reopened["lang"] == "hi"

    draft = desk.action("handover")
    switched = desk.post("language", json={"lang": "te", "revision": draft["revision"]})
    assert switched["lang"] == "te" and switched["dialog"] == draft["dialog"]
    stale = desk.client.post("/api/settlement/language", headers=desk.auth,
                            json={"lang": "hi", "revision": draft["revision"]})
    assert stale.status_code == 409
    assert desk.say("పది")["dialog"]["proposal_id"]


@pytest.mark.parametrize("lang,job,contractor,register,warning", [
    ("hi", "पाँच पीस बारह रुपये शनिवार सिलाई", "ठेकेदार बोल रहे हैं", "मैं ठेकेदार का रजिस्टर पढ़ रही हूँ",
     "काम की पर्ची में पाँच पीस हैं। ठेकेदार के हिसाब में पच्चीस पीस हैं।"),
    ("te", "ఐదు పీసులు పన్నెండు రూపాయలు శనివారం కుట్టుపని", "కాంట్రాక్టర్ చెప్తున్నారు", "రిజిస్టర్ చూసి చెప్తున్నాను",
     "పని చీటీలో ఐదు పీసులు ఉన్నాయి. కాంట్రాక్టర్ లెక్కలో ఇరవై ఐదు పీసులు ఉన్నాయి."),
])
def test_spoken_sources_and_mismatch_readback(monkeypatch, tmp_path, lang, job, contractor, register, warning):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    desk, p = Desk(TestClient(create_app()), lang), phrases[lang]
    desk.say(job)
    assigned = desk.say(p["yes"])
    assert desk.say(contractor)["dialog"]["role"] == "contractor"
    assert desk.say(register)["dialog"]["role"] == "register"
    proposal = desk.say(p["account"])
    assert warning in proposal["reply"][lang]
    assert proposal["dialog"]["proposal_id"] and proposal["summary"] == assigned["summary"]
    assert desk.say(p["no"])["summary"] == assigned["summary"]

    desk.say(contractor)
    proposal = desk.say(p["account"])
    assert warning in proposal["reply"][lang]
    saved = desk.say(p["yes"])
    assert saved["summary"]["assessment_role"] == "contractor"
    assert saved["summary"]["count_check"] == {"basis": "assignment", "recorded": 5, "reported": 25}
    assert not saved["summary"]["count_conflict"]
    assert warning in desk.action("summary")["reply"][lang]
    slip = ok(desk.client.get("/api/settlement/slip", headers=desk.auth))
    assert warning in slip["readback"][lang] and slip["summary"]["count_check"] == saved["summary"]["count_check"]

    desk.action("worker")
    desk.say(p["handover"])
    resolved = desk.say(p["yes"])
    assert resolved["summary"]["count_check"] is None


@pytest.mark.parametrize("lang,counts", [("hi", ("दस", "बीस", "पच्चीस")), ("te", ("పది", "ఇరవై", "ఇరవై ఐదు"))])
@pytest.mark.parametrize("real", [False, pytest.param(True, marks=pytest.mark.skipif(
    find_spec("vosk") is None or shutil.which("ffmpeg") is None, reason="requires Docker voice engines",
))])
def test_short_answers_to_guided_piece_counts(monkeypatch, tmp_path, lang, counts, real):
    if real:
        from vosk import SetLogLevel
        SetLogLevel(-1)
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    client, p = TestClient(create_app()), phrases[lang]
    for count, word in zip((10, 20, 25), counts):
        desk = Desk(client, lang)
        result = desk.say(word, real=real)
        assert result["dialog"]["ask"] == "rate", result["heard"]
        desk.say("बारह रुपये" if lang == "hi" else "పన్నెండు రూపాయలు")
        skip = "छोड़ें" if lang == "hi" else "వదిలేయండి"
        desk.say(skip)
        desk.say(skip)
        result = desk.say(p["yes"])
        assert result["summary"]["terms"]["quantity"] == count

        result = desk.say(word, real=real)
        assert result["dialog"]["proposal_id"] and result["summary"]["handover"] is None, result["heard"]
        assert desk.say(p["yes"])["summary"]["handover"] == count

        desk.action("contractor")
        result = desk.say(word, real=real)
        assert result["dialog"]["ask"] == "pending", result["heard"]
        result = desk.say("0")
        assert result["dialog"]["proposal_id"] and result["summary"]["accepted"] is None
        assert desk.say(p["yes"])["summary"]["accepted"] == count


def test_stale_and_duplicate_confirmation(monkeypatch, tmp_path):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    client = TestClient(create_app())
    desk = Desk(client, "hi")
    draft = desk.say(phrases["hi"]["job"])
    body = {"revision": draft["revision"], "proposal_id": draft["dialog"]["proposal_id"], "answer": "yes"}
    assert len(desk.post("confirm", json=body)["summary"]["events"]) == 1
    assert len(desk.post("confirm", json=body)["summary"]["events"]) == 1
    response = client.post("/api/settlement/turn", headers=desk.auth,
                           files={"revision": (None, str(draft["revision"])), "text": (None, "हाँ")})
    assert response.status_code == 409


def test_switch_language_on_existing_register_preserves_cards_and_draft(monkeypatch, tmp_path):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    client = TestClient(create_app())
    desk = Desk(client, "te")
    for card in range(2):
        if card:
            desk.action("new")
        desk.say(phrases["te"]["job"])
        desk.say(phrases["te"]["yes"])
    pending = desk.say(phrases["te"]["handover"])
    assert pending["dialog"]["proposal_id"]

    switched = desk.post("language", json={"lang": "hi", "revision": pending["revision"]})
    assert switched["lang"] == "hi" and switched["example"] == phrases["hi"]["yes"]
    assert switched["revision"] == pending["revision"] + 1
    for key in ("batch", "batches", "dialog", "summary"):
        assert switched[key] == pending[key]

    reopened = TestClient(create_app())
    assert ok(reopened.get("/api/settlement/state", headers=desk.auth)) == switched
    stale = reopened.post("/api/settlement/language", headers=desk.auth,
                          json={"lang": "te", "revision": pending["revision"]})
    assert stale.status_code == 409

    def render(text, *, lang):
        assert lang == "hi" and text == switched["reply"]["hi"]
        return b"RIFF"

    def transcribe(audio, grammar, *, lang):
        assert lang == "hi" and grammar == "SETTLEMENT_CONFIRM"
        return phrases["hi"]["yes"]

    monkeypatch.setattr(tts, "render_private", render)
    monkeypatch.setattr(stt, "transcribe", transcribe)
    audio = reopened.get("/api/settlement/audio", headers=desk.auth, params={"revision": switched["revision"]})
    assert audio.content == b"RIFF"
    saved = desk.post("turn", files={"revision": (None, str(switched["revision"])),
                                     "audio": ("confirm.wav", b"RIFF", "audio/wav")})
    assert saved["summary"]["handover"] == 25
    old_card = desk.action("select", saved["batches"][1]["id"])
    assert old_card["batch"]["number"] == 1 and old_card["lang"] == "hi"
    restored = desk.post("language", json={"lang": "te", "revision": old_card["revision"]})
    assert restored["lang"] == "te" and restored["batch"] == old_card["batch"]


def test_fractional_amount_and_wrong_role_do_not_change_record(monkeypatch, tmp_path):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    client = TestClient(create_app())
    desk = Desk(client, "hi")
    assert not desk.say("काम बीस पीस 12.50 रुपये")["dialog"]["proposal_id"]
    assert desk.state["summary"]["events"] == []
    desk.say(phrases["hi"]["job"])
    desk.say("हाँ जी")
    desk.say("पच्चीस पीस दिए")
    desk.say("हाँ जी")
    desk.action("register")
    desk.say("बीस मंजूर पाँच पेंडिंग तीस रुपये कटौती")
    desk.say("हाँ जी")
    before = desk.state["summary"]
    assert before["assessment_role"] == "register"
    desk.action("contractor")
    assert not desk.say("असल में तेईस मंजूर")["dialog"]["proposal_id"]
    assert desk.state["summary"] == before


def test_stale_slip_audio_never_reads_a_new_revision(monkeypatch, tmp_path):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    client = TestClient(create_app())
    desk = Desk(client, "hi")
    desk.say(phrases["hi"]["job"])
    desk.say("हाँ जी")
    slip = ok(client.get("/api/settlement/slip", headers=desk.auth))
    desk.action("summary")
    response = client.get("/api/settlement/audio", headers=desk.auth,
                          params={"batch": slip["batch"]["id"], "revision": slip["revision"]})
    assert response.status_code == 409


def test_schedule_unknown_and_conflicting_claims():
    p = extract("काम बीस पीस चौदह रुपये कल", "hi", "job", None, date(2026, 11, 30))
    assert p[1] == {"quantity": 20, "rate": 14, "due": "2026-12-01"}
    assert extract("काम बीस पीस चौदह रुपये बारह दिसंबर", "hi", "job", None, date(2026, 11, 30))[1] == {
        "quantity": 20, "rate": 14, "due": "2026-12-12",
    }
    assert extract("పన్నెండు డిసెంబర్", "te", "job", "due", date(2026, 11, 30))[1]["due"] == "2026-12-12"
    events = [{"id": "j", "kind": "job", "data": {"quantity": 20, "rate_paise": 1400}, "replaces": None},
              {"id": "h", "kind": "handover", "data": {"delivered": 20}, "replaces": None},
              {"id": "a", "kind": "assessment", "role": "register", "data": {"accepted": 21}, "replaces": None}]
    state = reconcile(events)
    assert state["count_conflict"] and state["assessment_role"] == "register"
    assert state["count_check"] == {"basis": "handover", "recorded": 20, "reported": 21}
    assert state["deduction_paise"] is None and state["contractor_net_paise"] is None
    assert state["received_paise"] is None


@pytest.mark.parametrize("lang", ("hi", "te"))
@pytest.mark.skipif(find_spec("vosk") is None or shutil.which("ffmpeg") is None, reason="requires Docker voice engines")
def test_settlement_real_bundled_engines(monkeypatch, tmp_path, lang):
    from vosk import SetLogLevel

    SetLogLevel(-1)
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    assert stt.is_available(lang) and tts.is_available(lang)
    client = TestClient(create_app())
    desk, p = Desk(client, lang), phrases[lang]
    desk.action("job")
    for field, text in (("quantity", "पच्चीस पीस" if lang == "hi" else "ఇరవై ఐదు పీసులు"),
                        ("rate", "बारह रुपये" if lang == "hi" else "పన్నెండు రూపాయలు"),
                        ("due", "शनिवार" if lang == "hi" else "శనివారం"),
                        ("description", "कढ़ाई" if lang == "hi" else "కుట్టుపని")):
        assert desk.state["dialog"]["ask"] == field, desk.state
        desk.say(text, real=True)
    assert desk.state["dialog"]["proposal_id"], desk.state
    result = desk.say(p["yes"], real=True)
    assert result["summary"]["expected_paise"] == 30000, (result["heard"], result["reply"]["en"])
    handover = desk.say(p["handover"], real=True)
    assert "25" in handover["reply"]["en"], (handover["heard"], handover["reply"]["en"])
    result = desk.say(p["yes"], real=True)
    assert result["summary"]["handover"] == 25, (result["heard"], result["reply"]["en"])
    register = desk.say("ठेकेदार का रजिस्टर पढ़ रही हूँ" if lang == "hi" else "రిజిస్టర్ చూసి చెప్తున్నాను", real=True)
    assert register["dialog"]["role"] == "register", register["heard"]
    contractor = desk.say("ठेकेदार बोल रहे हैं" if lang == "hi" else "కాంట్రాక్టర్ చెప్తున్నారు", real=True)
    assert contractor["dialog"]["role"] == "contractor", contractor["heard"]
    result = desk.say(p["account"], real=True)
    assert result["dialog"]["proposal_id"], (result["heard"], result["reply"]["en"])
    result = desk.say(p["yes"], real=True)
    assert result["summary"]["pending_paise"] == 6000 and result["summary"]["deduction_paise"] == 3000, result["summary"]
    result = desk.say(p["correct"], real=True)
    if result["dialog"]["ask"] == "accepted":
        result = desk.say("तेईस" if lang == "hi" else "ఇరవై మూడు", real=True)
    assert result["dialog"]["ask"] == "pending", (result["heard"], result["reply"]["en"])
    desk.say(p["remaining"], real=True)
    desk.say(p["yes"], real=True)
    result = desk.say(p["summary"], real=True)
    assert result["summary"]["pending_paise"] == 2400 and "₹24" in result["reply"]["en"], (result["heard"], result["reply"]["en"])
    desk.action("deduction")
    result = desk.say("चालीस रुपये कटौती" if lang == "hi" else "నలభై రూపాయలు కోత", real=True)
    assert result["dialog"]["proposal_id"] and "₹40" in result["reply"]["en"], (result["heard"], result["reply"]["en"])
    result = desk.say(p["yes"], real=True)
    assert result["summary"]["pending_paise"] == 2400 and result["summary"]["deduction_paise"] == 4000
    audio = client.get("/api/settlement/audio", headers=desk.auth, params={"revision": result["revision"]})
    assert audio.status_code == 200 and audio.content.startswith(b"RIFF")
