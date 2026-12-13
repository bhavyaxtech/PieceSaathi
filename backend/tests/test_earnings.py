from datetime import datetime
from importlib.util import find_spec
import shutil

import pytest

from app.ledger.store import connection, transaction
from app.settlement import service
from test_settlement import ok
from test_voice_search import save_work
from test_workflow import assignment, desk, handover


def totals(desk, period):
    return ok(desk.client.get("/api/settlement/earnings", headers=desk.auth, params={"period": period}))


def test_dashboard_uses_event_dates_and_current_accepted_balances(desk, monkeypatch):
    monkeypatch.setattr(service, "_local_now", lambda zone=None: datetime.fromisoformat("2026-12-10T18:00:00+05:30"))
    main = assignment(desk, "Maya")
    handover(desk, 25, 25)
    for answer in ("register", "20", "5", "zero", "yes", "30", "Thread", "yes", "yes", "100", "yes"):
        desk.say(answer)
    desk.action("payment")
    desk.say("50")
    desk.say("yes")
    desk.say("50 not 60 rupees received")
    desk.say("yes")
    last_month = save_work(desk, "Noor", 100)
    earlier = save_work(desk, "Maya", 50)
    assigned_only = assignment(desk, "Ravi")
    desk.action("cancel")
    with connection() as db, transaction(db):
        for card, stamp in ((main, "2026-12-09T18:35:00+00:00"), (last_month, "2026-11-30T04:00:00+00:00"),
                            (earlier, "2026-12-03T04:00:00+00:00"), (assigned_only, "2026-12-07T04:00:00+00:00")):
            db.execute("UPDATE settlement_events SET created_at=? WHERE batch_id=?", (stamp, card))
        db.execute("UPDATE settlement_events SET created_at=? WHERE batch_id=? AND kind IN ('assessment','deduction')",
                   ("2026-12-09T05:00:00+00:00", main))
        payments = db.execute("SELECT id,replaces FROM settlement_events WHERE batch_id=? AND kind='payment' ORDER BY seq",
                              (main,)).fetchall()
        assert len(payments) == 3 and payments[2]["replaces"] == payments[1]["id"]
        for row, stamp in zip(payments, ("2026-12-04T04:00:00+00:00", "2026-12-10T07:00:00+00:00", "2026-12-10T08:00:00+00:00")):
            db.execute("UPDATE settlement_events SET created_at=? WHERE id=?", (stamp, row["id"]))

    assert totals(desk, "today") == {"period": "today", "completed": 30000, "accepted": 0, "received": 6000,
                                     "outstanding": None, "pending": 0, "active_contractors": 1}
    assert totals(desk, "week") == {"period": "week", "completed": 30000, "accepted": 24000, "received": 6000,
                                    "outstanding": 5000, "pending": 6000, "active_contractors": 2}
    assert totals(desk, "month") == {"period": "month", "completed": 60000, "accepted": 24000, "received": 21000,
                                     "outstanding": 5000, "pending": 6000, "active_contractors": 2}
    assert totals(desk, "all") == {"period": "all", "completed": 90000, "accepted": 24000, "received": 31000,
                                   "outstanding": 5000, "pending": 6000, "active_contractors": 3}


@pytest.mark.parametrize("lang,command,period", [
    ("en", "Read my earnings summary this month", "month"),
    ("hi", "इस हफ्ते की कमाई का सारांश सुनाइए", "week"),
    ("te", "ఈరోజు సంపాదన సారాంశం చెప్పండి", "today"),
])
def test_voice_dashboard_matches_screen_and_preserves_current_card(desk, lang, command, period):
    card = save_work(desk, "Maya", 100)
    desk.post("language", json={"lang": lang, "revision": desk.state["revision"]})
    before = desk.state["summary"]
    spoken = desk.say(command)
    assert spoken["batch"]["id"] == card and spoken["summary"] == before
    assert spoken["reply"]["earnings"] == totals(desk, period)
    assert "₹300" in spoken["reply"]["en"]
    assert desk.action("earnings", period)["reply"] == spoken["reply"]


@pytest.mark.skipif(find_spec("vosk") is None or not shutil.which("ffmpeg"), reason="requires offline speech engines")
def test_earnings_summary_offline_audio_and_readback(desk):
    save_work(desk, "Maya")
    result = desk.say("Show my earnings dashboard", real=True)
    assert result["reply"]["earnings"] == totals(desk, "all"), result.get("heard")
    response = desk.client.get("/api/settlement/audio", headers=desk.auth, params={"revision": result["revision"]})
    assert response.is_success and response.content.startswith(b"RIFF")
