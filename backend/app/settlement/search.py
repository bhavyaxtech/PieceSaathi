"""Read-only search over saved job cards and ledger events."""
import re

from . import dialog
from .domain import current_events
from .language import normalize
from .periods import date_range, event_date, local_date

WORDS = {
    "en": (
        r"\b(?:who|which contractors?)\b.*\b(?:owe\w*|owes|pay me)\b",
        r"\b(?:pending|unpaid|outstanding) (?:payments?|dues)\b",
        r"\b(?:last|latest|most recent) (?:job(?: card)?|work(?: card)?|card)\b",
        r"\b(?:earn\w*|earnings|made)\b",
        r"\b(?:work|jobs?|cards?|records?)\b",
        {"yesterday": r"\byesterday\b", "today": r"\btoday\b", "week": r"\bthis week\b", "last_week": r"\blast week\b"},
    ),
    "hi": (
        r"(?:कौन|किससे|किसके पास|किनसे).*(?:बकाया|बाकी|पैसे|भुगतान|देना)",
        r"(?:बाकी|बकाया|लंबित) (?:भुगतान|पैसे)|(?:भुगतान|पैसे) (?:बाकी|बकाया)",
        r"(?:आखिरी|आख़िरी|अंतिम|सबसे नई|पिछली|पिछला) (?:काम|पर्ची|जॉब कार्ड|कार्ड)",
        r"कमाई|कमाया|कमाए|कमाई हुई",
        r"काम|पर्ची|कार्ड|रिकॉर्ड|हिसाब",
        {"yesterday": r"कल|बीते दिन", "today": r"आज", "week": r"इस (?:हफ़्ते|हफ्ते|सप्ताह)", "last_week": r"पिछले (?:हफ़्ते|हफ्ते|सप्ताह)"},
    ),
    "te": (
        r"ఎవరి|ఎవరెవరి|ఎవరు",
        r"బాకీ (?:చెల్లింపులు|డబ్బులు)|పెండింగ్ (?:చెల్లింపులు|పేమెంట్లు)|రావాల్సిన (?:డబ్బు|డబ్బులు|చెల్లింపులు)",
        r"(?:చివరి|చివరిగా చేసిన|గత) (?:పని|చీటీ|జాబ్ కార్డ్)",
        r"సంపాదించ|సంపాదన|ఆదాయం",
        r"పని|చీటీ|లెక్క|రికార్డు",
        {"yesterday": r"నిన్న", "today": r"ఈరోజు|ఇవాళ", "week": r"ఈ వారం", "last_week": r"గత వారం|పోయిన వారం"},
    ),
}

COPY = {
    "opened": ("Opened job card {card}.", "काम की पर्ची {card} खोल दी।", "పని చీటీ {card} తెరిచాను."),
    "matches": ("Found {count} matching job cards.", "{count} काम की पर्चियाँ मिलीं।", "{count} పని చీటీలు దొరికాయి."),
    "empty": ("No matching saved job cards.", "मेल खाने वाली कोई सहेजी गई पर्ची नहीं मिली।", "సరిపోలే సేవ్ చేసిన పని చీటీలు లేవు."),
    "earnings": ("Recorded completed work for that period is worth {amount}.", "उस अवधि में दर्ज पूरे हुए काम की कीमत {amount} है।", "ఆ సమయంలో నమోదు చేసిన పూర్తయిన పని విలువ {amount}."),
    "no_earnings": ("There is no completed work recorded for that period.", "उस अवधि में पूरा हुआ काम दर्ज नहीं है।", "ఆ సమయంలో పూర్తయిన పని నమోదు కాలేదు."),
    "pending": ("{amount} remains outstanding across {count} job cards, based on the worker’s completed work.", "कामगार के पूरे किए काम के हिसाब से {count} पर्चियों पर {amount} बाकी है।", "పనివారు పూర్తి చేసిన పని లెక్క ప్రకారం {count} చీటీలలో {amount} రావాలి."),
    "no_pending": ("There are no positive outstanding balances on saved work records.", "सहेजे गए काम के हिसाब में कोई बकाया रकम नहीं है।", "సేవ్ చేసిన పని లెక్కల్లో బాకీ మొత్తం లేదు."),
    "owed": ("Outstanding by contractor, based on completed work. {names}.", "पूरे किए काम के हिसाब से ठेकेदारों का बकाया। {names}।", "పూర్తి చేసిన పనికి కాంట్రాక్టర్ల వారీగా బాకీ. {names}."),
    "unnamed": ("Unnamed contractor", "बिना नाम का ठेकेदार", "పేరు లేని కాంట్రాక్టర్"),
    "draft_open": ("Finish or pause the current entry before opening another job card.", "दूसरी पर्ची खोलने से पहले मौजूदा प्रविष्टि पूरी करें या रोकें।", "మరో చీటీ తెరవడానికి ముందు ప్రస్తుత నమోదును పూర్తి చేయండి లేదా తర్వాత కొనసాగించండి."),
}


