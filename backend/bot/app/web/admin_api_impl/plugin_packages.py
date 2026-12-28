"""Administrative package installation and runtime asset routes."""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import mimetypes
import tempfile
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from aiohttp import BodyPartReader, web
from anyio import open_file

from bot.app.web.route_contracts import (
    BINARY_RESPONSE_SCHEMA,
    JSON_ARRAY_SCHEMA,
    JSON_OBJECT_SCHEMA,
    RouteContract,
    ok_envelope_with,
    register_contract,
)
from bot.app.web.webapp.assets_static import _gzip_body_cached, _request_accepts_encoding
from bot.app.web.webapp.assets_theme import (
    _not_modified_response,
    _request_etag_matches,
)
from bot.plugins.packages import (
    MAX_ARCHIVE_BYTES,
    PluginPackageError,
    activate_staged,
    inspect_archive,
    package_root,
    read_frontend_asset,
    read_state,
    remove_plugin,
    set_enabled,
    stage_archive,
    trust_publisher,
)
from bot.plugins.shipped import release_directory
from bot.plugins.sources import (
    check_ready_package_release,
    fetch_ready_package,
    release_version,
    repository_tracking_ref,
)
from config.theme_packages.css import THEME_CSS_LAYERS_QUERY, layered_asset

from .auth import _require_admin_user_id
from .common import _error, _ok

logger = logging.getLogger(__name__)
_PLUGIN_ACTOR = web.RequestKey("plugin_actor", int)


async def _json(request: web.Request) -> dict[str, Any]:
    if request.content_length and request.content_length > 4096:
        raise PluginPackageError("request_too_large", status=413)
    try:
        value = await request.json()
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise PluginPackageError("invalid_request") from exc
    if not isinstance(value, dict):
        raise PluginPackageError("invalid_request")
    return value


@asynccontextmanager
async def _archive(request: web.Request) -> AsyncIterator[Path]:
    if request.content_length and request.content_length > MAX_ARCHIVE_BYTES + 65536:
        raise PluginPackageError("archive_too_large", status=413)
    try:
        reader = await request.multipart()
        part = await reader.next()
    except (ValueError, AssertionError) as exc:
        raise PluginPackageError("archive_file_required") from exc
    if not isinstance(part, BodyPartReader) or part.name != "file":
        raise PluginPackageError("archive_file_required")
    with tempfile.TemporaryDirectory(prefix="minishop-plugin-") as directory:
        archive = Path(directory) / "package.zip"
        size = 0
        async with asyncio.timeout(600), await open_file(archive, "wb") as stream:
            while chunk := await part.read_chunk(256 * 1024):
                size += len(chunk)
                if size > MAX_ARCHIVE_BYTES:
                    raise PluginPackageError("archive_too_large", status=413)
                await stream.write(chunk)
            if await reader.next() is not None:
                raise PluginPackageError("one_archive_required")
        yield archive


def guarded(handler: Any) -> Any:
    async def wrapper(request: web.Request) -> web.Response:
        actor = _require_admin_user_id(request)
        request[_PLUGIN_ACTOR] = actor
        try:
            return await handler(request)
        except PluginPackageError as exc:
            return _error(exc.status, exc.code)
        except (OSError, KeyError):
            logger.exception("Plugin package storage operation failed")
            return _error(503, "plugin_storage_unavailable")

    wrapper.__name__ = handler.__name__
    return wrapper


# The points of older plugins and the screens they stand on (OLDER_POINTS of the Mini App).
_OLDER_POINTS = {
    "user.subscription.actions": "home",
    "user.profile.actions": "settings",
    "user.install.blocks": "install",
}


def _user_blocks(plugin_id: str, frontend: Any) -> list[dict[str, Any]]:
    """The blocks a plugin puts on the cabinet's screens, for the theme editor, which moves
    and hides them: ``plugin.<plugin>.<view>`` once for a screen, on however many points."""
    user = frontend.get("user") if isinstance(frontend, dict) else None
    slots = user.get("slots") if isinstance(user, dict) else None
    out: dict[tuple[str, str], dict[str, Any]] = {}
    for slot in slots if isinstance(slots, list) else []:
        target = str(slot.get("target") or "") if isinstance(slot, dict) else ""
        if not target.startswith("user."):
            continue
        screen = _OLDER_POINTS.get(target) or target.split(".")[1]
        block = f"plugin.{plugin_id}.{slot.get('view')}"
        label = str(slot.get("label") or slot.get("view"))
        entry: dict[str, Any] = {"block": block, "screen": screen, "label": label, "target": target}
        entry["placement"] = str(slot.get("placement") or "after")
        entry["order"] = order if isinstance(order := slot.get("order"), int) else 100
        out.setdefault((screen, block), entry)
    return list(out.values())


