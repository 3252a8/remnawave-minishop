"""The background's picture of the media library is in the first frame of the Mini App.

The shell draws the background on its ::before (styles/theme-background.css) from the
variables ``--bg-media-dark|light|phone``; the first frame sets them in the same inline
style as the theme's tokens, so the picture is there before the app starts.
"""

from __future__ import annotations

from types import SimpleNamespace

from bot.app.web.webapp.assets_theme import (
    _app_deeplink_theme_head_markup,
    _initial_theme_head_markup,
    background_media_declarations,
)
from config.webapp_themes_models import WebappTheme, WebappThemesConfig

PICTURE = "/api/checkout-layouts/assets/" + "b" * 64 + ".jpg"


def _theme(**fields: object) -> WebappTheme:
    return WebappTheme.model_validate({"key": "glow", "names": {"en": "Glow"}, **fields})


def test_the_first_frame_sets_the_pictures_of_the_background() -> None:
    theme = _theme(
        looks={"background": "media"},
        background_media={"dark": PICTURE, "phone": PICTURE, "light": "javascript:alert(1)"},
    )
    assert background_media_declarations(theme) == [
        f'--bg-media-dark:url("{PICTURE}")',
        f'--bg-media-phone:url("{PICTURE}")',
    ]
    request = SimpleNamespace(get=lambda key, default="": "nonce")
    catalog = WebappThemesConfig(default_theme="glow", themes=[theme])
    for markup in (
        _initial_theme_head_markup(request, theme, "#abcdef"),
        _app_deeplink_theme_head_markup(request, theme, catalog, "#abcdef"),
    ):
        assert f'--bg-media-dark:url("{PICTURE}")' in markup


def test_a_theme_without_pictures_sets_none() -> None:
    assert background_media_declarations(_theme()) == []
    assert background_media_declarations(_theme(background_media={"dark": "x.png"})) == []


def test_the_first_frame_draws_an_effect_of_always_or_of_today() -> None:
    from datetime import UTC, datetime

    from bot.app.web.webapp.assets_looks import (
        initial_effect_attributes,
        initial_looks_head_markup,
        theme_look_style_sheets,
    )

    winter = datetime(2026, 12, 31, 23, 0, tzinfo=UTC)
    summer = datetime(2026, 7, 1, tzinfo=UTC)
    dated = _theme(
        effects=[
            {"id": "fall", "when": "event:bonus-wheel.holiday", "shape": "event"},
            {"id": "fall", "when": "dates", "from": "12-20", "to": "01-10", "shape": "star"},
        ]
    )
    assert initial_effect_attributes(dated, winter) == {
        "data-effect-fall": "star",
        "data-effect-fall-amount": "few",
        "data-effect-fall-layer": "behind",
    }
    # Out of its days, or waiting for a plugin's event, the first frame draws nothing.
    assert initial_effect_attributes(dated, summer) == {}
    always = _theme(effects=[{"id": "fall", "when": "always", "amount": "many"}])
    assert initial_effect_attributes(always)["data-effect-fall"] == "snow"
    assert "effect-fall" in theme_look_style_sheets(always)
    assert 'data-initial-look-css="effect-fall"' in initial_looks_head_markup(always)
    assert theme_look_style_sheets(_theme()) == []


def test_the_first_frame_links_the_sheet_a_hero_draws_with() -> None:
    from bot.app.web.webapp.assets_looks import theme_look_style_sheets

    def hero(view: str) -> WebappTheme:
        return _theme(layout={"home": {"hero": {"view": view}}})

    assert theme_look_style_sheets(hero("glass")) == ["home-stage"]
    assert theme_look_style_sheets(hero("picture")) == ["home-poster"]
    # An own picture's rules are in the poster's sheet; a theme without a hero needs none.
    assert theme_look_style_sheets(hero("own")) == ["home-poster"]
    assert theme_look_style_sheets(_theme()) == []


def test_a_light_moves_by_an_attribute_and_a_pace() -> None:
    from pydantic import ValidationError

    from config.theme_packages.builder_background import BuilderBackground, background_fields

    fields = background_fields(
        BuilderBackground.model_validate(
            {"kind": "scene", "params": {"motion": "spin", "speed": 2}}
        )
    )
    assert fields["looks"] == {"background": "scene", "bg_motion": "spin"}
    assert fields["tokens"] == {"--bg-speed": "2"}
    # The shapes take the same two settings.
    shapes = background_fields(
        BuilderBackground.model_validate(
            {"kind": "shapes", "params": {"motion": "drift", "speed": 4}}
        )
    )
    assert shapes["looks"] == {"background": "shapes", "bg_motion": "drift"}
    assert shapes["tokens"] == {"--bg-speed": "4"}
    for wrong in ({"motion": "wave"}, {"speed": 0}, {"speed": 6}):
        try:
            BuilderBackground.model_validate({"kind": "light", "params": wrong})
        except ValidationError:
            continue
        raise AssertionError(wrong)


