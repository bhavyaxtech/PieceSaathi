"""Sequential prompts built on the settlement ledger and confirmation flow."""
import re

from ..nlu.numbers import numbers_in
from . import contractor_flow, dialog
from .domain import MAX_RUPEES
from .language import normalize

STEPS = ("contractor", "job", "handover", "assessment", "deduction", "payment", "summary", "slip")
COPY = {
    "completed": ("How many pieces have you actually completed so far?", "अब तक आपने कितने पीस पूरे किए?", "ఇప్పటివరకు మీరు ఎన్ని పీసులు పూర్తి చేశారు?"),
    "delivered": ("How many of those pieces have you handed over so far?", "उनमें से अब तक कितने पीस सौंपे?", "వాటిలో ఇప్పటివరకు ఎన్ని పీసులు అప్పగించారు?"),
    "source": ("Did the contractor tell you the count, or did you read it in the register? Say contractor or register.", "गिनती ठेकेदार ने बताई या आपने रजिस्टर में देखी? ठेकेदार या रजिस्टर कहिए।", "లెక్క కాంట్రాక్టర్ చెప్పారా, రిజిస్టర్‌లో చూశారా? కాంట్రాక్టర్ లేదా రిజిస్టర్ అని చెప్పండి."),
    "accepted": ("How many pieces did the contractor accept? Say unknown if you’re still waiting for their count.", "ठेकेदार ने कितने पीस मंज़ूर किए? गिनती का इंतज़ार है तो पता नहीं कहिए।", "కాంట్రాక్టర్ ఎన్ని పీసులు అంగీకరించారు? ఇంకా లెక్క తెలియకపోతే తెలియదు అనండి."),
    "pending": ("How many handed-over pieces are still pending acceptance? Say zero if none.", "सौंपे गए पीस में से कितने मंज़ूरी के लिए बाकी हैं? कोई नहीं तो शून्य कहिए।", "అప్పగించిన వాటిలో ఇంకా ఎన్ని పీసులు అంగీకరించాలి? ఏవీ లేకపోతే సున్నా అనండి."),
    "disputed": ("How many pieces are disputed? Say zero if none.", "कितने पीस पर विवाद है? कोई नहीं तो शून्य कहिए।", "ఎన్ని పీసులపై వివాదం ఉంది? ఏవీ లేకపోతే సున్నా అనండి."),
    "deduction": ("How many rupees did the contractor deduct? Say none if there was no deduction.", "ठेकेदार ने कितने रुपये काटे? कटौती नहीं हुई तो नहीं कहिए।", "కాంట్రాక్టర్ ఎన్ని రూపాయలు కోశారు? కోత లేకపోతే లేదు అనండి."),
    "reason": ("Why did the contractor make that deduction?", "ठेकेदार ने यह कटौती क्यों की?", "కాంట్రాక్టర్ ఎందుకు కోత పెట్టారు?"),
    "review": ("Do you agree with this deduction? Say yes or no.", "क्या आप इस कटौती से सहमत हैं? हाँ या नहीं कहिए।", "ఈ కోతకు మీరు ఒప్పుకుంటున్నారా? అవును లేదా కాదు అనండి."),
    "payment": ("How many rupees have you received in this payment? Say zero if you haven’t received anything yet.", "इस बार कितने रुपये मिले? अभी कुछ नहीं मिला तो शून्य कहिए।", "ఈసారి ఎన్ని రూపాయలు అందాయి? ఇంకా ఏమీ అందకపోతే సున్నా అనండి."),
    "summary": ("Say statement or press Continue to see the work statement. You can also record another payment.", "काम का हिसाब खोलने के लिए पर्ची कहिए या आगे दबाइए। आप अगला भुगतान भी दर्ज कर सकते हैं।", "పని లెక్క చూడడానికి చీటీ అని చెప్పండి లేదా కొనసాగించండి నొక్కండి. మరో చెల్లింపును కూడా నమోదు చేయవచ్చు."),
    "paused": ("Your confirmed work is saved. Choose Resume when you’re ready.", "पुष्टि किया गया काम सुरक्षित है। तैयार होने पर फिर शुरू करें।", "ధృవీకరించిన పని సేవ్ అయింది. సిద్ధమైనప్పుడు కొనసాగించండి."),
    "different_card": ("I couldn’t match that contractor to this card. Say the amount or count for this card, or open the other contractor’s card.", "वह ठेकेदार इस पर्ची से मेल नहीं खाता। इस पर्ची की रकम या गिनती बताइए, या दूसरे ठेकेदार की पर्ची खोलिए।", "ఆ కాంట్రాక్టర్ ఈ చీటీకి సరిపోలలేదు. ఈ చీటీకి సంబంధించిన మొత్తం లేదా సంఖ్య చెప్పండి, లేదా మరో కాంట్రాక్టర్ చీటీ తెరవండి."),
    "count_limit": ("The handover can’t exceed completed work. How many pieces did you hand over?", "सौंपे गए पीस पूरे किए गए पीस से ज़्यादा नहीं हो सकते। कितने पीस सौंपे?", "పూర్తి చేసిన వాటికంటే ఎక్కువ పీసులు అప్పగించలేరు. ఎన్ని అప్పగించారు?"),
    "total_counts": ("These counts exceed the handover. Check how many pieces are disputed, or say go back to correct the earlier counts.", "ये गिनतियाँ सौंपे गए पीस से ज़्यादा हैं। विवाद वाले पीस जाँचें या पिछली गिनती सुधारने के लिए पीछे कहिए।", "ఈ లెక్క అప్పగించిన పీసుల కంటే ఎక్కువగా ఉంది. వివాదం ఉన్న పీసుల సంఖ్య చూడండి లేదా ముందు లెక్క మార్చడానికి వెనక్కి అనండి."),
}


