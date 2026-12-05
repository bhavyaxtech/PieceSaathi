from datetime import date, timedelta
import re

from ..nlu.lang import get_pack
from ..nlu.numbers import numbers_in, parse_number, spoken

TERMS = {
    "hi": {
        "quantity": "पीस पीसों नग टुकड़े", "rate": "प्रति हर दर रेट हिसाब", "money": "रुपये रूपये रुपया रुपए रुपयों",
        "job": "काम ऑर्डर मिला बनाना बनाने", "handover": "दिए सौंपे सौंपा दिएहैं जमा पहुंचाए",
        "accepted": "स्वीकार मंजूर मंज़ूर गिने माने लिए", "pending": "लंबित पेंडिंग जाँच जांच शेष",
        "disputed": "विवाद विवादित असहमति नामंजूर", "deduction": "कटौती काटे कटे धागा धागे",
        "payment": "मिले मिलेहैं मिलेगी मिली प्राप्त नकद पाई पाया", "fix": "असल दरअसल बल्कि सही बदलो बदलिए बदलना गलत ठीक",
        "query": "बताओ बताइए सुनाओ सुनाइए कितना क्या तुलना अंतर फर्क बाकी बकाया हिसाब खोलो खोलिए",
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
        "query": "చెప్పు చెప్పండి వినిపించు ఎంత ఏమిటి తేడా పోల్చండి బాకీ లెక్క తెరవండి తెరువు",
        "agreement": "ఒప్పుకున్నాను అంగీకారం ఒప్పుకుంటాను", "skip": "వదిలేయండి వదిలేయి వద్దు", "cancel": "రద్దు ఆపండి",
        "zero": "సున్నా సున్న ఏమీ", "all": "అన్నీ మొత్తం అన్ని", "label": "పేరు వివరాలు డిజైన్", "due": "వరకు తేదీ నాటికి",
        "unsupported_number": "సగం దశాంశం మైనస్",
        "noise": "ఇది అది ఉంది ఉన్నాయి అని నేను కి కు కోసం మరియు లో ఆ ఒక ఈ చొప్పున",
        "today": "ఈరోజు", "tomorrow": "రేపు", "none": "కాదు వద్దు లేదు", "yes": "అవును సరే",
        "descriptions": "కుట్టు కుట్టుపని దారం నీలం ఎరుపు పూలు బటన్లు జరీ బట్ట బ్యాగు చీర అంచు",
    },
}
SPOKEN_LABELS = {
    "hi": {"हिसाब सुनाएँ": "summary", "हिसाब की पर्ची": "slip", "ठेकेदार बोल रहे हैं": "contractor",
           "मैं ठेकेदार का रजिस्टर पढ़ रही हूँ": "register", "कामगार का हिसाब": "worker"},
    "te": {"లెక్క వివరించండి": "summary", "లెక్కల చీటీ": "slip", "కాంట్రాక్టర్ చెప్తున్నారు": "contractor",
           "రిజిస్టర్ చూసి చెప్తున్నాను": "register", "కాంట్రాక్టర్ పుస్తకం చూసి చెప్తున్నాను": "register", "పనివారి లెక్క": "worker"},
}
MONTHS = {
    "hi": "जनवरी फ़रवरी मार्च अप्रैल मई जून जुलाई अगस्त सितंबर अक्टूबर नवंबर दिसंबर".split(),
    "te": "జనవరి ఫిబ్రవరి మార్చి ఏప్రిల్ మే జూన్ జూలై ఆగస్టు సెప్టెంబర్ అక్టోబర్ నవంబర్ డిసెంబర్".split(),
}
MONTH_ALIASES = {"फरवरी": 2, "सितम्बर": 9, "अक्तूबर": 10, "नवम्बर": 11, "दिसम्बर": 12}


def vocabulary(lang):
    extra = {"पर्ची", "पर्चा", "अनजान", "ठेकेदार", "रजिस्टर", "रजिस्‍टर", "कामगार"} if lang == "hi" else {"చీటీ", "చిట్టీ", "కాంట్రాక్టర్", "రిజిస్టర్", "పనివారు", "పుస్తకం"}
    months = set(MONTHS[lang]) | (set(MONTH_ALIASES) if lang == "hi" else set())
    labels = {word for label in SPOKEN_LABELS[lang] for word in label.split()}
    return get_pack(lang).GRAMMARS["IDLE"] | {word for group in TERMS[lang].values() for word in group.split()} | extra | months | labels


def step_vocabulary(lang, state):
    terms = TERMS[lang]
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
            if after & groups["money"] or before & groups["rate"] or after & groups["rate"]:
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
        elif len(numeric) == 1 and mode in {"handover", "deduction", "payment"}:
            put({"handover": "delivered", "deduction": "deduction", "payment": "payment"}[mode], value)

    for field in issues:
        fields.pop(field, None)
    return cues, fields, issues, found


def number(value, lang):
    return spoken(value, lang=lang)


def spoken_date(value, lang):
    day = date.fromisoformat(value)
    return f"{number(day.day, lang)} {MONTHS[lang][day.month - 1]} {number(day.year, lang)}"


def money(paise, lang):
    if lang == "te":
        return get_pack(lang).money(paise // 100)
    return f"{number(paise // 100, lang)} रुपये"
