"""The picture of a block: strict in the settings, lenient in the entry, a file of the theme."""

import pytest
from pydantic import ValidationError

from config.theme_packages.builder import ThemeBuilder, compiled_fields
from config.theme_packages.theme_files import referenced_files
from config.webapp_themes_models import WebappTheme

PLUGIN = "plugin.wheel.entry"


def _asset(letter: str) -> str:
    return f"/api/checkout-layouts/assets/{letter * 64}.webp"


def _builder(cabinet: dict) -> ThemeBuilder:
    return ThemeBuilder.model_validate({"screens": {"cabinet": cabinet}})


def test_a_picture_goes_from_the_list_of_any_screen_into_the_entry() -> None:
    own = {"source": "builtin:shield", "side": "left", "size": 96, "strength": 60}
    builder = _builder(
        {
            "home": {
                "blocks": [{"type": "traffic", "picture": {"source": _asset("a")}}],
                "desktop": {"blocks": [{"type": "traffic", "picture": own}]},
            },
            "support": {"blocks": [{"type": "start", "picture": own}]},
            "bonuses": {"blocks": [{"type": PLUGIN, "picture": {"source": "builtin:wave"}}]},
        }
    )
    theme = WebappTheme.model_validate({"key": "mine", **compiled_fields(builder)})
    assert theme.layout is not None and theme.layout.home is not None
    assert theme.layout.home.picture == {"traffic": {"source": _asset("a")}}
    assert theme.layout.home.desktop is not None
    assert theme.layout.home.desktop.picture == {"traffic": own}
    assert theme.layout.support is not None and theme.layout.support.picture == {"start": own}
    assert theme.layout.bonuses is not None
    assert theme.layout.bonuses.picture == {PLUGIN: {"source": "builtin:wave"}}
    plain = compiled_fields(_builder({"home": {"blocks": [{"type": "traffic"}]}}))
    assert "picture" not in plain["layout"]["home"]


@pytest.mark.parametrize(
    "block",
    [
        {"type": "logo", "picture": {"source": "builtin:shield"}},
        {"type": "traffic", "picture": {}},
        {"type": "traffic", "picture": {"source": "https://example.com/a.png"}},
        # An object of the purchase windows' own.
        {"type": "traffic", "picture": {"source": "builtin:ring"}},
        {"type": "traffic", "picture": {"source": "builtin:shield", "side": "top"}},
        {"type": "traffic", "picture": {"source": "builtin:shield", "size": 24}},
        {"type": "traffic", "picture": {"source": "builtin:shield", "strength": 101}},
    ],
)
def test_a_wrong_picture_or_a_block_without_a_card_is_refused(block: dict) -> None:
    with pytest.raises(ValidationError):
        _builder({"home": {"blocks": [block]}})


def test_an_entry_of_a_newer_core_keeps_what_it_can_read() -> None:
    good = {"source": "builtin:shield", "side": "behind", "size": 999, "strength": 40, "turn": 1}
    pictures = {
        "traffic": good,
        "subscription": {"source": "builtin:unknown"},
        "logo": good,
        "nothing": good,
        PLUGIN: [],
    }
    layout = {"order": ["traffic"], "picture": pictures}
    theme = WebappTheme.model_validate({"key": "mine", "layout": {"home": layout}})
    assert theme.layout is not None and theme.layout.home is not None
    assert theme.layout.home.picture == {"traffic": {"source": "builtin:shield", "strength": 40}}


def test_the_files_of_the_blocks_belong_to_the_theme() -> None:
    """In use, so not deleted from the media library, and carried in the theme's ZIP."""

    def block(kind: str, letter: str) -> dict:
        return {"type": kind, "picture": {"source": _asset(letter)}}

    builder = _builder(
        {
            "home": {
                "blocks": [block("traffic", "a")],
                "desktop": {"blocks": [block("traffic", "b")]},
            },
            "devices": {"blocks": [block("summary", "c")]},
            "bonuses": {"blocks": [block("codes", "d")]},
            "settings": {"blocks": [block("profile", "e"), block("account", "e")]},
            "support": {
                "blocks": [
                    {"type": "start", "picture": {"source": "builtin:shield"}},
                    block("list", "f"),
                ]
            },
        }
    )
    assert [file.sha256[0] for file in referenced_files(builder)] == list("abcdef")
