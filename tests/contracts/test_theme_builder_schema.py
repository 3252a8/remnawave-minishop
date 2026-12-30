"""The schema of builder.json mirrors the looks of the theme contract and its TypeScript type.

``frontend/src/lib/theme/looks.ts`` is the registry of looks and shell settings;
``theme-contract.json`` (generated from it) carries them. The server's schema
(``config/theme_packages/builder.py``, literals in ``config/webapp_themes_models.py``)
must accept exactly those values, and ``frontend/src/lib/theme/builder.ts`` must
name the same fields. The demo's copy of the built-in themes drawn from settings
must be what the server compiles.
"""

from __future__ import annotations

import importlib.util
import json
import re
from pathlib import Path
from typing import Any, get_args

import pytest
from pydantic import ValidationError

from bot.app.web.webapp.assets_looks import (
    EFFECT_SHEET_PREFIX,
    EFFECTS_SOURCE_DIR,
    HOME_VIEW_SHEETS_LAYER,
    HOME_VIEW_STYLE_SHEETS,
    LOOK_STYLE_SHEETS,
    LOOK_THEMES,
    LOOKS_LAYER,
)
from config.theme_packages.builder import (
    BUILDER_DESCRIPTION_LIMIT,
    BUILDER_NAME_LIMIT,
    BUILDER_SCHEMA_VERSION,
    BUILDER_THEME_API,
    BuilderBase,
    BuilderStyle,
    BuilderVariant,
    ThemeBuilder,
    compiled_fields,
)
from config.theme_packages.builder_devices import (
    BuilderDeviceField,
    BuilderDevicesParams,
    BuilderDevicesStatus,
    BuilderStatusState,
    BuilderStatusStates,
)
from config.theme_packages.builder_nav import (
    NAV_HEIGHT_MAX,
    NAV_HEIGHT_MIN,
    NAV_HEIGHT_STEP,
    NAV_ICON_MAX,
    NAV_ICON_MIN,
    BuilderNav,
    BuilderNavDesktop,
    BuilderNavItem,
    BuilderNavPhone,
    NavFormat,
)
from config.theme_packages.builder_screens import (
    HOME_SUBSCRIPTION_PARTS,
    BuilderBonuses,
    BuilderCabinet,
    BuilderDevices,
    BuilderDialogs,
    BuilderHome,
    BuilderHomeBlock,
    BuilderHomeDesktop,
    BuilderPluginBlocks,
    BuilderPlugins,
    BuilderScreens,
    BuilderSettings,
    BuilderSubscription,
    BuilderSupport,
    HomeSubscriptionPart,
)
from config.theme_packages.builder_style import (
    BUILDER_PILL_ROUND,
    BUILDER_RADIUS_LIMIT,
    SHADOW_DEFAULTS,
    SUB_EXPIRING_HOURS,
    BuilderBorder,
    BuilderButtons,
    BuilderIcons,
    BuilderMaterial,
    BuilderProgress,
    BuilderRadius,
    BuilderShadow,
    BuilderShape,
    BuilderThresholds,
    BuilderType,
)
from config.theme_packages.compat import CONTRACT_DIR
from config.webapp_theme_appearance import (
    BgDesign,
    BgFit,
    BgGrain,
    BgMotion,
    BgPixels,
    BgPlace,
    BgPosition,
    BgTint,
    LookBackground,
)
from config.webapp_theme_composition import HOME_WIDE_ON_PHONE
from config.webapp_theme_devices import (
    DEVICE_ACTIONS,
    DEVICE_FIELDS,
    FREE_PLACES,
    STATUS_COLORS,
    STATUS_FORMS,
    STATUS_PLACES,
    STATUS_STATES,
    STATUS_TEXT_LIMIT,
)
from config.webapp_theme_screens import (
    BONUSES_BLOCKS,
    SCREEN_REGISTRIES,
    SETTINGS_GROUPS,
    SETTINGS_OPTIONAL_GROUPS,
    BonusesBlock,
    SettingsGroup,
)
from config.webapp_themes_models import (
    HOME_BLOCKS,
    HOME_ELEMENT_VISIBILITY_TOKEN_KEYS,
    HOME_PINNED_BLOCKS,
    LOOK_FIELDS,
    NAV_CORE_ITEMS,
    NAV_ITEMS_LIMIT,
    NAV_PINNED_ITEMS,
    SHELL_FIELDS,
    AnimateValues,
    Density,
    DialogPlace,
    FontDisplay,
    FontUi,
    Haptics,
    HomeBlock,
    HomeSubscriptionView,
    LookSurface,
    Motion,
    NavActive,
    NavDesktop,
    NavLabels,
    NavPhone,
    NavPlace,
    NavPosition,
    ReferralBonusListMode,
    ThemeLooks,
    ToastPlace,
    WebappTheme,
)
from config.webapp_themes_store import DEFAULT_THEMES_SOURCE_DIR
from config.webapp_themes_style import (
    STYLE_FIELDS,
    THEME_FONT_IDS,
    OwnNumber,
    StyleBorderColor,
    StyleBorderStyle,
    StyleButtonCaps,
    StyleButtonFill,
    StyleButtonShadow,
    StyleButtonShape,
    StyleFontButton,
    StyleFontMenu,
    StyleHeadingCaps,
    StyleIconColor,
    StyleIconSet,
    StyleMaterial,
    StyleProgress,
    StyleRadius,
    StyleShadow,
    StyleSubExpiring,
    StyleTrafficLow,
)
from tests.support.ts_literals import TsLiterals

