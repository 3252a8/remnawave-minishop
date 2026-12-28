"""Authenticated package lifecycle; downloads never execute repository code."""

from __future__ import annotations

import asyncio
import functools
import logging
from collections.abc import Awaitable, Callable
from pathlib import Path

from aiohttp import web
from aiohttp.multipart import BodyPartReader
from pydantic import BaseModel, ValidationError

from bot.app.web.context import get_session_factory, get_settings
from bot.app.web.request_parsing import parse_body_or_400
from bot.app.web.route_contracts import (
    BINARY_RESPONSE_SCHEMA,
    RouteContract,
    ok_envelope_for,
    register_contract,
)
from bot.app.web.webapp.cache_helpers import refresh_webapp_runtime_after_settings_change
from bot.services.checkout_layout_store import invalidate_active_layout_cache
from bot.services.checkout_layout_theme import install_theme_layouts
from bot.services.checkout_theme_files import TEMPLATES_FOLDER
from bot.utils.app_version import resolve_app_version
from config.theme_packages.compat_models import CompatReport
from config.theme_packages.compat_store import annotate_library, theme_report
from config.theme_packages.models import (
    MAX_ARCHIVE,
    EffectsRequest,
    ExportRequest,
    ImportOut,
    InstallRequest,
    LibraryOut,
    MutationOut,
    MutationRequest,
    PackageError,
    PreviewUploadOut,
    RepositoryRequest,
    ThemeSource,
)
from config.theme_packages.operations import (
    cancel_import,
    create_import,
    export_themes,
    fail_import,
    get_import,
    inspect_import,
    install_import,
    remove_theme,
    rollback_theme,
)
from config.theme_packages.owner_look import (
    ThemeLookOut,
    ThemeLookRequest,
    read_look,
    save_look,
)
from config.theme_packages.preview_storage import MAX_PREVIEW_BYTES, save_preview
from config.theme_packages.providers import fetch_repository, repository_parts
from config.theme_packages.registry import library, read_registry
from config.webapp_themes_config import WebappThemesConfig, resolved_webapp_themes_catalog

from .auth import _require_admin_user_id
from .common import _error, _ok
from .theme_files import InstallOut, RefusedThemeFile, files_for_export, install_theme_files

logger = logging.getLogger(__name__)
_JOBS = web.AppKey("theme_import_jobs", set[asyncio.Task[None]])
Handler = Callable[[web.Request], Awaitable[web.Response]]


def package_route(handler: Handler) -> Handler:
    @functools.wraps(handler)
    async def guarded(request: web.Request) -> web.Response:
        _require_admin_user_id(request)
        try:
            return await handler(request)
        except PackageError as exc:
            return _error(exc.status, exc.code)
        except OSError:
            logger.exception("Theme library storage operation failed")
            return _error(503, "theme_storage_unavailable")
        except ValidationError:
            # A theme on the server this version cannot read (a folder changed by hand).
            logger.exception("Theme settings could not be read")
            return _error(409, "invalid_theme_settings")

    return guarded


def root_for(request: web.Request) -> Path:
    return Path(get_settings(request).WEBAPP_THEMES_DIR).expanduser()


def catalog_for(request: web.Request) -> WebappThemesConfig:
    settings = get_settings(request)
    return resolved_webapp_themes_catalog(
        primary_accent=settings.WEBAPP_PRIMARY_COLOR or "#00fe7a",
        env_default_theme=settings.WEBAPP_DEFAULT_THEME,
        theme_dir=settings.WEBAPP_THEMES_DIR,
    )


def _library_with_compat(root: Path, catalog: WebappThemesConfig) -> LibraryOut:
    return annotate_library(root, library(root, catalog), core_version=resolve_app_version())


@package_route
async def admin_theme_library_route(request: web.Request) -> web.Response:
    result = await asyncio.to_thread(_library_with_compat, root_for(request), catalog_for(request))
    return _ok(result.model_dump(mode="json"))


