"""Built-in pictures in a theme: the background and the hero name them, a ZIP needs no copy."""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from pydantic import ValidationError

from bot.app.web.webapp.assets_theme import background_media_declarations
from config.theme_packages.builder import ThemeBuilder, compiled_fields
from config.theme_packages.builder_art import THEME_BUILTIN_PICTURES
from config.theme_packages.models import ExportRequest, InstallRequest, ThemeSource
from config.theme_packages.operations import (
    create_import,
    export_themes,
    inspect_import,
    install_import,
)
from config.theme_packages.registry import managed_themes, read_registry
from config.theme_packages.theme_files import referenced_files
from config.webapp_theme_appearance import ThemeBackgroundMedia
from tests.unit.test_theme_files import _theme

UPLOADED = f"/api/checkout-layouts/assets/{'a' * 64}.webp"
SETTINGS = {
    "style": {
        "background": {"kind": "media", "media": {"dark": "builtin:wave", "phone": UPLOADED}}
    },
    "screens": {
        "cabinet": {
            "home": {
                "blocks": [
                    {"type": "hero", "variant": "own", "params": {"picture": "builtin:crystal"}}
                ]
            }
        }
    },
}


def test_a_background_takes_a_picture_or_a_figure_of_the_set_but_no_screen_object() -> None:
    for name in ("builtin:wave", "builtin:crystal"):
        builder = ThemeBuilder.model_validate(
            {"style": {"background": {"kind": "media", "media": {"light": name}}}}
        )
        assert builder.style.background.media.light == name
    for wrong in ("builtin:ring", "builtin:nothing"):
        with pytest.raises(ValidationError):
            ThemeBuilder.model_validate(
                {"style": {"background": {"kind": "media", "media": {"dark": wrong}}}}
            )


def test_a_theme_with_built_in_pictures_travels_in_a_zip_without_copies(tmp_path: Path) -> None:
    shop = tmp_path / "shop"
    key = _theme(shop, SETTINGS)
    assert [item.sha256 for item in referenced_files(ThemeBuilder.model_validate(SETTINGS))] == [
        "a" * 64
    ]
    archive = export_themes(shop, ExportRequest(keys=[key]), {})

    other = tmp_path / "other"
    record = inspect_import(other, create_import(other, 7, ThemeSource(label="glow.zip")), archive)
    install_import(
        other,
        record.id,
        7,
        InstallRequest.model_validate(
            {
                "choices": [{"key": key, "action": "install"}],
                "expected_generation": read_registry(other).generation,
                "idempotency_key": "glow-builtin-000001",
            }
        ),
    )
    (theme,) = managed_themes(other)
    assert theme.background_media is not None
    assert theme.background_media.dark == "builtin:wave"
    assert theme.background_media.phone == UPLOADED
    assert theme.layout is not None and theme.layout.home is not None
    hero = theme.layout.home.hero
    assert hero is not None and hero.picture == "builtin:crystal"


def test_the_first_frame_leaves_a_built_in_picture_to_the_mini_app() -> None:
    media = ThemeBackgroundMedia.lenient({"dark": "builtin:wave", "light": UPLOADED})

    class Theme:
        background_media = media

    assert background_media_declarations(Theme()) == [f'--bg-media-light:url("{UPLOADED}")']
    assert ThemeBackgroundMedia.lenient({"dark": "builtin:ring"}) is None


def test_the_figures_of_the_shapes_are_names_and_an_unknown_one_is_no_figure() -> None:
    def fields(figures: list[str]) -> dict[str, object]:
        background = {
            "kind": "shapes",
            "params": {"design": "figures", "tint": "own", "scale": 120},
            "media": {"figures": figures},
        }
        compiled: dict[str, object] = compiled_fields(
            ThemeBuilder.model_validate({"style": {"background": background}})
        )
        return compiled

    # An object of the screens too; the order is the depth.
    named = fields(["builtin:ring", "builtin:nothing", UPLOADED, "builtin:cube"][:3])
    assert named["background_media"] == {"figures": ["builtin:ring"]}
    assert named["looks"] == {"background": "shapes", "bg_design": "figures", "bg_tint": "own"}
    assert named["tokens"] == {"--bg-scale": "120"}
    assert "background_media" not in fields(["builtin:nothing"])
    with pytest.raises(ValidationError):
        fields(["builtin:cube"] * 4)

    # The theme entry is read as leniently, the first frame leaves the files to the Mini App.
    media = ThemeBackgroundMedia.lenient({"figures": ["builtin:cube", 1, "builtin:nothing"]})
    assert media is not None and media.figures == ["builtin:cube"]
    assert ThemeBackgroundMedia.lenient({"figures": ["builtin:wave"]}) is None

    class Theme:
        background_media = media

    assert background_media_declarations(Theme()) == []


def test_the_documentation_lists_the_names_a_theme_may_use() -> None:
    page = (Path(__file__).parents[2] / "docs/features/theme-contract.md").read_text("utf-8")
    section = page.split("#### Встроенные рисунки", 1)[1].split("Шаблоны покупки", 1)[0]
    named = set(re.findall(r"`([a-z0-9]+)`", section))
    assert named == THEME_BUILTIN_PICTURES
