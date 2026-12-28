"""Keys of what the owner makes: readable, short and not taken."""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Callable, Collection, Iterable

# The Cyrillic letters from U+0430 on, as they are written in Latin.
_LATIN = (
    *("a", "b", "v", "g", "d", "e", "zh", "z", "i", "y", "k", "l", "m", "n", "o", "p"),
    *("r", "s", "t", "u", "f", "kh", "ts", "ch", "sh", "shch", "", "y", "", "e", "yu", "ya"),
)
_CYRILLIC = {
    **{0x430 + index: latin for index, latin in enumerate(_LATIN)},
    0x451: "e",
    0x454: "ye",
    0x456: "i",
    0x457: "yi",
    0x491: "g",
    0x45E: "u",
}


def transliterate(text: str) -> str:
    """The name in Latin letters, so that a key made of it can be read."""
    return text.lower().translate(_CYRILLIC)


def slugify_key(text: str, limit: int) -> str:
    ascii_text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    slug = re.sub(r"[^a-z0-9]+", "-", ascii_text.lower()).strip("-_")
    return slug[:limit].rstrip("-_")


def unique_key(
    candidates: Iterable[str],
    taken: Callable[[str], bool],
    *,
    reserved: Collection[str],
    limit: int,
    fallback: str,
) -> str | None:
    """The first candidate that gives a key, numbered when that key is already used.

    `None` when even the numbered keys are all taken.
    """

    stem = next(
        (slug for slug in (slugify_key(item, limit) for item in candidates) if slug), fallback
    )
    if stem not in reserved and not taken(stem):
        return stem
    for number in range(2, 10_000):
        suffix = f"-{number}"
        key = f"{stem[: limit - len(suffix)].rstrip('-_')}{suffix}"
        if key not in reserved and not taken(key):
            return key
    return None