@package_route
async def admin_theme_compat_route(request: web.Request) -> web.Response:
    key = request.match_info["key"]
    if not any(theme.key == key for theme in catalog_for(request).themes):
        raise PackageError("theme_not_found", key, 404)
    report = await asyncio.to_thread(
        theme_report, root_for(request), key, core_version=resolve_app_version()
    )
    return _ok(report.model_dump(mode="json"))


async def read_archive(request: web.Request) -> tuple[bytes, str]:
    if request.content_length and request.content_length > MAX_ARCHIVE + 65536:
        raise PackageError("archive_too_large", status=413)
    reader = await request.multipart()
    part = await reader.next()
    if not isinstance(part, BodyPartReader) or part.name != "file" or not part.filename:
        raise PackageError("archive_file_required")
    name = Path(part.filename.replace("\\", "/")).name[:120]
    if not name.lower().endswith(".zip"):
        raise PackageError("zip_required")
    content = bytearray()
    async with asyncio.timeout(60):
        while chunk := await part.read_chunk(64 * 1024):
            content.extend(chunk)
            if len(content) > MAX_ARCHIVE:
                raise PackageError("archive_too_large", status=413)
        if await reader.next() is not None:
            raise PackageError("one_archive_required")
    return bytes(content), name


async def repository_job(
    root: Path, actor: int, operation_id: str, body: RepositoryRequest
) -> None:
    record = await asyncio.to_thread(get_import, root, operation_id, actor)
    try:
        async with asyncio.timeout(90):
            archive, record.source = await fetch_repository(body)
        await asyncio.to_thread(inspect_import, root, record, archive)
    except PackageError as exc:
        await asyncio.to_thread(fail_import, root, record, exc)
    except (OSError, TimeoutError):
        await asyncio.to_thread(fail_import, root, record, PackageError("repository_unavailable"))
    except asyncio.CancelledError:
        await asyncio.to_thread(fail_import, root, record, PackageError("import_interrupted"))
        raise
    except Exception:
        logger.exception("Theme repository import failed")
        await asyncio.to_thread(fail_import, root, record, PackageError("import_failed"))


@package_route
async def admin_theme_import_route(request: web.Request) -> web.Response:
    actor = _require_admin_user_id(request)
    root = root_for(request)
    if request.content_type == "multipart/form-data":
        record = await asyncio.to_thread(create_import, root, actor, ThemeSource())
        try:
            archive, name = await read_archive(request)
            record.source.label = name
            record = await asyncio.to_thread(inspect_import, root, record, archive)
        except (PackageError, TimeoutError, ValueError) as exc:
            error = exc if isinstance(exc, PackageError) else PackageError("invalid_archive")
            await asyncio.to_thread(fail_import, root, record, error)
            raise error from exc
    else:
        body = await parse_body_or_400(request, RepositoryRequest)
        repository_parts(body)
        record = await asyncio.to_thread(
            create_import, root, actor, ThemeSource(kind="github", label=body.url)
        )
        jobs = request.app.get(_JOBS)
        if jobs is None:
            raise PackageError("theme_import_unavailable", status=503)
        task = asyncio.create_task(repository_job(root, actor, record.id, body))
        jobs.add(task)
        task.add_done_callback(jobs.discard)
    return _ok(ImportOut(operation=record).model_dump(mode="json"))


@package_route
async def admin_theme_import_status_route(request: web.Request) -> web.Response:
    record = await asyncio.to_thread(
        get_import,
        root_for(request),
        request.match_info["operation_id"],
        _require_admin_user_id(request),
    )
    return _ok(ImportOut(operation=record).model_dump(mode="json"))


@package_route
async def admin_theme_import_cancel_route(request: web.Request) -> web.Response:
    record = await asyncio.to_thread(
        cancel_import,
        root_for(request),
        request.match_info["operation_id"],
        _require_admin_user_id(request),
    )
    return _ok(ImportOut(operation=record).model_dump(mode="json"))


async def refreshed(request: web.Request, result: MutationOut) -> web.Response:
    await refresh_webapp_runtime_after_settings_change(request, updates={}, deletes=[])
    return _ok(result.model_dump(mode="json"))


