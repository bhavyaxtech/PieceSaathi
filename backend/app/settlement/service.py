from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
import json
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from uuid import uuid4

from fastapi import HTTPException

from ..ledger.store import connection, timestamp, transaction
from ..voice import stt, tts
from . import dialog, store
from .language import TERMS, extract, is_piece_count, normalize, payment_date
from ..nlu.numbers import numbers_in

IST = timezone(timedelta(hours=5, minutes=30))
def local_today(timezone_name=None):
    try:
        zone = ZoneInfo(timezone_name) if timezone_name else IST
    except (ZoneInfoNotFoundError, ValueError):
        zone = IST
    return datetime.now(zone).date()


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
    if value["batch"]:
        value["batch"]["reminder"] = _reminder(value["batch"], value["summary"])
    value["guide"] = guide
    value["example"] = EXAMPLES[lang].get(key)
    if value["batch"] is None and mode == "job" and draft.get("new_batch"):
        fields = draft["fields"]
        value["new_job_draft"] = {
            "quantity": fields.get("quantity"),
            "rate_paise": fields["rate"] * 100 if "rate" in fields else None,
            "due": fields.get("due"),
        }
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


def _apply(db, row, value, draft, reply, changes, *, guided=False):
    confirmed = value["dialog"]
    if reply.pop("save_payment_date", False):
        pending = confirmed["payment_details"]
        _details(db, row, {**value, "dialog": draft}, pending["contractor_name"], pending["payment_due"])
    active_batch = row["active_batch"]
    if draft.get("mode") == "job" and draft.get("new_batch"):
        draft = {**draft, "resume_batch": confirmed.get("resume_batch", active_batch)}
        active_batch = None
    elif confirmed.get("new_batch") and not changes:
        active_batch = confirmed.get("resume_batch", active_batch)
    if changes:
        if confirmed["new_batch"] or not active_batch:
            active_batch, number = store.create_batch(db, row["id"])
            reply = dialog.prompt("card_saved", number=number)
        store.commit(db, row, confirmed, reply, active_batch, changes)
        correction = any(change.replaces for change in changes)
        if correction or guided:
            recorded = store.view(db, row, active_batch)["summary"]
            if correction and recorded["payment_summary"]["completed_balance"] is not None:
                balance = dialog.focused_reply(recorded, "balance")
                applied = reply
                reply = dialog.strings(lambda lang: applied[lang] + " " + balance[lang])
            if guided and not draft.get("mode"):
                hint = "voice_next_handover" if recorded["handover"] is None else "voice_next_options"
                applied = reply
                reply = dialog.strings(lambda lang: applied[lang] + " " + dialog.phrase(hint, lang))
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


def _details(db, row, value, contractor_name, payment_due):
    if not value["batch"] or value["dialog"].get("mode") or value["dialog"].get("role", "worker") != "worker":
        raise HTTPException(409, "Open a saved job in the worker account first")
    db.execute("UPDATE settlement_batches SET contractor_name=?, payment_due=? WHERE id=? AND session_id=?",
               (contractor_name, payment_due, value["batch"]["id"], row["id"]))


def _date_proposal(value, contractor_name, due):
    role = value["dialog"].get("role", "worker")
    if not value["batch"] or value["dialog"].get("mode") or role != "worker":
        raise HTTPException(409, "Open a saved job in the worker account first")
    reply = dialog.payment_date_reply(due)
    return {"mode": "payment_date", "role": role, "proposal_id": uuid4().hex, "readback": reply,
            "payment_details": {"contractor_name": contractor_name, "payment_due": due}}, reply


def details(token, revision, contractor_name, payment_due):
    with open_session(token) as (db, row):
        _check(row, revision)
        value = store.view(db, row)
        if not value["batch"] or payment_due != value["batch"]["payment_due"]:
            draft, reply = _date_proposal(value, contractor_name, payment_due)
            _apply(db, row, value, draft, reply, [])
        else:
            _details(db, row, value, contractor_name, payment_due)
            store.set_state(db, row, value["dialog"], dialog.prompt("details_saved"), row["active_batch"])
        return _present(store.view(db, store.session(db, token)))


def _reminder(batch, summary, today=None):
    due = batch["payment_due"]
    balance = summary["payment_summary"]["completed_balance"]
    if not due or balance is None:
        return None
    today = (today or local_today()).isoformat()
    return {"status": "paid" if balance == 0 else
            "overdue" if due < today else "due_today" if due == today else "upcoming",
            "partial": bool(balance and summary["payment_summary"]["received"]),
            "balance": balance}


