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

    def propose_job(self, text):
        draft = self.say(text)
        assert draft["dialog"]["ask"] == "contractor_name", draft
        return self.say("skip")


@pytest.mark.parametrize("lang,first,second", [("hi", "सीमा", "रवि"), ("te", "లక్ష్మి", "రవి")])
def test_contractor_name_is_reviewable_and_saved_with_its_card(monkeypatch, tmp_path, lang, first, second):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    client = TestClient(create_app())
    desk, p = Desk(client, lang), phrases[lang]

    draft = desk.say(p["job"])
    assert draft["dialog"]["ask"] == "contractor_name" and draft["batches"] == []
    assert desk.say(p["yes"])["dialog"]["ask"] == "contractor_name"
    proposed = desk.say(second)
    assert second in proposed["reply"][lang] and proposed["batches"] == []

    assert desk.action("edit_contractor_name")["dialog"]["ask"] == "contractor_name"
    revised = desk.say(first)
    assert first in revised["reply"][lang] and revised["batches"] == []
    assert revised["dialog"]["proposal_id"] != proposed["dialog"]["proposal_id"]
    assert desk.say(p["yes"])["batch"]["contractor_name"] == first

    desk.action("new")
    desk.say(p["job"])
    desk.say(second)
    assert desk.say(p["no"])["batch"]["contractor_name"] == first
    desk.action("new")
    desk.say(p["job"])
    desk.say(second)
    saved = desk.say(p["yes"])
    assert [card["contractor_name"] for card in saved["batches"]] == [second, first]
    slip = ok(client.get("/api/settlement/slip", headers=desk.auth, params={"batch": saved["batch"]["id"]}))
    assert slip["batch"]["contractor_name"] == second


@pytest.mark.parametrize("lang", ("hi", "te"))
def test_complete_settlement_keeps_roles_and_history(monkeypatch, tmp_path, lang):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    client = TestClient(create_app())
    desk, p = Desk(client, lang), phrases[lang]
    draft = desk.propose_job(p["job"])
    assert draft["dialog"]["proposal_id"] and draft["summary"]["events"] == []
    assert ("दर्ज कर दूँ?" if lang == "hi" else "నమోదు చేయనా?") in draft["reply"][lang]
    retry = desk.say("")
    assert retry["dialog"]["proposal_id"] == draft["dialog"]["proposal_id"]
    assert draft["reply"]["en"] in retry["reply"]["en"]
    assert desk.say(p["no"])["batch"] is None
    desk.propose_job(p["job"])
    assert desk.say(p["yes"])["summary"]["expected_paise"] == 30000
    batch = desk.state["batch"]
    desk.say(p["handover"])
    desk.say(p["yes"])
    assert desk.say(p["account"])["summary"]["accepted"] is None
    desk.action("contractor")
    first = desk.say(p["account"])
    assert first["dialog"]["proposal_id"], first
    discrepancy = desk.say(p["yes"])["summary"]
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
    desk.action("new")
    desk.propose_job(p["job"])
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
    desk.propose_job(phrases["te"]["job"])
    first = desk.say("అవును")
    assert first["reply"]["te"] == "పని చీటీ #1 సేవ్ అయింది"

    desk.action("new")
    draft = desk.propose_job("పది పీసులు పన్నెండు రూపాయలు శనివారం కుట్టుపని")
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
    desk.propose_job(job)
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
    draft = desk.propose_job(phrases["hi"]["job"])
    body = {"revision": draft["revision"], "proposal_id": draft["dialog"]["proposal_id"], "answer": "yes"}
    assert len(desk.post("confirm", json=body)["summary"]["events"]) == 1
    assert len(desk.post("confirm", json=body)["summary"]["events"]) == 1
    response = client.post("/api/settlement/turn", headers=desk.auth,
                           files={"revision": (None, str(draft["revision"])), "text": (None, "हाँ")})
    assert response.status_code == 409