def _user_pages(plugin_id: str, frontend: Any) -> list[dict[str, str]]:
    """The pages a plugin puts in the cabinet's menu, for the theme editor's order of
    its items: ``<plugin>:<page>`` as the Mini App names them, with their label."""
    user = frontend.get("user") if isinstance(frontend, dict) else None
    pages = user.get("pages") if isinstance(user, dict) else None
    out: list[dict[str, str]] = []
    for page in pages if isinstance(pages, list) else []:
        if not isinstance(page, dict) or page.get("navigation", "primary") != "primary":
            continue
        page_id, label = page.get("id"), page.get("label")
        if isinstance(page_id, str) and page_id:
            out.append(
                {"id": f"{plugin_id}:{page_id}", "label": label if isinstance(label, str) else ""}
            )
    return out


def _appearance_events(plugin_id: str, frontend: Any) -> list[dict[str, str]]:
    """Events the plugin signals to the cabinet's look, for the theme editor's effects:
    ``<plugin>.<event>`` as a theme's ``when`` names them, with their label."""
    user = frontend.get("user") if isinstance(frontend, dict) else None
    events = user.get("appearance_events") if isinstance(user, dict) else None
    out: list[dict[str, str]] = []
    for event in events if isinstance(events, list) else []:
        if isinstance(event, dict) and isinstance(event.get("id"), str):
            label = event.get("label")
            out.append(
                {
                    "id": f"{plugin_id}.{event['id']}",
                    "label": label if isinstance(label, str) else event["id"],
                    "i18nKey": str(event.get("i18nKey") or ""),
                }
            )
    return out


@guarded
async def admin_plugin_packages_route(request: web.Request) -> web.Response:
    root = package_root()
    state = await asyncio.to_thread(read_state, root)
    installations = {}
    for plugin_id, installation in state["installations"].items():
        summary = dict(installation)
        source = summary.get("source")
        if isinstance(source, dict) and source.get("kind") in {"github", "gitlab"}:
            summary["source"] = {**source, "ref": repository_tracking_ref(source)}
        try:
            release = release_directory(root, plugin_id, installation["digest"])
            manifest = json.loads((release / "plugin.json").read_text(encoding="utf-8"))
            name = manifest.get("name")
            description = manifest.get("description")
            summary["name"] = name[:80] if isinstance(name, str) else plugin_id
            summary["description"] = description[:240] if isinstance(description, str) else ""
            frontend = manifest.get("frontend")
            summary["user_blocks"] = _user_blocks(plugin_id, frontend)
            summary["user_pages"] = _user_pages(plugin_id, frontend)
            summary["appearance_events"] = _appearance_events(plugin_id, frontend)
            preview = frontend.get("preview") if isinstance(frontend, dict) else None
            if isinstance(preview, str) and f"frontend/{preview}" in manifest.get("files", {}):
                summary["preview_url"] = (
                    f"/api/admin/plugins/assets/{plugin_id}/{installation['digest']}/{preview}"
                )
        except (OSError, ValueError, TypeError, KeyError):
            logger.warning("Plugin package metadata unavailable for %s", plugin_id)
        installations[plugin_id] = summary
    from importlib import metadata

    bundled = [
        {"id": point.name, "source": "image", "status": "active"}
        for point in metadata.entry_points(group="minishop.plugins")
    ]
    return _ok(
        {
            "generation": state["generation"],
            "installations": installations,
            "operations": state.get("operations", []),
            "bundled": bundled,
            "observations": state.get("observations", {}),
            "failed_generation": state.get("failed_generation"),
            "failure": state.get("failure", ""),
        }
    )


_update_cache: dict[tuple[str, str, str], tuple[float, bool]] = {}