def reminders(token, timezone_name=None):
    today = local_today(timezone_name)
    with open_session(token) as (db, row):
        current = store.view(db, row)
        result = []
        for batch in current["batches"]:
            if not batch["payment_due"]:
                continue
            summary = store.view(db, row, batch["id"])["summary"]
            item = _reminder(batch, summary, today)
            if item and item["status"] != "paid":
                result.append({**batch, "reminder": item,
                               "accepted_balance": summary["payment_summary"]["balance"],
                               "disputed_deduction": summary["payment_summary"]["disputed_deduction"],
                               "disputed_work": summary["payment_summary"]["disputed_work"]})
        return sorted(result, key=lambda item: item["payment_due"])


def statement_intent(token, batch, clip, confirming=False, revision=None):
    card = slip(token, batch)
    if revision is not None and revision != card["revision"]:
        raise HTTPException(409, "Reload the statement before sharing")
    lang = card["lang"]
    grammar = "SETTLEMENT_CONFIRM" if confirming else "SETTLEMENT"
    words = " ".join(normalize(stt.transcribe(clip, grammar, lang=lang), lang))
    if confirming:
        decision = dialog.agreement(words, lang)
        return "approve" if decision is True else "cancel" if decision is False else None
    return next((command for command, phrases in {
        "preview": {"पर्ची सुनाओ", "पर्ची सुनाइए", "చీటీ వినిపించు", "చీటీ వినిపించండి"},
        "share": {"व्हाट्सएप खोलो", "व्हाट्सएप खोलिए", "వాట్సాప్ తెరువు", "వాట్సాప్ తెరవండి"},
        "back": {"पीछे जाना", "पीछे", "వెనక్కి వెళ్ళాలి", "వెనక్కి వెళ్లాలి", "వెనక్కి"},
        "cancel": {"नहीं", "रद्द", "వద్దు", "రద్దు", "కాదు"},
    }.items() if words in phrases), _statement_command(words))


def _statement_command(text):
    words = set(text.split())
    document = words & {"లెక్క", "పని", "చీటీ", "హిసాబ్", "हिसाब", "पर्ची", "काम", "statement"}
    share = words & {"పంచుకోండి", "పంపించు", "పంపించాలి", "పంపండి", "వాట్సాప్", "వాట్సాప్‌లో",
                     "भेजो", "भेजना", "भेजिए", "साझा", "व्हाट्सएप", "whatsapp"}
    listen = words & {"వినిపించు", "వినిపించండి", "सुनाओ", "सुनाइए"}
    question = words & {"ఎంత", "ఎన్ని", "ఎందుకు", "कितना", "कितने", "कितनी", "क्यों", "why"}
    if document and not question:
        if share:
            return "share"
        if listen and words & {"నా", "చీటీ", "मेरी", "मेरा", "पर्ची"}:
            return "preview"
    return None


def _question_intent(text, lang, prior_scope):
    words = set(normalize(text, lang))
    aggregate = bool(words & {"पुरानी", "पुराने", "सभी", "పాత", "చీటీలలో", "చీటీల్లో", "చీటీలన్నీ", "all", "saved"})
    reminder = bool(words & {"याद", "रिमाइंडर", "గుర్తు", "రిమైండర్", "reminder"})
    ranking = bool(words & {"सबसे", "ఎక్కువ", "most"} and words & {"ठेकेदार", "కాంట్రాక్టర్", "contractor"})
    question = bool(words & {"कितने", "कितना", "कितनी", "बताओ", "बताइए", "सुनाओ", "सुनाइए", "क्या", "क्यों", "ఎందుకు", "ఎంత", "ఎన్ని", "ఏ", "చెప్పండి", "వినిపించు", "వినిపించండి", "balance", "outstanding", "reminder"})
    follow_up = len(words) <= 7 and bool(words & {"और", "మరి", "and"}) and bool(prior_scope)
    received = bool(words & {"मिले", "मिला", "मिल", "दिए", "अभीतक", "అందిన", "అందాయి", "వచ్చాయి", "ఇచ్చారు", "ఇప్పటివరకు", "received", "paid"})
    deduction = bool(words & {"कटौती", "కోత", "deduction"})
    gap = bool(words & {"तुलना", "अंतर", "फर्क", "तफावत", "తేడా", "difference", "why"})
    balance = bool(words & {"बाकी", "बकाया", "బాకీ", "బాకి", "రావాలి", "balance", "outstanding", "బ్యాలెన్స్", "बैलेंस", "हिसाब", "లెక్క"})
    money = bool(words & {"पैसे", "पैसा", "रुपये", "डబ్బు", "డబ్బులు", "పైసలు", "రూపాయలు", "money", "rupees"})
    reminder_words = words & {"ఎప్పుడు", "ఎవరు", "ఎవరెవరు", "ఆలస్యం", "ఇవ్వలేదు", "कब", "कौन", "देरी", "देर"}
    reminder = reminder or bool(reminder_words and (money or balance or words & {"చెల్లింపు", "भुगतान"}))
    if reminder:
        question = True
    if not (question or reminder or follow_up) or not (aggregate or reminder or ranking or received or deduction or gap or balance or money):
        return None
    topic = "gap" if gap else "deduction" if deduction else "received" if received and not balance else "balance"
    if follow_up and prior_scope == "saved":
        aggregate = True
    return topic, aggregate, reminder, ranking


