import sqlite3
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import UUID

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.voice import tts


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.setenv("VOSK_MODEL_DIR", str(tmp_path / "absent"))
    monkeypatch.setenv("PIPER_VOICE", str(tmp_path / "absent.onnx"))
    monkeypatch.setattr(tts.shutil, "which", lambda _: None)
    with TestClient(create_app()) as client:
        yield client


def say(client, session, text):
    response = client.post("/api/turn", files={"session": (None, session), "text": (None, text)})
    assert response.status_code == 200, response.text
    turn = response.json()
    assert turn["heard"]["transcript"] == text and turn["heard"]["source"] == "text"
    assert turn["reply"]["audio_url"] is None
    return turn


def confirm(client, session, proposal_id, answer="yes"):
    response = client.post("/api/confirm", json={"session": session, "proposal_id": proposal_id, "answer": answer})
    assert response.status_code == 200, response.text
    return response.json()


def get_state(client, session):
    return client.get("/api/state", params={"session": session}).json()


def reset(client, session):
    state = client.post("/api/reset", json={"session": session}).json()
    assert state["balance_paise"] == 15000 and state["rows"] == state["contractor"]["rows"]
    assert [row["id"] for row in state["rows"]] == ["seed-1", "seed-2", "seed-3"]
    assert state["mission"]["current"] == 1 and not any(step["done"] for step in state["mission"]["steps"])
    assert state["dialog"]["state"] == "IDLE" and state["gap"] == {"total_paise": 0, "lines": []}
    return state


def run_judge_path(client, session):
    baseline = reset(client, session)
    turn = say(client, session, "पच्चीस पीस दिए")
    assert turn["state"]["dialog"]["state"] == "ASK_RATE"
    turn = say(client, session, "बारह रुपये")
    assert turn["heard"]["grammar_state"] == "ASK_RATE" and turn["state"]["dialog"]["state"] == "CONFIRM"
    assert turn["reply"]["text_hi"] == "शनिवार, पच्चीस पीस, बारह रुपये हर पीस। कुल तीन सौ रुपये। जोड़ दूँ?"
    assert turn["state"]["balance_paise"] == 15000 and turn["committed_event_id"] is None
    turn = say(client, session, "हाँ")
    state = turn["state"]
    bundle_id = turn["committed_event_id"]
    assert state["balance_paise"] == 45000 and state["mission"]["current"] == 2
    assert state["rows"][-1]["id"] == bundle_id and state["rows"][-1]["only_mine"]
    assert state["rows"][-1]["source"] == "text"
    assert turn["reply"]["text_hi"] == "जोड़ दिया। अब बाकी: चार सौ पचास रुपये।"
    turn = say(client, session, "कितना बाकी है")
    assert turn["reply"]["text_en"] == "Work ₹780. Received ₹300. Deductions ₹30. Balance ₹450."
    assert turn["state"]["mission"]["current"] == 3
    state = client.post("/api/mission/compare-opened", json={"session": session}).json()
    assert state["mission"]["current"] == 4 and state["gap"]["total_paise"] == 30000
    missing, = state["gap"]["lines"]
    assert (missing["kind"], missing["row_id"], missing["amount_paise"]) == ("missing", bundle_id, 30000)

    turn = say(client, session, "गुरुवार की कटौती गलत है")
    assert turn["state"]["dialog"]["state"] == "ASK_NEW_AMOUNT"
    turn = say(client, session, "बीस रुपये")
    dialog = turn["state"]["dialog"]
    proposal_id = dialog["pending"]["proposal_id"]
    assert UUID(hex=proposal_id).version == 4 and dialog["state"] == "CONFIRM"
    assert turn["state"]["balance_paise"] == 45000
    turn = confirm(client, session, proposal_id)
    state = turn["state"]
    assert turn["reply"]["text_hi"] == "बदल दिया। अब बाकी: चार सौ साठ रुपये।"
    assert turn["committed_event_id"] and not turn["already_committed"]
    assert state["mission"]["current"] == 5 and state["mission"]["steps"] == [
        {"id": name, "done": True} for name in ("record_saturday", "ask_balance", "find_difference", "fix_mistake")]
    assert state["balance_paise"] == 46000 and state["contractor"] == baseline["contractor"]
    assert state["rows"][2]["amended"] == {"old_paise": 3000, "new_paise": 2000}
    assert state["gap"]["total_paise"] == 31000
    assert {(line["kind"], line["row_id"], line["amount_paise"]) for line in state["gap"]["lines"]} == {
        ("missing", bundle_id, 30000), ("amended", "seed-3", 1000)}
    second = confirm(client, session, proposal_id)
    assert second["already_committed"] is True and second["state"] == state
    slip = client.get("/api/parchi", params={"session": session}).json()
    assert slip["amendments"] == [{"row_id": "seed-3", "day_hi": "गुरुवार", "old_paise": 3000, "new_paise": 2000}]
    assert slip["rows"] == state["rows"] and slip["gap"] == state["gap"]
    assert (slip["my_balance_paise"], slip["contractor_balance_paise"]) == (46000, 15000)
    return state, proposal_id


