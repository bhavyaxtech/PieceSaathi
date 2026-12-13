import json
import logging
from collections.abc import Callable

from ..nlu.lang import RegisterLang as Lang, get_pack
from ..nlu.lang.hi import DAYS, DOMAIN, GRAMMARS, NUM, RUPEES, YESNO
from ..settlement.language import step_vocabulary

logger = logging.getLogger(__name__)


def resolve_state(state: str, available=GRAMMARS) -> str:
    return state if state in available else "IDLE"


def checked_grammars(find_word: Callable[[str], int], *, lang: Lang = "hi") -> dict[str, str]:
    candidates = get_pack(lang).GRAMMARS
    vocabulary = set().union(*candidates.values())
    dropped = {word for word in vocabulary if find_word(word) == -1}
    if dropped:
        logger.warning("Dropped words absent from the Vosk vocabulary (%s): %s", lang, ", ".join(sorted(dropped)))
    return {
        state: json.dumps([*sorted(words - dropped), "[unk]"], ensure_ascii=False)
        for state, words in candidates.items()
    }


def checked_settlement_grammar(find_word, lang: Lang, state: str) -> str:
    words = [word for word in sorted(step_vocabulary(lang, state)) if find_word(word) != -1]
    return json.dumps([*words, "[unk]"], ensure_ascii=False)