def prompt(key):
    return dialog.strings(lambda lang: COPY[key][("en", "hi", "te").index(lang)])


def join(first, second, **extra):
    return dialog.strings(lambda lang: f"{first[lang]} {second[lang]}", **extra)


def progress(value):
    s = value["summary"]
    p = s["payment_summary"]
    draft = value["dialog"]
    kinds = {event["kind"] for event in s["events"]}
    reviewed = (value["batch"] or {}).get("workflow_reviewed", 0)
    done = [key for key, complete in (
        ("contractor", bool((value["batch"] or {}).get("contractor_name") or draft.get("contractor_id"))),
        ("job", bool(s["terms"])),
        ("handover", s["completed"] is not None and bool(s["handover"])),
        ("assessment", s["accepted"] is not None),
        ("deduction", s["deduction_paise"] == 0 or s["deduction_status"] in {"agreed", "disputed"}),
        ("payment", s["received_paise"] is not None or "payment_check" in kinds),
        ("summary", reviewed >= 1),
        ("slip", reviewed >= 2),
    ) if complete]
    if not s["terms"]:
        status = None
    elif s["completed"] is None or s["completed"] == 0:
        status = "assigned"
    elif not s["handover"] or s["handover"] < s["terms"]["quantity"] and s["accepted"] is not None:
        status = "in_progress"
    elif s["accepted"] is None:
        status = "awaiting_acceptance" if s["assessment_role"] else "handed_over"
    elif any((s["pending"], s["disputed"], s["unclassified"], s["count_conflict"], p["disputed_deduction"],
              s["deduction_status"] == "open" and bool(s["deduction_paise"]))):
        status = "awaiting_acceptance"
    elif p["balance"] or p["completed_balance"]:
        status = "payment_pending"
    elif s["accepted"] == s["completed"] == s["handover"] and "payment" in done and "deduction" in done:
        status = "settled"
    else:
        status = "in_progress"
    if not s["terms"]:
        next_step = "contractor"
    elif s["completed"] is None or not s["handover"]:
        next_step = "handover"
    elif "assessment" not in done:
        next_step = "assessment"
    else:
        next_step = next((key for key in ("deduction", "payment", "summary", "slip") if key not in done), "slip")
    if "slip" in done:
        if status == "payment_pending":
            next_step = "payment"
        elif status == "in_progress":
            next_step = "handover"
        elif status == "awaiting_acceptance":
            next_step = "assessment"
    current = draft.get("lifecycle")
    if current == "job" and draft.get("contractor_stage"):
        current = "contractor"
    return {"current": current or next_step, "next": next_step, "done": done, "status": status,
            "paused": bool(draft.get("paused")), "active": bool(current and not draft.get("paused"))}


def start(value, step):
    s = value["summary"]
    if step in {"summary", "slip"}:
        return {"role": "worker", "lifecycle": step}, (
            join(dialog.discrepancy_reply(s, worker_balance=True), prompt("summary")) if step == "summary" else dialog.strings(lambda lang: {
                "en": "Your work statement is ready.", "hi": "आपके काम का हिसाब तैयार है।", "te": "మీ పని లెక్క సిద్ధంగా ఉంది.",
            }[lang]))
    if step == "job":
        draft, reply = dialog.begin("job", {"role": "worker"}, s)
        return {**draft, "lifecycle": step}, reply
    ask = {"handover": "completed", "assessment": "source" if not s["assessment_role"] else "accepted",
           "deduction": "deduction", "payment": "payment"}[step]
    role = (s["assessment_role"] or "register") if step == "assessment" else (
        s["deduction_role"] or s["assessment_role"] or "register") if step == "deduction" else "worker"
    draft = dialog._state(step, role, {})
    reply = prompt(ask)
    if step == "payment" and (card := value["batch"]):
        context = (contractor_flow.prompt("payment_for", name=card["contractor_name"], number=card["number"])
                   if card["contractor_name"] else dialog.prompt("question_card", card=card["number"]))
        draft["card_context"] = context
        reply = join(context, reply)
    return {**draft, "lifecycle": step, "ask": ask}, reply


