"""The spacing of a theme (stage R1): the step inside the blocks draws the shell's density
and the common spacing reaches every screen without its own."""

from typing import Any

import pytest
from pydantic import ValidationError

from config.theme_packages.builder import ThemeBuilder, compiled_fields


def _fields(data: dict[str, Any]) -> dict[str, Any]:
    fields: dict[str, Any] = compiled_fields(ThemeBuilder.model_validate(data))
    return fields


@pytest.mark.parametrize(("inner", "density"), [(3, "compact"), (4, "regular"), (5, "relaxed")])
def test_the_step_inside_the_blocks_is_the_shells_density(inner: int, density: str) -> None:
    assert _fields({"style": {"spacing": {"inner": inner}}})["looks"] == {"density": density}


def test_the_builder_has_no_density_of_its_own() -> None:
    with pytest.raises(ValidationError):
        ThemeBuilder.model_validate({"style": {"density": "compact"}})


def test_the_common_spacing_reaches_every_screen_without_its_own() -> None:
    fields = _fields(
        {
            "style": {"spacing": {"gap": 20, "top": 16}},
            "screens": {"cabinet": {"devices": {"spacing": {"gap": 6, "pad": 8}}}},
        }
    )
    layout = fields["layout"]
    assert layout["devices"]["spacing"] == {"gap": 6, "pad": 8, "top": 16}
    for screen in ("home", "bonuses", "settings", "support"):
        assert layout[screen]["spacing"] == {"gap": 20, "top": 16}


def test_a_theme_without_common_spacing_draws_its_screens_as_before() -> None:
    own = {"screens": {"cabinet": {"home": {"spacing": {"gap": 24}}}}}
    assert _fields(own)["layout"] == {"home": {"spacing": {"gap": 24}}}
    assert "layout" not in _fields({"style": {"spacing": {"inner": 3}}})
