from dataclasses import dataclass, field
from types import ModuleType
from typing import Literal

Lang = Literal["hi", "te"]
RegisterLang = Literal["hi", "te", "en"]
Span = tuple[int, int, int]
Slots = dict[str, str | int | bool]


@dataclass
class Parse:
    intent: str
    slots: Slots = field(default_factory=dict)


from . import en, hi, te

_PACKS = {"hi": hi, "te": te, "en": en}


def get_pack(lang: RegisterLang) -> ModuleType:
    return _PACKS[lang]
