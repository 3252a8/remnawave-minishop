"""The pictures and glass figures of the purchase windows and of tariffs, by name.

Templates (`bot/services/checkout_layout_schema.py`) and tariffs (`tariffs.json`, the look of a
tariff) name the same set; it lives here so the tariffs' configuration can check its names.
"""

from __future__ import annotations

import re
from typing import Annotated

from pydantic import BeforeValidator, StringConstraints

CHECKOUT_LAYOUT_ASSET_PATH = "/api/checkout-layouts/assets"
# Plain groups: the pattern goes to the published API, and JavaScript has no `(?P<name>`.
CHECKOUT_LAYOUT_ASSET_URL = re.compile(
    r"/api/checkout-layouts/assets/([0-9a-f]{64})\.(png|jpg|webp|svg)"
)
# The pictures of the set, drawn by `frontend/scripts/checkout-art` and served by the Mini
# App itself; a template keeps one as `builtin:<name>`. Their order is the one tariffs
# without a picture take them in (CHECKOUT_PICTURES in layout.ts).
CHECKOUT_PICTURES: tuple[str, ...] = (
    "sphere",
    "wave",
    "ribbon",
    "horizon",
    "eclipse",
    "sun",
    "swirl",
    "petals",
    "smoke",
    "fold",
    "orbits",
    "blocks",
)
# Glass figures (in the order tariffs on a stage take them) and the objects of whole
# screens, drawn by `frontend/scripts/checkout-glass`; named the same way.
CHECKOUT_FIGURES: tuple[str, ...] = (
    "crystal",
    "spark",
    "globe",
    "cube",
    "crown",
    "shield",
    "planet",
    "rocket",
    "cloud",
    "heart",
    "star",
    "atom",
    "leaf",
    "prism",
    "bolt",
    "infinity",
    "lock",
    "flame",
    "gamepad",
    "cup",
    "server",
    "play",
    "key",
    "tunnel",
    "check",
    "people",
    "home",
    "hourglass",
    "nodes",
    "pin",
    "plane",
    "mask",
    "power",
    "music",
    "eye",
    "hex",
    "arrows",
    "router",
    "chip",
    "signal1",
    "signal2",
    "signal3",
    "signal",
    "bars1",
    "bars2",
    "bars3",
    "bars4",
    "bars",
)
CHECKOUT_OBJECTS: tuple[str, ...] = ("ring", "phones", "coin", "gift")
BUILTIN_PICTURES: tuple[str, ...] = (*CHECKOUT_PICTURES, *CHECKOUT_FIGURES, *CHECKOUT_OBJECTS)
CHECKOUT_PICTURE_PREFIX = "builtin:"


def known_picture(value: object) -> object:
    """Drop a picture name this version does not have: the tariff's automatic one is shown."""

    if isinstance(value, str) and value.startswith(CHECKOUT_PICTURE_PREFIX):
        return value if value.removeprefix(CHECKOUT_PICTURE_PREFIX) in BUILTIN_PICTURES else None
    return value


_BUILTIN_PICTURE = rf"{CHECKOUT_PICTURE_PREFIX}(?:{'|'.join(BUILTIN_PICTURES)})"
_PICTURE = rf"^(?:{CHECKOUT_LAYOUT_ASSET_URL.pattern}|{_BUILTIN_PICTURE})$"
TariffPicture = Annotated[
    Annotated[str, StringConstraints(pattern=_PICTURE)] | None, BeforeValidator(known_picture)
]