def test_a_light_is_drawn_by_a_drawing_of_its_kind() -> None:
    from pydantic import ValidationError

    from config.theme_packages.builder_background import (
        BACKGROUND_DESIGNS,
        BuilderBackground,
        background_fields,
    )

    for kind, designs in BACKGROUND_DESIGNS.items():
        assert designs[0] == ("spheres" if kind == "shapes" else "soft")
        for design in designs:
            fields = background_fields(
                BuilderBackground.model_validate({"kind": kind, "params": {"design": design}})
            )
            assert fields["looks"] == {"background": kind, "bg_design": design}
    # A drawing another kind has, or none of a pattern.
    wrong = (("scene", "rays"), ("tariff", "rays"), ("shapes", "duo"), ("grid", "soft"))
    for kind, design in wrong:
        try:
            BuilderBackground.model_validate({"kind": kind, "params": {"design": design}})
        except ValidationError:
            continue
        raise AssertionError((kind, design))


def test_the_shapes_take_two_colours_and_leave_the_grain_out() -> None:
    from pydantic import ValidationError

    from config.theme_packages.builder_background import BuilderBackground, background_fields

    params = {"design": "ribbons", "color_from": "#ff5a1f", "color_to": "#d3122f", "grain": False}
    fields = background_fields(
        BuilderBackground.model_validate({"kind": "shapes", "params": params})
    )
    assert fields["looks"] == {
        "background": "shapes",
        "bg_design": "ribbons",
        "bg_grain": "none",
    }
    assert fields["tokens"] == {"--bg-from": "#ff5a1f", "--bg-to": "#d3122f"}
    assert background_fields(
        BuilderBackground.model_validate({"kind": "shapes", "params": {"grain": True}})
    )["looks"] == {"background": "shapes"}
    try:
        BuilderBackground.model_validate({"kind": "shapes", "params": {"color_to": "red"}})
    except ValidationError:
        return
    raise AssertionError("a colour that is not #rrggbb")


def test_glass_brings_the_shapes_and_never_changes_a_chosen_background() -> None:
    from config.theme_packages.builder import ThemeBuilder, compiled_fields

    def looks(material: str, background: dict[str, object]) -> object:
        style = {"material": {"kind": material}, "background": background}
        return compiled_fields(ThemeBuilder.model_validate({"style": style}))["looks"].get(
            "background"
        )

    assert [looks(kind, {}) for kind in ("glass", "crystal")] == ["shapes", "shapes"]
    assert [looks(kind, {}) for kind in ("solid", "tint", "outline")] == [None, None, None]
    assert [looks("glass", {"kind": kind}) for kind in ("plain", "dots")] == ["plain", "dots"]


def test_a_picture_lies_in_tiles_and_a_pixel_drawing_stays_sharp() -> None:
    from pydantic import ValidationError

    from config.theme_packages.builder_background import BuilderBackground, background_fields
    from config.theme_packages.builder_hero import BuilderHero, hero_layout

    params = {"fit": "tile", "tile": 48, "pixelated": True}
    fields = background_fields(
        BuilderBackground.model_validate({"kind": "media", "params": params})
    )
    assert fields["looks"] == {"background": "media", "bg_fit": "tile", "bg_pixels": "crisp"}
    assert fields["tokens"] == {"--bg-tile": "48px"}
    for tile in (7, 513):
        try:
            BuilderBackground.model_validate({"kind": "media", "params": {"tile": tile}})
        except ValidationError:
            continue
        raise AssertionError(tile)
    # The hero: only its own pictures are scaled so.
    assert hero_layout(BuilderHero(view="own", pixelated=True)) == {
        "view": "own",
        "pixelated": True,
    }
    assert hero_layout(BuilderHero(view="glass", pixelated=True)) == {"view": "glass"}


def test_the_corners_and_the_keys_are_attributes_of_the_shell() -> None:
    from config.theme_packages.builder import ThemeBuilder, compiled_fields

    style = {"shape": {"border": {"style": "corners"}}, "buttons": {"fill": "raised"}}
    looks = compiled_fields(ThemeBuilder.model_validate({"style": style}))["looks"]
    assert looks == {"border_style": "corners", "button_fill": "raised"}
