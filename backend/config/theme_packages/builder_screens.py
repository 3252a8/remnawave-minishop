"""``screens.cabinet`` of ``builder.json``: what a theme sets on the screens of the cabinet.

The home screen: which parts of the subscription block it shows (the
``home_*_visibility`` tokens), the view of that block and the bar of its term, the
logo, the order of the blocks and which are hidden, separately for a computer; the
menu on a phone; the list of devices; the order of the blocks of «Bonuses» and the
look of its list of bonuses (the ``referral_bonus_list`` token); the order of the
groups of «Settings» and which optional ones are hidden. The schema grows by
additions.
"""

from __future__ import annotations

from typing import Annotated, Any, Literal

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
)

from config.webapp_theme_composition import HOME_LAYOUT_VARIANTS
from config.webapp_theme_screens import (
    PLUGIN_BLOCK,
    PLUGIN_BLOCKS_LIMIT,
    lenient_plugins,
)
from config.webapp_themes_models import (
    DialogPlace,
    HomeSubscriptionView,
    ThemeElementVisibility,
    ToastPlace,
)

from .builder_composition import (
    SCREEN_BLOCKS_LIMIT,
    BuilderSpacing,
    BuilderStyleSpacing,
    ScreenAlign,
    blocks_layout,
    buttons_layout,
    desktop_types,
    spacing_layout,
    with_common_spacing,
)
from .builder_hero import hero_layout
from .builder_home import (
    BuilderHomeBlock,
    BuilderHomeButtons,
    home_hero,
    home_subscription_view,
    logo_hidden,
)
from .builder_nav import BuilderNav, nav_layout, nav_looks, nav_tokens
from .builder_screen_layouts import (
    BuilderBonusesBlock,
    BuilderBonusesDesktop,
    BuilderDevicesBlock,
    BuilderDevicesDesktop,
    BuilderSettingsDesktop,
    BuilderSettingsGroup,
    BuilderSupportBlock,
    BuilderSupportDesktop,
    screen_entry,
)

# Parts of the subscription block and the tokens that show or hide them.
HOME_SUBSCRIPTION_PARTS: dict[str, str] = {
    "period": "home_subscription_period_visibility",
    "tariff_name": "home_tariff_name_visibility",
    "end": "home_subscription_end_visibility",
    "regular_traffic": "home_regular_traffic_visibility",
    "premium_traffic": "home_premium_traffic_visibility",
    "change_tariff": "home_change_tariff_visibility",
    "balance": "home_balance_visibility",
    "auto_renew": "home_auto_renew_visibility",
}
HomeSubscriptionPart = Literal[
    "period",
    "tariff_name",
    "end",
    "regular_traffic",
    "premium_traffic",
    "change_tariff",
    "balance",
    "auto_renew",
]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class BuilderSubscription(_Strict):
    # Unset: the shop's «Compact home» decides between the card and the compact view.
    view: HomeSubscriptionView | None = None
    show: dict[HomeSubscriptionPart, ThemeElementVisibility] = Field(default_factory=dict)
    # The bar of the term under the subscription, from the renewal window.
    term: bool = False


def _unique(blocks: list[Any]) -> list[Any]:
    seen = [block.type for block in blocks]
    if len(seen) != len(set(seen)):
        raise ValueError("every block is listed once")
    return blocks


class BuilderHomeDesktop(_Strict):
    """The home screen on a computer, when it differs: its own order, widths and columns."""

    blocks: list[BuilderHomeBlock] = Field(default_factory=list, max_length=SCREEN_BLOCKS_LIMIT)
    columns: Literal[1, 2] = 1

    _blocks = field_validator("blocks")(desktop_types)


class BuilderHome(_Strict):
    subscription: BuilderSubscription = Field(default_factory=BuilderSubscription)
    # The order on a phone; blocks it does not list follow in the core's order.
    blocks: list[BuilderHomeBlock] = Field(default_factory=list, max_length=SCREEN_BLOCKS_LIMIT)
    desktop: BuilderHomeDesktop | None = None
    # The composition (builder_home.py): the group of buttons, the place and the spacing.
    buttons: BuilderHomeButtons = Field(default_factory=BuilderHomeButtons)
    align: ScreenAlign | None = None
    spacing: BuilderSpacing = Field(default_factory=BuilderSpacing)

    _blocks = field_validator("blocks")(_unique)


