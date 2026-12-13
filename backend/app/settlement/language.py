from datetime import date, timedelta
import re

from ..nlu.lang import get_pack
from ..nlu.numbers import numbers_in, parse_number, spoken

TERMS = {
    "en": {
        "quantity": "piece pieces units items", "rate": "per each rate", "money": "rupees rupee rs",
        "job": "work job assignment order assigned received", "handover": "completed finished handed delivered submitted",
        "accepted": "accepted approved counted", "pending": "pending waiting", "disputed": "disputed rejected",
        "deduction": "deducted deduction deductions withheld", "payment": "paid payment received",
        "fix": "actually correct correction change wrong", "query": "how why explain show balance outstanding difference owed",
        "agreement": "agree agreed", "skip": "skip", "cancel": "cancel discard",
        "zero": "zero", "all": "all everything", "label": "description called", "due": "due date",
        "unsupported_number": "half quarter decimal minus negative", "noise": "a an the i my me only please",
        "today": "today", "tomorrow": "tomorrow", "none": "no not nope", "yes": "yes yeah confirm okay ok",
        "descriptions": "embroidery stitching sleeves buttons shirts bags tailoring sewing",
    },
    "hi": {
        "quantity": "पीस पीसों नग टुकड़े", "rate": "प्रति हर दर रेट हिसाब", "money": "रुपये रूपये रुपया रुपए रुपयों",
        "job": "काम ऑर्डर मिला बनाना बनाने", "handover": "दिए सौंपे सौंपा दिएहैं जमा पहुंचाए",
        "accepted": "स्वीकार मंजूर मंज़ूर गिने माने लिए", "pending": "लंबित पेंडिंग जाँच जांच शेष",
        "disputed": "विवाद विवादित असहमति नामंजूर", "deduction": "कटौती काटे कटे धागा धागे",
        "payment": "मिले मिलेहैं मिलेगी मिली प्राप्त नकद पाई पाया", "fix": "असल दरअसल बल्कि सही बदलो बदलिए बदलना गलत ठीक",
        "query": "कितने कितनी क्यों समझाइए बताओ बताइए सुनाओ सुनाइए कितना क्या तुलना अंतर फर्क बाकी बकाया बैलेंस हिसाब खोलो खोलिए",
        "agreement": "सहमत मंजूरी मानती मानता", "skip": "छोड़ो छोड़िए छोड़ें बिना", "cancel": "रद्द हटाओ रोकिए",
        "zero": "शून्य जीरो कोई", "all": "सारे सभी पूरे सब", "label": "नाम विवरण डिज़ाइन डिजाइन", "due": "तक तारीख दिन",
        "unsupported_number": "डेढ़ ढाई साढ़े पौने दशमलव माइनस ऋण",
        "noise": "है हैं था थे थी कि का की के को से में और मैंने काम पर एक इस वह भी नई नया केलिए लिए",
        "today": "आज", "tomorrow": "कल", "none": "नहीं नही ना", "yes": "हाँ हां जी सही",
        "descriptions": "कढ़ाई कढ़ाईवाला नीला नीली लाल कपड़ा कपड़े बटन कफ आस्तीन फूल सिलाई ब्लाउज कुर्ती बैग किनारा",
    },
    "te": {
        "quantity": "పీసులు పీస్ ముక్కలు పీసు", "rate": "పీసుకు ఒక్కో ఒక్కొక్క ధర రేటు చొప్పున", "money": "రూపాయలు రూపాయి రూపాయల రూపాయలకు",
        "job": "పని ఆర్డర్ వచ్చింది తయారు ఇచ్చారు", "handover": "ఇచ్చాను ఇచ్చా అప్పగించాను అందించాను ఇచ్చిన",
        "accepted": "అంగీకరించారు అంగీకరించిన అంగీకరించాను తీసుకున్నారు తీసుకున్న లెక్కించారు తీసుకున్నాను", "pending": "పెండింగ్ మిగిలాయి మిగిలిన పరిశీలన తేలని తేలనివి",
        "disputed": "వివాదం వివాదంలో వివాదాస్పదం తిరస్కరించారు", "deduction": "కోత కట్ దారం దారానికి కోశారు కత్తిరించారు",
        "payment": "అందుకున్నాను అందాయి వచ్చాయి చెల్లింపు అందింది నగదు", "fix": "నిజానికి సరిచేయి సరిచేయాలి మార్చు మార్చండి తప్పు నిజం",
        "query": "ఎన్ని ఎందుకు వివరించండి చెప్పు చెప్పండి వినిపించు ఎంత ఏమిటి తేడా పోల్చండి బాకీ బాకి బ్యాలెన్స్ లెక్క తెరవండి తెరువు",
        "agreement": "ఒప్పుకున్నాను అంగీకారం ఒప్పుకుంటాను", "skip": "వదిలేయండి వదిలేయి వద్దు", "cancel": "రద్దు ఆపండి",
        "zero": "సున్నా సున్న ఏమీ", "all": "అన్నీ మొత్తం అన్ని", "label": "పేరు వివరాలు డిజైన్", "due": "వరకు తేదీ నాటికి",
        "unsupported_number": "సగం దశాంశం మైనస్",
        "noise": "ఇది అది ఉంది ఉన్నాయి అని నేను కి కు కోసం మరియు లో ఆ ఒక ఈ చొప్పున",
        "today": "ఈరోజు", "tomorrow": "రేపు", "none": "కాదు వద్దు లేదు", "yes": "అవును సరే",
        "descriptions": "కుట్టు కుట్టుపని దారం నీలం ఎరుపు పూలు బటన్లు జరీ బట్ట బ్యాగు చీర అంచు",
    },
}
SPOKEN_LABELS = {
    "en": {"new work": "new", "new job": "new", "contractor account": "contractor",
           "from the register": "register", "worker account": "worker", "explain settlement": "summary",
           "settlement slip": "slip", "share statement": "slip"},
    "hi": {"नया काम": "new", "नई पर्ची": "new", "पर्ची साझा करें": "slip", "हिसाब सुनाएँ": "summary", "हिसाब की पर्ची": "slip", "ठेकेदार बोल रहे हैं": "contractor",
           "मैं ठेकेदार का रजिस्टर पढ़ रही हूँ": "register", "कामगार का हिसाब": "worker"},
    "te": {"కొత్త పని": "new", "కొత్త": "new", "కొత్త చీటీ": "new", "చీటీ పంచుకోండి": "slip", "లెక్క వివరించండి": "summary", "లెక్కల చీటీ": "slip", "కాంట్రాక్టర్ చెప్తున్నారు": "contractor",
           "రిజిస్టర్ చూసి చెప్తున్నాను": "register", "కాంట్రాక్టర్ పుస్తకం చూసి చెప్తున్నాను": "register", "పనివారి లెక్క": "worker"},
}
STATEMENT_COMMANDS = {
    "en": {"preview": {"read statement", "read the statement"}, "share": {"share statement", "open whatsapp", "open whats app"},
           "back": {"back", "go back"}, "cancel": {"no", "cancel"}},
    "hi": {
        "preview": {"पर्ची सुनाओ", "पर्ची सुनाइए"},
        "share": {"व्हाट्सएप खोलो", "व्हाट्सएप खोलिए", "व्हाट्सऐप खोलो", "व्हाट्सऐप खोलिए", "मेरा हिसाब भेजिए"},
        "back": {"पीछे जाना", "पीछे"},
        "cancel": {"नहीं", "रद्द"},
    },
    "te": {
        "preview": {f"{slip} {read}" for slip in ("చీటీ", "చిట్టీ", "చిట్టి") for read in ("వినిపించండి", "వినిపించు")},
        "share": {f"{app} {open_app}" for app in ("వాట్సాప్", "వాట్సప్", "వాట్స్ యాప్") for open_app in ("తెరవండి", "తెరువు")}
                 | {"లెక్క పంపండి", "నా పని లెక్క పంపించు"},
        "back": {"వెనక్కి వెళ్ళాలి", "వెనక్కి వెళ్లాలి", "వెనక్కి"},
        "cancel": {"వద్దు", "రద్దు", "కాదు"},
    },
}
MONTHS = {
    "en": "january february march april may june july august september october november december".split(),
    "hi": "जनवरी फ़रवरी मार्च अप्रैल मई जून जुलाई अगस्त सितंबर अक्टूबर नवंबर दिसंबर".split(),
    "te": "జనవరి ఫిబ్రవరి మార్చి ఏప్రిల్ మే జూన్ జూలై ఆగస్టు సెప్టెంబర్ అక్టోబర్ నవంబర్ డిసెంబర్".split(),
}
MONTH_ALIASES = {"फरवरी": 2, "सितम्बर": 9, "अक्तूबर": 10, "नवम्बर": 11, "दिसम्बर": 12}


