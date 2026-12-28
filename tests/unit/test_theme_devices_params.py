"""The parameters of «Devices»: strict in ``builder.json``, read leniently from the entry.

The fixture is shared with ``frontend/src/lib/theme/devicesParams.test.ts``: the editor's
preview and the server compile the same settings into the same entry.
"""

import json
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from config.theme_packages.builder import ThemeBuilder, compiled_fields
from config.webapp_theme_devices import STATUS_TEXT_LIMIT
from config.webapp_themes_models import WebappTheme

FIXTURE = json.loads(
    (Path(__file__).parents[1] / "fixtures" / "themes" / "devices-params.json").read_text("utf-8")
)


def _builder(devices: dict[str, Any]) -> ThemeBuilder:
    return ThemeBuilder.model_validate({"screens": {"cabinet": {"devices": devices}}})


def _block(block: str, params: dict[str, Any]) -> dict[str, Any]:
    return {"blocks": [{"type": block, "params": params}]}


def test_the_settings_compile_into_the_entry_and_are_read_back() -> None:
    fields = compiled_fields(_builder(FIXTURE["devices"]))
    layout = fields["layout"]["devices"]
    assert layout["params"] == FIXTURE["params"]
    assert layout["desktop"]["params"] == FIXTURE["desktop_params"]
    theme = WebappTheme.model_validate({"key": "mine", **fields})
    assert theme.layout is not None and theme.layout.devices is not None
    assert theme.layout.devices.params == FIXTURE["params"]
    assert theme.layout.devices.desktop is not None
    assert theme.layout.devices.desktop.params == FIXTURE["desktop_params"]


def test_without_parameters_the_entry_has_no_field() -> None:
    devices = {"blocks": [{"type": "summary"}, {"type": "list", "params": {"icon": True}}]}
    assert "params" not in compiled_fields(_builder(devices))["layout"]["devices"]


@pytest.mark.parametrize(
    ("block", "params"),
    [
        # A parameter of the other block, or of a block that has none.
        ("summary", {"free": "one"}),
        ("list", {"status": {"form": "badge"}}),
        ("topup", {"count": True}),
        ("list", {"glow": True}),
        ("list", {"free": "some"}),
        ("list", {"fields": [{"type": "ip"}]}),
        ("list", {"fields": [{"type": "hwid"}, {"type": "hwid", "hidden": True}]}),
        ("list", {"actions": ["rename", "rename"]}),
        ("list", {"actions": ["reboot"]}),
        ("summary", {"status": {"form": "ribbon"}}),
        ("summary", {"status": {"place": "left"}}),
        ("summary", {"status": {"states": {"pending": {"text": "x"}}}}),
        ("summary", {"status": {"states": {"available": {"text": "<b>x</b>"}}}}),
        ("summary", {"status": {"states": {"available": {"text": "two\nlines"}}}}),
        ("summary", {"status": {"states": {"available": {"text": "x" * (STATUS_TEXT_LIMIT + 1)}}}}),
        ("summary", {"status": {"states": {"available": {"icon": "zap"}}}}),
        ("summary", {"status": {"states": {"available": {"icon": "Zap\n"}}}}),
        ("summary", {"status": {"states": {"available": {"color": "red"}}}}),
        ("summary", {"status": {"states": {"available": {"color": "#FF6B8B"}}}}),
        ("summary", {"status": {"states": {"available": {"color": "#ff6b8b\n"}}}}),
    ],
)
def test_a_wrong_parameter_is_refused_on_save(block: str, params: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        _builder(_block(block, params))


@pytest.mark.parametrize(
    ("figure", "kept"),
    [
        ("builtin:router", "builtin:router"),
        ("builtin:phones", "builtin:phones"),
        # A flat picture, one this version does not have, an address.
        ("builtin:wave", None),
        ("builtin:nothing", None),
        ("https://example.com/a.png", None),
    ],
)
def test_the_stage_takes_the_glass_of_the_library(figure: str, kept: str | None) -> None:
    layout = compiled_fields(_builder(_block("summary", {"figure": figure})))["layout"]["devices"]
    assert layout.get("params", {}).get("summary", {}).get("figure") == kept
    read = WebappTheme.model_validate(
        {
            "key": "mine",
            "layout": {"devices": {"params": {"summary": {"figure": figure}}}},
        }
    )
    assert read.layout is not None and read.layout.devices is not None
    assert read.layout.devices.params.get("summary", {}).get("figure") == kept


def test_a_block_of_a_plugin_has_no_parameters() -> None:
    with pytest.raises(ValidationError):
        _builder(_block("plugin.wheel.entry", {"icon": False}))


def test_an_entry_of_a_newer_core_keeps_what_it_can_read() -> None:
    params = {
        "summary": {
            "count": "yes",
            "status": {
                "form": "ribbon",
                "place": ["below"],
                "states": {
                    "available": {"text": "<i>x</i>", "icon": "Zap", "color": "gold"},
                    "reached": {"text": "Full"},
                    "paused": {"text": "x"},
                    "unlimited": [],
                },
            },
        },
        "list": {
            "free": {},
            "fields": ["client", "battery", 7, ["x"], "client"],
            "icon": 0,
            "actions": "rename",
        },
        "topup": {"count": True},
    }
    theme = WebappTheme.model_validate({"key": "mine", "layout": {"devices": {"params": params}}})
    assert theme.layout is not None and theme.layout.devices is not None
    assert theme.layout.devices.params == {
        "summary": {
            "status": {"states": {"available": {"icon": "Zap"}, "reached": {"text": "Full"}}}
        },
        "list": {"fields": ["client"]},
    }
    broken = WebappTheme.model_validate({"key": "mine", "layout": {"devices": {"params": ["x"]}}})
    assert broken.layout is not None and broken.layout.devices is not None
    assert broken.layout.devices.params == {}