def test_two_independent_judge_runs(client):
    second_seed = get_state(client, "second")
    first, first_id = run_judge_path(client, "first")
    assert get_state(client, "second") == second_seed
    assert not confirm(client, "second", first_id)["already_committed"]
    second, second_id = run_judge_path(client, "second")
    assert first_id != second_id
    assert get_state(client, "first") == first
    reset(client, "first")
    assert get_state(client, "second") == second
    reset(client, "second")


def test_parallel_confirmation_and_restart(client, tmp_path):
    pending = say(client, "one", "बीस मिले")["state"]["dialog"]["pending"]
    with TestClient(create_app()) as reopened:
        assert get_state(reopened, "one")["dialog"]["pending"] == pending
        with ThreadPoolExecutor(max_workers=2) as pool:
            calls = [pool.submit(confirm, reopened, "one", pending["proposal_id"]) for _ in range(2)]
            turns = [call.result() for call in calls]
    assert sorted(turn["already_committed"] for turn in turns) == [False, True]
    assert all(turn["state"]["balance_paise"] == 13000 for turn in turns)
    with sqlite3.connect(tmp_path / "piecesaathi.db") as db:
        assert db.execute("SELECT COUNT(*), source FROM events WHERE confirmation_id = ?",
                          (pending["proposal_id"],)).fetchone() == (1, "button")
        assert db.execute("PRAGMA journal_mode").fetchone() == ("wal",)


def test_concurrent_first_access(client):
    start = Barrier(8)

    def first_access(index):
        start.wait(timeout=10)
        return get_state(client, str(index))["balance_paise"]

    with ThreadPoolExecutor(max_workers=8) as pool:
        assert list(pool.map(first_access, range(8))) == [15000] * 8


def test_stale_button_preserves_pending_and_multiple_amendments(client):
    session = "changes"
    say(client, session, "बाकी")
    flags = client.post("/api/mission/compare-opened", json={"session": session}).json()["mission"]["steps"]
    assert not any(step["done"] for step in flags)
    first = say(client, session, "गुरुवार गलत बीस")["state"]["dialog"]["pending"]
    confirm(client, session, first["proposal_id"])
    second = say(client, session, "गुरुवार गलत दस")["state"]["dialog"]["pending"]
    for old_id, duplicate in [(first["proposal_id"], True), ("missing", False)]:
        stale = confirm(client, session, old_id, "no")
        assert stale["already_committed"] == duplicate and stale["state"]["dialog"]["pending"] == second
    state = confirm(client, session, second["proposal_id"])["state"]
    assert state["rows"][2]["amended"] == {"old_paise": 2000, "new_paise": 1000}
    assert state["gap"]["lines"][0]["amount_paise"] == 2000
    slip = client.get("/api/parchi", params={"session": session}).json()
    assert [(item["old_paise"], item["new_paise"]) for item in slip["amendments"]] == [(3000, 2000), (2000, 1000)]
    draft = say(client, session, "पाँच मिले")["state"]["dialog"]["pending"]
    assert confirm(client, session, draft["proposal_id"], "no")["state"] == state
