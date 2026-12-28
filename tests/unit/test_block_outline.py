"""A block's own outline: kept in a screen's list, compiled into the entry, read leniently."""

import pytest
from pydantic import ValidationError

from config.theme_packages.builder import ThemeBuilder, compiled_fields
from config.webapp_themes_models import WebappTheme

PLUGIN = "plugin.wheel.entry"


def _theme(cabinet: dict) -> WebappTheme:
    builder = ThemeBuilder.model_validate({"screens": {"cabinet": cabinet}})
    return WebappTheme.model_validate({"key": "mine", **compiled_fields(builder)})


def test_an_outline_goes_from_the_list_of_any_screen_into_the_entry() -> None:
    own = {"color": "#ff6b8b", "width": 3, "halo": 6, "tint": False}
    theme = _theme(
        {
            "home": {"blocks": [{"type": "subscription", "outline": {}}, {"type": PLUGIN}]},
            "devices": {"blocks": [{"type": "summary", "outline": own}]},
            "bonuses": {"blocks": [{"type": PLUGIN, "width": 3, "outline": {"halo": 0}}]},
        }
    )
    assert theme.layout is not None and theme.layout.home is not None
    assert theme.layout.home.outline == {"subscription": {}}
    assert theme.layout.devices is not None and theme.layout.devices.outline == {"summary": own}
    assert theme.layout.bonuses is not None and theme.layout.bonuses.outline == {
        PLUGIN: {"halo": 0}
    }
    # Without one there is no field at all.
    assert (
        "outline"
        not in compiled_fields(
            ThemeBuilder.model_validate(
                {"screens": {"cabinet": {"home": {"blocks": [{"type": "traffic"}]}}}}
            )
        )["layout"]["home"]
    )


@pytest.mark.parametrize(
    "block",
    [
        {"type": "logo", "outline": {}},
        {"type": "actions", "outline": {}},
        {"type": "traffic", "outline": {"width": 5}},
        {"type": "traffic", "outline": {"halo": 9}},
        {"type": "traffic", "outline": {"color": "red"}},
        {"type": "traffic", "outline": {"glow": True}},
    ],
)
def test_a_block_without_a_card_or_a_wrong_value_is_refused(block: dict) -> None:
    with pytest.raises(ValidationError):
        ThemeBuilder.model_validate({"screens": {"cabinet": {"home": {"blocks": [block]}}}})


def test_a_group_of_cards_of_another_screen_has_no_outline() -> None:
    for screen, block in (("devices", "list"), ("devices", "topup"), ("bonuses", "referrals")):
        with pytest.raises(ValidationError):
            ThemeBuilder.model_validate(
                {"screens": {"cabinet": {screen: {"blocks": [{"type": block, "outline": {}}]}}}}
            )
    # «Support» has a list of its own, a card: that one takes an outline.
    theme = _theme({"support": {"blocks": [{"type": "list", "outline": {}}]}})
    assert theme.layout is not None and theme.layout.support is not None
    assert theme.layout.support.outline == {"list": {}}


def test_an_entry_of_a_newer_core_keeps_what_it_can_read() -> None:
    layout = {
        "order": ["traffic"],
        "outline": {
            "traffic": {"color": "#00ff00", "width": 9, "halo": 2, "tint": "yes", "glow": 1},
            "subscription": {"color": "#00ff00\n"},
            "logo": {},
            "nothing": {},
            PLUGIN: [],
        },
    }
    theme = WebappTheme.model_validate({"key": "mine", "layout": {"home": layout}})
    assert theme.layout is not None and theme.layout.home is not None
    assert theme.layout.home.outline == {
        "traffic": {"color": "#00ff00", "halo": 2},
        "subscription": {},
    }
