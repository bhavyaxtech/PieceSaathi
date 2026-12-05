from dataclasses import asdict
import re
from uuid import uuid4

from .domain import MAX_RUPEES, Change, count_check, current_events
from .language import SPOKEN_LABELS, TERMS, extract, is_piece_count, money, normalize, number, spoken_date

COPY = {
    "welcome": ("Say the number of pieces and the rate for a new job.", "नए काम के लिए पीस और प्रति पीस की दर बताइए।", "కొత్త పని కోసం పీసుల సంఖ్య, పీసు ధర చెప్పండి."),
    "quantity": ("How many pieces were assigned?", "काम के कितने पीस मिले?", "పని కోసం ఎన్ని పీసులు ఇచ్చారు?"),
    "rate": ("How much per piece?", "एक पीस का कितना?", "ఒక్కో పీసుకు ఎంత?"),
    "due": ("When is it due? Say a day or say skip.", "काम कब देना है? दिन बताइए या कहिए छोड़ें।", "పని ఎప్పుడు ఇవ్వాలి? రోజు చెప్పండి లేదా వదిలేయండి అనండి."),
    "description": ("Say a short work description or say skip.", "काम का नाम बोलिए या कहिए छोड़ें।", "పని పేరు చెప్పండి లేదా వదిలేయండి అనండి."),
    "delivered": ("How many pieces did you hand over?", "आपने कितने पीस सौंपे?", "పూర్తి చేసి అప్పగించిన పీసులు ఎన్ని?"),
    "accepted": ("How many pieces were accepted?", "कितने पीस मंजूर हुए?", "ఎన్ని పీసులు అంగీకరించారు?"),
    "pending": ("How many pieces are pending? Say zero if none or say skip if unknown.", "कितने पीस बाकी हैं? कोई नहीं तो शून्य, पता नहीं तो कहिए छोड़ें।", "ఇంకా తేలని పీసులు ఎన్ని? ఏవీ లేకపోతే సున్నా అనండి. తెలియకపోతే వదిలేయండి అనండి."),
    "remaining": ("What about the other {count} pieces? How many are still pending?", "बाकी {count} पीस में से कितने अभी बाकी हैं?", "మిగిలిన {count} పీసుల్లో ఇంకా తేలనివి ఎన్ని?"),
    "disputed": ("How many pieces are disputed?", "कितने पीस पर विवाद है?", "ఎన్ని పీసులు వివాదంలో ఉన్నాయి?"),
    "deduction": ("What deduction was reported? Say zero if there was none, or skip if unknown.", "कितनी कटौती बताई गई? नहीं हुई तो शून्य, पता नहीं तो छोड़ें।", "ఎంత కోత చెప్పారు? కోత లేకపోతే సున్నా, తెలియకపోతే వదిలేయండి అనండి."),
    "payment": ("How much did you actually receive?", "आपको वास्तव में कितने रुपये मिले?", "మీకు నిజంగా ఎంత డబ్బు అందింది?"),
    "review": ("Do you agree with the deduction or dispute it?", "क्या आप कटौती से सहमत हैं या यह गलत है?", "కోతకు ఒప్పుకుంటున్నారా లేదా అది తప్పా?"),
    "ready": ("Say what you want to record, or ask for the settlement.", "जो दर्ज करना है वह बताइए, या हिसाब पूछिए।", "ఏది నమోదు చేయాలో చెప్పండి. లెక్క వినాలంటే లెక్క వివరించండి అని అడగండి."),
    "repeat": ("I couldn’t hear that clearly. {prompt}", "साफ़ सुनाई नहीं दिया। {prompt}", "స్పష్టంగా వినిపించలేదు. {prompt}"),
    "repeat_count": ("I didn’t hear a count. Say the number followed by ‘pieces’, for example ‘ten pieces’. {prompt}", "गिनती सुनाई नहीं दी। संख्या के साथ ‘पीस’ बोलिए, जैसे ‘दस पीस’। {prompt}", "పీసుల సంఖ్య వినిపించలేదు. సంఖ్యతో పాటు ‘పీసులు’ అని చెప్పండి. ఉదాహరణకు ‘పది పీసులు’. {prompt}"),
    "limit": ("Say a smaller whole number. {prompt}", "छोटी पूरी संख्या बताइए। {prompt}", "చిన్న పూర్ణ సంఖ్య చెప్పండి. {prompt}"),
    "switch": ("{role}. {prompt}", "{role}। {prompt}", "{role}. {prompt}"),
    "finish": ("Please confirm or cancel the current entry first.", "पहले इस बात की पुष्टि करें या दर्ज करना रद्द करें।", "ముందు ఈ నమోదును నిర్ధారించండి లేదా రద్దు చేయండి."),
    "confirm_retry": ("Please say yes or no again, or repeat the field you want to correct.", "फिर से हाँ जी या नहीं कहिए, या जो बदलना है वह बताइए।", "మళ్లీ అవును లేదా కాదు అనండి, లేదా ఏ వివరాన్ని మార్చాలో చెప్పండి."),
    "worker_only": ("Switch to the worker’s account for that entry.", "यह दर्ज करने के लिए कामगार की तरफ जाएँ।", "దాన్ని నమోదు చేయడానికి పనివారి లెక్కకు మారండి."),
    "other_only": ("Choose the contractor or register account first.", "पहले ठेकेदार या उसके रजिस्टर की तरफ जाएँ।", "ముందు కాంట్రాక్టర్ లేదా రిజిస్టర్ లెక్కను ఎంచుకోండి."),
    "same_role": ("Switch to the original reporting role to correct this account.", "सुधार के लिए उसी तरफ जाएँ जहाँ से यह दर्ज हुआ था।", "సరిచేయడానికి మొదట నమోదు చేసిన వైపుకు మారండి."),
    "missing_deduction": ("There is no reported deduction to review yet.", "अभी समीक्षा के लिए कोई कटौती दर्ज नहीं है।", "సమీక్షించడానికి ఇంకా కోత నమోదు కాలేదు."),
    "cancelled": ("Draft cancelled. The record is unchanged.", "मसौदा रद्द हुआ। हिसाब पहले जैसा है।", "ముసాయిదా రద్దయింది. లెక్క మారలేదు."),
    "saved": ("Saved. You can ask what is still open.", "दर्ज हो गया। पूछिए, क्या बाकी है?", "నమోదైంది. ఇంకా ఏమి తేలాల్సి ఉందో అడగవచ్చు."),
    "card_saved": ("Job card #{number} saved", "काम की पर्ची #{number} दर्ज हो गई", "పని చీటీ #{number} సేవ్ అయింది"),
    "missing_work": ("Work assignment or handover is still missing.", "काम का विवरण या सौंपे गए पीस अभी दर्ज नहीं हैं।", "పని వివరాలు లేదా అప్పగించిన పీసులు ఇంకా నమోదు కాలేదు."),
    "missing_other": ("The contractor’s accepted count is missing.", "ठेकेदार की तरफ से मंजूर पीस की संख्या दर्ज नहीं है।", "కాంట్రాక్టర్ అంగీకరించిన పీసుల సంఖ్య ఇంకా నమోదు కాలేదు."),
    "count_assignment": ("The job card says {recorded} pieces. The contractor reported {reported} pieces. Check how many pieces the worker actually handed over.", "काम की पर्ची में {recorded} पीस हैं। ठेकेदार के हिसाब में {reported} पीस हैं। जाँचें कि कामगार ने कितने पीस सौंपे।", "పని చీటీలో {recorded} పీసులు ఉన్నాయి. కాంట్రాక్టర్ లెక్కలో {reported} పీసులు ఉన్నాయి. పనివారు ఎన్ని పీసులు అప్పగించారో చూసుకోండి."),
    "count_handover": ("The worker recorded handing over {recorded} pieces. The contractor reported {reported} pieces. Please check both counts.", "कामगार ने {recorded} पीस सौंपने की बात दर्ज की है। ठेकेदार के हिसाब में {reported} पीस हैं। दोनों गिनतियाँ जाँचें।", "పనివారు అప్పగించినవి {recorded} పీసులు. కాంట్రాక్టర్ లెక్కలో {reported} పీసులు ఉన్నాయి. రెండు లెక్కలు చూసుకోండి."),
    "count_short": ("{count} handed-over pieces have no status in that account.", "सौंपे गए {count} पीस की स्थिति उस हिसाब में दर्ज नहीं है।", "అప్పగించిన {count} పీసుల స్థితి ఆ లెక్కలో నమోదు కాలేదు."),
    "count_over": ("That account lists {count} more pieces than the worker recorded handing over.", "उस हिसाब में कामगार की सौंपी गई गिनती से {count} पीस ज़्यादा हैं।", "ఆ లెక్కలో పనివారు అప్పగించిన సంఖ్య కంటే {count} పీసులు ఎక్కువగా ఉన్నాయి."),
    "unclassified": ("{count} pieces still need a status.", "{count} पीस की स्थिति अभी साफ़ नहीं है।", "{count} పీసుల స్థితి ఇంకా తెలియదు."),
    "unknown_deduction": ("The contractor’s deduction amount is unknown.", "ठेकेदार की कटौती की रकम अभी पता नहीं है।", "కాంట్రాక్టర్ కోత మొత్తం ఇంకా తెలియదు."),
    "payment_unknown": ("No receipt has been confirmed.", "रकम मिलने की पुष्टि अभी नहीं हुई।", "డబ్బు అందిందని ఇంకా నిర్ధారించలేదు."),
    "payment_total": ("You confirmed receiving {amount}.", "आपने {amount} मिलने की पुष्टि की।", "మీకు {amount} అందాయని నిర్ధారించారు."),
    "expected": ("Expected if all pieces are accepted: {amount}.", "सारे पीस मंजूर हों तो {amount}।", "అన్ని పీసులు అంగీకరిస్తే {amount}."),
    "contractor_net": ("The contractor’s account comes to {amount}.", "ठेकेदार के हिसाब में {amount} हैं।", "కాంట్రాక్టర్ లెక్క ప్రకారం {amount}."),
    "ask_confirm": ("Save this? Say yes or no.", "दर्ज कर दूँ? हाँ जी, या नहीं कहिए।", "నమోదు చేయనా? అవును లేదా కాదు అని చెప్పండి."),
    "ask_confirm_report": ("Say yes to save this as the reported count, or say no to discard it and check the numbers.", "यह बताई गई गिनती दर्ज करने के लिए हाँ कहिए। फिर से जाँचने के लिए नहीं कहिए।", "చెప్పిన లెక్కను నమోదు చేయాలంటే అవును అనండి. మళ్లీ చూసుకోవాలంటే కాదు అనండి."),
    "whole_only": ("Please give a non-negative whole amount or count. Nothing was saved.", "पूरी संख्या बताइए। कोई ऋणात्मक संख्या नहीं। कुछ दर्ज नहीं हुआ।", "రుణ సంఖ్య లేకుండా పూర్ణ సంఖ్య చెప్పండి. ఏదీ నమోదు కాలేదు."),
    "amend": ("Change {old} to {new}.", "पहले {old}, अब {new}।", "ముందు {old}, ఇప్పుడు {new}."),
}

