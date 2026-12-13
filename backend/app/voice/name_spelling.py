"""Spoken Latin letters and phonetic alphabet for explicit name spelling."""
import re
from string import ascii_lowercase

PHONETIC = dict(zip(
    "alfa bravo charlie delta echo foxtrot golf hotel india juliet kilo lima mike november oscar papa quebec romeo sierra tango uniform victor whiskey xray yankee zulu".split(),
    ascii_lowercase,
))
LETTERS = {
    **dict(zip(ascii_lowercase, ascii_lowercase)),
    **PHONETIC,
    "alpha": "a", "bee": "b", "cee": "c", "see": "c", "dee": "d", "gee": "g",
    "aitch": "h", "haitch": "h", "eye": "i", "jay": "j", "kay": "k", "ell": "l",
    "em": "m", "en": "n", "oh": "o", "pee": "p", "cue": "q", "queue": "q",
    "are": "r", "ess": "s", "tee": "t", "you": "u", "vee": "v", "ex": "x",
    "why": "y", "zee": "z", "zed": "z", "whisky": "w",
}
SPELLING_WORDS = (*LETTERS, "space", "double you", "x ray", "done", "finish", "back", "cancel", "[unk]")


def parse(text):
    text = text.casefold().strip(" .,!।?").replace("double u", "w").replace("x ray", "xray")
    text = re.sub(r"\bdouble\s+([a-z]+)", lambda match: f"{match[1]} {match[1]}", text)
    tokens = re.sub(r"(?<=[a-z])[-,.](?=[a-z\s]|$)", " ", text).split()
    if tokens and tokens[0] == "spell":
        tokens.pop(0)
    chars = []
    for token in tokens:
        if token == "space" and chars and chars[-1] != " ":
            chars.append(" ")
        elif letter := LETTERS.get(token):
            chars.append(letter)
        else:
            return None
    name = "".join(chars).strip()
    return name.title() if 1 <= len(name) <= 80 else None
