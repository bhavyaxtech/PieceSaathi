"""Period totals for confirmed ledger records."""
import re
from typing import Literal

from . import dialog
from .domain import current_events, reconcile
from .language import normalize, number
from .periods import date_range, event_date

Period = Literal["today", "week", "month", "all"]
METRIC_KINDS = {"job", "handover", "assessment", "payment"}

VOICE = {
    "en": (r"\b(?:earnings (?:dashboard|summary|overview)|dashboard|(?:show|read|hear|summarise|summarize) (?:me )?(?:my )?earnings)\b",
           {"today": r"\btoday\b", "week": r"\b(?:this week|weekly)\b", "month": r"\b(?:this month|monthly)\b"}),
    "hi": (r"कमाई का (?:सारांश|डैशबोर्ड|हिसाब)|कमाई (?:दिखा|सुनाइ)|आय का सारांश|डैशबोर्ड",
           {"today": r"आज", "week": r"इस (?:हफ्ते|हफ़्ते|सप्ताह)|साप्ताहिक", "month": r"इस महीने|मासिक"}),
    "te": (r"సంపాదన (?:సారాంశం|లెక్క|చూపించు)|ఆదాయ (?:సారాంశం|లెక్క)|డాష్\s?బోర్డ్",
           {"today": r"ఈరోజు|ఇవాళ", "week": r"ఈ వారం|వారపు", "month": r"ఈ నెల|నెలవారీ"}),
}

LABELS = {
    "en": ({"today": "Today", "week": "This week", "month": "This month", "all": "All time"},
           ("Completed work value", "Contractor-accepted work value", "Payments received",
            "Outstanding for accepted work", "Pending work value", "Active contractors"), "unknown"),
    "hi": ({"today": "आज", "week": "इस हफ्ते", "month": "इस महीने", "all": "अब तक"},
           ("पूरे किए काम की कीमत", "ठेकेदार के मंज़ूर काम की कीमत", "मिला भुगतान",
            "मंज़ूर काम का बकाया", "बाकी काम की कीमत", "सक्रिय ठेकेदार"), "पता नहीं"),
    "te": ({"today": "ఈరోజు", "week": "ఈ వారం", "month": "ఈ నెల", "all": "ఇప్పటివరకు"},
           ("పూర్తి చేసిన పని విలువ", "కాంట్రాక్టర్ అంగీకరించిన పని విలువ", "అందిన చెల్లింపులు",
            "అంగీకరించిన పనికి బాకీ", "పెండింగ్ పని విలువ", "యాక్టివ్ కాంట్రాక్టర్లు"), "తెలియదు"),
}


def intent(text, lang):
    words = " ".join(normalize(text, lang))
    request, periods = VOICE[lang]
    if re.search(request, words):
        return next((key for key, pattern in periods.items() if re.search(pattern, words)), "all")
    return None


def summarize(events_by_card, cards, period: Period, now):
    start, end = date_range(now.date(), period)
    completed = accepted = received = pending = outstanding = 0
    has_acceptance = False
    contractors = set()
    for card in cards:
        events = events_by_card.get(card["id"], [])
        by_id = {event["id"]: event for event in events}
        relevant = [
            event for event in current_events(events).values()
            if event["kind"] in METRIC_KINDS and start <= event_date(event, by_id, now.tzinfo) < end
        ]
        if not relevant:
            continue
        if card["contractor_id"]:
            contractors.add(card["contractor_id"])
        totals = reconcile(events)["payment_summary"]
        kinds = {event["kind"] for event in relevant}
        if "handover" in kinds:
            completed += totals["completed"] or 0
        if "assessment" in kinds:
            accepted += totals["accepted"] or 0
            pending += totals["pending"] or 0
            if totals["balance"] is not None:
                has_acceptance = True
                outstanding += totals["balance"]
        received += sum(event["data"]["payment_paise"] for event in relevant if event["kind"] == "payment")
    return {"period": period, "completed": completed, "accepted": accepted, "received": received,
            "outstanding": outstanding if has_acceptance else None, "pending": pending,
            "active_contractors": len(contractors)}


def readback(totals):
    def render(lang):
        periods, labels, unknown = LABELS[lang]
        values = [totals[key] for key in ("completed", "accepted", "received", "outstanding", "pending")]
        amounts = [unknown if value is None else dialog._total_money(value, lang) for value in values]
        amounts.append(number(totals["active_contractors"], lang))
        return ". ".join([periods[totals["period"]], *(f"{label}: {amount}" for label, amount in zip(labels, amounts))]) + "."

    return dialog.strings(render, earnings=totals)
