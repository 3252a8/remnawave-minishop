import json
from html.parser import HTMLParser
from types import SimpleNamespace

from bot.app.web.webapp.assets_theme import (
    WEBAPP_THEME_SCHEME_COOKIE,
    _initial_theme_for_request,
    _initial_theme_tokens,
)
from bot.app.web.webapp.html_payload import image_preload_markup, json_script_payload
from config.webapp_themes_config import WebappThemesConfig, builtin_webapp_themes_config


def test_logo_preload_cannot_create_attributes_or_elements() -> None:
    tags: list[tuple[str, list[tuple[str, str | None]]]] = []

    class Parser(HTMLParser):
        def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
            tags.append((tag, attrs))

    url = '/logo.png" onload="alert(1)"><meta http-equiv="refresh" content="0;url=/evil">'
    Parser().feed(image_preload_markup(url))
    assert len(tags) == 1
    assert tags[0][0] == "link"
    attrs = dict(tags[0][1])
    assert attrs["href"] == url
    assert set(attrs) == {"rel", "href", "as", "fetchpriority"}


def test_json_remains_data_even_with_html_end_tags() -> None:
    payload = {"title": '</script><meta http-equiv="refresh">', "ru": "Текст < & >"}
    encoded = json_script_payload(payload)
    assert "<" not in encoded
    assert json.loads(encoded) == payload


def test_initial_theme_is_identical_with_or_without_a_preview_link() -> None:
    catalog = builtin_webapp_themes_config("#abcdef")
    ordinary = _initial_theme_for_request(SimpleNamespace(query={}), catalog)
    preview = _initial_theme_for_request(
        SimpleNamespace(query={"theme_preview": "windows95"}), catalog
    )
    assert preview == ordinary


def _scheme_request(scheme: str) -> SimpleNamespace:
    return SimpleNamespace(query={}, cookies={WEBAPP_THEME_SCHEME_COOKIE: scheme})


def test_initial_theme_follows_the_scheme_the_mini_app_rendered() -> None:
    catalog = builtin_webapp_themes_config("#abcdef")
    default = _initial_theme_for_request(SimpleNamespace(query={}), catalog, user_theme_mode=True)
    light = _initial_theme_for_request(_scheme_request("light"), catalog, user_theme_mode=True)

    assert default.active_variant == "dark"
    assert light.key == default.key
    assert light.active_variant == "light"
    assert _initial_theme_tokens(light, "#abcdef")["color_scheme"] == "light"
    assert (
        _initial_theme_tokens(light, "#abcdef")["bg"]
        != _initial_theme_tokens(default, "#abcdef")["bg"]
    )


def test_initial_theme_ignores_the_scheme_when_customers_cannot_choose() -> None:
    catalog = builtin_webapp_themes_config("#abcdef")
    default = _initial_theme_for_request(SimpleNamespace(query={}), catalog)

    assert _initial_theme_for_request(_scheme_request("light"), catalog) == default
    for value in ("auto", "LIGHT; Path=/", ""):
        assert (
            _initial_theme_for_request(_scheme_request(value), catalog, user_theme_mode=True)
            == default
        )


def test_initial_theme_keeps_a_theme_without_both_variants() -> None:
    catalog = WebappThemesConfig(
        default_theme="custom",
        themes=[
            {
                "key": "custom",
                "enabled": True,
                "default": True,
                "tokens": {"color_scheme": "dark", "bg": "#101010"},
                "variants": {"dark": {"bg": "#000000"}},
            }
        ],
    )
    theme = _initial_theme_for_request(_scheme_request("light"), catalog, user_theme_mode=True)

    assert _initial_theme_tokens(theme, "#abcdef")["bg"] == "#000000"
