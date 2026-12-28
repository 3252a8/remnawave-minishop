"""``screens.cabinet.nav`` of ``builder.json``: the menu of the cabinet as a whole.

On a phone the menu takes one of six formats (a bar from edge to edge, an island
over the content, a capsule of icons, a button at the bottom that raises the
sections in a sheet, a round button with the items in a fan, or no menu at all,
the sections as tiles on the home screen); the bar, the island and the capsule
stand at the bottom or on top; an island is aligned; the current item is marked by
a tint, a pill or a line; labels are always shown, only at the current item or
never; the bar has a height and its icons a size. A computer has its own format:
the core's column, a bar on top or the tiles. The items keep the order the theme
gives and may be hidden, except home and the settings.

The values mirror ``frontend/src/lib/theme/looks.ts`` and ``frontend/src/lib/theme/nav.ts``.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from config.webapp_themes_models import (
    NAV_ITEMS_LIMIT,
    NAV_PINNED_ITEMS,
    NavActive,
    NavDesktop,
    NavLabels,
    NavPlace,
    NavPosition,
    nav_item_known,
)

# Formats of the menu on a phone (``data-nav``).
NavFormat = Literal["bar", "island", "seg", "sheet", "fab", "launcher"]
NAV_HEIGHT_MIN = 44
NAV_HEIGHT_MAX = 76
NAV_HEIGHT_STEP = 2
NAV_ICON_MIN = 16
NAV_ICON_MAX = 28


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class BuilderNavPhone(_Strict):
    format: NavFormat | None = None
    # The edge the bar, the island or the capsule stands at; without it the bar and
    # the island stand at the bottom, the capsule on top. The other formats keep theirs.
    place: NavPlace | None = None
    # How the island is aligned; the other formats have nothing to align.
    position: NavPosition | None = None
    active: NavActive | None = None
    labels: NavLabels | None = None
    height: int | None = Field(
        default=None, ge=NAV_HEIGHT_MIN, le=NAV_HEIGHT_MAX, multiple_of=NAV_HEIGHT_STEP
    )
    icon: int | None = Field(default=None, ge=NAV_ICON_MIN, le=NAV_ICON_MAX)


class BuilderNavDesktop(_Strict):
    format: NavDesktop | None = None


class BuilderNavItem(_Strict):
    # A section of the core (``home``, ``invite``, …) or a page of a plugin (``<plugin>:<view>``).
    id: str
    hidden: bool = False

    @field_validator("id")
    @classmethod
    def _known(cls, value: str) -> str:
        if not nav_item_known(value):
            raise ValueError("a section of the cabinet or a page of a plugin (<plugin>:<view>)")
        return value

    @field_validator("hidden")
    @classmethod
    def _not_pinned(cls, value: bool, info: Any) -> bool:
        if value and info.data.get("id") in NAV_PINNED_ITEMS:
            raise ValueError("home and the settings cannot be hidden")
        return value


class BuilderNav(_Strict):
    phone: BuilderNavPhone = Field(default_factory=BuilderNavPhone)
    desktop: BuilderNavDesktop = Field(default_factory=BuilderNavDesktop)
    # The order of the items; those it does not list follow in the core's order.
    items: list[BuilderNavItem] = Field(default_factory=list, max_length=NAV_ITEMS_LIMIT)

    @field_validator("items")
    @classmethod
    def _unique(cls, value: list[BuilderNavItem]) -> list[BuilderNavItem]:
        ids = [item.id for item in value]
        if len(ids) != len(set(ids)):
            raise ValueError("every item is listed once")
        return value


def nav_looks(nav: BuilderNav) -> dict[str, Any]:
    """The shell settings of the menu (``data-nav``, ``data-nav-place``, …)."""
    phone = nav.phone
    out: dict[str, Any] = {}
    if phone.format:
        out["nav"] = phone.format
    if phone.place:
        out["nav_place"] = phone.place
    if phone.position:
        out["nav_pos"] = phone.position
    if phone.active:
        out["nav_active"] = phone.active
    if phone.labels:
        out["nav_labels"] = phone.labels
    if phone.height is not None:
        out["nav_height"] = "own"
    if phone.icon is not None:
        out["nav_icon"] = "own"
    if nav.desktop.format:
        out["nav_desktop"] = nav.desktop.format
    return out


def nav_tokens(nav: BuilderNav) -> dict[str, str]:
    """The height of the menu and the size of its icons (``navTokens()`` of ``nav.ts``)."""
    numbers = {"--bottom-nav-height": nav.phone.height, "--nav-icon": nav.phone.icon}
    return {name: f"{value}px" for name, value in numbers.items() if value is not None}


def nav_layout(nav: BuilderNav) -> dict[str, Any]:
    """The order of the menu and its hidden items (``layout.nav``); empty when the core's."""
    if not nav.items:
        return {}
    return {
        "order": [item.id for item in nav.items],
        "hidden": [item.id for item in nav.items if item.hidden],
    }
