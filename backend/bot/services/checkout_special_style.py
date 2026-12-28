"""The window's own look over the theme's: «special style» of a checkout template (v2).

A template of schema 1 held its look in fields of the template itself (`surface.corners`,
`surface.edges`, `surface.palette`, `surface.tiles`, `typography.title_font`, `density`).
From schema 2 these six are one block, `special_style { enabled, … }`; off, the purchase
windows look like the shop's theme. The block and the six fields of schema 1 are kept in
step: a template that writes down `special_style` sets the fields from it, one that does
not gets the block from its fields. So a stored copy of schema 1 opens with the special
style on and exactly its values listed, and looks as before; one without them
follows the theme. `frontend/src/lib/checkout/specialStyle.ts` does the same.

The sizes of the print (`typography.title|price`) and the alignment of the cards stay with
the template: they are how the window is laid out, not its style.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict

SpecialSurface = Literal["cards", "lines"]
# Only square corners differ from the theme for now: a number is the theme's own scale.
SpecialRadius = Literal[0]
SpecialTitleFont = Literal["serif", "grotesque"]
SpecialTiles = Literal["plain", "glass"]
SpecialDensity = Literal["compact", "regular", "relaxed"]
SpecialPalette = Literal["paper", "studio"]

SPECIAL_STYLE_FIELDS = ("surface", "radius", "title_font", "tiles", "density", "palette")

# What the fields of schema 1 say when the window has no look of its own.
_V1_DEFAULTS: dict[str, Any] = {
    "corners": "theme",
    "edges": "cards",
    "palette": "theme",
    "tiles": "plain",
    "title_font": "theme",
    "density": "regular",
}


class CheckoutSpecialStyle(BaseModel):
    """`special_style` of a template: a short list of differences from the theme."""

    model_config = ConfigDict(extra="forbid")

    enabled: bool = False
    surface: SpecialSurface | None = None
    radius: SpecialRadius | None = None
    title_font: SpecialTitleFont | None = None
    tiles: SpecialTiles | None = None
    density: SpecialDensity | None = None
    palette: SpecialPalette | None = None

    def values(self) -> dict[str, Any]:
        """The differences it lists, whether on or off."""
        return {
            name: value
            for name in SPECIAL_STYLE_FIELDS
            if (value := getattr(self, name)) is not None
        }


def _v1(layout: Mapping[str, Any]) -> dict[str, Any]:
    surface = layout.get("surface") or {}
    typography = layout.get("typography") or {}
    return {
        "corners": surface.get("corners", _V1_DEFAULTS["corners"]),
        "edges": surface.get("edges", _V1_DEFAULTS["edges"]),
        "palette": surface.get("palette", _V1_DEFAULTS["palette"]),
        "tiles": surface.get("tiles", _V1_DEFAULTS["tiles"]),
        "title_font": typography.get("title_font", _V1_DEFAULTS["title_font"]),
        "density": layout.get("density", _V1_DEFAULTS["density"]),
    }


def special_style_of(layout: Mapping[str, Any]) -> dict[str, Any]:
    """The block a template of schema 1 has: on, with the fields that differ from the theme."""

    v1 = _v1(layout)
    values: dict[str, Any] = {}
    if v1["edges"] != _V1_DEFAULTS["edges"]:
        values["surface"] = v1["edges"]
    if v1["corners"] == "square":
        values["radius"] = 0
    if v1["title_font"] != _V1_DEFAULTS["title_font"]:
        values["title_font"] = v1["title_font"]
    if v1["tiles"] != _V1_DEFAULTS["tiles"]:
        values["tiles"] = v1["tiles"]
    if v1["density"] != _V1_DEFAULTS["density"]:
        values["density"] = v1["density"]
    if v1["palette"] != _V1_DEFAULTS["palette"]:
        values["palette"] = v1["palette"]
    return {"enabled": bool(values), **values}


def with_special_style(layout: dict[str, Any], special: Mapping[str, Any]) -> dict[str, Any]:
    """`layout` whose fields of schema 1 say what `special` does: off, nothing of its own."""

    style = CheckoutSpecialStyle.model_validate(special)
    on = style.values() if style.enabled else {}
    surface = dict(layout.get("surface") or {})
    surface.update(
        {
            "corners": "square" if on.get("radius") == 0 else "theme",
            "edges": on.get("surface", _V1_DEFAULTS["edges"]),
            "palette": on.get("palette", _V1_DEFAULTS["palette"]),
            "tiles": on.get("tiles", _V1_DEFAULTS["tiles"]),
        }
    )
    typography = dict(layout.get("typography") or {})
    typography["title_font"] = on.get("title_font", _V1_DEFAULTS["title_font"])
    return {
        **layout,
        "surface": surface,
        "typography": typography,
        "density": on.get("density", _V1_DEFAULTS["density"]),
        "special_style": style.model_dump(exclude_none=True),
    }
