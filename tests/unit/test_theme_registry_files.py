"""The registry a core without the theme editor reads, and the editor's one beside it."""

from __future__ import annotations

import json
import shutil
import time
from pathlib import Path
from typing import Any

import pytest

from config.theme_packages import registry_files
from config.theme_packages.backup import restore_themes, snapshot_themes
from config.theme_packages.models import BUILTINS, InstalledTheme, PackageError, Registry
from config.theme_packages.registry import collect_garbage, read_registry, write_registry
from config.theme_packages.registry_files import (
    CURRENT,
    EDITOR,
    MAX_REGISTRY,
    MOVED_MARK,
    mark_settings_moved,
    moved_themes,
    registry_bytes,
    settings_moved,
)
from config.webapp_themes_models import WebappTheme

BEFORE_EDITOR = Path(__file__).parents[1] / "fixtures/themes/registry-before-editor.json"
# ThemeSource of the core without the editor: a field or a kind beyond is an error there.
OLDER_SOURCE = {"kind", "label", "url", "ref", "commit", "subdir"}
OLDER_KINDS = {"archive", "github", "gitlab"}


def _theme(key: str, **fields: Any) -> WebappTheme:
    return WebappTheme.model_validate({"key": key, "names": {"en": key}, **fields})


def _editor_theme(digest: str = "e" * 64, *, default: bool = False) -> InstalledTheme:
    return InstalledTheme.model_validate(
        {
            "digest": digest,
            "source": {"kind": "builder", "copied_from": "ocean"},
            "installed_at": 1,
            "original": {"key": "mine", "names": {"en": "mine"}},
            "overrides": {"default": default, "enabled": True},
        }
    )


@pytest.fixture
def shop(tmp_path: Path) -> Path:
    """The shop of the older core: a package is active, the default theme is changed."""
    (tmp_path / "_registry").mkdir()
    state = Registry.model_validate_json(BEFORE_EDITOR.read_bytes())
    state.entries["ocean"].overrides["default"] = True
    state.preferences["dark"] = _theme("dark", tokens={"accent": "#ff0000"})
    (tmp_path / CURRENT).write_bytes(registry_bytes(state))
    return tmp_path


def _older_core_reads(root: Path) -> Registry:
    raw = json.loads((root / CURRENT).read_text(encoding="utf-8"))
    fixture = json.loads(BEFORE_EDITOR.read_text(encoding="utf-8"))
    assert set(raw) <= set(fixture)
    for entry in raw["entries"].values():
        for version in [entry, *entry.get("history", [])]:
            source = version.get("source", {})
            assert set(source) <= OLDER_SOURCE
            assert source.get("kind", "archive") in OLDER_KINDS
    return Registry.model_validate(raw)


def _editor_takes_over(root: Path) -> Registry:
    """The changed default theme became a theme of the editor, and it is active."""
    state = read_registry(root)
    state.entries["mine"] = _editor_theme(default=True)
    state.entries["ocean"].overrides["default"] = False
    state.preferences["dark"] = _theme("dark")
    write_registry(root, state)
    return state


def test_a_shop_without_the_editor_has_one_file_the_older_core_reads(shop: Path) -> None:
    state = read_registry(shop)
    write_registry(shop, state)
    assert not (shop / EDITOR).exists()
    assert _older_core_reads(shop).model_dump() == state.model_dump()


def test_the_older_core_sees_the_shop_as_it_was_before_the_editor(shop: Path) -> None:
    state = _editor_takes_over(shop)
    older = _older_core_reads(shop)
    assert set(older.entries) == {"ocean"}
    assert older.entries["ocean"].overrides["default"] is True
    assert older.preferences["dark"].tokens.accent == "#ff0000"
    assert older.effects == state.effects
    # This core reads its own file whole.
    assert read_registry(shop).model_dump() == state.model_dump()


def test_the_active_theme_the_older_core_knows_is_active_there(shop: Path) -> None:
    state = _editor_takes_over(shop)
    state.entries["mine"].overrides["default"] = False
    state.preferences["dark"].default = True
    write_registry(shop, state)
    older = _older_core_reads(shop)
    assert older.preferences["dark"].default
    assert older.entries["ocean"].overrides["default"] is False


