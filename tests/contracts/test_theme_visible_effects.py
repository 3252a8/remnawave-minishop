"""Every setting of builder.json has a screen where its effect is checked.

``frontend/src/lib/theme/visibleEffects.json`` names, for each field of the theme's
settings, the screen to draw and the values to try; ``e2e/theme-visible-effects.spec.ts``
draws them and fails when a value changes nothing. A new field without a record fails
here, so it cannot reach the editor unchecked.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from config.theme_packages.builder import ThemeBuilder

REGISTRY = json.loads(
    (Path(__file__).resolve().parents[2] / "frontend/src/lib/theme/visibleEffects.json").read_text(
        encoding="utf-8"
    )
)
SCREENS = {"home", "devices", "invite", "support", "settings", "checkout"}
CHECKS = {"pixels", "style", "attribute", "property", "measure"}
# Lists whose items are tried one setting at a time; the lists of blocks have views of their
# own, tried as whole lists.
ITEMS = {"effects"}


def _leaves() -> dict[str, list[Any] | None]:
    """The fields of the settings, with the values of an enumeration."""

    schema = ThemeBuilder.model_json_schema()
    definitions = schema.get("$defs", {})
    found: dict[str, list[Any] | None] = {}

    def walk(node: dict[str, Any], path: list[str]) -> None:
        if "$ref" in node:
            node = definitions[node["$ref"].rsplit("/", 1)[-1]]
        if "anyOf" in node:
            for option in node["anyOf"]:
                if option.get("type") != "null":
                    walk(option, path)
            return
        if node.get("type") == "object" and "properties" in node:
            for name, child in node["properties"].items():
                walk(child, [*path, name])
            return
        found[".".join(path)] = node.get("enum")
        if node.get("type") == "array" and path and path[0] in ITEMS:
            walk(node["items"], [*path[:-1], f"{path[-1]}[]"])

    walk(schema, [])
    return found


def test_every_field_has_a_screen_or_a_reason() -> None:
    # The time of an effect is no look: tests of ``activeFalls`` and e2e/theme-fall.spec.ts.
    leaves = {path for path in _leaves() if "[]" not in path or ".params." in path}
    recorded = set(REGISTRY["fields"]) | set(REGISTRY["exempt"])
    assert sorted(leaves - recorded) == [], "add the new field to visibleEffects.json"
    assert sorted(recorded - leaves) == [], "visibleEffects.json names a field the settings lost"
    assert not set(REGISTRY["fields"]) & set(REGISTRY["exempt"])


def test_every_value_of_an_enumeration_is_tried() -> None:
    for path, values in _leaves().items():
        if values is None or path in REGISTRY["exempt"]:
            continue
        if path not in REGISTRY["fields"]:
            continue
        record = REGISTRY["fields"][path]
        omitted = record.get("omit", {})
        assert all(omitted.values()), path
        tried = [*record["values"], *omitted]
        assert sorted(map(str, tried)) == sorted(map(str, values)), path


def test_a_distance_is_measured_not_only_seen() -> None:
    """A setting in the wrong direction, or of half of the blocks, changes the picture too."""
    for path, record in REGISTRY["fields"].items():
        if not re.search(r"spacing\.(gap|pad)$", path):
            continue
        measured = [
            claim
            for claim in record.get("claims", [])
            if claim.get("check", {}).get("kind") == "measure"
        ]
        assert measured, path
        assert all(0 in claim["values"] for claim in measured), path


def test_a_width_is_measured_on_the_device_it_is_for() -> None:
    """The editor has a row for a phone and a row for a computer: each is measured there."""
    lists = [path for path in REGISTRY["fields"] if re.search(r"^screens\..*\.blocks$", path)]
    assert len(lists) == 10
    for path in lists:
        record = REGISTRY["fields"][path]
        tried: dict[str, set[int]] = {}
        for claim in record["claims"]:
            if claim.get("check", {}).get("what") != "width":
                continue
            places = {**record, **claim}
            device = places.get("viewport") or places.get("device") or "phone"
            key = "phone_width" if device == "phone" else "width"
            tried[device] = {blocks[0][key] for blocks in claim["values"]}
        own = {"desktop": {2, 3, 4, 6}}
        assert tried == (own if ".desktop." in path else {"phone": {3, 6}, **own}), path


def test_a_field_without_a_picture_names_the_test_that_checks_it() -> None:
    """A texture "finer than the threshold" is a texture nobody sees: no exemption for it."""
    root = Path(__file__).resolve().parents[2]
    for path, reason in REGISTRY["exempt"].items():
        if not path.startswith("style."):
            continue
        named = re.findall(r"((?:e2e|tests)/[\w/.-]+\.(?:spec\.ts|py))", reason)
        assert named, path
        for name in named:
            assert (root / ("frontend" if name.startswith("e2e") else "") / name).exists(), name


def test_records_are_well_formed() -> None:
    # Only the keys this test knows are checked: a record may carry more for later stages.
    for path, record in REGISTRY["fields"].items():
        assert record["screen"] in SCREENS, path
        assert isinstance(record.get("mock", ""), str), path
        assert record["values"], path
        for claim in record.get("claims", []):
            assert claim["what"] and claim.get("screen", record["screen"]) in SCREENS, path
        assert record.get("check", {"kind": "pixels"})["kind"] in CHECKS, path
        bases = record.get("bases", ["dark"])
        for base, value in record.get("same", {}).items():
            assert base in bases, path
            assert value in record["values"], path
        for pending in record.get("pending", []):
            assert pending["value"] in record["values"], path
            assert pending.get("base", "dark") in bases, path
            assert pending["stage"] and pending["reason"], path