def phrase(key, lang, **values):
    return COPY[key][("en", "hi", "te").index(lang)].format(**values)


def intent(text, lang):
    text = " ".join(normalize(text, lang)).replace("’", "'")
    owes, pending, latest, earned, work, periods = WORDS[lang]
    period = next((name for name, regex in periods.items() if re.search(regex, text)), None)
    if re.search(owes, text) and (lang != "te" or re.search(r"డబ్బు|రావాలి|బాకీ|చెల్లింపు", text)):
        return "owed", None
    if re.search(latest, text) and not period:
        return "latest", None
    if re.search(pending, text) and not period and not re.search(
        r"\b(?:overdue|late|reminder|when)\b|देरी|देर|कब|आलस్యం|ఎప్పుడు|గుర్తు", text
    ):
        return "pending", None
    if period and re.search(earned, text):
        return "earnings", period
    if period and re.search(work, text) and re.search(
        r"\b(?:show|open|list|see|find|view)\b|दिखा|खोल|बताइ|बताओ|చూపి|తెరువు|చెప్ప", text
    ):
        return "work", period
    return None


def results(records, search, now):
    kind, period = search
    if period:
        start, end = date_range(now.date(), period)
        matched, earned = [], []
        for card, summary in records:
            by_id = {event["id"]: event for event in summary["events"]}
            completed_here = any(
                event["kind"] == "handover" and start <= event_date(event, by_id, now.tzinfo) < end
                for event in current_events(summary["events"]).values()
            )
            value = summary["payment_summary"]["completed"]
            if completed_here and value is not None:
                earned.append(value)
            if completed_here or kind == "work" and start <= local_date(card["created_at"], now.tzinfo) < end:
                matched.append(card["id"])
        if kind == "earnings":
            reply = (dialog.strings(lambda lang: phrase("earnings", lang, amount=dialog._total_money(sum(earned), lang)))
                     if earned else dialog.strings(lambda lang: phrase("no_earnings", lang)))
        else:
            reply = dialog.strings(lambda lang: phrase("matches" if matched else "empty", lang, count=len(matched)))
    else:
        outstanding = [(card, balance) for card, summary in records if (balance := summary["payment_summary"]["completed_balance"]) and balance > 0]
        outstanding.sort(key=lambda item: item[1], reverse=True)
        balances = {card["id"]: balance for card, balance in outstanding}
        matched = [card["id"] for card, _ in outstanding]
        totals = {}
        for card, balance in outstanding:
            key = card["contractor_id"] or None
            name, total = totals.get(key, (card["contractor_name"], 0))
            totals[key] = (name, total + balance)

        def render(lang):
            if not outstanding:
                return phrase("no_pending", lang)
            if kind == "pending":
                return phrase("pending", lang, count=len(outstanding),
                              amount=dialog._total_money(sum(balance for _, balance in outstanding), lang))
            ranked = sorted(totals.values(), key=lambda entry: entry[1], reverse=True)
            names = "; ".join(f'{name or phrase("unnamed", lang)}, {dialog._total_money(total, lang)}' for name, total in ranked)
            return phrase("owed", lang, names=names)

        reply = dialog.strings(render)
    return {**reply, "show_cards": True, "search_cards": matched,
            **({"search_balances": balances} if not period else {})}
