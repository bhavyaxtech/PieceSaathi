import re
import unicodedata

from .language import normalize


def name_key(name):
    return " ".join(unicodedata.normalize("NFC", name).casefold().split())


# Telugu and Devanagari share these relative code points.
CONSONANTS = ("k", "kh", "g", "gh", "ng", "c", "ch", "j", "jh", "ny", "t", "th", "d", "dh", "n",
              "t", "th", "d", "dh", "n", "n", "p", "ph", "b", "bh", "m", "y", "r", "r",
              "l", "l", "l", "v", "sh", "sh", "s", "h")
VOWELS = {5: "a", 6: "a", 7: "i", 8: "i", 9: "u", 10: "u", 11: "ri", 14: "e", 15: "e",
          16: "ai", 18: "o", 19: "o", 20: "au"}
SIGNS = {62: "a", 63: "i", 64: "i", 65: "u", 66: "u", 67: "ri", 70: "e", 71: "e",
         72: "ai", 74: "o", 75: "o", 76: "au"}


def sound_key(name):
    parts = []
    inherent = False
    for char in name_key(name):
        base = ord(char) & ~127
        offset = ord(char) - base
        if base in {0x900, 0xC00} and 21 <= offset <= 57:
            if inherent:
                parts.append("a")
            parts.append(CONSONANTS[offset - 21])
            inherent = True
        elif base in {0x900, 0xC00} and offset in {2, 3, 77}:
            if offset != 77:
                parts.append(("a" if inherent else "") + ("n" if offset == 2 else "h"))
            inherent = False
        elif base in {0x900, 0xC00} and (vowel := VOWELS.get(offset) or SIGNS.get(offset)):
            parts.append(vowel)
            inherent = False
        elif char.isascii() and char.isalpha():
            parts.append(char)
        elif char.isspace():
            parts.append(" ")
            inherent = False
    latin = "".join(parts).replace("w", "v").replace("ee", "i").replace("oo", "u")
    return re.sub(r"([aeiou])\1+", r"\1", latin).replace(" ", "").rstrip("a")


def english_text(text):
    if not text:
        return text
    work = {"కుట్టుపని": "Stitching", "కుట్టు": "Stitching", "జరీ": "Zari", "कढ़ाई": "Embroidery", "सिलाई": "Stitching"}
    return re.sub(r"[\u0900-\u097f]+|[\u0c00-\u0c7f]+",
                  lambda match: work.get(match[0]) or sound_key(match[0]).capitalize() or match[0], text)


def spoken_name(text, lang):
    name = " ".join(text.strip(" .,!।?").split())
    endings = {
        "te": r"\s+(?:గారు(?:\s+ఇచ్చారు)?|దగ్గర(?:\s+పని\s+తీసుకున్నాను)?|పని\s+ఇచ్చారు|ఇచ్చారు)$",
        "hi": r"\s+(?:जी(?:\s+ने\s+काम\s+दिया(?:\s+है)?)?|ने\s+काम\s+दिया(?:\s+है)?|से\s+काम\s+लिया)$",
    }
    name = re.sub(r"^(?:the contractor is|the name is|it is|it's)\s+", "", name, flags=re.IGNORECASE)
    for pattern in (endings.get(lang), r"\s+(?:gave (?:me )?(?:this |the )?(?:work|job))$"):
        if pattern is None:
            continue
        name = re.sub(pattern, "", name, flags=re.IGNORECASE)
    words = set(normalize(name, lang))
    if len(name) > 80 or not any(ch.isalpha() for ch in name) or words <= {
        "yes", "no", "skip", "contractor", "हाँ", "हां", "जी", "नहीं", "छोड़िए", "छोड़ें", "ठेकेदार",
        "అవును", "కాదు", "వద్దు", "వదిలేయండి", "కాంట్రాక్టర్",
    }:
        return None
    return name