def _record_question(db, row, value, text, today=None):
    prior_scope = (value["reply"] or {}).get("question_scope")
    intent = _question_intent(text, value["lang"], prior_scope)
    if intent is None:
        return None
    topic, aggregate, reminder, ranking = intent
    saved_receipts = aggregate and topic == "received"
    if not (aggregate or reminder or ranking):
        summary = value["summary"]
        words = normalize(text, value["lang"])
        explicit = bool(set(words) & {"नंबर", "नम्बर", "నంబర్", "number"})
        selected = None
        if explicit:
            spans = numbers_in(" ".join(words), lang=value["lang"])
            selected = next((batch for batch in value["batches"] if len(spans) == 1 and batch["number"] == spans[0][0]), None)
            if selected is None:
                return dialog.prompt("question_choose_card")
        elif not value["batch"]:
            if not value["batches"]:
                return dialog.prompt("question_no_saved")
            if len(value["batches"]) > 1:
                return dialog.prompt("question_choose_card")
            selected = value["batches"][0]
        if selected:
            summary = store.view(db, row, selected["id"])["summary"]
        reply = dialog.summary_reply(summary) if topic == "gap" else dialog.focused_reply(summary, topic)
        if selected:
            original = reply
            reply = dialog.strings(lambda lang: dialog.phrase("question_card", lang, card=selected["number"]) + " " + original[lang])
        return {**reply, "question_scope": "active"}
    batches = value["batches"] if aggregate or ranking or reminder else []
    records = [(batch, store.view(db, row, batch["id"])["summary"]) for batch in batches]
    known = [(batch, s["payment_summary"]["completed_balance"]) for batch, s in records
             if s["payment_summary"]["completed_balance"] is not None]
    if saved_receipts:
        receipts = [s["received_paise"] for _, s in records if s["received_paise"] is not None]
        reply = dialog.saved_receipts_reply(receipts, len(records) - len(receipts))
        return {**reply, "question_scope": "saved"}
    if reminder:
        words = set(normalize(text, value["lang"]))
        status = ("due_today" if words & {"आज", "ఈరోజు"} else
                  "overdue" if words & {"ఆలస్యం", "ఇవ్వలేదు", "देर", "देरी", "overdue"} else None)
        matching = [(batch, {**item, "accepted_balance": s["payment_summary"]["balance"],
                             "disputed_work": s["payment_summary"]["disputed_work"],
                             "disputed_deduction": s["payment_summary"]["disputed_deduction"]})
                    for batch, s in records if (item := _reminder(batch, s, today))
                    and item["status"] != "paid" and (not status or item["status"] == status)]
        return dialog.reminders_reply(matching)
    if ranking:
        totals = {}
        for batch, balance in known:
            if name := batch["contractor_name"]:
                totals[name] = totals.get(name, 0) + balance
        return dialog.ranking_reply(totals, len(records) - sum(bool(batch["contractor_name"]) for batch, _ in known))
    return {**dialog.aggregate_reply(sum(balance for _, balance in known), len(known), len(records) - len(known)),
            "question_scope": "saved"}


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