ORDERS = {"handover": ("completed", "delivered"), "assessment": ("source", "accepted", "pending", "disputed"),
          "deduction": ("deduction", "reason", "review"), "payment": ("payment",)}


def revisit(draft, value, back=False):
    mode = draft.get("lifecycle")
    if mode == "job":
        return dialog.voice_back(draft, value["summary"])
    if mode not in ORDERS:
        return draft, value["reply"]
    order = ORDERS[mode]
    fields = dict(draft["fields"])
    key = draft.get("ask")
    if key is None:
        key = next((field for field in reversed(order) if field in fields), order[0])
    elif back and order.index(key) > 0:
        key = order[order.index(key) - 1]
    for field in order[order.index(key):]:
        fields.pop(field, None)
    cleaned = {name: val for name, val in draft.items() if name not in {"proposal_id", "changes", "readback", "draft_correction"}}
    return {**cleaned, "ask": key, "fields": fields}, prompt(key)


def turn(value, text, method, allow_agreement):
    s, lang, draft = value["summary"], value["lang"], value["dialog"]
    ask, mode = draft.get("ask"), draft["lifecycle"]
    if mode not in ORDERS:
        return None
    if draft.get("proposal_id"):
        decision = dialog.agreement(" ".join(normalize(text, lang)), lang)
        if allow_agreement and decision is not None:
            if decision:
                return dialog.answer(draft, True)
            next_draft, reply = revisit(draft, value)
            return next_draft, reply, []
        if update := dialog.draft_replacement(text, lang, draft, s, method):
            return update
        return draft, dialog.retry_prompt("confirm_retry", draft), []

    def retry(key=ask):
        return draft, prompt(key), []

    words = " ".join(normalize(text, lang))
    tokens = set(words.split())
    fields = dict(draft["fields"])
    role = draft["role"]
    order = ORDERS[mode]
    following = order[order.index(ask) + 1:]
    choice = dialog.agreement(words, lang)
    if ask == "source":
        if tokens & {"wait", "unknown", "skip", "తెలియదు", "बाद", "पता"}:
            fields["accepted"] = None
            following = ()
        elif tokens & {"register", "రిజిస్టర్", "పుస్తకం", "रजिस्टर"}:
            role = "register"
        elif tokens & {"contractor", "కాంట్రాక్టర్", "ठेकेदार"}:
            role = "contractor"
        else:
            return retry()
    elif ask == "reason":
        if not text.strip() or len(text) > 140:
            return retry()
        fields[ask] = text.strip()
    elif ask == "review":
        if choice is None:
            return retry()
        fields["deduction_decision"] = "agreed" if choice else "disputed"
    else:
        spans = numbers_in(words, lang=lang)
        if ask == "accepted" and tokens & {"unknown", "skip", "తెలియదు", "पता"} and not spans:
            fields[ask] = None
            following = ()
        else:
            if re.search(r"(?:^|\s)[-−]\d|\d[.,]\d", text) or len(spans) > 1:
                return retry()
            if len(spans) == 1:
                amount = spans[0][0]
            elif ask in {"payment", "deduction", "pending", "disputed"} and tokens & {
                "none", "no", "nothing", "లేదు", "లేవు", "కాదు", "नहीं", "कुछ", "शून्य", "సున్నా"
            }:
                amount = 0
            else:
                return retry()
            limit = MAX_RUPEES
            if ask in {"completed", "delivered", "accepted", "pending", "disputed"}:
                rate = s["terms"]["rate_paise"] // 100
                limit //= max(rate, 1)
            if ask == "payment":
                limit -= s["payment_summary"]["received"] // 100
                if amount == 0 and s["payment_summary"]["received"]:
                    return {"role": "worker", "lifecycle": "summary"}, join(dialog.discrepancy_reply(s, worker_balance=True), prompt("summary")), []
            if not 0 <= amount <= limit:
                return retry()
            if ask == "delivered" and amount > fields["completed"]:
                return retry("count_limit")
            if ask in {"accepted", "pending", "disputed"} and sum(fields.get(key) or 0 for key in ("accepted", "pending", "disputed")) + amount > (s["handover"] or 0):
                return retry("total_counts")
            fields[ask] = amount
            if ask == "deduction" and amount == 0:
                fields["deduction_decision"] = "agreed"
                following = ()
    revised = {**draft, "fields": fields, "role": role}
    if following:
        return {**revised, "ask": following[0]}, prompt(following[0]), []
    next_draft, reply = dialog._proposal(revised, s, method)
    if not next_draft.get("proposal_id"):
        next_draft, follow = start(value, STEPS[STEPS.index(mode) + 1])
        reply = join(reply, follow)
    return next_draft, reply, []
