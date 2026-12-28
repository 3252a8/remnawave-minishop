"""The composition of the home screen in builder.json and in the theme entry, on both sides.

``config/theme_packages/builder_composition.py`` and ``builder_home.py`` (strict) and
``config/webapp_theme_composition.py`` (the entry, lenient) mirror
``frontend/src/lib/theme/composition.ts`` and ``homeComposition.ts``: the same blocks,
variants, widths, buttons and bounds, compiled the same way (``homeComposition.test.ts``
holds the TypeScript half of the example).
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import get_args

import pytest
from pydantic import ValidationError

from config.theme_packages.builder import ThemeBuilder, compiled_fields
from config.theme_packages.builder_composition import BlockWidth, ButtonsLayout, ScreenAlign
from config.theme_packages.builder_home import HOME_BLOCK_VARIANTS, BuilderHomeBlock
from config.webapp_theme_composition import (
    BLOCK_WIDTHS,
    HOME_BUTTONS,
    HOME_BUTTONS_LAYOUTS,
    HOME_CORE_BUTTONS,
    HOME_LAYOUT_VARIANTS,
    HOME_SPACING_BOUNDS,
    PICTURE_BOUNDS,
    PICTURE_SIDES,
    HomeButton,
    PictureSide,
)
from config.webapp_themes_models import HomeLayout, HomeSubscriptionView, WebappTheme
from tests.support.ts_literals import TsLiterals

THEME = Path(__file__).resolve().parents[2] / "frontend" / "src" / "lib" / "theme"
COMPOSITION = TsLiterals(THEME / "composition.ts")
HOME = TsLiterals(THEME / "homeComposition.ts")
BLOCK_PICTURE = TsLiterals(THEME / "blockPicture.ts")
PICTURE = "/api/checkout-layouts/assets/" + "a" * 64 + ".webp"


def test_the_picture_of_a_block_has_the_same_sides_and_bounds() -> None:
    assert BLOCK_PICTURE.array("PICTURE_SIDES") == PICTURE_SIDES == get_args(PictureSide)
    for name, (low, high) in PICTURE_BOUNDS.items():
        assert f"PICTURE_{name.upper()} = {{ min: {low}, max: {high}," in BLOCK_PICTURE.source


def test_the_typescript_side_names_the_same_values() -> None:
    assert get_args(BlockWidth) == BLOCK_WIDTHS
    widths = ", ".join(map(str, BLOCK_WIDTHS))
    assert f"BLOCK_WIDTHS = [{widths}] as const;" in COMPOSITION.source
    assert COMPOSITION.array("SCREEN_ALIGNS") == get_args(ScreenAlign)
    layouts = COMPOSITION.array("BUTTONS_LAYOUTS")
    assert layouts == HOME_BUTTONS_LAYOUTS == get_args(ButtonsLayout)
    assert HOME.array("HOME_BUTTONS") == HOME_BUTTONS == get_args(HomeButton)
    # The editor offers the eight views of the subscription, then the older compact one.
    assert set(HOME.array("HOME_SUBSCRIPTION_VARIANTS")) == set(get_args(HomeSubscriptionView))
    source = HOME.source
    for block, variants in HOME_LAYOUT_VARIANTS.items():
        listed = ", ".join(f'"{variant}"' for variant in variants)
        assert f"{block}: [{listed}]" in source, block
    layout_variants = ", ".join(f'"{block}"' for block in HOME_LAYOUT_VARIANTS)
    assert f"layoutVariants: [{layout_variants}]" in source
    core = re.search(r"coreButtons: \[([^\]]*)\]", source)
    assert core is not None
    assert set(re.findall(r'"(\w+)"', core.group(1))) == HOME_CORE_BUTTONS
    for name, (low, high) in HOME_SPACING_BOUNDS.items():
        assert re.search(rf"{name}: \{{ min: {low}, max: {high}, step: \d+, core: \d+ \}}", source)
    params = re.search(r"type HomeHeroParams = \{([^}]*)\}", source)
    assert params is not None
    assert set(re.findall(r"(\w+)\?:", params.group(1))) == {
        "size",
        "picture",
        "frames",
        "pixelated",
    }


def _builder(home: dict[str, object]) -> ThemeBuilder:
    return ThemeBuilder.model_validate({"screens": {"cabinet": {"home": home}}})


def test_the_composition_compiles_into_the_entry() -> None:
    # frontend: homeComposition.test.ts compiles the same settings.
    builder = _builder(
        {
            "blocks": [
                {"type": "logo", "variant": "left"},
                {"type": "subscription", "variant": "ticket", "width": 4},
                {"type": "devices", "variant": "slots", "width": 2},
                {"type": "hero", "variant": "own", "params": {"size": "s", "picture": PICTURE}},
                {"type": "offers", "hidden": True},
                {"type": "actions"},
            ],
            "buttons": {
                "layout": "pair",
                "items": [{"type": "pay"}, {"type": "install"}, {"type": "support"}],
            },
            "align": "center",
            "spacing": {"gap": 16, "pad": 12, "top": 40},
            "desktop": {"blocks": [{"type": "traffic", "variant": "ring", "width": 3}]},
        }
    )
    fields = compiled_fields(builder)
    assert fields["looks"]["home_view"] == "ticket"
    home = fields["layout"]["home"]
    assert home["order"] == ["logo", "subscription", "devices", "hero", "offers", "actions"]
    assert home["hidden"] == ["offers"]
    assert home["width"] == {"subscription": 4, "devices": 2}
    assert home["variant"] == {"logo": "left", "devices": "slots"}
    assert home["hero"] == {"view": "own", "size": "s", "picture": PICTURE}
    assert home["buttons"] == {
        "layout": "pair",
        "order": ["pay", "install", "support"],
        "hidden": [],
    }
    assert home["align"] == "center"
    assert home["spacing"] == {"gap": 16, "pad": 12, "top": 40}
    assert home["desktop"]["width"] == {"traffic": 3}
    assert home["desktop"]["variant"] == {"traffic": "ring"}
    entry = WebappTheme.model_validate({"key": "mine", "names": {"ru": "Mine"}, **fields})
    assert entry.layout is not None and entry.layout.home is not None
    read = entry.layout.home
    assert (read.width, read.variant, read.align) == (home["width"], home["variant"], "center")
    assert read.buttons is not None and read.buttons.model_dump() == home["buttons"]
    assert read.spacing is not None
    assert read.spacing.model_dump(exclude_none=True) == home["spacing"]
    assert read.desktop is not None
    assert (read.desktop.width, read.desktop.variant) == ({"traffic": 3}, {"traffic": "ring"})


def test_the_view_of_the_subscription_may_stand_without_the_blocks() -> None:
    # The shop's «Compact home» moves into a theme so (settings_move.py): nothing is laid out.
    fields = compiled_fields(_builder({"subscription": {"view": "compact"}}))
    assert fields["looks"]["home_view"] == "compact"
    assert "layout" not in fields
    # A block of the list says it better and wins.
    newer = _builder(
        {
            "subscription": {"view": "plate"},
            "blocks": [
                {"type": "logo", "hidden": True},
                {"type": "subscription", "variant": "ring"},
            ],
        }
    )
    fields = compiled_fields(newer)
    assert fields["looks"]["home_view"] == "ring"
    assert fields["layout"]["home"]["logo_hidden"] is True


@pytest.mark.parametrize(
    "block",
    [
        {"type": "traffic", "variant": "ticket"},
        {"type": "banners", "variant": "card"},
        {"type": "subscription", "width": 5},
        {"type": "actions", "hidden": True},
        {"type": "logo", "params": {"size": "s"}},
        {"type": "hero", "variant": "own", "params": {"picture": "https://example.com/a.png"}},
    ],
)
def test_a_block_out_of_the_registry_is_refused(block: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        BuilderHomeBlock.model_validate(block)


def test_the_buttons_and_the_spacing_are_bounded() -> None:
    homes: tuple[dict[str, object], ...] = (
        {"buttons": {"layout": "grid"}},
        {"buttons": {"items": [{"type": "pay"}, {"type": "pay"}]}},
        {"buttons": {"items": [{"type": "rocket"}]}},
        {"align": "left"},
        {"spacing": {"gap": 41}},
        {"spacing": {"top": -8}},
    )
    for home in homes:
        with pytest.raises(ValidationError):
            _builder(home)


def test_the_entry_is_read_leniently() -> None:
    layout = HomeLayout.model_validate(
        {
            "order": ["subscription", "devices"],
            "width": {"subscription": 3, "devices": 6, "rocket": 2, "traffic": 5},
            "variant": {"traffic": "num", "logo": "huge", "subscription": "card"},
            "buttons": {"layout": "tiles", "order": ["support", "rocket"], "hidden": ["pay"]},
            "align": "middle",
            "spacing": {"gap": 12, "pad": 99, "top": True},
        }
    )
    assert layout.width == {"subscription": 3}
    assert layout.variant == {"traffic": "num"}
    assert layout.buttons is not None
    assert layout.buttons.model_dump() == {
        "layout": "tiles",
        "order": ["support"],
        "hidden": ["pay"],
    }
    assert layout.align is None
    assert layout.spacing is not None and layout.spacing.model_dump(exclude_none=True) == {
        "gap": 12
    }


def test_the_sections_as_tiles_are_hidden_as_any_block() -> None:
    # Where the cabinet has no menu the Mini App draws them all the same (homeLayout.ts).
    home: dict[str, object] = {
        "blocks": [{"type": "logo"}, {"type": "sections", "hidden": True, "width": 3}]
    }
    layout = compiled_fields(_builder(home))["layout"]["home"]
    assert layout["hidden"] == ["sections"]
    assert HomeLayout.model_validate(layout).hidden == ["sections"]
    assert HomeLayout.model_validate({"hidden": ["actions", "sections"]}).hidden == ["sections"]


def test_every_variant_of_a_block_is_known() -> None:
    assert set(HOME_BLOCK_VARIANTS) == {
        "logo",
        "traffic",
        "premium_traffic",
        "devices",
        "balance",
        "subscription",
        "hero",
    }