def vocabulary(lang):
    if lang == "en":
        return (get_pack(lang).GRAMMARS["IDLE"] | set(MONTHS[lang]) |
                set("at contractor contractors worker register record new back again number card cards share statement whatsapp "
                    "much still supposed pay me difference balance finished delivered accepted work due please only got rupees "
                    "continue later pause resume next unknown correct repeat another no nothing "
                    "who owes owe pending payments unpaid earnings earn earned week yesterday today latest recent jobs records dashboard summary overview month monthly weekly all time tomorrow deadline deadlines assignments overdue needs should"
                    .split()) | {word for group in TERMS[lang].values() for word in group.split()})
    extra = {"पर्ची", "पर्चा", "अनजान", "ठेकेदार", "रजिस्टर", "रजिस्‍टर", "कामगार"} if lang == "hi" else {"చీటీ", "చిట్టీ", "కాంట్రాక్టర్", "రిజిస్టర్", "పనివారు", "పుస్తకం"}
    months = set(MONTHS[lang]) | (set(MONTH_ALIASES) if lang == "hi" else set())
    labels = {word for label in SPOKEN_LABELS[lang] for word in label.split()}
    extras = {"पुरानी", "पुराने", "पर्चियाँ", "सबसे", "याद", "रिमाइंडर", "भुगतान", "नंबर", "सुधार", "वापस", "लो", "व्हाट्सएप", "संख्या", "मेरा", "मेरी", "भेजो", "भेजना", "भेजिए", "साझा", "मुझे", "पैसे", "पैसा", "अभीतक", "मिला", "मिलने"} if lang == "hi" else {
        "పాత", "చీటీలలో", "చీటీల్లో", "చీటీలన్నీ", "కలిపి", "మరి", "ఎక్కువ", "గుర్తు", "రిమైండర్", "చీటీ", "నంబర్", "చెల్లింపు", "తేదీ", "సవరణ", "వెనక్కి", "తీసుకో", "వాట్సాప్", "సంఖ్య", "నా", "పంచుకోండి", "పంపించు", "పంపించాలి", "పంపండి", "నాకు", "ఇంకా", "రావాలి", "పైసలు", "డబ్బు", "డబ్బులు", "ఇప్పటివరకు", "ఇచ్చారు", "లెక్కకి", "పూర్తి", "చేశాను"}
    extras |= ({"कब", "कौन", "देरी", "देर", "देगा", "देंगे", "मिलेंगे", "मिलेगा", "मिलना", "देना", "होंगे", "महीने", "माह", "पंद्रहवीं", "पहली", "इस", "मुझको"}
               if lang == "hi" else {"ఎప్పుడు", "ఎవరు", "ఎవరెవరు", "ఆలస్యం", "ఇవ్వలేదు", "ఇస్తారు", "ఇవ్వాలి",
                                    "ఈనెల", "నెల", "తేదీన", "పదిహేనో", "పదిహేనవ", "పదో", "ఒకటో", "రావాల్సిన", "అయ్యాయా"})
    extras |= ({"दर्ज", "करना", "दिखाओ", "दिखाइए", "पुरानी", "पर्चियाँ", "दोहराओ", "दोहराइए", "फिर", "पीछे", "जाना", "बदलना", "पहले", "पूरा"}
               if lang == "hi" else {"నమోదు", "చేయాలి", "చూపించు", "చూపించండి", "చీటీలు", "వెనక్కి", "వెళ్ళాలి", "వెళ్లాలి",
                                    "మళ్ళీ", "మళ్లీ", "మార్చాలి", "ముందు", "చెప్పినది", "చేసిన", "పూర్తి", "కోత", "వినిపించు"})
    extras |= set(("बाद में जारी रखें आगे फिर रोकें पता अनजान कुछ वजह कारण किससे किसके किनसे बकाया लंबित आज कल पिछला पिछली पिछले हफ्ते हफ़्ते सप्ताह कमाई कमाया कमाए काम आखिरी आख़िरी अंतिम रिकॉर्ड सारांश डैशबोर्ड महीने मासिक साप्ताहिक किसे किसको कल देना जमा निकल समय" if lang == "hi" else
                   "తర్వాత కొనసాగించు కొనసాగించండి తెలియదు మరో కారణం ఏమీ ఎవరి ఎవరెవరి చివరి చివరిగా చేసిన నిన్న ఇవాళ వారం గత సంపాదించాను సంపాదన ఆదాయం రావాల్సిన చెల్లింపులు పెండింగ్ రికార్డు రికార్డులు సారాంశం డాష్ బోర్డ్ నెల నెలవారీ వారపు ఆదాయ అప్పగించాలి గడువు దాటిన చెల్లించాలి రేపు పనులు ఆలస్యమైన").split())
    return extras | get_pack(lang).GRAMMARS["IDLE"] | {word for group in TERMS[lang].values() for word in group.split()} | extra | months | labels


