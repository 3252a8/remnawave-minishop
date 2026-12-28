"""The background, the hero and the effects of builder.json on both sides.

``config/theme_packages/builder_background.py``, ``builder_hero.py`` and
``builder_effects.py`` (strict) and ``config/webapp_theme_appearance.py`` (the entry,
lenient) mirror ``frontend/src/lib/theme/background.ts``, ``hero.ts`` and
``effects.ts``: the same values, bounds and fields, compiled the same way
(``builderCompile.test.ts`` holds the TypeScript half of the examples).
"""

from __future__ import annotations

from pathlib import Path
from typing import get_args

import pytest
from pydantic import ValidationError

from config.theme_packages.builder import ThemeBuilder, compiled_fields
from config.theme_packages.builder_background import (
    BACKGROUND_ALPHA,
    BACKGROUND_DIM,
    BACKGROUND_SCALE,
    BACKGROUND_SIZE,
    BACKGROUND_STEP,
    BuilderBackground,
    BuilderBackgroundMedia,
    BuilderBackgroundParams,
)
from config.theme_packages.builder_effects import (
    EFFECTS_LIMIT,
    EffectId,
    FallAmount,
    FallLayer,
    FallShape,
    day_in,
)
from config.theme_packages.builder_hero import HERO_STATES, BuilderHero, HeroSize, HeroView
from config.webapp_themes_models import WebappTheme
from tests.support.ts_literals import TsLiterals

THEME = Path(__file__).resolve().parents[2] / "frontend" / "src" / "lib" / "theme"
BACKGROUND = TsLiterals(THEME / "background.ts")
HERO = TsLiterals(THEME / "hero.ts")
EFFECTS = TsLiterals(THEME / "effects.ts")
PICTURE = "/api/checkout-layouts/assets/" + "a" * 64 + ".webp"


def test_the_typescript_side_names_the_same_values() -> None:
    for name, bounds in {
        "BACKGROUND_SIZE": BACKGROUND_SIZE,
        "BACKGROUND_STEP": BACKGROUND_STEP,
        "BACKGROUND_ALPHA": BACKGROUND_ALPHA,
        "BACKGROUND_DIM": BACKGROUND_DIM,
        "BACKGROUND_SCALE": BACKGROUND_SCALE,
    }.items():
        assert f"{name} = [{bounds[0]}, {bounds[1]}] as const;" in BACKGROUND.source, name
    for name, model in {
        "BuilderBackground": BuilderBackground,
        "BuilderBackgroundParams": BuilderBackgroundParams,
        "BuilderBackgroundMedia": BuilderBackgroundMedia,
    }.items():
        assert BACKGROUND.type_fields(name) == set(model.model_fields), name
    assert HERO.array("HERO_VIEWS") == get_args(HeroView)
    assert HERO.array("HERO_SIZES") == get_args(HeroSize)
    assert HERO.array("HERO_STATES") == HERO_STATES
    assert HERO.type_fields("BuilderHero") == set(BuilderHero.model_fields)
    assert EFFECTS.array("EFFECT_IDS") == get_args(EffectId)
    assert EFFECTS.array("FALL_SHAPES") == get_args(FallShape)
    assert EFFECTS.array("FALL_AMOUNTS") == get_args(FallAmount)
    assert EFFECTS.array("FALL_LAYERS") == get_args(FallLayer)
    assert f"EFFECTS_LIMIT = {EFFECTS_LIMIT};" in EFFECTS.source


