"""``style.background`` of ``builder.json``: what lies behind the cabinet's screens.

A colour, a pattern (dots, a grid of lines), the light of the accent, the stage of
the purchase windows, the light of the customer's tariff, rendered shapes for glass to
blur (``public/checkout-art/shapes``, or up to three glass figures of the media library)
or a picture of the shop's media library, one for the dark scheme, one for the light and
one for a phone. The pattern and the lights are drawn by the core on a layer of their own under the
content (``styles/theme-background.css``, ``core.looks``); a picture is a variable
of the shell (``--bg-media-*``), which the first frame and the Mini App set.

Numbers have bounds. Mirrors ``frontend/src/lib/theme/background.ts``.
"""

from __future__ import annotations

import re
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from config.checkout_art import CHECKOUT_LAYOUT_ASSET_PATH
from config.webapp_theme_appearance import BgGrain, BgTint

from .builder_art import BACKGROUND_FIGURES, theme_figures, with_builtins

BackgroundKind = Literal["plain", "dots", "grid", "light", "scene", "tariff", "media", "shapes"]
BackgroundPlace = Literal["top", "center", "corners"]
BackgroundFit = Literal["cover", "contain", "tile"]
BackgroundPosition = Literal["center", "top", "bottom"]
BackgroundMotion = Literal["none", "shimmer", "drift", "spin", "breathe"]
BackgroundDesign = Literal[
    "soft", "rays", "horizon", "duo", "spheres", "rings", "ribbons", "figures"
]
# The drawings each kind has; the first is the core's own (no attribute).
BACKGROUND_DESIGNS: dict[str, tuple[str, ...]] = {
    "light": ("soft", "rays", "horizon"),
    "tariff": ("soft", "duo"),
    "shapes": ("spheres", "rings", "ribbons", "figures"),
}
# Bounds of the numbers: (from, to).
BACKGROUND_SIZE = (1, 6)  # a dot or a line, px
BACKGROUND_STEP = (8, 48)  # between dots or lines, px
BACKGROUND_ALPHA = (5, 60)  # strength of a pattern or a light, %
BACKGROUND_DIM = (0, 80)  # a shade over a picture, %
BACKGROUND_SPEED = (1, 5)  # the pace of a light or the shapes, slow to fast
BACKGROUND_TILE = (8, 512)  # the width of a tile of a picture, px
BACKGROUND_SCALE = (60, 140)  # the figures of the media library, % of the core's size
# A colour of the shapes' gradient.
BACKGROUND_COLOR = r"^#[0-9a-f]{6}$"
# A picture of the shop's media library (its public address).
MEDIA_URL = re.compile(
    "^" + re.escape(CHECKOUT_LAYOUT_ASSET_PATH) + r"/[0-9a-f]{64}\.(png|jpg|webp|svg)$"
)


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


def media_url(value: str | None) -> str | None:
    if value is not None and not MEDIA_URL.fullmatch(value):
        raise ValueError("a picture of the media library")
    return value