def step_vocabulary(lang, state):
    terms = TERMS[lang]
    if state == "SETTLEMENT_STATEMENT":
        return {word for phrases in STATEMENT_COMMANDS[lang].values() for phrase in phrases for word in phrase.split()}
    if state == "SETTLEMENT_CONFIRM":
        groups = ("yes", "none", "fix", "cancel")
        return {word for key in groups for word in terms[key].split()}
    if state == "SETTLEMENT_AMOUNT":
        groups = ("money", "deduction", "payment", "zero", "skip", "none", "cancel", "unsupported_number")
        return get_pack(lang).NUM | {word for key in groups for word in terms[key].split()}
    if state == "SETTLEMENT_NUMBER":
        groups = ("quantity", "rate", "money", "accepted", "pending", "disputed", "handover", "deduction",
                  "payment", "all", "zero", "skip", "none", "cancel", "unsupported_number")
        return get_pack(lang).NUM | {word for key in groups for word in terms[key].split()}
    return vocabulary(lang)


def normalize(text, lang):
    text = re.sub(r"(?<=\d)[,৹](?=\d)", "", text)
    text = re.sub(r"[,.!?।;:/–—]", " ", text)
    if lang == "en":
        text = text.replace("₹", " ")
        text = re.sub(r"(?<=[a-zA-Z])-(?=[a-zA-Z])", " ", text)
        text = re.sub(r"(?<=\d)(?:st|nd|rd|th)\b", "", text, flags=re.IGNORECASE)
    return text.lower().replace("ఈ రోజు", "ఈరోజు").split()


