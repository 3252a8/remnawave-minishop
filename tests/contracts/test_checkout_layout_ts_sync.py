"""Guard that the Python checkout layout schema mirrors `frontend/src/lib/checkout/layout.ts`.

The Mini App, the admin editor and the server must agree on which blocks each
screen can show and which are its own, every block's views and where they work,
and the window, backdrop and haptics choices; the TypeScript constants are the
contract the windows are written against.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import get_args

from bot.app.web.webapp.assets_static import CHECKOUT_SCREEN_FILENAMES
from bot.services.checkout_layout_schema import (
    CHECKOUT_BLOCK_VIEWS,
    CHECKOUT_SCENARIO_BLOCKS,
    CHECKOUT_SCREEN_ONLY_VIEWS,
    CHECKOUT_SCREEN_OWN_BLOCKS,
    REQUIRED_CHECKOUT_BLOCKS,
    SCENARIO_REQUIRED_BLOCKS,
    CheckoutBackdrop,
    CheckoutBlockType,
    CheckoutCorners,
    CheckoutCurrentTariff,
    CheckoutDesktopWindow,
    CheckoutEdges,
    CheckoutHaptics,
    CheckoutLead,
    CheckoutPalette,
    CheckoutScenario,
    CheckoutTiles,
    CheckoutTitleFont,
    CheckoutWindow,
    TariffCardFact,
)
from config.checkout_art import (
    CHECKOUT_FIGURES,
    CHECKOUT_OBJECTS,
    CHECKOUT_PICTURES,
)
from tests.support.ts_literals import TsLiterals

_LAYOUT_TS = Path(__file__).resolve().parents[2] / "frontend/src/lib/checkout/layout.ts"
_PICTURES_DIR = _LAYOUT_TS.parents[3] / "public/checkout-art"
_ART_DIR = _LAYOUT_TS.parents[1] / "appearance/art"
_TS = TsLiterals(_LAYOUT_TS)
# The names a theme may use too stand apart: the start of the Mini App reads only them.
_ART_NAMES = TsLiterals(_LAYOUT_TS.with_name("artNames.ts"))
_object, _nested, _array = _TS.object, _TS.nested, _TS.array


def test_scenario_blocks_match_the_frontend() -> None:
    frontend = _object("CHECKOUT_SCENARIO_BLOCKS")
    assert set(frontend) == set(get_args(CheckoutScenario))
    assert frontend == CHECKOUT_SCENARIO_BLOCKS


def test_required_blocks_match_the_frontend_and_every_screen_can_show_its_own() -> None:
    assert _array("REQUIRED_CHECKOUT_BLOCKS") == REQUIRED_CHECKOUT_BLOCKS
    assert set(SCENARIO_REQUIRED_BLOCKS) == set(CHECKOUT_SCENARIO_BLOCKS)
    for scenario, required in SCENARIO_REQUIRED_BLOCKS.items():
        assert set(required) <= set(CHECKOUT_SCENARIO_BLOCKS[scenario]), scenario


def test_blocks_of_one_screen_match_the_frontend() -> None:
    own = {name: blocks._asdict() for name, blocks in CHECKOUT_SCREEN_OWN_BLOCKS.items()}
    assert _nested("CHECKOUT_SCREEN_OWN_BLOCKS") == own
    for scenario, entry in CHECKOUT_SCREEN_OWN_BLOCKS.items():
        assert entry.blocks[-1] in SCENARIO_REQUIRED_BLOCKS[scenario]
        others = {name for name in CHECKOUT_SCENARIO_BLOCKS if name != scenario}
        for block in entry.blocks:
            assert not any(block in CHECKOUT_SCENARIO_BLOCKS[name] for name in others), block


def test_block_views_and_haptics_match_the_frontend() -> None:
    assert _object("CHECKOUT_BLOCK_VIEWS") == CHECKOUT_BLOCK_VIEWS
    assert set(CHECKOUT_BLOCK_VIEWS) == set(get_args(CheckoutBlockType))
    assert _array("CHECKOUT_HAPTICS") == get_args(CheckoutHaptics)


def test_screen_only_views_match_the_frontend() -> None:
    assert _nested("CHECKOUT_SCREEN_ONLY_VIEWS") == CHECKOUT_SCREEN_ONLY_VIEWS
    for block, views in CHECKOUT_SCREEN_ONLY_VIEWS.items():
        # The default view is what every other screen falls back to.
        assert set(views) <= set(CHECKOUT_BLOCK_VIEWS[block][1:]), block


def test_windows_and_backdrops_match_the_frontend() -> None:
    assert _array("CHECKOUT_WINDOWS") == get_args(CheckoutWindow)
    assert _array("CHECKOUT_DESKTOP_WINDOWS") == get_args(CheckoutDesktopWindow)
    assert _array("CHECKOUT_BACKDROPS") == get_args(CheckoutBackdrop)
    assert _array("CHECKOUT_CURRENT_TARIFFS") == get_args(CheckoutCurrentTariff)


def test_surfaces_fonts_and_pictures_match_the_frontend() -> None:
    assert _array("CHECKOUT_CORNERS") == get_args(CheckoutCorners)
    assert _array("CHECKOUT_EDGES") == get_args(CheckoutEdges)
    assert _array("CHECKOUT_PALETTES") == get_args(CheckoutPalette)
    assert _array("CHECKOUT_TITLE_FONTS") == get_args(CheckoutTitleFont)
    assert _array("CHECKOUT_LEADS") == get_args(CheckoutLead)
    assert _array("CHECKOUT_TILES") == get_args(CheckoutTiles)
    assert _ART_NAMES.array("CHECKOUT_PICTURES") == CHECKOUT_PICTURES
    assert _ART_NAMES.array("CHECKOUT_FIGURES") == CHECKOUT_FIGURES
    assert _ART_NAMES.array("CHECKOUT_OBJECTS") == CHECKOUT_OBJECTS


def test_every_picture_of_the_set_is_drawn_and_light() -> None:
    files = sorted(path.name for path in _PICTURES_DIR.glob("*.webp"))
    tones = [f"{name}-{tone}.webp" for name in CHECKOUT_PICTURES for tone in ("light", "dark")]
    assert files == sorted([*tones, "grain.webp"])
    sizes = {name: (_PICTURES_DIR / name).stat().st_size for name in files}
    assert max(sizes.values()) <= 25 * 1024
    assert sum(sizes.values()) <= 600 * 1024


def test_every_picture_is_drawn_for_a_whole_screen_too() -> None:
    sizes = {path.name: path.stat().st_size for path in (_PICTURES_DIR / "screen").iterdir()}
    assert set(sizes) == CHECKOUT_SCREEN_FILENAMES
    assert max(sizes.values()) <= 40 * 1024
    assert sum(sizes.values()) <= 700 * 1024
    # Browsers keep a file for a year by its version: a new drawing needs a new one.
    versions = json.loads((_ART_DIR / "pictureScreens.generated.json").read_text(encoding="utf-8"))
    assert {
        f"{name}-{tone}.webp": version
        for name, tones in versions.items()
        for tone, version in tones.items()
    } == {
        path.name: hashlib.sha256(path.read_bytes()).hexdigest()[:8]
        for path in (_PICTURES_DIR / "screen").iterdir()
    }


def test_every_glass_object_is_drawn_and_light() -> None:
    glass = _PICTURES_DIR / "glass"
    files = {path.name: path.stat().st_size for path in glass.iterdir()}
    variants = {
        "phones": ("phones-en", "phones-ru"),
        "coin": ("coin-other", "coin-rub", "coin-usd", "coin-eur"),
    }
    # The stills of other places of a clip: an empty ring, phones before they part.
    states = {"ring": ("-0", "-75", "-87", "-100"), "phones": ("-0",)}
    expected = set()
    for name in (*CHECKOUT_FIGURES, *CHECKOUT_OBJECTS):
        for base in variants.get(name, (name,)):
            expected.add(f"{base}-small.webp")
            for tone in ("light", "dark"):
                expected.add(f"{base}-{tone}.mp4")
                expected.add(f"{base}-{tone}-large.webp")
                places = ("", *states.get(name, ()))
                expected.update(f"{base}-{tone}{state}.webp" for state in places)
    assert set(files) == expected
    catalog = json.loads((_ART_DIR / "glass.generated.json").read_text("utf-8"))
    assert set(catalog) == {*CHECKOUT_FIGURES, *CHECKOUT_OBJECTS}
    # Only a place the usual still is too small for asks for a large one, and for one of them.
    large = {name: size for name, size in files.items() if name.endswith("-large.webp")}
    assert max(large.values()) <= 200 * 1024
    assert sum(large.values()) <= 9 * 1024 * 1024
    stills = sum(
        size for name, size in files.items() if name.endswith(".webp") and name not in large
    )
    clips = sum(size for name, size in files.items() if name.endswith(".mp4"))
    assert stills <= 4 * 1024 * 1024
    assert clips <= 16 * 1024 * 1024


def test_tariff_card_facts_match_the_frontend() -> None:
    assert _array("TARIFF_CARD_FACTS") == get_args(TariffCardFact)
