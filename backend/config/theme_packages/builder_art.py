"""A picture a theme names: one of the media library, or one of the built-in set.

The built-in pictures and glass figures of the purchase windows are files of the
Mini App (``config/checkout_art.py``), named ``builtin:<name>`` as a template names
them: every shop has them, so a theme's ZIP carries no copy, and a name this version
does not know is no picture. The objects of whole screens (the ring, the coin) are
the purchase windows' own; a theme takes them only among the glass figures of its
background (``theme_figures``).

The Mini App draws one in the tone of the scheme it shows: its light file in the light
scheme, its dark one in the dark (``frontend/src/lib/appearance/art/themeArt.ts``).
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from config.checkout_art import (
    CHECKOUT_FIGURES,
    CHECKOUT_OBJECTS,
    CHECKOUT_PICTURE_PREFIX,
    CHECKOUT_PICTURES,
)

THEME_BUILTIN_PICTURES: frozenset[str] = frozenset((*CHECKOUT_PICTURES, *CHECKOUT_FIGURES))

# The glass the background ``shapes`` may show large, and how many at once.
THEME_GLASS: frozenset[str] = frozenset((*CHECKOUT_FIGURES, *CHECKOUT_OBJECTS))
BACKGROUND_FIGURES = 3

PictureCheck = Callable[[str | None], str | None]


def builtin_name(value: object) -> str | None:
    """The name in ``builtin:<name>`` when the theme may name it, else ``None``."""
    if not isinstance(value, str) or not value.startswith(CHECKOUT_PICTURE_PREFIX):
        return None
    name = value.removeprefix(CHECKOUT_PICTURE_PREFIX)
    return name if name in THEME_BUILTIN_PICTURES else None


def with_builtins(check: PictureCheck) -> PictureCheck:
    """A check of a picture's address that takes the built-in pictures and figures too."""

    def picture(value: str | None) -> str | None:
        if value is not None and value.startswith(CHECKOUT_PICTURE_PREFIX):
            if builtin_name(value) is None:
                raise ValueError("a built-in picture or glass figure")
            return value
        return check(value)

    return picture


def theme_figures(value: Any) -> list[str] | None:
    """The figures of the background by name: one this version does not have is left out."""
    if not isinstance(value, list):
        return None
    known = [
        name
        for name in value
        if isinstance(name, str)
        and name.startswith(CHECKOUT_PICTURE_PREFIX)
        and name.removeprefix(CHECKOUT_PICTURE_PREFIX) in THEME_GLASS
    ]
    return known[:BACKGROUND_FIGURES] or None
