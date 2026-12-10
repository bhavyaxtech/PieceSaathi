import hashlib
import json
import secrets
import sqlite3
from uuid import uuid4

from ..ledger.store import connection, timestamp, transaction
from .domain import Change, reconcile

SCHEMA = (
    """CREATE TABLE IF NOT EXISTS settlement_sessions (
        id TEXT PRIMARY KEY, token_hash TEXT NOT NULL UNIQUE, lang TEXT NOT NULL CHECK (lang IN ('hi','te')),
        active_batch TEXT, revision INTEGER NOT NULL DEFAULT 0, dialog_json TEXT NOT NULL DEFAULT '{}',
        reply_json TEXT, created_at TEXT NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS settlement_batches (
        id TEXT PRIMARY KEY, session_id TEXT NOT NULL REFERENCES settlement_sessions(id),
        number INTEGER NOT NULL, created_at TEXT NOT NULL, UNIQUE(session_id, number)
    )""",
    """CREATE TABLE IF NOT EXISTS settlement_commits (
        proposal_id TEXT PRIMARY KEY, session_id TEXT NOT NULL REFERENCES settlement_sessions(id),
        reply_json TEXT NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS settlement_events (
        id TEXT PRIMARY KEY, batch_id TEXT NOT NULL REFERENCES settlement_batches(id), seq INTEGER NOT NULL,
        kind TEXT NOT NULL, role TEXT NOT NULL CHECK (role IN ('worker','contractor','register')),
        input_method TEXT NOT NULL, payload TEXT NOT NULL, replaces TEXT REFERENCES settlement_events(id),
        proposal_id TEXT NOT NULL REFERENCES settlement_commits(proposal_id), created_at TEXT NOT NULL,
        UNIQUE(batch_id, seq), UNIQUE(replaces)
    )""",
)


def digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def initialize(db: sqlite3.Connection) -> None:
    for statement in SCHEMA:
        db.execute(statement)
    columns = {column["name"] for column in db.execute("PRAGMA table_info(settlement_batches)")}
    for column in ("contractor_name", "payment_due"):
        if column not in columns:
            db.execute(f"ALTER TABLE settlement_batches ADD COLUMN {column} TEXT")


def create(lang: str) -> str:
    token = secrets.token_urlsafe(32)
    with connection() as db:
        db.execute("PRAGMA foreign_keys=ON")
        with transaction(db):
            initialize(db)
            db.execute("INSERT INTO settlement_sessions (id,token_hash,lang,created_at) VALUES (?,?,?,?)",
                       (uuid4().hex, digest(token), lang, timestamp()))
    return token


def session(db: sqlite3.Connection, token: str) -> sqlite3.Row | None:
    return db.execute("SELECT * FROM settlement_sessions WHERE token_hash=?", (digest(token),)).fetchone()


def view(db: sqlite3.Connection, row: sqlite3.Row, batch_id: str | None = None) -> dict:
    batches = [dict(batch) for batch in db.execute(
        "SELECT id,number,created_at,contractor_name,payment_due FROM settlement_batches WHERE session_id=? ORDER BY number DESC", (row["id"],)
    )]
    draft = json.loads(row["dialog_json"])
    # Keep the saved selection as the cancel target while a new draft has its own empty ledger.
    selected = batch_id
    if selected is None and not (draft.get("mode") == "job" and draft.get("new_batch")):
        selected = row["active_batch"]
    active = next((batch for batch in batches if batch["id"] == selected), None)
    events = []
    if active:
        for event in db.execute("""SELECT id,kind,role,input_method,payload,replaces,created_at
                                   FROM settlement_events WHERE batch_id=? ORDER BY seq""", (active["id"],)):
            item = dict(event)
            item["data"] = json.loads(item.pop("payload"))
            events.append(item)
    return {"batch": active, "batches": batches, "revision": row["revision"], "lang": row["lang"],
            "dialog": draft, "reply": json.loads(row["reply_json"]) if row["reply_json"] else None,
            "summary": reconcile(events)}


def set_state(db, row, draft, reply, active_batch):
    db.execute("""UPDATE settlement_sessions SET dialog_json=?, reply_json=?, active_batch=?,
               revision=revision+1 WHERE id=?""", (json.dumps(draft), json.dumps(reply), active_batch, row["id"]))


def set_language(db, row, lang):
    db.execute("UPDATE settlement_sessions SET lang=?, revision=revision+1 WHERE id=?", (lang, row["id"]))


def create_batch(db, session_id):
    batch_id = uuid4().hex
    number = db.execute("SELECT COALESCE(MAX(number),0)+1 FROM settlement_batches WHERE session_id=?", (session_id,)).fetchone()[0]
    db.execute("INSERT INTO settlement_batches (id,session_id,number,created_at) VALUES (?,?,?,?)",
               (batch_id, session_id, number, timestamp()))
    return batch_id, number


def commit(db, row, draft, reply, batch_id, changes: list[Change]) -> None:
    proposal = draft["proposal_id"]
    db.execute("INSERT INTO settlement_commits VALUES (?,?,?)", (proposal, row["id"], json.dumps(reply)))
    for change in changes:
        db.execute("""INSERT INTO settlement_events
                   (id,batch_id,seq,kind,role,input_method,payload,replaces,proposal_id,created_at)
                   VALUES (?, ?, (SELECT COALESCE(MAX(seq),0)+1 FROM settlement_events WHERE batch_id=?),
                           ?, ?, ?, ?, ?, ?, ?)""",
                   (uuid4().hex, batch_id, batch_id, change.kind, change.role, draft["input_method"],
                    json.dumps(change.data, ensure_ascii=False), change.replaces, proposal, timestamp()))