def is_piece_count(text, lang):
    words = normalize(text, lang)
    units = set(TERMS[lang]["quantity"].split())
    if words and words[-1] in units:
        words.pop()
    return parse_number(words, lang=lang) is not None


def extract(text, lang, mode, ask, today):
    words = normalize(text, lang)
    groups = {key: set(value.split()) for key, value in TERMS[lang].items()}
    found = set(words)
    cues = {key for key, values in groups.items() if found & values}
    numeric = numbers_in(" ".join(words), lang=lang)
    status_fields = ("accepted", "pending", "disputed", "deduction")
    prefix_counts = bool(numeric and set(words[:numeric[0][1]]) & set().union(*(groups[key] for key in status_fields)))
    fields = {}
    issues = set()

    def put(field, value):
        if field in fields and fields[field] != value:
            issues.add(field)
        fields[field] = value

    if mode == "job":
        iso = re.search(r"(?<!\d)\d{4}-\d{2}-\d{2}(?!\d)", text)
        if iso:
            try:
                fields["due"] = date.fromisoformat(iso.group()).isoformat()
            except ValueError:
                issues.add("due")
        dates = get_pack(lang).DAY_NAMES
        for index, day in enumerate(dates.values()):
            if day in found:
                put("due", (today + timedelta(days=(index - today.weekday()) % 7)).isoformat())
        if "today" in cues:
            put("due", today.isoformat())
        if "tomorrow" in cues:
            put("due", (today + timedelta(days=1)).isoformat())
        if not iso and ask != "description":
            months = {name: n for n, name in enumerate(MONTHS[lang], 1)}
            if lang == "hi":
                months.update(MONTH_ALIASES)
            for index, word in enumerate(words):
                if word not in months:
                    continue
                adjoining = [span for span in numeric if span[2] == index or span[1] == index + 1]
                if len(adjoining) != 1:
                    issues.add("due")
                    continue
                day, _, _ = adjoining[0]
                numeric.remove(adjoining[0])
                try:
                    target = date(today.year, months[word], day)
                    if target < today:
                        target = target.replace(year=today.year + 1)
                    put("due", target.isoformat())
                except ValueError:
                    issues.add("due")
        if ask == "description" and text.strip() and "skip" not in cues:
            fields["description"] = " ".join(words)[:100]
        elif "label" in cues:
            index = next(i for i, word in enumerate(words) if word in groups["label"])
            label = " ".join(words[index + 1:])[:100]
            if label:
                fields["description"] = label
        elif "descriptions" in cues:
            fields["description"] = " ".join(word for word in words if word in groups["descriptions"])[:100]

    if not numeric and "zero" in cues and ask in {"pending", "disputed", "deduction"}:
        fields[ask] = 0
    if ask == "deduction" and "none" in cues and not numeric:
        fields["deduction"] = 0
    if "all" in cues and not numeric and mode == "handover":
        fields["all"] = True

    for i, (value, start, end) in enumerate(numeric):
        before = set(words[numeric[i - 1][2] if i else 0:start][-3:])
        after = set(words[end:numeric[i + 1][1] if i + 1 < len(numeric) else len(words)][:4])
        after_candidates = [key for key in status_fields if after & groups[key]]
        before_candidates = [key for key in status_fields if before & groups[key]]
        if mode == "job":
            if lang == "en" and after & groups["quantity"] and not after & groups["money"]:
                put("quantity", value)
            elif after & groups["money"] or before & groups["rate"] or after & groups["rate"] or lang == "en" and before & groups["money"]:
                put("rate", value)
            elif after & groups["quantity"]:
                put("quantity", value)
            elif len(numeric) == 1 and ask in {"rate", "quantity"}:
                put(ask, value)
        elif mode == "assessment":
            if after & groups["money"] or (before_candidates == ["deduction"] and len(numeric) == 1):
                put("deduction", value)
            elif prefix_counts and len(before_candidates) == 1:
                put(before_candidates[0], value)
            elif len(after_candidates) == 1:
                put(after_candidates[0], value)
            elif len(before_candidates) == 1 and not after_candidates:
                put(before_candidates[0], value)
            elif len(numeric) == 1 and ask in {"accepted", "pending", "disputed", "deduction"} and not after_candidates:
                put(ask, value)
        elif lang == "en" and mode == "handover" and len(numeric) > 1 and after & groups["quantity"]:
            put("delivered", value)
        elif len(numeric) == 1 and mode in {"handover", "deduction", "payment"}:
            put({"handover": "delivered", "deduction": "deduction", "payment": "payment"}[mode], value)

    if lang == "en" and mode == "job" and ask in {None, "quantity"} and len(numeric) == 2:
        quantity, _, end = numeric[0]
        rate, start, _ = numeric[1]
        if "quantity" not in fields and fields.get("rate") == rate and end == start:
            fields["quantity"] = quantity

    for field in issues:
        fields.pop(field, None)
    return cues, fields, issues, found


