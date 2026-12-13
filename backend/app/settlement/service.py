from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
import json
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from uuid import uuid4

from fastapi import HTTPException

from ..ledger.store import connection, timestamp, transaction
from ..voice import name_spelling, stt, tts
from . import contractor_flow, contractors, dialog, earnings, reminders as schedule, search, store, workflow
from .domain import MAX_RUPEES, reconcile
from .language import STATEMENT_COMMANDS, TERMS, extract, is_piece_count, money, normalize, number, payment_date
from ..nlu.numbers import numbers_in

IST = timezone(timedelta(hours=5, minutes=30))
def _local_now(timezone_name=None):
    try:
        zone = ZoneInfo(timezone_name) if timezone_name else IST
    except (ZoneInfoNotFoundError, ValueError):
        zone = IST
    return datetime.now(zone)


def local_today(timezone_name=None):
    return _local_now(timezone_name).date()


GUIDED_MODES = {"job", "handover", "assessment"}
EXAMPLES = {
    "en": {"job": "Twenty five pieces at twelve rupees each", "quantity": "twenty five pieces", "rate": "twelve rupees",
           "source": "from the register", "worker": "worker account", "due": "Saturday",
           "description": "embroidery", "contractor_name": "Ravi", "handover": "I delivered twenty five pieces",
           "delivered": "twenty five pieces", "assessment": "twenty accepted", "accepted": "twenty accepted",
           "pending": "five pending", "deduction": "thirty rupees deducted", "payment": "one hundred rupees received",
           "reason": "The thread was damaged", "review": "I dispute the deduction", "confirm": "yes", "summary": "why is there a difference in my balance"},
    "hi": {"job": "पच्चीस पीस बारह रुपये", "quantity": "पच्चीस पीस", "rate": "बारह रुपये",
           "source": "ठेकेदार बोल रहे हैं", "worker": "कामगार का हिसाब",
           "due": "शनिवार", "description": "सिलाई", "contractor_name": "सीमा", "handover": "पच्चीस पीस दिए", "delivered": "पच्चीस पीस दिए",
           "assessment": "बीस मंजूर", "accepted": "बीस मंजूर", "pending": "पाँच पेंडिंग", "deduction": "तीस रुपये कटौती",
           "payment": "पचास रुपये मिले", "reason": "धागा खराब था", "review": "कटौती गलत है", "confirm": "हाँ जी", "summary": "कितना बाकी है"},
    "te": {"job": "ఇరవై ఐదు పీసులు పన్నెండు రూపాయలు", "quantity": "ఇరవై ఐదు పీసులు", "rate": "పన్నెండు రూపాయలు",
           "source": "కాంట్రాక్టర్ చెప్తున్నారు", "worker": "పనివారి లెక్క",
           "due": "శనివారం", "description": "కుట్టుపని", "contractor_name": "లక్ష్మి", "handover": "ఈరోజు ఇరవై ఐదు పీసులు ఇచ్చాను", "delivered": "ఈరోజు ఇరవై ఐదు పీసులు ఇచ్చాను",
           "assessment": "ఇరవై అంగీకరించారు", "accepted": "ఇరవై అంగీకరించారు", "pending": "ఐదు పెండింగ్",
           "deduction": "ముప్పై రూపాయలు కోత", "payment": "రెండు వందల పది రూపాయలు వచ్చాయి",
           "reason": "దారం పాడైంది", "review": "కోత తప్పు", "confirm": "అవును", "summary": "ఎంత బాకీ ఉంది"},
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


NAME_FIELDS = {"contractor_name", "contractor_identifier", "contractor_spelling"}
SPELL_COMMANDS = {"spell", "spell name", "spell the name", "spelling", "स्पेलिंग", "नाम की स्पेलिंग", "స్పెల్లింగ్", "పేరు స్పెల్లింగ్"}


def _name_prompt(draft, *, spell):
    origin = ("identifier" if draft.get("ask") == "contractor_identifier" or draft.get("spelling_target") == "identifier"
              else "name")
    state = {key: val for key, val in draft.items() if key not in {
        "proposal_id", "readback", "changes", "contractor_candidate", "contractor_options", "spelling_target", "spelled_name",
    }}
    if spell:
        return {**state, "ask": "contractor_spelling", "contractor_stage": "spelling", "spelling_target": origin}, contractor_flow.prompt("spell_name")
    if origin == "identifier":
        return {**state, "ask": "contractor_identifier", "contractor_stage": origin}, contractor_flow.prompt("identify_contractor")
    return contractor_flow.start(state)


def _contractor_name_input(value, text, method, recognition):
    lang, draft = value["lang"], value["dialog"]
    spoken = " ".join(normalize(text, lang))
    if draft.get("paused") or spoken in WORKFLOW_COMMANDS["cancel"] | WORKFLOW_COMMANDS["pause"] | WORKFLOW_COMMANDS["resume"]:
        return None
    if spoken in SPELL_COMMANDS and (draft.get("ask") in NAME_FIELDS or draft.get("contractor_stage") == "confirm"):
        return _name_prompt(draft, spell=True)
    if draft.get("ask") not in NAME_FIELDS:
        return None
    if not draft.get("contractor_stage") and spoken in TERMS[lang]["skip"].split():
        return None
    if draft.get("ask") == "contractor_spelling":
        if recognition and not recognition.certain:
            return draft, contractor_flow.prompt("spell_retry")
        spelling = draft.get("spelled_name", "")
        if spoken in {"done", "finish"} and spelling.strip():
            name = spelling.strip().title()
        elif spoken not in {"done", "finish"}:
            fragment = name_spelling.parse(text)
            if spoken == "back":
                spelling = spelling[:-1]
            elif spoken == "space" and spelling and not spelling.endswith(" "):
                spelling += " "
            elif fragment and len(spelling) + len(fragment) <= 80:
                spelling += fragment.casefold()
            elif method == "text" and (typed := contractors.spoken_name(text, lang)):
                origin, _ = _name_prompt(draft, spell=False)
                return _name_proposal(value, origin, typed, method)
            else:
                return draft, contractor_flow.prompt("spell_retry")
            reply = contractor_flow.prompt("letters_so_far", letters=" ".join(spelling.strip().upper())) if spelling else contractor_flow.prompt("spell_name")
            return {**draft, "spelled_name": spelling}, reply
        else:
            return draft, contractor_flow.prompt("spell_retry")
        draft, _ = _name_prompt(draft, spell=False)
    else:
        if not recognition:
            return None
        if not recognition.certain:
            stage, _ = _name_prompt(draft, spell=False)
            reply = contractor_flow.prompt("unclear_name")
            if recognition.suggestion:
                profile = next((p for p in value["contractors"] if contractors.name_key(p["name"]) == recognition.suggestion), None)
                if profile:
                    reply = workflow.join(contractor_flow.prompt("possible_name", name=profile["display_name"]), reply)
            return stage, reply
        name = text
        if not draft.get("contractor_stage"):
            clean = contractors.spoken_name(name, lang)
            if not clean:
                return draft, contractor_flow.prompt("unclear_name")
            if not contractors.candidates(value["contractors"], clean, fuzzy=False):
                fields = {**draft["fields"], "contractor_name": clean}
                return dialog._proposal({**draft, "fields": fields}, value["summary"], method)
            draft, _ = contractor_flow.start(draft)
    return _name_proposal(value, draft, name, method)


def _name_proposal(value, draft, name, method):
    pending, reply = contractor_flow.identify(draft, value["contractors"], name, value["lang"])
    if pending.get("proposal_id"):
        pending["input_method"] = method
    return pending, reply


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


def _step_example(value, key):
    draft, lang, summary = value["dialog"], value["lang"], value["summary"]
    examples = EXAMPLES[lang]
    if draft.get("paused"):
        return None
    if key == "payment":
        available = MAX_RUPEES - summary["payment_summary"]["received"] // 100
        suggested = next(span[0] for span in numbers_in(examples[key], lang=lang))
        if available < suggested:
            return money(available * 100, lang) if available or draft.get("lifecycle") else None
    if draft.get("lifecycle"):
        fields = draft.get("fields", {})
        if key == "review":
            return examples["confirm"]
        if key in {"completed", "delivered", "accepted", "pending", "disputed"}:
            handed_over = summary["handover"] or 0
            count = {
                "completed": min(25, summary["terms"].get("quantity", 25)),
                "delivered": min(25, fields.get("completed", 25)),
                "accepted": min(20, handed_over),
                "pending": min(5, handed_over - (fields.get("accepted") or 0)),
                "disputed": 0,
            }[key]
            unit = {"en": "pieces", "hi": "पीस", "te": "పీసులు"}[lang]
            return f"{number(max(0, count), lang)} {unit}"
    return examples.get(key)


def _present(value):
    draft, lang = value["dialog"], value["lang"]
    mode = draft.get("mode")
    role = draft.get("role", "worker")
    guide = _guide_step(value, mode)
    step = draft.get("lifecycle")
    key = "confirm" if draft.get("proposal_id") else draft.get("ask") or mode or step or guide
    if not (mode or step) and guide == "assessment" and role == "worker":
        key = "source"
    elif not (mode or step) and guide == "handover" and role != "worker":
        key = "worker"
    if value["batch"]:
        value["batch"]["reminder"] = _reminder(value["batch"], value["summary"])
    value["guide"] = guide
    value["workflow"] = workflow.progress(value)
    value["example"] = _step_example(value, key)
    if value["batch"] is None and mode == "job" and draft.get("new_batch"):
        fields = draft["fields"]
        value["new_job_draft"] = {
            "quantity": fields.get("quantity"),
            "rate_paise": fields["rate"] * 100 if "rate" in fields else None,
            "due": fields.get("due"),
        }
    value["dialog"] = {"mode": mode, "role": role, "ask": draft.get("ask"), "proposal_id": draft.get("proposal_id")}
    if draft.get("contractor_options"):
        value["dialog"]["contractor_options"] = [
            {**item, "label": contractors.english_text(item["label"])} if lang == "en" else item
            for item in draft["contractor_options"]
        ]
    if draft.get("contractor_stage"):
        value["dialog"]["registering_contractor"] = True
    if draft.get("ask") in NAME_FIELDS or draft.get("contractor_stage") == "confirm":
        value["dialog"]["capturing_name"] = True
        if draft.get("spelled_name"):
            value["dialog"]["spelled_name"] = draft["spelled_name"].upper()
    if draft.get("contractor_stage") == "confirm":
        value["dialog"]["recognized_name"] = contractors.display(draft["contractor_candidate"])
        value["dialog"]["confirming_contractor"] = True
        value["dialog"]["existing_contractor_choice"] = bool(draft["contractor_candidate"].get("id"))
    if draft.get("payment_cards"):
        value["dialog"]["payment_cards"] = draft["payment_cards"]
    if not value["reply"]:
        value["reply"] = dialog.prompt("ready" if value["batch"] else "welcome")
    if lang == "en":
        value["reply"]["en"] = contractors.english_text(value["reply"]["en"])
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
            name = confirmed["fields"].get("contractor_name")
            contractor_id = confirmed.get("contractor_id")
            if name and not contractor_id:
                contractor_id = store.save_contractor(db, row["id"], name)["id"]
            active_batch, number = store.create_batch(db, row["id"], contractor_name=name, contractor_id=contractor_id)
            reply = dialog.prompt("card_saved", number=number)
        store.commit(db, row, confirmed, reply, active_batch, changes)
        correction = any(change.replaces for change in changes)
        payment = next((change for change in changes if change.kind == "payment"), None)
        if correction or guided or payment:
            recorded = store.view(db, row, active_batch, include_contractors=False)["summary"]
            if payment:
                reply = dialog.payment_reply(recorded, payment)
            elif correction and recorded["payment_summary"]["completed_balance"] is not None:
                balance = dialog.focused_reply(recorded, "balance")
                applied = reply
                reply = dialog.strings(lambda lang: applied[lang] + " " + balance[lang])
            if guided and not confirmed.get("lifecycle") and not draft.get("mode"):
                hint = "voice_next_handover" if recorded["handover"] is None else "voice_next_options"
                applied = reply
                reply = dialog.strings(lambda lang: applied[lang] + " " + dialog.phrase(hint, lang))
        if (step := confirmed.get("lifecycle")) and not draft.get("mode"):
            saved = store.view(db, row, active_batch, include_contractors=False)
            following = workflow.STEPS[workflow.STEPS.index(step) + 1]
            if step == "handover" and not saved["summary"]["handover"]:
                following = "payment"
            draft, follow = workflow.start(saved, following)
            reply = workflow.join(reply, follow)
    if active_batch and changes and not confirmed.get("lifecycle"):
        db.execute("UPDATE settlement_batches SET workflow_reviewed=0 WHERE id=?", (active_batch,))
    if active_batch and draft.get("lifecycle") in {"summary", "slip"} and not draft.get("paused"):
        db.execute("UPDATE settlement_batches SET workflow_reviewed=MAX(workflow_reviewed, ?) WHERE id=?",
                   (2 if draft["lifecycle"] == "slip" else 1, active_batch))
    store.set_state(db, row, draft, reply, active_batch)


def _workflow_action(db, row, value, command, target=None):
    draft, summary = value["dialog"], value["summary"]
    if command == "workflow_new" and (not draft.get("mode") or draft.get("paused") and value["batch"]):
        new, _ = dialog.begin("new", {"role": "worker"}, summary)
        next_draft, reply = contractor_flow.start({**new, "lifecycle": "job"})
    elif command == "workflow_pause" and draft.get("lifecycle"):
        next_draft, reply = {**draft, "paused": True, "paused_reply": value["reply"]}, workflow.prompt("paused")
    elif command == "workflow_back" and draft.get("lifecycle") and draft.get("mode"):
        if draft.get("contractor_stage") == "confirm":
            _contractor_answer(db, row, value, False)
            return
        next_draft, reply = workflow.revisit(draft, value, back=True)
    elif command == "workflow_next" and draft.get("paused"):
        next_draft = {key: val for key, val in draft.items() if key not in {"paused", "paused_reply"}}
        reply = draft.get("paused_reply") or dialog.prompt("ready")
    elif draft.get("mode") and not (command == "workflow_step" and draft.get("paused") and value["batch"]):
        next_draft, reply = draft, draft.get("readback") or value["reply"]
    elif not value["batch"]:
        return _workflow_action(db, row, value, "workflow_new")
    else:
        step = target if command == "workflow_step" else (
            "slip" if draft.get("lifecycle") == "summary" else workflow.progress(value)["next"])
        if step == "contractor" or step not in workflow.STEPS:
            next_draft, reply = draft, dialog.prompt("ready")
        else:
            next_draft, reply = workflow.start(value, step)
    _apply(db, row, value, next_draft, reply, [])


WORKFLOW_COMMANDS = {
    "pause": {"continue later", "pause", "बाद में", "बाद में जारी रखें", "తర్వాత", "తర్వాత కొనసాగించు"},
    "resume": {"resume", "resume work", "continue", "next", "आगे", "जारी रखें", "కొనసాగించు", "కొనసాగించండి"},
    "cancel": {"cancel", "रद्द", "रद्द करें", "రద్దు", "రద్దు చేయండి"},
    "statement": {"statement", "work statement", "show statement", "पर्ची", "हिसाब दिखाओ", "చీటీ", "లెక్క చూపించు"},
    "payment": {"another payment", "record payment", "फिर भुगतान", "भुगतान दर्ज", "మరో చెల్లింపు", "చెల్లింపు నమోదు"},
}
WORKFLOW_UNKNOWN = {"unknown", "skip", "తెలియదు", "पता नहीं"}


def _workflow_control(text, lang):
    words = " ".join(normalize(text, lang))
    return next((name for name, options in WORKFLOW_COMMANDS.items() if words in options), None)


def _workflow_voice(db, row, value, text, method, allow_agreement, lifecycle):
    draft, lang = value["dialog"], value["lang"]
    normalized = " ".join(normalize(text, lang))
    active = draft.get("lifecycle")
    navigation = _voice_navigation(text, lang)
    command = _workflow_control(text, lang)
    if lifecycle and (not draft.get("mode") or draft.get("paused") and value["batch"]) and (
        navigation == "new" or normalized in {"new job", "start a new job"}
    ):
        _workflow_action(db, row, value, "workflow_new")
        return True
    if not active:
        if draft.get("mode"):
            return False
        if command == "resume" and (value["batch"] or lifecycle):
            _workflow_action(db, row, value, "workflow_next")
            return True
        return False
    if command == "pause":
        _workflow_action(db, row, value, "workflow_pause")
    elif command == "resume":
        _workflow_action(db, row, value, "workflow_next")
    elif command == "cancel":
        _apply(db, row, value, {"role": "worker"}, dialog.prompt("cancelled"), [])
    elif navigation == "cards":
        _, reply = _voice_turn(db, row, value, "cards")
        _apply(db, row, value, draft, reply, [])
    elif draft.get("paused") or navigation == "repeat":
        _apply(db, row, value, draft, value["reply"], [])
    elif navigation in {"back", "clarify"} and draft.get("mode"):
        _workflow_action(db, row, value, "workflow_back")
    elif not draft.get("mode") and command in {"statement", "payment"}:
        _workflow_action(db, row, value, "workflow_step", "slip" if command == "statement" else "payment")
    elif not draft.get("mode") and active == "slip" and _statement_command(normalized):
        reply = _settlement_readback(value, "slip")
        reply["statement_mode"] = _statement_command(normalized)
        _apply(db, row, value, draft, reply, [])
    elif draft.get("mode") and draft.get("lifecycle") in workflow.ORDERS:
        request = contractors.request(text)
        if request and (request[0], draft.get("ask")) in {("payment", "payment"), ("acceptance", "accepted")}:
            _, name, remainder = request
            batch = value["batch"]
            matches = contractors.candidates(value["contractors"], name)
            if not batch or len(matches) != 1 or matches[0]["id"] != batch["contractor_id"]:
                reply = workflow.prompt("different_card")
                if batch:
                    reply = workflow.join(dialog.prompt("question_card", card=batch["number"]), reply)
                _apply(db, row, value, draft, reply, [])
                return True
            text = remainder
        _apply(db, row, value, *workflow.turn(value, text, method, allow_agreement))
    else:
        return False
    return True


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
    batch = value["batch"]
    contractor_id = batch["contractor_id"]
    if contractor_id and contractor_name not in {None, batch["contractor_name"]}:
        raise HTTPException(409, "The contractor on a saved card cannot be reassigned here")
    if contractor_id:
        contractor_name = batch["contractor_name"]
    if contractor_name and not contractor_id:
        contractor_id = store.save_contractor(db, row["id"], contractor_name)["id"]
    db.execute("UPDATE settlement_batches SET contractor_name=?, payment_due=?, contractor_id=? WHERE id=? AND session_id=?",
               (contractor_name, payment_due, contractor_id, batch["id"], row["id"]))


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
            summary = store.view(db, row, batch["id"], include_contractors=False)["summary"]
            item = _reminder(batch, summary, today)
            if item and item["status"] != "paid":
                result.append({**batch, "reminder": item,
                               "accepted_balance": summary["payment_summary"]["balance"],
                               "disputed_deduction": summary["payment_summary"]["disputed_deduction"],
                               "disputed_work": summary["payment_summary"]["disputed_work"]})
        return sorted(result, key=lambda item: item["payment_due"])


def _reminder_dashboard(db, row, cards, today):
    return schedule.dashboard(cards, store.session_events(db, row["id"]), today)


def reminder_dashboard(token, timezone_name=None):
    with open_session(token) as (db, row):
        cards = store.view(db, row, include_contractors=False)["batches"]
        return _reminder_dashboard(db, row, cards, local_today(timezone_name))


def payment_reminder_message(token, batch, timezone_name=None):
    with open_session(token) as (db, row):
        value = store.view(db, row, batch, include_contractors=False)
        if value["batch"] is None:
            raise HTTPException(404, "Job card not found")
        data = _reminder_dashboard(db, row, [value["batch"]], local_today(timezone_name))
        if not data["payments"] or not value["batch"]["contractor_name"]:
            raise HTTPException(409, "A contractor and an outstanding balance are required")
        return {"text": schedule.message(data["payments"][0], value["lang"])}


def statement_intent(token, batch, clip, confirming=False, revision=None):
    card = slip(token, batch)
    if revision is not None and revision != card["revision"]:
        raise HTTPException(409, "Reload the statement before sharing")
    lang = card["lang"]
    if confirming:
        words = stt.transcribe(clip, "SETTLEMENT_CONFIRM", lang=lang)
        decision = dialog.agreement(words, lang)
        return "approve" if decision is True else "cancel" if decision is False else None
    commands = STATEMENT_COMMANDS[lang]
    for grammar in ("SETTLEMENT_STATEMENT", "SETTLEMENT"):
        words = " ".join(normalize(stt.transcribe(clip, grammar, lang=lang), lang))
        if command := next((key for key, phrases in commands.items() if words in phrases), None):
            return command
    return _statement_command(words)


def _statement_command(text):
    if text in {"open whatsapp", "open whats app"}:
        return "share"
    words = set(text.split())
    document = words & {"లెక్క", "పని", "చీటీ", "హిసాబ్", "हिसाब", "पर्ची", "काम", "statement"}
    share = words & {"share", "పంచుకోండి", "పంపించు", "పంపించాలి", "పంపండి", "వాట్సాప్", "వాట్సాప్‌లో",
                     "भेजो", "भेजना", "भेजिए", "साझा", "व्हाट्सएप", "whatsapp"}
    listen = words & {"read", "विनिपించు", "వినిపించు", "వినిపించండి", "सुनाओ", "सुनाइए"}
    question = words & {"ఎంత", "ఎన్ని", "ఎందుకు", "कितना", "कितने", "कितनी", "क्यों", "why"}
    if document and not question:
        if share and listen:
            return None
        if share:
            return "share"
        if listen and words & {"statement", "నా", "చీటీ", "मेरी", "मेरा", "पर्ची"}:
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
    if lang == "en" and words & {"how", "why", "explain"}:
        question = True
    if reminder:
        question = True
    if not (question or reminder or follow_up) or not (aggregate or reminder or ranking or received or deduction or gap or balance or money):
        return None
    topic = "gap" if gap else "deduction" if deduction else "received" if received and not balance else "balance"
    if follow_up and prior_scope == "saved":
        aggregate = True
    return topic, aggregate, reminder, ranking


def _settlement_readback(value, destination=None):
    if value["lang"] == "en":
        return {**dialog.discrepancy_reply(value["summary"]), "destination": destination}
    return dialog.summary_reply(value["summary"], destination)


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
            summary = store.view(db, row, selected["id"], include_contractors=False)["summary"]
        if topic == "gap":
            reply = _settlement_readback({**value, "summary": summary})
        else:
            reply = dialog.focused_reply(summary, topic)
        if selected:
            original = reply
            reply = dialog.strings(lambda lang: dialog.phrase("question_card", lang, card=selected["number"]) + " " + original[lang])
        return {**reply, "question_scope": "active"}
    batches = value["batches"] if aggregate or ranking or reminder else []
    records = [(batch, store.view(db, row, batch["id"], include_contractors=False)["summary"]) for batch in batches]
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


def _earnings_totals(db, row, period, timezone_name):
    cards = db.execute("SELECT id, contractor_id FROM settlement_batches WHERE session_id=?", (row["id"],)).fetchall()
    return earnings.summarize(store.session_events(db, row["id"]), cards, period, _local_now(timezone_name))


def earnings_dashboard(token, period, timezone_name=None):
    with open_session(token) as (db, row):
        return _earnings_totals(db, row, period, timezone_name)


def _search_records(db, row, value, text, timezone_name):
    intent = search.intent(text, value["lang"])
    if intent is None:
        return False
    draft = value["dialog"]
    if intent[0] == "pending" and not draft.get("mode"):
        named = contractors.request(text)
        if named and named[0] == "balance":
            return False
    active = row["active_batch"]
    if intent[0] == "latest":
        if draft.get("mode") and not (draft.get("paused") and value["batch"]):
            reply = dialog.strings(lambda lang: search.phrase("draft_open", lang))
        elif value["batches"]:
            card = value["batches"][0]
            active, draft = card["id"], {"role": "worker"}
            reply = dialog.strings(lambda lang: search.phrase("opened", lang, card=card["number"]),
                                   show_cards=True, search_cards=None)
        else:
            reply = dialog.strings(lambda lang: search.phrase("empty", lang))
    else:
        events = store.session_events(db, row["id"])
        records = [(card, reconcile(events[card["id"]])) for card in value["batches"]]
        reply = search.results(records, intent, _local_now(timezone_name))
    store.set_state(db, row, draft, reply, active)
    return True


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
        next_draft, reply = dialog.voice_back(draft, summary)
        if draft.get("contractor_id") and next_draft.get("ask") == "contractor_name":
            return contractor_flow.start(next_draft)
        return next_draft, reply
    if command == "new" and not draft.get("mode"):
        next_draft, _ = dialog.begin("new", draft, summary)
        return contractor_flow.start(next_draft)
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


def _contractor_answer(db, row, value, yes):
    draft = value["dialog"]
    if not yes:
        cleared = {key: item for key, item in draft.items() if key not in {
            "proposal_id", "readback", "contractor_candidate", "contractor_options",
        }}
        next_draft, reply = contractor_flow.start(cleared)
    else:
        candidate = draft["contractor_candidate"]
        profile = candidate if candidate.get("id") else store.save_contractor(
            db, row["id"], candidate["name"], candidate["identifier"],
        )
        next_draft, reply = contractor_flow.named_job(draft, profile, value["summary"])
        store.commit(db, row, draft, reply, None, [])
    _apply(db, row, value, next_draft, reply, [])


def _contractor_target(db, row, value, profile, intent, amount, lang, today, method, batch_id=None):
    if intent not in {"payment", "acceptance"}:
        reply = contractor_flow.ledger_reply(profile, accepted_balance=intent == "balance")
        store.set_state(db, row, {"role": "worker"}, reply, row["active_batch"])
        return
    cards = [card for card in value["batches"] if card["contractor_id"] == profile["id"]]
    if not cards:
        reply = contractor_flow.prompt("no_cards", name=profile["display_name"])
        store.set_state(db, row, {"role": "worker"}, reply, row["active_batch"])
        return
    if batch_id:
        card = next((card for card in cards if card["id"] == batch_id), None)
        if not card:
            raise HTTPException(409, "Choose a card belonging to this contractor")
    elif len(cards) == 1:
        card = cards[0]
    else:
        options = [{"id": card["id"], "number": card["number"]} for card in cards]
        numbers = ", ".join(str(card["number"]) for card in options)
        reply = dialog.strings(lambda local: contractor_flow.phrase("choose_payment_card", local, name=profile["display_name"]) +
                               " " + numbers, contractor_scope=profile["id"])
        draft = {"mode": "contractor_payment", "role": "worker", "ask": "payment_card", "intent": intent,
                 "payment_cards": options, "contractor_id": profile["id"], "amount": amount, "input_method": method}
        store.set_state(db, row, draft, reply, row["active_batch"])
        return
    target = store.view(db, row, card["id"], include_contractors=False)
    draft, reply = contractor_flow.card_draft(profile, card, intent, amount, lang, target["summary"], today, method)
    store.set_state(db, row, draft, reply, card["id"])


def _contractor_turn(db, row, value, text, today, method, allow_agreement):
    draft, lang, profiles = value["dialog"], value["lang"], value["contractors"]
    words = normalize(text, lang)
    if lang == "en" and not draft.get("mode") and " ".join(words) in {"new work", "new job", "start new work", "start a new job"}:
        next_draft, _ = dialog.begin("new", draft, value["summary"])
        next_draft, reply = contractor_flow.start(next_draft)
        _apply(db, row, value, next_draft, reply, [])
        return True
    name_correction = bool(set(words) & {"change", "correct", "మార్చాలి", "మార్చండి", "बदलिए", "बदलना", "गलत"} and
                           set(words) & {"name", "పేరు", "नाम"})
    if (stage := draft.get("contractor_stage")):
        if set(words) & {"cancel", "రద్దు", "रद्द"}:
            next_draft, reply = dialog.begin("cancel", draft, value["summary"])
        elif stage == "confirm":
            if allow_agreement and (yes := dialog.agreement(" ".join(words), lang)) is not None:
                _contractor_answer(db, row, value, yes)
                return True
            if draft["contractor_candidate"].get("id") and set(words) & {"new", "కొత్త", "नया"}:
                next_draft = {**draft, "contractor_stage": "identifier", "ask": "contractor_identifier"}
                next_draft.pop("proposal_id", None)
                next_draft.pop("readback", None)
                reply = contractor_flow.prompt("identify_contractor")
            elif name_correction:
                _contractor_answer(db, row, value, False)
                return True
            else:
                next_draft, reply = draft, dialog.retry_prompt("confirm_retry", draft)
        else:
            next_draft, reply = contractor_flow.identify(draft, profiles, text, lang)
            if next_draft.get("proposal_id"):
                next_draft["input_method"] = method
        _apply(db, row, value, next_draft, reply, [])
        return True
    if draft.get("mode") == "job" and draft.get("new_batch") and draft.get("proposal_id") and name_correction:
        cleared = {key: item for key, item in draft.items() if key not in {"proposal_id", "readback", "changes"}}
        next_draft, reply = contractor_flow.start(cleared)
        _apply(db, row, value, next_draft, reply, [])
        return True
    if draft.get("mode") == "job" and draft.get("ask") == "contractor_name":
        if (name := contractors.spoken_name(text, lang)) and contractors.candidates(profiles, name, fuzzy=False):
            next_draft, reply = contractor_flow.identify({**draft, "contractor_stage": "name"}, profiles, text, lang)
            _apply(db, row, value, next_draft, reply, [])
            return True
    if draft.get("mode") == "contractor_payment":
        if set(words) & {"cancel", "రద్దు", "रद्द"}:
            store.set_state(db, row, {"role": "worker"}, dialog.prompt("cancelled"), row["active_batch"])
        else:
            numbers = numbers_in(" ".join(words), lang=lang)
            card = next((card for card in draft["payment_cards"] if len(numbers) == 1 and card["number"] == numbers[0][0]), None)
            if card:
                profile = next(p for p in profiles if p["id"] == draft["contractor_id"])
                _contractor_target(db, row, value, profile, draft.get("intent", "payment"), draft["amount"], lang, today, draft["input_method"], card["id"])
            else:
                store.set_state(db, row, draft, value["reply"], row["active_batch"])
        return True
    if draft.get("mode") == "contractor_find":
        if set(words) & {"cancel", "రద్దు", "रद्द"}:
            store.set_state(db, row, {"role": "worker"}, dialog.prompt("cancelled"), row["active_batch"])
        elif profile := contractor_flow.select_profile(draft, profiles, text, lang):
            _contractor_target(db, row, value, profile, draft["intent"], draft["amount"], lang, today, draft["input_method"])
        else:
            store.set_state(db, row, draft, value["reply"], row["active_batch"])
        return True
    request = contractors.request(text)
    if not request or (draft.get("mode") and not (draft.get("ask") == "payment" and request[0] == "payment")):
        return False
    intent, name, amount = request
    if intent == "all":
        store.set_state(db, row, draft, contractor_flow.all_reply(profiles), row["active_batch"])
    else:
        matches = contractors.candidates(profiles, name, fuzzy=False) or contractors.candidates(profiles, name)
        if not name:
            matches = profiles
        if name and len(matches) == 1:
            _contractor_target(db, row, value, matches[0], intent, amount, lang, today, method)
        else:
            pending = {"mode": "contractor_find", "role": "worker", "ask": "contractor_choice",
                       "intent": intent, "amount": amount, "input_method": method}
            pending, reply = contractor_flow.choose(pending, matches)
            pending.pop("contractor_stage", None)
            store.set_state(db, row, pending, reply, row["active_batch"])
    return True


def turn(token, revision, *, audio=None, sample=False, text=None, timezone_name=None, guided=False, lifecycle=False):
    today = local_today(timezone_name)
    with open_session(token) as (db, row):
        _check(row, revision)
        value = store.view(db, row)
    lang, draft = value["lang"], value["dialog"]
    method = "text"
    allow_agreement = True
    name_recognition = None
    if audio is not None or sample:
        if sample:
            audio = _render_example(value)
        if draft.get("proposal_id"):
            grammar = "SETTLEMENT_CONFIRM"
        elif draft.get("ask") in {"deduction", "payment"}:
            grammar = "SETTLEMENT_AMOUNT"
        elif draft.get("ask") in {"completed", "delivered", "accepted", "pending", "disputed"}:
            grammar = "SETTLEMENT_NUMBER"
        elif draft.get("ask") in {"contractor_name", "contractor_identifier", "contractor_choice", "reason"}:
            grammar = "SETTLEMENT_DESCRIPTION"
        elif sample or draft.get("ask") != "description":
            grammar = "SETTLEMENT"
        else:
            grammar = "SETTLEMENT_DESCRIPTION"
        # Exact yes/no can finish in one recognition pass. Unknown or longer speech
        # still reaches the general grammar and cannot authorize a confirmation.
        if draft.get("ask") in NAME_FIELDS and not sample:
            name_recognition = stt.recognize_name(
                audio, lang=lang, saved_names=[contractors.name_key(p["name"]) for p in value["contractors"]],
                spelling=draft.get("ask") == "contractor_spelling",
            )
            text = name_recognition.text
        elif grammar == "SETTLEMENT_CONFIRM":
            text = stt.transcribe(audio, grammar, lang=lang)
            if dialog.agreement(text, lang) is None:
                restricted = text
                if lang == "en":
                    text = stt.transcribe(audio, "SETTLEMENT_DESCRIPTION", lang=lang)
                    expected = dialog.agreement(" ".join(word for word in restricted.split() if word != "[unk]"), lang)
                    allow_agreement = expected is not None and expected == dialog.agreement(text, lang)
                else:
                    text = stt.transcribe(audio, "SETTLEMENT", lang=lang)
                    allow_agreement = False
                if lang != "en" and (draft.get("contractor_stage") == "confirm" or draft.get("mode") == "job" and draft.get("new_batch")):
                    free = stt.transcribe(audio, "SETTLEMENT_DESCRIPTION", lang=lang)
                    if draft.get("contractor_stage") == "confirm" or not text or set(normalize(free, lang)) & {"name", "పేరు", "नाम"}:
                        text = free or text
        elif draft.get("ask") in {"contractor_name", "contractor_identifier", "contractor_choice"}:
            text = stt.transcribe(audio, grammar, lang=lang)
            if draft.get("contractor_options") and not contractor_flow.select_profile(draft, value["contractors"], text, lang):
                choice = stt.transcribe(audio, "SETTLEMENT_NUMBER", lang=lang)
                if is_piece_count(choice, lang):
                    text = choice
            if not text:
                control = stt.transcribe(audio, "SETTLEMENT", lang=lang)
                control_words = set((TERMS[lang]["skip"] + " " + TERMS[lang]["cancel"]).split())
                if set(normalize(control, lang)) <= control_words:
                    text = control
        elif draft.get("lifecycle") and draft.get("ask") in {"reason", "source", "review"}:
            text = stt.transcribe(audio, "SETTLEMENT_CONFIRM" if draft["ask"] == "review" else "SETTLEMENT_DESCRIPTION", lang=lang)
        elif lang == "en":
            free = stt.transcribe(audio, "SETTLEMENT_DESCRIPTION", lang=lang)
            named_or_question = (contractors.request(free) or schedule.intent(free, lang) or earnings.intent(free, lang) or search.intent(free, lang)
                                 or _question_intent(free, lang, None) or _statement_command(free))
            workflow_control = draft.get("lifecycle") and (
                _workflow_control(free, lang) or _voice_navigation(free, lang)
                or " ".join(normalize(free, lang)) in WORKFLOW_UNKNOWN
            )
            text = free if named_or_question or workflow_control or grammar == "SETTLEMENT_DESCRIPTION" else stt.transcribe(audio, grammar, lang=lang) or free
        else:
            general = stt.transcribe(audio, "SETTLEMENT", lang=lang)
            prior_scope = (value["reply"] or {}).get("question_scope")
            general_words = set(normalize(general, lang))
            control_words = set((TERMS[lang]["skip"] + " " + TERMS[lang]["cancel"]).split())
            control = bool(general_words and general_words <= control_words)
            workflow_control = draft.get("lifecycle") and (
                _workflow_control(general, lang) or " ".join(normalize(general, lang)) in WORKFLOW_UNKNOWN
            )
            interrupt = (schedule.intent(general, lang) or earnings.intent(general, lang) or search.intent(general, lang) or _question_intent(general, lang, prior_scope) or dialog.is_replacement(general, lang)
                         or control or workflow_control or (guided and _voice_navigation(general, lang)))
            text = general if interrupt or grammar == "SETTLEMENT" else stt.transcribe(audio, grammar, lang=lang)
            if value["contractors"] and not sample and (
                not draft.get("mode") and grammar == "SETTLEMENT" or draft.get("ask") == "payment"
            ):
                free = stt.transcribe(audio, "SETTLEMENT_DESCRIPTION", lang=lang)
                general_search = search.intent(text, lang)
                if contractors.request(free) or schedule.intent(free, lang) or earnings.intent(free, lang) or (search.intent(free, lang) and
                    not (general_search and general_search[0] == "owed")):
                    text = free
        if name_recognition is None and draft.get("lifecycle") and (not text or "[unk]" in text):
            free = stt.transcribe(audio, "SETTLEMENT_DESCRIPTION", lang=lang)
            text = free or text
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
        if name_input := _contractor_name_input(value, text or "", method, name_recognition):
            _apply(db, row, value, *name_input, [])
            return {**_present(store.view(db, store.session(db, token))), "heard": text}
        if not draft.get("proposal_id") and not draft.get("contractor_stage") and (query := schedule.intent(text or "", lang)):
            data = _reminder_dashboard(db, row, value["batches"], today)
            reply = schedule.readback(data, query, today)
            _apply(db, row, value, draft, reply, [])
            return {**_present(store.view(db, store.session(db, token))), "heard": text}
        if not draft.get("proposal_id") and not draft.get("contractor_stage") and (period := earnings.intent(text or "", lang)):
            reply = earnings.readback(_earnings_totals(db, row, period, timezone_name))
            _apply(db, row, value, draft, reply, [])
            return {**_present(store.view(db, store.session(db, token))), "heard": text}
        if (not draft.get("proposal_id") and not draft.get("contractor_stage")
                and draft.get("mode") not in {"contractor_find", "contractor_payment"}
                and _search_records(db, row, value, text or "", timezone_name)):
            return {**_present(store.view(db, store.session(db, token))), "heard": text}
        if _workflow_voice(db, row, value, text or "", method, allow_agreement, lifecycle) or _contractor_turn(
            db, row, value, text or "", today, method, allow_agreement
        ):
            return {**_present(store.view(db, store.session(db, token))), "heard": text}
        share_command = _statement_command(" ".join(normalize(text or "", lang)))
        if share_command and not draft.get("mode") and value["batch"]:
            reply = _settlement_readback(value, "slip")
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
            if normalized.startswith(("पर्ची नंबर ", "చీటీ నంబర్ ", "open card ", "card ")) or guided and normalized.startswith(("पर्ची ", "చీటీ ")) and bool(numbers_in(normalized, lang=lang)):
                found = numbers_in(normalized, lang=lang)
                target = next((b for b in value["batches"] if len(found) == 1 and b["number"] == found[0][0]), None)
                if target and lifecycle:
                    selected = store.view(db, row, target["id"])
                    selected["dialog"] = {"role": "worker"}
                    _workflow_action(db, {**row, "active_batch": target["id"]}, selected, "workflow_next")
                    return _present(store.view(db, store.session(db, token)))
                reply = dialog.prompt("ready" if target else "saved_missing")
                if target and guided:
                    card_summary = dialog.summary_reply(store.view(db, row, target["id"], include_contractors=False)["summary"])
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
        utterance = text or ""
        if not draft.get("mode") and value["batch"]:
            cues, _, _, words = extract(utterance, lang, None, None, today)
            if "payment" in cues and numbers_in(" ".join(normalize(utterance, lang)), lang=lang) and not cues & {"fix", "deduction", "accepted"} and not dialog.is_replacement(utterance, lang):
                draft, _ = _start_payment(value)
        next_draft, reply, changes = dialog.turn(utterance, lang, draft, value["summary"], datetime.now(IST).date(), method,
                                                 allow_agreement=allow_agreement)
        _apply(db, row, value, next_draft, reply, changes, guided=guided)
        return {**_present(store.view(db, store.session(db, token))), "heard": text}


def _start_payment(value):
    current = value["dialog"]
    if current.get("mode") or not value["batch"]:
        return dialog.begin("payment", current, value["summary"])
    draft, reply = dialog.begin("payment", {"role": "worker"}, value["summary"])
    batch = value["batch"]
    if batch["contractor_name"]:
        context = contractor_flow.prompt("payment_for", name=batch["contractor_name"], number=batch["number"])
    else:
        context = dialog.prompt("question_card", card=batch["number"])
    return {**draft, "card_context": context}, dialog.strings(lambda lang: f"{context[lang]} {reply[lang]}")


def action(token, revision, command, batch=None, timezone_name=None):
    with open_session(token) as (db, row):
        _check(row, revision)
        value = store.view(db, row)
        if command == "earnings":
            if batch not in {"today", "week", "month", "all"}:
                raise HTTPException(422, "Choose an earnings period")
            reply = earnings.readback(_earnings_totals(db, row, batch, timezone_name))
            _apply(db, row, value, value["dialog"], reply, [])
        elif command in {"spell_contractor", "repeat_contractor"}:
            current = value["dialog"]
            if current.get("paused") or (current.get("ask") not in NAME_FIELDS and current.get("contractor_stage") != "confirm"):
                raise HTTPException(409, "Open the contractor name prompt first")
            next_draft, reply = _name_prompt(current, spell=command == "spell_contractor")
            _apply(db, row, value, next_draft, reply, [])
        elif command.startswith("workflow_") and command != "workflow_open":
            _workflow_action(db, row, value, command, batch)
        elif command == "new_work":
            draft, reply = dialog.begin("new", value["dialog"], value["summary"])
            if not value["dialog"].get("mode"):
                draft, reply = contractor_flow.start(draft)
            _apply(db, row, value, draft, reply, [])
        elif command == "payment":
            draft, reply = _start_payment(value)
            _apply(db, row, value, draft, reply, [])
        elif command == "open_contractor":
            if value["dialog"].get("mode"):
                raise HTTPException(409, "Finish or cancel the current draft first")
            profile = next((p for p in value["contractors"] if p["id"] == batch), None)
            if not profile:
                raise HTTPException(404, "Contractor not found")
            store.set_state(db, row, {"role": "worker"}, contractor_flow.ledger_reply(profile), row["active_batch"])
        elif command in {"select", "workflow_open"}:
            if value["dialog"].get("mode") and not (command == "workflow_open" and value["dialog"].get("paused") and value["batch"]):
                raise HTTPException(409, "Finish or cancel the current draft first")
            if not batch or all(b["id"] != batch for b in value["batches"]):
                raise HTTPException(404, "Batch not found")
            if command == "workflow_open" and batch == row["active_batch"] and value["dialog"].get("paused"):
                _workflow_action(db, row, value, "workflow_next")
            elif command == "workflow_open":
                selected = store.view(db, row, batch)
                selected["dialog"] = {"role": "worker"}
                selected_row = {**row, "active_batch": batch}
                _workflow_action(db, selected_row, selected, "workflow_next")
            else:
                store.set_state(db, row, {"role": "worker"}, dialog.prompt("ready"), batch)
        elif command == "voice_help":
            draft = value["dialog"]
            ask = draft.get("ask")
            follow = draft.get("readback") or (dialog.prompt(ask) if ask in dialog.COPY else value["reply"] if ask else None)
            reply = dialog.prompt("voice_menu")
            if draft.get("lifecycle"):
                _workflow_action(db, row, value, "workflow_next" if draft.get("paused") else "workflow_step", draft["lifecycle"])
                return _present(store.view(db, store.session(db, token)))
            if follow:
                reply = dialog.strings(lambda lang: dialog.phrase("voice_menu", lang) + " " + follow[lang])
            _apply(db, row, value, draft, reply, [])
        elif command == "reminders":
            reply = _record_question(db, row, value, "reminder", local_today(timezone_name))
            _apply(db, row, value, value["dialog"], reply, [])
        elif command == "undo":
            next_draft, reply = dialog.undo_correction(value["dialog"], value["summary"])
            _apply(db, row, value, next_draft, reply, [])
        elif command in {"edit_quantity", "edit_rate", "edit_contractor_name"}:
            draft = value["dialog"]
            field = command.removeprefix("edit_")
            if draft.get("mode") != "job" or not draft.get("proposal_id") or (field == "contractor_name" and not draft.get("new_batch")):
                raise HTTPException(409, "A job confirmation is required")
            if draft.get("contractor_stage") == "confirm":
                if field != "contractor_name":
                    raise HTTPException(409, "Confirm the contractor first")
                _contractor_answer(db, row, value, False)
                return _present(store.view(db, store.session(db, token)))
            if field == "contractor_name" and draft.get("contractor_id"):
                next_draft, reply = contractor_flow.start({key: item for key, item in draft.items()
                                                           if key not in {"proposal_id", "readback", "changes"}})
            else:
                next_draft, reply = dialog.edit_job_field(draft, field, value["summary"])
            _apply(db, row, value, next_draft, reply, [])
        else:
            next_draft, reply = dialog.begin(command, value["dialog"], value["summary"])
            if command in {"summary", "slip"} and not value["dialog"].get("mode"):
                reply = _settlement_readback(value, reply.get("destination"))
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
        if value["dialog"].get("paused"):
            raise HTTPException(409, "Resume this work before confirming")
        if value["dialog"].get("contractor_stage") == "confirm":
            _contractor_answer(db, row, value, yes)
            return _present(store.view(db, store.session(db, token)))
        if not yes and not value["dialog"].get("draft_correction") and value["dialog"].get("lifecycle") == "job":
            draft, reply = dialog.voice_back(value["dialog"], value["summary"])
            changes = []
        elif not yes and not value["dialog"].get("draft_correction") and value["dialog"].get("lifecycle") in workflow.ORDERS:
            draft, reply = workflow.revisit(value["dialog"], value)
            changes = []
        else:
            draft, reply, changes = dialog.answer(value["dialog"], yes)
        _apply(db, row, value, draft, reply, changes)
        return _present(store.view(db, store.session(db, token)))


def slip(token, batch=None):
    value = state(token, batch)
    if value["batch"] is None:
        raise HTTPException(404, "Record a job card first")
    return {"batch": value["batch"], "summary": value["summary"], "lang": value["lang"], "revision": value["revision"],
            "generated_at": timestamp(), "readback": _settlement_readback(value)}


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
