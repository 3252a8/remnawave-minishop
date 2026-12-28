"""Pydantic models, token resolution and catalog normalization for Web App themes.

Split out of ``webapp_themes_config`` (which re-exports this surface).
"""

from __future__ import annotations

import math
import re
from typing import Any, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    PrivateAttr,
    ValidationError,
    field_validator,
    model_validator,
)

from config.webapp_theme_appearance import (
    BACKGROUND_LOOK_FIELDS,
    BACKGROUND_SHELL_FIELDS,
    BgDesign,
    BgFit,
    BgGrain,
    BgMotion,
    BgPixels,
    BgPlace,
    BgPosition,
    BgTint,
    HomeHero,
    LookBackground,
    ThemeBackgroundMedia,
    ThemeEffect,
    lenient_pictures,
)
from config.webapp_theme_composition import (
    HOME_ALIGNS,
    HOME_UNOUTLINED,
    HOME_WIDE_ON_PHONE,
    HomeAlign,
    HomeButtonsEntry,
    HomeSpacing,
    lenient_blocks,
    lenient_outlines,
    lenient_phone_widths,
    lenient_variants,
    lenient_widths,
)
from config.webapp_theme_screens import (
    BonusesLayout,
    DevicesLayout,
    ScreenLayoutEntry,
    SettingsLayout,
    SupportLayout,
    lenient_plugins,
)
from config.webapp_themes_style import (
    STYLE_FIELDS,
    OwnNumber,
    ThemeStyleLooks,
    lenient_font_files,
    lenient_icon_files,
)

ColorScheme = Literal["light", "dark"]
# Behaviour of the referral bonus list in the Mini App: plain rows, closed
# collapsible list, or collapsible list opened by default.
# plain and collapsed both leave the tariffs closed (the core's own look); expanded opens
# their periods; list shows every tariff with its terms, nothing to open.
ReferralBonusListMode = Literal["plain", "collapsed", "expanded", "list"]
REFERRAL_BONUS_LIST_MODES = frozenset({"plain", "collapsed", "expanded", "list"})
ThemeElementVisibility = Literal["auto", "hidden", "visible"]
THEME_ELEMENT_VISIBILITY_MODES = frozenset({"auto", "hidden", "visible"})
HOME_ELEMENT_VISIBILITY_TOKEN_KEYS = (
    "home_subscription_period_visibility",
    "home_tariff_name_visibility",
    "home_subscription_end_visibility",
    "home_regular_traffic_visibility",
    "home_premium_traffic_visibility",
    "home_change_tariff_visibility",
    "home_balance_visibility",
    "home_auto_renew_visibility",
)
DEFAULT_WEBAPP_THEME_KEY = "dark"
LEGACY_LIGHT_THEME_KEY = "light"
DEFAULT_THEME_ADMIN_TOKEN_KEYS = {
    "admin_bg",
    "admin_surface",
    "admin_surface_2",
    "admin_elev",
    "admin_border",
    "admin_border_strong",
    "admin_text",
    "admin_muted",
    "admin_dim",
    "admin_chart_stroke",
    "admin_chart_fill",
}

THEME_DISPLAY_ORDER = ("dark", "light")

# Upper bound for the ``separator`` token: themes only need a short glyph or
# phrase between metadata fragments, and the value is inlined into theme CSS.
MAX_THEME_SEPARATOR_LENGTH = 8