def test_fractional_amount_and_wrong_role_do_not_change_record(monkeypatch, tmp_path):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    client = TestClient(create_app())
    desk = Desk(client, "hi")
    assert not desk.say("काम बीस पीस 12.50 रुपये")["dialog"]["proposal_id"]
    assert desk.state["summary"]["events"] == []
    desk.propose_job(phrases["hi"]["job"])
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
    desk.propose_job(phrases["hi"]["job"])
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
    name = "सीमा" if lang == "hi" else "లక్ష్మి"
    assert desk.state["dialog"]["ask"] == "contractor_name", desk.state
    named = desk.say(name, real=True)
    assert named["heard"] == name and name in named["reply"][lang], named
    assert named["dialog"]["proposal_id"] and named["batch"] is None, named
    result = desk.say(p["yes"], real=True)
    assert result["batch"]["contractor_name"] == name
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
    assert "₹300" in result["reply"]["en"] and "₹276" in result["reply"]["en"], (result["heard"], result["reply"]["en"])
    result = desk.say("हिसाब सुनाएँ" if lang == "hi" else "లెక్క వివరించండి", real=True)
    assert result["summary"]["pending_paise"] == 2400 and "₹24" in result["reply"]["en"], (result["heard"], result["reply"]["en"])
    assert "Handed over minus accepted: 2 pieces." in result["reply"]["en"]
    desk.action("deduction")
    result = desk.say("चालीस रुपये कटौती" if lang == "hi" else "నలభై రూపాయలు కోత", real=True)
    assert result["dialog"]["proposal_id"] and "₹40" in result["reply"]["en"], (result["heard"], result["reply"]["en"])
    result = desk.say(p["yes"], real=True)
    assert result["summary"]["pending_paise"] == 2400 and result["summary"]["deduction_paise"] == 4000
    audio = client.get("/api/settlement/audio", headers=desk.auth, params={"revision": result["revision"]})
    assert audio.status_code == 200 and audio.content.startswith(b"RIFF")


@pytest.mark.parametrize("lang,payment", [("hi", "50 रुपये मिले"), ("te", "50 రూపాయలు వచ్చాయి")])
def test_worker_balance_and_contractor_comparison_are_job_scoped(monkeypatch, tmp_path, lang, payment):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    client = TestClient(create_app())
    desk = Desk(client, lang)
    p = phrases[lang]
    desk.propose_job(p["job"])
    job = desk.say(p["yes"])["batch"]["id"]
    desk.say(p["handover"])
    desk.say(p["yes"])
    desk.say(payment)
    worker = desk.say(p["yes"])["summary"]["payment_summary"]
    assert (worker["completed_balance"], worker["balance"], worker["work_difference"]) == (25000, None, None)
    assert "missing" in desk.action("summary")["reply"]["en"]
    desk.action("contractor")
    desk.say(p["account"])
    confirmed = desk.say(p["yes"])["summary"]["payment_summary"]
    assert (confirmed["accepted"], confirmed["balance"], confirmed["work_difference"],
            confirmed["balance_difference"]) == (24000, 19000, 6000, 6000)
    desk.action("new")
    desk.propose_job(p["job"])
    other = desk.say(p["yes"])["summary"]["payment_summary"]
    assert other["accepted"] is None and other["received"] == 0
    slip = ok(client.get("/api/settlement/slip", params={"batch": job}, headers=desk.auth))
    assert slip["summary"]["payment_summary"] == confirmed
    assert "190" in slip["readback"]["en"] and "250" in slip["readback"]["en"]
    assert slip["readback"][lang]


