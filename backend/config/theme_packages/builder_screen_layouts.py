"""«Devices», «Bonuses», «Settings» and «Support» of ``builder.json``: their blocks.

Every screen is a list of blocks on the grid of the home screen (``builder_composition.py``):
each with its type, a variant where the screen offers some, a width and whether it is
hidden (only the blocks that may be); a computer may have a list of its own; the blocks
stand at the top, the middle or the bottom with the theme's spacing. The registries are
``config/webapp_theme_screens.py``.

Mirrors ``frontend/src/lib/theme/screensBuilder.ts``.
"""

from __future__ import annotations

from typing import Any, ClassVar

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from config.webapp_theme_screens import (
    SCREEN_REGISTRIES,
    BonusesBlock,
    DevicesBlock,
    SettingsGroup,
    SupportBlock,
)

from .builder_composition import (
    SCREEN_BLOCKS_LIMIT,
    BlockOutline,
    BlockPicture,
    BlockWidth,
    BuilderSpacing,
    PhoneWidth,
    PluginBlockName,
    ScreenAlign,
    blocks_layout,
    check_card,
    check_phone_width,
    check_plugin_block,
    desktop_types,
    spacing_layout,
)
from .builder_devices import (
    BuilderDevicesParams,
    check_devices_params,
    devices_params_layout,
)


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class _ScreenBlock(_Strict):
    SCREEN: ClassVar[str] = ""

    type: str
    variant: str | None = None
    width: BlockWidth = 6
    phone_width: PhoneWidth | None = None
    hidden: bool = False
    kept: bool = False
    outline: BlockOutline | None = None
    picture: BlockPicture | None = None

    @model_validator(mode="after")
    def _known(self) -> _ScreenBlock:
        check_card(self, SCREEN_REGISTRIES[self.SCREEN].unoutlined)
        check_phone_width(self, SCREEN_REGISTRIES[self.SCREEN].wide_on_phone)
        if check_plugin_block(self):
            return self
        registry = SCREEN_REGISTRIES[self.SCREEN]
        if self.variant is not None and self.variant not in registry.variants.get(self.type, ()):
            raise ValueError(f"{self.type} has no variant {self.variant}")
        if self.hidden and self.type in registry.pinned:
            raise ValueError(f"{self.type} always stays on the screen")
        return self


class BuilderDevicesBlock(_ScreenBlock):
    SCREEN: ClassVar[str] = "devices"
    type: DevicesBlock | PluginBlockName
    # The status of the places or what a device shows (builder_devices.py).
    params: BuilderDevicesParams | None = None

    @model_validator(mode="after")
    def _own_params(self) -> BuilderDevicesBlock:
        check_devices_params(self)
        return self


class BuilderBonusesBlock(_ScreenBlock):
    SCREEN: ClassVar[str] = "bonuses"
    type: BonusesBlock | PluginBlockName


class BuilderSettingsGroup(_ScreenBlock):
    SCREEN: ClassVar[str] = "settings"
    type: SettingsGroup | PluginBlockName


class BuilderSupportBlock(_ScreenBlock):
    SCREEN: ClassVar[str] = "support"
    type: SupportBlock | PluginBlockName


class BuilderDevicesDesktop(_Strict):
    blocks: list[BuilderDevicesBlock] = Field(default_factory=list, max_length=SCREEN_BLOCKS_LIMIT)

    _blocks = field_validator("blocks")(desktop_types)


class BuilderBonusesDesktop(_Strict):
    blocks: list[BuilderBonusesBlock] = Field(default_factory=list, max_length=SCREEN_BLOCKS_LIMIT)

    _blocks = field_validator("blocks")(desktop_types)


class BuilderSettingsDesktop(_Strict):
    blocks: list[BuilderSettingsGroup] = Field(default_factory=list, max_length=SCREEN_BLOCKS_LIMIT)

    _blocks = field_validator("blocks")(desktop_types)


class BuilderSupportDesktop(_Strict):
    blocks: list[BuilderSupportBlock] = Field(default_factory=list, max_length=SCREEN_BLOCKS_LIMIT)

    _blocks = field_validator("blocks")(desktop_types)


def _arrangement(blocks: list[Any], variants: tuple[str, ...], screen: str) -> dict[str, Any]:
    out = blocks_layout(blocks, variants)
    if screen == "devices" and (params := devices_params_layout(blocks)):
        out["params"] = params
    return out


def screen_entry(
    blocks: list[Any],
    desktop: Any,
    align: ScreenAlign | None,
    spacing: BuilderSpacing,
    screen: str,
) -> dict[str, Any]:
    """``layout.<screen>`` of the theme entry: the arrangement, a computer's own, the place
    of the blocks and the spacing; empty when the screen is the core's own."""
    variants = tuple(SCREEN_REGISTRIES[screen].variants)
    out: dict[str, Any] = {}
    if blocks:
        out.update(_arrangement(blocks, variants, screen))
    if desktop is not None:
        out["desktop"] = _arrangement(desktop.blocks, variants, screen)
    if align:
        out["align"] = align
    if own := spacing_layout(spacing):
        out["spacing"] = own
    return out
