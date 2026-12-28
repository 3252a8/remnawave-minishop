"""The colour of words written over an accent: what reads on it.

A theme names the text over its accent (``accent_contrast``) for one accent, and the button
under it may be of another colour: the shop's main colour takes the place of the base's
accent, the light scheme darkens the main button, Windows 95 draws it in its caption's
blue. The Mini App does the same (``frontend/src/lib/theme/ink.ts``).
"""

from __future__ import annotations

import re

_HEX = re.compile(r"#([0-9a-fA-F]{6})")
READABLE = 4.5
# The themes the core comes with: they keep the core's own text over any colour of a shop.
BUILT_IN_THEMES = frozenset({"dark", "light", "windows95", "ascii"})
DARK_INK = "#03100a"
WHITE_INK = "#ffffff"
# The main button of Windows 95 (the lighter of its two schemes' captions).
WINDOWS_95_BUTTON = "#183e80"


def _channels(color: object) -> list[int] | None:
    match = _HEX.fullmatch(str(color or "").strip())
    return [int(match[1][at : at + 2], 16) for at in (0, 2, 4)] if match else None


def _luminance(channels: list[float]) -> float:
    red, green, blue = (
        value / 12.92 if value <= 0.03928 else ((value + 0.055) / 1.055) ** 2.4
        for value in (channel / 255 for channel in channels)
    )
    return 0.2126 * red + 0.7152 * green + 0.0722 * blue


def _ratio(one: float, other: float) -> float:
    return (max(one, other) + 0.05) / (min(one, other) + 0.05)


def shop_accent_ink(accent: object, contrast: object) -> str:
    """The text over the shop's main colour when the theme's own does not read on it, else
    an empty string (also for colours that are not ``#rrggbb``)."""
    on, own = _channels(accent), _channels(contrast)
    if on is None or own is None:
        return ""
    light = _luminance([*on])
    if _ratio(light, _luminance([*own])) >= READABLE:
        return ""
    return DARK_INK if _ratio(light, 0) >= _ratio(light, 1) else WHITE_INK


def reads_on_main_button(ink: object, accent: object, base: str) -> bool:
    """Whether the text over the accent reads on the main button of a theme with this base:
    the core's button of the light scheme (half the accent, half black) or Windows 95's. A
    button whose colour is not known here takes what the owner chose."""
    own = _channels(ink)
    if base == "windows95":
        ground: list[float] = [*(_channels(WINDOWS_95_BUTTON) or ())]
    else:
        ground = [channel / 2 for channel in _channels(accent) or ()]
    if own is None or not ground:
        return True
    light = _luminance(ground)
    # Where white does not read either, the better of the two.
    return _ratio(light, _luminance([*own])) >= min(READABLE, _ratio(light, 1))