@pytest.mark.parametrize("lang,payment", [("hi", "50 रुपये मिले"), ("te", "50 రూపాయలు వచ్చాయి")])
def test_new_work_isolates_draft_and_preserves_saved_card(monkeypatch, tmp_path, lang, payment):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    client = TestClient(create_app())
    desk = Desk(client, lang)
    p = phrases[lang]
    desk.propose_job(p["job"])
    original = desk.say(p["yes"])["batch"]["id"]
    desk.say(p["handover"])
    desk.say(p["yes"])
    desk.say(payment)
    original_state = desk.say(p["yes"])
    original_summary = original_state["summary"]
    assert original_summary["payment_summary"]["completed_balance"] == 25000

    draft = desk.action("new")
    assert draft["guide"] == "job" and draft["batch"] is None
    assert draft["new_job_draft"] == {"quantity": None, "rate_paise": None, "due": None}
    assert draft["summary"]["events"] == [] and draft["summary"]["payment_summary"]["received"] == 0
    assert [card["id"] for card in draft["batches"]] == [original]
    stale = client.post("/api/settlement/turn", headers=desk.auth, files={
        "revision": (None, str(original_state["revision"])), "text": (None, payment),
    })
    assert stale.status_code == 409
    refreshed = ok(client.get("/api/settlement/state", headers=desk.auth))
    assert refreshed["batch"] is None and refreshed["new_job_draft"] == draft["new_job_draft"]
    assert ok(client.get("/api/settlement/slip", params={"batch": original}, headers=desk.auth))["summary"] == original_summary

    proposed = desk.propose_job(p["job"])
    assert proposed["new_job_draft"]["quantity"] == 25 and proposed["new_job_draft"]["rate_paise"] == 1200
    assert proposed["batch"] is None and len(proposed["batches"]) == 1
    restored = desk.action("cancel")
    assert restored["batch"]["id"] == original and restored["summary"] == original_summary
    desk.action("new")
    desk.propose_job(p["job"])
    saved = desk.say(p["yes"])
    assert saved["batch"]["id"] != original and len(saved["batches"]) == 2
    assert saved["summary"]["payment_summary"]["received"] == 0 and saved["summary"]["handover"] is None
    assert desk.action("select", original)["summary"] == original_summary


@pytest.mark.parametrize("lang,payment,question,correction", [
    ("hi", "210 रुपये मिले", "पुरानी पर्चियों में कितना बाकी है", "210 नहीं 200 रुपये मिले"),
    ("te", "210 రూపాయలు వచ్చాయి", "నా పాత చీటీలలో ఇంకా ఎంత డబ్బు రావాలి", "210 కాదు 200 రూపాయలు ఇచ్చారు"),
])
def test_finale_records_reminders_questions_corrections_and_undo(monkeypatch, tmp_path, lang, payment, question, correction):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    client = TestClient(create_app())
    desk = Desk(client, lang)
    p = phrases[lang]
    desk.propose_job(p["job"])
    desk.say(p["yes"])
    desk.say(p["handover"])
    desk.say(p["yes"])
    desk.say(payment)
    desk.say(p["yes"])
    desk.action("contractor")
    desk.say(p["account"])
    desk.say(p["yes"])
    desk.action("worker")
    state = desk.post("details", json={"revision": desk.state["revision"], "contractor_name": "Tailor A", "payment_due": "2000-01-01"})
    assert state["dialog"]["proposal_id"] and state["batch"]["payment_due"] is None
    state = desk.say(p["yes"])
    assert state["batch"]["reminder"] == {"status": "overdue", "partial": True, "balance": 9000}
    assert state["summary"]["payment_summary"]["balance"] == 3000
    assert state["summary"]["payment_summary"]["work_difference"] == 6000
    events = state["summary"]["events"]
    reply = desk.say(question)
    assert "90" in reply["reply"]["en"] and reply["summary"]["events"] == events
    reminder = desk.say("रिमाइंडर" if lang == "hi" else "గుర్తు")
    assert "90" in reminder["reply"]["en"] and "2000-01-01" in reminder["reply"]["en"]
    ambiguous = desk.say("5 पीस पूरे नहीं हुए" if lang == "hi" else "5 పీసులు ఇంకా పూర్తి కాలేదు")
    assert not ambiguous["dialog"]["proposal_id"] and ambiguous["summary"]["events"] == events
    corrected = desk.say(correction)
    assert corrected["dialog"]["proposal_id"] and corrected["summary"]["events"] == events
    assert "210" in corrected["reply"]["en"] and "200" in corrected["reply"]["en"]
    assert desk.say(p["yes"])["summary"]["payment_summary"]["completed_balance"] == 10000
    undo = desk.action("undo")
    assert undo["dialog"]["proposal_id"]
    reverted = desk.say(p["yes"])
    assert reverted["summary"]["payment_summary"]["completed_balance"] == 9000
    assert len(reverted["summary"]["events"]) == len(events) + 2
    first = reverted["batch"]["id"]
    desk.action("new")
    desk.propose_job(p["job"])
    assert desk.say(p["yes"])["batch"]["id"] != first
    reopened = desk.say("पर्ची नंबर 1" if lang == "hi" else "చీటీ నంబర్ 1")
    assert reopened["batch"]["id"] == first
    slip = ok(client.get("/api/settlement/slip", headers=desk.auth))
    assert "90" in slip["readback"]["en"] and slip["batch"]["contractor_name"] == "Tailor A"
    date_prompt = "भुगतान की तारीख कल" if lang == "hi" else "చెల్లింపు తేదీ రేపు"
    desk.say(date_prompt)
    updated = desk.say(p["yes"])
    assert updated["batch"]["reminder"]["status"] == "upcoming"
    ranking = desk.say("किस ठेकेदार के पास सबसे ज्यादा बाकी है क्या" if lang == "hi" else "నాకు ఏ కాంట్రాక్టర్ దగ్గర ఎక్కువ డబ్బు రావాలి")
    assert "Tailor A" in ranking["reply"]["en"] and "90" in ranking["reply"]["en"]
    desk.say("90 रुपये मिले" if lang == "hi" else "90 రూపాయలు వచ్చాయి")
    cleared = desk.say(p["yes"])
    assert cleared["batch"]["reminder"]["status"] == "paid"
    assert cleared["summary"]["payment_summary"]["excess"] == 6000
    assert ok(client.get("/api/settlement/reminders", headers=desk.auth)) == []