ROOT = Path(__file__).resolve().parents[2]
BUILDER_TS = ROOT / "frontend" / "src" / "lib" / "theme" / "builder.ts"
BUILDER_LITERALS = TsLiterals(BUILDER_TS)
STYLE_LITERALS = TsLiterals(ROOT / "frontend" / "src" / "lib" / "theme" / "style.ts")
STYLE_SETTINGS_TS = (ROOT / "frontend" / "src" / "lib" / "theme" / "styleSettings.ts").read_text(
    encoding="utf-8"
)
HOME_COMPOSITION_LITERALS = TsLiterals(
    ROOT / "frontend" / "src" / "lib" / "theme" / "homeComposition.ts"
)
NAV_LITERALS = TsLiterals(ROOT / "frontend" / "src" / "lib" / "theme" / "nav.ts")
LOOKS_TS = (ROOT / "frontend" / "src" / "lib" / "theme" / "looks.ts").read_text(encoding="utf-8")
SCREEN_LAYOUT_LITERALS = TsLiterals(
    ROOT / "frontend" / "src" / "lib" / "theme" / "screensComposition.ts"
)
DEVICES_PARAMS_LITERALS = TsLiterals(
    ROOT / "frontend" / "src" / "lib" / "theme" / "devicesParams.ts"
)
CONTRACT = json.loads((CONTRACT_DIR / "theme-contract.json").read_text(encoding="utf-8"))
LITERALS = {
    "surface": LookSurface,
    "density": Density,
    "motion": Motion,
    "font_ui": FontUi,
    "font_display": FontDisplay,
    "nav": NavPhone,
    "home_view": HomeSubscriptionView,
    "haptics": Haptics,
    "animate_values": AnimateValues,
    "nav_place": NavPlace,
    "nav_pos": NavPosition,
    "nav_active": NavActive,
    "nav_labels": NavLabels,
    "nav_height": OwnNumber,
    "nav_icon": OwnNumber,
    "nav_desktop": NavDesktop,
    "dialog_place": DialogPlace,
    "dialog_dim": OwnNumber,
    "dialog_blur": OwnNumber,
    "toast_place": ToastPlace,
    "radius": StyleRadius,
    "material": StyleMaterial,
    "border_width": OwnNumber,
    "border_color": StyleBorderColor,
    "border_style": StyleBorderStyle,
    "shadow": StyleShadow,
    "button_fill": StyleButtonFill,
    "button_shadow": StyleButtonShadow,
    "button_height": OwnNumber,
    "button_caps": StyleButtonCaps,
    "button_shape": StyleButtonShape,
    "progress": StyleProgress,
    "progress_height": OwnNumber,
    "traffic_low": StyleTrafficLow,
    "sub_expiring": StyleSubExpiring,
    "icon_stroke": OwnNumber,
    "icon_set": StyleIconSet,
    "icon_color": StyleIconColor,
    "icon_size": OwnNumber,
    "heading_caps": StyleHeadingCaps,
    "font_button": StyleFontButton,
    "font_menu": StyleFontMenu,
    "background": LookBackground,
    "bg_place": BgPlace,
    "bg_fit": BgFit,
    "bg_position": BgPosition,
    "bg_motion": BgMotion,
    "bg_design": BgDesign,
    "bg_grain": BgGrain,
    "bg_tint": BgTint,
    "bg_pixels": BgPixels,
}


def _contract_values(section: str) -> dict[str, tuple[str, ...]]:
    return {
        item["name"]: tuple(value["name"] for value in item["values"]) for item in CONTRACT[section]
    }


def test_values_match_the_contract() -> None:
    looks = _contract_values("looks")
    shell = _contract_values("shell_settings")
    assert tuple(looks) == LOOK_FIELDS
    assert tuple(shell) == SHELL_FIELDS
    for name, values in {**looks, **shell}.items():
        assert get_args(LITERALS[name]) == values, name
    assert set(ThemeLooks.model_fields) == {*LOOK_FIELDS, *SHELL_FIELDS}
    assert tuple(CONTRACT["look_style_sheets"]) == LOOK_STYLE_SHEETS
    # Inherited looks (win95, ascii) are served in core.base, below core.looks.
    inherited = [
        name for name in LOOK_STYLE_SHEETS if not name.startswith(("home-", EFFECT_SHEET_PREFIX))
    ]
    assert CONTRACT["inherited_looks"] == {"layer": LOOKS_LAYER, "values": inherited}
    layers = [layer["name"] for layer in CONTRACT["layers"]]
    assert (
        layers.index(LOOKS_LAYER)
        < layers.index(HOME_VIEW_SHEETS_LAYER)
        == layers.index("core.looks")
    )
    for name in inherited:
        assert name in looks["surface"]
        # The sheet is the built-in theme's own, and the theme is drawn by the look.
        theme = DEFAULT_THEMES_SOURCE_DIR / LOOK_THEMES[name]
        assert (theme / "style.css").is_file()
        builder = json.loads((theme / "builder.json").read_text(encoding="utf-8"))
        assert builder["style"]["looks"]["surface"] == name
    # The views of the home screen drawn by a sheet of their own, made by the build.
    homes = tuple(f"home-{view}" for view in HOME_VIEW_STYLE_SHEETS)
    assert LOOK_STYLE_SHEETS[len(inherited) : len(inherited) + len(homes)] == homes
    # The effects of themes, made of sheets of their own in core.looks.
    effects = LOOK_STYLE_SHEETS[len(inherited) + len(homes) :]
    assert effects == ("effect-fall",)
    for name in effects:
        source = name.removeprefix(EFFECT_SHEET_PREFIX)
        assert (EFFECTS_SOURCE_DIR / f"{source}.css").is_file()
    assert set(HOME_VIEW_STYLE_SHEETS) < set(shell["home_view"])


