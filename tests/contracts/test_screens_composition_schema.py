"""«Devices», «Bonuses», «Settings» and «Support» in builder.json and in the theme entry.

``config/webapp_theme_screens.py`` (the registries and the lenient entry) and
``config/theme_packages/builder_screen_layouts.py`` (strict) mirror
``frontend/src/lib/theme/screensComposition.ts`` and ``screensBuilder.ts``: the same
blocks, variants and blocks that always stay, compiled the same way
(``screensBuilder.test.ts`` holds the TypeScript half of the example).
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from pydantic import ValidationError

from config.theme_packages.builder import ThemeBuilder, compiled_fields
from config.webapp_theme_screens import SCREEN_REGISTRIES
from config.webapp_themes_models import ThemeLayout
from tests.support.ts_literals import TsLiterals

THEME = Path(__file__).resolve().parents[2] / "frontend" / "src" / "lib" / "theme"
SCREENS = TsLiterals(THEME / "screensComposition.ts")
REGISTRY_NAMES = {
    "devices": "DEVICES_REGISTRY",
    "bonuses": "BONUSES_REGISTRY",
    "settings": "SETTINGS_REGISTRY",
    "support": "SUPPORT_REGISTRY",
}
CONSTANTS = {"CODES_VIEWS": ("card", "line", "ticket")}


def _registry_source(screen: str) -> str:
    source = SCREENS.source
    start = source.index(f"export const {REGISTRY_NAMES[screen]}")
    return source[start : source.index("\n};", start)]


def _names(text: str) -> set[str]:
    return set(re.findall(r'"(\w+)"', text))


def test_the_typescript_side_names_the_same_registries() -> None:
    for screen, registry in SCREEN_REGISTRIES.items():
        blocks_name = {
            "devices": "DEVICES_BLOCKS",
            "bonuses": "BONUSES_BLOCKS",
            "settings": "SETTINGS_GROUPS",
            "support": "SUPPORT_BLOCKS",
        }[screen]
        assert SCREENS.array(blocks_name) == registry.blocks, screen
        source = _registry_source(screen)
        for block, variants in registry.variants.items():
            match = re.search(rf"[{{\s]{block}: (\[[^\]]*\]|\w+)[,\s}}]", source)
            assert match is not None, (screen, block)
            listed = match.group(1)
            values = CONSTANTS.get(listed) or tuple(re.findall(r'"(\w+)"', listed))
            assert values == variants, (screen, block)
        pinned = re.search(r"pinned: ([^\n]*),", source)
        assert pinned is not None
        pinned_names = (
            set(registry.blocks) if pinned.group(1) == blocks_name else _names(pinned.group(1))
        )
        assert pinned_names == registry.pinned, screen
        off = re.search(r"offByDefault: (\[[^\]]*\])", source)
        assert off is not None
        assert _names(off.group(1)) == registry.off_by_default, screen


def _builder(cabinet: dict[str, object]) -> ThemeBuilder:
    return ThemeBuilder.model_validate({"screens": {"cabinet": cabinet}})


def test_the_screens_compile_into_the_entry() -> None:
    # frontend: screensBuilder.test.ts compiles the same settings.
    builder = _builder(
        {
            "devices": {
                "blocks": [
                    {"type": "summary", "variant": "number", "width": 2},
                    {"type": "list", "variant": "shelf", "width": 4},
                    {"type": "topup", "hidden": True},
                ],
                "desktop": {"blocks": [{"type": "list", "variant": "focus"}]},
                "align": "center",
                "spacing": {"gap": 20},
            },
            "settings": {
                "blocks": [
                    {"type": "codes", "hidden": True},
                    {"type": "profile", "variant": "pass"},
                ]
            },
            "support": {"blocks": [{"type": "chat"}, {"type": "list", "variant": "statuses"}]},
        }
    )
    assert compiled_fields(builder)["layout"] == {
        "devices": {
            "order": ["summary", "list", "topup"],
            "hidden": ["topup"],
            "width": {"summary": 2, "list": 4},
            "variant": {"summary": "number", "list": "shelf"},
            "desktop": {"order": ["list"], "hidden": [], "variant": {"list": "focus"}},
            "align": "center",
            "spacing": {"gap": 20},
        },
        "settings": {
            "order": ["codes", "profile"],
            "hidden": ["codes"],
            "variant": {"profile": "pass"},
        },
        "support": {"order": ["chat", "list"], "hidden": [], "variant": {"list": "statuses"}},
    }


@pytest.mark.parametrize(
    "cabinet",
    [
        {"devices": {"blocks": [{"type": "list", "hidden": True}]}},
        {"bonuses": {"blocks": [{"type": "codes", "variant": "road"}]}},
        {"bonuses": {"blocks": [{"type": "gifts", "hidden": True}]}},
        {"settings": {"blocks": [{"type": "general", "hidden": True}]}},
        {"settings": {"blocks": [{"type": "look", "hidden": True}]}},
        {"settings": {"blocks": [{"type": "account", "variant": "tiles"}]}},
        {"settings": {"captions": True}},
        {"support": {"blocks": [{"type": "chat"}, {"type": "chat"}]}},
        {"support": {"blocks": [{"type": "chat", "width": 5}]}},
        {"support": {"align": "left"}},
    ],
)
def test_the_builder_refuses_what_a_screen_does_not_offer(cabinet: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        _builder(cabinet)


def test_the_views_of_the_bonuses_and_one_this_version_does_not_know() -> None:
    chosen = {"gifts": "box", "codes": "ticket", "referrals": "offer"}
    blocks = [{"type": type_, "variant": variant} for type_, variant in chosen.items()]
    layout = compiled_fields(_builder({"bonuses": {"blocks": blocks}}))["layout"]["bonuses"]
    assert layout["variant"] == chosen
    # A theme's file of another version: the block stays, in the core's own view.
    unknown = {"order": ["gifts"], "variant": {"gifts": "postcards", "referrals": "road"}}
    entry = ThemeLayout.model_validate({"bonuses": unknown})
    assert entry.bonuses is not None
    assert entry.bonuses.variant == {"referrals": "road"}


def test_the_help_of_support_is_on_until_a_theme_hides_it() -> None:
    support = SCREEN_REGISTRIES["support"]
    assert support.off_by_default == {"chat"}
    assert "help" not in support.pinned
    builder = _builder({"support": {"blocks": [{"type": "help", "hidden": True}]}})
    assert compiled_fields(builder)["layout"]["support"]["hidden"] == ["help"]
    layout = ThemeLayout.lenient({"support": {"order": ["list"], "hidden": ["help", "list"]}})
    assert layout is not None and layout.support is not None
    assert layout.support.hidden == ["help"]


def test_the_entry_reads_the_screens_leniently() -> None:
    layout = ThemeLayout.lenient(
        {
            "devices": {
                "order": ["list", "nope", "list"],
                "hidden": ["list", "summary"],
                "width": {"list": 3, "summary": 5},
                # A view another version has is the core's own here.
                "variant": {"list": "shelf", "summary": "segments"},
                "desktop": "two",
                "align": "middle",
                "spacing": {"gap": 99, "pad": 10},
            },
            "support": {"order": ["help"], "variant": {"list": "statuses"}},
            "settings": {
                "captions": True,
                "hidden": ["look", "codes"],
                "variant": {"account": "tiles", "look": "scenes", "profile": "big"},
            },
        }
    )
    assert layout is not None and layout.devices is not None
    assert layout.devices.order == ["list"]
    # The list of devices always stays.
    assert layout.devices.hidden == ["summary"]
    assert layout.devices.width == {"list": 3}
    assert layout.devices.variant == {"list": "shelf"}
    assert layout.devices.desktop is None
    assert layout.devices.align is None
    assert layout.devices.spacing is not None
    assert layout.devices.spacing.model_dump(exclude_none=True) == {"pad": 10}
    assert layout.support is not None and layout.support.variant == {"list": "statuses"}
    # The language and the mode always stay.
    assert layout.settings is not None and layout.settings.hidden == ["codes"]
    assert layout.settings.variant == {"look": "scenes"}
