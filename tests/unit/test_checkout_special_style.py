"""«Special style» of checkout templates (schema 2): built-ins, copies of schema 1, drafts."""

from __future__ import annotations

from typing import Any

import pytest

from bot.services.checkout_layout_builtins import BUILTIN_LAYOUT_ORDER
from bot.services.checkout_layout_schema import (
    CheckoutLayout,
    CheckoutLayoutDraft,
)
from bot.services.checkout_layouts import (
    builtin_layout,
    flatten_draft,
    layout_payload,
    resolve_layout,
)
from bot.services.checkout_special_style import special_style_of, with_special_style


def test_built_ins_without_and_with_a_special_style() -> None:
    styles = {key: builtin_layout(key).special_style for key in BUILTIN_LAYOUT_ORDER}
    for key in ("classic", "steps", "compact", "showcase"):
        assert styles[key].enabled is False and styles[key].values() == {}, key
    assert styles["poster"].enabled is True
    assert styles["poster"].values() == {
        "surface": "lines",
        "radius": 0,
        "title_font": "serif",
        "palette": "paper",
    }
    assert styles["prism"].enabled is True
    assert styles["prism"].values() == {
        "surface": "lines",
        "title_font": "grotesque",
        "tiles": "glass",
        "palette": "studio",
    }
    # Sizes of the print and the alignment are the template's: no special style for them.
    assert builtin_layout("showcase").typography.card_align == "center"
    assert all(builtin_layout(key).schema_version == 2 for key in BUILTIN_LAYOUT_ORDER)


def test_a_copy_of_schema_1_keeps_its_look_as_its_special_style() -> None:
    # A copy of the poster that took the theme's palette back: the rest stays special.
    copy = resolve_layout({"based_on": "poster", "surface": {"palette": "theme"}}, key="mine")
    assert copy.special_style.enabled is True
    assert copy.special_style.values() == {"surface": "lines", "radius": 0, "title_font": "serif"}
    assert copy.surface.palette == "theme"
    # A copy of classic without fields of its look follows the theme.
    plain = resolve_layout({"based_on": "classic", "flow": "steps"}, key="plain")
    assert plain.special_style.enabled is False
    # A copy that set its look in schema 1.
    lined = resolve_layout(
        {"based_on": "classic", "surface": {"edges": "lines"}, "density": "compact"}, key="lined"
    )
    assert lined.special_style.model_dump(exclude_none=True) == {
        "enabled": True,
        "surface": "lines",
        "density": "compact",
    }


def test_a_draft_of_schema_2_sets_the_fields_of_schema_1() -> None:
    special = {"enabled": True, "surface": "lines", "radius": 0, "tiles": "glass"}
    layout = resolve_layout({"based_on": "classic", "special_style": special}, key="new")
    assert layout.surface.edges == "lines" and layout.surface.corners == "square"
    assert layout.surface.tiles == "glass" and layout.surface.palette == "theme"
    assert layout.special_style.values() == {"surface": "lines", "radius": 0, "tiles": "glass"}
    # Off, the window has nothing of its own; the values stay for turning it on again.
    off = resolve_layout(
        {"based_on": "poster", "special_style": {**special, "enabled": False}}, key="off"
    )
    assert off.surface.edges == "cards" and off.surface.corners == "theme"
    assert off.surface.palette == "theme" and off.typography.title_font == "theme"
    assert off.special_style.enabled is False and off.special_style.values() == {
        "surface": "lines",
        "radius": 0,
        "tiles": "glass",
    }
    # An exported template (block and fields in step) comes back the same.
    exported = layout_payload(builtin_layout("prism"))
    again = resolve_layout(
        {key: value for key, value in exported.items() if key != "key"}, key="prism-copy"
    )
    assert again.special_style == builtin_layout("prism").special_style
    assert again.surface == builtin_layout("prism").surface


def test_the_block_wins_over_old_fields_against_it() -> None:
    # The editor of schema 2 writes the block; old fields that say otherwise follow it.
    payload = layout_payload(builtin_layout("poster"))
    draft = {
        **{key: value for key, value in payload.items() if key != "key"},
        "surface": {**payload["surface"], "palette": "studio", "edges": "cards"},
        "density": "compact",
    }
    layout = resolve_layout(draft, key="mine")
    assert layout.special_style == builtin_layout("poster").special_style
    assert layout.surface.palette == "paper" and layout.surface.edges == "lines"
    assert layout.density == "regular"


def test_a_draft_on_a_stored_copy_takes_its_own_look() -> None:
    base = resolve_layout({"based_on": "poster"}, key="base")
    flat = flatten_draft(
        CheckoutLayoutDraft.model_validate({"key": "x", "surface": {"edges": "cards"}}), base
    )
    layout = resolve_layout(flat, key="x")
    assert layout.surface.edges == "cards"
    assert "surface" not in layout.special_style.values()


def test_special_style_is_checked_strictly() -> None:
    from pydantic import ValidationError

    for wrong in (
        {"enabled": True, "radius": 8},
        {"enabled": True, "palette": "theme"},
        {"enabled": True, "surface": "glass"},
        {"enabled": True, "motion": "none"},
    ):
        with pytest.raises(ValidationError):
            CheckoutLayoutDraft.model_validate({"special_style": wrong})
    # A full template of schema 1 without the block gets it from its fields.
    old = layout_payload(builtin_layout("poster"))
    del old["special_style"]
    old["schema_version"] = 1
    assert CheckoutLayout.model_validate(old).special_style.enabled is True


SCHEMA_ONE_COPIES = [
    {"based_on": "poster", "surface": {"palette": "theme"}},
    {"based_on": "classic", "surface": {"edges": "lines"}, "density": "compact"},
    {"based_on": "steps", "flow": "single"},
    {"based_on": "prism", "typography": {"title_font": "theme"}},
    {
        "based_on": "showcase",
        "scenarios": {
            "renewal": {
                "surface": {"palette": "paper", "corners": "square"},
                "typography": {"title_font": "serif"},
                "density": "relaxed",
            }
        },
    },
]


@pytest.mark.parametrize(
    "draft",
    [*({"based_on": key} for key in BUILTIN_LAYOUT_ORDER), *SCHEMA_ONE_COPIES],
    ids=lambda draft: str(draft),
)
def test_the_block_and_the_fields_of_schema_1_say_the_same(draft: dict[str, Any]) -> None:
    """Built-ins and copies of schema 1 look as before; how a window draws them, on every
    screen and under a theme, is ``specialStyle.test.ts``."""
    payload = layout_payload(resolve_layout(draft, key="copy"))
    special = payload["special_style"]
    assert special_style_of(payload) == special
    again = with_special_style(payload, special)
    for part in ("surface", "typography", "density", "special_style"):
        assert again[part] == payload[part], part


def test_the_classic_does_not_vibrate() -> None:
    assert builtin_layout("classic").haptics == "off"