LABELS = {
    "worker": ("Worker account", "कामगार की तरफ", "పనివారి లెక్క"),
    "contractor": ("Spoken in contractor mode", "ठेकेदार की तरफ से बोला गया", "కాంట్రాక్టర్ వైపు చెప్పినది"),
    "register": ("Reported by the worker from the register", "कामगार ने रजिस्टर से बताया", "పనివారు రిజిస్టర్ నుంచి చెప్పినది"),
    "quantity": ("assigned", "काम के पीस", "పని పీసులు"), "rate": ("per piece", "प्रति पीस", "పీసుకు"),
    "due": ("due date", "देने की तारीख", "ఇవ్వాల్సిన తేదీ"), "description": ("work", "काम", "పని"),
    "delivered": ("handed over", "सौंपे गए पीस", "పూర్తి చేసిన పీసులు"), "accepted": ("accepted", "मंजूर पीस", "అంగీకరించిన పీసులు"),
    "pending": ("pending pieces", "बाकी पीस", "ఇంకా తేలని పీసులు"), "disputed": ("disputed pieces", "विवाद वाले पीस", "వివాదంలో ఉన్న పీసులు"),
    "deduction": ("reported deduction", "बताई गई कटौती", "చెప్పిన కోత"), "payment": ("payment received", "मिली रकम", "అందిన డబ్బు"),
    "open": ("awaiting review", "जाँच बाकी", "ఇంకా పరిశీలించాలి"), "agreed": ("agreed", "सहमति दर्ज", "అంగీకారం నమోదు"),
    "disputed_status": ("disputed", "असहमति दर्ज", "అసమ్మతి నమోదు"),
}
REQUIRED = {"job": ("quantity", "rate"), "handover": ("delivered",), "assessment": ("accepted", "pending"),
            "deduction": ("deduction",), "payment": ("payment",), "review": ("review",)}
