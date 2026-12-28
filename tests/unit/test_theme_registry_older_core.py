"""The registry after a return to the core without the theme editor (dev aa7ee0671).

The older core's own code reads here what this core writes for it, so a field, a value or a
loosened rule it does not know cannot reach its ``current.json`` unnoticed: it would answer
500 for the whole shop.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from config.theme_packages.models import (
    Author,
    Compatibility,
    EffectsGrant,
    EffectsPermission,
    InstalledTheme,
    InstalledVersion,
    PackageMetadata,
    Registry,
    ThemeEffectsManifest,
    ThemeSource,
)
from config.theme_packages.older_core import older_core_reads
from config.theme_packages.registry import read_registry, write_registry
from config.theme_packages.registry_files import CURRENT, EDITOR
from config.webapp_themes_models import ThemeTokens, WebappTheme
from tests.fixtures.older_core import theme_package_models as older
from tests.fixtures.older_core import webapp_themes_models as older_themes

PLAIN = "a" * 64
PARTS = "b" * 64
OLDEST = "c" * 64
THEIRS = "d" * 64

Edit = Callable[[older.Registry], None]


def _version(digest: str, targets: list[str] | None = None, **metadata: Any) -> dict[str, Any]:
    if targets:
        metadata["effects"] = {"entry": "effects/main.js", "targets": targets}
        metadata["schema_version"] = 2
    return {
        "digest": digest,
        "metadata": metadata,
        "source": {"kind": "archive", "label": "mine.zip"},
        "installed_at": 1,
        "original": {"key": "mine", "names": {"en": digest[0]}, "tokens": {"bg": "#111111"}},
        "effects_digest": digest if targets else "",
    }


def _theme(
    first: dict[str, Any], *history: dict[str, Any], default: bool = False
) -> InstalledTheme:
    return InstalledTheme.model_validate(
        {
            **first,
            "history": list(history),
            "overrides": {"default": default, "enabled": True, "tokens": {"accent": "#ff0000"}},
        }
    )


def _grant(digest: str) -> dict[str, Any]:
    return {"enabled": True, "grants": [{"fingerprint": digest, "actor": 1, "accepted_at": 1}]}


def _shop(root: Path, theme: InstalledTheme, *, other_active: bool = False) -> Registry:
    """A shop the older core left with «ocean», where this core installed ``theme``."""
    before = Registry()
    before.entries["ocean"] = _theme(_version("0" * 64), default=True)
    write_registry(root, before)
    state = read_registry(root)
    state.entries["ocean"].overrides["default"] = other_active
    state.entries["mine"] = theme
    state.effects = Registry.model_validate({"effects": {"mine": _grant(PARTS)}}).effects
    write_registry(root, state)
    return state


def _older_reads(root: Path) -> older.Registry:
    return older.Registry.model_validate_json((root / CURRENT).read_bytes())


def _older_writes(root: Path, edit: Edit) -> None:
    """An owner's change on the older core: it writes every field it knows, no other."""
    state = _older_reads(root)
    edit(state)
    state.generation += 1
    (root / CURRENT).write_text(state.model_dump_json(indent=2) + "\n", encoding="utf-8")


def _active(state: Registry | older.Registry) -> list[str]:
    return [key for key, entry in state.entries.items() if entry.overrides.get("default")]


def test_a_theme_the_older_core_cannot_read_is_hidden_and_comes_back(tmp_path: Path) -> None:
    state = _shop(tmp_path, _theme(_version(PARTS, ["home.subscription"]), default=True))
    seen = _older_reads(tmp_path)
    assert set(seen.entries) == {"ocean"}
    # The theme active before it, and its package is not garbage for the older core.
    assert _active(seen) == ["ocean"]
    assert PARTS in seen.retired["mine"]
    assert "mine" in seen.effects
    # Nothing changed there: the shop is as it was, the theme is active, the consent holds.
    assert read_registry(tmp_path).model_dump() == state.model_dump()