class BuilderDevices(_Strict):
    blocks: list[BuilderDevicesBlock] = Field(default_factory=list, max_length=SCREEN_BLOCKS_LIMIT)
    desktop: BuilderDevicesDesktop | None = None
    align: ScreenAlign | None = None
    spacing: BuilderSpacing = Field(default_factory=BuilderSpacing)

    _blocks = field_validator("blocks")(_unique)


BuilderBonusList = Literal["collapsed", "expanded", "list"]


class BuilderBonuses(_Strict):
    # The order of the blocks; those it does not list follow in the core's order.
    blocks: list[BuilderBonusesBlock] = Field(default_factory=list, max_length=SCREEN_BLOCKS_LIMIT)
    # How the list of what a friend's purchase gives is shown (``referral_bonus_list``):
    # collapsed (the core's own), expanded or list.
    bonus_list: BuilderBonusList | None = None
    # The list of tariffs folded under the row of conditions (``referral_bonus_fold``):
    # unset is the core's folded list, ``False`` shows it open.
    folded: bool | None = None
    desktop: BuilderBonusesDesktop | None = None
    align: ScreenAlign | None = None
    spacing: BuilderSpacing = Field(default_factory=BuilderSpacing)

    _blocks = field_validator("blocks")(_unique)


class BuilderSettings(_Strict):
    blocks: list[BuilderSettingsGroup] = Field(default_factory=list, max_length=SCREEN_BLOCKS_LIMIT)
    desktop: BuilderSettingsDesktop | None = None
    align: ScreenAlign | None = None
    spacing: BuilderSpacing = Field(default_factory=BuilderSpacing)

    _blocks = field_validator("blocks")(_unique)


class BuilderSupport(_Strict):
    blocks: list[BuilderSupportBlock] = Field(default_factory=list, max_length=SCREEN_BLOCKS_LIMIT)
    desktop: BuilderSupportDesktop | None = None
    align: ScreenAlign | None = None
    spacing: BuilderSpacing = Field(default_factory=BuilderSpacing)

    _blocks = field_validator("blocks")(_unique)


class BuilderDialogs(_Strict):
    """The windows and notices of the cabinet; the purchase windows follow their template."""

    place: DialogPlace | None = None
    # Per cent of black under a window (the core's 56) and pixels of blur (the core's 0).
    dim: int | None = Field(default=None, ge=0, le=96, multiple_of=4)
    blur: int | None = Field(default=None, ge=0, le=24, multiple_of=2)
    toasts: ToastPlace | None = None


def _plugin_blocks(value: list[str]) -> list[str]:
    if any(not PLUGIN_BLOCK.fullmatch(block) for block in value) or len(set(value)) != len(value):
        raise ValueError("blocks of plugins, plugin.<plugin>.<view>, each listed once")
    return value


class BuilderPluginBlocks(_Strict):
    """The blocks of plugins on a screen: the hidden ones. A plugin that is gone keeps its
    entry, so the block stays hidden when it comes back."""

    hidden: Annotated[list[str], AfterValidator(_plugin_blocks)] = Field(
        default_factory=list, max_length=PLUGIN_BLOCKS_LIMIT
    )


class BuilderPlugins(_Strict):
    # The screens as the Mini App names them: «Bonuses» are ``invite``.
    home: BuilderPluginBlocks = Field(default_factory=BuilderPluginBlocks)
    devices: BuilderPluginBlocks = Field(default_factory=BuilderPluginBlocks)
    invite: BuilderPluginBlocks = Field(default_factory=BuilderPluginBlocks)
    support: BuilderPluginBlocks = Field(default_factory=BuilderPluginBlocks)
    settings: BuilderPluginBlocks = Field(default_factory=BuilderPluginBlocks)


class BuilderCabinet(_Strict):
    home: BuilderHome = Field(default_factory=BuilderHome)
    nav: BuilderNav = Field(default_factory=BuilderNav)
    devices: BuilderDevices = Field(default_factory=BuilderDevices)
    bonuses: BuilderBonuses = Field(default_factory=BuilderBonuses)
    settings: BuilderSettings = Field(default_factory=BuilderSettings)
    support: BuilderSupport = Field(default_factory=BuilderSupport)
    dialogs: BuilderDialogs = Field(default_factory=BuilderDialogs)
    plugins: BuilderPlugins = Field(default_factory=BuilderPlugins)


class BuilderScreens(_Strict):
    cabinet: BuilderCabinet = Field(default_factory=BuilderCabinet)