@pytest.mark.parametrize("lang,question,follow_up,share_word", [
    ("hi", "balance कितना", "और मिले कितने", "व्हाट्सएप खोलो"),
    ("te", "balance ఎంత", "మరి ఎంత ఇచ్చారు", "వాట్సాప్ తెరవండి"),
])
def test_questions_preserve_open_proposal_and_statement_intent_is_read_only(monkeypatch, tmp_path, lang, question, follow_up, share_word):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    client = TestClient(create_app())
    desk = Desk(client, lang)
    p = phrases[lang]
    desk.propose_job(p["job"])
    saved = desk.say(p["yes"])
    batch = saved["batch"]["id"]
    desk.say(p["handover"])
    desk.say(p["yes"])
    desk.say("50 रुपये मिले" if lang == "hi" else "50 రూపాయలు వచ్చాయి")
    desk.say(p["yes"])
    pending = desk.say("10 रुपये मिले" if lang == "hi" else "10 రూపాయలు వచ్చాయి")
    answered = desk.say(question)
    assert "250" in answered["reply"]["en"]
    assert answered["dialog"]["proposal_id"] == pending["dialog"]["proposal_id"]
    follow = desk.say(follow_up)
    assert "50" in follow["reply"]["en"]
    assert follow["dialog"]["proposal_id"] == pending["dialog"]["proposal_id"]
    assert follow["summary"]["events"] == pending["summary"]["events"]
    monkeypatch.setattr(stt, "transcribe", lambda *_args, **_kwargs: share_word)
    reply = ok(client.post("/api/settlement/statement-intent", params={"batch": batch}, headers=desk.auth,
                           files={"audio": ("utterance.wav", b"RIFF", "audio/wav")}))
    assert reply == {"intent": "share"}
    monkeypatch.setattr(stt, "transcribe", lambda *_args, **_kwargs: p["yes"])
    approval = ok(client.post("/api/settlement/statement-intent", params={"batch": batch, "confirming": True},
                              headers=desk.auth, files={"audio": ("utterance.wav", b"RIFF", "audio/wav")}))
    assert approval == {"intent": "approve"}
    assert ok(client.get("/api/settlement/state", headers=desk.auth))["revision"] == follow["revision"]
    desk.action("cancel")
    ambiguous = desk.say("25 नहीं 24 पीस" if lang == "hi" else "25 కాదు 24 పీసులు")
    assert ambiguous["dialog"]["proposal_id"] is None
    resolved = desk.say("सौंपे" if lang == "hi" else "అప్పగించిన")
    assert resolved["dialog"]["proposal_id"] and resolved["summary"]["handover"] == 25
    confirmed = desk.say(p["yes"])
    assert confirmed["summary"]["handover"] == 24 and confirmed["summary"]["terms"]["quantity"] == 25