def test_the_settings_compile_into_the_entry() -> None:
    # frontend: builderCompile.test.ts compiles the same settings.
    builder = ThemeBuilder.model_validate(
        {
            "style": {
                "background": {
                    "kind": "media",
                    "params": {"dim": 40, "fit": "contain", "position": "top"},
                    "media": {"dark": PICTURE, "phone": PICTURE},
                }
            },
            "screens": {
                "cabinet": {
                    "home": {
                        "blocks": [
                            {
                                "type": "hero",
                                "variant": "own",
                                "params": {
                                    "size": "l",
                                    "picture": PICTURE,
                                    "frames": {"inactive": PICTURE},
                                },
                            }
                        ]
                    }
                }
            },
            "effects": [
                {"id": "fall", "params": {"shape": "snow", "layer": "over"}},
                {
                    "id": "fall",
                    "when": "dates",
                    "dates": {"from": "12-20", "to": "01-10"},
                    "params": {"shape": "star", "amount": "many"},
                },
                {
                    "id": "fall",
                    "when": "event:bonus-wheel.holiday",
                    "params": {"shape": "event"},
                },
            ],
        }
    )
    fields = compiled_fields(builder)
    assert fields["tokens"] == {"--bg-dim": "40%"}
    entry = WebappTheme.model_validate({"key": "mine", "names": {"ru": "Mine"}, **fields})
    assert entry.looks is not None
    assert entry.looks.attributes() == {
        "data-look-background": "media",
        "data-bg-fit": "contain",
        "data-bg-position": "top",
    }
    assert entry.background_media is not None
    assert (entry.background_media.dark, entry.background_media.phone) == (PICTURE, PICTURE)
    assert entry.layout is not None and entry.layout.home is not None
    assert entry.layout.home.hero is not None
    assert (entry.layout.home.hero.view, entry.layout.home.hero.size) == ("own", "l")
    dumped = entry.model_dump(mode="json")
    assert dumped["effects"][1] == {
        "id": "fall",
        "when": "dates",
        "shape": "star",
        "amount": "many",
        "layer": None,
        "from": "12-20",
        "to": "01-10",
    }
    # Written back, builder.json keeps the days as «from» and «to».
    assert '"dates":{"from":"12-20","to":"01-10"}' in builder.model_dump_json(exclude_defaults=True)


@pytest.mark.parametrize(
    "wrong",
    [
        {"style": {"background": {"kind": "stars"}}},
        {"style": {"background": {"params": {"step": 4}}}},
        {"style": {"background": {"params": {"alpha": 90}}}},
        {"style": {"background": {"media": {"dark": "https://example.com/a.png"}}}},
        {"screens": {"cabinet": {"home": {"blocks": [{"type": "hero", "variant": "mascot"}]}}}},
        {
            "screens": {
                "cabinet": {
                    "home": {
                        "blocks": [{"type": "hero", "params": {"frames": {"sleepy": PICTURE}}}]
                    }
                }
            }
        },
        {"effects": [{"id": "rain"}]},
        {"effects": [{"id": "fall", "when": "sometimes"}]},
        {"effects": [{"id": "fall", "when": "dates"}]},
        {"effects": [{"id": "fall", "when": "dates", "dates": {"from": "02-30", "to": "03-01"}}]},
        {"effects": [{"id": "fall", "dates": {"from": "01-01", "to": "01-02"}}]},
        {"effects": [{"id": "fall"}] * (EFFECTS_LIMIT + 1)},
    ],
)
def test_wrong_settings_are_refused(wrong: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        ThemeBuilder.model_validate(wrong)


def test_the_entry_is_read_leniently() -> None:
    entry = WebappTheme.model_validate(
        {
            "key": "mine",
            "names": {"ru": "Mine"},
            "looks": {"background": "stars", "bg_place": "corners"},
            "background_media": {"dark": "https://example.com/a.png", "light": PICTURE},
            "effects": [{"id": "rain", "when": "always"}, {"id": "fall", "when": "always"}, 5],
            "layout": {"home": {"hero": {"view": "own", "size": "xl", "picture": "x"}}},
        }
    )
    assert entry.looks is not None and entry.looks.attributes() == {"data-bg-place": "corners"}
    assert entry.background_media is not None
    assert (entry.background_media.dark, entry.background_media.light) == (None, PICTURE)
    assert [effect.id for effect in entry.effects] == ["fall"]
    hero = entry.layout.home.hero if entry.layout and entry.layout.home else None
    assert hero is not None and (hero.size, hero.picture) == (None, None)


@pytest.mark.parametrize(
    ("today", "start", "end", "inside"),
    [
        ("12-25", "12-20", "01-10", True),
        ("01-05", "12-20", "01-10", True),
        ("06-01", "12-20", "01-10", False),
        ("03-08", "03-08", "03-08", True),
        ("03-09", "03-01", "03-08", False),
    ],
)
def test_days_of_the_year_cross_the_new_year(
    today: str, start: str, end: str, inside: bool
) -> None:
    assert day_in(today, start, end) is inside
