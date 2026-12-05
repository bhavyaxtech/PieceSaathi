from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
import json

from fastapi import HTTPException

from ..ledger.store import connection, timestamp, transaction
from ..voice import stt, tts
from . import dialog, store
from .language import is_piece_count

IST = timezone(timedelta(hours=5, minutes=30))
GUIDED_MODES = {"job", "handover", "assessment"}
EXAMPLES = {
    "hi": {"job": "पच्चीस पीस बारह रुपये", "quantity": "पच्चीस पीस", "rate": "बारह रुपये",
           "source": "ठेकेदार बोल रहे हैं", "worker": "कामगार का हिसाब",
           "due": "शनिवार", "description": "सिलाई", "handover": "पच्चीस पीस दिए", "delivered": "पच्चीस पीस दिए",
           "assessment": "बीस मंजूर", "accepted": "बीस मंजूर", "pending": "पाँच पेंडिंग", "deduction": "तीस रुपये कटौती",
           "payment": "पचास रुपये मिले", "review": "कटौती गलत है", "confirm": "हाँ जी", "summary": "कितना बाकी है"},
    "te": {"job": "ఇరవై ఐదు పీసులు పన్నెండు రూపాయలు", "quantity": "ఇరవై ఐదు పీసులు", "rate": "పన్నెండు రూపాయలు",
           "source": "కాంట్రాక్టర్ చెప్తున్నారు", "worker": "పనివారి లెక్క",
           "due": "శనివారం", "description": "కుట్టుపని", "handover": "ఈరోజు ఇరవై ఐదు పీసులు ఇచ్చాను", "delivered": "ఈరోజు ఇరవై ఐదు పీసులు ఇచ్చాను",
           "assessment": "ఇరవై అంగీకరించారు", "accepted": "ఇరవై అంగీకరించారు", "pending": "ఐదు పెండింగ్",
           "deduction": "ముప్పై రూపాయలు కోత", "payment": "రెండు వందల పది రూపాయలు వచ్చాయి",
           "review": "కోత తప్పు", "confirm": "అవును", "summary": "ఎంత బాకీ ఉంది"},
}


@contextmanager
def open_session(token):
    with connection() as db:
        db.execute("PRAGMA foreign_keys=ON")
        with transaction(db):
            store.initialize(db)
            row = store.session(db, token)
            if row is None:
                raise HTTPException(401, "Settlement session not found")
            yield db, row


def _guide_step(value, mode):
    if mode in GUIDED_MODES:
        return mode
    if not value["batch"]:
        return "job"
    if value["summary"]["handover"] is None:
        return "handover"
    if value["summary"]["accepted"] is None:
        return "assessment"
    return "summary"


def _present(value):
    draft, lang = value["dialog"], value["lang"]
    mode = draft.get("mode")
    role = draft.get("role", "worker")
    guide = _guide_step(value, mode)
    key = "confirm" if draft.get("proposal_id") else draft.get("ask") or mode or guide
    if not mode and guide == "assessment" and role == "worker":
        key = "source"
    elif not mode and guide == "handover" and role != "worker":
        key = "worker"
    value["guide"] = guide
    value["example"] = EXAMPLES[lang].get(key)
    value["dialog"] = {"mode": mode, "role": role, "ask": draft.get("ask"), "proposal_id": draft.get("proposal_id")}
    if not value["reply"]:
        value["reply"] = dialog.prompt("ready" if value["batch"] else "welcome")
    return value


def state(token, batch=None):
    with open_session(token) as (db, row):
        value = store.view(db, row, batch)
        if batch and value["batch"] is None:
            raise HTTPException(404, "Batch not found")
        return _present(value)


def _check(row, revision):
    if row["revision"] != revision:
        raise HTTPException(409, "The record changed. Review the current prompt before trying again.")


def _apply(db, row, value, draft, reply, changes):
    active_batch = row["active_batch"]
    if changes:
        confirmed = value["dialog"]
        if confirmed["new_batch"] or not active_batch:
            active_batch, number = store.create_batch(db, row["id"])
            reply = dialog.prompt("card_saved", number=number)
        store.commit(db, row, confirmed, reply, active_batch, changes)
    store.set_state(db, row, draft, reply, active_batch)


def switch_language(token, revision, lang):
    with open_session(token) as (db, row):
        _check(row, revision)
        if lang != row["lang"]:
            store.set_language(db, row, lang)
            row = store.session(db, token)
        value = _present(store.view(db, row))
        value["reply"].pop("destination", None)
        return value


def example_audio(token, revision):
    with open_session(token) as (db, row):
        _check(row, revision)
        value = store.view(db, row)
    return _render_example(value)