def screen_tokens(screens: BuilderScreens) -> dict[str, Any]:
    """The tokens the screens' settings give: what the subscription block shows,
    how «Bonuses» shows its list of bonuses and the numbers of the menu and the windows."""
    show = screens.cabinet.home.subscription.show
    out: dict[str, Any] = {HOME_SUBSCRIPTION_PARTS[part]: value for part, value in show.items()}
    if screens.cabinet.bonuses.bonus_list:
        out["referral_bonus_list"] = screens.cabinet.bonuses.bonus_list
    if screens.cabinet.bonuses.folded is not None:
        out["referral_bonus_fold"] = "folded" if screens.cabinet.bonuses.folded else "open"
    out.update(nav_tokens(screens.cabinet.nav))
    dialogs = screens.cabinet.dialogs
    if dialogs.dim is not None:
        out["--theme-dialog-dim"] = f"{dialogs.dim}%"
    if dialogs.blur is not None:
        out["--theme-dialog-blur"] = f"{dialogs.blur}px"
    return out


def screen_looks(screens: BuilderScreens) -> dict[str, Any]:
    """The shell settings the screens' settings give: the menu, the list of devices and
    the view of the subscription (its style sheet is chosen by the attribute)."""
    cabinet = screens.cabinet
    out: dict[str, Any] = {}
    out.update(nav_looks(cabinet.nav))
    dialogs = cabinet.dialogs
    windows = {
        "dialog_place": dialogs.place,
        "dialog_dim": None if dialogs.dim is None else "own",
        "dialog_blur": None if dialogs.blur is None else "own",
        "toast_place": dialogs.toasts,
    }
    out.update({name: value for name, value in windows.items() if value})
    home = cabinet.home
    if view := home_subscription_view(home.blocks, home.subscription.view):
        out["home_view"] = view
    return out


def screen_layout(
    screens: BuilderScreens, common: BuilderStyleSpacing | None = None
) -> dict[str, Any]:
    """The arrangement of the screens (``layout`` of the theme entry); empty when every
    screen is the core's own. ``common`` is the spacing of every screen without its own."""
    layout = _screen_layout(screens)
    if common is not None and common.model_dump(include={"gap", "pad", "top"}, exclude_none=True):
        for name in ("home", "devices", "bonuses", "settings", "support"):
            entry = layout.setdefault(name, {})
            entry["spacing"] = with_common_spacing(entry.get("spacing", {}), common)
    return layout


def _screen_layout(screens: BuilderScreens) -> dict[str, Any]:
    cabinet = screens.cabinet
    layout: dict[str, Any] = {}
    if home := _home_layout(screens):
        layout["home"] = home
    devices, bonuses, settings, support = (
        cabinet.devices,
        cabinet.bonuses,
        cabinet.settings,
        cabinet.support,
    )
    screens_entries: dict[str, dict[str, Any]] = {
        "devices": screen_entry(
            devices.blocks, devices.desktop, devices.align, devices.spacing, "devices"
        ),
        "bonuses": screen_entry(
            bonuses.blocks, bonuses.desktop, bonuses.align, bonuses.spacing, "bonuses"
        ),
        "settings": screen_entry(
            settings.blocks,
            settings.desktop,
            settings.align,
            settings.spacing,
            "settings",
        ),
        "support": screen_entry(
            support.blocks, support.desktop, support.align, support.spacing, "support"
        ),
    }
    layout.update({name: entry for name, entry in screens_entries.items() if entry})
    if nav := nav_layout(cabinet.nav):
        layout["nav"] = nav
    if plugins := lenient_plugins(cabinet.plugins.model_dump()):
        layout["plugins"] = plugins
    return layout


def _home_layout(screens: BuilderScreens) -> dict[str, Any]:
    home = screens.cabinet.home
    out: dict[str, Any] = {}
    if home.blocks:
        out.update(blocks_layout(home.blocks, tuple(HOME_LAYOUT_VARIANTS)))
    if logo_hidden(home.blocks):
        out["logo_hidden"] = True
    if home.subscription.term:
        out["term"] = True
    if home.desktop is not None:
        out["desktop"] = {
            **blocks_layout(home.desktop.blocks, tuple(HOME_LAYOUT_VARIANTS)),
            "columns": home.desktop.columns,
        }
    if hero := hero_layout(home_hero(home.blocks)):
        out["hero"] = hero
    if buttons := buttons_layout(home.buttons.layout, home.buttons.items):
        out["buttons"] = buttons
    if home.align:
        out["align"] = home.align
    if spacing := spacing_layout(home.spacing):
        out["spacing"] = spacing
    return out
