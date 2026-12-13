from uuid import uuid4

from ..nlu.numbers import numbers_in
from . import contractors, dialog, store
from .language import normalize


COPY = {
    "contractor_name": ("Say the name of the contractor who gave you this work.", "यह काम देने वाले ठेकेदार का नाम बताइए।", "ఈ పని ఇచ్చిన కాంట్రాక్టర్ పేరు చెప్పండి."),
    "unclear_name": ("I’m not sure I heard the name correctly. Say the full name again, or press Spell name to say each letter.",
                     "नाम साफ़ सुनाई नहीं दिया। पूरा नाम फिर बोलें या नाम की स्पेलिंग चुनकर एक-एक अक्षर बोलें।",
                     "పేరు స్పష్టంగా వినిపించలేదు. పూర్తి పేరు మళ్లీ చెప్పండి లేదా పేరు స్పెల్లింగ్ నొక్కి ఒక్కో అక్షరం చెప్పండి."),
    "possible_name": ("A possible saved name is {name}.", "सहेजे गए नामों में {name} एक संभावना है।", "సేవ్ చేసిన పేర్లలో {name} ఒక అవకాశం."),
    "spell_name": ("Say the English letters slowly. Say space between names. Tap the mic again when you finish.",
                   "अंग्रेज़ी अक्षर धीरे-धीरे बोलें। दो नामों के बीच स्पेस कहें। पूरा होने पर माइक फिर दबाएँ।",
                   "ఇంగ్లీష్ అక్షరాలు నెమ్మదిగా చెప్పండి. పేర్ల మధ్య స్పేస్ అనండి. పూర్తయిన తర్వాత మైక్ మళ్లీ నొక్కండి."),
    "letters_so_far": ("Name so far: {letters}. Say more letters, or say done.",
                       "अब तक के अक्षर: {letters}। और अक्षर बोलें या पूरा होने पर डन कहें।",
                       "ఇప్పటివరకు అక్షరాలు: {letters}. ఇంకా అక్షరాలు చెప్పండి లేదా పూర్తయితే డన్ అనండి."),
    "spell_retry": ("I didn’t catch that part. Try one letter at a time, or type the name.",
                    "वह हिस्सा सुनाई नहीं दिया। एक बार में एक अक्षर बोलें या नाम लिखें।",
                    "ఆ భాగం వినిపించలేదు. ఒక్కో అక్షరం చెప్పండి లేదా పేరు టైప్ చేయండి."),
    "create_contractor": ("Create contractor {name}?", "ठेकेदार {name} को दर्ज करूँ?", "{name} పేరుతో కాంట్రాక్టర్‌ను నమోదు చేయనా?"),
    "use_contractor": ("Use contractor {name} for this job?", "इस काम के लिए ठेकेदार {name} चुनूँ?", "ఈ పనికి {name} కాంట్రాక్టర్‌ను ఎంచుకోనా?"),
    "choose_contractor": ("Say the contractor’s option number or nickname. For a different contractor with the same name, say new contractor.", "ठेकेदार का विकल्प नंबर या उपनाम बोलिए। इसी नाम के किसी और ठेकेदार के लिए नया ठेकेदार बोलिए।", "కాంట్రాక్టర్ ఎంపిక సంఖ్య లేదా మారు పేరు చెప్పండి. ఇదే పేరుతో వేరే వ్యక్తి అయితే కొత్త కాంట్రాక్టర్ అని చెప్పండి."),
    "identify_contractor": ("For the new contractor with this name, say a nickname or location.", "इस नाम के नए ठेकेदार का उपनाम या इलाका बोलिए।", "ఇదే పేరున్న కొత్త కాంట్రాక్టర్‌కు మారు పేరు లేదా ఊరు చెప్పండి."),
    "find_again": ("I could not identify one contractor. Say the name, nickname or option number.", "एक ठेकेदार की पहचान नहीं हुई। नाम, उपनाम या विकल्प नंबर बोलिए।", "ఒక్క కాంట్రాక్టర్‌ను గుర్తించలేకపోయాను. పేరు, మారు పేరు లేదా ఎంపిక సంఖ్య చెప్పండి."),
    "all_contractors": ("All contractors.", "सभी ठेकेदार।", "అందరు కాంట్రాక్టర్లు."),
    "overall_outstanding": ("Total outstanding: {amount}.", "कुल बकाया: {amount}।", "మొత్తం రావాల్సింది: {amount}."),
    "contractor_totals": ("{name}. Job cards: {count}. Work value: {value}. Received: {received}. Outstanding: {balance}.", "{name}। पर्चियाँ: {count}। काम की कीमत: {value}। मिले: {received}। बाकी: {balance}।", "{name}. పని చీటీలు: {count}. పని విలువ: {value}. అందింది: {received}. ఇంకా రావాల్సింది: {balance}."),
    "incomplete": ("Cards without a recorded handover are excluded from the outstanding total.", "बकाया में वे पर्चियाँ शामिल हैं जिनमें काम सौंपने की गिनती दर्ज है।", "బాకీ మొత్తంలో అప్పగించిన పీసుల సంఖ్య నమోదైన చీటీలు ఉన్నాయి."),
    "choose_payment_card": ("Which job card for {name}? Say the card number.", "{name} की कौन सी पर्ची? पर्ची नंबर बोलिए।", "{name} కోసం ఏ పని చీటీ? చీటీ నంబర్ చెప్పండి."),
    "no_cards": ("{name} has no saved job cards.", "{name} की कोई पर्ची दर्ज नहीं है।", "{name} పేరుతో పని చీటీలు ఇంకా లేవు."),
    "payment_for": ("Contractor {name}, job card {number}.", "ठेकेदार {name}, पर्ची नंबर {number}।", "కాంట్రాక్టర్ {name}, పని చీటీ నంబర్ {number}."),
}


