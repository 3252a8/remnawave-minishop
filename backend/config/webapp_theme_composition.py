"""The composition of the home screen in the theme entry (``layout.home``), read leniently.

A theme made in the editor lays its home screen out on a grid of six columns: every
block has a width (6 — the whole row, 4 — two thirds, 3 — half, 2 — a third; narrow
blocks stand side by side) and, for some blocks, a variant; the buttons are a group
with a layout, an order and hidden ones; the blocks stand at the top, the middle or
the bottom of the screen with the theme's spacing. Unknown values are dropped, so a
newer server never breaks an older Mini App and the other way round.

Mirrors ``frontend/src/lib/theme/homeComposition.ts``.
"""

from __future__ import annotations

import re
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

# The widths of a block on the grid of six columns.
BLOCK_WIDTHS: tuple[int, ...] = (6, 4, 3, 2)
# On a phone (under 1024 px, where the cabinet is a column of 440 px) a block takes the whole
# row or half of it (frontend/src/lib/theme/phoneWidths.ts); without ``phone_width`` the core
# decides.
PHONE_WIDTHS: tuple[int, ...] = (6, 3)
# Blocks half a phone is too narrow for: they stay in the whole row there.
HOME_WIDE_ON_PHONE = frozenset({"logo", "sections", "hero", "offers", "actions"})
HomeAlign = Literal["start", "center", "end"]
HOME_ALIGNS: tuple[str, ...] = ("start", "center", "end")
HomeButtonsLayout = Literal["stack", "pair", "main_pair", "icons", "tiles"]
HOME_BUTTONS_LAYOUTS: tuple[str, ...] = ("stack", "pair", "main_pair", "icons", "tiles")
# The buttons of the home screen's group, in the core's order.
HomeButton = Literal["install", "pay", "change_tariff", "topup", "topup_premium", "support"]
HOME_BUTTONS: tuple[str, ...] = (
    "install",
    "pay",
    "change_tariff",
    "topup",
    "topup_premium",
    "support",
)
# The core's own buttons: shown unless the theme hides them. The others it shows only
# when it lists them.
HOME_CORE_BUTTONS = frozenset({"install", "pay", "topup", "topup_premium"})
# The variants of the blocks the layout carries (the subscription's is ``looks.home_view``,
# the hero's ``layout.home.hero.view``), the first the core's own.
HOME_LAYOUT_VARIANTS: dict[str, tuple[str, ...]] = {
    "logo": ("center", "left", "big"),
    "traffic": ("bar", "ring", "num"),
    "devices": ("bar", "slots"),
    "balance": ("num",),
    "premium_traffic": ("bar", "ring", "num"),
}
# The spacing of the screen in pixels: between the blocks, at the sides, above them.
HOME_SPACING_BOUNDS: dict[str, tuple[int, int]] = {"gap": (0, 40), "pad": (0, 32), "top": (0, 240)}


# A plugin's block is named as its part of the theme contract, ``plugin.<plugin>.<view>``
# (frontend/src/lib/theme/pluginBlocks.ts); it stands in the lists of any screen.
PLUGIN_BLOCK = re.compile(r"^plugin\.[a-z][a-z0-9_-]{0,63}\.[a-z][a-z0-9-]{1,63}$")


def lenient_blocks(value: Any, blocks: tuple[str, ...]) -> list[str]:
    """The known blocks of a screen and the well-named blocks of plugins, each once."""
    out: list[str] = []
    for item in value if isinstance(value, list) else ():
        if (
            isinstance(item, str)
            and item not in out
            and (item in blocks or PLUGIN_BLOCK.fullmatch(item))
        ):
            out.append(item)
    return out


def lenient_widths(value: Any, blocks: tuple[str, ...]) -> dict[str, int]:
    """``{block: width}`` with only known blocks and widths other than the whole row."""
    if not isinstance(value, dict):
        return {}
    return {
        block: width
        for block, width in value.items()
        if (block in blocks or PLUGIN_BLOCK.fullmatch(block))
        and width in BLOCK_WIDTHS
        and width != 6
        and not isinstance(width, bool)
    }


def lenient_phone_widths(
    value: Any, blocks: tuple[str, ...], wide: frozenset[str]
) -> dict[str, int]:
    """``{block: width}`` on a phone, of known blocks that may take half of its row."""
    if not isinstance(value, dict):
        return {}
    return {
        block: width
        for block, width in value.items()
        if (block in blocks or PLUGIN_BLOCK.fullmatch(block))
        and block not in wide
        and width in PHONE_WIDTHS
        and not isinstance(width, bool)
    }