MODELS = {
    "ThemeBuilder": ThemeBuilder,
    "BuilderStyle": BuilderStyle,
    "BuilderVariant": BuilderVariant,
    "BuilderType": BuilderType,
    "BuilderScreens": BuilderScreens,
    "BuilderCabinet": BuilderCabinet,
    "BuilderHome": BuilderHome,
    "BuilderSubscription": BuilderSubscription,
    "BuilderHomeBlock": BuilderHomeBlock,
    "BuilderHomeDesktop": BuilderHomeDesktop,
    "BuilderBonuses": BuilderBonuses,
    "BuilderSettings": BuilderSettings,
    "BuilderSupport": BuilderSupport,
    "BuilderDialogs": BuilderDialogs,
    "BuilderNav": BuilderNav,
    "BuilderNavPhone": BuilderNavPhone,
    "BuilderNavDesktop": BuilderNavDesktop,
    "BuilderNavItem": BuilderNavItem,
    "BuilderDevices": BuilderDevices,
    "BuilderPlugins": BuilderPlugins,
    "BuilderPluginBlocks": BuilderPluginBlocks,
}


def test_the_typescript_type_names_the_same_fields() -> None:
    for name, model in MODELS.items():
        assert BUILDER_LITERALS.type_fields(name) == set(model.model_fields), name
    source = BUILDER_LITERALS.source
    for constant, value in {
        "BUILDER_SCHEMA_VERSION": BUILDER_SCHEMA_VERSION,
        "BUILDER_THEME_API": BUILDER_THEME_API,
        "BUILDER_NAME_LIMIT": BUILDER_NAME_LIMIT,
        "BUILDER_DESCRIPTION_LIMIT": BUILDER_DESCRIPTION_LIMIT,
    }.items():
        assert f"{constant} = {value};" in source, constant
    assert BUILDER_LITERALS.array("BUILDER_BASES") == get_args(BuilderBase)
    parts = BUILDER_LITERALS.array("BUILDER_HOME_SUBSCRIPTION_PARTS")
    assert parts == get_args(HomeSubscriptionPart) == tuple(HOME_SUBSCRIPTION_PARTS)
    assert set(HOME_SUBSCRIPTION_PARTS.values()) == set(HOME_ELEMENT_VISIBILITY_TOKEN_KEYS)
    blocks = HOME_COMPOSITION_LITERALS.array("HOME_BLOCKS")
    assert blocks == HOME_BLOCKS == get_args(HomeBlock)
    [pinned] = re.findall(r"^  pinned: \[(.*?)\]", HOME_COMPOSITION_LITERALS.source, re.M)
    assert set(re.findall(r'"([a-z_]+)"', pinned)) == set(HOME_PINNED_BLOCKS)
    assert (
        SCREEN_LAYOUT_LITERALS.array("BONUSES_BLOCKS") == BONUSES_BLOCKS == get_args(BonusesBlock)
    )
    groups = SCREEN_LAYOUT_LITERALS.array("SETTINGS_GROUPS")
    assert groups == SETTINGS_GROUPS == get_args(SettingsGroup)
    optional = SCREEN_LAYOUT_LITERALS.array("SETTINGS_OPTIONAL_GROUPS")
    assert set(optional) == set(SETTINGS_OPTIONAL_GROUPS)


def test_the_blocks_too_wide_for_half_a_phone_are_the_same_on_both_sides() -> None:
    def listed(source: str) -> list[set[str]]:
        found = re.findall(r"wideOnPhone: \[(.*?)\]", source, re.DOTALL)
        return [set(re.findall(r'"([a-z_]+)"', names)) for names in found]

    assert listed(HOME_COMPOSITION_LITERALS.source) == [set(HOME_WIDE_ON_PHONE)]
    screens = [set(registry.wide_on_phone) for registry in SCREEN_REGISTRIES.values()]
    assert listed(SCREEN_LAYOUT_LITERALS.source) == screens