def test_a_package_over_a_theme_of_the_editor_keeps_only_what_can_be_read(shop: Path) -> None:
    state = read_registry(shop)
    ocean = state.entries["ocean"]
    ocean.history = [_editor_theme()]
    write_registry(shop, state)
    assert _older_core_reads(shop).entries["ocean"].history == []
    assert [version.digest for version in read_registry(shop).entries["ocean"].history] == [
        "e" * 64
    ]


def test_the_themes_of_the_editor_are_back_after_the_older_core(shop: Path) -> None:
    kept = _editor_takes_over(shop)
    package = shop / "_packages" / kept.entries["mine"].digest
    package.mkdir(parents=True)

    # The older core works: the owner changes a theme, unused packages are collected.
    older = _older_core_reads(shop)
    referenced = {digest for versions in older.retired.values() for digest in versions}
    assert package.name in referenced
    older.preferences["dark"] = _theme("dark", tokens={"accent": "#00ff00"})
    older.generation += 5
    (shop / CURRENT).write_bytes(registry_bytes(older))

    state = read_registry(shop)
    assert state.entries["mine"].digest == kept.entries["mine"].digest
    assert state.preferences["dark"].tokens.accent == "#00ff00"
    assert state.generation == older.generation
    # One theme is active, the one the older core left so.
    assert [key for key, entry in state.entries.items() if entry.overrides["default"]] == ["ocean"]
    assert "mine" not in state.retired or not state.retired["mine"]
    # Deleted later, its package goes as any other.
    del state.entries["mine"]
    write_registry(shop, state)
    collect_garbage(shop, now=time.time() + 30 * 86400)
    assert not package.exists()


@pytest.mark.parametrize("written", [False, True], ids=["before current", "after current"])
def test_a_stop_between_the_two_files_loses_nothing(shop: Path, written: bool) -> None:
    before = (shop / CURRENT).read_bytes()
    state = _editor_takes_over(shop)
    if not written:
        (shop / CURRENT).write_bytes(before)
    assert read_registry(shop).model_dump() == state.model_dump()
    write_registry(shop, state)
    assert _older_core_reads(shop).preferences["dark"].tokens.accent == "#ff0000"


@pytest.mark.parametrize("moved", [0, 1])
def test_a_backup_has_both_files_and_the_mark(shop: Path, tmp_path: Path, moved: int) -> None:
    copy, other = tmp_path / "copy", tmp_path / "other"
    state = _editor_takes_over(shop)
    mapping = {"dark": "mine"} if moved else {}
    if moved:
        mark_settings_moved(shop, moved, mapping)
    for folder in (copy, other):
        folder.mkdir()
    mark_settings_moved(other, 1, {"dark": "other", "ascii": "stale"})
    shutil.rmtree(shop / "_packages", ignore_errors=True)
    snapshot_themes(shop, copy)
    assert moved_themes(copy) == mapping
    assert _older_core_reads(copy).preferences["dark"].tokens.accent == "#ff0000"
    restore_themes(copy, other)
    restored = read_registry(other)
    assert set(restored.entries) == set(state.entries) and not set(restored.entries) & BUILTINS
    assert _older_core_reads(other).preferences["dark"].tokens.accent == "#ff0000"
    assert settings_moved(other) == moved
    assert moved_themes(other) == mapping
    assert (other / MOVED_MARK).is_file() == bool(moved)


def test_a_registry_too_large_to_read_is_not_written(shop: Path) -> None:
    _editor_takes_over(shop)
    before = {name: (shop / name).read_bytes() for name in (CURRENT, EDITOR)}
    state = read_registry(shop)
    state.entries["mine"].original.names["en"] = "x" * MAX_REGISTRY
    with pytest.raises(PackageError) as caught:
        write_registry(shop, state)
    assert (caught.value.code, caught.value.status) == ("theme_storage_full", 507)
    assert {name: (shop / name).read_bytes() for name in (CURRENT, EDITOR)} == before
    assert "mine" in read_registry(shop).entries


def test_two_writes_between_the_two_files_are_not_the_older_core(
    shop: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _editor_takes_over(shop)
    stale = (shop / CURRENT).read_bytes()
    for _ in range(2):
        write_registry(shop, read_registry(shop))
    real = registry_files._bytes
    late = [stale]
    monkeypatch.setattr(
        registry_files,
        "_bytes",
        lambda root, name: late.pop() if name == CURRENT and late else real(root, name),
    )
    # Taken for the older core's, the theme of the editor would not be active for a moment.
    assert read_registry(shop).entries["mine"].overrides["default"] is True