class ThemeTokens(BaseModel):
    """CSS design tokens for the subscription Mini App shell."""

    # Theme packages may define their own CSS custom properties. Keep those
    # overrides alongside the documented tokens instead of discarding them.
    model_config = {"extra": "allow"}

    color_scheme: ColorScheme = "dark"
    style_preset: str | None = None
    accent: str | None = None
    bg: str | None = None
    panel: str | None = None
    panel_2: str | None = None
    panel_3: str | None = None
    border: str | None = None
    border_strong: str | None = None
    text: str | None = None
    muted: str | None = None
    dim: str | None = None
    separator: str | None = None
    referral_bonus_list: ReferralBonusListMode | None = None
    # «Bonuses»: the list of tariffs folded under the row of conditions (the core's own)
    # or always open; «collapse referral bonuses» of the shop before.
    referral_bonus_fold: Literal["folded", "open"] | None = None
    home_subscription_period_visibility: ThemeElementVisibility | None = None
    home_tariff_name_visibility: ThemeElementVisibility | None = None
    home_subscription_end_visibility: ThemeElementVisibility | None = None
    home_regular_traffic_visibility: ThemeElementVisibility | None = None
    home_premium_traffic_visibility: ThemeElementVisibility | None = None
    home_change_tariff_visibility: ThemeElementVisibility | None = None
    home_balance_visibility: ThemeElementVisibility | None = None
    home_auto_renew_visibility: ThemeElementVisibility | None = None
    danger: str | None = None
    danger_text: str | None = None
    danger_soft: str | None = None
    danger_border: str | None = None
    success: str | None = None
    success_text: str | None = None
    success_soft: str | None = None
    success_border: str | None = None
    warning: str | None = None
    warning_text: str | None = None
    warning_soft: str | None = None
    warning_border: str | None = None
    info: str | None = None
    info_text: str | None = None
    info_soft: str | None = None
    info_border: str | None = None
    blue: str | None = None
    radius: str | None = None
    accent_contrast: str | None = None
    surface_sheen: str | None = None
    surface_sheen_soft: str | None = None
    surface_hover: str | None = None
    surface_muted: str | None = None
    surface_subtle: str | None = None
    surface_subtle_border: str | None = None
    overlay_scrim: str | None = None
    nav_bg: str | None = None
    rail_bg: str | None = None
    shadow_soft: str | None = None
    shadow_strong: str | None = None
    shadow_popover: str | None = None
    inset_highlight: str | None = None
    font_sans: str | None = None
    font_logo: str | None = None
    font_mono: str | None = None
    transparency: int | None = Field(default=None, ge=0, le=100)
    home_logo_scale: int | None = None
    home_logo_scale_desktop: int | None = None
    home_logo_scale_mobile: int | None = None
    home_logo_width_desktop: int | None = None
    home_logo_width_mobile: int | None = None
    admin_bg: str | None = None
    admin_surface: str | None = None
    admin_surface_2: str | None = None
    admin_elev: str | None = None
    admin_border: str | None = None
    admin_border_strong: str | None = None
    admin_text: str | None = None
    admin_muted: str | None = None
    admin_dim: str | None = None
    admin_chart_stroke: str | None = None
    admin_chart_fill: str | None = None

    @field_validator("accent")
    @classmethod
    def _normalize_accent_hex(cls, value: str | None) -> str | None:
        if value is None:
            return None
        raw = str(value).strip()
        if not raw:
            return None
        match = re.fullmatch(r"#?([0-9a-fA-F]{3,4}|[0-9a-fA-F]{6}|[0-9a-fA-F]{8})", raw)
        if not match:
            raise ValueError("accent must be a hex color (#RGB, #RGBA, #RRGGBB, or #RRGGBBAA)")
        hex_value = match.group(1).lower()
        if len(hex_value) in (3, 4):
            hex_value = "".join(char * 2 for char in hex_value)
        return f"#{hex_value}"

    @field_validator(
        "home_logo_scale",
        "home_logo_scale_desktop",
        "home_logo_scale_mobile",
        "home_logo_width_desktop",
        "home_logo_width_mobile",
        mode="before",
    )
    @classmethod
    def _normalize_home_logo_scale(cls, value: Any) -> int | None:
        if value is None:
            return None
        try:
            scale = float(value)
        except (TypeError, ValueError) as exc:
            raise ValueError("home logo scale must be a number") from exc
        if not math.isfinite(scale):
            raise ValueError("home logo scale must be a finite number")
        rounded = math.floor(scale / 5 + 0.5) * 5
        return min(300, max(50, rounded))

    @field_validator("separator")
    @classmethod
    def _normalize_separator(cls, value: str | None) -> str | None:
        if value is None:
            return None
        raw = str(value)
        if len(raw) > MAX_THEME_SEPARATOR_LENGTH:
            raise ValueError(f"separator must be at most {MAX_THEME_SEPARATOR_LENGTH} characters")
        if re.search(r"[\x00-\x1f\x7f]", raw):
            raise ValueError("separator must not contain control characters")
        return raw

    @field_validator("referral_bonus_list", mode="before")
    @classmethod
    def _normalize_referral_bonus_list(cls, value: Any) -> str | None:
        raw = str(value or "").strip().lower()
        # Unknown modes fall back to the default rendering instead of
        # invalidating the whole theme descriptor.
        return raw if raw in REFERRAL_BONUS_LIST_MODES else None

    @field_validator(*HOME_ELEMENT_VISIBILITY_TOKEN_KEYS, mode="before")
    @classmethod
    def _normalize_home_element_visibility(cls, value: Any) -> str | None:
        raw = str(value or "").strip().lower()
        # Invalid presentation tokens must not make an otherwise valid theme
        # unloadable. Missing and unknown values both preserve the app default.
        return raw if raw in THEME_ELEMENT_VISIBILITY_MODES else None