@guarded
async def admin_plugin_updates_route(request: web.Request) -> web.Response:
    """Bounded, optional checks for public repository packages only."""
    state = await asyncio.to_thread(read_state, package_root())
    now = asyncio.get_running_loop().time()
    semaphore = asyncio.Semaphore(3)

    async def check(plugin_id: str, installation: dict[str, Any]) -> tuple[str, bool]:
        source = installation.get("source")
        if not isinstance(source, dict):
            return plugin_id, False
        if source.get("kind") not in {"github", "gitlab"}:
            return plugin_id, False
        url, ref, installed_digest = (
            source.get("url"),
            repository_tracking_ref(source),
            source.get("sha256"),
        )
        if not (
            isinstance(url, str)
            and url
            and isinstance(ref, str)
            and isinstance(installed_digest, str)
            and installed_digest
        ):
            return plugin_id, False
        key = (url, ref, installed_digest + ":" + str(installation.get("version", "")))
        cached = _update_cache.get(key)
        if cached and cached[0] > now:
            return plugin_id, cached[1]
        async with semaphore:
            try:
                remote_digest, remote_version = await check_ready_package_release(url, ref)
            except PluginPackageError:
                return plugin_id, False
            installed_version = release_version(installation.get("version"))
            available = bool(
                remote_digest != installed_digest
                and remote_version is not None
                and installed_version is not None
                and remote_version > installed_version
            )
            if len(_update_cache) >= 256:
                _update_cache.clear()
            _update_cache[key] = (now + 600, available)
            return plugin_id, available

    updates = dict(
        await asyncio.gather(
            *(check(id, item) for id, item in list(state["installations"].items())[:12])
        )
    )
    return _ok({"updates": updates})


@guarded
async def admin_plugin_preview_route(request: web.Request) -> web.Response:
    async with _archive(request) as archive:
        result = await asyncio.to_thread(inspect_archive, package_root(), archive)
    return _ok(result.public())


@guarded
async def admin_plugin_stage_route(request: web.Request) -> web.Response:
    async with _archive(request) as archive:
        result = await asyncio.to_thread(
            stage_archive, package_root(), archive, request[_PLUGIN_ACTOR]
        )
    return _ok(result)


@asynccontextmanager
async def _repository_candidate(
    request: web.Request, *, pinned: bool = False
) -> AsyncIterator[tuple[Path, dict[str, str]]]:
    body = await _json(request)
    url = body.get("url")
    ref = body.get("ref", "")
    commit = body.get("commit", "") if pinned else ""
    if not isinstance(url, str) or not isinstance(ref, str) or not isinstance(commit, str):
        raise PluginPackageError("invalid_request")
    with tempfile.TemporaryDirectory(prefix="minishop-plugin-") as directory:
        archive = Path(directory) / "package.zip"
        source = await fetch_ready_package(url, archive, ref, commit=commit)
        yield archive, source


@guarded
async def admin_plugin_repository_preview_route(request: web.Request) -> web.Response:
    async with _repository_candidate(request) as (archive, source):
        result = await asyncio.to_thread(inspect_archive, package_root(), archive)
    return _ok({**result.public(), "source": source})


@guarded
async def admin_plugin_repository_stage_route(request: web.Request) -> web.Response:
    async with _repository_candidate(request, pinned=True) as (archive, source):
        result = await asyncio.to_thread(
            stage_archive, package_root(), archive, request[_PLUGIN_ACTOR], source
        )
    return _ok({**result, "source": source})


@guarded
async def admin_plugin_trust_route(request: web.Request) -> web.Response:
    body = await _json(request)
    publisher = body.get("publisher")
    public_key = body.get("public_key")
    fingerprint = body.get("fingerprint")
    if not all(isinstance(value, str) for value in (publisher, public_key, fingerprint)):
        raise PluginPackageError("invalid_request")
    result = await asyncio.to_thread(
        trust_publisher, package_root(), publisher, public_key, fingerprint
    )
    return _ok({"fingerprint": result})


@guarded
async def admin_plugin_install_route(request: web.Request) -> web.Response:
    body = await _json(request)
    operation_id = body.get("operation_id")
    digest = body.get("digest")
    generation = body.get("generation")
    if (
        not isinstance(operation_id, str)
        or not isinstance(digest, str)
        or not isinstance(generation, int)
    ):
        raise PluginPackageError("invalid_request")
    state = await asyncio.to_thread(
        activate_staged, package_root(), operation_id, digest, request[_PLUGIN_ACTOR], generation
    )
    return _ok(state)


@guarded
async def admin_plugin_enabled_route(request: web.Request) -> web.Response:
    body = await _json(request)
    enabled = body.get("enabled")
    generation = body.get("generation")
    if not isinstance(enabled, bool) or not isinstance(generation, int):
        raise PluginPackageError("invalid_request")
    state = await asyncio.to_thread(
        set_enabled,
        package_root(),
        request.match_info["plugin_id"],
        enabled,
        request[_PLUGIN_ACTOR],
        generation,
    )
    return _ok(state)


@guarded
async def admin_plugin_remove_route(request: web.Request) -> web.Response:
    body = await _json(request)
    generation = body.get("generation")
    if not isinstance(generation, int):
        raise PluginPackageError("invalid_request")
    state = await asyncio.to_thread(
        remove_plugin,
        package_root(),
        request.match_info["plugin_id"],
        request[_PLUGIN_ACTOR],
        generation,
    )
    return _ok(state)


