from importlib.util import find_spec
import shutil

from fastapi.testclient import TestClient
import pytest

from app.main import create_app
from app.voice import stt, tts
from test_settlement import Desk, ok


@pytest.fixture
def desk(monkeypatch, tmp_path):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    return Desk(TestClient(create_app()), "en")


def ask(desk, field):
    assert desk.state["dialog"]["ask"] == field, desk.state["reply"]["en"]


def confirm(desk):
    state = desk.state
    assert state["dialog"]["proposal_id"], state["reply"]["en"]
    return desk.post("confirm", json={"revision": state["revision"],
                                     "proposal_id": state["dialog"]["proposal_id"], "answer": "yes"})


def assignment(desk, name):
    desk.action("workflow_new")
    ask(desk, "contractor_name")
    desk.say(name)
    confirm(desk)
    ask(desk, "quantity")
    desk.say("25 pieces at 12 rupees each")
    desk.say("Saturday")
    desk.say("stitching")
    state = confirm(desk)
    ask(desk, "completed")
    assert state["summary"]["completed"] is None
    assert state["workflow"]["status"] == "assigned"
    return state["batch"]["id"]


def handover(desk, completed, delivered):
    desk.say(str(completed))
    ask(desk, "delivered")
    desk.say(str(delivered))
    confirm(desk)


def test_raj_complete_workflow_and_statement(desk):
    card = assignment(desk, "Raj")
    handover(desk, 25, 25)
    ask(desk, "source")
    desk.say("register")
    desk.say("twenty accepted")
    desk.say("five pending")
    desk.say("zero")
    confirm(desk)
    ask(desk, "deduction")
    desk.say("none")
    confirm(desk)
    ask(desk, "payment")
    desk.say("I received one hundred rupees")
    assert desk.state["summary"]["received_paise"] is None
    result = confirm(desk)
    assert result["workflow"]["current"] == "summary"
    assert result["workflow"]["status"] == "awaiting_acceptance"
    totals = result["summary"]["payment_summary"]
    assert (totals["balance"], totals["completed_balance"], totals["pending"]) == (14000, 20000, 6000)
    assert "140 rupees is outstanding for accepted work" in result["reply"]["en"]
    assert "200 rupees still outstanding" in result["reply"]["en"]
    desk.say("statement")
    assert desk.state["workflow"]["current"] == "slip"
    assert desk.state["workflow"]["done"] == ["contractor", "job", "handover", "assessment", "deduction", "payment", "summary", "slip"]
    slip = ok(desk.client.get("/api/settlement/slip", params={"batch": card}, headers=desk.auth))
    assert slip["summary"]["payment_summary"] == totals
    desk.say("another payment")
    desk.say("Meera paid me 50 rupees")
    assert desk.state["dialog"]["proposal_id"] is None
    assert "couldn’t match" in desk.state["reply"]["en"]
    desk.say("Raj paid me another 50 rupees")
    assert "Raj, job card 1" in desk.state["reply"]["en"]
    confirm(desk)
    assert desk.state["workflow"]["current"] == "summary"
    assert desk.state["summary"]["payment_summary"]["balance"] == 9000
    assert [e["data"]["payment_paise"] for e in desk.state["summary"]["events"] if e["kind"] == "payment"] == [10000, 5000]


def test_pause_refresh_language_and_unknown_acceptance(desk):
    card = assignment(desk, "Raj")
    desk.say("continue later")
    assert desk.state["workflow"]["paused"] is True
    desk.client = TestClient(create_app())
    refreshed = ok(desk.client.get("/api/settlement/state", headers=desk.auth))
    assert refreshed["batch"]["id"] == card and refreshed["workflow"]["paused"]
    desk.action("workflow_next")
    ask(desk, "completed")
    desk.say("15")
    desk.say("16")
    ask(desk, "delivered")
    desk.say("10")
    confirm(desk)
    desk.say("unknown")
    confirm(desk)
    desk.say("none")
    confirm(desk)
    desk.say("zero")
    result = confirm(desk)
    assert result["summary"]["completed"] == 15
    assert result["summary"]["handover"] == 10
    assert result["summary"]["payment_summary"]["completed"] == 18000
    assert result["summary"]["payment_summary"]["balance"] is None
    assert result["example"] == "why is there a difference in my balance"
    assert not any(event["kind"] == "payment" for event in result["summary"]["events"])
    for lang in ("hi", "te", "en"):
        desk.post("language", json={"revision": desk.state["revision"], "lang": lang})
        assert desk.state["batch"]["id"] == card
        assert desk.state["summary"] == result["summary"]
    other = assignment(desk, "Meera")
    assert other != card
    desk.action("workflow_pause")
    desk.action("workflow_open", card)
    assert desk.state["batch"]["contractor_name"] == "Raj"
    ask(desk, "accepted")
    assert desk.state["outstanding_total"] == 18000


