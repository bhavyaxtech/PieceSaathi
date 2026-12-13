"""Read assignment and payment reminders from their independent ledger dates."""
from datetime import timedelta
import re

from . import dialog
from .domain import reconcile
from .language import normalize, spoken_date

VOICE = {
    "en": (r"\b(?:work|assignments?|jobs?)\b.*\b(?:due|deadlines?)\b|\bupcoming work\b",
           r"\bwho (?:needs? to|has to|should) pay me\b|\bpending contractor payments?\b",
           r"\boverdue\b.*\bpayments?\b|\bpayments?\b.*\boverdue\b", r"\btomorrow\b", r"\btoday\b"),
    "hi": (r"(?:काम|पर्ची).*(?:कब देना|देना है|जमा|समय सीमा|कल तक|आज तक)|(?:कल|आज) कौन सा काम",
           r"(?:किसे|किसको|कौन).*(?:मुझे|मेरे).*(?:भुगतान|पैसे|देने)",
           r"भुगतान.*(?:समय निकल|तारीख बीत)|(?:कौन से|किन) भुगतान.*(?:देर|देरी)|(?:देर|देरी).*भुगतान", r"कल", r"आज"),
    "te": (r"(?:పని|పనులు).*(?:ఇవ్వాలి|అప్పగించాలి|గడువు)|(?:రేపు|ఈరోజు) ఏ పని",
           r"(?:ఎవరు|ఎవరెవరు).*(?:చెల్లించాలి|నాకు డబ్బు ఇవ్వాలి)",
           r"చెల్లింపు.*(?:గడువు దాట|ఆలస్యం)|(?:ఆలస్యమైన|గడువు దాటిన).*చెల్లింపులు", r"రేపు", r"ఈరోజు|ఇవాళ"),
}

COPY = {
    "work_empty": ("No unfinished assignments are due in that period.", "उस अवधि में कोई अधूरा काम जमा नहीं करना है।", "ఆ సమయంలో అప్పగించాల్సిన అసంపూర్తి పనులు లేవు."),
    "work": ("Job card {card}. {name}. {pieces} pieces still to hand over. Work due {date}.",
             "पर्ची {card}। {name}। {pieces} पीस सौंपने बाकी हैं। काम देने की तारीख {date}।",
             "పని చీటీ {card}. {name}. ఇంకా {pieces} పీసులు అప్పగించాలి. పని గడువు {date}."),
    "payment_empty": ("There are no pending payments with a recorded balance.", "दर्ज हिसाब में कोई बकाया भुगतान नहीं है।", "నమోదైన లెక్కలో బాకీ చెల్లింపులు లేవు."),
    "overdue_empty": ("No outstanding payments have a recorded payment date that has passed.", "किसी बकाया भुगतान की दर्ज तारीख अभी नहीं बीती है।", "బాకీ చెల్లింపుల్లో నమోదు చేసిన చెల్లింపు తేదీ దాటినవి లేవు."),
    "accepted": ("{name}, job card {card}. {amount} due for accepted work.", "{name}, पर्ची {card}। मंज़ूर काम का {amount} बाकी है।", "{name}, పని చీటీ {card}. అంగీకరించిన పనికి {amount} రావాలి."),
    "worker": ("{name}, job card {card}. The worker’s record shows {amount} outstanding. Acceptance is unconfirmed.",
               "{name}, पर्ची {card}। कामगार के हिसाब में {amount} बाकी है। मंज़ूरी की पुष्टि बाकी है।",
               "{name}, పని చీటీ {card}. పనివారి లెక్క ప్రకారం {amount} రావాలి. అంగీకారం ఇంకా నమోదు కాలేదు."),
    "undated": ("No payment due date recorded.", "भुगतान की तारीख दर्ज नहीं है।", "చెల్లింపు తేదీ నమోదు కాలేదు."),
    "dated": ("Payment due {date}.", "भुगतान की तारीख {date}।", "చెల్లింపు తేదీ {date}."),
    "overdue": ("Payment date {date} has passed.", "भुगतान की तारीख {date} बीत गई है।", "చెల్లింపు తేదీ {date} దాటింది."),
    "unnamed": ("Unnamed contractor", "बिना नाम का ठेकेदार", "పేరు నమోదు చేయని కాంట్రాక్టర్"),
    "greeting": ("Hello {name},", "नमस्ते {name},", "నమస్కారం {name} గారు,"),
    "message_accepted": ("A gentle reminder about job card #{card}. My records show {amount} is still due for the accepted work.",
                         "काम की पर्ची #{card} की याद दिलाना चाहती हूँ। मेरे हिसाब से मंज़ूर काम का {amount} बाकी है।",
                         "పని చీటీ #{card} గురించి చిన్న గుర్తు. నా లెక్క ప్రకారం అంగీకరించిన పనికి ఇంకా {amount} రావాలి."),
    "message_worker": ("A quick check on job card #{card}. My work record shows {amount} outstanding. Could you confirm the accepted work and amount?",
                       "पर्ची #{card} के बारे में पूछना था। मेरे काम के हिसाब में {amount} बाकी है। क्या आप मंज़ूर काम और रकम की पुष्टि कर सकते हैं?",
                       "పని చీటీ #{card} గురించి అడుగుతున్నాను. నా లెక్క ప్రకారం {amount} రావాలి. అంగీకరించిన పని, మొత్తాన్ని నిర్ధారించగలరా?"),
    "message_due": ("The payment date I have recorded is {date}.", "मेरे हिसाब में भुगतान की तारीख {date} दर्ज है।", "నా లెక్కలో చెల్లింపు తేదీ {date} అని ఉంది."),
    "signoff": ("Could you please let me know when I can expect payment? Thank you.",
                "कृपया बताइए भुगतान कब तक मिल सकता है। धन्यवाद।",
                "దయచేసి చెల్లింపు ఎప్పుడు అందుతుందో చెప్పగలరా? ధన్యవాదాలు."),
}


