import hashlib
import json
import secrets
import sqlite3
from collections import defaultdict
from uuid import uuid4

from ..ledger.store import connection, timestamp, transaction
from .domain import Change, reconcile
from .contractors import display, english_text, name_key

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
    """CREATE TABLE IF NOT EXISTS settlement_contractors (
        id TEXT PRIMARY KEY, session_id TEXT NOT NULL REFERENCES settlement_sessions(id),
        name TEXT NOT NULL, name_key TEXT NOT NULL, identifier TEXT NOT NULL DEFAULT '',
        identifier_key TEXT NOT NULL DEFAULT '', UNIQUE(session_id, name_key, identifier_key)
    )""",
)


def digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def initialize(db: sqlite3.Connection) -> None:
    for statement in SCHEMA:
        db.execute(statement)
    if not any(column["name"] == "display_lang" for column in db.execute("PRAGMA table_info(settlement_sessions)")):
        db.execute("ALTER TABLE settlement_sessions ADD COLUMN display_lang TEXT CHECK (display_lang IN ('hi','te','en'))")
    columns = {column["name"] for column in db.execute("PRAGMA table_info(settlement_batches)")}
    for column in ("contractor_name", "payment_due"):
        if column not in columns:
            db.execute(f"ALTER TABLE settlement_batches ADD COLUMN {column} TEXT")
    if "workflow_reviewed" not in columns:
        db.execute("ALTER TABLE settlement_batches ADD COLUMN workflow_reviewed INTEGER NOT NULL DEFAULT 0")
    if "contractor_id" not in columns:
        db.execute("ALTER TABLE settlement_batches ADD COLUMN contractor_id TEXT REFERENCES settlement_contractors(id)")
        for batch in db.execute("SELECT id,session_id,contractor_name FROM settlement_batches WHERE contractor_name IS NOT NULL").fetchall():
            if name := batch["contractor_name"].strip():
                contractor = save_contractor(db, batch["session_id"], name)
                db.execute("UPDATE settlement_batches SET contractor_id=? WHERE id=?", (contractor["id"], batch["id"]))
    db.execute("CREATE INDEX IF NOT EXISTS settlement_batches_contractor ON settlement_batches(session_id, contractor_id)")


def save_contractor(db, session_id, name, identifier=""):
    keys = (session_id, name_key(name), name_key(identifier))
    db.execute("""INSERT INTO settlement_contractors (id,session_id,name,name_key,identifier,identifier_key)
                  VALUES (?,?,?,?,?,?) ON CONFLICT(session_id,name_key,identifier_key) DO NOTHING""",
               (uuid4().hex, session_id, name, keys[1], identifier, keys[2]))
    return dict(db.execute("""SELECT id,name,identifier FROM settlement_contractors
                              WHERE session_id=? AND name_key=? AND identifier_key=?""", keys).fetchone())


def session_events(db, session_id):
    events = defaultdict(list)
    for event in db.execute("""SELECT e.* FROM settlement_events e JOIN settlement_batches b ON b.id=e.batch_id
                               WHERE b.session_id=? ORDER BY e.batch_id,e.seq""", (session_id,)):
        events[event["batch_id"]].append({"id": event["id"], "kind": event["kind"], "role": event["role"],
                                         "replaces": event["replaces"], "created_at": event["created_at"],
                                         "data": json.loads(event["payload"])})
    return events