@pytest.mark.parametrize("lang,question", [
    ("te", "నాకు ఎంత బాకీ రావాలి"),
    ("te", "నాకు ఎన్ని పైసలు రావాలి"),
    ("te", "నాకు ఇంకా ఎన్ని డబ్బులు రావాలి"),
    ("hi", "मुझे कितने पैसे मिलने बाकी हैं"),
    ("te", "balance ఎంత"),
])
def test_audio_question_routes_before_new_work_step(monkeypatch, tmp_path, lang, question):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    desk = Desk(TestClient(create_app()), lang)
    p = phrases[lang]
    desk.propose_job(p["job"])
    desk.say(p["yes"])
    desk.say(p["handover"])
    desk.say(p["yes"])
    desk.say("50 रुपये मिले" if lang == "hi" else "50 రూపాయలు వచ్చాయి")
    original = desk.say(p["yes"])
    draft = desk.action("new")
    assert draft["dialog"]["ask"] == "quantity"
    def recognize(_clip, grammar, *, lang):
        assert grammar == "SETTLEMENT"
        return question
    monkeypatch.setattr(stt, "transcribe", recognize)
    answer = desk.post("turn", files={"revision": (None, str(draft["revision"])),
                                      "audio": ("question.wav", b"RIFF", "audio/wav")})
    assert "250" in answer["reply"]["en"]
    assert answer["dialog"] == draft["dialog"] and answer["new_job_draft"] == draft["new_job_draft"]
    assert answer["summary"]["events"] == []
    desk.say("18")
    assert desk.state["dialog"]["ask"] == "rate"
    assert desk.state["new_job_draft"]["quantity"] == 18
    assert desk.action("cancel")["summary"] == original["summary"]


@pytest.mark.parametrize("lang,job,payment,correction,draft_fix", [
    ("te", "20 పీసులు 12 రూపాయలు శనివారం కుట్టుపని", "210 రూపాయలు వచ్చాయి", "ఇరవై కాదు ఇరవై ఐదు పీసులు", "20 కాదు 24 పీసులు"),
    ("hi", "20 पीस 12 रुपये शनिवार कढ़ाई", "210 रुपये मिले", "बीस नहीं पच्चीस पीस", "20 नहीं 24 पीस"),
])
def test_conversational_correction_and_independent_draft(monkeypatch, tmp_path, lang, job, payment, correction, draft_fix):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    desk = Desk(TestClient(create_app()), lang)
    p = phrases[lang]
    desk.propose_job(p["job"])
    original_id = desk.say(p["yes"])["batch"]["id"]
    desk.say("20 पीस दिए" if lang == "hi" else "20 పీసులు ఇచ్చాను")
    desk.say(p["yes"])
    desk.say(payment)
    original = desk.say(p["yes"])["summary"]
    assert original["payment_summary"]["completed_balance"] == 3000
    proposed = desk.say(correction)
    assert proposed["dialog"]["proposal_id"] and proposed["summary"] == original
    assert "20" in proposed["reply"]["en"] and "25" in proposed["reply"]["en"]
    assert desk.say(p["no"])["summary"] == original
    desk.say(correction)
    updated = desk.say(p["yes"])
    assert updated["summary"]["handover"] == 25
    assert updated["summary"]["payment_summary"]["completed_balance"] == 9000
    assert updated["summary"]["events"][-1]["replaces"]
    assert "90" in updated["reply"]["en"]

    draft = desk.action("new")
    assert draft["batch"] is None and draft["summary"]["events"] == []
    assert draft["summary"]["payment_summary"]["received"] == 0
    desk.say("20")
    proposed = desk.say(draft_fix)
    assert proposed["new_job_draft"]["quantity"] == 20 and proposed["dialog"]["proposal_id"]
    accepted = desk.say(p["yes"])
    assert accepted["new_job_draft"]["quantity"] == 24 and accepted["dialog"]["ask"] == "rate"
    assert accepted["batch"] is None and accepted["summary"]["events"] == []
    restored = desk.action("cancel")
    assert restored["batch"]["id"] == original_id and restored["summary"] == updated["summary"]