class BuilderBackgroundParams(_Strict):
    """What a kind of background takes; the others are left as they are."""

    # Dots and the grid.
    size: int | None = Field(default=None, ge=BACKGROUND_SIZE[0], le=BACKGROUND_SIZE[1])
    step: int | None = Field(default=None, ge=BACKGROUND_STEP[0], le=BACKGROUND_STEP[1])
    # A pattern, the light of the accent, the stage, the light of the tariff.
    alpha: int | None = Field(default=None, ge=BACKGROUND_ALPHA[0], le=BACKGROUND_ALPHA[1])
    # Where the light of the accent comes from.
    place: BackgroundPlace | None = None
    # A picture.
    dim: int | None = Field(default=None, ge=BACKGROUND_DIM[0], le=BACKGROUND_DIM[1])
    fit: BackgroundFit | None = None
    position: BackgroundPosition | None = None
    tile: int | None = Field(default=None, ge=BACKGROUND_TILE[0], le=BACKGROUND_TILE[1])
    pixelated: bool | None = None
    # How a light moves (the light, the stage, the tariff's) and how fast.
    motion: BackgroundMotion | None = None
    speed: int | None = Field(default=None, ge=BACKGROUND_SPEED[0], le=BACKGROUND_SPEED[1])
    # The drawing of a kind (``BACKGROUND_DESIGNS``).
    design: BackgroundDesign | None = None
    # The two colours of the shapes (unset, kin of the accent) and the grain over them.
    color_from: str | None = Field(default=None, pattern=BACKGROUND_COLOR)
    color_to: str | None = Field(default=None, pattern=BACKGROUND_COLOR)
    grain: BgGrain | None = None
    # The figures of the media library: in those colours or in their own, and how large.
    tint: BgTint | None = None
    scale: int | None = Field(default=None, ge=BACKGROUND_SCALE[0], le=BACKGROUND_SCALE[1])

    @field_validator("grain", mode="before")
    @classmethod
    def _switch(cls, value: Any) -> Any:
        """The grain was a switch before it had strengths: on, the core's own; off, none."""
        return {True: None, False: "none"}[value] if isinstance(value, bool) else value


class BuilderBackgroundMedia(_Strict):
    """The picture for each scheme and for a phone (below 1024 px); each falls back to dark.

    ``figures``: the glass of the drawing ``figures`` of the shapes, the nearest first."""

    dark: str | None = None
    light: str | None = None
    phone: str | None = None
    figures: list[str] | None = Field(default=None, max_length=BACKGROUND_FIGURES)

    _media = field_validator("dark", "light", "phone")(with_builtins(media_url))
    _figures = field_validator("figures")(theme_figures)


class BuilderBackground(_Strict):
    kind: BackgroundKind | None = None
    params: BuilderBackgroundParams = Field(default_factory=BuilderBackgroundParams)
    media: BuilderBackgroundMedia = Field(default_factory=BuilderBackgroundMedia)

    @model_validator(mode="after")
    def _design(self) -> BuilderBackground:
        design = self.params.design
        kind = self.kind
        if (
            design is not None
            and kind is not None
            and design not in BACKGROUND_DESIGNS.get(kind, ())
        ):
            raise ValueError(f"the background {self.kind} has no drawing {design}")
        return self


def background_fields(background: BuilderBackground, material: str | None = None) -> dict[str, Any]:
    """Looks, tokens and pictures of the theme entry (``merge_compiled`` puts them in).

    Glass needs something to blur: a theme that chooses no background gets the shapes with
    it. A chosen background, the plain one too, is never changed by the material."""
    params = background.params
    looks: dict[str, Any] = {}
    if background.kind:
        looks["background"] = background.kind
    elif material in ("glass", "crystal"):
        looks["background"] = "shapes"
    for name in ("place", "fit", "position", "motion", "design", "tint"):
        if value := getattr(params, name):
            looks[f"bg_{name}"] = value
    if params.grain:
        looks["bg_grain"] = params.grain
    if params.pixelated:
        looks["bg_pixels"] = "crisp"
    tokens: dict[str, Any] = {}
    for name, color in (("from", params.color_from), ("to", params.color_to)):
        if color:
            tokens[f"--bg-{name}"] = color
    for name, unit in (
        ("size", "px"),
        ("step", "px"),
        ("alpha", "%"),
        ("dim", "%"),
        ("tile", "px"),
        ("speed", ""),
        ("scale", ""),
    ):
        if (value := getattr(params, name)) is not None:
            tokens[f"--bg-{name}"] = f"{value}{unit}"
    media = background.media.model_dump(exclude_none=True)
    out: dict[str, Any] = {"looks": looks, "tokens": tokens}
    if media:
        out["background_media"] = media
    return out


def merge_compiled(out: dict[str, Any], part: dict[str, Any]) -> None:
    """Puts a part of the compiled entry in: looks and tokens over the rest, others as they are."""
    for key, value in part.items():
        if key in ("looks", "tokens"):
            out.setdefault(key, {}).update(value)
        elif value:
            out[key] = value
