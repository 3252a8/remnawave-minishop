"""Signed package inspection and selected-generation lifecycle."""

from __future__ import annotations

import asyncio
import base64
import hashlib
import io
import json
import platform
import shutil
import sys
import zipfile
from pathlib import Path

import pytest
from aiohttp import web
from aiohttp.test_utils import make_mocked_request
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from bot.app.web.admin_api_impl import plugin_packages
from bot.plugins.package_backup import snapshot_packages
from bot.plugins.packages import (
    PluginPackageError,
    activate_staged,
    bootstrap_image_package,
    inspect_archive,
    managed_entry_points,
    mark_generation,
    observe_role,
    read_state,
    remove_plugin,
    set_enabled,
    stage_archive,
    trust_publisher,
)


def _archive(
    private: Ed25519PrivateKey,
    *,
    files: dict[str, bytes] | None = None,
    frontend: dict[str, object] | None = None,
    core_compatibility: dict[str, object] | None = None,
) -> bytes:
    files = files or {"backend/sample_plugin_module.py": b"loaded = 42\n"}
    manifest = {
        "schema_version": 1,
        "id": "sample-plugin",
        "version": "1.0.0",
        "publisher": "sample-publisher",
        "publisher_fingerprint": hashlib.sha256(
            private.public_key().public_bytes(
                encoding=serialization.Encoding.Raw,
                format=serialization.PublicFormat.Raw,
            )
        ).hexdigest(),
        "plugin_api": 1,
        "frontend_host_api": 1,
        "core_revision": "a" * 40,
        "runtime": {
            "python": f"{sys.version_info.major}.{sys.version_info.minor}",
            "system": platform.system().lower(),
            "machine": platform.machine().lower(),
        },
        "backend": {"entry_point": "sample_plugin_module:loaded"},
        "files": {name: hashlib.sha256(body).hexdigest() for name, body in files.items()},
    }
    if frontend is not None:
        manifest["frontend"] = frontend
    if core_compatibility is not None:
        manifest["core_compatibility"] = core_compatibility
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


def _trust(root: Path, private: Ed25519PrivateKey) -> None:
    public = private.public_key().public_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PublicFormat.Raw,
    )
    trust_publisher(
        root,
        "sample-publisher",
        base64.b64encode(public).decode(),
        hashlib.sha256(public).hexdigest(),
    )


@pytest.mark.parametrize("ref", ["", "release/stable", "a" * 40])
def test_activation_preserves_tracking_ref_and_snapshot(tmp_path: Path, ref: str) -> None:
    private = Ed25519PrivateKey.generate()
    _trust(tmp_path, private)
    source = {
        "kind": "github",
        "url": "https://github.com/example/plugin",
        "ref": ref,
        "requested_ref": ref,
        "commit": "a" * 40,
    }
    staged = stage_archive(tmp_path, _archive(private), actor=7, source=source)
    state = activate_staged(tmp_path, staged["operation_id"], staged["digest"], 7, 0)
    assert state["installations"]["sample-plugin"]["source"] == source


@pytest.mark.parametrize("use_path", [False, True])
def test_signed_package_requires_trust_then_activates_exact_generation(
    tmp_path: Path, use_path: bool
) -> None:
    private = Ed25519PrivateKey.generate()
    data = _archive(private)
    body: bytes | Path = data
    if use_path:
        archive = tmp_path / "incoming.zip"
        archive.write_bytes(data)
        body = archive
    assert inspect_archive(tmp_path, body).reason == "publisher_not_trusted"
    _trust(tmp_path, private)
    assert inspect_archive(tmp_path, body).trusted
    operation = stage_archive(tmp_path, body, actor=7)
    assert stage_archive(tmp_path, body, actor=7)["operation_id"] == operation["operation_id"]
    state = activate_staged(tmp_path, operation["operation_id"], operation["digest"], 7, 0)
    assert state["generation"] == 1
    assert (
        activate_staged(tmp_path, operation["operation_id"], operation["digest"], 7, 0)[
            "generation"
        ]
        == 1
    )
    assert state["installations"]["sample-plugin"]["enabled"] is False
    assert managed_entry_points(tmp_path) == []
    snapshot = tmp_path / "disabled-snapshot"
    assert snapshot_packages(tmp_path, snapshot)
    assert (snapshot / "releases/sample-plugin" / operation["digest"] / "plugin.json").is_file()
    state = set_enabled(tmp_path, "sample-plugin", True, 7, 1)
    assert state["generation"] == 2
    assert set_enabled(tmp_path, "sample-plugin", True, 7, 2)["generation"] == 2
    try:
        assert managed_entry_points(tmp_path)[0].load() == 42
    finally:
        sys.modules.pop("sample_plugin_module", None)
        sys.path.remove(
            str(tmp_path / "releases" / "sample-plugin" / operation["digest"] / "backend")
        )
    with pytest.raises(PluginPackageError, match="generation_conflict"):
        set_enabled(tmp_path, "sample-plugin", False, 7, 1)
    assert read_state(tmp_path)["installations"]["sample-plugin"]["enabled"]
    state = remove_plugin(tmp_path, "sample-plugin", 7, 2)
    assert state["generation"] == 3
    assert "sample-plugin" not in state["installations"]
    assert (tmp_path / "releases" / "sample-plugin" / operation["digest"]).is_dir()
    assert remove_plugin(tmp_path, "sample-plugin", 7, 3)["generation"] == 3
    snapshot = tmp_path / "removed-snapshot"
    assert not snapshot_packages(tmp_path, snapshot)
    assert not snapshot.exists()