# Looks and shell settings of a theme (theme contract 2; frontend/src/lib/theme/looks.ts).
LookSurface = Literal["plain", "win95", "ascii"]
Density = Literal["compact", "regular", "relaxed"]
Motion = Literal["smooth", "subtle", "none"]
# How a phone answers a touch and whether numbers roll to a new value, in the shop's
# purchase windows; unset, each template keeps its own (specialStyle.ts).
Haptics = Literal["off", "light", "medium", "heavy"]
AnimateValues = Literal["on", "off"]
# The core's stacks, then the fonts of webapp_themes_style.THEME_FONT_IDS.
FontUi = Literal[
    "system",
    "mono",
    "serif",
    "retro",
    "inter",
    "onest",
    "manrope",
    "nunito",
    "unbounded",
    "plex",
    "file",
]
FontDisplay = Literal[
    "theme",
    "serif",
    "grotesque",
    "mono",
    "inter",
    "onest",
    "manrope",
    "nunito",
    "unbounded",
    "plex",
    "file",
]
# The menu of the cabinet (frontend/src/lib/theme/looks.ts): its format on a phone,
# the edge it stands at, how an island is aligned, how the current item is marked,
# its labels, its height and icons in pixels, and its format on a computer.
NavPhone = Literal["bar", "island", "seg", "sheet", "fab", "launcher"]
NavPlace = Literal["bottom", "top"]
NavPosition = Literal["stretch", "center", "left", "right"]
NavActive = Literal["tint", "pill", "line"]
NavLabels = Literal["auto", "always", "active", "none"]
NavDesktop = Literal["column", "topbar", "launcher"]
# The windows and notices of the cabinet: where a window opens, how dark and
# blurred the screen under it grows, where the short notices appear.
DialogPlace = Literal["center", "sheet", "page"]
ToastPlace = Literal[
    "bottom-right", "bottom-center", "bottom-left", "top-left", "top-center", "top-right"
]
HomeSubscriptionView = Literal[
    "card", "compact", "line", "ticket", "ring", "plate", "stage", "poster", "scale"
]
# Settings that become attributes of the shell, in the order of the contract:
# looks first (data-look-*), then the shell settings (data-<name>).
LOOK_FIELDS = ("surface", *BACKGROUND_LOOK_FIELDS)
SHELL_FIELDS = (
    "density",
    "motion",
    "font_ui",
    "font_display",
    "nav",
    "home_view",
    "haptics",
    "animate_values",
    "nav_place",
    "nav_pos",
    "nav_active",
    "nav_labels",
    "nav_height",
    "nav_icon",
    "nav_desktop",
    "dialog_place",
    "dialog_dim",
    "dialog_blur",
    "toast_place",
    *BACKGROUND_SHELL_FIELDS,
    *STYLE_FIELDS,
)


class ThemeLooks(ThemeStyleLooks):
    """The looks and shell settings of a theme entry (``WebappTheme.looks``).

    Lenient like the rest of the entry: an unknown value is dropped, so a theme
    written by a newer core still loads.
    """

    model_config = ConfigDict(extra="ignore")

    surface: LookSurface | None = None
    density: Density | None = None
    motion: Motion | None = None
    font_ui: FontUi | None = None
    font_display: FontDisplay | None = None
    nav: NavPhone | None = None
    home_view: HomeSubscriptionView | None = None
    haptics: Haptics | None = None
    animate_values: AnimateValues | None = None
    nav_place: NavPlace | None = None
    nav_pos: NavPosition | None = None
    nav_active: NavActive | None = None
    nav_labels: NavLabels | None = None
    nav_height: OwnNumber | None = None
    nav_icon: OwnNumber | None = None
    nav_desktop: NavDesktop | None = None
    dialog_place: DialogPlace | None = None
    dialog_dim: OwnNumber | None = None
    dialog_blur: OwnNumber | None = None
    toast_place: ToastPlace | None = None
    background: LookBackground | None = None
    bg_place: BgPlace | None = None
    bg_fit: BgFit | None = None
    bg_position: BgPosition | None = None
    bg_motion: BgMotion | None = None
    bg_design: BgDesign | None = None
    bg_grain: BgGrain | None = None
    bg_tint: BgTint | None = None
    bg_pixels: BgPixels | None = None

    @classmethod
    def lenient(cls, value: Any) -> ThemeLooks | None:
        if not isinstance(value, dict):
            return None
        kept: dict[str, Any] = {}
        for name in cls.model_fields:
            try:
                cls.model_validate({name: value.get(name)})
            except ValidationError:
                continue
            if value.get(name) is not None:
                kept[name] = value[name]
        return cls.model_validate(kept) if kept else None

    def attributes(self) -> dict[str, str]:
        """``data-look-*`` and shell attributes, as ``looks.ts`` names them."""
        out: dict[str, str] = {}
        for name in LOOK_FIELDS:
            if value := getattr(self, name):
                out[f"data-look-{name}"] = value
        for name in SHELL_FIELDS:
            if value := getattr(self, name):
                out[f"data-{name.replace('_', '-')}"] = value
        return out


