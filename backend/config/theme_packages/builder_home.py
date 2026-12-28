"""The home screen's registry for the composition (``screens.cabinet.home`` of ``builder.json``).

Blocks: the logo, the hero, the banners, the offers, the subscription, the traffic, the
devices, the balance, the trial, the state of the servers, the group of buttons
(``actions``) and the cabinet's sections as tiles (``sections``), always there where the
cabinet has no menu. Some have variants: the subscription its eight views beside the core's
card, the hero its own three, the logo, the traffic and the devices theirs. The buttons of the
group: install, pay, change the tariff, top up the traffic (regular and premium) and support.

The view of the subscription may also be set without listing the blocks
(``subscription.view``: the shop's «Compact home» moved into a theme); a block wins.

Mirrors ``frontend/src/lib/theme/homeComposition.ts``.
"""

from __future__ import annotations

from typing import get_args

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from config.webapp_theme_composition import (
    HOME_LAYOUT_VARIANTS,
    HOME_UNOUTLINED,
    HOME_WIDE_ON_PHONE,
    HomeButton,
)
from config.webapp_themes_models import HOME_PINNED_BLOCKS, HomeBlock, HomeSubscriptionView

from .builder_art import with_builtins
from .builder_background import media_url
from .builder_composition import (
    BlockOutline,
    BlockPicture,
    BlockWidth,
    ButtonsLayout,
    PhoneWidth,
    PluginBlockName,
    check_card,
    check_phone_width,
    check_plugin_block,
    unique_types,
)
from .builder_hero import BuilderHero, BuilderHeroFrames, HeroSize, HeroView

# Every variant a block of the list may have.
HOME_BLOCK_VARIANTS: dict[str, tuple[str, ...]] = {
    **HOME_LAYOUT_VARIANTS,
    "subscription": get_args(HomeSubscriptionView),
    "hero": get_args(HeroView),
}


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class BuilderHeroParams(_Strict):
    """What the hero block draws besides its view: its height and the own pictures."""

    size: HeroSize | None = None
    picture: str | None = None
    frames: BuilderHeroFrames = Field(default_factory=BuilderHeroFrames)
    pixelated: bool | None = None

    _media = field_validator("picture")(with_builtins(media_url))


class BuilderHomeBlock(_Strict):
    type: HomeBlock | PluginBlockName
    variant: str | None = None
    width: BlockWidth = 6
    phone_width: PhoneWidth | None = None
    hidden: bool = False
    params: BuilderHeroParams | None = None
    kept: bool = False
    outline: BlockOutline | None = None
    picture: BlockPicture | None = None

    @model_validator(mode="after")
    def _registry(self) -> BuilderHomeBlock:
        check_plugin_block(self)
        check_card(self, HOME_UNOUTLINED)
        check_phone_width(self, HOME_WIDE_ON_PHONE)
        if self.hidden and self.type in HOME_PINNED_BLOCKS:
            raise ValueError("the buttons to connect and to pay cannot be hidden")
        if self.variant is not None and self.variant not in HOME_BLOCK_VARIANTS.get(self.type, ()):
            raise ValueError(f"the block {self.type} has no variant {self.variant}")
        if self.params is not None and self.type != "hero":
            raise ValueError("only the hero has parameters")
        return self


class BuilderHomeButton(_Strict):
    type: HomeButton
    hidden: bool = False


class BuilderHomeButtons(_Strict):
    layout: ButtonsLayout | None = None
    # The order of the buttons; those it does not list follow in the core's order.
    items: list[BuilderHomeButton] = Field(default_factory=list, max_length=6)

    _items = field_validator("items")(unique_types)


def block_of(blocks: list[BuilderHomeBlock], kind: str) -> BuilderHomeBlock | None:
    return next((block for block in blocks if block.type == kind), None)


def home_subscription_view(blocks: list[BuilderHomeBlock], view: str | None) -> str | None:
    """The view of the subscription: its block's variant, else ``subscription.view``."""
    block = block_of(blocks, "subscription")
    return block.variant if block and block.variant else view


def home_hero(blocks: list[BuilderHomeBlock]) -> BuilderHero:
    """The hero of its block: the view and the parameters; empty without one."""
    block = block_of(blocks, "hero")
    if not block or not block.variant:
        return BuilderHero()
    params = block.params or BuilderHeroParams()
    return BuilderHero.model_validate(
        {
            "view": block.variant,
            "size": params.size,
            "picture": params.picture,
            "frames": params.frames,
            "pixelated": params.pixelated,
        }
    )


def logo_hidden(blocks: list[BuilderHomeBlock]) -> bool:
    block = block_of(blocks, "logo")
    return bool(block and block.hidden)
