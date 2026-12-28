"""The background, the hero and the effects of a theme entry, read leniently.

What ``builder.json`` compiles them into (``config/theme_packages/builder_background.py``,
``builder_hero.py``, ``builder_effects.py``): the kind of background and its places as
looks, its picture of the media library (``background_media``), the hero of the home
screen (``layout.home.hero``) and the effects (``effects``). Like the rest of the entry,
an unknown value is dropped, so a theme written by a newer core still loads.
"""

from __future__ import annotations

import re
from typing import Any, Literal, get_args

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from config.checkout_art import CHECKOUT_LAYOUT_ASSET_PATH
from config.theme_packages.builder_art import builtin_name, theme_figures
from config.webapp_theme_composition import PICTURE_BOUNDS, PICTURE_SIDES, PLUGIN_BLOCK

LookBackground = Literal["plain", "dots", "grid", "light", "scene", "tariff", "media", "shapes"]
BgPlace = Literal["top", "center", "corners"]
BgFit = Literal["cover", "contain", "tile"]
BgPosition = Literal["center", "top", "bottom"]
# The motion of a light (``light``, ``scene``, ``tariff``): none, a shimmer of two layers,
# a slow drift, a turn, a breath of its strength. The shapes have the drift and the breath;
# the other two draw them standing still.
BgMotion = Literal["none", "shimmer", "drift", "spin", "breathe"]
# The drawing of a kind: the soft one of a light (an aura, a halo), rays from above or a
# horizon (the light), two lights (the tariff's); spheres, rings, ribbons or glass figures
# of the media library (the shapes).
BgDesign = Literal["soft", "rays", "horizon", "duo", "spheres", "rings", "ribbons", "figures"]
# The grain over the shapes.
BgGrain = Literal["fine", "medium", "strong", "none"]
# The figures of the media library: in the colours of the shapes, or in their own.
BgTint = Literal["theme", "own"]
BgPixels = Literal["smooth", "crisp"]
# The looks and shell settings these add to ``ThemeLooks`` (``webapp_themes_models.py``).
BACKGROUND_LOOK_FIELDS = ("background",)
BACKGROUND_SHELL_FIELDS = (
    "bg_place",
    "bg_fit",
    "bg_position",
    "bg_motion",
    "bg_design",
    "bg_grain",
    "bg_tint",
    "bg_pixels",
)
MEDIA_URL = re.compile(
    "^" + re.escape(CHECKOUT_LAYOUT_ASSET_PATH) + r"/[0-9a-f]{64}\.(png|jpg|webp|svg)$"
)


def _media(value: Any) -> str | None:
    """A picture of the media library, or a built-in one (``builder_art.py``)."""
    if isinstance(value, str) and (MEDIA_URL.fullmatch(value) or builtin_name(value)):
        return value
    return None


def lenient_pictures(
    value: Any, blocks: tuple[str, ...], unoutlined: frozenset[str]
) -> dict[str, dict[str, Any]]:
    """``{block: picture}`` of known blocks with a card: the picture on the free place of it
    (``layout.<screen>.picture``). Without a source it may name there is no picture; what else
    is wrong in one is dropped."""
    out: dict[str, dict[str, Any]] = {}
    for block, raw in value.items() if isinstance(value, dict) else ():
        known = block in blocks or PLUGIN_BLOCK.fullmatch(block)
        if not known or block in unoutlined or not isinstance(raw, dict):
            continue
        source = _media(raw.get("source"))
        if source is None:
            continue
        picture: dict[str, Any] = {"source": source}
        if raw.get("side") in PICTURE_SIDES:
            picture["side"] = raw["side"]
        for name, (low, high) in PICTURE_BOUNDS.items():
            number = raw.get(name)
            if isinstance(number, int) and not isinstance(number, bool) and low <= number <= high:
                picture[name] = number
        out[block] = picture
    return out


class ThemeBackgroundMedia(BaseModel):
    """The background's picture for each scheme and for a phone; the figures of the shapes."""

    model_config = ConfigDict(extra="ignore")

    dark: str | None = None
    light: str | None = None
    phone: str | None = None
    figures: list[str] | None = None

    _known = field_validator("dark", "light", "phone", mode="before")(_media)
    _figures = field_validator("figures", mode="before")(theme_figures)

    @classmethod
    def lenient(cls, value: Any) -> ThemeBackgroundMedia | None:
        if isinstance(value, ThemeBackgroundMedia):
            return value
        if not isinstance(value, dict):
            return None
        media = cls.model_validate(value)
        return media if any((media.dark, media.light, media.phone, media.figures)) else None


class HomeHeroFrames(BaseModel):
    model_config = ConfigDict(extra="ignore")

    active: str | None = None
    expiring: str | None = None
    inactive: str | None = None
    trial: str | None = None
    none: str | None = None
    depleted: str | None = None

    _known = field_validator(
        "active", "expiring", "inactive", "trial", "none", "depleted", mode="before"
    )(_media)


class HomeHero(BaseModel):
    """The hero of the home screen (``layout.home.hero``)."""

    model_config = ConfigDict(extra="ignore")

    view: Literal["glass", "picture", "own"]
    size: Literal["s", "m", "l"] | None = None
    picture: str | None = None
    frames: HomeHeroFrames | None = None
    pixelated: bool | None = None

    _picture = field_validator("picture", mode="before")(_media)

    @field_validator("size", mode="before")
    @classmethod
    def _lenient_size(cls, value: Any) -> Any:
        return value if value in ("s", "m", "l") else None

    @field_validator("pixelated", mode="before")
    @classmethod
    def _lenient_pixelated(cls, value: Any) -> Any:
        return True if value is True else None

    @field_validator("frames", mode="before")
    @classmethod
    def _lenient_frames(cls, value: Any) -> Any:
        return value if isinstance(value, dict | HomeHeroFrames) else None

    @classmethod
    def lenient(cls, value: Any) -> HomeHero | None:
        if isinstance(value, HomeHero):
            return value
        try:
            return cls.model_validate(value) if isinstance(value, dict) else None
        except ValidationError:
            return None


FallShape = Literal["snow", "heart", "star", "gift", "bolt", "garland", "event"]
FALL_SHAPES: tuple[str, ...] = get_args(FallShape)


class ThemeEffect(BaseModel):
    """An effect of the theme entry: what it draws and when."""

    model_config = ConfigDict(extra="ignore", validate_by_name=True, serialize_by_alias=True)

    id: Literal["fall"]
    when: str
    shape: FallShape | None = None
    amount: Literal["few", "many"] | None = None
    layer: Literal["behind", "over"] | None = None
    start: str | None = Field(default=None, alias="from")
    end: str | None = Field(default=None, alias="to")

    @field_validator("shape", "amount", "layer", mode="before")
    @classmethod
    def _known(cls, value: Any, info: Any) -> Any:
        """A value of a newer core is dropped, not the effect (``themeEffects`` does the same)."""
        known = {"shape": FALL_SHAPES, "amount": ("few", "many"), "layer": ("behind", "over")}
        return value if value in known[info.field_name] else None

    @classmethod
    def lenient_list(cls, value: Any) -> list[ThemeEffect]:
        out: list[ThemeEffect] = []
        for item in value if isinstance(value, list) else []:
            if not isinstance(item, dict):
                continue
            try:
                out.append(cls.model_validate(item))
            except ValidationError:
                continue
        return out[:4]