def test_changes_made_on_the_older_core_stay(tmp_path: Path) -> None:
    kept = _shop(tmp_path, _theme(_version(PARTS, ["nav"]), default=True))
    _older_writes(
        tmp_path, lambda state: state.entries["ocean"].overrides.update(tokens={"bg": "#222222"})
    )
    state = read_registry(tmp_path)
    assert state.entries["ocean"].overrides["tokens"] == {"bg": "#222222"}
    mine = state.entries["mine"]
    assert mine.digest == PARTS and mine.metadata == kept.entries["mine"].metadata
    assert mine.overrides["tokens"] == {"accent": "#ff0000"}
    assert state.effects == kept.effects
    # One active theme: the one the owner worked with there.
    assert _active(state) == ["ocean"]
    assert not state.retired.get("mine")


def test_only_an_older_version_cannot_be_read(tmp_path: Path) -> None:
    theme = _theme(
        _version(PLAIN), _version(PARTS, ["home.subscription"]), _version(OLDEST), default=True
    )
    state = _shop(tmp_path, theme)
    seen = _older_reads(tmp_path)
    assert seen.entries["mine"].digest == PLAIN and _active(seen) == ["mine"]
    assert [version.digest for version in seen.entries["mine"].history] == [OLDEST]
    assert read_registry(tmp_path).model_dump() == state.model_dump()

    _older_writes(tmp_path, lambda older_state: older_state.entries["mine"].overrides.clear())
    mine = read_registry(tmp_path).entries["mine"]
    assert mine.overrides == {}
    assert [version.digest for version in mine.history] == [PARTS, OLDEST]


def test_the_older_core_goes_on_with_the_version_it_can_read(tmp_path: Path) -> None:
    theme = _theme(_version(PARTS, ["home.subscription"]), _version(PLAIN), default=True)
    _shop(tmp_path, theme)
    seen = _older_reads(tmp_path)
    assert seen.entries["mine"].digest == PLAIN and seen.entries["mine"].history == []
    assert _active(seen) == ["mine"]

    def edit(state: older.Registry) -> None:
        state.entries["mine"].overrides["tokens"] = {"accent": "#00ff00"}

    _older_writes(tmp_path, edit)
    state = read_registry(tmp_path)
    mine = state.entries["mine"]
    # The newer version is back and wears the colour set on the older core.
    assert mine.digest == PARTS and mine.overrides["tokens"] == {"accent": "#00ff00"}
    assert [version.digest for version in mine.history] == [PLAIN]
    assert _active(state) == ["mine"]


def test_a_package_installed_there_keeps_the_hidden_theme_in_the_history(
    tmp_path: Path,
) -> None:
    theme = _theme(_version(PARTS, ["nav"]))
    _shop(tmp_path, theme, other_active=True)

    def install(state: older.Registry) -> None:
        state.entries["mine"] = older.InstalledTheme.model_validate(_version(THEIRS))

    _older_writes(tmp_path, install)
    mine = read_registry(tmp_path).entries["mine"]
    assert mine.digest == THEIRS
    assert [version.digest for version in mine.history] == [PARTS]


def test_a_theme_deleted_there_does_not_return(tmp_path: Path) -> None:
    _shop(tmp_path, _theme(_version(PARTS, ["nav"]), _version(PLAIN)), other_active=True)
    _older_writes(tmp_path, lambda state: state.entries.__delitem__("mine"))
    assert "mine" not in read_registry(tmp_path).entries


def test_what_the_older_core_drops_from_a_descriptor_comes_back(tmp_path: Path) -> None:
    """It knows no looks: writing the registry, it leaves them out of every version."""
    first = _version(PLAIN)
    first["original"]["looks"] = {"density": "compact"}
    _shop(tmp_path, _theme(first, _version(PARTS, ["nav"])))
    _older_writes(tmp_path, lambda state: state.entries["ocean"].overrides.clear())
    looks = read_registry(tmp_path).entries["mine"].original.looks
    assert looks and looks.density == "compact"