CONTRACTOR_MODES = {"assessment", "deduction"}
PIECE_FIELDS = {"quantity", "delivered", "accepted", "pending", "disputed"}


def phrase(key, lang, **values):
    return (COPY[key] if key in COPY else LABELS[key])[("en", "hi", "te").index(lang)].format(**values)


def strings(render, **extra):
    return {"en": render("en"), "hi": render("hi"), "te": render("te"), **extra}


def label(key, lang):
    return LABELS[key][("en", "hi", "te").index(lang)]


def prompt(key, **values):
    return strings(lambda lang: phrase(key, lang, **values))


def retry_prompt(key, draft):
    readback = draft.get("readback")
    if not readback:
        return prompt(key)
    return strings(lambda lang: f"{phrase(key, lang)} {readback[lang]}")


def guided_count(role, summary):
    if role == "worker":
        if not summary["terms"]:
            return "job", "quantity"
        if summary["handover"] is None:
            return "handover", "delivered"
    elif summary["handover"] is not None and summary["accepted"] is None:
        return "assessment", "accepted"
    return None


def field_text(key, value, lang):
    if key == "due" and lang != "en":
        return spoken_date(value, lang)
    if key in {"rate", "deduction", "payment"}:
        return f"₹{value:,}" if lang == "en" else money(value * 100, lang)
    if isinstance(value, int):
        return str(value) if lang == "en" else number(value, lang)
    return value


