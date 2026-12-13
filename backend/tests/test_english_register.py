from importlib.util import find_spec
import shutil

from fastapi.testclient import TestClient
import pytest

from app.main import create_app
from app.nlu.numbers import numbers_in
from app.settlement.contractors import request
from app.voice import stt, tts
from app.config import piper_voice_path
from test_settlement import Desk, ok


def new_work(desk, name, *, real=False):
    assert desk.action("new_work")["dialog"]["ask"] == "contractor_name"
    assert desk.say(name, real=real)["dialog"]["confirming_contractor"]
    assert desk.say("yes", real=real)["dialog"]["ask"] == "quantity"


def test_english_register_reconciles_the_saved_records(monkeypatch, tmp_path):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    desk = Desk(TestClient(create_app()), "en")
    new_work(desk, "Ravi gave me this work")
    assert desk.say("I completed 25 pieces at 12 rupees each")["dialog"]["ask"] == "due"
    desk.say("skip")
    proposed = desk.say("skip")
    assert proposed["dialog"]["proposal_id"] and proposed["batch"] is None
    saved = desk.say("yes")
    card_id = saved["batch"]["id"]
    assert saved["batch"]["contractor_name"] == "Ravi" and saved["summary"]["handover"] == 25

    assert desk.say("Ravi accepted only 20 pieces")["dialog"]["ask"] == "pending"
    assert desk.say("five pending")["dialog"]["proposal_id"]
    assert desk.say("yes")["summary"]["accepted"] == 20
    desk.action("payment")
    draft = desk.say("Ravi paid me 100 rupees")
    assert draft["dialog"]["proposal_id"] and "Ravi, job card 1" in draft["reply"]["en"]
    assert desk.say("no")["summary"]["received_paise"] is None
    desk.say("Ravi paid me one hundred rupees")
    assert desk.say("yes")["summary"]["received_paise"] == 10000

    reply = desk.say("Why is there a difference in my balance?")["reply"]["en"]
    assert reply == ("You completed 25 pieces worth 300 rupees. Your contractor accepted 20 pieces worth 240 rupees. "
                     "The remaining 5 pieces, worth 60 rupees, are still pending acceptance. "
                     "You have received 100 rupees, so 140 rupees is outstanding for accepted work.")
    named = desk.say("How much money is Ravi still supposed to pay me?")
    assert named["reply"]["contractor_scope"] == saved["batch"]["contractor_id"]
    assert "₹140" in named["reply"]["en"]
    slip = ok(desk.client.get("/api/settlement/slip", headers=desk.auth, params={"batch": card_id}))
    assert slip["lang"] == "en" and slip["summary"]["payment_summary"]["balance"] == 14000
    assert desk.say("share statement")["reply"]["statement_mode"] == "share"

    desk.action("register")
    assert desk.say("deducted twenty rupees")["dialog"]["proposal_id"]
    assert desk.say("yes")["summary"]["deduction_paise"] == 2000
    desk.action("worker")
    assert desk.say("I agree with the deduction")["dialog"]["proposal_id"]
    assert desk.say("yes")["summary"]["payment_summary"]["balance"] == 12000
    corrected = desk.say("100 not 110 rupees received")
    assert corrected["dialog"]["proposal_id"], corrected["reply"]["en"]
    assert desk.say("yes")["summary"]["received_paise"] == 11000


def test_switching_all_three_register_languages_preserves_the_same_card_and_draft(monkeypatch, tmp_path):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    desk = Desk(TestClient(create_app()), "en")
    new_work(desk, "రవి")
    desk.say("25 pieces at twelve rupees each")
    desk.say("Saturday")
    desk.say("కుట్టుపని")
    saved = desk.say("yes")
    assert saved["batch"]["contractor_name"] == "రవి"
    assert saved["batch"]["contractor_name_en"] == "Ravi"
    assert saved["summary"]["terms"]["description"] == "కుట్టుపని"
    assert saved["summary"]["description_en"] == "Stitching"
    draft = desk.action("handover")
    for lang in ("te", "hi", "en"):
        state = desk.post("language", json={"revision": desk.state["revision"], "lang": lang})
        assert state["lang"] == lang
        for key in ("batch", "batches", "contractors", "summary"):
            assert state[key] == saved[key]
        assert state["dialog"] == draft["dialog"]
    desk.client = TestClient(create_app())
    assert ok(desk.client.get("/api/settlement/state", headers=desk.auth))["lang"] == "en"
    assert desk.say("twenty five pieces")["dialog"]["proposal_id"]
    assert desk.say("yes")["summary"]["handover"] == 25
    assert desk.say("Ravi accepted only 20 pieces")["dialog"]["ask"] == "pending"
    desk.say("five pending")
    accepted = desk.say("yes")
    assert accepted["dialog"]["role"] == "register"
    receipt = desk.action("payment")
    assert receipt["dialog"]["role"] == "worker" and receipt["dialog"]["ask"] == "payment"
    assert desk.say("100")["summary"]["received_paise"] is None
    paid = desk.say("yes")
    assert "₹100" in paid["reply"]["en"] and "₹140" in paid["reply"]["en"]
    assert paid["summary"]["payment_summary"]["balance"] == 14000
    assert numbers_in("ఇరవై ఐదు pieces at बारह rupees each", lang="en") == [(25, 0, 2), (12, 4, 5)]


