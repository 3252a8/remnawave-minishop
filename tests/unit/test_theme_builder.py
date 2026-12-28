"""Themes built from settings (builder.json, theme contract 2): schema, compiling, delivery."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from pydantic import ValidationError

from bot.app.web.webapp import assets_looks
from bot.app.web.webapp.assets_looks import (
    LOOK_STYLE_SHEETS,
    initial_looks_head_markup,
    look_css_route,
    look_style_sheet,
    look_style_sheet_href,
    look_style_sheets_version,
    theme_look_style_sheets,
    with_initial_look_attributes,
)
from config.theme_packages.archive import inspect_collection
from config.theme_packages.builder import (
    ThemeBuilder,
    apply_builder,
    compiled_fields,
    package_theme_api,
    without_builder_values,
)
from config.theme_packages.compat import check_folder
from config.webapp_themes_config import (
    PUBLIC_THEME_EXTRAS,
    builtin_webapp_themes_config,
    public_theme_payload,
)
from config.webapp_themes_models import ThemeLooks, WebappTheme
from config.webapp_themes_store import load_webapp_theme_dir, write_webapp_theme_dir

MEDIA = "/api/checkout-layouts/assets"
BUILDER: dict[str, Any] = {
    "schema_version": 1,
    "theme_api": 2,
    "style": {
        "tokens": {"bg": "#008080", "panel": "#c0c0c0", "--own-glow": "#ffff00"},
        "looks": {"surface": "win95"},
        "spacing": {"inner": 3},
        "motion": "none",
        "variants": {"dark": {"tokens": {"bg": "#101820"}}},
    },
}


def write_theme(folder: Path, builder: dict[str, Any] | None = BUILDER, **theme: Any) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    descriptor = {
        "key": folder.name,
        "names": {"en": "Mine"},
        "tokens": {"color_scheme": "light"},
        "variants": {"light": {"color_scheme": "light"}, "dark": {"color_scheme": "dark"}},
        **theme,
    }
    (folder / "theme.json").write_text(json.dumps(descriptor), encoding="utf-8")
    if builder is not None:
        (folder / "builder.json").write_text(json.dumps(builder), encoding="utf-8")
    return folder


def test_the_schema_is_strict() -> None:
    builder = ThemeBuilder.model_validate(BUILDER)
    assert builder.style.looks.surface == "win95"
    cases: list[dict[str, Any]] = [
        {**BUILDER, "theme_api": 1},
        {**BUILDER, "colors": {}},
        {"style": {"looks": {"surface": "neon"}}},
        {"style": {"spacing": {"inner": 6}}},
        {"style": {"tokens": {"not_a_token": "#000"}}},
        {"style": {"tokens": {"accent": "teal"}}},
        {"style": {"variants": {"sepia": {"tokens": {}}}}},
    ]
    for broken in cases:
        with pytest.raises(ValidationError):
            ThemeBuilder.model_validate(broken)


def test_compiling_puts_tokens_under_the_descriptor_and_the_rest_in_looks() -> None:
    builder = ThemeBuilder.model_validate(BUILDER)
    assert compiled_fields(builder)["looks"] == {
        "surface": "win95",
        "density": "compact",
        "motion": "none",
    }
    descriptor = {
        "key": "mine",
        "tokens": {"color_scheme": "light", "panel": "#dddddd"},
        "variants": {"dark": {"color_scheme": "dark"}},
    }
    data = apply_builder(descriptor, builder)
    # theme.json wins over the settings (the owner's edits).
    assert data["tokens"] == {
        "bg": "#008080",
        "panel": "#dddddd",
        "--own-glow": "#ffff00",
        "color_scheme": "light",
    }
    assert data["variants"] == {"dark": {"bg": "#101820", "color_scheme": "dark"}}
    theme = WebappTheme.model_validate(data)
    assert theme.looks is not None
    assert theme.looks.attributes() == {
        "data-look-surface": "win95",
        "data-density": "compact",
        "data-motion": "none",
    }
    # Written back, theme.json keeps only what differs from the settings.
    stored = without_builder_values(theme.model_dump(mode="json", exclude_none=True), builder)
    assert stored["tokens"] == {"panel": "#dddddd", "color_scheme": "light"}
    assert "looks" not in stored


def test_an_entry_reads_looks_leniently() -> None:
    theme = WebappTheme.model_validate(
        {"key": "x", "looks": {"surface": "hologram", "motion": "subtle", "future": 1}}
    )
    assert theme.looks == ThemeLooks(motion="subtle")
    assert WebappTheme.model_validate({"key": "y", "looks": "win95"}).looks is None
    assert WebappTheme.model_validate({"key": "z"}).looks is None


def test_a_theme_folder_with_settings_loads_compiled_and_saves_its_difference(
    tmp_path: Path,
) -> None:
    folder = write_theme(tmp_path / "mine")
    [theme] = load_webapp_theme_dir(tmp_path)
    assert theme.tokens.bg == "#008080"
    assert theme.looks is not None and theme.looks.surface == "win95"
    payload = public_theme_payload(theme, "#00fe7a")
    assert payload["looks"] == {"surface": "win95", "density": "compact", "motion": "none"}

    edited = theme.model_copy(update={"tokens": theme.tokens.model_copy(update={"text": "#111"})})
    write_webapp_theme_dir(
        tmp_path,
        builtin_webapp_themes_config("#00fe7a").model_copy(
            update={"themes": [edited], "default_theme": "mine"}
        ),
    )
    saved = json.loads((folder / "theme.json").read_text(encoding="utf-8"))
    assert saved["tokens"] == {"color_scheme": "light", "text": "#111"}
    assert "looks" not in saved
    [reloaded] = load_webapp_theme_dir(tmp_path)
    assert reloaded.tokens.text == "#111"
    assert reloaded.tokens.bg == "#008080"


def test_a_package_with_settings_is_of_the_second_contract(tmp_path: Path) -> None:
    folder = write_theme(tmp_path / "pkg" / "mine")
    [candidate] = inspect_collection(tmp_path / "pkg")
    assert candidate.error == "", candidate.detail
    assert candidate.metadata.compatibility.theme_api == 2
    assert candidate.theme is not None and candidate.theme.looks is not None
    assert candidate.theme.tokens.panel == "#c0c0c0"
    assert package_theme_api(folder, 1) == 2
    assert check_folder(folder).summary.level == "contract2"

    (folder / "builder.json").write_text(json.dumps({"style": {"looks": {"surface": "x"}}}))
    [broken] = inspect_collection(tmp_path / "pkg")
    assert broken.error == "invalid_theme_settings"


def test_built_in_themes_are_described_by_settings() -> None:
    catalog = builtin_webapp_themes_config("#00fe7a")
    for key, look in (("windows95", "win95"), ("ascii", "ascii")):
        theme = catalog.theme_by_key(key)
        assert theme is not None
        assert theme.css_file is None
        assert theme.looks is not None and theme.looks.surface == look
        assert theme_look_style_sheets(theme) == [look]
        # The shell's inline accent (the shop's colour) always won over the old CSS one.
        assert theme.tokens.accent is None
    dark = catalog.theme_by_key("dark")
    assert dark is not None and dark.looks is None and theme_look_style_sheets(dark) == []


def test_the_first_frame_carries_the_look_attributes_and_sheets() -> None:
    theme = builtin_webapp_themes_config("#00fe7a").theme_by_key("windows95")
    page = '<!doctype html>\n<html lang="ru">\n<head></head>'
    rendered = with_initial_look_attributes(page, theme)
    assert '<html data-look-surface="win95" data-motion="smooth" lang="ru">' in (rendered)
    markup = initial_looks_head_markup(theme)
    assert markup.startswith('<link rel="stylesheet" href="/webapp-looks/win95.css?v=')
    assert 'data-initial-look-css="win95"' in markup
    dark = builtin_webapp_themes_config("#00fe7a").theme_by_key("dark")
    assert with_initial_look_attributes(page, dark) == page
    assert initial_looks_head_markup(dark) == ""
    assert with_initial_look_attributes(page, None) == page


def test_the_look_route_serves_a_sheet_in_its_layer() -> None:
    async def scenario() -> None:
        served = look_style_sheet("ascii")
        assert served is not None
        text, version = served

        def request(name, **query):  # a stand-in for the aiohttp request
            return SimpleNamespace(
                app={"settings": SimpleNamespace(WEBAPP_ENABLED=True)},
                match_info={"name": name},
                query=query,
                headers={},
            )

        response = await look_css_route(request("ascii", v=version))
        assert response.text == text
        assert response.headers["Cache-Control"] == "public, max-age=31536000, immutable"
        assert response.headers["ETag"] == f'W/"look-{version}"'
        # The address the page writes, with the version of all the sheets, is kept too.
        href = look_style_sheet_href("ascii")
        page_version = href.split("?v=", 1)[1]
        assert page_version == look_style_sheets_version() != version
        from_page = await look_css_route(request("ascii", v=page_version))
        assert from_page.headers["Cache-Control"] == "public, max-age=31536000, immutable"
        # The home views come with the build: a tree without it serves the others.
        served = [name for name in LOOK_STYLE_SHEETS if look_style_sheet(name)]
        assert {"win95", "ascii", "effect-fall"} <= set(served)
        for name in served:
            assert look_style_sheet_href(name).endswith(f"?v={page_version}"), name
            listed = await look_css_route(request(name, v=page_version))
            assert listed.headers["Cache-Control"].endswith("immutable"), name
        stale = await look_css_route(request("ascii", v="old"))
        assert stale.headers["Cache-Control"] == "no-cache"
        from aiohttp import web

        with pytest.raises(web.HTTPNotFound):
            await look_css_route(request("glass"))

    asyncio.run(scenario())


def test_the_home_layout_lives_in_builder_json_only() -> None:
    builder = ThemeBuilder.model_validate(
        {
            "screens": {
                "cabinet": {
                    "home": {"blocks": [{"type": "actions"}, {"type": "logo", "hidden": True}]}
                }
            }
        }
    )
    data = apply_builder({"key": "mine", "tokens": {}}, builder)
    theme = WebappTheme.model_validate(data)
    assert theme.layout is not None and theme.layout.home is not None
    assert theme.layout.home.order == ["actions", "logo"] and theme.layout.home.logo_hidden
    payload = public_theme_payload(theme, "#00fe7a")
    assert payload["layout"] == {
        "home": {"order": ["actions", "logo"], "hidden": ["logo"], "logo_hidden": True}
    }
    stored = without_builder_values(theme.model_dump(mode="json", exclude_none=True), builder)
    assert "layout" not in stored
    # A theme without settings of the home screen has no layout: the core's own stands.
    assert "layout" not in public_theme_payload(WebappTheme(key="plain"), "#00fe7a")


def test_the_mini_app_gets_everything_it_draws_of_a_theme() -> None:
    """The running cabinet knows a theme by this payload alone: a field left out of it is
    seen in the editor and in the first frame, and is gone a moment later."""
    sha = "a" * 64
    entry = {
        "key": "mine",
        "css_file": "revisions/x/style.css",
        "base_css_file": "revisions/x/migrated.css",
        "looks": {"background": "media"},
        "layout": {"home": {"term": True}},
        "variants": {"dark": {"bg": "#000000"}},
        "background_media": {"dark": "builtin:wave", "phone": f"{MEDIA}/{sha}.png"},
        "effects": [{"id": "fall", "when": "dates", "from": "12-20", "to": "01-10"}],
        "font_files": {"ui": f"{MEDIA}/{sha}.woff2"},
        "icon_files": {"home": f"{MEDIA}/{sha}.svg"},
    }
    payload = public_theme_payload(WebappTheme.model_validate(entry), "#00fe7a")
    for name in ("base_css_file", "background_media", "effects", "font_files", "icon_files"):
        assert payload[name] == entry[name]
    # A new field of an entry is either sent or named here as the server's own.
    server_only = {"default", "css_variables", "css_variables_by_variant"}
    optional = {"variant_alias_for", "hidden"}
    assert set(WebappTheme.model_fields) - set(payload) == server_only | optional
    assert set(PUBLIC_THEME_EXTRAS).isdisjoint(public_theme_payload(WebappTheme(key="p"), ""))


def test_a_home_view_is_served_from_the_build_in_core_looks(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    theme = WebappTheme.model_validate({"key": "mine", "looks": {"home_view": "plate"}})
    assert theme_look_style_sheets(theme) == ["home-plate"]
    # The card and the compact view are the core's own: no sheet.
    for view in ("card", "compact"):
        own = WebappTheme.model_validate({"key": "mine", "looks": {"home_view": view}})
        assert theme_look_style_sheets(own) == []
    # A theme that arranges the blocks chose the compact view in the editor: it has a sheet.
    arranged = WebappTheme.model_validate(
        {
            "key": "mine",
            "looks": {"home_view": "compact"},
            "layout": {"home": {"order": ["subscription", "actions"]}},
        }
    )
    assert theme_look_style_sheets(arranged) == ["home-compact"]
    # Made by the build: nothing to serve without it.
    monkeypatch.setattr(assets_looks, "LOOKS_BUILT_DIR", tmp_path)
    monkeypatch.setattr(assets_looks, "_LOOK_CSS_CACHE", {})
    assert look_style_sheet("home-plate") is None
    (tmp_path / "home-plate.css").write_text(
        '[data-home-view="plate"] .x { color: red; }', encoding="utf-8"
    )
    served = look_style_sheet("home-plate")
    assert served is not None and "@layer core.looks {" in served[0]
    assert 'data-initial-look-css="home-plate"' in initial_looks_head_markup(theme)


def test_one_wrong_value_does_not_take_the_rest_of_the_entry_with_it() -> None:
    theme = WebappTheme.model_validate(
        {
            "key": "mine",
            "layout": {"home": {"term": "soon", "align": "end"}, "nav": {"order": ["settings"]}},
            "effects": [{"id": "fall", "when": "always", "shape": "confetti", "amount": "many"}],
        }
    )
    assert theme.layout is not None and theme.layout.home is not None
    assert theme.layout.home.align == "end" and theme.layout.home.term is False
    assert theme.layout.nav is not None and theme.layout.nav.order == ["settings"]
    assert [(effect.shape, effect.amount) for effect in theme.effects] == [(None, "many")]


@pytest.mark.parametrize(
    "settings",
    [
        {"style": {"tokens": {"--own\n": "1px"}}},
        {"style": {"background": {"media": {"dark": f"{MEDIA}/{'a' * 64}.png\n"}}}},
        {"style": {"type": {"ui": {"file": f"{MEDIA}/{'a' * 64}.woff2\n"}}}},
        {"style": {"shape": {"shadow": {"color": "#aabbcc\n"}}}},
        {"screens": {"cabinet": {"plugins": {"home": {"hidden": ["plugin.a.bb\n"]}}}}},
        {"screens": {"cabinet": {"nav": {"items": [{"id": "wheel:main\n"}]}}}},
        {"effects": [{"id": "fall", "when": "event:wheel.spin\n"}]},
        {"effects": [{"id": "fall", "when": "dates", "dates": {"from": "12-20", "to": "01-10\n"}}]},
    ],
)
def test_a_line_break_at_the_end_is_no_part_of_a_name(settings: dict[str, Any]) -> None:
    # `$` of Python takes it, that of the Mini App does not: the two would read a file apart.
    with pytest.raises(ValidationError):
        ThemeBuilder.model_validate(settings)
