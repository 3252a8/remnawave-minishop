"""The composition of a screen of the cabinet in ``builder.json``: one engine for every screen.

A screen is a list of blocks on a grid of six columns — each with its type, a variant
where the screen's registry offers some, a width (6 — the whole row, 4 — two thirds,
3 — half, 2 — a third; narrow blocks stand side by side) and whether it is hidden —
with a group of buttons in a layout, the place of the blocks on the screen and the
spacing. The registry of a screen (``builder_home.py`` for the home screen) says which
types, variants and buttons there are; this module is what every screen shares.

Mirrors ``frontend/src/lib/theme/composition.ts``.
"""

from __future__ import annotations

from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator

from config.webapp_theme_composition import (
    HOME_SPACING_BOUNDS,
    OUTLINE_BOUNDS,
    OUTLINE_COLOR,
    PICTURE_BOUNDS,
    PLUGIN_BLOCK,
    PictureSide,
)

from .builder_art import with_builtins
from .builder_background import media_url

BlockWidth = Literal[6, 4, 3, 2]
# On a phone: the whole row or half of it; unset, the core decides (``phoneWidths.ts``).
PhoneWidth = Literal[6, 3]
# A block of a plugin in a screen's list: its place and width, or only its place among its
# neighbours (``kept``: it looks as the plugin's own place draws it). The variants are the
# core's, the hidden ones ``screens.cabinet.plugins``.
PluginBlockName = Annotated[str, StringConstraints(pattern=PLUGIN_BLOCK.pattern)]
SCREEN_BLOCKS_LIMIT = 48


def check_plugin_block(block: Any) -> bool:
    """Whether the block is a plugin's; it has no variant and is not hidden here."""
    plugin = PLUGIN_BLOCK.fullmatch(block.type) is not None
    if plugin and (block.variant is not None or block.hidden):
        raise ValueError("a plugin's block has a place and a width only")
    if block.kept and not plugin:
        raise ValueError("only a plugin's block keeps its look")
    return plugin


class BlockOutline(BaseModel):
    """A line, a halo and a tint around a block's card; unset: the accent, 2 px, a halo of 3 px
    and the tint."""

    model_config = ConfigDict(extra="forbid")

    color: str | None = Field(default=None, pattern=OUTLINE_COLOR.pattern)
    width: int | None = Field(
        default=None, ge=OUTLINE_BOUNDS["width"][0], le=OUTLINE_BOUNDS["width"][1]
    )
    halo: int | None = Field(
        default=None, ge=OUTLINE_BOUNDS["halo"][0], le=OUTLINE_BOUNDS["halo"][1]
    )
    tint: bool | None = None


class BlockPicture(BaseModel):
    """A glass figure or a picture on a block's card, under its content;
    unset: at the right, in the size and the strength of its kind (``blockPicture.ts``)."""

    model_config = ConfigDict(extra="forbid")

    source: str
    side: PictureSide | None = None
    size: int | None = Field(
        default=None, ge=PICTURE_BOUNDS["size"][0], le=PICTURE_BOUNDS["size"][1]
    )
    strength: int | None = Field(
        default=None, ge=PICTURE_BOUNDS["strength"][0], le=PICTURE_BOUNDS["strength"][1]
    )

    _media = field_validator("source")(with_builtins(media_url))


def check_card(block: Any, unoutlined: frozenset[str]) -> None:
    """A block without a card of its own (the screen's ``unoutlined``) has nothing to outline
    and nowhere to put a picture."""
    if block.type not in unoutlined:
        return
    if block.outline is not None or block.picture is not None:
        raise ValueError(f"{block.type} has no card of its own")


def check_phone_width(block: Any, wide: frozenset[str]) -> None:
    """A block half a phone is too narrow for (the screen's ``wide_on_phone``) has no width of
    its own there."""
    if block.phone_width is not None and block.type in wide:
        raise ValueError(f"{block.type} takes the whole row of a phone")


ScreenAlign = Literal["start", "center", "end"]
ButtonsLayout = Literal["stack", "pair", "main_pair", "icons", "tiles"]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class BuilderSpacing(_Strict):
    """Pixels: between the blocks, at the sides of the screen, above the blocks."""

    gap: int | None = Field(
        default=None, ge=HOME_SPACING_BOUNDS["gap"][0], le=HOME_SPACING_BOUNDS["gap"][1]
    )
    pad: int | None = Field(
        default=None, ge=HOME_SPACING_BOUNDS["pad"][0], le=HOME_SPACING_BOUNDS["pad"][1]
    )
    top: int | None = Field(
        default=None, ge=HOME_SPACING_BOUNDS["top"][0], le=HOME_SPACING_BOUNDS["top"][1]
    )


# The step of the spacing roles --space-1…6 inside the blocks, in pixels: the core's is 4;
# 3 and 5 are the old «compact» and «relaxed» density, which the shell still draws.
INNER_DENSITY = {3: "compact", 4: "regular", 5: "relaxed"}


class BuilderStyleSpacing(BuilderSpacing):
    """The spacing of every screen (``style.spacing``): a screen's own wins where it is
    set. ``inner`` is the step of the spacing inside the blocks."""

    inner: Literal[3, 4, 5] | None = None


def with_common_spacing(own: dict[str, int], common: BuilderStyleSpacing) -> dict[str, int]:
    """A screen's spacing: its own values over the common ones."""
    return {**common.model_dump(include={"gap", "pad", "top"}, exclude_none=True), **own}


def unique_types(items: list[Any]) -> list[Any]:
    """Every block (or button) of a list is listed once."""
    seen = [item.type for item in items]
    if len(seen) != len(set(seen)):
        raise ValueError("every block is listed once")
    return items


def desktop_types(items: list[Any]) -> list[Any]:
    """A computer's own list: no block has a width on a phone there."""
    if any(item.phone_width is not None for item in items):
        raise ValueError("the width on a phone is set in the phone's list")
    return unique_types(items)


def blocks_layout(blocks: list[Any], variants: tuple[str, ...]) -> dict[str, Any]:
    """The arrangement of the theme entry: the order, the hidden, widths other than the
    whole row, the widths on a phone and the variants the layout carries (``variants``: of
    which blocks)."""
    out: dict[str, Any] = {
        "order": [block.type for block in blocks],
        "hidden": [block.type for block in blocks if block.hidden],
    }
    if kept := [block.type for block in blocks if getattr(block, "kept", False)]:
        out["kept"] = kept
    if width := {block.type: block.width for block in blocks if block.width != 6}:
        out["width"] = width
    if phone := {
        block.type: block.phone_width for block in blocks if block.phone_width is not None
    }:
        out["phone_width"] = phone
    if variant := {
        block.type: block.variant for block in blocks if block.variant and block.type in variants
    }:
        out["variant"] = variant
    if outline := {
        block.type: block.outline.model_dump(exclude_none=True)
        for block in blocks
        if getattr(block, "outline", None) is not None
    }:
        out["outline"] = outline
    if picture := {
        block.type: block.picture.model_dump(exclude_none=True)
        for block in blocks
        if getattr(block, "picture", None) is not None
    }:
        out["picture"] = picture
    return out


def buttons_layout(layout: str | None, items: list[Any]) -> dict[str, Any]:
    """The group of buttons of the theme entry: its layout, the order and the hidden ones."""
    out: dict[str, Any] = {}
    if layout:
        out["layout"] = layout
    if items:
        out["order"] = [item.type for item in items]
        out["hidden"] = [item.type for item in items if item.hidden]
    return out


def spacing_layout(spacing: BuilderSpacing) -> dict[str, int]:
    return spacing.model_dump(exclude_none=True)