def _active_frontends(root: Path) -> tuple[int, list[dict[str, Any]]]:
    state = read_state(root)
    generation = state["generation"]
    if not all(
        state.get("observations", {}).get(role) == {"generation": generation, "status": "active"}
        for role in ("backend", "worker")
    ):
        return generation, []
    entries: list[dict[str, Any]] = []
    for plugin_id, installation in state["installations"].items():
        if not installation["enabled"]:
            continue
        release = release_directory(root, plugin_id, installation["digest"])
        manifest = json.loads((release / "plugin.json").read_text(encoding="utf-8"))
        frontend = manifest.get("frontend")
        if not isinstance(frontend, dict):
            continue
        if not frontend.get("entry"):
            continue
        entries.append(
            {
                "id": plugin_id,
                "digest": installation["digest"],
                "sections": frontend.get("sections", []),
                "section_groups": frontend.get("section_groups", []),
                "section_tabs": frontend.get("section_tabs", []),
                "slots": frontend.get("slots", []),
                "user_panels": frontend.get("user_panels", []),
                "settings_tabs": frontend.get("settings_tabs", []),
                "styles": [
                    f"/api/admin/plugins/assets/{plugin_id}/{installation['digest']}/{style}"
                    f"?{THEME_CSS_LAYERS_QUERY}"
                    for style in frontend.get("styles", [])
                ],
                "entry": (
                    f"/api/admin/plugins/assets/{plugin_id}/"
                    f"{installation['digest']}/{frontend['entry']}"
                ),
            }
        )
    return generation, entries


@guarded
async def admin_plugin_runtime_route(request: web.Request) -> web.Response:
    generation, entries = await asyncio.to_thread(_active_frontends, package_root())
    return _ok({"generation": generation, "plugins": entries})


@guarded
async def admin_plugin_asset_route(request: web.Request) -> web.Response:
    plugin_id = request.match_info["plugin_id"]
    digest = request.match_info["digest"]
    relative = request.match_info["path"]
    state = await asyncio.to_thread(read_state, package_root())
    installation = state["installations"].get(plugin_id)
    if not installation or installation["digest"] != digest:
        raise PluginPackageError("plugin_asset_unavailable", status=404)
    release = release_directory(package_root(), plugin_id, digest)
    manifest = json.loads(
        await asyncio.to_thread((release / "plugin.json").read_text, encoding="utf-8")
    )
    expected_digest = manifest["files"].get(f"frontend/{relative}")
    if expected_digest is None:
        raise PluginPackageError("plugin_asset_unavailable", status=404)
    frontend = manifest.get("frontend")
    content_type = mimetypes.guess_type(relative)[0] or "application/octet-stream"
    is_raster_preview = (
        isinstance(frontend, dict)
        and frontend.get("preview") == relative
        and content_type in {"image/avif", "image/gif", "image/jpeg", "image/png", "image/webp"}
    )
    if not installation["enabled"] and not is_raster_preview:
        raise PluginPackageError("plugin_asset_unavailable", status=404)
    data = await asyncio.to_thread(read_frontend_asset, release, relative)
    if data is None:
        raise PluginPackageError("plugin_asset_unavailable", status=404)
    if hashlib.sha256(data).hexdigest() != expected_digest:
        raise PluginPackageError("plugin_asset_corrupt", status=503)
    # A style sheet is served in the core's cascade layer (core.base); its address
    # (?layers=1) and tag differ from the copy cached before the layers.
    styled = relative.lower().endswith(".css")
    cache_control = "private, immutable, max-age=31536000"
    etag = f'"{expected_digest}-layered"' if styled else f'"{expected_digest}"'
    if _request_etag_matches(request, etag):
        return _not_modified_response(
            cache_control=cache_control,
            etag=etag,
            vary="Accept-Encoding",
        )
    if styled:
        data = await asyncio.to_thread(layered_asset, data)
    compressible = content_type.startswith("text/") or content_type in {
        "application/javascript",
        "application/json",
        "application/xml",
    }
    response_body = data
    if compressible and _request_accepts_encoding(request, "gzip"):
        response_body = await asyncio.to_thread(
            _gzip_body_cached,
            f"plugin:{plugin_id}:{digest}:{relative}:{etag}",
            data,
        )
    response = web.Response(body=response_body, content_type=content_type)
    if response_body is not data:
        response.headers["Content-Encoding"] = "gzip"
        response.headers["Vary"] = "Accept-Encoding"
    response.headers["Cache-Control"] = cache_control
    response.headers["ETag"] = etag
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


