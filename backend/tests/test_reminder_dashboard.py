from datetime import date
from importlib.util import find_spec
import shutil

import pytest

from app.ledger.store import connection, transaction
from app.settlement import service
from test_settlement import Desk, ok
from test_workflow import assignment, desk, handover


def get(desk, path, **params):
    return desk.client.get(f"/api/settlement/{path}", headers=desk.auth, params=params)


def setup_cards(desk, monkeypatch):
    monkeypatch.setattr(service, "local_today", lambda zone=None: date(2026, 12, 18))
    due_work = assignment(desk, "Anika")
    desk.action("cancel")
    overdue = assignment(desk, "Dev")
    handover(desk, 25, 25)
    for item in ("register", "20", "5", "zero", "yes", "none", "yes", "100", "yes"):
        desk.say(item)
    undated = assignment(desk, "Farah")
    handover(desk, 25, 25)
    desk.action("cancel")
    with connection() as db, transaction(db):
        db.execute("UPDATE settlement_events SET payload=json_set(payload,'$.due',?) WHERE kind='job' AND batch_id IN (?,?,?)",
                   ("2026-12-19", due_work, overdue, undated))
        db.execute("UPDATE settlement_batches SET payment_due=? WHERE id=?", ("2026-12-17", overdue))
    return due_work, overdue, undated


def test_work_and_payment_dates_stay_separate(desk, monkeypatch):
    due_work, overdue, undated = setup_cards(desk, monkeypatch)
    data = ok(get(desk, "reminder-dashboard"))
    assert [(card["id"], card["work_due"], card["remaining_pieces"]) for card in data["work"]] == [(due_work, "2026-12-19", 25)]
    assert [(card["id"], card["basis"], card["status"], card["balance"]) for card in data["payments"]] == [
        (overdue, "accepted", "overdue", 14000), (undated, "worker", "undated", 30000),
    ]
    assert "Anika" in desk.say("What work is due tomorrow?")["reply"]["en"]
    assert "Farah" in desk.say("Who needs to pay me?")["reply"]["en"]
    reply = desk.say("Which payments are overdue?")["reply"]["en"]
    assert "Dev" in reply and "Farah" not in reply and "Anika" not in reply


def test_reminder_preview_uses_latest_saved_amount_and_is_private(desk, monkeypatch):
    due_work, overdue, undated = setup_cards(desk, monkeypatch)
    previous = desk.state["revision"]
    message = ok(get(desk, "payment-reminder-message", batch=overdue))["text"]
    assert "Hello Dev" in message and "₹140" in message and "2026-12-17" in message
    assert "2026-12-19" not in message
    assert ok(get(desk, "state"))["revision"] == previous
    assert get(desk, "payment-reminder-message", batch=due_work).status_code == 409
    unnamed = ok(get(desk, "payment-reminder-message", batch=undated))["text"]
    assert "Could you confirm the accepted work" in unnamed and "2026-12-19" not in unnamed
    another = Desk(desk.client, "en")
    assert get(another, "payment-reminder-message", batch=overdue).status_code == 404
    desk.action("select", overdue)
    desk.action("payment")
    desk.say("140")
    desk.say("yes")
    assert get(desk, "payment-reminder-message", batch=overdue).status_code == 409


@pytest.mark.parametrize("lang,query", [
    ("hi", "कल कौन सा काम देना है"),
    ("te", "రేపు ఏ పని ఇవ్వాలి"),
])
def test_localized_due_work_questions(desk, monkeypatch, lang, query):
    setup_cards(desk, monkeypatch)
    desk.post("language", json={"lang": lang, "revision": desk.state["revision"]})
    reply = desk.say(query)["reply"]
    assert all("Anika" in reply[language] for language in ("en", "hi", "te"))


@pytest.mark.skipif(find_spec("vosk") is None or not shutil.which("ffmpeg"), reason="requires offline speech engines")
def test_spoken_work_deadline_question(desk, monkeypatch):
    setup_cards(desk, monkeypatch)
    response = desk.say("What work is due tomorrow?", real=True)
    assert "Anika" in response["reply"]["en"], response["heard"]
