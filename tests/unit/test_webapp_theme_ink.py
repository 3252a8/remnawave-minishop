"""The text over an accent: it reads where the theme's accent is not what is under it."""

from __future__ import annotations

import copy
import re
from types import SimpleNamespace
from typing import Any

import pytest

from bot.app.web.webapp.assets_theme import _initial_theme_head_markup
from config.theme_packages.builder import ThemeBuilder
from config.theme_packages.builder_entry import compiled_theme
from config.webapp_theme_ink import BUILT_IN_THEMES, reads_on_main_button, shop_accent_ink
from config.webapp_themes_config import effective_webapp_theme_tokens
from config.webapp_themes_models import WebappTheme
from config.webapp_themes_store import default_webapp_theme_descriptors


def test_the_ink_follows_the_shops_colour() -> None:
    """``frontend/src/lib/theme/ink.test.ts`` expects the same of the Mini App."""
    assert shop_accent_ink("#047857", "#ffffff") == ""
    assert shop_accent_ink("#00fe7a", "#ffffff") == "#03100a"
    assert shop_accent_ink("#1d4ed8", "#03100a") == "#ffffff"
    assert shop_accent_ink("var(--x)", "#ffffff") == ""


@pytest.mark.parametrize(
    ("ink", "accent", "base", "reads"),
    [
        ("#04080c", "#eaf6ff", "windows95", False),
        ("#ffffff", "#2f49b8", "windows95", True),
        ("#101010", "#00fe7a", "dark", False),
        ("#101010", "#ffffff", "dark", True),
        ("#101010", None, "dark", True),
    ],
)
def test_the_ink_reads_on_the_main_button(
    ink: str, accent: str | None, base: str, reads: bool
) -> None:
    assert reads_on_main_button(ink, accent, base) is reads


def _first_frame(style: dict[str, Any], base: str = "dark") -> str:
    builder = ThemeBuilder.model_validate({"based_on": base, "style": style})
    data = compiled_theme("mine", builder, default_webapp_theme_descriptors())
    data["active_variant"] = "light"
    request: Any = SimpleNamespace(get=lambda _name, default="": default)
    markup: str = _initial_theme_head_markup(request, WebappTheme.model_validate(data), "#00fe7a")
    return markup


def test_the_first_frame_of_a_theme_of_settings_has_the_same_ink() -> None:
    assert "--accent-contrast:#03100a" in _first_frame({"buttons": {"fill": "flat"}})
    # Nothing chosen: the core's own look.
    assert "--accent-contrast:#03100a" not in _first_frame({})
    # The theme's own accent with its own text.
    own = {"tokens": {"accent": "#2f49b8", "accent_contrast": "#ffffff"}}
    assert "#03100a" not in _first_frame({**own, "buttons": {"fill": "flat"}})


@pytest.mark.parametrize("primary", ["#00fe7a", "#1d4ed8", "#ffd400", "#111111"])
def test_without_settings_the_text_over_the_accent_is_as_it_was(primary: str) -> None:
    """The built-in themes and a theme without ``builder.json`` take the shop's main colour
    with the text of their own, as before the editor: whatever the colour, the scheme, the
    switch «the shop's colour» and «Compact home»."""
    request: Any = SimpleNamespace(get=lambda _name, default="": default)
    descriptors = default_webapp_theme_descriptors()
    assert set(descriptors) == BUILT_IN_THEMES
    own_theme = {**descriptors["dark"], "key": "shop-own"}
    for data in (*descriptors.values(), own_theme):
        looks = {**(data.get("looks") or {}), "home_view": "compact"}
        for change in ({}, {"use_primary_accent": True}, {"looks": looks}):
            for scheme in data.get("variants") or {data["active_variant"]: {}}:
                entry = {**data, **change, "active_variant": scheme}
                theme = WebappTheme.model_validate(entry)
                markup = _initial_theme_head_markup(request, theme, primary)
                tokens = effective_webapp_theme_tokens(theme, primary)
                contrasts = re.findall(r"--accent-contrast:([^;}]+)", markup)
                given = tokens.accent_contrast
                assert contrasts == ([given] if given else []), (data["key"], scheme, change)


def test_an_accent_paints_the_button_of_windows_95_with_a_text_that_reads() -> None:
    """The sheets of Windows 95 and ASCII take it for their main button and captions."""
    palette = {"accent": "#eaf6ff", "accent_contrast": "#04080c"}
    markup = _first_frame({"tokens": palette}, "windows95")
    assert "--theme-accent:#eaf6ff" in markup and "--theme-button-text:#04080c" in markup
    ocean = _first_frame({"tokens": {"accent": "#7fd7ff"}}, "ascii")
    assert "--theme-accent:#7fd7ff" in ocean and "--theme-button-text:#03100a" in ocean
    # Without an accent the button is the base's: the text over it the owner named, if it reads.
    dark = {"accent_contrast": "#04080c"}
    assert "--theme-button-text" not in _first_frame({"tokens": dark}, "windows95")
    assert "--theme-accent" not in _first_frame({"tokens": palette}, "dark")


def test_the_text_over_an_accent_of_the_themes_own_reads_on_it() -> None:
    """``builderCompile.test.ts`` expects the same of the editor and the demo."""

    def ink(style: dict[str, Any], base: str, scheme: str) -> str | None:
        builder = ThemeBuilder.model_validate({"based_on": base, "style": style})
        entry = compiled_theme("mine", builder, default_webapp_theme_descriptors())
        named: str | None = entry["variants"][scheme].get("accent_contrast")
        return named or entry["tokens"].get("accent_contrast")

    ocean = {"variants": {"dark": {"tokens": {"accent": "#7fd7ff"}}}}
    # Windows 95 writes in white over its own blue: not over the light blue of a palette.
    assert ink(ocean, "windows95", "dark") == "#03100a"
    # The accent of the scheme the theme opens in is the other's too.
    assert ink({**ocean, "scheme": "dark"}, "windows95", "light") == "#03100a"
    navy = {"tokens": {"accent": "#1d3a8a"}}
    assert ink(navy, "dark", "dark") == "#ffffff"
    assert ink(navy, "dark", "light") == "#ffffff"
    # A base with an accent of its own in the other scheme keeps it, and the text over it.
    bases = copy.deepcopy(default_webapp_theme_descriptors())
    bases["dark"]["variants"]["light"].update(accent="#047857", accent_contrast="#ffffff")
    pale = {"variants": {"dark": {"tokens": {"accent": "#e5e7eb"}}}}
    builder = ThemeBuilder.model_validate({"based_on": "dark", "style": pale})
    light = compiled_theme("mine", builder, bases)["variants"]["light"]
    assert (light["accent"], light["accent_contrast"]) == ("#047857", "#ffffff")
    # What the owner chose stays, whatever it reads like.
    chosen = {"tokens": {"accent": "#7fd7ff", "accent_contrast": "#ffffff"}}
    assert ink(chosen, "windows95", "dark") == "#ffffff"