def phrase(key, lang, **values):
    return COPY[key][("en", "hi", "te").index(lang)].format(**values)


def prompt(key, **values):
    return dialog.strings(lambda lang: phrase(key, lang, **values))


def start(draft):
    return {**draft, "ask": "contractor_name", "contractor_stage": "name"}, prompt("contractor_name")


def named_job(draft, profile, summary):
    fields = {**draft["fields"], "contractor_name": profile["name"]}
    draft = {**draft, "fields": fields, "contractor_id": profile["id"], "contractor_label": contractors.display(profile)}
    for key in ("proposal_id", "readback", "contractor_stage", "contractor_candidate", "contractor_options", "contractor_query"):
        draft.pop(key, None)
    if all(key in fields for key in ("quantity", "rate", "due", "description")):
        return dialog._proposal(draft, summary, draft.get("input_method", "voice"))
    return dialog._ask(draft, next(key for key in ("quantity", "rate", "due", "description") if key not in fields), summary)


def proposal(draft, profile):
    draft = {key: item for key, item in draft.items() if key != "spelling_target"}
    pending = contractors.display(profile)
    reply = prompt("use_contractor" if profile.get("id") else "create_contractor", name=pending)
    draft = {**draft, "ask": None, "contractor_stage": "confirm", "proposal_id": uuid4().hex,
             "contractor_candidate": profile, "readback": reply}
    return draft, reply


def choose(draft, profiles):
    options = [{"id": p["id"], "label": p["display_name"]} for p in profiles]
    spoken = "; ".join(f'{index}. {item["label"]}' for index, item in enumerate(options, 1))
    instruction = "choose_contractor" if draft["mode"] == "job" else "find_again"
    reply = dialog.strings(lambda lang: phrase(instruction, lang) + " " + spoken)
    return {**draft, "ask": "contractor_choice", "contractor_stage": "choice", "contractor_options": options}, reply