@pytest.mark.parametrize("lang,source,none,review", [
    ("en", "contractor", "none", "no"),
    ("hi", "ठेकेदार", "नहीं", "नहीं"),
    ("te", "కాంట్రాక్టర్", "లేదు", "కాదు"),
])
def test_localised_follow_up_and_disputed_deduction(desk, lang, source, none, review):
    assignment(desk, "Raj")
    desk.post("language", json={"revision": desk.state["revision"], "lang": lang})
    handover(desk, 25, 25)
    desk.say(source)
    desk.say("25")
    desk.say(none)
    desk.say("0")
    confirm(desk)
    desk.say("20")
    desk.say("Thread")
    desk.say(review)
    state = confirm(desk)
    assert state["summary"]["deduction_status"] == "disputed"
    assert state["summary"]["payment_summary"]["disputed_deduction"] == 2000
    assert state["summary"]["payment_summary"]["balance"] == 30000
    ask(desk, "payment")


def test_audio_handover_retry_and_correction(desk, monkeypatch):
    assignment(desk, "Raj")
    monkeypatch.setattr(stt, "transcribe", lambda *args, **kwargs: "")
    data = {"revision": (None, str(desk.state["revision"])), "guided": (None, "1"),
            "audio": ("speech.wav", b"unrecognised", "audio/wav")}
    result = desk.post("turn", files=data)
    assert result["dialog"]["ask"] == "completed"
    assert result["summary"]["completed"] is None
    monkeypatch.setattr(stt, "transcribe", lambda *args, **kwargs: "twenty")
    data["revision"] = (None, str(result["revision"]))
    assert desk.post("turn", files=data)["dialog"]["ask"] == "delivered"
    desk.say("10")
    desk.say("10 not 12 delivered")
    confirm(desk)
    state = confirm(desk)
    assert state["summary"]["completed"] == 20 and state["summary"]["handover"] == 12


@pytest.mark.skipif(find_spec("vosk") is None or not shutil.which("ffmpeg"), reason="requires offline speech engines")
def test_guided_audio_routes_real_english_offline_speech(desk):
    assignment(desk, "Raj")
    ask(desk, "completed")
    text = "twenty five pieces"
    clip = tts.render_private(text, lang="en", example=True)
    assert clip.startswith(b"RIFF")
    state = desk.post("turn", files={"revision": (None, str(desk.state["revision"])),
                                    "guided": (None, "1"), "audio": ("speech.wav", clip, "audio/wav")})
    assert state["dialog"]["ask"] == "delivered", state

def test_voice_starts_lifecycle_without_enabling_automatic_listening(desk):
    result = desk.post("turn", files={"revision": (None, str(desk.state["revision"])),
                                     "lifecycle": (None, "1"), "text": (None, "new work")})
    assert result["workflow"]["active"]
    assert result["workflow"]["current"] == "contractor"
    assert result["dialog"]["ask"] == "contractor_name"

@pytest.mark.parametrize("lang", ["en", "hi", "te"])
@pytest.mark.skipif(find_spec("vosk") is None or not shutil.which("ffmpeg"), reason="requires bundled speech engines")
def test_spoken_examples_follow_and_confirm_the_guided_workflow(monkeypatch, tmp_path, lang):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    desk = Desk(TestClient(create_app()), lang)
    desk.action("workflow_new")
    seen = []
    for field in (
        "contractor_name", "confirm", "quantity", "rate", "due", "description", "confirm",
        "completed", "delivered", "confirm", "source", "accepted", "pending", "disputed",
        "confirm", "deduction", "reason", "review", "confirm", "payment", "confirm",
    ):
        state = desk.state
        assert ("confirm" if state["dialog"]["proposal_id"] else state["dialog"]["ask"]) == field, (lang, field, state)
        assert state["example"], (lang, field)
        seen.append(state["example"])
        revision = state["revision"]
        if field == "contractor_name":
            clip = desk.client.get("/api/settlement/example-audio", headers=desk.auth, params={"revision": revision})
            assert clip.is_success and clip.content.startswith(b"RIFF")
        response = desk.post("turn", files={"revision": (None, str(revision)), "sample": (None, "1"),
                                           "lifecycle": (None, "1")})
        assert response.get("heard"), (lang, field, state["example"], response)
    assert len(set(seen)) >= 10
    assert desk.state["workflow"]["current"] == "summary"
    assert [event["kind"] for event in desk.state["summary"]["events"]] == ["job", "handover", "assessment", "deduction", "payment"]
    assert all(event["input_method"] == "sample" for event in desk.state["summary"]["events"])