# Blocks of the home screen (frontend/src/lib/webapp/homeLayout.ts).
# ``sections`` is the grid of the cabinet's sections: a theme shows it with any menu by
# listing it; without a menu (``nav`` ``launcher``) the Mini App always draws it, right
# under the logo unless the theme moves it.
HomeBlock = Literal[
    "banners",
    "offers",
    "subscription",
    "traffic",
    "trial",
    "server_status",
    "actions",
    "sections",
    "hero",
    "logo",
    "devices",
    "balance",
    "premium_traffic",
]
HOME_BLOCKS: tuple[str, ...] = (
    "banners",
    "offers",
    "subscription",
    "traffic",
    "trial",
    "server_status",
    "actions",
    "sections",
    "hero",
    "logo",
    "devices",
    "balance",
    "premium_traffic",
)
# The buttons to connect and to pay are never hidden (docs/features/webapp-themes.md).
HOME_PINNED_BLOCKS = frozenset({"actions"})


class HomeArrangement(BaseModel):
    """An order of the home blocks and the hidden ones; read leniently."""

    model_config = ConfigDict(extra="ignore")

    order: list[str] = Field(default_factory=list)
    hidden: list[str] = Field(default_factory=list)
    # The blocks of plugins that only keep their place among the listed.
    kept: list[str] = Field(default_factory=list)

    @field_validator("order", "hidden", mode="before")
    @classmethod
    def _known(cls, value: Any) -> list[str]:
        return lenient_blocks(value, HOME_BLOCKS)

    @field_validator("kept", mode="before")
    @classmethod
    def _known_kept(cls, value: Any) -> list[str]:
        return lenient_blocks(value, ())

    @field_validator("hidden")
    @classmethod
    def _never_pinned(cls, value: list[str]) -> list[str]:
        return [block for block in value if block in set(HOME_BLOCKS) - HOME_PINNED_BLOCKS]


class HomeLayout(HomeArrangement):
    """The home screen of a theme built from settings; nothing set = the core's own."""

    logo_hidden: bool = False
    term: bool = False
    desktop: HomeDesktopLayout | None = None
    hero: HomeHero | None = None
    # The composition (webapp_theme_composition.py): widths on the grid of six columns,
    # variants, the group of buttons, where the blocks stand and the spacing.
    width: dict[str, int] = Field(default_factory=dict)
    phone_width: dict[str, int] = Field(default_factory=dict)
    variant: dict[str, str] = Field(default_factory=dict)
    outline: dict[str, dict[str, Any]] = Field(default_factory=dict)
    picture: dict[str, dict[str, Any]] = Field(default_factory=dict)
    buttons: HomeButtonsEntry | None = None
    align: HomeAlign | None = None
    spacing: HomeSpacing | None = None

    @field_validator("logo_hidden", "term", mode="before")
    @classmethod
    def _lenient_switch(cls, value: Any) -> bool:
        # A wrong one would take the whole arrangement of the screens with it.
        return value is True

    @field_validator("width", mode="before")
    @classmethod
    def _lenient_width(cls, value: Any) -> dict[str, int]:
        return lenient_widths(value, HOME_BLOCKS)

    @field_validator("phone_width", mode="before")
    @classmethod
    def _lenient_phone_width(cls, value: Any) -> dict[str, int]:
        return lenient_phone_widths(value, HOME_BLOCKS, HOME_WIDE_ON_PHONE)

    @field_validator("outline", mode="before")
    @classmethod
    def _lenient_outline(cls, value: Any) -> dict[str, dict[str, Any]]:
        return lenient_outlines(value, HOME_BLOCKS, HOME_UNOUTLINED)

    @field_validator("picture", mode="before")
    @classmethod
    def _lenient_picture(cls, value: Any) -> dict[str, dict[str, Any]]:
        return lenient_pictures(value, HOME_BLOCKS, HOME_UNOUTLINED)

    @field_validator("variant", mode="before")
    @classmethod
    def _lenient_variant(cls, value: Any) -> dict[str, str]:
        return lenient_variants(value)

    @field_validator("buttons", mode="before")
    @classmethod
    def _lenient_buttons(cls, value: Any) -> HomeButtonsEntry | None:
        return HomeButtonsEntry.lenient(value)

    @field_validator("align", mode="before")
    @classmethod
    def _lenient_align(cls, value: Any) -> Any:
        return value if value in HOME_ALIGNS else None

    @field_validator("spacing", mode="before")
    @classmethod
    def _lenient_spacing(cls, value: Any) -> HomeSpacing | None:
        return HomeSpacing.lenient(value)

    @field_validator("hero", mode="before")
    @classmethod
    def _lenient_hero(cls, value: Any) -> HomeHero | None:
        return HomeHero.lenient(value)

    @field_validator("desktop", mode="before")
    @classmethod
    def _lenient_desktop(cls, value: Any) -> Any:
        return value if isinstance(value, dict | HomeDesktopLayout) else None