def select_profile(draft, profiles, text, lang):
    opts = draft.get("contractor_options", ())
    if len(opts) == 1 and contractors.name_key(text) == contractors.name_key(opts[0]["label"]):
        return next((p for p in profiles if p["id"] == opts[0]["id"]), None)
    words = normalize(text, lang)
    number = numbers_in(" ".join(words), lang=lang)
    if opts and len(number) == 1 and 1 <= number[0][0] <= len(opts) and (
        len(words) <= 2 or set(words) & {"number", "నంబర్", "नंबर", "नम्बर"}
    ):
        return next((p for p in profiles if p["id"] == opts[number[0][0] - 1]["id"]), None)
    matches = contractors.candidates([p for p in profiles if not opts or any(o["id"] == p["id"] for o in opts)], text)
    return matches[0] if len(matches) == 1 else None


def identify(draft, profiles, text, lang):
    stage = draft["contractor_stage"]
    if stage == "choice":
        if set(normalize(text, lang)) & {"new", "కొత్త", "नया", "नए"}:
            return {**draft, "ask": "contractor_identifier", "contractor_stage": "identifier"}, prompt("identify_contractor")
        if profile := select_profile(draft, profiles, text, lang):
            return proposal(draft, profile)
        return choose(draft, [p for p in profiles if any(o["id"] == p["id"] for o in draft["contractor_options"])])
    name = contractors.spoken_name(text, lang)
    if stage == "identifier":
        if not name:
            return draft, prompt("identify_contractor")
        base = draft["contractor_query"]
        existing = next((p for p in contractors.candidates(profiles, base)
                         if contractors.name_key(p["identifier"]) == contractors.name_key(name)), None)
        return proposal(draft, existing or {"name": base, "identifier": name})
    if not name:
        return draft, prompt("contractor_name")
    matches = contractors.candidates(profiles, name, fuzzy=False)
    if len(matches) > 1:
        return choose({**draft, "contractor_query": name}, matches)
    if matches:
        return proposal({**draft, "contractor_query": name}, matches[0])
    return proposal(draft, {"name": name, "identifier": ""})


def ledger_reply(profile, *, accepted_balance=False):
    def render(lang):
        cash = lambda key: dialog._total_money(profile[key], lang)
        reply = phrase("contractor_totals", lang, name=profile["display_name"], count=profile["job_count"],
                       value=cash("completed"), received=cash("received"), balance=cash("outstanding"))
        if lang == "en" and accepted_balance:
            reply += (f' Outstanding for contractor-accepted work: {cash("accepted_outstanding")}.'
                      if profile["assessed"] else " An accepted-work balance is unavailable until acceptance is recorded.")
        return reply + (" " + phrase("incomplete", lang) if profile["incomplete"] else "")
    return dialog.strings(render, contractor_scope=profile["id"])


def all_reply(profiles):
    total = sum(profile["outstanding"] for profile in profiles)
    return dialog.strings(lambda lang: phrase("all_contractors", lang) + " " + phrase(
        "overall_outstanding", lang, amount=dialog._total_money(total, lang)), contractor_scope="all")


def card_draft(profile, batch, intent, text, lang, summary, today, method):
    if intent == "payment":
        money = {"hi": "मिले", "te": "వచ్చాయి", "en": "received"}
        if text.isdecimal():
            text += {"hi": " रुपये", "te": " రూపాయలు", "en": " rupees"}[lang]
        text = f"{text} {money[lang]}"
    previous_source = summary["assessment_role"] or "register"
    command, role = ("payment", "worker") if intent == "payment" else ("assessment", previous_source)
    draft, _ = dialog.begin(command, {"role": role}, summary)
    draft, reply, _ = dialog.turn(text, lang, draft, summary, today, method)
    context = dialog.strings(lambda local: phrase("payment_for", local, name=profile["display_name"], number=batch["number"]))
    reply = dialog.strings(lambda local: f"{context[local]} {reply[local]}", contractor_scope=profile["id"])
    if draft.get("mode"):
        draft["card_context"] = context
    if draft.get("proposal_id"):
        draft["readback"] = reply
    return draft, reply
