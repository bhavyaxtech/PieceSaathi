from . import Span

SMALL = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
TENS = "twenty thirty forty fifty sixty seventy eighty ninety".split()
VALUES = {word: value for value, word in enumerate(SMALL)}
VALUES.update({word: value * 10 for value, word in enumerate(TENS, 2)})
NUM = set(VALUES) | {"hundred", "thousand", "and"}
DAY_NAMES = dict(zip(("mon", "tue", "wed", "thu", "fri", "sat", "sun"),
                     "monday tuesday wednesday thursday friday saturday sunday".split()))
GRAMMARS = {"IDLE": NUM | set(DAY_NAMES.values()) | {"piece", "pieces", "rate", "rupees", "payment", "work"},
            "YESNO": {"yes", "no"}}


def _under_hundred(words):
    if len(words) == 1:
        return VALUES.get(words[0])
    if len(words) == 2 and words[0] in TENS and 0 < VALUES.get(words[1], 0) < 10:
        return VALUES[words[0]] + VALUES[words[1]]
    return None


def _under_thousand(words):
    if "hundred" in words:
        index = words.index("hundred")
        if index > 1 or (index == 1 and not 0 < VALUES.get(words[0], 0) < 10):
            return None
        tail = words[index + 1:]
        if tail[:1] == ["and"]:
            tail = tail[1:]
            if not tail:
                return None
        rest = _under_hundred(tail) if tail else 0
        return None if rest is None else (VALUES[words[0]] if index else 1) * 100 + rest
    return _under_hundred(words)


def parse_number(value):
    words = value.split() if isinstance(value, str) else list(value)
    if len(words) == 1 and words[0].isdecimal():
        return int(words[0]) if len(words[0]) <= 10 else None
    if "thousand" in words:
        index = words.index("thousand")
        high = _under_hundred(words[:index]) if index else 1
        tail = words[index + 1:]
        if tail[:1] == ["and"]:
            tail = tail[1:]
            if not tail:
                return None
        low = _under_thousand(tail) if tail else 0
        return None if high is None or not high or low is None else high * 1000 + low
    return _under_thousand(words)


def numbers_in(text: str) -> list[Span]:
    words = text.split()
    result = []
    start = 0
    while start < len(words):
        for end in range(min(len(words), start + 9), start, -1):
            value = parse_number(words[start:end])
            if value is not None:
                result.append((value, start, end))
                start = end
                break
        else:
            start += 1
    return result


def to_words(value):
    if value < 0:
        return "minus " + to_words(-value)
    if value < 20:
        return SMALL[value]
    if value < 100:
        return TENS[value // 10 - 2] + (" " + SMALL[value % 10] if value % 10 else "")
    for size, unit in ((1000, "thousand"), (100, "hundred")):
        if value >= size:
            high, low = divmod(value, size)
            return f"{to_words(high)} {unit}" + (f" {to_words(low)}" if low else "")
    return str(value)


spoken = to_words
