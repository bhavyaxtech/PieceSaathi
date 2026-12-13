from .lang import RegisterLang, Span, get_pack
from .lang.hi import NUMBER_WORDS as NUMBER_WORDS, SCALES as SCALES


def parse_number(tokens: list[str], *, lang: RegisterLang = "hi") -> int | None:
    value = get_pack(lang).parse_number(tokens)
    if value is None and lang == "en" and tokens:
        for source, bounds in (("hi", ("\u0900", "\u097f")), ("te", ("\u0c00", "\u0c7f"))):
            if any(bounds[0] <= ch <= bounds[1] for token in tokens for ch in token):
                return get_pack(source).parse_number(tokens)
    return value


def numbers_in(text: str, *, lang: RegisterLang = "hi") -> list[Span]:
    spans = get_pack(lang).numbers_in(text)
    if lang != "en":
        return spans
    words = text.split()
    for source, (first, last) in (("hi", ("\u0900", "\u097f")), ("te", ("\u0c00", "\u0c7f"))):
        if any(first <= ch <= last for ch in text):
            spans.extend((value, start, end) for value, start, end in get_pack(source).numbers_in(text)
                         if any(first <= ch <= last for word in words[start:end] for ch in word)
                         and not any(start < to and frm < end for _, frm, to in spans))
    return sorted(spans, key=lambda item: item[1])


def to_words(n: int, *, lang: RegisterLang = "hi") -> str:
    return get_pack(lang).to_words(n)



def spoken(n: int, *, lang: RegisterLang = "hi") -> str:
    return get_pack(lang).spoken(n)