def _voice_navigation(text, lang):
    words = set(normalize(text, lang))
    if words & {"दोहराओ", "दोहराइए", "మళ్ళీ", "మళ్లీ", "repeat"} or {"फिर", "बताइए"} <= words:
        return "repeat"
    if words & {"पीछे", "వెనక్కి", "back"}:
        return "back"
    if words & {"पर्चियाँ", "पर्चियां", "చీటీలు", "cards"} and words & {"पुरानी", "पिछली", "పాత", "చూపించు", "చూపించండి", "saved"}:
        return "cards"
    if len(words) <= 4 and words & {"बदलना", "మార్చాలి", "correct"} and not numbers_in(text, lang=lang):
        return "clarify"
    if numbers_in(text, lang=lang):
        return None
    if words & {"नया", "नई", "కొత్త", "new"} and words & {"काम", "पर्ची", "పని", "చీటీ", "work"}:
        return "new"
    if words & {"दर्ज", "लिखो", "నమోదు", "record"}:
        if words & {"कटौती", "కోత", "deduction"}:
            return "deduction"
        if words & {"ठेकेदार", "కాంట్రాక్టర్", "contractor"} and words & {"स्वीकार", "मंजूर", "అంగీకరించిన", "accepted"}:
            return "assessment"
        if words & {"सौंपे", "पीस", "పీసులు", "పూర్తి", "completed"}:
            return "handover"
        if words & {"पैसे", "भुगतान", "డబ్బు", "డబ్బులు", "payment"}:
            return "payment"
    if words & {"मिले", "అందాయి", "ఇచ్చారు", "వచ్చాయి"} and words & {"पैसे", "डబ్బు", "డబ్బులు"}:
        return "payment"
    return None


def _voice_turn(db, row, value, command):
    draft, summary = value["dialog"], value["summary"]
    if command == "repeat":
        return draft, draft.get("readback") or value["reply"] or dialog.prompt("voice_menu")
    if command == "back":
        return dialog.voice_back(draft, summary)
    if command == "clarify":
        return draft, dialog.prompt("voice_change")
    if command == "cards":
        if not value["batches"]:
            return draft, dialog.prompt("voice_cards_empty")
        reply = dialog.strings(lambda lang: dialog.phrase("voice_card_list", lang, cards="; ".join(
            f'{batch["number"]}' + (f', {batch["contractor_name"]}' if batch["contractor_name"] else "")
            for batch in value["batches"])))
        return draft, {**reply, "show_cards": True}
    if command in {"deduction", "assessment"} and not draft.get("mode") and draft.get("role", "worker") == "worker":
        # A worker reports the contractor's account as a register entry.
        draft = {"role": "register"}
    if command in {"handover", "payment"} and not draft.get("mode"):
        draft = {"role": "worker"}
    return dialog.begin(command, draft, summary)