@pytest.mark.skipif(find_spec("vosk") is None or not shutil.which("ffmpeg"), reason="requires offline speech engines")
def test_english_audio_uses_vosk_and_indian_english_piper(monkeypatch, tmp_path):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    assert stt.is_available("en") and tts.active_engine("en") == "piper"
    assert piper_voice_path("en").name == "en_IN-spicor.onnx"
    desk = Desk(TestClient(create_app()), "en")
    assert desk.action("new_work")["dialog"]["ask"] == "contractor_name"
    proposal = desk.say("Ravi", real=True)
    assert proposal["heard"] == "ravi" and proposal["dialog"]["confirming_contractor"]
    assert desk.say("yes", real=True)["dialog"]["ask"] == "quantity"
    draft = desk.say("twenty five pieces at twelve rupees each", real=True)
    assert draft["new_job_draft"]["quantity"] == 25 and draft["new_job_draft"]["rate_paise"] == 1200, draft["heard"]
    response = desk.client.get("/api/settlement/audio", headers=desk.auth, params={"revision": draft["revision"]})
    assert response.status_code == 200 and response.content.startswith(b"RIFF")


def test_english_financial_speech_formats_amounts():
    assert tts._english_speech_text("25 pieces. ₹300. ₹1.05 received.") == (
        "twenty five pieces. three hundred rupees. one rupee and five paise received."
    )
    assert request("ravi me another fifty rupees") == ("payment", "ravi", "fifty rupees")


@pytest.mark.parametrize("lang,receipt,yes", [
    ("te", "నాకు వంద రూపాయలు అందాయి", "అవును"),
    ("hi", "मुझे सौ रुपये मिले", "हाँ जी"),
    ("en", "I received 100 rupees", "yes"),
])
def test_payment_accumulates_and_worker_overpayment_is_visible_without_acceptance(monkeypatch, tmp_path, lang, receipt, yes):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    desk = Desk(TestClient(create_app()), lang)
    job = {"te": "25 పీసులు 12 రూపాయలు శనివారం కుట్టుపని", "hi": "25 पीस 12 रुपये शनिवार सिलाई",
           "en": "25 pieces at 12 rupees each Saturday embroidery"}[lang]
    desk.propose_job(job)
    desk.say(yes)
    desk.action("handover")
    desk.say("25")
    desk.say(yes)
    desk.action("register")
    proposal = desk.say(receipt)
    assert proposal["dialog"]["proposal_id"] and proposal["summary"]["received_paise"] is None
    assert "card 1" in proposal["reply"]["en"]
    body = {"revision": proposal["revision"], "proposal_id": proposal["dialog"]["proposal_id"], "answer": "yes"}
    for _ in range(2):
        paid = desk.post("confirm", json=body)
        assert paid["summary"]["payment_summary"]["completed_balance"] == 20000
    for amount, balance, excess in ((50, 15000, 0), (150, 0, 0), (20, 0, 2000)):
        desk.action("payment")
        assert desk.say("0")["dialog"]["proposal_id"] is None
        desk.say(str(amount))
        paid = desk.say(yes)
        totals = paid["summary"]["payment_summary"]
        assert (totals["completed_balance"], totals["worker_excess"], totals["balance"]) == (balance, excess, None)
    assert paid["summary"]["received_paise"] == 32000
    assert [e["data"]["payment_paise"] for e in paid["summary"]["events"] if e["kind"] == "payment"] == [10000, 5000, 15000, 2000]
