"""An update hands the plugin generation to the next image without a tug of war.

The package built into an image exists only inside that image. During an update
the next image's one-shot migration selects its own build while the previous
image still runs; the previous launcher must not select its build again.
"""

from __future__ import annotations

import asyncio
import json
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path
from types import SimpleNamespace

import plugin_launcher
import pytest

from bot.plugins import packages, shipped


class _Child:
    def __init__(self) -> None:
        self.terminated = False

    def poll(self) -> int | None:
        return 0 if self.terminated else None

    def terminate(self) -> None:
        self.terminated = True

    def wait(self, timeout: float | None = None) -> int:
        return 0

    def kill(self) -> None:
        self.terminated = True


@dataclass
class _Store:
    root: Path
    dist: Path

    def ship(self, build: str) -> None:
        manifest = {"version": "1.2.0", "publisher": "3252a8", "build": build}
        (self.dist / "plugin.json").write_text(json.dumps(manifest), encoding="utf-8")
        shipped.blacklist_installation.cache_clear()

    def next_image_selects(self, *, migration_fails: bool) -> None:
        """Run the next image's migration container up to its outcome."""
        self.ship("next")
        packages.bootstrap_image_package(self.root, "backend")
        if migration_fails:
            generation = packages.read_state(self.root)["generation"]
            packages.mark_generation(
                self.root, generation, prepared=False, error="plugin_migration_failed"
            )
        self.ship("current")


@dataclass
class _Run:
    started: list[str] = field(default_factory=list)
    stopped_before_exit: list[bool] = field(default_factory=list)


@pytest.fixture
def store(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[_Store]:
    dist = tmp_path / "image"
    dist.mkdir()
    monkeypatch.setattr(shipped, "DIST", dist)
    root = tmp_path / "store"
    monkeypatch.setenv("MINISHOP_PLUGIN_STORE", str(root))
    monkeypatch.delenv("MINISHOP_PLUGIN_GENERATION", raising=False)
    monkeypatch.setattr(
        plugin_launcher,
        "get_settings",
        lambda: SimpleNamespace(BACKUP_DIR=str(tmp_path / "backups")),
    )
    result = _Store(root, dist)
    result.ship("current")
    try:
        packages.bootstrap_image_package(root, "backend")
        generation = packages.read_state(root)["generation"]
        state = packages.set_enabled(root, shipped.BLACKLIST_ID, True, 42, generation)
        packages.mark_generation(root, state["generation"], prepared=True)
        yield result
    finally:
        shipped.blacklist_installation.cache_clear()


def _run_through_update(
    role: str, store: _Store, monkeypatch: pytest.MonkeyPatch, *, migration_fails: bool
) -> _Run:
    run = _Run()
    children: list[_Child] = []

    def start(command: str, generation: int, *, safe_mode: bool = False) -> _Child:
        run.started.append(command)
        child = _Child()
        children.append(child)
        return child

    sleeps = 0

    def sleep(_seconds: float) -> None:
        nonlocal sleeps
        sleeps += 1
        if sleeps == 2:  # The launcher runs this image's generation.
            store.next_image_selects(migration_fails=migration_fails)
        if sleeps == 20:
            run.stopped_before_exit = [child.terminated for child in children]
            raise KeyboardInterrupt

    monkeypatch.setattr(plugin_launcher, "_start", start)
    monkeypatch.setattr(plugin_launcher.time, "sleep", sleep)
    assert plugin_launcher.run(role) == 0
    return run


@pytest.mark.parametrize("role", ["backend", "worker"])
def test_running_image_leaves_the_next_image_selection_alone(
    role: str, store: _Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    before = packages.read_state(store.root)["generation"]

    run = _run_through_update(role, store, monkeypatch, migration_fails=False)

    assert run.started == [plugin_launcher.ROLE_COMMANDS[role]]
    assert run.stopped_before_exit == [False]
    state = packages.read_state(store.root)
    assert state["generation"] == before + 1
    assert state["prepared_generation"] == before
    assert not packages.image_serves_selection(state)


def test_running_backend_selects_its_build_again_after_the_next_image_fails(
    store: _Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    before = packages.read_state(store.root)["generation"]

    run = _run_through_update("backend", store, monkeypatch, migration_fails=True)

    assert run.started == ["backend/main_backend.py"]
    state = packages.read_state(store.root)
    assert state["generation"] == before + 2
    assert packages.image_serves_selection(state)
    assert state["installations"][shipped.BLACKLIST_ID]["enabled"]


@pytest.mark.parametrize("selects", [True, False])
def test_failed_migration_reports_only_a_build_it_selected(
    selects: bool, store: _Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    import main_migrate

    async def fail(_settings: object, _factory: object) -> None:
        raise RuntimeError("migration failed")

    monkeypatch.setattr(main_migrate, "get_settings", lambda: object())
    monkeypatch.setattr(main_migrate, "init_db_connection", lambda _settings: object())
    monkeypatch.setattr(main_migrate, "init_db", fail)
    if selects:
        store.ship("next")

    with pytest.raises(RuntimeError, match="migration failed"):
        asyncio.run(main_migrate.main())

    state = packages.read_state(store.root)
    if selects:
        assert state["failed_generation"] == state["generation"]
        assert state["failure"] == "plugin_migration_failed"
    else:
        assert "failed_generation" not in state
        assert state["prepared_generation"] == state["generation"]