def setup_plugin_packages(router: web.UrlDispatcher) -> None:
    from .extension_admin import setup_extension_admin

    setup_extension_admin(router)
    router.add_get("/api/admin/plugins", admin_plugin_packages_route)
    router.add_get("/api/admin/plugins/updates", admin_plugin_updates_route)
    router.add_post("/api/admin/plugins/preview", admin_plugin_preview_route)
    router.add_post("/api/admin/plugins/stage", admin_plugin_stage_route)
    router.add_post("/api/admin/plugins/repository/preview", admin_plugin_repository_preview_route)
    router.add_post("/api/admin/plugins/repository/stage", admin_plugin_repository_stage_route)
    router.add_post("/api/admin/plugins/trust", admin_plugin_trust_route)
    router.add_post("/api/admin/plugins/install", admin_plugin_install_route)
    router.add_post("/api/admin/plugins/{plugin_id}/enabled", admin_plugin_enabled_route)
    router.add_post("/api/admin/plugins/{plugin_id}/remove", admin_plugin_remove_route)
    router.add_get("/api/admin/plugins/runtime", admin_plugin_runtime_route)
    router.add_get(
        "/api/admin/plugins/assets/{plugin_id}/{digest}/{path:.+}", admin_plugin_asset_route
    )


register_contract(
    "admin_plugin_packages_route",
    RouteContract(
        response_schema=ok_envelope_with(
            {
                "generation": {"type": "integer"},
                "installations": JSON_OBJECT_SCHEMA,
                "operations": JSON_ARRAY_SCHEMA,
                "bundled": JSON_ARRAY_SCHEMA,
                "observations": JSON_OBJECT_SCHEMA,
                "failed_generation": {"type": ["integer", "null"]},
                "failure": {"type": "string"},
            }
        )
    ),
)
register_contract(
    "admin_plugin_updates_route",
    RouteContract(response_schema=ok_envelope_with({"updates": JSON_OBJECT_SCHEMA})),
)
for _name in ("admin_plugin_preview_route", "admin_plugin_stage_route"):
    register_contract(
        _name,
        RouteContract(
            request_content={
                "multipart/form-data": {
                    "type": "object",
                    "required": ["file"],
                    "properties": {"file": BINARY_RESPONSE_SCHEMA},
                }
            },
            response_schema=ok_envelope_with(
                {
                    "digest": {"type": "string"},
                    "manifest": JSON_OBJECT_SCHEMA,
                    "trusted": {"type": "boolean"},
                    "trust_reason": {"type": "string"},
                    "operation_id": {"type": "string"},
                },
                required=["digest", "manifest", "trusted", "trust_reason"],
            ),
        ),
    )
for _name in ("admin_plugin_repository_preview_route", "admin_plugin_repository_stage_route"):
    register_contract(
        _name,
        RouteContract(
            request_schema={
                "type": "object",
                "properties": {
                    "url": {"type": "string"},
                    "ref": {"type": "string"},
                    **(
                        {"commit": {"type": "string", "pattern": "^([0-9a-f]{40})?$"}}
                        if _name == "admin_plugin_repository_stage_route"
                        else {}
                    ),
                },
                "required": ["url"],
                "additionalProperties": False,
            },
            response_schema=ok_envelope_with(
                {
                    "digest": {"type": "string"},
                    "manifest": JSON_OBJECT_SCHEMA,
                    "trusted": {"type": "boolean"},
                    "trust_reason": {"type": "string"},
                    "source": JSON_OBJECT_SCHEMA,
                    "operation_id": {"type": "string"},
                },
                required=["digest", "manifest", "trusted", "trust_reason", "source"],
            ),
        ),
    )
for _name in (
    "admin_plugin_trust_route",
    "admin_plugin_install_route",
    "admin_plugin_enabled_route",
    "admin_plugin_remove_route",
):
    register_contract(
        _name,
        RouteContract(
            request_schema=JSON_OBJECT_SCHEMA,
            response_schema=ok_envelope_with({"generation": {"type": "integer"}}, required=[]),
        ),
    )
register_contract(
    "admin_plugin_runtime_route",
    RouteContract(
        response_schema=ok_envelope_with(
            {
                "generation": {"type": "integer"},
                "plugins": JSON_ARRAY_SCHEMA,
            }
        )
    ),
)
register_contract(
    "admin_plugin_asset_route",
    RouteContract(
        response_schema=BINARY_RESPONSE_SCHEMA, response_content_type="application/octet-stream"
    ),
)