@pytest.mark.parametrize("lang,yes", [("hi", "हाँ जी"), ("te", "అవును")])
def test_unambiguous_audio_confirmation_uses_one_recognition_pass(monkeypatch, tmp_path, lang, yes):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    desk = Desk(TestClient(create_app()), lang)
    draft = desk.propose_job(phrases[lang]["job"])
    calls = []
    def recognize(_clip, grammar, **_kwargs):
        calls.append(grammar)
        return yes
    monkeypatch.setattr(stt, "transcribe", recognize)
    result = desk.post("turn", files={"revision": (None, str(draft["revision"])),
                                      "audio": ("confirm.wav", b"RIFF", "audio/wav")})
    assert calls == ["SETTLEMENT_CONFIRM"]
    assert result["batch"] and result["dialog"]["proposal_id"] is None


@pytest.mark.parametrize("lang,utterance,query", [
    ("te", "నాకు రేపు డబ్బులు రావాలి", "నాకు రావాల్సిన డబ్బులు ఆలస్యం అయ్యాయా"),
    ("hi", "मुझे कल पैसे मिलेंगे", "क्या मेरे भुगतान में देरी है"),
])
def test_reminder_confirmation_partial_payments_and_refresh(monkeypatch, tmp_path, lang, utterance, query):
    from app.settlement import service
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.setattr(service, "local_today", lambda timezone_name=None: date(2026, 12, 10))
    client = TestClient(create_app())
    desk = Desk(client, lang)
    p = phrases[lang]
    desk.propose_job(p["job"])
    original_due = desk.say(p["yes"])["summary"]["terms"]["due"]
    desk.say(p["handover"])
    desk.say(p["yes"])

    def pay(amount):
        desk.say(f"{amount} रुपये मिले" if lang == "hi" else f"{amount} రూపాయలు వచ్చాయి")
        desk.say(p["yes"])

    def list_reminders():
        return ok(client.get("/api/settlement/reminders", headers=desk.auth))

    pay(100)
    assert list_reminders() == []
    proposed = desk.say(utterance)
    assert proposed["dialog"]["proposal_id"] and proposed["batch"]["payment_due"] is None
    rejected = desk.say(p["no"])
    assert rejected["batch"]["payment_due"] is None
    desk.say(utterance)
    confirmed = desk.say(p["yes"])
    assert confirmed["batch"]["payment_due"] == "2026-12-11"
    assert confirmed["summary"]["terms"]["due"] == original_due
    assert list_reminders()[0]["reminder"]["status"] == "upcoming"
    desk.post("details", json={"revision": desk.state["revision"], "contractor_name": "Ramesh", "payment_due": "2026-12-09"})
    assert list_reminders()[0]["reminder"]["status"] == "upcoming"
    desk.say(p["yes"])
    overdue = list_reminders()[0]
    assert overdue["reminder"] == {"status": "overdue", "partial": True, "balance": 20000}
    assert overdue["accepted_balance"] is None
    desk.action("contractor")
    desk.say("20 मंजूर 3 पेंडिंग 2 विवाद" if lang == "hi" else "20 అంగీకరించారు 3 పెండింగ్ 2 వివాదం")
    desk.say(p["yes"])
    desk.action("worker")
    breakdown = list_reminders()[0]
    assert breakdown["reminder"]["balance"] == 20000
    assert breakdown["accepted_balance"] == 14000 and breakdown["disputed_work"] == 2400
    assert "200" in desk.say(query)["reply"]["en"]
    pay(50)
    assert list_reminders()[0]["reminder"]["balance"] == 15000
    refreshed = ok(client.get("/api/settlement/state", headers=desk.auth))
    assert refreshed["batch"]["reminder"]["balance"] == 15000
    pay(150)
    assert list_reminders() == []