class HomeDesktopLayout(HomeArrangement):
    columns: Literal[1, 2] = 1
    # The widths and variants of the computer's own arrangement (the grid of six columns).
    width: dict[str, int] = Field(default_factory=dict)
    variant: dict[str, str] = Field(default_factory=dict)
    outline: dict[str, dict[str, Any]] = Field(default_factory=dict)
    picture: dict[str, dict[str, Any]] = Field(default_factory=dict)

    @field_validator("width", mode="before")
    @classmethod
    def _lenient_width(cls, value: Any) -> dict[str, int]:
        return lenient_widths(value, HOME_BLOCKS)

    @field_validator("outline", mode="before")
    @classmethod
    def _lenient_outline(cls, value: Any) -> dict[str, dict[str, Any]]:
        return lenient_outlines(value, HOME_BLOCKS, HOME_UNOUTLINED)

    @field_validator("picture", mode="before")
    @classmethod
    def _lenient_picture(cls, value: Any) -> dict[str, dict[str, Any]]:
        return lenient_pictures(value, HOME_BLOCKS, HOME_UNOUTLINED)

    @field_validator("variant", mode="before")
    @classmethod
    def _lenient_variant(cls, value: Any) -> dict[str, str]:
        return lenient_variants(value)

    @field_validator("columns", mode="before")
    @classmethod
    def _lenient_columns(cls, value: Any) -> int:
        return 2 if value == 2 else 1


# The other screens of the cabinet (webapp_theme_screens.py): «Devices», «Bonuses»,
# «Settings» and «Support» on the grid of the home screen.


# Items of the cabinet's menu (frontend/src/lib/theme/nav.ts): the sections of the
# core and the pages of plugins (``<plugin>:<view>``). Home and settings stay.
NAV_CORE_ITEMS: tuple[str, ...] = ("home", "invite", "partner", "devices", "support", "settings")
NAV_PINNED_ITEMS = frozenset({"home", "settings"})
NAV_PLUGIN_ITEM = re.compile(r"^[a-z0-9][a-z0-9_.-]{0,63}:[a-z0-9][a-z0-9_-]{0,63}$")
NAV_ITEMS_LIMIT = 32


def nav_item_known(value: Any) -> bool:
    return isinstance(value, str) and (
        value in NAV_CORE_ITEMS or NAV_PLUGIN_ITEM.fullmatch(value) is not None
    )