def turn(token, revision, *, audio=None, sample=False, text=None, timezone_name=None, guided=False):
    today = local_today(timezone_name)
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
        # Exact yes/no can finish in one recognition pass. Unknown or longer speech
        # still reaches the general grammar and cannot authorize a confirmation.
        if grammar == "SETTLEMENT_CONFIRM":
            text = stt.transcribe(audio, grammar, lang=lang)
            if dialog.agreement(text, lang) is None:
                text = stt.transcribe(audio, "SETTLEMENT", lang=lang)
                allow_agreement = False
        else:
            general = stt.transcribe(audio, "SETTLEMENT", lang=lang)
            prior_scope = (value["reply"] or {}).get("question_scope")
            general_words = set(normalize(general, lang))
            control_words = set((TERMS[lang]["skip"] + " " + TERMS[lang]["cancel"]).split())
            control = bool(general_words and general_words <= control_words)
            interrupt = (_question_intent(general, lang, prior_scope) or dialog.is_replacement(general, lang)
                         or control or (guided and _voice_navigation(general, lang)))
            text = general if interrupt or grammar == "SETTLEMENT" else stt.transcribe(audio, grammar, lang=lang)
        if audio and lang == "te" and not text and (
            draft.get("ask") in dialog.PIECE_FIELDS
            or not draft.get("mode") and dialog.guided_count(draft.get("role", "worker"), value["summary"])
        ):
            recovered = stt.transcribe(audio, "SETTLEMENT_COUNT_RETRY", lang=lang)
            if is_piece_count(recovered, lang):
                text = recovered
        method = "sample" if sample else "voice"
    with open_session(token) as (db, row):
        _check(row, revision)
        share_command = _statement_command(" ".join(normalize(text or "", lang)))
        if share_command and not draft.get("mode") and value["batch"]:
            reply = dialog.summary_reply(value["summary"], "slip")
            reply["statement_mode"] = share_command
            _apply(db, row, value, draft, reply, [])
            return _present(store.view(db, store.session(db, token)))
        if reply := _record_question(db, row, value, text or "", today):
            ask = draft.get("ask")
            if ask and ask in dialog.COPY:
                for language in ("en", "hi", "te"):
                    reply[language] += " " + dialog.phrase("question_resume", language, prompt=dialog.phrase(ask, language))
            _apply(db, row, value, draft, reply, [])
            return {**_present(store.view(db, store.session(db, token))), "heard": text}
        if guided and (command := _voice_navigation(text or "", lang)):
            next_draft, reply = _voice_turn(db, row, value, command)
            _apply(db, row, value, next_draft, reply, [])
            return {**_present(store.view(db, store.session(db, token))), "heard": text}
        if guided and not text and not draft.get("mode"):
            _apply(db, row, value, draft, dialog.prompt("voice_retry"), [])
            return _present(store.view(db, store.session(db, token)))
        if not draft.get("mode"):
            normalized = " ".join(normalize(text or "", lang))
            if normalized in {"balance", "payment balance", "explain balance", "balance ఎంత", "balance कितना"}:
                reply = dialog.summary_reply(value["summary"])
                _apply(db, row, value, draft, reply, [])
                return _present(store.view(db, store.session(db, token)))
            if normalized in {"सुधार वापस लो", "సవరణ వెనక్కి తీసుకో", "undo correction"}:
                next_draft, reply = dialog.undo_correction(draft, value["summary"])
                _apply(db, row, value, next_draft, reply, [])
                return _present(store.view(db, store.session(db, token)))
            if normalized.startswith(("पर्ची नंबर ", "చీటీ నంబర్ ", "open card ")) or guided and normalized.startswith(("पर्ची ", "చీటీ ")) and bool(numbers_in(normalized, lang=lang)):
                found = numbers_in(normalized, lang=lang)
                target = next((b for b in value["batches"] if len(found) == 1 and b["number"] == found[0][0]), None)
                reply = dialog.prompt("ready" if target else "saved_missing")
                if target and guided:
                    card_summary = dialog.summary_reply(store.view(db, row, target["id"])["summary"])
                    reply = dialog.strings(lambda local: dialog.phrase("question_card", local, card=target["number"]) +
                                           " " + card_summary[local])
                store.set_state(db, row, {"role": "worker"} if target else draft,
                                reply, target["id"] if target else row["active_batch"])
                return _present(store.view(db, store.session(db, token)))
            date_intent, due = payment_date(text or "", lang, today)
            if date_intent:
                next_draft = draft
                if value["batch"] and due and draft.get("role", "worker") == "worker":
                    next_draft, reply = _date_proposal(value, value["batch"]["contractor_name"], due)
                else:
                    reply = dialog.prompt("payment_date_retry")
                _apply(db, row, value, next_draft, reply, [])
                return _present(store.view(db, store.session(db, token)))
        next_draft, reply, changes = dialog.turn(text or "", lang, draft, value["summary"], datetime.now(IST).date(), method,
                                                 allow_agreement=allow_agreement)
        _apply(db, row, value, next_draft, reply, changes, guided=guided)
        return {**_present(store.view(db, store.session(db, token))), "heard": text}


def action(token, revision, command, batch=None, timezone_name=None):
    with open_session(token) as (db, row):
        _check(row, revision)
        value = store.view(db, row)
        if command == "select":
            if value["dialog"].get("mode"):
                raise HTTPException(409, "Finish or cancel the current draft first")
            if not batch or all(b["id"] != batch for b in value["batches"]):
                raise HTTPException(404, "Batch not found")
            store.set_state(db, row, {"role": "worker"}, dialog.prompt("ready"), batch)
        elif command == "voice_help":
            draft = value["dialog"]
            follow = draft.get("readback") or (dialog.prompt(draft["ask"]) if draft.get("ask") else None)
            reply = dialog.prompt("voice_menu")
            if follow:
                reply = dialog.strings(lambda lang: dialog.phrase("voice_menu", lang) + " " + follow[lang])
            _apply(db, row, value, draft, reply, [])
        elif command == "reminders":
            reply = _record_question(db, row, value, "reminder", local_today(timezone_name))
            _apply(db, row, value, value["dialog"], reply, [])
        elif command == "undo":
            next_draft, reply = dialog.undo_correction(value["dialog"], value["summary"])
            _apply(db, row, value, next_draft, reply, [])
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


def audio(token, revision, batch=None, statement_confirm=False):
    if batch:
        value = slip(token, batch)
        if value["revision"] != revision:
            raise HTTPException(409, "Reload the slip to hear the current record")
        text = value["readback"][value["lang"]]
        if statement_confirm:
            text += " " + dialog.phrase("statement_share_confirm", value["lang"])
    else:
        with open_session(token) as (db, row):
            _check(row, revision)
            value = _present(store.view(db, row))
        text = value["reply"][value["lang"]]
    return tts.render_private(text, lang=value["lang"])
