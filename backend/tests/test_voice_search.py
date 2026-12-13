from datetime import datetime
from importlib.util import find_spec
import shutil

import pytest

from app.ledger.store import connection, transaction
from app.settlement import service
from test_workflow import assignment, desk, handover


def save_work(desk, name, paid=None):
    card = assignment(desk, name)
    handover(desk, 25, 25)
    desk.action("cancel")
    if paid:
        desk.action("payment")
        desk.say(str(paid))
        desk.say("yes")
    return card


@pytest.mark.parametrize("lang,queries", [
    ("en", ("Show Ravi's work records.", "Who still owes me money?", "How much did I earn this week?",
            "Show my pending payments.", "Show yesterday's work.", "Open my last job card.")),
    ("hi", ("रवि के काम के रिकॉर्ड दिखाओ।", "किससे पैसे बाकी हैं?", "इस हफ्ते मैंने कितना कमाया?",
            "मेरे बकाया भुगतान दिखाइए।", "कल का काम दिखाओ।", "मेरी आखिरी पर्ची खोलो।")),
    ("te", ("రవి దగ్గర నా పని లెక్క చూపించు.", "నాకు ఎవరి దగ్గర డబ్బులు రావాలి?", "ఈ వారం నేను ఎంత సంపాదించాను?",
            "నా పెండింగ్ చెల్లింపులు చూపించు.", "నిన్నటి పని చూపించు.", "నా చివరి పని చూపించు.")),
])
def test_voice_search_uses_saved_records(desk, monkeypatch, lang, queries):
    monkeypatch.setattr(service, "_local_now", lambda zone=None: datetime.fromisoformat("2026-12-10T10:00:00+05:30"))
    ravi = save_work(desk, "Ravi", 50)
    paid = save_work(desk, "Sita", 300)
    old = save_work(desk, "Kiran", 100)
    with connection() as db, transaction(db):
        for card, stamp in ((ravi, "2026-12-08T19:00:00+00:00"), (paid, "2026-12-10T03:00:00+00:00"),
                            (old, "2026-12-06T03:00:00+00:00")):
            db.execute("UPDATE settlement_batches SET created_at=? WHERE id=?", (stamp, card))
            db.execute("UPDATE settlement_events SET created_at=? WHERE batch_id=?", (stamp, card))
    desk.post("language", json={"lang": lang, "revision": desk.state["revision"]})
    contractor, owes, week, pending, yesterday, latest = queries
    result = desk.say(contractor)
    assert result["reply"].get("contractor_scope") == result["batches"][-1]["contractor_id"]
    result = desk.say(owes)["reply"]
    assert result["search_cards"] == [ravi, old]
    assert "Ravi" in result["en"] and "Kiran" in result["en"] and "Sita" not in result["en"]
    result = desk.say(week)["reply"]
    assert set(result["search_cards"]) == {ravi, paid}
    assert "₹600" in result["en"]
    result = desk.say(pending)["reply"]
    assert result["search_balances"] == {ravi: 25000, old: 20000}
    result = desk.say(yesterday)["reply"]
    assert result["search_cards"] == [ravi]
    result = desk.say(latest)
    assert result["batch"]["id"] == old
    assert result["summary"]["payment_summary"]["received"] == 10000


def test_search_asks_which_saved_contractor(desk):
    ravi = save_work(desk, "Ravi")
    desk.action("workflow_new")
    desk.say("Ravi")
    desk.say("new contractor")
    desk.say("Market")
    desk.say("yes")
    desk.say("25 pieces at 12 rupees each")
    desk.say("Saturday")
    desk.say("stitching")
    alternate = desk.say("yes")["batch"]["id"]
    desk.action("cancel")
    response = desk.say("Show Ravi’s work records.")
    assert response["dialog"]["ask"] == "contractor_choice"
    assert len(response["dialog"]["contractor_options"]) == 2
    result = desk.say("Market")
    cards = [card["id"] for card in result["batches"] if card["contractor_id"] == result["reply"]["contractor_scope"]]
    assert cards == [alternate] and cards != [ravi]


def test_empty_search_and_latest_respects_open_draft(desk):
    assert desk.say("Show yesterday's work")["reply"]["search_cards"] == []
    assert desk.say("Open my last job card")["batch"] is None
    assignment(desk, "Maya")
    revision = desk.say("Open my last job card")
    assert revision["dialog"]["ask"] == "completed"
    assert "Finish or pause" in revision["reply"]["en"]


@pytest.mark.parametrize("lang,query", [
    ("en", "Show my pending payments"),
    ("hi", "मेरी आखिरी पर्ची खोलो"),
    ("te", "ఈ వారం నేను ఎంత సంపాదించాను"),
])
@pytest.mark.skipif(find_spec("vosk") is None or not shutil.which("ffmpeg"), reason="requires offline speech engines")
def test_offline_audio_search_routes_to_saved_card(desk, monkeypatch, lang, query):
    monkeypatch.setattr(service, "_local_now", lambda zone=None: datetime.fromisoformat("2026-12-10T10:00:00+05:30"))
    card = save_work(desk, "Maya", 100)
    with connection() as db, transaction(db):
        db.execute("UPDATE settlement_events SET created_at=? WHERE batch_id=?", ("2026-12-09T03:00:00+00:00", card))
    desk.post("language", json={"lang": lang, "revision": desk.state["revision"]})
    desk.lang = lang
    result = desk.say(query, real=True)
    assert result["heard"], result
    if lang == "hi":
        assert result["batch"]["id"] == card
        assert result["reply"]["en"] == "Opened job card 1."
    else:
        assert result["reply"]["search_cards"] == [card]
        assert ("₹200" if lang == "en" else "₹300") in result["reply"]["en"]


def test_search_can_ask_for_a_name_when_audio_omits_it(desk):
    ravi = save_work(desk, "Ravi")
    save_work(desk, "Maya")
    result = desk.say("Show work records")
    assert result["dialog"]["ask"] == "contractor_choice"
    assert len(result["dialog"]["contractor_options"]) == 2
    scope = desk.say("Ravi")["reply"]["contractor_scope"]
    assert [card["id"] for card in desk.state["batches"] if card["contractor_id"] == scope] == [ravi]
