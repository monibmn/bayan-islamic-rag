from __future__ import annotations

import re
import unicodedata

_DIACRITICS = re.compile(r"[\u064b-\u065f\u0670\u06d6-\u06ed]")
_NON_WORD = re.compile(r"[^\w\u0600-\u06ff]+", re.UNICODE)


def normalize_query(text: str) -> str:
    text = unicodedata.normalize("NFKC", str(text or "")).casefold()
    text = _DIACRITICS.sub("", text)
    text = text.translate(
        str.maketrans({"أ": "ا", "إ": "ا", "آ": "ا", "ى": "ی", "ي": "ی", "ك": "ک", "ة": "ه"})
    )
    return " ".join(_NON_WORD.sub(" ", text).split())