def test_payment_date_phrase_parser():
    from app.settlement.language import payment_date
    today = date(2026, 12, 10)
    assert payment_date("నాకు శుక్రవారం డబ్బులు ఇస్తారు", "te", today) == (True, "2026-12-11")
    assert payment_date("ఈ నెల పదిహేనో తేదీన డబ్బులు ఇస్తారు", "te", today) == (True, "2026-12-15")
    assert payment_date("इस महीने पंद्रहवीं तारीख पैसे मिलेंगे", "hi", today) == (True, "2026-12-15")
    assert payment_date("आज 100 रुपये मिले", "hi", today) == (False, None)


@pytest.mark.parametrize("lang", ["te", "hi"])
def test_low_literacy_voice_navigation(monkeypatch, tmp_path, lang):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    desk = Desk(TestClient(create_app()), lang)
    p = phrases[lang]
    te = lang == "te"

    def speak(text):
        return desk.post("turn", files={"revision": (None, str(desk.state["revision"])),
                                        "text": (None, text), "guided": (None, "1")})

    greeting = desk.action("voice_help")
    assert "Hello" in greeting["reply"]["en"]
    assert speak("కొత్త పని నమోదు చేయాలి" if te else "नया काम दर्ज करना है")["dialog"]["ask"] == "contractor_name"
    speak("లక్ష్మి" if te else "सीमा")
    assert speak(p["yes"])["dialog"]["ask"] == "quantity"
    speak("25")
    repeat = speak("మళ్ళీ చెప్పు" if te else "फिर बताइए")
    assert repeat["dialog"]["ask"] == "rate" and repeat["new_job_draft"]["quantity"] == 25
    back = speak("వెనక్కి వెళ్ళాలి" if te else "पीछे जाना")
    assert back["dialog"]["ask"] == "quantity"
    skip = "వదిలేయండి" if te else "छोड़ें"
    for phrase in ("25", "12", skip, skip):
        speak(phrase)
    assert desk.state["dialog"]["proposal_id"] and "300" in desk.state["reply"]["en"]
    earned = speak(p["yes"])
    first = earned["batch"]["id"]
    assert "handed over" in earned["reply"]["en"]
    assert speak("పూర్తి చేసిన పీసులు నమోదు చేయాలి" if te else "सौंपे गए पीस दर्ज करना है")["dialog"]["ask"] == "delivered"
    speak("20")
    speak(p["yes"])
    assert speak("నాకు డబ్బులు ఇచ్చారు" if te else "मिला भुगतान दर्ज करना है")["dialog"]["ask"] == "payment"
    speak("100")
    speak(p["yes"])
    assert "140" in speak(p["summary"])["reply"]["en"]
    speak("20 కాదు 24 పీసులు" if te else "20 नहीं 24 पीस")
    assert speak(p["yes"])["summary"]["payment_summary"]["completed_balance"] == 18800
    assert "There are no saved" not in speak("నా పాత చీటీలు చూపించు" if te else "पुरानी पर्चियाँ दिखाइए")["reply"]["en"]
    assert "Saved cards" in desk.state["reply"]["en"]
    assert speak("చీటీ నంబర్ 1" if te else "पर्ची नंबर 1")["batch"]["id"] == first
    assert speak("కొత్త పని" if te else "नया काम")["batch"] is None
    assert speak("రద్దు చేయి" if te else "रद्द करो")["batch"]["id"] == first