def test_the_parameters_of_devices_are_the_same_on_both_sides() -> None:
    literals = DEVICES_PARAMS_LITERALS
    for model in (
        BuilderDevicesParams,
        BuilderDevicesStatus,
        BuilderStatusStates,
        BuilderStatusState,
        BuilderDeviceField,
    ):
        assert literals.type_fields(model.__name__) == set(model.model_fields), model.__name__
    for name, values in {
        "DEVICE_FIELDS": DEVICE_FIELDS,
        "DEVICE_ACTIONS": DEVICE_ACTIONS,
        "FREE_PLACES": FREE_PLACES,
        "STATUS_FORMS": STATUS_FORMS,
        "STATUS_PLACES": STATUS_PLACES,
        "STATUS_STATES": STATUS_STATES,
        "STATUS_COLORS": STATUS_COLORS,
    }.items():
        assert literals.array(name) == values, name
    assert f"STATUS_TEXT_LIMIT = {STATUS_TEXT_LIMIT};" in literals.source


def test_bonuses_and_settings_compile_into_the_entry() -> None:
    builder = ThemeBuilder.model_validate(
        {
            "screens": {
                "cabinet": {
                    "bonuses": {
                        "blocks": [{"type": "referrals"}, {"type": "gifts"}],
                        "bonus_list": "expanded",
                    },
                    "settings": {
                        "blocks": [{"type": "general"}, {"type": "codes", "hidden": True}]
                    },
                }
            }
        }
    )
    fields = compiled_fields(builder)
    assert fields["tokens"] == {"referral_bonus_list": "expanded"}
    assert fields["layout"] == {
        "bonuses": {"order": ["referrals", "gifts"], "hidden": []},
        "settings": {"order": ["general", "codes"], "hidden": ["codes"]},
    }
    theme = WebappTheme.model_validate({"key": "mine", **fields})
    assert theme.layout is not None and theme.layout.home is None
    assert theme.layout.bonuses is not None and theme.layout.bonuses.order == ["referrals", "gifts"]
    assert theme.layout.settings is not None and theme.layout.settings.hidden == ["codes"]
    assert set(get_args(ReferralBonusListMode)) == {"plain", "collapsed", "expanded", "list"}
    listed = ThemeBuilder.model_validate(
        {"screens": {"cabinet": {"bonuses": {"bonus_list": "list"}}}}
    )
    assert compiled_fields(listed)["tokens"] == {"referral_bonus_list": "list"}
    for wrong in (
        {"bonuses": {"blocks": [{"type": "gifts", "hidden": True}]}},
        {"bonuses": {"blocks": [{"type": "gifts"}, {"type": "gifts"}]}},
        {"bonuses": {"bonus_list": "open"}},
        {"settings": {"blocks": [{"type": "general", "hidden": True}]}},
        {"settings": {"blocks": [{"type": "support"}]}},
    ):
        with pytest.raises(ValidationError):
            ThemeBuilder.model_validate({"screens": {"cabinet": wrong}})
    # Read leniently: unknown groups are dropped, a required one is never hidden.
    lenient = WebappTheme.model_validate(
        {
            "key": "mine",
            "layout": {"settings": {"order": ["menu", "wheel"], "hidden": ["general", "profile"]}},
        }
    )
    assert lenient.layout is not None and lenient.layout.settings is not None
    assert lenient.layout.settings.order == ["menu"]
    assert lenient.layout.settings.hidden == ["profile"]


def test_hidden_blocks_of_plugins_compile_apart_from_the_screens() -> None:
    block = "plugin.bonus-wheel.status-banner"
    builder = ThemeBuilder.model_validate(
        {"screens": {"cabinet": {"plugins": {"home": {"hidden": [block]}}}}}
    )
    fields = compiled_fields(builder)
    # No arrangement of the home screen: hiding a plugin lays nothing out on the grid.
    assert fields["layout"] == {"plugins": {"home": {"hidden": [block]}}}
    theme = WebappTheme.model_validate({"key": "mine", **fields})
    assert theme.layout is not None and theme.layout.home is None
    assert theme.layout.plugins == {"home": {"hidden": [block]}}
    for wrong in (
        {"home": {"hidden": ["subscription"]}},
        {"home": {"hidden": [block, block]}},
        {"bonuses": {"hidden": [block]}},
    ):
        with pytest.raises(ValidationError):
            ThemeBuilder.model_validate({"screens": {"cabinet": {"plugins": wrong}}})
    lenient = {"home": {"hidden": [block, "x", 1]}, "wheel": {"hidden": [block]}, "invite": 3}
    read = WebappTheme.model_validate({"key": "mine", "layout": {"plugins": lenient}})
    assert read.layout is not None and read.layout.plugins == {"home": {"hidden": [block]}}