# A block's own outline (``outline``): a line, a halo and a tint around its card; unset, the
# accent, 2 px, a halo of 3 px and the tint (frontend/src/lib/theme/blockOutline.ts). Blocks
# without a card of their own have none.
OUTLINE_BOUNDS: dict[str, tuple[int, int]] = {"width": (1, 4), "halo": (0, 8)}
OUTLINE_COLOR = re.compile(r"^#[0-9a-f]{6}$")
HOME_UNOUTLINED = frozenset({"logo", "hero", "actions", "sections"})
# The picture on the free place of a block's card (``picture``): a side, the size in pixels
# and the strength in per cent (frontend/src/lib/theme/blockPicture.ts). The same blocks
# have none; read by ``lenient_pictures`` (``webapp_theme_appearance.py``).
PictureSide = Literal["right", "left"]
PICTURE_SIDES: tuple[str, ...] = ("right", "left")
PICTURE_BOUNDS: dict[str, tuple[int, int]] = {"size": (48, 320), "strength": (10, 100)}


def lenient_outlines(
    value: Any, blocks: tuple[str, ...], unoutlined: frozenset[str]
) -> dict[str, dict[str, Any]]:
    """``{block: outline}`` of known blocks with a card; what is wrong in one is dropped."""
    out: dict[str, dict[str, Any]] = {}
    for block, raw in value.items() if isinstance(value, dict) else ():
        known = block in blocks or PLUGIN_BLOCK.fullmatch(block)
        if not known or block in unoutlined or not isinstance(raw, dict):
            continue
        outline: dict[str, Any] = {}
        if isinstance(raw.get("color"), str) and OUTLINE_COLOR.fullmatch(raw["color"]):
            outline["color"] = raw["color"]
        for name, (low, high) in OUTLINE_BOUNDS.items():
            number = raw.get(name)
            if isinstance(number, int) and not isinstance(number, bool) and low <= number <= high:
                outline[name] = number
        if isinstance(raw.get("tint"), bool):
            outline["tint"] = raw["tint"]
        out[block] = outline
    return out


def lenient_variants(value: Any) -> dict[str, str]:
    """``{block: variant}`` with only known blocks and their variants."""
    if not isinstance(value, dict):
        return {}
    return {
        block: variant
        for block, variant in value.items()
        if variant in HOME_LAYOUT_VARIANTS.get(block, ())
    }


def _buttons(value: Any) -> list[str]:
    out: list[str] = []
    if isinstance(value, list):
        for item in value:
            if item in HOME_BUTTONS and item not in out:
                out.append(item)
    return out


class HomeButtonsEntry(BaseModel):
    """The group of buttons: its layout, the order and the hidden ones."""

    model_config = ConfigDict(extra="ignore")

    layout: HomeButtonsLayout | None = None
    order: list[str] = Field(default_factory=list)
    hidden: list[str] = Field(default_factory=list)

    @field_validator("layout", mode="before")
    @classmethod
    def _lenient_layout(cls, value: Any) -> Any:
        return value if value in HOME_BUTTONS_LAYOUTS else None

    @field_validator("order", "hidden", mode="before")
    @classmethod
    def _known(cls, value: Any) -> list[str]:
        return _buttons(value)

    @classmethod
    def lenient(cls, value: Any) -> HomeButtonsEntry | None:
        if isinstance(value, HomeButtonsEntry):
            return value
        return cls.model_validate(value) if isinstance(value, dict) else None


class HomeSpacing(BaseModel):
    """The spacing of the screen in pixels; a value out of its bounds is dropped."""

    model_config = ConfigDict(extra="ignore")

    gap: int | None = None
    pad: int | None = None
    top: int | None = None

    @field_validator("gap", "pad", "top", mode="before")
    @classmethod
    def _bounded(cls, value: Any, info: Any) -> int | None:
        low, high = HOME_SPACING_BOUNDS[str(info.field_name)]
        if isinstance(value, bool) or not isinstance(value, int) or not low <= value <= high:
            return None
        return value

    @classmethod
    def lenient(cls, value: Any) -> HomeSpacing | None:
        if isinstance(value, HomeSpacing):
            return value
        if not isinstance(value, dict):
            return None
        spacing = cls.model_validate(value)
        return spacing if spacing.model_dump(exclude_none=True) else None