def _nav_items(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    out: list[str] = []
    for item in value:
        if nav_item_known(item) and item not in out and len(out) < NAV_ITEMS_LIMIT:
            out.append(item)
    return out


class NavLayout(BaseModel):
    """The order of the menu's items and the hidden ones; read leniently."""

    model_config = ConfigDict(extra="ignore")

    order: list[str] = Field(default_factory=list)
    hidden: list[str] = Field(default_factory=list)

    @field_validator("order", "hidden", mode="before")
    @classmethod
    def _known_items(cls, value: Any) -> list[str]:
        return _nav_items(value)

    @field_validator("hidden")
    @classmethod
    def _never_pinned(cls, value: list[str]) -> list[str]:
        return [item for item in value if item not in NAV_PINNED_ITEMS]


class ThemeLayout(BaseModel):
    """The arrangement of the cabinet's screens a theme gives (``WebappTheme.layout``)."""

    model_config = ConfigDict(extra="ignore")

    home: HomeLayout | None = None
    devices: DevicesLayout | None = None
    bonuses: BonusesLayout | None = None
    settings: SettingsLayout | None = None
    support: SupportLayout | None = None
    # The blocks of plugins the theme hides, apart from the screens' own arrangements: a
    # setting of a plugin does not lay the screen out on the theme's grid.
    plugins: dict[str, dict[str, list[str]]] | None = None

    @field_validator("plugins", mode="before")
    @classmethod
    def _lenient_plugins(cls, value: Any) -> dict[str, dict[str, list[str]]] | None:
        return lenient_plugins(value)

    nav: NavLayout | None = None

    @field_validator("nav", mode="before")
    @classmethod
    def _lenient_nav(cls, value: Any) -> Any:
        return value if isinstance(value, dict | NavLayout) else None

    @field_validator("home", mode="before")
    @classmethod
    def _lenient_home(cls, value: Any) -> Any:
        return value if isinstance(value, dict | HomeLayout) else None

    @field_validator("devices", "bonuses", "settings", "support", mode="before")
    @classmethod
    def _lenient_screen(cls, value: Any) -> Any:
        return value if isinstance(value, dict | ScreenLayoutEntry) else None

    @classmethod
    def lenient(cls, value: Any) -> ThemeLayout | None:
        if isinstance(value, ThemeLayout):
            return value
        if not isinstance(value, dict):
            return None
        try:
            layout = cls.model_validate(value)
        except ValidationError:
            return None
        screens = (
            layout.home,
            layout.devices,
            layout.bonuses,
            layout.settings,
            layout.support,
            layout.nav,
            layout.plugins,
        )
        return layout if any(screen is not None for screen in screens) else None


HomeLayout.model_rebuild()


class WebappTheme(BaseModel):
    """Single theme descriptor loaded from WEBAPP_THEMES_DIR/<key>/theme.json."""

    model_config = {"extra": "ignore"}

    key: str = Field(min_length=1, max_length=64)
    names: dict[str, str] = Field(default_factory=dict)
    enabled: bool = True
    default: bool = False
    use_primary_accent: bool = True
    use_in_admin: bool = True
    css_file: str | None = None
    # The sheet of a theme of the older format moved into the editor (``migrated.css``),
    # served in ``core.base`` under the editor's parameters.
    base_css_file: str | None = None
    css_variables: dict[str, str] = Field(default_factory=dict)
    css_variables_by_variant: dict[ColorScheme, dict[str, str]] = Field(default_factory=dict)
    assets_version: int = 1
    active_variant: ColorScheme | None = None
    variants: dict[str, ThemeTokens] = Field(default_factory=dict)
    variant_alias_for: str | None = None
    hidden: bool = False
    tokens: ThemeTokens = Field(default_factory=ThemeTokens)
    # Looks the core draws for a theme built from settings (builder.json).
    looks: ThemeLooks | None = None
    # The arrangement of the cabinet's screens of a theme built from settings.
    layout: ThemeLayout | None = None
    # The background's picture of the media library and the effects (builder.json).
    background_media: ThemeBackgroundMedia | None = None
    effects: list[ThemeEffect] = Field(default_factory=list)
    # The theme's own fonts by role and icons of the menu (style by parameters).
    font_files: dict[str, str] | None = None
    icon_files: dict[str, str] | None = None

    _font_files = field_validator("font_files", mode="before")(lenient_font_files)
    _icon_files = field_validator("icon_files", mode="before")(lenient_icon_files)

    @field_validator("background_media", mode="before")
    @classmethod
    def _lenient_background_media(cls, value: Any) -> ThemeBackgroundMedia | None:
        return ThemeBackgroundMedia.lenient(value)

    @field_validator("effects", mode="before")
    @classmethod
    def _lenient_effects(cls, value: Any) -> list[ThemeEffect]:
        return ThemeEffect.lenient_list(value)

    @field_validator("layout", mode="before")
    @classmethod
    def _lenient_layout(cls, value: Any) -> ThemeLayout | None:
        return ThemeLayout.lenient(value)

    @field_validator("looks", mode="before")
    @classmethod
    def _lenient_looks(cls, value: Any) -> ThemeLooks | None:
        if isinstance(value, ThemeLooks):
            return value
        return ThemeLooks.lenient(value)

    @field_validator("variant_alias_for")
    @classmethod
    def _normalize_variant_alias_for(cls, value: str | None) -> str | None:
        safe_key = _safe_theme_key(value or "")
        return safe_key

    @field_validator("variants", mode="before")
    @classmethod
    def _normalize_variants(cls, value: Any) -> dict[str, Any]:
        if not isinstance(value, dict):
            return {}
        out: dict[str, Any] = {}
        for raw_key, raw_tokens in value.items():
            key = str(raw_key or "").strip().lower()
            if key in {"dark", "light"}:
                out[key] = raw_tokens
        return out


class WebappThemesConfig(BaseModel):
    """Runtime catalog assembled from individual theme descriptor files."""

    model_config = {"extra": "ignore"}

    default_theme: str = "dark"
    themes: list[WebappTheme] = Field(default_factory=list)
    # The theme the shop's colours of «Default» became (settings_move.py): the admin panel
    # keeps them where the active theme is not for it. Known to the resolved catalogue only.
    _admin_theme: str | None = PrivateAttr(default=None)

    @property
    def admin_theme(self) -> str | None:
        return self._admin_theme

    def with_admin_theme(self, key: str | None) -> WebappThemesConfig:
        theme = self.theme_by_key(key) if key else None
        self._admin_theme = key if theme and theme.enabled else None
        return self

    @model_validator(mode="after")
    def _validate_default_and_keys(self) -> WebappThemesConfig:
        keys = [t.key for t in self.themes]
        if len(keys) != len(set(keys)):
            raise ValueError("duplicate theme keys")
        if self.themes and self.default_theme not in keys:
            raise ValueError("default_theme must match a theme key")
        return self

    def theme_by_key(self, key: str) -> WebappTheme | None:
        for theme in self.themes:
            if theme.key == key:
                return theme
        return None

    def enabled_themes(self) -> list[WebappTheme]:
        return [theme for theme in self.themes if theme.enabled]


def _safe_theme_key(value: str) -> str | None:
    key = str(value or "").strip()
    if re.fullmatch(r"[A-Za-z0-9_-]{1,64}", key):
        return key
    return None


def _tokens_to_json(tokens: ThemeTokens | dict[str, Any] | None) -> dict[str, Any]:
    if tokens is None:
        return {}
    if isinstance(tokens, ThemeTokens):
        return tokens.model_dump(mode="json", exclude_none=True)
    if isinstance(tokens, dict):
        return {k: v for k, v in tokens.items() if v is not None}
    return {}


def _variant_key(value: Any) -> ColorScheme | None:
    raw = str(value or "").strip().lower()
    if raw == "dark":
        return "dark"
    if raw == "light":
        return "light"
    return None


def _theme_active_variant(theme: WebappTheme, variant: Any = None) -> ColorScheme | None:
    requested = _variant_key(variant)
    if requested and requested in theme.variants:
        return requested
    active = _variant_key(theme.active_variant)
    if active and active in theme.variants:
        return active
    scheme = _variant_key(theme.tokens.color_scheme)
    if scheme and scheme in theme.variants:
        return scheme
    if theme.variants:
        if "dark" in theme.variants:
            return "dark"
        if "light" in theme.variants:
            return "light"
    return active


def resolve_webapp_theme_tokens(theme: WebappTheme, variant: Any = None) -> ThemeTokens:
    """Return the effective token set for a theme, merging active variant overrides."""
    data = _tokens_to_json(theme.tokens)
    active = _theme_active_variant(theme, variant)
    if active and active in theme.variants:
        own = _tokens_to_json(theme.variants.get(active))
        others = [
            _tokens_to_json(theme.variants[name]) for name in theme.variants if name != active
        ]
        # A colour of the admin set for the other scheme alone is not this one's: the
        # cabinet's colour of its own is (resolveThemeEntryTokens of themeStyle.ts).
        data = {
            name: value
            for name, value in data.items()
            if not name.startswith("admin_")
            or name in own
            or not any(other.get(name) == value for other in others)
        }
        data.update(own)
    return ThemeTokens.model_validate(data)


def theme_scheme_tokens(theme: WebappTheme) -> dict[str, dict[str, Any]]:
    """The tokens of each scheme as the cabinet gets them.

    It lays a scheme over the tokens of the one the theme opens in. In a theme drawn from
    settings (Windows 95, ASCII and those built on them) the values of the whole theme are
    one scheme's own: a scheme that leaves them to the theme says so here, or it would take
    those of the opening one. What neither has is ``None``: the scheme such a theme opens in
    changes no colour of the other. An installed theme stays as its author saw it.
    ``withSchemeTokens`` of themeStyle.ts does the same for a theme the editor previews.
    """
    schemes = {str(name): _tokens_to_json(tokens) for name, tokens in theme.variants.items()}
    looks = theme.looks.model_dump(exclude_none=True) if theme.looks is not None else {}
    opening = _theme_active_variant(theme)
    # «Compact home» alone is a mark of the shop's on a theme of any format; a theme whose
    # settings are colours says an accent of one scheme by --theme-accent, and the text of its
    # main button by --theme-button-text (builder_entry.py).
    settings = set(looks) - {"home_view"} or any(
        name in own
        for own in schemes.values()
        for name in ("--theme-accent", "--theme-button-text")
    )
    if opening not in schemes or not settings:
        return schemes
    whole = _tokens_to_json(theme.tokens)
    for name, own in schemes.items():
        if name != opening:
            named = {
                key: whole.get(key)
                for key in schemes[opening]
                # A colour of the admin the cabinet leaves out itself, for its own.
                if key in whole or not key.startswith("admin_")
            }
            schemes[name] = {**named, **own}
    return schemes


def _theme_with_variant(theme: WebappTheme, variant: ColorScheme) -> WebappTheme:
    data = theme.model_dump(mode="json", exclude_none=True)
    data["active_variant"] = variant
    return WebappTheme.model_validate(data)


def _find_theme_data(themes: list[Any], key: str) -> dict[str, Any] | None:
    for theme in themes:
        if isinstance(theme, dict) and str(theme.get("key") or "") == key:
            return theme
    return None


def _normalize_legacy_light_alias_data(data: dict[str, Any]) -> dict[str, Any]:
    themes = data.get("themes", [])
    if not isinstance(themes, list):
        return data
    dark = _find_theme_data(themes, DEFAULT_WEBAPP_THEME_KEY)
    light = _find_theme_data(themes, LEGACY_LIGHT_THEME_KEY)
    if light is not None:
        light.setdefault("variant_alias_for", DEFAULT_WEBAPP_THEME_KEY)
        light.setdefault("active_variant", "light")
        light.setdefault("hidden", True)

    if str(data.get("default_theme") or "") == LEGACY_LIGHT_THEME_KEY and dark is not None:
        data["default_theme"] = DEFAULT_WEBAPP_THEME_KEY
        dark["active_variant"] = "light"
        if light is not None:
            light["default"] = False
    return data


def _config_with_synced_default_flags(config: WebappThemesConfig) -> WebappThemesConfig:
    data = config.model_dump(mode="json", exclude_none=True)
    data = _normalize_legacy_light_alias_data(data)
    default_theme = str(data.get("default_theme") or "dark")
    themes = data.get("themes", [])
    for theme in themes:
        if isinstance(theme, dict):
            theme["default"] = theme.get("key") == default_theme

    def _sort_key(item: tuple[int, Any]) -> tuple[int, int]:
        idx, theme = item
        if not isinstance(theme, dict):
            return (len(THEME_DISPLAY_ORDER), idx)
        try:
            priority = THEME_DISPLAY_ORDER.index(str(theme.get("key") or ""))
        except ValueError:
            priority = len(THEME_DISPLAY_ORDER)
        return (priority, idx)

    data["themes"] = [theme for _, theme in sorted(enumerate(themes), key=_sort_key)]
    return WebappThemesConfig.model_validate(data)


def _theme_sort_key(theme: WebappTheme, index: int) -> tuple[int, int]:
    try:
        priority = THEME_DISPLAY_ORDER.index(theme.key)
    except ValueError:
        priority = len(THEME_DISPLAY_ORDER)
    return (priority, index)


def _sorted_themes(themes: list[WebappTheme]) -> list[WebappTheme]:
    return [
        theme
        for _, theme in sorted(
            ((_theme_sort_key(t, i), t) for i, t in enumerate(themes)),
            key=lambda pair: pair[0],
        )
    ]


def _themes_config_from_list(
    default_theme: str | None,
    themes: list[WebappTheme],
) -> WebappThemesConfig:
    keys = {theme.key for theme in themes}
    descriptor_default = next(
        (theme.key for theme in themes if theme.default and theme.key not in DEFAULT_THEME_KEYS),
        None,
    ) or next((theme.key for theme in themes if theme.default), None)
    resolved_default = default_theme or descriptor_default or "dark"
    if themes and resolved_default not in keys:
        resolved_default = "dark" if "dark" in keys else themes[0].key
    config = WebappThemesConfig(default_theme=resolved_default, themes=_sorted_themes(themes))
    return _config_with_synced_default_flags(config)


DEFAULT_THEME_KEYS = ("dark", "light", "windows95", "ascii")