def payment_date(text, lang, today):
    if lang == "en":
        if not re.search(r"\b(?:payment (?:due|date)|(?:pay|paid) (?:on|by|tomorrow))\b", text.lower()):
            return False, None
        _, fields, issues, _ = extract(text, lang, "job", "due", today)
        return True, None if issues else fields.get("due")
    words = normalize(text, lang)
    tokens = set(words)
    explicit = " ".join(words).startswith(("भुगतान की तारीख ", "చెల్లింపు తేదీ ", "payment date "))
    payment = bool(tokens & {"డబ్బు", "డబ్బులు", "పైసలు", "చెల్లింపు", "पैसे", "पैसा", "भुगतान", "रुपये", "payment"})
    timing = tokens & (set(get_pack(lang).DAY_NAMES.values()) |
                       {"రేపు", "ఈరోజు", "ఈనెల", "నెల", "తేదీ", "తేదీన", "कल", "आज", "महीने", "तारीख"})
    prospective = tokens & {"ఇస్తారు", "ఇవ్వాలి", "రావాలి", "రావాల్సిన", "देगा", "देंगे", "मिलेंगे", "मिलेगा", "मिलना", "देना", "होंगे"}
    if not explicit and not (payment and timing and prospective):
        return False, None
    if tokens & {"ఎప్పుడు", "ఎవరు", "ఎవరెవరు", "ఆలస్యం", "ఇవ్వలేదు", "ఎంత", "ఎన్ని", "कब", "कौन", "देर", "देरी", "कितना", "कितने", "कितनी"}:
        return False, None
    this_month = "ఈ నెల" in " ".join(words) or "ఈనెల" in tokens or "इस महीने" in " ".join(words) or "इस माह" in " ".join(words)
    if this_month:
        ordinals = {"పదిహేనో": "పదిహేను", "పదిహేనవ": "పదిహేను", "పదో": "పది", "ఒకటో": "ఒకటి",
                    "इक्कीसवीं": "इक्कीस", "पंद्रहवीं": "पंद्रह", "पन्द्रहवीं": "पन्द्रह", "दसवीं": "दस", "पहली": "एक"}
        spans = numbers_in(" ".join(ordinals.get(word, word) for word in words), lang=lang)
        if len(spans) != 1:
            return True, None
        try:
            return True, today.replace(day=spans[0][0]).isoformat()
        except ValueError:
            return True, None
    _, fields, issues, _ = extract(text, lang, "job", "due", today)
    return True, None if issues else fields.get("due")


def number(value, lang):
    return spoken(value, lang=lang)


def spoken_date(value, lang):
    day = date.fromisoformat(value)
    return f"{number(day.day, lang)} {MONTHS[lang][day.month - 1]} {number(day.year, lang)}"


def money(paise, lang):
    if lang == "en":
        return f"{number(paise // 100, lang)} rupees"
    if lang == "te":
        return get_pack(lang).money(paise // 100)
    return f"{number(paise // 100, lang)} रुपये"