def _render_example(value):
    example = _present({**value})["example"]
    if not example:
        raise HTTPException(404, "No example for this step")
    return tts.render_private(example, lang=value["lang"], example=True)


def turn(token, revision, *, audio=None, sample=False, text=None):
    with open_session(token) as (db, row):
        _check(row, revision)
        value = store.view(db, row)
    lang, draft = value["lang"], value["dialog"]
    method = "text"
    allow_agreement = True
    if audio is not None or sample:
        if sample:
            audio = _render_example(value)
        if draft.get("proposal_id"):
            grammar = "SETTLEMENT_CONFIRM"
        elif draft.get("ask") in {"deduction", "payment"}:
            grammar = "SETTLEMENT_AMOUNT"
        elif draft.get("ask") in {"delivered", "accepted", "pending", "disputed"}:
            grammar = "SETTLEMENT_NUMBER"
        elif sample or draft.get("ask") != "description":
            grammar = "SETTLEMENT"
        else:
            grammar = "SETTLEMENT_DESCRIPTION"
        text = stt.transcribe(audio, grammar, lang=lang)
        if grammar == "SETTLEMENT_CONFIRM" and dialog.agreement(text, lang) is None:
            text = stt.transcribe(audio, "SETTLEMENT", lang=lang)
            allow_agreement = False
        elif audio and lang == "te" and not text and (
            draft.get("ask") in dialog.PIECE_FIELDS
            or not draft.get("mode") and dialog.guided_count(draft.get("role", "worker"), value["summary"])
        ):
            recovered = stt.transcribe(audio, "SETTLEMENT_COUNT_RETRY", lang=lang)
            if is_piece_count(recovered, lang):
                text = recovered
        method = "sample" if sample else "voice"
    with open_session(token) as (db, row):
        _check(row, revision)
        next_draft, reply, changes = dialog.turn(text or "", lang, draft, value["summary"], datetime.now(IST).date(), method,
                                                 allow_agreement=allow_agreement)
        _apply(db, row, value, next_draft, reply, changes)
        return {**_present(store.view(db, store.session(db, token))), "heard": text}


def action(token, revision, command, batch=None):
    with open_session(token) as (db, row):
        _check(row, revision)
        value = store.view(db, row)
        if command == "select":
            if value["dialog"].get("mode"):
                raise HTTPException(409, "Finish or cancel the current draft first")
            if not batch or all(b["id"] != batch for b in value["batches"]):
                raise HTTPException(404, "Batch not found")
            store.set_state(db, row, {"role": "worker"}, dialog.prompt("ready"), batch)
        elif command in {"edit_quantity", "edit_rate"}:
            draft = value["dialog"]
            if draft.get("mode") != "job" or not draft.get("proposal_id"):
                raise HTTPException(409, "A job confirmation is required")
            field = command.removeprefix("edit_")
            next_draft, reply = dialog.edit_job_field(draft, field, value["summary"])
            _apply(db, row, value, next_draft, reply, [])
        else:
            next_draft, reply = dialog.begin(command, value["dialog"], value["summary"])
            _apply(db, row, value, next_draft, reply, [])
        return _present(store.view(db, store.session(db, token)))


def confirm(token, revision, proposal_id, yes):
    with open_session(token) as (db, row):
        previous = db.execute("SELECT 1 FROM settlement_commits WHERE session_id=? AND proposal_id=?",
                              (row["id"], proposal_id)).fetchone()
        if previous:
            return _present(store.view(db, row))
        _check(row, revision)
        value = store.view(db, row)
        if value["dialog"].get("proposal_id") != proposal_id:
            raise HTTPException(409, "That proposal is no longer current")
        draft, reply, changes = dialog.answer(value["dialog"], yes)
        _apply(db, row, value, draft, reply, changes)
        return _present(store.view(db, store.session(db, token)))


def slip(token, batch=None):
    value = state(token, batch)
    if value["batch"] is None:
        raise HTTPException(404, "Record a job card first")
    return {"batch": value["batch"], "summary": value["summary"], "lang": value["lang"], "revision": value["revision"],
            "generated_at": timestamp(), "readback": dialog.summary_reply(value["summary"])}


def audio(token, revision, batch=None):
    if batch:
        value = slip(token, batch)
        if value["revision"] != revision:
            raise HTTPException(409, "Reload the slip to hear the current record")
        text = value["readback"][value["lang"]]
    else:
        with open_session(token) as (db, row):
            _check(row, revision)
            value = _present(store.view(db, row))
        text = value["reply"][value["lang"]]
    return tts.render_private(text, lang=value["lang"])