def test_portable_source_package_accepts_newer_core_revision(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("bot.plugins.packages._running_core_revision", lambda: "b" * 40)
    private = Ed25519PrivateKey.generate()
    with pytest.raises(PluginPackageError, match="incompatible_core_revision"):
        inspect_archive(tmp_path, _archive(private))

    compatibility: dict[str, object] = {
        "mode": "capabilities",
        "requires": {"support_connector": 1},
    }
    candidate = inspect_archive(tmp_path, _archive(private, core_compatibility=compatibility))
    assert candidate.manifest["core_revision"] == "a" * 40
    assert candidate.reason == "publisher_not_trusted"

    upgraded = inspect_archive(
        tmp_path,
        _archive(
            private,
            core_compatibility={"mode": "capabilities", "requires": {"support_connector": 2}},
        ),
    )
    assert upgraded.reason == "publisher_not_trusted"

    with pytest.raises(PluginPackageError, match="incompatible_core_capability"):
        inspect_archive(
            tmp_path,
            _archive(
                private,
                core_compatibility={"mode": "capabilities", "requires": {"support_connector": 4}},
            ),
        )
    with pytest.raises(PluginPackageError, match="portable_backend_requires_python_source"):
        inspect_archive(
            tmp_path,
            _archive(
                private,
                files={"backend/sample_plugin_module.so": b"native"},
                core_compatibility=compatibility,
            ),
        )


def test_archive_rejects_case_collisions_and_bad_signature(tmp_path: Path) -> None:
    private = Ed25519PrivateKey.generate()
    _trust(tmp_path, private)
    body = _archive(
        private,
        files={
            "backend/sample_plugin_module.py": b"loaded = 42\n",
            "backend/SAMPLE_plugin_module.py": b"loaded = 43\n",
        },
    )
    with pytest.raises(PluginPackageError, match="invalid_package_member"):
        inspect_archive(tmp_path, body)
    other = Ed25519PrivateKey.generate()
    with pytest.raises(PluginPackageError, match="invalid_package_signature"):
        inspect_archive(tmp_path, _archive(other))


def test_admin_assets_stay_inside_the_selected_frontend(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, symlink_support: None
) -> None:
    digest = "a" * 64
    installation = {"digest": digest, "enabled": False}
    state = {"installations": {"sample-plugin": installation}}
    monkeypatch.setattr(plugin_packages, "_require_admin_user_id", lambda _: 1)
    monkeypatch.setattr(plugin_packages, "package_root", lambda: tmp_path)
    monkeypatch.setattr(plugin_packages, "read_state", lambda _: state)
    release = tmp_path / "releases/sample-plugin" / digest
    assets = release / "frontend/assets"
    assets.mkdir(parents=True)
    data = b"sample"
    (assets / "preview.png").write_bytes(data)
    (assets / "unlisted.js").write_bytes(data)
    (release / "outside.js").write_bytes(data)
    (assets / "entry.js").symlink_to(release / "outside.js")
    manifest = {
        "frontend": {"preview": "assets/preview.png"},
        "files": {
            "frontend/assets/preview.png": hashlib.sha256(data).hexdigest(),
            "frontend/assets/entry.js": hashlib.sha256(data).hexdigest(),
        },
    }
    (release / "plugin.json").write_text(json.dumps(manifest), encoding="utf-8")

    async def fetch(path: str) -> int:
        request = make_mocked_request(
            "GET",
            f"/api/admin/plugins/assets/sample-plugin/{digest}/{path}",
            match_info={"plugin_id": "sample-plugin", "digest": digest, "path": path},
        )
        response: web.Response = await plugin_packages.admin_plugin_asset_route(request)
        return response.status

    assert asyncio.run(fetch("assets/preview.png")) == 200
    installation["enabled"] = True
    assert asyncio.run(fetch("assets/unlisted.js")) == 404
    assert asyncio.run(fetch("assets/entry.js")) == 404
    (assets / "entry.js").unlink()
    (assets / "entry.js").write_bytes(data)
    assert asyncio.run(fetch("assets/entry.js")) == 200
    (assets / "entry.js").write_bytes(b"changed")
    assert asyncio.run(fetch("assets/entry.js")) == 503


def test_hidden_runtime_section_requires_boolean_flag(tmp_path: Path) -> None:
    private = Ed25519PrivateKey.generate()
    files = {
        "backend/sample_plugin_module.py": b"loaded = 42\n",
        "frontend/entry.js": b"export function mountView() {}",
    }
    frontend: dict[str, object] = {
        "entry": "entry.js",
        "styles": [],
        "sections": [{"id": "legacy", "view": "legacy", "hideInNavigation": True}],
    }
    assert inspect_archive(tmp_path, _archive(private, files=files, frontend=frontend)).reason == (
        "publisher_not_trusted"
    )
    frontend["sections"] = [{"id": "legacy", "view": "legacy", "hideInNavigation": "true"}]
    with pytest.raises(PluginPackageError, match="invalid_frontend_manifest"):
        inspect_archive(tmp_path, _archive(private, files=files, frontend=frontend))


def test_image_package_bootstrap_is_idempotent_across_roles(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    private = Ed25519PrivateKey.generate()
    archive = tmp_path / "image-plugin.zip"
    archive.write_bytes(_archive(private))
    public = private.public_key().public_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PublicFormat.Raw,
    )
    public_path = tmp_path / "publisher.pub"
    public_path.write_text(base64.b64encode(public).decode(), encoding="ascii")
    monkeypatch.setenv("MINISHOP_BUNDLED_PLUGIN_ARCHIVE", str(archive))
    monkeypatch.setenv("MINISHOP_BUNDLED_PLUGIN_PUBLIC_KEY", str(public_path))
    bootstrap_image_package(tmp_path, "backend")
    assert read_state(tmp_path)["generation"] == 2
    bootstrap_image_package(tmp_path, "worker")
    bootstrap_image_package(tmp_path, "backend")
    assert read_state(tmp_path)["generation"] == 2
    archive.write_bytes(
        _archive(private, files={"backend/sample_plugin_module.py": b"loaded = 43\n"})
    )
    bootstrap_image_package(tmp_path, "backend")
    assert read_state(tmp_path)["generation"] == 3
    assert read_state(tmp_path)["installations"]["sample-plugin"]["enabled"] is True
    bootstrap_image_package(tmp_path, "worker")
    state = set_enabled(tmp_path, "sample-plugin", False, actor=7, generation=3)
    assert state["generation"] == 4
    bootstrap_image_package(tmp_path, "backend")
    bootstrap_image_package(tmp_path, "worker")
    assert read_state(tmp_path)["installations"]["sample-plugin"]["enabled"] is False


@pytest.mark.parametrize("first_role", ["backend", "worker"])
@pytest.mark.parametrize("enabled", [True, False])
def test_image_package_restores_omitted_release_without_reinstalling(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, first_role: str, enabled: bool
) -> None:
    private = Ed25519PrivateKey.generate()
    archive = tmp_path / "image.zip"
    archive.write_bytes(_archive(private))
    key = tmp_path / "publisher.pub"
    key.write_bytes(base64.b64encode(private.public_key().public_bytes_raw()))
    monkeypatch.setenv("MINISHOP_BUNDLED_PLUGIN_ARCHIVE", str(archive))
    monkeypatch.setenv("MINISHOP_BUNDLED_PLUGIN_PUBLIC_KEY", str(key))
    bootstrap_image_package(tmp_path, "backend")
    if not enabled:
        set_enabled(tmp_path, "sample-plugin", False, actor=7, generation=2)
    state = read_state(tmp_path)
    release = (
        tmp_path / "releases/sample-plugin" / state["installations"]["sample-plugin"]["digest"]
    )
    shutil.rmtree(release.parent)

    bootstrap_image_package(tmp_path, first_role)
    assert (release / "backend/sample_plugin_module.py").read_bytes() == b"loaded = 42\n"
    assert (release / "signatures/ed25519.sig").is_file()
    monkeypatch.setattr(sys, "path", sys.path.copy())
    assert bool(managed_entry_points(tmp_path)) is enabled
    assert read_state(tmp_path) == state


def test_existing_image_releases_are_pruned_only_after_both_roles_start(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    private = Ed25519PrivateKey.generate()
    archive = tmp_path / "image.zip"
    key = tmp_path / "publisher.pub"
    key.write_bytes(base64.b64encode(private.public_key().public_bytes_raw()))
    monkeypatch.setenv("MINISHOP_BUNDLED_PLUGIN_ARCHIVE", str(archive))
    monkeypatch.setenv("MINISHOP_BUNDLED_PLUGIN_PUBLIC_KEY", str(key))
    releases = tmp_path / "releases/sample-plugin"
    versions = [
        _archive(private, files={"backend/sample_plugin_module.py": f"loaded = {n}\n".encode()})
        for n in range(4)
    ]
    paths = [releases / hashlib.sha256(body).hexdigest() for body in versions]
    for body in versions:
        archive.write_bytes(body)
        bootstrap_image_package(tmp_path, "backend")
    # A downgrade and a repeated start must use the installation journal, not mtimes.
    archive.write_bytes(versions[1])
    bootstrap_image_package(tmp_path, "backend")
    bootstrap_image_package(tmp_path, "backend")
    bootstrap_image_package(tmp_path, "worker")
    generation = read_state(tmp_path)["generation"]
    mark_generation(tmp_path, generation, prepared=True)
    observe_role(tmp_path, "backend", generation, "active")
    observe_role(tmp_path, "worker", generation, "safe_mode")
    observe_role(tmp_path, "worker", generation - 1, "active")
    assert all(path.is_dir() for path in paths)
    unknown = releases / ("f" * 64)
    unknown.mkdir()
    observe_role(tmp_path, "worker", generation, "active")
    assert set(releases.iterdir()) == {paths[1], paths[3], unknown}
    observe_role(tmp_path, "backend", generation, "active")
    assert read_state(tmp_path)["generation"] == generation
    assert set(releases.iterdir()) == {paths[1], paths[3], unknown}
    archive.write_bytes(versions[0])
    bootstrap_image_package(tmp_path, "backend")
    mark_generation(tmp_path, generation + 1, prepared=True)
    observe_role(tmp_path, "worker", generation + 1, "active")
    observe_role(tmp_path, "backend", generation + 1, "active")
    assert (paths[0] / "backend/sample_plugin_module.py").read_bytes() == b"loaded = 0\n"
    assert set(releases.iterdir()) == {paths[0], paths[1], unknown}


def test_disabled_package_retention_retries_detached_release_and_skips_links(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    private = Ed25519PrivateKey.generate()
    _trust(tmp_path, private)
    releases = tmp_path / "releases/sample-plugin"
    paths = []
    for generation in range(4):
        body = _archive(
            private, files={"backend/sample_plugin_module.py": f"loaded = {generation}\n".encode()}
        )
        staged = stage_archive(tmp_path, body, actor=7)
        activate_staged(tmp_path, staged["operation_id"], staged["digest"], 7, generation)
        paths.append(releases / staged["digest"])
    outside = tmp_path / "outside"
    paths[0].rename(outside)
    try:
        paths[0].symlink_to(outside, target_is_directory=True)
    except OSError:
        pytest.skip("Directory symlinks are unavailable")
    mark_generation(tmp_path, 4, prepared=True)
    observe_role(tmp_path, "backend", 4, "active")
    with monkeypatch.context() as patch:

        def busy(path: Path) -> None:
            raise PermissionError(path)

        patch.setattr("bot.plugins.package_retention.shutil.rmtree", busy)
        observe_role(tmp_path, "worker", 4, "active")
    assert not paths[1].exists()
    assert (releases / f".retired-{paths[1].name}").is_dir()
    observe_role(tmp_path, "worker", 4, "active")
    assert set(releases.iterdir()) == {paths[0], paths[2], paths[3]}
    assert paths[0].is_symlink() and (outside / "plugin.json").is_file()
    assert read_state(tmp_path)["installations"]["sample-plugin"]["status"] == "disabled"


def test_image_package_rejects_invalid_signature_before_pinning_publisher(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    private = Ed25519PrivateKey.generate()
    archive_path = tmp_path / "image-plugin.zip"
    with (
        zipfile.ZipFile(io.BytesIO(_archive(private))) as signed,
        zipfile.ZipFile(archive_path, "w") as corrupted,
    ):
        for name in signed.namelist():
            contents = signed.read(name)
            if name == "signatures/ed25519.sig":
                contents = bytes(64)
            corrupted.writestr(name, contents)
    public_key = tmp_path / "publisher.pub"
    public_key.write_text(
        base64.b64encode(private.public_key().public_bytes_raw()).decode(), "ascii"
    )
    root = tmp_path / "store"
    monkeypatch.setenv("MINISHOP_BUNDLED_PLUGIN_ARCHIVE", str(archive_path))
    monkeypatch.setenv("MINISHOP_BUNDLED_PLUGIN_PUBLIC_KEY", str(public_key))

    with pytest.raises(PluginPackageError, match="invalid_package_signature"):
        bootstrap_image_package(root, "backend")

    assert not (root / "trusted-publishers.json").exists()
    assert read_state(root)["generation"] == 0


def test_one_shot_migrate_selects_image_package_before_plugin_discovery(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import main_migrate

    private = Ed25519PrivateKey.generate()
    archive = tmp_path / "image-plugin.zip"
    archive.write_bytes(_archive(private))
    public = private.public_key().public_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PublicFormat.Raw,
    )
    public_path = tmp_path / "publisher.pub"
    public_path.write_text(base64.b64encode(public).decode(), encoding="ascii")
    monkeypatch.setenv("MINISHOP_PLUGIN_STORE", str(tmp_path))
    monkeypatch.setenv("MINISHOP_BUNDLED_PLUGIN_ARCHIVE", str(archive))
    monkeypatch.setenv("MINISHOP_BUNDLED_PLUGIN_PUBLIC_KEY", str(public_path))
    bootstrap_image_package(tmp_path, "backend")
    previous = read_state(tmp_path)["installations"]["sample-plugin"]["digest"]
    archive.write_bytes(
        _archive(private, files={"backend/sample_plugin_module.py": b"loaded = 43\n"})
    )

    settings = object()
    session_factory = object()
    monkeypatch.setattr(main_migrate, "get_settings", lambda: settings)
    monkeypatch.setattr(main_migrate, "init_db_connection", lambda _: session_factory)

    async def inspect_before_database_migration(
        actual_settings: object, actual_factory: object
    ) -> None:
        assert actual_settings is settings
        assert actual_factory is session_factory
        assert managed_entry_points(tmp_path)[0].load() == 43

    monkeypatch.setattr(main_migrate, "init_db", inspect_before_database_migration)
    try:
        current = read_state(tmp_path)["generation"]
        mark_generation(tmp_path, current, prepared=False, error="incompatible_core_revision")
        asyncio.run(main_migrate.main())
        state = read_state(tmp_path)
        assert state["installations"]["sample-plugin"]["digest"] != previous
        assert state["prepared_generation"] == state["generation"]
        assert "failed_generation" not in state
        assert "failure" not in state
        mark_generation(tmp_path, state["generation"], prepared=False, error="previous_attempt")
        asyncio.run(main_migrate.main())
        recovered = read_state(tmp_path)
        assert recovered["prepared_generation"] == recovered["generation"]
        assert "failed_generation" not in recovered
        assert "failure" not in recovered
    finally:
        sys.modules.pop("sample_plugin_module", None)
        for entry in read_state(tmp_path)["installations"].values():
            backend = str(tmp_path / "releases" / "sample-plugin" / entry["digest"] / "backend")
            if backend in sys.path:
                sys.path.remove(backend)
