"""The cabinet's other screens in the theme entry (``layout.<screen>``), read leniently.

A theme made in the editor lays out «Devices», «Bonuses», «Settings» and «Support» on the
grid of the home screen (``webapp_theme_composition.py``): every block has its place in
the order, a width (6 — the whole row, 4, 3, 2), a variant where the screen offers some,
and may be hidden unless it is one that always stays; a computer may have an arrangement of
its own; the blocks stand at the top, the middle or the bottom with the theme's spacing.
Unknown values are dropped, so a newer server never breaks an older Mini App and the other
way round.

Mirrors ``frontend/src/lib/theme/screensComposition.ts`` (the registries) and
``frontend/src/lib/webapp/screenLayout.ts`` (the reading).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, ClassVar, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from config.webapp_theme_appearance import lenient_pictures
from config.webapp_theme_composition import (
    HOME_ALIGNS,
    PLUGIN_BLOCK,
    HomeAlign,
    HomeSpacing,
    lenient_blocks,
    lenient_outlines,
    lenient_phone_widths,
    lenient_widths,
)
from config.webapp_theme_devices import lenient_devices_params


@dataclass(frozen=True)
class ScreenRegistry:
    """What a screen offers: its blocks in the core's order, the variants of the blocks
    (the first the core's own), the blocks that never hide and those it shows only when
    a theme lists them."""

    blocks: tuple[str, ...]
    variants: dict[str, tuple[str, ...]]
    pinned: frozenset[str]
    off_by_default: frozenset[str] = field(default_factory=frozenset)
    # Blocks without a card of their own: no outline and no picture
    # (frontend/src/lib/theme/blockOutline.ts, blockPicture.ts).
    unoutlined: frozenset[str] = field(default_factory=frozenset)
    # Blocks half a phone is too narrow for (``phone_width``).
    wide_on_phone: frozenset[str] = field(default_factory=frozenset)


DevicesBlock = Literal["summary", "topup", "list"]
BonusesBlock = Literal["gifts", "codes", "referrals"]
SettingsGroup = Literal["profile", "account", "codes", "general", "look", "menu"]
SupportBlock = Literal["start", "help", "list", "chat"]

DEVICES_BLOCKS: tuple[str, ...] = ("summary", "topup", "list")
BONUSES_BLOCKS: tuple[str, ...] = ("gifts", "codes", "referrals")
SETTINGS_GROUPS: tuple[str, ...] = ("profile", "account", "codes", "general", "look", "menu")
SUPPORT_BLOCKS: tuple[str, ...] = ("start", "help", "list", "chat")
# Groups of «Settings» a theme may hide: the activation codes stay in «Bonuses».
SETTINGS_OPTIONAL_GROUPS = frozenset({"profile", "codes"})

_CODES_VIEWS = ("card", "line", "ticket")

SCREEN_REGISTRIES: dict[str, ScreenRegistry] = {
    "devices": ScreenRegistry(
        blocks=DEVICES_BLOCKS,
        variants={
            "summary": ("bar", "seats", "number", "stage", "line"),
            "list": ("cards", "list", "shelf", "focus"),
        },
        pinned=frozenset({"list"}),
        unoutlined=frozenset({"topup", "list"}),
        wide_on_phone=frozenset({"list"}),
    ),
    "bonuses": ScreenRegistry(
        blocks=BONUSES_BLOCKS,
        variants={
            "gifts": ("card", "box", "line"),
            "codes": _CODES_VIEWS,
            "referrals": ("card", "offer", "road", "invite"),
        },
        # Nothing of «Bonuses» is hidden: the activation codes and the gifts stay there.
        pinned=frozenset(BONUSES_BLOCKS),
        unoutlined=frozenset({"referrals"}),
        wide_on_phone=frozenset({"referrals"}),
    ),
    "settings": ScreenRegistry(
        blocks=SETTINGS_GROUPS,
        variants={
            "profile": ("card", "line", "pass"),
            "account": ("list", "panel", "values", "channels"),
            "codes": _CODES_VIEWS,
            "general": ("list", "foot"),
            "look": ("list", "scenes", "switches"),
            "menu": ("list", "chips", "showcase"),
        },
        pinned=frozenset(SETTINGS_GROUPS) - SETTINGS_OPTIONAL_GROUPS,
        wide_on_phone=frozenset({"account", "general", "look", "menu"}),
    ),
    "support": ScreenRegistry(
        blocks=SUPPORT_BLOCKS,
        variants={"list": ("list", "statuses")},
        pinned=frozenset({"start", "list"}),
        off_by_default=frozenset({"chat"}),
        wide_on_phone=frozenset({"help", "list", "chat"}),
    ),
}


# The hidden blocks of plugins (``layout.plugins``), by the screen of the cabinet as the
# Mini App names it.
PLUGIN_SCREENS: tuple[str, ...] = ("home", "devices", "invite", "support", "settings")
PLUGIN_BLOCKS_LIMIT = 64


def lenient_plugins(value: Any) -> dict[str, dict[str, list[str]]] | None:
    """``{screen: {"hidden": [block, …]}}`` with only known screens and well-named blocks."""
    out: dict[str, dict[str, list[str]]] = {}
    for screen, entry in value.items() if isinstance(value, dict) else ():
        hidden = entry.get("hidden") if isinstance(entry, dict) else None
        named = [
            block
            for block in (hidden if isinstance(hidden, list) else [])
            if isinstance(block, str) and PLUGIN_BLOCK.fullmatch(block)
        ]
        if screen in PLUGIN_SCREENS and named:
            out[screen] = {"hidden": named[:PLUGIN_BLOCKS_LIMIT]}
    return out or None


class ScreenArrangement(BaseModel):
    """An order of a screen's blocks, the hidden ones, their widths and variants."""

    model_config = ConfigDict(extra="ignore")

    SCREEN: ClassVar[str] = ""

    order: list[str] = Field(default_factory=list)
    hidden: list[str] = Field(default_factory=list)
    width: dict[str, int] = Field(default_factory=dict)
    variant: dict[str, str] = Field(default_factory=dict)
    # The blocks of plugins that only keep their place among the listed (``kept``).
    kept: list[str] = Field(default_factory=list)
    outline: dict[str, dict[str, Any]] = Field(default_factory=dict)
    picture: dict[str, dict[str, Any]] = Field(default_factory=dict)

    @classmethod
    def registry(cls) -> ScreenRegistry:
        return SCREEN_REGISTRIES[cls.SCREEN]

    @field_validator("order", mode="before")
    @classmethod
    def _known_order(cls, value: Any) -> list[str]:
        return lenient_blocks(value, cls.registry().blocks)

    @field_validator("hidden", mode="before")
    @classmethod
    def _known_hidden(cls, value: Any) -> list[str]:
        free = set(cls.registry().blocks) - cls.registry().pinned
        return [block for block in lenient_blocks(value, tuple(free)) if block in free]

    @field_validator("kept", mode="before")
    @classmethod
    def _known_kept(cls, value: Any) -> list[str]:
        return lenient_blocks(value, ())

    @field_validator("width", mode="before")
    @classmethod
    def _lenient_width(cls, value: Any) -> dict[str, int]:
        return lenient_widths(value, cls.registry().blocks)

    @field_validator("outline", mode="before")
    @classmethod
    def _lenient_outline(cls, value: Any) -> dict[str, dict[str, Any]]:
        return lenient_outlines(value, cls.registry().blocks, cls.registry().unoutlined)

    @field_validator("picture", mode="before")
    @classmethod
    def _lenient_picture(cls, value: Any) -> dict[str, dict[str, Any]]:
        return lenient_pictures(value, cls.registry().blocks, cls.registry().unoutlined)

    @field_validator("variant", mode="before")
    @classmethod
    def _lenient_variant(cls, value: Any) -> dict[str, str]:
        if not isinstance(value, dict):
            return {}
        variants = cls.registry().variants
        return {
            block: variant
            for block, variant in value.items()
            if isinstance(variant, str) and variant in variants.get(block, ())
        }


class ScreenLayoutEntry(ScreenArrangement):
    """A screen of a theme built from settings; nothing set = the core's own."""

    # A computer has no use for it, so its own arrangement does not carry it.
    phone_width: dict[str, int] = Field(default_factory=dict)
    align: HomeAlign | None = None
    spacing: HomeSpacing | None = None

    @field_validator("phone_width", mode="before")
    @classmethod
    def _lenient_phone_width(cls, value: Any) -> dict[str, int]:
        registry = cls.registry()
        return lenient_phone_widths(value, registry.blocks, registry.wide_on_phone)

    @field_validator("align", mode="before")
    @classmethod
    def _lenient_align(cls, value: Any) -> Any:
        return value if value in HOME_ALIGNS else None

    @field_validator("spacing", mode="before")
    @classmethod
    def _lenient_spacing(cls, value: Any) -> HomeSpacing | None:
        return HomeSpacing.lenient(value)

    @classmethod
    def lenient(cls, value: Any) -> Any:
        return value if isinstance(value, dict | cls) else None


def _desktop(value: Any) -> Any:
    return value if isinstance(value, dict | ScreenArrangement) else None


class DevicesArrangement(ScreenArrangement):
    SCREEN: ClassVar[str] = "devices"
    # The status of the places and what a device shows (webapp_theme_devices.py).
    params: dict[str, dict[str, Any]] = Field(default_factory=dict)

    @field_validator("params", mode="before")
    @classmethod
    def _lenient_params(cls, value: Any) -> dict[str, dict[str, Any]]:
        return lenient_devices_params(value)


class DevicesLayout(DevicesArrangement, ScreenLayoutEntry):
    desktop: DevicesArrangement | None = None

    @field_validator("desktop", mode="before")
    @classmethod
    def _lenient_desktop(cls, value: Any) -> Any:
        return _desktop(value)


class BonusesArrangement(ScreenArrangement):
    SCREEN: ClassVar[str] = "bonuses"


class BonusesLayout(ScreenLayoutEntry):
    SCREEN: ClassVar[str] = "bonuses"
    desktop: BonusesArrangement | None = None

    @field_validator("desktop", mode="before")
    @classmethod
    def _lenient_desktop(cls, value: Any) -> Any:
        return _desktop(value)


class SettingsArrangement(ScreenArrangement):
    SCREEN: ClassVar[str] = "settings"


class SettingsLayout(ScreenLayoutEntry):
    SCREEN: ClassVar[str] = "settings"
    desktop: SettingsArrangement | None = None

    @field_validator("desktop", mode="before")
    @classmethod
    def _lenient_desktop(cls, value: Any) -> Any:
        return _desktop(value)


class SupportArrangement(ScreenArrangement):
    SCREEN: ClassVar[str] = "support"


class SupportLayout(ScreenLayoutEntry):
    SCREEN: ClassVar[str] = "support"
    desktop: SupportArrangement | None = None

    @field_validator("desktop", mode="before")
    @classmethod
    def _lenient_desktop(cls, value: Any) -> Any:
        return _desktop(value)