def phrase(key, lang, **values):
    return COPY[key][("en", "hi", "te").index(lang)].format(**values)


def intent(text, lang):
    words = " ".join(normalize(text, lang))
    work, payments, overdue, tomorrow, today = VOICE[lang]
    if re.search(overdue, words):
        return "overdue"
    if re.search(payments, words):
        return "payments"
    if re.search(work, words):
        return "tomorrow" if re.search(tomorrow, words) else "today" if re.search(today, words) else "work"
    return None


def dashboard(cards, events, today):
    work, payments = [], []
    day = today.isoformat()
    for card in cards:
        summary = reconcile(events.get(card["id"], []))
        terms = summary["terms"]
        due = terms.get("due")
        remaining = (terms.get("quantity") or 0) - (summary["handover"] or 0)
        if due and due >= day and remaining > 0:
            work.append({**card, "work_due": due, "remaining_pieces": remaining})
        amounts = summary["payment_summary"]
        accepted = amounts["balance"]
        balance = amounts["completed_balance"] if accepted is None else accepted
        if balance is not None and balance > 0:
            due = card["payment_due"]
            status = "undated" if not due else "overdue" if due < day else "due_today" if due == day else "upcoming"
            payments.append({**card, "balance": balance, "basis": "worker" if accepted is None else "accepted", "status": status})
    return {"work": sorted(work, key=lambda card: card["work_due"]),
            "payments": sorted(payments, key=lambda card: (card["payment_due"] is None, card["payment_due"] or "", card["number"]))}


def readback(data, query, today):
    if query in {"work", "tomorrow", "today"}:
        target = (today + timedelta(days=query == "tomorrow")).isoformat()
        cards = [card for card in data["work"] if query == "work" or card["work_due"] == target]
        if not cards:
            return dialog.strings(lambda lang: phrase("work_empty", lang))
        return dialog.strings(lambda lang: " ".join(
            phrase("work", lang, card=card["number"], name=card["contractor_name"] or phrase("unnamed", lang),
                   pieces=card["remaining_pieces"], date=spoken_date(card["work_due"], lang)) for card in cards
        ))
    cards = [card for card in data["payments"] if query != "overdue" or card["status"] == "overdue"]
    if not cards:
        return dialog.strings(lambda lang: phrase("overdue_empty" if query == "overdue" else "payment_empty", lang))

    def render(lang):
        parts = []
        for card in cards:
            parts.append(phrase(card["basis"], lang, name=card["contractor_name"] or phrase("unnamed", lang),
                                card=card["number"], amount=dialog._total_money(card["balance"], lang)))
            due = card["payment_due"]
            parts.append(phrase("overdue" if card["status"] == "overdue" else "dated", lang, date=spoken_date(due, lang))
                         if due else phrase("undated", lang))
        return " ".join(parts)

    return dialog.strings(render)


def message(card, lang):
    name = card["contractor_name_en"] if lang == "en" else card["contractor_name"]
    parts = [phrase("greeting", lang, name=name), phrase("message_" + card["basis"], lang,
             card=card["number"], amount=dialog._total_money(card["balance"], lang))]
    if due := card["payment_due"]:
        parts.append(phrase("message_due", lang, date=due if lang == "en" else spoken_date(due, lang)))
    return "\n\n".join([*parts, phrase("signoff", lang)])