def candidates(profiles, name, *, fuzzy=True):
    key = name_key(name)
    sound = sound_key(name)
    return [profile for profile in profiles if any(
        name_key(alias) == key or (sound and sound == sound_key(alias)) or (fuzzy and similar_sound(sound, sound_key(alias)))
        for alias in (profile["name"], profile["identifier"], f'{profile["name"]} {profile["identifier"]}') if alias
    )]


def similar_sound(first, second):
    if not first or not second:
        return False
    if first == second:
        return True
    if min(len(first), len(second)) < 4 or abs(len(first) - len(second)) > 1:
        return False
    if len(first) == len(second):
        return sum(a != b for a, b in zip(first, second)) == 1
    shorter, longer = sorted((first, second), key=len)
    difference = next((i for i, (a, b) in enumerate(zip(shorter, longer)) if a != b), len(shorter))
    return shorter[difference:] == longer[difference + 1:]


def display(profile):
    return f'{profile["name"]} ({profile["identifier"]})' if profile["identifier"] else profile["name"]


ALL = {"en": "Show all contractors", "hi": "मेरे सभी ठेकेदारों का हिसाब दिखाओ", "te": "నా కాంట్రాక్టర్లందరి లెక్క చూపించు"}


def request(text):
    text = re.sub(r"[.!?।,]+$", "", " ".join(text.strip().split())).casefold().replace("’", "'")
    if text in ALL.values() or text in {"show my contractors", "కాంట్రాక్టర్లు అందరి లెక్క చూపించు",
                                        "నా కాంట్రాక్టర్ల అందరి లెక్క చూపించు", "सभी ठेकेदारों का हिसाब दिखाओ"}:
        return "all", "", ""
    if re.fullmatch(r"(?:show|open|find|list) (?:my )?(?:work records?|contractor ledger)|(?:काम के रिकॉर्ड|ठेकेदार का हिसाब) दिखा(?:ओ|इए)?|పని లెక్క చూపించు(?:ండి)?", text):
        return "ledger", "", ""
    patterns = (
        ("ledger", r"(.+?) దగ్గర (?:(?:నా|చేసిన) )?పని(?: లెక్క| రికార్డులు)? చూపించు(?:ండి)?"),
        ("ledger", r"(.+?) के (?:काम|रिकॉर्ड)(?: का हिसाब| (?:के )?रिकॉर्ड)? दिखा(?:ओ|इए)?"),
        ("ledger", r"(.+?) का (?:काम|हिसाब|काम का हिसाब) दिखा(?:ओ|इए)"),
        ("ledger", r"(?:show|open|find|list) (?:me )?(.+?)(?:'s (?:ledger|work(?: records?)?|jobs?|job cards?)| ledger)"),
        ("balance", r"(.+?) దగ్గర (?:ఇంకా )?ఎంత (?:డబ్బు )?(?:రావాలి|బాకీ ఉంది)"),
        ("balance", r"(.+?) से कितने पैसे बाकी (?:है|हैं)"),
        ("balance", r"how much is outstanding from (.+)"),
        ("balance", r"how much (?:money )?is (.+?) (?:still )?supposed to pay me"),
        ("balance", r"how much (?:money )?does (.+?) (?:still )?owe(?: me)?"),
        ("payment", r"(.+?) (?:గారు )?నాకు (.+? రూపాయలు) (?:ఇచ్చారు|ఇచ్చాడు)"),
        ("payment", r"(.+?) ने मुझे (.+? रुप(?:ये|ए)) दि(?:ए|ये)"),
        ("payment", r"(.+?) paid me (?:₹\s*)?(.+)"),
        ("payment", r"(.+?) me another (.+? rupees?)"),
        ("payment", r"(.+?) gave me (?:₹\s*)?(.+? rupees?)"),
        ("acceptance", r"(.+?) (?:has )?(accepted (?:only )?.+)"),
    )
    for intent, pattern in patterns:
        if match := re.fullmatch(pattern, text):
            return intent, match[1], match[2] if intent in {"payment", "acceptance"} else ""
    return None