@package_route
async def admin_theme_install_route(request: web.Request) -> web.Response:
    body = await parse_body_or_400(request, InstallRequest)
    result = await asyncio.to_thread(
        install_import,
        root_for(request),
        request.match_info["operation_id"],
        _require_admin_user_id(request),
        body,
    )
    refused = await install_checkout_layouts(request, result.keys)
    refused += await install_theme_files(request, root_for(request), result.keys)
    await refresh_webapp_runtime_after_settings_change(request, updates={}, deletes=[])
    out = InstallOut(**result.model_dump(), refused_files=refused)
    return _ok(out.model_dump(mode="json"))


async def install_checkout_layouts(request: web.Request, keys: list[str]) -> list[RefusedThemeFile]:
    """The checkout templates the installed themes bring go to the checkout library.

    A template that cannot be read is left out and named in the answer; the theme stays
    installed either way.
    """

    root = root_for(request)
    entries = (await asyncio.to_thread(read_registry, root)).entries
    folders = [
        (key, root / "_packages" / entries[key].digest)
        for key in keys
        if key in entries and (root / "_packages" / entries[key].digest / "checkout").is_dir()
    ]
    refused: list[RefusedThemeFile] = []
    if not folders:
        return refused
    try:
        async with get_session_factory(request)() as session:
            for key, folder in folders:
                for file, reason in (await install_theme_layouts(session, key, folder)).refused:
                    refused.append(RefusedThemeFile(key=key, file=file, reason=reason))
            await session.commit()
    except Exception:
        logger.exception("Failed to install the checkout templates of themes %s", keys)
        return [
            RefusedThemeFile(key=key, file=f"{TEMPLATES_FOLDER}/", reason="not saved, see the log")
            for key, _folder in folders
        ]
    invalidate_active_layout_cache()
    return refused


@package_route
async def admin_theme_remove_route(request: web.Request) -> web.Response:
    body = await parse_body_or_400(request, MutationRequest)
    catalog = catalog_for(request)
    key = request.match_info["key"]
    theme = next((theme for theme in catalog.themes if theme.key == key), None)
    if theme and theme.default and theme.use_in_admin:
        raise PackageError("admin_theme_active", status=409)
    result = await asyncio.to_thread(
        remove_theme,
        root_for(request),
        key,
        body.expected_generation,
        catalog.default_theme,
    )
    return await refreshed(request, result)


@package_route
async def admin_theme_rollback_route(request: web.Request) -> web.Response:
    body = await parse_body_or_400(request, MutationRequest)
    result = await asyncio.to_thread(
        rollback_theme,
        root_for(request),
        request.match_info["key"],
        body.expected_generation,
    )
    return await refreshed(request, result)


