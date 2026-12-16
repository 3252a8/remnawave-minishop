"""An update hands the plugin generation to the next image without a tug of war.

The built-in blacklist and the package of a derivative image arrive with their
image. During an update the next image's one-shot migration selects its own
build while the previous image still runs; the previous launcher must not
select its build again.
"""

from __future__ import annotations

import asyncio
import base64
import hashlib
import io
import json
import platform
import sys
import zipfile
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from pathlib import Path
from types import SimpleNamespace

import plugin_launcher
import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from bot.plugins import packages, shipped
from bot.plugins.image_selection import image_serves_selection

DERIVATIVE_ID = "sample-plugin"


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
    plugin_id: str
    become: Callable[[str], None]

    def next_image_selects(self, *, migration_fails: bool) -> None:
        """Run the next image's migration container up to its outcome."""
        self.become("next")
        packages.bootstrap_image_package(self.root, "backend")
        if migration_fails:
            generation = packages.read_state(self.root)["generation"]
            packages.mark_generation(
                self.root, generation, prepared=False, error="plugin_migration_failed"
            )
        self.become("current")


@dataclass
class _Run:
    started: list[str] = field(default_factory=list)
    stopped_before_exit: list[bool] = field(default_factory=list)


def _derivative_archive(private: Ed25519PrivateKey, build: str) -> bytes:
    files = {"backend/sample_plugin_module.py": f"build = {build!r}\n".encode()}
    manifest = {
        "schema_version": 1,
        "id": DERIVATIVE_ID,
        "version": "1.0.0",
        "publisher": "sample-publisher",
        "publisher_fingerprint": hashlib.sha256(
            private.public_key().public_bytes_raw()
        ).hexdigest(),
        "plugin_api": 1,
        "frontend_host_api": 1,
        "core_revision": "a" * 40,
        "runtime": {
            "python": f"{sys.version_info.major}.{sys.version_info.minor}",
            "system": platform.system().lower(),
            "machine": platform.machine().lower(),
        },
        "backend": {"entry_point": "sample_plugin_module:build"},
        "files": {name: hashlib.sha256(body).hexdigest() for name, body in files.items()},
    }
    canonical = json.dumps(
        manifest, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode()
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w") as archive:
        for name, body in files.items():
            archive.writestr(name, body)
        archive.writestr("plugin.json", canonical)
        archive.writestr("signatures/ed25519.sig", private.sign(canonical))
    return output.getvalue()


def _built_in(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[str, Callable[[str], None]]:
    dist = tmp_path / "image"
    dist.mkdir()
    monkeypatch.setattr(shipped, "DIST", dist)

    def become(build: str) -> None:
        manifest = {"version": "1.2.0", "publisher": "3252a8", "build": build}
        (dist / "plugin.json").write_text(json.dumps(manifest), encoding="utf-8")
        shipped.blacklist_installation.cache_clear()

    return shipped.BLACKLIST_ID, become


def _derivative(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> tuple[str, Callable[[str], None]]:
    monkeypatch.setattr(shipped, "DIST", tmp_path / "no-built-in")
    private = Ed25519PrivateKey.generate()
    key = tmp_path / "publisher.pub"
    key.write_bytes(base64.b64encode(private.public_key().public_bytes_raw()))
    monkeypatch.setenv("MINISHOP_BUNDLED_PLUGIN_PUBLIC_KEY", str(key))
    archives = {}
    for build in ("current", "next"):
        archives[build] = tmp_path / f"{build}.zip"
        archives[build].write_bytes(_derivative_archive(private, build))

    def become(build: str) -> None:
        monkeypatch.setenv("MINISHOP_BUNDLED_PLUGIN_ARCHIVE", str(archives[build]))

    return DERIVATIVE_ID, become


@pytest.fixture(params=["built-in", "derivative"])
def store(
    request: pytest.FixtureRequest, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Iterator[_Store]:
    root = tmp_path / "store"
    monkeypatch.setenv("MINISHOP_PLUGIN_STORE", str(root))
    monkeypatch.delenv("MINISHOP_PLUGIN_GENERATION", raising=False)
    monkeypatch.delenv("MINISHOP_BUNDLED_PLUGIN_ARCHIVE", raising=False)
    monkeypatch.delenv("MINISHOP_BUNDLED_PLUGIN_PUBLIC_KEY", raising=False)
    monkeypatch.setattr(
        plugin_launcher,
        "get_settings",
        lambda: SimpleNamespace(BACKUP_DIR=str(tmp_path / "backups")),
    )
    shipped.blacklist_installation.cache_clear()
    image = _built_in if request.param == "built-in" else _derivative
    plugin_id, become = image(tmp_path, monkeypatch)
    result = _Store(root, plugin_id, become)
    become("current")
    try:
        packages.bootstrap_image_package(root, "backend")
        state = packages.read_state(root)
        if not state["installations"][plugin_id]["enabled"]:
            state = packages.set_enabled(root, plugin_id, True, 42, state["generation"])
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
    assert not image_serves_selection(state)


def test_running_backend_selects_its_build_again_after_the_next_image_fails(
    store: _Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    before = packages.read_state(store.root)["generation"]

    run = _run_through_update("backend", store, monkeypatch, migration_fails=True)

    assert run.started == ["backend/main_backend.py"]
    state = packages.read_state(store.root)
    assert state["generation"] == before + 2
    assert image_serves_selection(state)
    assert state["installations"][store.plugin_id]["enabled"]


def test_image_without_the_package_still_starts_the_selected_generation(
    store: _Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(shipped, "DIST", store.root / "missing-built-in")
    shipped.blacklist_installation.cache_clear()
    monkeypatch.delenv("MINISHOP_BUNDLED_PLUGIN_ARCHIVE", raising=False)
    monkeypatch.delenv("MINISHOP_BUNDLED_PLUGIN_PUBLIC_KEY", raising=False)
    started: list[str] = []

    def start(command: str, generation: int, *, safe_mode: bool = False) -> _Child:
        started.append(command)
        return _Child()

    def sleep(_seconds: float) -> None:
        if started:
            raise KeyboardInterrupt

    monkeypatch.setattr(plugin_launcher, "_start", start)
    monkeypatch.setattr(plugin_launcher.time, "sleep", sleep)

    assert plugin_launcher.run("backend") == 0
    assert started == ["backend/main_backend.py"]


@pytest.mark.parametrize("selects", [True, False])
@pytest.mark.parametrize("stage", ["bootstrap", "connection", "migration"])
def test_failed_migration_reports_only_a_build_it_selected(
    selects: bool, stage: str, store: _Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    import main_migrate

    def bootstrap(root: Path, role: str) -> None:
        packages.bootstrap_image_package(root, role)
        if stage == "bootstrap":
            raise RuntimeError("bootstrap failed")

    def connect(_settings: object) -> object:
        if stage == "connection":
            raise RuntimeError("connection failed")
        return object()

    async def fail(_settings: object, _factory: object) -> None:
        raise RuntimeError("migration failed")

    monkeypatch.setattr(main_migrate, "get_settings", lambda: object())
    monkeypatch.setattr(main_migrate, "bootstrap_image_package", bootstrap)
    monkeypatch.setattr(main_migrate, "init_db_connection", connect)
    monkeypatch.setattr(main_migrate, "init_db", fail)
    if selects:
        store.become("next")

    with pytest.raises(RuntimeError, match=f"{stage} failed"):
        asyncio.run(main_migrate.main())

    state = packages.read_state(store.root)
    if selects:
        assert state["failed_generation"] == state["generation"]
        assert state["failure"] == "plugin_migration_failed"
    else:
        assert "failed_generation" not in state
        assert state["prepared_generation"] == state["generation"]


def test_failed_bootstrap_does_not_mark_a_concurrent_image(
    store: _Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    import main_migrate

    def fail(_root: Path, _role: str) -> None:
        store.next_image_selects(migration_fails=False)
        raise RuntimeError("bootstrap failed")

    monkeypatch.setattr(main_migrate, "bootstrap_image_package", fail)
    with pytest.raises(RuntimeError, match="bootstrap failed"):
        asyncio.run(main_migrate.main())
    assert "failed_generation" not in packages.read_state(store.root)