def test_blocks_of_plugins_stand_in_the_lists_of_the_screens() -> None:
    a, b = "plugin.wheel.friends-entry", "plugin.wheel.entry"
    placed = [{"type": b, "kept": True}, {"type": "gifts"}, {"type": a, "width": 3}]
    home = [{"type": "subscription"}, {"type": a, "width": 2}, {"type": "actions"}]
    fields = compiled_fields(
        ThemeBuilder.model_validate(
            {"screens": {"cabinet": {"bonuses": {"blocks": placed}, "home": {"blocks": home}}}}
        )
    )
    theme = WebappTheme.model_validate({"key": "mine", **fields})
    assert theme.layout is not None
    bonuses, homes = theme.layout.bonuses, theme.layout.home
    assert bonuses is not None and homes is not None
    assert (bonuses.order, bonuses.width, bonuses.kept) == ([b, "gifts", a], {a: 3}, [b])
    assert (homes.order, homes.width, homes.kept) == (["subscription", a, "actions"], {a: 2}, [])
    for wrong in (
        {"type": a, "variant": "card"},
        {"type": a, "hidden": True},  # screens.cabinet.plugins says it
        {"type": "gifts", "kept": True},
        {"type": "plugin.wheel"},
    ):
        with pytest.raises(ValidationError):
            ThemeBuilder.model_validate({"screens": {"cabinet": {"bonuses": {"blocks": [wrong]}}}})


def test_a_block_has_a_width_of_its_own_on_a_phone() -> None:
    plugin = "plugin.wheel.entry"
    home = [{"type": "subscription", "width": 4, "phone_width": 3}, {"type": "traffic"}]
    codes = [{"type": plugin, "phone_width": 3}, {"type": "codes", "phone_width": 6}]
    fields = compiled_fields(
        ThemeBuilder.model_validate(
            {"screens": {"cabinet": {"home": {"blocks": home}, "bonuses": {"blocks": codes}}}}
        )
    )
    assert fields["layout"]["home"]["phone_width"] == {"subscription": 3}
    assert fields["layout"]["bonuses"]["phone_width"] == {plugin: 3, "codes": 6}
    # Without it the entry says nothing: the core decides, as before.
    plain = ThemeBuilder.model_validate(
        {"screens": {"cabinet": {"home": {"blocks": [{"type": "traffic", "width": 3}]}}}}
    )
    assert "phone_width" not in compiled_fields(plain)["layout"]["home"]

    theme = WebappTheme.model_validate({"key": "mine", **fields})
    assert theme.layout is not None and theme.layout.home is not None
    assert theme.layout.bonuses is not None
    assert theme.layout.home.phone_width == {"subscription": 3}
    assert theme.layout.bonuses.phone_width == {plugin: 3, "codes": 6}
    odd = {"traffic": 3, "hero": 3, "banners": 4, "offers": True, "wheel": 3}
    for screen, kept in (("home", {"traffic": 3}), ("devices", {})):
        entry = {"key": "mine", "layout": {screen: {"phone_width": {**odd, "list": 3}}}}
        read = WebappTheme.model_validate(entry).layout
        assert getattr(read, screen).phone_width == kept

    for screen, wrong in (
        ("home", {"blocks": [{"type": "traffic", "phone_width": 2}]}),
        ("home", {"blocks": [{"type": "hero", "phone_width": 3}]}),
        ("devices", {"blocks": [{"type": "list", "phone_width": 3}]}),
        # A computer's own list has nothing to say of a phone.
        ("home", {"desktop": {"blocks": [{"type": "traffic", "phone_width": 3}]}}),
        ("bonuses", {"desktop": {"blocks": [{"type": "codes", "phone_width": 6}]}}),
    ):
        with pytest.raises(ValidationError):
            ThemeBuilder.model_validate({"screens": {"cabinet": {screen: wrong}}})


def test_the_home_layout_compiles_into_the_entry() -> None:
    builder = ThemeBuilder.model_validate(
        {
            "screens": {
                "cabinet": {
                    "home": {
                        "subscription": {"view": "plate", "term": True},
                        "blocks": [{"type": "actions"}, {"type": "offers", "hidden": True}],
                        "desktop": {"blocks": [{"type": "subscription"}], "columns": 2},
                    }
                }
            }
        }
    )
    fields = compiled_fields(builder)
    assert fields["looks"] == {"home_view": "plate"}
    assert fields["layout"] == {
        "home": {
            "order": ["actions", "offers"],
            "hidden": ["offers"],
            "term": True,
            "desktop": {"order": ["subscription"], "hidden": [], "columns": 2},
        }
    }
    theme = WebappTheme.model_validate({"key": "mine", **fields})
    assert theme.looks is not None and theme.looks.attributes() == {"data-home-view": "plate"}
    assert theme.layout is not None and theme.layout.home is not None
    assert theme.layout.home.desktop is not None and theme.layout.home.desktop.columns == 2
    # Without settings of the home screen there is no layout: the core's own stands.
    assert "layout" not in compiled_fields(ThemeBuilder.model_validate({}))
    for wrong in (
        {"blocks": [{"type": "actions", "hidden": True}]},
        {"blocks": [{"type": "offers"}, {"type": "offers"}]},
        {"blocks": [{"type": "wheel"}]},
        {"desktop": {"columns": 3}},
        {"subscription": {"view": "hologram"}},
    ):
        with pytest.raises(ValidationError):
            ThemeBuilder.model_validate({"screens": {"cabinet": {"home": wrong}}})