@pytest.mark.parametrize("lang,share", [
    ("te", "నా పని లెక్క పంపించు"),
    ("hi", "मेरा हिसाब भेजिए"),
])
def test_statement_sharing_is_card_scoped_and_read_only(monkeypatch, tmp_path, lang, share):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    client = TestClient(create_app())
    desk = Desk(client, lang)
    p = phrases[lang]
    desk.propose_job(p["job"])
    first = desk.say(p["yes"])["batch"]["id"]
    desk.say(p["handover"])
    desk.say(p["yes"])
    desk.say("50 रुपये मिले" if lang == "hi" else "50 రూపాయలు వచ్చాయి")
    original = desk.say(p["yes"])
    assert original["summary"]["payment_summary"]["completed_balance"] == 25000
    monkeypatch.setattr(stt, "transcribe", lambda *_args, **_kwargs: share)
    preview = desk.post("turn", files={"revision": (None, str(desk.state["revision"])),
                                      "audio": ("voice.wav", b"RIFF", "audio/wav")})
    assert preview["reply"]["destination"] == "slip"
    assert preview["reply"]["statement_mode"] == "share" and preview["summary"] == original["summary"]
    monkeypatch.setattr(tts, "render_private", lambda words, **_kwargs: words.encode())
    prompt = client.get("/api/settlement/audio", headers=desk.auth, params={
        "batch": first, "revision": preview["revision"], "statement_confirm": True,
    })
    assert prompt.is_success and ("వాట్సాప్" if lang == "te" else "व्हाट्सएप") in prompt.content.decode()
    monkeypatch.setattr(stt, "transcribe", lambda *_args, **_kwargs: p["no"])
    cancelled = ok(client.post("/api/settlement/statement-intent", headers=desk.auth,
        params={"batch": first, "revision": preview["revision"], "confirming": True},
        files={"audio": ("voice.wav", b"RIFF", "audio/wav")}))
    assert cancelled == {"intent": "cancel"}
    assert ok(client.get("/api/settlement/state", headers=desk.auth))["summary"] == original["summary"]
    desk.action("new")
    desk.propose_job(p["job"])
    second = desk.say(p["yes"])["batch"]["id"]
    assert second != first
    latest = ok(client.get("/api/settlement/slip", headers=desk.auth, params={"batch": second}))
    saved = ok(client.get("/api/settlement/slip", headers=desk.auth, params={"batch": first}))
    assert latest["summary"]["payment_summary"]["received"] == 0
    assert saved["summary"]["payment_summary"]["received"] == 5000
    stale = client.post("/api/settlement/statement-intent", headers=desk.auth,
        params={"batch": first, "revision": preview["revision"], "confirming": True},
        files={"audio": ("voice.wav", b"RIFF", "audio/wav")})
    assert stale.status_code == 409


@pytest.mark.parametrize("lang, commands", [
    ("te", [("చీటీ వినిపించండి", "preview"), ("చిట్టీ వినిపించండి", "preview"),
            ("వాట్సాప్ తెరవండి", "share"), ("వాట్సప్ తెరవండి", "share"), ("లెక్క పంపండి", "share")]),
    ("hi", [("पर्ची सुनाइए", "preview"), ("व्हाट्सएप खोलिए", "share")]),
])
@pytest.mark.skipif(find_spec("vosk") is None or shutil.which("ffmpeg") is None, reason="requires Docker voice engines")
def test_slip_voice_commands_with_bundled_audio(monkeypatch, tmp_path, lang, commands):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    client = TestClient(create_app())
    desk = Desk(client, lang)
    desk.propose_job(phrases[lang]["job"])
    saved = desk.say(phrases[lang]["yes"])
    params = {"batch": saved["batch"]["id"], "revision": saved["revision"]}

    def recognize(text, *, confirming=False):
        audio = tts.render_private(text, lang=lang, example=True)
        assert audio.startswith(b"RIFF")
        response = client.post("/api/settlement/statement-intent", headers=desk.auth,
            params={**params, "confirming": confirming}, files={"audio": ("voice.wav", audio, "audio/wav")})
        return ok(response)["intent"]

    for text, intent in commands:
        assert recognize(text) == intent, text
    assert recognize(phrases[lang]["yes"], confirming=True) == "approve"
    assert recognize(phrases[lang]["no"], confirming=True) == "cancel"
    assert recognize(commands[-1][0], confirming=True) is None
    assert ok(client.get("/api/settlement/state", headers=desk.auth))["revision"] == saved["revision"]