@package_route
async def admin_theme_export_route(request: web.Request) -> web.Response:
    body = await parse_body_or_400(request, ExportRequest)
    root = root_for(request)
    extra = await files_for_export(request, root, list(body.keys))
    archive = await asyncio.to_thread(export_themes, root, body, extra)
    return web.Response(
        body=archive,
        content_type="application/zip",
        headers={
            "Content-Disposition": 'attachment; filename="minishop-themes.zip"',
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )


async def read_preview(request: web.Request) -> bytes:
    if request.content_type != "multipart/form-data":
        raise PackageError("preview_file_required")
    if request.content_length and request.content_length > MAX_PREVIEW_BYTES + 65536:
        raise PackageError("preview_too_large", status=413)
    reader = await request.multipart()
    part = await reader.next()
    if not isinstance(part, BodyPartReader) or part.name != "file":
        raise PackageError("preview_file_required")
    content = bytearray()
    while chunk := await part.read_chunk(64 * 1024):
        content.extend(chunk)
        if len(content) > MAX_PREVIEW_BYTES:
            raise PackageError("preview_too_large", status=413)
    if await reader.next() is not None:
        raise PackageError("one_preview_required")
    return bytes(content)


@package_route
async def admin_theme_preview_upload_route(request: web.Request) -> web.Response:
    key = request.match_info["key"]
    if not any(theme.key == key for theme in catalog_for(request).themes):
        raise PackageError("theme_not_found", key, 404)
    try:
        content = await read_preview(request)
    except PackageError:
        raise
    except ValueError as exc:
        # The body is not what its header says.
        raise PackageError("preview_file_required") from exc
    url, _generation = await asyncio.to_thread(save_preview, root_for(request), key, content)
    return _ok(PreviewUploadOut(preview_url=url).model_dump(mode="json"))


@package_route
async def admin_theme_preview_route(request: web.Request) -> web.Response:
    from config.theme_packages.preview import preview_import_image

    content, content_type = await asyncio.to_thread(
        preview_import_image,
        root_for(request),
        request.match_info["operation_id"],
        _require_admin_user_id(request),
        request.match_info["key"],
    )
    return web.Response(
        body=content,
        content_type=content_type,
        headers={
            "Cache-Control": "no-store",
            "Referrer-Policy": "no-referrer",
            "X-Content-Type-Options": "nosniff",
        },
    )


@package_route
async def admin_theme_installed_preview_route(request: web.Request) -> web.Response:
    from config.theme_packages.preview import preview_installed

    document = await asyncio.to_thread(
        preview_installed,
        root_for(request),
        request.match_info["key"],
        request.query.get("variant", "dark"),
    )
    return web.Response(
        text=document,
        content_type="text/html",
        headers={
            "Content-Security-Policy": (
                "sandbox; default-src 'none'; style-src 'unsafe-inline'; img-src data:; "
                "font-src data:; base-uri 'none'; form-action 'none'; frame-ancestors 'self'"
            ),
            "Cache-Control": "no-store",
            "Referrer-Policy": "no-referrer",
            "X-Content-Type-Options": "nosniff",
        },
    )


async def cleanup_jobs(app: web.Application) -> None:
    jobs = app.get(_JOBS, set())
    for task in jobs:
        task.cancel()
    if jobs:
        await asyncio.gather(*jobs, return_exceptions=True)


@package_route
async def admin_theme_look_route(request: web.Request) -> web.Response:
    look = await asyncio.to_thread(read_look, root_for(request), request.match_info["key"])
    return _ok(look.model_dump(mode="json"))


@package_route
async def admin_theme_look_save_route(request: web.Request) -> web.Response:
    body = await parse_body_or_400(request, ThemeLookRequest)
    result = await asyncio.to_thread(save_look, root_for(request), request.match_info["key"], body)
    return await refreshed(request, result)


@package_route
async def admin_theme_effects_route(request: web.Request) -> web.Response:
    from config.theme_packages.effects_runtime import change_effects

    body = await parse_body_or_400(request, EffectsRequest)
    result = await asyncio.to_thread(
        change_effects,
        root_for(request),
        request.match_info["key"],
        _require_admin_user_id(request),
        body,
    )
    return await refreshed(request, result)


@package_route
async def admin_theme_effects_preview_route(request: web.Request) -> web.Response:
    from config.theme_packages.effects_preview import effects_preview

    page = await asyncio.to_thread(
        effects_preview,
        root_for(request),
        request.match_info["key"],
        _require_admin_user_id(request),
        request.match_info.get("operation_id", ""),
    )
    return web.Response(
        text=page,
        content_type="text/html",
        headers={
            "Content-Security-Policy": (
                "sandbox allow-scripts; frame-ancestors 'self' https://web.telegram.org https://t.me"
            ),
            "Cache-Control": "private, no-store",
            "Referrer-Policy": "no-referrer",
            "X-Content-Type-Options": "nosniff",
        },
    )


async def admin_theme_import_effects_preview_route(request: web.Request) -> web.Response:
    return await admin_theme_effects_preview_route(request)


def setup_theme_library(router: web.UrlDispatcher) -> None:
    router.add_get(
        "/api/admin/themes/library/{key}/effects-preview", admin_theme_effects_preview_route
    )
    router.add_get(
        "/api/admin/themes/imports/{operation_id}/effects-preview/{key}",
        admin_theme_import_effects_preview_route,
    )
    router.add_put("/api/admin/themes/library/{key}/effects", admin_theme_effects_route)
    router.add_get("/api/admin/themes/library", admin_theme_library_route)
    router.add_get("/api/admin/themes/library/{key}/look", admin_theme_look_route)
    router.add_put("/api/admin/themes/library/{key}/look", admin_theme_look_save_route)
    router.add_get("/api/admin/themes/library/{key}/compat", admin_theme_compat_route)
    router.add_post("/api/admin/themes/imports", admin_theme_import_route)
    router.add_get("/api/admin/themes/imports/{operation_id}", admin_theme_import_status_route)
    router.add_delete("/api/admin/themes/imports/{operation_id}", admin_theme_import_cancel_route)
    router.add_post("/api/admin/themes/imports/{operation_id}/install", admin_theme_install_route)
    router.add_get(
        "/api/admin/themes/imports/{operation_id}/preview/{key}", admin_theme_preview_route
    )
    router.add_get("/api/admin/themes/library/{key}/preview", admin_theme_installed_preview_route)
    router.add_post("/api/admin/themes/export", admin_theme_export_route)
    router.add_post("/api/admin/themes/library/{key}/preview", admin_theme_preview_upload_route)
    router.add_delete("/api/admin/themes/library/{key}", admin_theme_remove_route)
    router.add_post("/api/admin/themes/library/{key}/rollback", admin_theme_rollback_route)


def setup_theme_jobs(app: web.Application) -> None:
    app[_JOBS] = set()
    app.on_cleanup.append(cleanup_jobs)


def contract(
    handler: Handler, response: type[BaseModel], body: type[BaseModel] | None = None
) -> None:
    models = (response, body) if body else (response,)
    register_contract(
        handler.__name__,
        RouteContract(
            request_model=body,
            response_schema=ok_envelope_for(response),
            models=models,
        ),
    )


contract(admin_theme_library_route, LibraryOut)
contract(admin_theme_compat_route, CompatReport)
register_contract(
    "admin_theme_import_effects_preview_route",
    RouteContract(response_schema={"type": "string"}, response_content_type="text/html"),
)
register_contract(
    "admin_theme_effects_preview_route",
    RouteContract(
        response_schema={"type": "string"},
        response_content_type="text/html",
    ),
)
contract(admin_theme_effects_route, MutationOut, EffectsRequest)
contract(admin_theme_look_route, ThemeLookOut)
contract(admin_theme_look_save_route, MutationOut, ThemeLookRequest)
contract(admin_theme_import_status_route, ImportOut)
contract(admin_theme_import_cancel_route, ImportOut)
contract(admin_theme_install_route, InstallOut, InstallRequest)
contract(admin_theme_remove_route, MutationOut, MutationRequest)
contract(admin_theme_rollback_route, MutationOut, MutationRequest)
register_contract(
    "admin_theme_import_route",
    RouteContract(
        request_content={
            "application/json": {"$ref": "#/components/schemas/RepositoryRequest"},
            "multipart/form-data": {
                "type": "object",
                "required": ["file"],
                "additionalProperties": False,
                "properties": {"file": BINARY_RESPONSE_SCHEMA},
            },
        },
        response_schema=ok_envelope_for(ImportOut),
        models=(RepositoryRequest, ImportOut),
    ),
)
register_contract(
    "admin_theme_preview_upload_route",
    RouteContract(
        request_content={
            "multipart/form-data": {
                "type": "object",
                "required": ["file"],
                "properties": {"file": BINARY_RESPONSE_SCHEMA},
            }
        },
        response_schema=ok_envelope_for(PreviewUploadOut),
        models=(PreviewUploadOut,),
    ),
)
register_contract(
    "admin_theme_export_route",
    RouteContract(
        request_model=ExportRequest,
        response_schema=BINARY_RESPONSE_SCHEMA,
        response_content_type="application/zip",
        models=(ExportRequest,),
    ),
)
register_contract(
    "admin_theme_preview_route",
    RouteContract(
        response_schema=BINARY_RESPONSE_SCHEMA,
        response_content_type="application/octet-stream",
    ),
)

register_contract(
    "admin_theme_installed_preview_route",
    RouteContract(
        response_schema={"type": "string"},
        response_content_type="text/html",
    ),
)