def test_settings_compile_into_tokens_and_shell_attributes() -> None:
    builder = ThemeBuilder.model_validate(
        {
            "name": "  Mine ",
            "style": {
                "type": {"ui": "serif", "display": "grotesque"},
                "shape": {"radius": 6},
                "spacing": {"inner": 3},
            },
            "screens": {
                "cabinet": {
                    "home": {"subscription": {"show": {"balance": "hidden"}}},
                    "nav": {"phone": {"format": "bar"}},
                }
            },
        }
    )
    assert builder.name == "Mine"
    fields = compiled_fields(builder)
    assert fields["tokens"] == {"radius": "6px", "home_balance_visibility": "hidden"}
    looks = ThemeLooks.model_validate(fields["looks"])
    assert looks.attributes() == {
        "data-density": "compact",
        "data-font-ui": "serif",
        "data-font-display": "grotesque",
        "data-nav": "bar",
    }
    for wrong in (
        {"style": {"shape": {"radius": BUILDER_RADIUS_LIMIT + 1}}},
        {"style": {"haptics": "loud"}},
        {"style": {"animate_values": True}},
        {"screens": {"cabinet": {"nav": {"phone": "side"}}}},
        {"name": "x" * (BUILDER_NAME_LIMIT + 1)},
    ):
        with pytest.raises(ValidationError):
            ThemeBuilder.model_validate(wrong)


def test_the_text_over_the_accent_leaves_the_button_of_the_theme() -> None:
    """The text takes the place of the core's white; no fill is chosen for the theme
    (builderCompile.test.ts expects the same)."""

    def fields(style: dict[str, Any], **rest: Any) -> dict[str, Any]:
        builder = ThemeBuilder.model_validate({"based_on": "dark", "style": style, **rest})
        compiled: dict[str, Any] = compiled_fields(builder)
        return compiled

    variants = {"light": {"tokens": {"accent_contrast": "#101010"}}}
    own = fields({"variants": variants})
    inked = {"accent_contrast": "#101010", "--theme-button-text": "#101010"}
    assert (own["looks"], own["tokens"], own["variants"]) == ({}, {}, {"light": inked})
    assert fields({"tokens": {"accent_contrast": "#101010"}})["tokens"] == inked
    filled = fields({"variants": variants, "buttons": {"fill": "flat"}})
    assert filled["looks"] == {"button_fill": "flat"}
    plain = {"light": {"tokens": {"accent": "#101010"}}}
    assert fields({"variants": plain})["variants"] == {"light": {"accent": "#101010"}}
    # A theme moved from the older format, or that is a base itself, has its own button.
    for rest in ({"migrated_css": True}, {"based_on": None}):
        kept = fields({"variants": variants}, **rest)
        assert kept["looks"] == {}
        assert kept["variants"] == {"light": {"accent_contrast": "#101010"}}


def test_the_settings_keep_a_token_as_the_theme_entry_does() -> None:
    """The editor draws the settings, the cabinet the entry: neither rounds for itself."""
    tokens = {"accent": "#FFF", "home_logo_scale": 117, "home_logo_width_mobile": 999, "bg": "#FFF"}
    builder = ThemeBuilder.model_validate(
        {"based_on": "dark", "style": {"tokens": tokens, "variants": {"dark": {"tokens": tokens}}}}
    )
    kept = {"accent": "#ffffff", "home_logo_scale": 115, "home_logo_width_mobile": 300}
    assert builder.style.tokens == {**kept, "bg": "#FFF"}
    assert builder.style.variants["dark"].tokens == builder.style.tokens
    entry = WebappTheme.model_validate({"key": "x", "tokens": builder.style.tokens})
    drawn = entry.tokens.model_dump(exclude_none=True)
    assert {name: drawn[name] for name in builder.style.tokens} == builder.style.tokens


def test_built_in_settings_are_valid() -> None:
    themes = ROOT / "backend" / "bot" / "app" / "web" / "themes"
    found = sorted(path.parent.name for path in themes.glob("*/builder.json"))
    assert found == ["ascii", "windows95"]
    for name in found:
        ThemeBuilder.model_validate_json((themes / name / "builder.json").read_bytes())


