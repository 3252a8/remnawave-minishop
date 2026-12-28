import json
from html.parser import HTMLParser
from types import SimpleNamespace
from typing import Any, cast

import pytest

from bot.app.web.webapp.assets_theme import (
    WEBAPP_THEME_SCHEME_COOKIE,
    _initial_theme_for_request,
    _initial_theme_head_markup,
    _initial_theme_tokens,
)
from bot.app.web.webapp.html_payload import image_preload_markup, json_script_payload
from config.theme_packages.builder import ThemeBuilder
from config.theme_packages.builder_entry import compiled_theme
from config.webapp_themes_config import (
    WebappThemesConfig,
    builtin_webapp_themes_config,
    public_theme_payload,
    webapp_theme_in_color_scheme,
)
from config.webapp_themes_models import ThemeTokens, WebappTheme, resolve_webapp_theme_tokens
from config.webapp_themes_store import default_webapp_theme_descriptors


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


def test_the_first_frame_takes_what_a_scheme_does_not_name_as_the_cabinet_does() -> None:
    catalog = builtin_webapp_themes_config("#abcdef")
    dark = catalog.theme_by_key("dark")
    assert dark is not None
    dark.variants["dark"].accent = "#fb7185"
    dark.variants["dark"].admin_bg = "#010203"
    light = _initial_theme_for_request(_scheme_request("light"), catalog, user_theme_mode=True)
    tokens = _initial_theme_tokens(light, "#abcdef")

    # The cabinet lays the scheme over the tokens of the one the theme opens in.
    payload = public_theme_payload(dark, "#abcdef")
    opening, own = cast(Any, payload["tokens"]), cast(Any, payload["variants"])["light"]
    assert tokens == {k: v for k, v in {**opening, **own}.items() if k != "admin_bg"}
    assert tokens["accent"] == "#fb7185"


@pytest.mark.parametrize("key", ["windows95", "ascii"])
@pytest.mark.parametrize("opens", ["dark", "light"])
def test_the_other_scheme_of_a_whole_theme_keeps_its_colours(key: str, opens: str) -> None:
    """Whichever scheme the owner opens Windows 95 or ASCII in, the other is drawn as before."""
    catalog = builtin_webapp_themes_config("#abcdef")
    found = catalog.theme_by_key(key)
    assert found is not None
    theme = found.model_copy(update={"active_variant": opens})
    payload = public_theme_payload(theme, "#abcdef")
    for scheme in ("dark", "light"):
        own = _tokens(resolve_webapp_theme_tokens(theme, scheme))
        cabinet = {**cast(Any, payload["tokens"]), **cast(Any, payload["variants"])[scheme]}
        assert {k: cabinet.get(k) for k in own} == own, scheme
        frame = webapp_theme_in_color_scheme(theme, scheme)
        assert _tokens(resolve_webapp_theme_tokens(frame)) == own


@pytest.mark.parametrize("base", ["dark", "windows95", "ascii"])
@pytest.mark.parametrize("scheme", ["dark", "light"])
@pytest.mark.parametrize(
    ("tokens", "style"),
    [
        ({"accent": "#1b2a6b"}, {"shape": {"radius": 4}}),
        # Nothing but colours: the text over the accent of one scheme is not the other's.
        ({"accent_contrast": "#0a0a0a"}, {}),
    ],
)
def test_the_scheme_a_theme_opens_in_changes_no_colour(
    base: Any, scheme: Any, tokens: Any, style: Any
) -> None:
    """«Open in …» of the library's menu over a theme with a colour for one scheme."""
    builder = ThemeBuilder.model_validate(
        {"based_on": base, "style": {**style, "variants": {scheme: {"tokens": tokens}}}}
    )
    compiled = compiled_theme("mine", builder, default_webapp_theme_descriptors())
    drawn = []
    for opens in ("dark", "light"):
        theme = WebappTheme.model_validate({**compiled, "active_variant": opens})
        payload = public_theme_payload(theme, "#ffe45c")
        cabinet = {
            name: {**cast(Any, payload["tokens"]), **cast(Any, payload["variants"])[name]}
            for name in ("dark", "light")
        }
        drawn.append({n: {k: v for k, v in c.items() if v} for n, c in cabinet.items()})
        for name, tokens in drawn[-1].items():
            frame = _tokens(resolve_webapp_theme_tokens(webapp_theme_in_color_scheme(theme, name)))
            # The shop's main colour is put into the first frame later (_initial_theme_head_markup).
            assert {"accent": tokens.get("accent"), **frame} == {"accent": None, **tokens}, (
                opens,
                name,
            )
    assert drawn[0] == drawn[1]


def test_the_first_frame_gives_a_scheme_without_an_accent_the_colour_of_the_shop() -> None:
    """As the cabinet does (themeEntryToInlineStyle); a sheet with its own accent keeps it."""
    theme = {"key": "mine", "use_primary_accent": False, "tokens": {"bg": "#101010"}}
    for look, given in (({}, True), ({"looks": {"surface": "win95"}}, False)):
        markup = _initial_theme_head_markup(
            cast(Any, {}), WebappTheme.model_validate({**theme, **look}), "#ffe45c"
        )
        assert ("--accent:#ffe45c" in markup) is given


def _tokens(tokens: ThemeTokens) -> dict[str, Any]:
    dumped: dict[str, Any] = tokens.model_dump(mode="json", exclude_none=True)
    return dumped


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