def count_warning(check, lang):
    return phrase(f'count_{check["basis"]}', lang,
                  recorded=field_text("quantity", check["recorded"], lang),
                  reported=field_text("quantity", check["reported"], lang))


def summary_reply(summary, destination=None):
    def render(lang):
        def qty(value):
            return field_text("quantity", value, lang)

        def cash(paise):
            amount = field_text("payment", abs(paise) // 100, lang)
            if paise >= 0:
                return amount
            return {"en": "minus ", "hi": "ऋण ", "te": "మైనస్ "}[lang] + amount

        parts = []
        if summary["handover"] is None:
            parts.append(phrase("missing_work", lang))
        else:
            parts.append(f'{label("delivered", lang)}: {qty(summary["handover"])}.')
        if summary["accepted"] is None:
            parts.append(phrase("missing_other", lang))
        else:
            accepted = qty(summary["accepted"])
            if summary["accepted_paise"] is not None:
                accepted = f'{accepted}, {cash(summary["accepted_paise"])}'
            parts.append(f'{label("accepted", lang)}: {accepted}.')
        for key in ("pending", "disputed"):
            if summary[key] is not None and summary[f"{key}_paise"] is not None:
                parts.append(f'{label(key, lang)}: {qty(summary[key])}, {cash(summary[f"{key}_paise"])}.')
        if check := summary["count_check"]:
            parts.append(count_warning(check, lang))
            if check["basis"] == "handover":
                excess = check["reported"] - check["recorded"]
                parts.append(phrase("count_over", lang, count=qty(excess)))
        elif summary["unclassified"]:
            parts.append(phrase("count_short", lang, count=qty(summary["unclassified"])))
        if summary["expected_paise"] is not None:
            parts.append(phrase("expected", lang, amount=cash(summary["expected_paise"])))
        if summary["deduction_paise"] is not None:
            status = summary["deduction_status"]
            status = "disputed_status" if status == "disputed" else status
            parts.append(f'{label("deduction", lang)}: {cash(summary["deduction_paise"])}. {phrase(status, lang)}.')
        elif summary["accepted"] is not None:
            parts.append(phrase("unknown_deduction", lang))
        if summary["contractor_net_paise"] is not None:
            parts.append(phrase("contractor_net", lang, amount=cash(summary["contractor_net_paise"])))
        if summary["received_paise"] is None:
            parts.append(phrase("payment_unknown", lang))
        else:
            parts.append(phrase("payment_total", lang, amount=cash(summary["received_paise"])))
        return " ".join(parts)

    return strings(render, destination=destination)


def _existing(summary, kind):
    return next((e for e in reversed(tuple(current_events(summary["events"]).values())) if e["kind"] == kind), None)


def _state(mode, role, fields, *, new_batch=False, correction=False):
    return {"mode": mode, "role": role, "fields": fields, "new_batch": new_batch, "correction": correction}


def begin(command, dialog, summary):
    role = dialog.get("role", "worker")
    if command == "cancel":
        return {"role": role}, prompt("cancelled")
    if dialog.get("mode"):
        return dialog, retry_prompt("finish", dialog)
    if command == "summary" or command == "slip":
        return dialog, summary_reply(summary, "slip" if command == "slip" and summary["terms"] else None)
    if command in LABELS and command in {"worker", "contractor", "register"}:
        next_prompt = "ready"
        if summary["terms"]:
            if command == "worker" and summary["handover"] is None:
                next_prompt = "delivered"
            elif command in {"contractor", "register"} and summary["accepted"] is None:
                next_prompt = "accepted"
        return {"role": command}, strings(lambda lang: phrase("switch", lang, role=phrase(command, lang), prompt=phrase(next_prompt, lang)))
    if command not in REQUIRED and command != "new":
        return dialog, prompt("ready")
    if command == "new":
        role = "worker"
    new = command == "new" or not summary["terms"]
    mode = "job" if command == "new" else command
    if mode != "job" and new:
        return dialog, prompt("welcome")
    if mode not in CONTRACTOR_MODES and role != "worker":
        return dialog, prompt("worker_only")
    if mode in CONTRACTOR_MODES and role == "worker":
        return dialog, prompt("other_only")
    if mode == "review" and not _existing(summary, "deduction"):
        return dialog, prompt("missing_deduction")
    return _ask(_state(mode, role, {}, new_batch=new), REQUIRED[mode][0], summary)


def edit_job_field(draft, field, summary):
    fields = {key: value for key, value in draft["fields"].items() if key != field}
    pending = {"proposal_id", "changes", "readback"}
    revised = {key: value for key, value in draft.items() if key not in pending}
    return _ask({**revised, "fields": fields, "editing_job_field": True}, field, summary)


def _ask(draft, key, summary):
    draft = {**draft, "ask": key}
    if key == "pending" and draft.get("correction") and summary["handover"] is not None:
        fields = draft["fields"]
        remaining = summary["handover"] - fields.get("accepted", 0) - (fields.get("disputed") or 0)
        if 0 < remaining <= MAX_RUPEES:
            return draft, strings(lambda lang: phrase("remaining", lang, count=field_text("quantity", remaining, lang)))
    return draft, prompt(key)


def _changes(draft, summary):
    f, mode, role = draft["fields"], draft["mode"], draft["role"]
    result = []

    def add(kind, data, replace=True):
        if not draft["new_batch"] and replace:
            old = _existing(summary, kind)
        else:
            old = None
        if old and old["data"] == data and old["role"] == role:
            return
        result.append(Change(kind, role, data, old["id"] if old else None))

    if mode == "job":
        add("job", {"quantity": f["quantity"], "rate_paise": f["rate"] * 100,
                    "due": f.get("due"), "description": f.get("description")})
    elif mode == "handover":
        add(mode, {"delivered": f["delivered"]})
    elif mode == "assessment":
        add(mode, {key: f.get(key) for key in ("accepted", "pending", "disputed")})
        if f.get("deduction") is not None:
            add("deduction", {"deduction_paise": f["deduction"] * 100})
    elif mode == "deduction" and f["deduction"] is not None:
        add(mode, {"deduction_paise": f["deduction"] * 100})
    elif mode == "payment":
        add(mode, {"payment_paise": f["payment"] * 100}, draft["correction"])
    elif mode == "review":
        add(mode, {"status": f["review"], "deduction_id": _existing(summary, "deduction")["id"]})
    return result


def _proposal(draft, summary, method):
    changes = _changes(draft, summary)
    if not changes:
        return {"role": draft["role"]}, prompt("ready")
    assessment = next((event.data for event in changes if event.kind == "assessment"), {})
    check = count_check(summary["terms"].get("quantity"), summary["handover"], assessment)

    def render(lang):
        facts = []
        keys = {"rate_paise": "rate", "deduction_paise": "deduction", "payment_paise": "payment"}
        for event in changes:
            old = next((item["data"] for item in summary["events"] if item["id"] == event.replaces), {})
            for key, value in event.data.items():
                if value is None or key == "deduction_id":
                    continue
                if key == "status":
                    facts.append(phrase("disputed_status" if value == "disputed" else value, lang))
                    continue
                field = keys.get(key, key)
                display = field_text(field, value // 100 if key in keys else value, lang)
                previous = old.get(key)
                if previous is not None and previous != value:
                    previous = field_text(field, previous // 100 if key in keys else previous, lang)
                    display = phrase("amend", lang, old=previous, new=display)
                facts.append(f"{label(field, lang)}: {display}")
        readback = ". ".join([phrase(draft["role"], lang), *facts])
        if check:
            return f'{readback}. {count_warning(check, lang)} {phrase("ask_confirm_report", lang)}'
        return f'{readback}. {phrase("ask_confirm", lang)}'

    readback = strings(render)
    return {**draft, "ask": None, "proposal_id": uuid4().hex, "input_method": method,
            "changes": [asdict(change) for change in changes], "readback": readback}, readback


def answer(dialog, yes):
    role = dialog.get("role", "worker")
    if not dialog.get("proposal_id"):
        return dialog, prompt("ready"), []
    return {"role": role}, prompt("saved" if yes else "cancelled"), [Change(**c) for c in dialog["changes"]] if yes else []


def agreement(text, lang):
    words = set(text.split())
    if words and words <= set(TERMS[lang]["none"].split()):
        return False
    if words and words <= set(TERMS[lang]["yes"].split()):
        return True
    return None


def turn(text, lang, dialog, summary, today, method, *, allow_agreement=True):
    role = dialog.get("role", "worker")
    mode, ask = dialog.get("mode"), dialog.get("ask")
    if not mode and (spoken_label := SPOKEN_LABELS[lang].get(" ".join(normalize(text, lang)))):
        return (*begin(spoken_label, dialog, summary), [])
    cues, _, _, words = extract(text, lang, None, None, today)
    if "cancel" in cues:
        return (*begin("cancel", dialog, summary), [])
    if ask != "description" and ("unsupported_number" in cues or re.search(r"(?:^|\s)[-−]\d|\d\.\d", text)):
        return dialog, retry_prompt("whole_only", dialog), []
    role_words = ({"रजिस्टर": "register", "रजिस्‍टर": "register", "ठेकेदार": "contractor", "कामगार": "worker"} if lang == "hi" else
                  {"రిజిస్టర్": "register", "పుస్తకం": "register", "కాంట్రాక్టర్": "contractor", "పనివారు": "worker", "పనివారి": "worker"})
    named_role = next((value for word, value in role_words.items() if word in words), None)
    if named_role and not mode and not cues & {"query", "fix", "handover", "payment", "accepted", "deduction", "quantity"}:
        return (*begin(named_role, dialog, summary), [])
    if dialog.get("proposal_id"):
        if allow_agreement and (yes := agreement(" ".join(words), lang)) is not None:
            return answer(dialog, yes)
        if not cues & {"fix", "none"}:
            return dialog, retry_prompt("confirm_retry", dialog), []
        dialog = {key: value for key, value in dialog.items() if key not in {"proposal_id", "changes", "readback"}}

    if ("query" in cues and not (cues & {"fix", "agreement", "deduction", "accepted", "handover", "payment", "rate"})
            and not mode):
        slip = bool(words & ({"पर्ची", "पर्चा"} if lang == "hi" else {"చీటీ", "చిట్టీ"}))
        return (*begin("slip" if slip and summary["terms"] else "summary", dialog, summary), [])
    if not mode:
        correction = "fix" in cues
        count_step = guided_count(role, summary)
        if count_step and not words:
            return dialog, strings(lambda local: phrase("repeat_count", local, prompt=phrase(count_step[1], local))), []
        if ("agreement" in cues or "disputed" in cues or correction) and "deduction" in cues and role == "worker":
            mode = "review"
        elif cues & {"accepted", "pending", "disputed"}:
            mode = "assessment"
        elif "deduction" in cues:
            mode = "deduction"
        elif "payment" in cues:
            mode = "payment"
        elif count_step and is_piece_count(text, lang):
            mode, ask = count_step
        elif (cues & {"handover", "all"} or role == "worker" and summary["terms"] and summary["handover"] is None
              and "quantity" in cues and not cues & {"job", "rate", "money"}):
            mode = "handover"
        elif cues & {"job", "quantity", "rate"} or not summary["terms"] and words:
            mode = "job"
        else:
            return dialog, prompt("ready" if summary["terms"] else "welcome"), []
        new_batch = mode == "job" and (not summary["terms"] or bool(words & {"नया", "नई", "కొత్త"}) and not correction)
        if mode != "job" and not summary["terms"]:
            return dialog, prompt("welcome"), []
        if mode in CONTRACTOR_MODES and role == "worker":
            return dialog, prompt("other_only"), []
        if mode not in CONTRACTOR_MODES and role != "worker":
            return dialog, prompt("worker_only"), []
        if mode == "review" and not _existing(summary, "deduction"):
            return dialog, prompt("missing_deduction"), []
        previous = _existing(summary, mode) if correction and not new_batch else None
        if previous and previous["role"] != role:
            return dialog, prompt("same_role"), []
        old = dict(previous["data"]) if previous and mode in {"job", "assessment"} else {}
        if "rate_paise" in old:
            old["rate"] = old.pop("rate_paise") // 100
        dialog = _state(mode, role, old, new_batch=new_batch, correction=correction)

    cues, incoming, issues, _ = extract(text, lang, mode, ask, today)
    if dialog.get("editing_job_field"):
        incoming = {key: value for key, value in incoming.items() if key == ask}
        issues = {key for key in issues if key == ask}
    fields = dict(dialog["fields"])
    if dialog["correction"] and mode == "assessment" and incoming.get("accepted", fields.get("accepted")) != fields.get("accepted") and "pending" not in incoming:
        fields.pop("pending", None)
    if dialog["correction"] and mode == "assessment" and "accepted" in cues and "accepted" not in incoming:
        fields.pop("accepted", None)
        fields.pop("pending", None)
    if mode == "review":
        if "fix" in cues or "disputed" in cues or "none" in cues:
            incoming["review"] = "disputed"
        elif "agreement" in cues or "yes" in cues:
            incoming["review"] = "agreed"
    if incoming.pop("all", False):
        incoming["delivered"] = summary["terms"]["quantity"]
    if "skip" in cues and ask in {"due", "description", "pending", "deduction"}:
        incoming[ask] = None
    if mode in CONTRACTOR_MODES:
        by_kind = {kind: _existing(summary, kind) for kind in ("assessment", "deduction")}
        for kind, touched in (("assessment", mode == "assessment"), ("deduction", mode == "deduction" or "deduction" in incoming)):
            if touched and by_kind[kind] and by_kind[kind]["role"] != role:
                return dialog, prompt("same_role"), []
    for key in issues:
        fields.pop(key, None)
    fields.update(incoming)
    dialog = {**dialog, "fields": fields}
    for key, value in fields.items():
        if type(value) is int and (not 0 <= value <= MAX_RUPEES or value == 0 and key in {"quantity", "rate", "payment"}):
            fields.pop(key)
            next_state, question = _ask(dialog, key, summary)
            return next_state, strings(lambda local: phrase("limit", local, prompt=question[local])), []
    targets = list(REQUIRED[mode])
    if mode == "job" and not dialog["correction"]:
        targets += ["due", "description"]
    elif mode == "job" and ("due" in issues or ask == "due"):
        targets.append("due")
    elif mode == "assessment" and "deduction" in cues and "deduction" not in fields:
        targets.append("deduction")
    for key in targets:
        if key not in fields:
            next_state, question = _ask(dialog, key, summary)
            if key == ask and not incoming:
                retry = "repeat_count" if key in PIECE_FIELDS else "repeat"
                question = strings(lambda local: phrase(retry, local, prompt=question[local]))
            return next_state, question, []
    rate = fields.get("rate", (summary["terms"].get("rate_paise") or 0) // 100)
    quantities = [fields.get(key) or 0 for key in ("quantity", "delivered", "accepted", "pending", "disputed")]
    if mode == "job" and not dialog["new_batch"]:
        quantities += [summary[key] or 0 for key in ("handover", "accepted", "pending", "disputed")]
    if rate * max(quantities) > MAX_RUPEES:
        key = "rate" if mode == "job" else next(k for k in ("delivered", "accepted", "pending", "disputed") if (fields.get(k) or 0) == max(quantities))
        fields.pop(key, None)
        next_state, question = _ask(dialog, key, summary)
        return next_state, strings(lambda local: phrase("limit", local, prompt=question[local])), []
    previous_payment = _existing(summary, "payment") if mode == "payment" and dialog["correction"] else None
    total_before = (summary.get("received_paise") or 0) - (previous_payment["data"]["payment_paise"] if previous_payment else 0)
    if mode == "payment" and total_before + fields["payment"] * 100 > MAX_RUPEES * 100:
        fields.pop("payment")
        next_state, question = _ask(dialog, "payment", summary)
        return next_state, strings(lambda local: phrase("limit", local, prompt=question[local])), []
    dialog.pop("editing_job_field", None)
    return (*_proposal(dialog, summary, method), [])