def _accepted_by_the_older_core(version: dict[str, Any]) -> bool:
    try:
        read = older.InstalledVersion.model_validate(version)
    except ValidationError:
        return False
    return read.metadata.compatibility.theme_api == older.THEME_API


@pytest.mark.parametrize(
    "change",
    [
        {},
        {"metadata": {"version": "1.2.3-rc.1", "author": {"name": "A"}, "license": "MIT"}},
        {"metadata": {"compatibility": {"theme_api": 2}}},
        {"source": {"kind": "builder"}},
        {"source": {"kind": "github", "url": "https://github.com/a/b", "ref": "main"}},
        {"source": {"copied_from": "ocean"}},
        {"source": {"migrated_from": "ocean"}},
        *(
            {
                "metadata": {
                    "schema_version": 2,
                    "effects": {"entry": "effects/main.js", "targets": targets},
                }
            }
            for targets in (
                ["home.card.surface"],
                ["shell.background", "home.header.surface", "home.card.surface"],
                ["home.card.surface"] * 4,
                ["home.subscription"],
                ["home.card.surface", "nav"],
                ["plugin.wheel.card"],
            )
        ),
        {"original": {"key": "mine", "looks": {"density": "compact"}}},
    ],
    ids=lambda change: json.dumps(change)[:70],
)
def test_the_frozen_rules_are_those_of_the_older_core(change: dict[str, Any]) -> None:
    data = {**_version(PLAIN), **change}
    version = InstalledVersion.model_validate(data)
    written = version.model_dump(mode="json", exclude_defaults=True)
    assert older_core_reads(version) == _accepted_by_the_older_core(written)


def _fields(model: Any) -> dict[str, Any]:
    """The rules of every field of a model, without the words that describe them."""
    schema = model.model_json_schema()
    return {name: json.dumps(rule, sort_keys=True) for name, rule in schema["properties"].items()}


def test_no_field_of_a_version_got_past_the_frozen_rules() -> None:
    """A new field of a version must be hidden from the older core; one whose rule was
    loosened must be listed here with the reason the older core reads it all the same."""
    expected: dict[str, tuple[Any, Any, set[str]]] = {
        # theme_api: hidden by the frozen Literal[1]; targets: by the frozen list.
        "metadata": (PackageMetadata, older.PackageMetadata, set()),
        "effects": (ThemeEffectsManifest, older.ThemeEffectsManifest, {"targets"}),
        # A kind it does not know is hidden by the frozen list, the new fields as unknown.
        "source": (
            ThemeSource,
            older.ThemeSource,
            {"kind", "copied_from", "migrated_from", "migration"},
        ),
        # An unknown list falls back to the older core's own.
        "tokens": (
            ThemeTokens,
            older_themes.ThemeTokens,
            {"referral_bonus_list", "referral_bonus_fold"},
        ),
        # Descriptors are read leniently: an unknown field is dropped.
        "theme": (
            WebappTheme,
            older_themes.WebappTheme,
            {
                "base_css_file",
                "looks",
                "layout",
                "background_media",
                "effects",
                "font_files",
                "icon_files",
            },
        ),
        "version": (InstalledVersion, older.InstalledVersion, set()),
        "installed": (InstalledTheme, older.InstalledTheme, set()),
        "registry": (Registry, older.Registry, set()),
        "author": (Author, older.Author, set()),
        "compatibility": (Compatibility, older.Compatibility, set()),
        "consent": (EffectsPermission, older.EffectsPermission, set()),
        "grant": (EffectsGrant, older.EffectsGrant, set()),
    }
    for name, (new, old, known) in expected.items():
        now, then = _fields(new), _fields(old)
        changed = {field for field in now if now[field] != then.get(field)}
        assert changed == known, name


def test_the_registry_without_hidden_themes_is_one_file(tmp_path: Path) -> None:
    state = Registry()
    state.entries["mine"] = _theme(_version(PLAIN, ["home.card.surface"]), default=True)
    write_registry(tmp_path, state)
    assert not (tmp_path / EDITOR).exists()
    assert _older_reads(tmp_path).entries["mine"].digest == PLAIN