def test_demo_copy_of_the_built_in_themes_is_current() -> None:
    path = ROOT / "scripts" / "export_theme_builtins.py"
    spec = importlib.util.spec_from_file_location("export_theme_builtins", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    committed = module.OUTPUT_PATH.read_text(encoding="utf-8").replace("\r\n", "\n")
    assert committed == module.serialize(), (
        "frontend/src/lib/webapp/previewMock/builtinThemes.generated.json is stale; "
        "run `python scripts/export_theme_builtins.py`."
    )


def test_the_menu_mirrors_its_typescript_registry() -> None:
    assert BUILDER_LITERALS.array("BUILDER_NAV_FORMATS") == get_args(NavFormat)
    assert set(get_args(NavPhone)) == set(get_args(NavFormat))
    assert NAV_LITERALS.array("NAV_CORE_ITEMS") == NAV_CORE_ITEMS
    assert set(NAV_LITERALS.array("NAV_PINNED_ITEMS")) == set(NAV_PINNED_ITEMS)
    assert f"NAV_ITEMS_LIMIT = {NAV_ITEMS_LIMIT};" in NAV_LITERALS.source
    height = (NAV_HEIGHT_MIN, NAV_HEIGHT_MAX, NAV_HEIGHT_STEP)
    assert f"NAV_HEIGHT_RANGE = [{', '.join(map(str, height))}] as const;" in LOOKS_TS
    assert f"NAV_ICON_RANGE = [{NAV_ICON_MIN}, {NAV_ICON_MAX}, 1] as const;" in LOOKS_TS


def test_the_menu_compiles_into_shell_attributes_and_its_order() -> None:
    builder = ThemeBuilder.model_validate(
        {
            "screens": {
                "cabinet": {
                    "nav": {
                        "phone": {
                            "format": "island",
                            "place": "top",
                            "position": "center",
                            "active": "pill",
                            "labels": "active",
                            "height": 60,
                            "icon": 22,
                        },
                        "desktop": {"format": "topbar"},
                        "items": [
                            {"id": "devices"},
                            {"id": "bonus-wheel:wheel"},
                            {"id": "invite", "hidden": True},
                        ],
                    }
                }
            }
        }
    )
    fields = compiled_fields(builder)
    assert fields["tokens"] == {"--bottom-nav-height": "60px", "--nav-icon": "22px"}
    assert ThemeLooks.model_validate(fields["looks"]).attributes() == {
        "data-nav": "island",
        "data-nav-place": "top",
        "data-nav-pos": "center",
        "data-nav-active": "pill",
        "data-nav-labels": "active",
        "data-nav-height": "own",
        "data-nav-icon": "own",
        "data-nav-desktop": "topbar",
    }
    assert fields["layout"]["nav"] == {
        "order": ["devices", "bonus-wheel:wheel", "invite"],
        "hidden": ["invite"],
    }
    entry = WebappTheme.model_validate(
        {"key": "mine", "names": {"ru": "Mine"}, "tokens": {}, **fields}
    )
    assert entry.layout is not None and entry.layout.nav is not None
    assert entry.layout.nav.hidden == ["invite"]
    for wrong in (
        {"phone": {"height": 45}},
        {"phone": {"height": 80}},
        {"phone": {"icon": 15}},
        {"phone": {"format": "floating"}},
        {"phone": {"format": "drawer"}},
        {"phone": "island"},
        {"phone": {"position": "top"}},
        {"phone": {"place": "left"}},
        {"phone": {"format": "top"}},
        {"phone": {"format": "rail"}},
        {"desktop": {"format": "rail"}},
        {"items": [{"id": "home", "hidden": True}]},
        {"items": [{"id": "settings", "hidden": True}]},
        {"items": [{"id": "admin"}]},
        {"items": [{"id": "devices"}, {"id": "devices"}]},
        {"items": [{"id": f"plugin:view{index}"} for index in range(NAV_ITEMS_LIMIT + 1)]},
    ):
        with pytest.raises(ValidationError):
            ThemeBuilder.model_validate({"screens": {"cabinet": {"nav": wrong}}})


def test_the_menu_of_a_theme_entry_is_read_leniently() -> None:
    entry = WebappTheme.model_validate(
        {
            "key": "mine",
            "names": {"ru": "Mine"},
            "tokens": {},
            "looks": {"nav": "launcher", "nav_height": "61", "nav_desktop": "dock"},
            "layout": {
                "nav": {"order": ["settings", "admin", "x:y", 5], "hidden": ["home", "x:y"]}
            },
        }
    )
    assert entry.looks is not None
    assert entry.looks.attributes() == {"data-nav": "launcher"}
    assert entry.layout is not None and entry.layout.nav is not None
    assert entry.layout.nav.order == ["settings", "x:y"]
    assert entry.layout.nav.hidden == ["x:y"]


def test_the_notices_stand_at_an_edge_and_a_side() -> None:
    for place in get_args(ToastPlace):
        builder = ThemeBuilder.model_validate(
            {"screens": {"cabinet": {"dialogs": {"toasts": place}}}}
        )
        assert ThemeLooks.model_validate(compiled_fields(builder)["looks"]).attributes() == {
            "data-toast-place": place
        }
    assert {tuple(place.split("-")) for place in get_args(ToastPlace)} == {
        (edge, side) for edge in ("top", "bottom") for side in ("left", "center", "right")
    }
    with pytest.raises(ValidationError):
        ThemeBuilder.model_validate({"screens": {"cabinet": {"dialogs": {"toasts": "corner"}}}})
    # A stored theme with a word this core does not know keeps the core's own menu and notices.
    looks = ThemeLooks.lenient({"nav": "drawer", "toast_place": "corner", "density": "compact"})
    assert looks is not None and looks.attributes() == {"data-density": "compact"}


STYLE_MODELS = {
    "BuilderShape": BuilderShape,
    "BuilderRadius": BuilderRadius,
    "BuilderBorder": BuilderBorder,
    "BuilderShadow": BuilderShadow,
    "BuilderMaterial": BuilderMaterial,
    "BuilderButtons": BuilderButtons,
    "BuilderProgress": BuilderProgress,
    "BuilderThresholds": BuilderThresholds,
    "BuilderIcons": BuilderIcons,
}


def test_the_style_by_parameters_mirrors_its_typescript_module() -> None:
    for name, model in STYLE_MODELS.items():
        assert STYLE_LITERALS.type_fields(name) == set(model.model_fields), name
    source = STYLE_LITERALS.source
    for constant, value in {
        "BUILDER_RADIUS_LIMIT": BUILDER_RADIUS_LIMIT,
        "BUILDER_PILL_ROUND": BUILDER_PILL_ROUND,
    }.items():
        assert f"{constant} = {value};" in source, constant
    assert STYLE_LITERALS.array("BUILDER_RADIUS_ROLES") == tuple(BuilderRadius.model_fields)
    defaults = ", ".join(
        f'{name}: "{value}"' if isinstance(value, str) else f"{name}: {value}"
        for name, value in SHADOW_DEFAULTS.items()
    )
    assert f"SHADOW_DEFAULTS = {{ {defaults} }} as const;" in source
    assert f"SUB_EXPIRING_HOURS = [{', '.join(map(str, SUB_EXPIRING_HOURS))}] as const;" in (
        STYLE_SETTINGS_TS
    )
    for font in THEME_FONT_IDS:
        assert f"  {font}: {{ stack:" in STYLE_SETTINGS_TS, font
    assert set(THEME_FONT_IDS) < set(get_args(FontUi)) & set(get_args(FontDisplay))
    assert SHELL_FIELDS[-len(STYLE_FIELDS) :] == STYLE_FIELDS


def test_the_style_by_parameters_compiles_into_attributes_and_tokens() -> None:
    builder = ThemeBuilder.model_validate(
        {
            "style": {
                "shape": {
                    "radius": {"card": 14, "button": 8, "pill": BUILDER_PILL_ROUND},
                    "border": {"width": 2, "color": "accent"},
                    "shadow": {"x": 4, "y": 4, "blur": 0, "alpha": 100},
                },
                "material": {"kind": "glass", "blur": 8},
                "buttons": {"fill": "soft", "height": 52, "caps": True},
                "progress": {
                    "kind": "segments",
                    "height": 10,
                    "thresholds": {"low": 90, "expiring": 72},
                },
                "icons": {"stroke": 1.4, "size": 20},
                "type": {"ui": "manrope", "display": "plex", "buttons": "mono", "caps": True},
            }
        }
    )
    fields = compiled_fields(builder)
    assert fields["tokens"] == {
        "--radius-card": "14px",
        "--radius-dialog": "14px",
        "--theme-radius-card": "14px",
        "--radius-button": "8px",
        "--radius-pill": "999px",
        "--theme-shadow": (
            "4px 4px 0px color-mix(in srgb, #000000 "
            "calc(100% * var(--theme-shadow-strength, 1)), transparent)"
        ),
        "--theme-shadow-x": "4px",
        "--theme-shadow-y": "4px",
        "--theme-border-width": "2px",
        "--material-blur": "8px",
        "--theme-button-height": "52px",
        "--theme-progress-height": "10px",
        "--theme-icon-stroke": "1.4",
        "--theme-icon-size": "20px",
    }
    assert ThemeLooks.model_validate(fields["looks"]).attributes() == {
        "data-font-ui": "manrope",
        "data-font-display": "plex",
        "data-radius": "roles",
        "data-material": "glass",
        "data-look-background": "shapes",  # glass brings them
        "data-border-width": "own",
        "data-border-color": "accent",
        "data-shadow": "own",
        "data-button-fill": "soft",
        "data-button-height": "own",
        "data-button-caps": "caps",
        "data-button-shape": "rounded",
        "data-progress": "segments",
        "data-progress-height": "own",
        "data-traffic-low": "90",
        "data-sub-expiring": "72",
        "data-icon-stroke": "own",
        "data-icon-size": "own",
        "data-heading-caps": "caps",
        "data-font-button": "mono",
    }
    # Format 1: one number for every role of corners is still the radius token.
    old = compiled_fields(ThemeBuilder.model_validate({"style": {"shape": {"radius": 6}}}))
    assert old["tokens"] == {"radius": "6px"}
    for wrong in (
        {"shape": {"radius": {"card": BUILDER_RADIUS_LIMIT + 1}}},
        {"shape": {"radius": {"pill": 500}}},
        {"shape": {"radius": {"corner": 4}}},
        {"shape": {"border": {"width": 5}}},
        {"shape": {"shadow": {"alpha": 33}}},
        {"shape": {"shadow": {"color": "red"}}},
        {"material": {"kind": "paper"}},
        {"material": {"blur": 6}},
        {"buttons": {"height": 35}},
        {"progress": {"thresholds": {"low": 99}}},
        {"progress": {"thresholds": {"expiring": 5}}},
        {"icons": {"stroke": 1.3}},
        {"type": {"menu": "comic"}},
    ):
        with pytest.raises(ValidationError):
            ThemeBuilder.model_validate({"style": wrong})


def test_the_theme_files_mirror_their_typescript_names() -> None:
    from config.webapp_themes_style import FONT_FILE_FAMILIES, ICON_SET_NAMES

    for role, family in FONT_FILE_FAMILIES.items():
        assert f'  {role}: "{family}",' in STYLE_SETTINGS_TS, role
    settings = TsLiterals(ROOT / "frontend" / "src" / "lib" / "theme" / "styleSettings.ts")
    assert settings.array("ICON_SET_NAMES") == ICON_SET_NAMES
