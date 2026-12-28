"""``screens.cabinet.home.hero`` of ``builder.json``: the hero of the home screen.

A block of the home screen (``hero`` in its order) with the glass figure of the
customer's tariff on a lit stage, the tariff's picture, or a picture of the shop's
media library. Its frame follows the state of the customer (``data-sub``,
``data-traffic`` on the shell): the figure and the tariff's picture have frames of
the core (grey when nothing is active, a pulse of light when the subscription ends
soon, dimmed when the traffic is spent); an own picture may have a picture of its
own for each state. Without a view the block draws nothing.

Mirrors ``frontend/src/lib/theme/hero.ts``.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from .builder_art import with_builtins
from .builder_background import media_url

HeroView = Literal["glass", "picture", "own"]
HeroSize = Literal["s", "m", "l"]
# The states a frame of an own picture is for: of the subscription, then of the traffic.
HERO_STATES: tuple[str, ...] = ("active", "expiring", "inactive", "trial", "none", "depleted")


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class BuilderHeroFrames(_Strict):
    """An own picture for a state; a state without one shows the hero's own picture."""

    active: str | None = None
    expiring: str | None = None
    inactive: str | None = None
    trial: str | None = None
    none: str | None = None
    depleted: str | None = None

    _media = field_validator(*HERO_STATES)(with_builtins(media_url))


class BuilderHero(_Strict):
    view: HeroView | None = None
    size: HeroSize | None = None
    # The own picture (view «own»).
    picture: str | None = None
    frames: BuilderHeroFrames = Field(default_factory=BuilderHeroFrames)
    # The own pictures scaled pixel by pixel.
    pixelated: bool | None = None

    _media = field_validator("picture")(with_builtins(media_url))


def hero_layout(hero: BuilderHero) -> dict[str, Any]:
    """``layout.home.hero`` of the theme entry; empty when the theme has no hero."""
    if not hero.view:
        return {}
    out: dict[str, Any] = {"view": hero.view}
    if hero.size:
        out["size"] = hero.size
    if hero.view == "own":
        if hero.picture:
            out["picture"] = hero.picture
        if frames := hero.frames.model_dump(exclude_none=True):
            out["frames"] = frames
        if hero.pixelated:
            out["pixelated"] = True
    return out