def contractor_totals(db, session_id, batches):
    profiles = [dict(row) for row in db.execute(
        "SELECT id,name,identifier FROM settlement_contractors WHERE session_id=? ORDER BY name_key,identifier_key", (session_id,)
    )]
    events = session_events(db, session_id)
    groups = defaultdict(list)
    outstanding = 0
    for batch in batches:
        totals = reconcile(events[batch["id"]])["payment_summary"]
        outstanding += totals["completed_balance"] or 0
        if batch["contractor_id"]:
            groups[batch["contractor_id"]].append(totals)
    for profile in profiles:
        summaries = groups[profile["id"]]
        profile.update(display_name=display(profile), display_name_en=english_text(display(profile)), job_count=len(summaries),
                       completed=sum(item["completed"] or 0 for item in summaries),
                       received=sum(item["received"] for item in summaries),
                       outstanding=sum(item["completed_balance"] or 0 for item in summaries),
                       accepted_outstanding=sum(item["balance"] or 0 for item in summaries),
                       assessed=sum(item["balance"] is not None for item in summaries),
                       incomplete=sum(item["completed_balance"] is None for item in summaries))
    return profiles, outstanding


def create(lang: str) -> str:
    token = secrets.token_urlsafe(32)
    with connection() as db:
        db.execute("PRAGMA foreign_keys=ON")
        with transaction(db):
            initialize(db)
            db.execute("INSERT INTO settlement_sessions (id,token_hash,lang,display_lang,created_at) VALUES (?,?,?,?,?)",
                       (uuid4().hex, digest(token), "hi" if lang == "en" else lang, lang, timestamp()))
    return token


def session(db: sqlite3.Connection, token: str) -> dict | None:
    row = db.execute("SELECT * FROM settlement_sessions WHERE token_hash=?", (digest(token),)).fetchone()
    return {**dict(row), "lang": row["display_lang"] or row["lang"]} if row else None


def view(db: sqlite3.Connection, row: dict, batch_id: str | None = None, *, include_contractors=True) -> dict:
    batches = [dict(batch) for batch in db.execute(
        """SELECT b.id,b.number,b.created_at,b.contractor_id,
                  CASE WHEN c.identifier <> '' THEN c.name || ' (' || c.identifier || ')'
                       ELSE COALESCE(c.name,b.contractor_name) END AS contractor_name,b.payment_due,b.workflow_reviewed
           FROM settlement_batches b LEFT JOIN settlement_contractors c ON c.id=b.contractor_id AND c.session_id=b.session_id
           WHERE b.session_id=? ORDER BY b.number DESC""", (row["id"],)
    )]
    for batch in batches:
        batch["contractor_name_en"] = english_text(batch["contractor_name"])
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
            if description := item["data"].get("description"):
                item["description_en"] = english_text(description)
            events.append(item)
    summary = reconcile(events)
    if description := summary["terms"].get("description"):
        summary["description_en"] = english_text(description)
    profiles, outstanding = contractor_totals(db, row["id"], batches) if include_contractors else ([], 0)
    return {"batch": active, "batches": batches, "contractors": profiles, "outstanding_total": outstanding,
            "revision": row["revision"], "lang": row["lang"],
            "dialog": draft, "reply": json.loads(row["reply_json"]) if row["reply_json"] else None,
            "summary": summary}


def set_state(db, row, draft, reply, active_batch):
    db.execute("""UPDATE settlement_sessions SET dialog_json=?, reply_json=?, active_batch=?,
               revision=revision+1 WHERE id=?""", (json.dumps(draft), json.dumps(reply), active_batch, row["id"]))


def set_language(db, row, lang):
    db.execute("""UPDATE settlement_sessions SET display_lang=?,
                  lang=CASE WHEN ?='en' THEN lang ELSE ? END, revision=revision+1 WHERE id=?""",
               (lang, lang, lang, row["id"]))


def create_batch(db, session_id, *, contractor_name=None, contractor_id=None):
    batch_id = uuid4().hex
    number = db.execute("SELECT COALESCE(MAX(number),0)+1 FROM settlement_batches WHERE session_id=?", (session_id,)).fetchone()[0]
    db.execute("INSERT INTO settlement_batches (id,session_id,number,created_at,contractor_name,contractor_id) VALUES (?,?,?,?,?,?)",
               (batch_id, session_id, number, timestamp(), contractor_name, contractor_id))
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
