"""The theme editor's API: open a theme, keep a draft, create and save revisions.

Themes made in the editor are revisions of a package in the theme registry
(``config/theme_packages/builder_revisions.py``); rolling one back is the library's
``/api/admin/themes/library/{key}/rollback``. "Take from a theme" opens another
theme here and copies the parts it needs on the client.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from typing import Any, Literal

from aiohttp import web
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from bot.app.web.request_parsing import parse_body_or_400
from bot.app.web.theme_fonts import store_asset
from bot.app.web.webapp.assets_theme import theme_css_names
from bot.services.appearance_assets import (
    CheckoutAssetError,
    prepare_checkout_asset,
    prepare_theme_font,
)
from bot.services.builder_common.errors import validation_place
from bot.services.builder_common.keys import transliterate, unique_key
from config.theme_packages.builder import BUILDER_NAME_LIMIT, ThemeBuilder
from config.theme_packages.builder_revisions import (
    KEY_LIMIT,
    MAX_MIGRATED_CSS,
    BuilderCreateRequest,
    BuilderDraft,
    BuilderPublishRequest,
    BuilderSaved,
    BuilderThemeOut,
    create_builder_theme,
    discard_draft,
    publish_builder_theme,
    read_builder_theme,
    save_draft,
)
from config.theme_packages.compat import current_core
from config.theme_packages.css_check import CssCheckOut, check_css, package_folder
from config.theme_packages.migrate import migrate_theme, package_file, plan_migration
from config.theme_packages.migrate_report import MigrationReport
from config.theme_packages.models import BUILTINS, MutationOut
from config.webapp_themes_store import default_webapp_theme_descriptors

from .common import _error, _error_payload, _ok
from .theme_library import catalog_for, contract, package_route, refreshed, root_for

BASE_PATH = "/api/admin/themes/builder"
# What the editor always names, the default or not.
_ALWAYS = {"schema_version", "theme_api", "based_on"}


class BuilderDraftDeletedOut(BaseModel):
    key: str


def _invalid(exc: ValidationError) -> web.Response:
    path, message = validation_place(exc)
    return _error_payload(400, "theme_builder_invalid", errors={"path": path}, message=message)


def _settings(builder: ThemeBuilder) -> dict[str, Any]:
    """The settings as ``builder.json`` keeps them: only what the theme says itself.

    To the editor a setting that is there is a difference from the base theme, ``null``
    as well.
    """
    kept: dict[str, Any] = builder.model_dump(mode="json", exclude_defaults=True)
    return {**builder.model_dump(mode="json", include=_ALWAYS), **kept}


@package_route
async def admin_theme_builder_read_route(request: web.Request) -> web.Response:
    result = await asyncio.to_thread(
        read_builder_theme, root_for(request), request.match_info["key"]
    )
    answer = result.model_dump(mode="json")
    answer["builder"] = _settings(result.builder)
    if result.draft is not None:
        answer["draft"]["builder"] = _settings(result.draft.builder)
    return _ok(answer)


@package_route
async def admin_theme_builder_create_route(request: web.Request) -> web.Response:
    body = await parse_body_or_400(
        request, BuilderCreateRequest, validation_error_response_factory=_invalid
    )
    taken = frozenset(theme.key for theme in catalog_for(request).themes)

    def make_key(used: Callable[[str], bool]) -> str | None:
        return unique_key(
            [transliterate(body.name), f"{body.copy_of or body.based_on}-copy"],
            used,
            reserved=BUILTINS,
            limit=KEY_LIMIT,
            fallback="theme",
        )

    result = await asyncio.to_thread(
        create_builder_theme,
        root_for(request),
        body,
        default_webapp_theme_descriptors(),
        make_key,
        taken,
    )
    return await refreshed(request, result)


@package_route
async def admin_theme_builder_publish_route(request: web.Request) -> web.Response:
    body = await parse_body_or_400(
        request, BuilderPublishRequest, validation_error_response_factory=_invalid
    )
    result = await asyncio.to_thread(
        publish_builder_theme,
        root_for(request),
        request.match_info["key"],
        body,
        default_webapp_theme_descriptors(),
    )
    return await refreshed(request, result)


@package_route
async def admin_theme_builder_draft_route(request: web.Request) -> web.Response:
    body = await parse_body_or_400(
        request, BuilderDraft, validation_error_response_factory=_invalid
    )
    saved = await asyncio.to_thread(save_draft, root_for(request), request.match_info["key"], body)
    return _ok({**saved.model_dump(mode="json"), "builder": _settings(saved.builder)})


@package_route
async def admin_theme_builder_draft_delete_route(request: web.Request) -> web.Response:
    key = request.match_info["key"]
    await asyncio.to_thread(discard_draft, root_for(request), key)
    return _ok(BuilderDraftDeletedOut(key=key).model_dump(mode="json"))


def _shell_variables(request: web.Request, key: str) -> list[str]:
    """The variables the shell of the theme carries in its own style, over any sheet."""
    theme = catalog_for(request).theme_by_key(key)
    if theme is None:
        return []
    tokens = theme.tokens.model_dump(exclude_none=True)
    for variant in theme.variants.values():
        tokens.update(variant.model_dump(exclude_none=True))
    # Without an accent of the theme's own it is the shop's, unless the theme declines it.
    accent = ["accent"] if theme.use_primary_accent else []
    return theme_css_names([*tokens, *accent])


class CssCheckRequest(BaseModel):
    """The text as it is in the editor, saved or not."""

    model_config = ConfigDict(extra="forbid")

    css: str = Field(max_length=MAX_MIGRATED_CSS)


@package_route
async def admin_theme_css_check_route(request: web.Request) -> web.Response:
    body = await parse_body_or_400(request, CssCheckRequest)
    settings = frozenset(_shell_variables(request, request.match_info["key"]))
    folder = await asyncio.to_thread(package_folder, root_for(request), request.match_info["key"])
    result = await asyncio.to_thread(check_css, body.css, current_core(), folder, settings=settings)
    return _ok(result.model_dump(mode="json"))


def setup_theme_builder(router: web.UrlDispatcher) -> None:
    router.add_post(BASE_PATH, admin_theme_builder_create_route)
    router.add_get(BASE_PATH + "/{key}", admin_theme_builder_read_route)
    router.add_put(BASE_PATH + "/{key}", admin_theme_builder_publish_route)
    router.add_put(BASE_PATH + "/{key}/draft", admin_theme_builder_draft_route)
    router.add_post(BASE_PATH + "/{key}/css-check", admin_theme_css_check_route)
    router.add_delete(BASE_PATH + "/{key}/draft", admin_theme_builder_draft_delete_route)


contract(admin_theme_builder_read_route, BuilderThemeOut)
contract(admin_theme_builder_create_route, MutationOut, BuilderCreateRequest)
contract(admin_theme_builder_publish_route, MutationOut, BuilderPublishRequest)
contract(admin_theme_builder_draft_route, BuilderSaved, BuilderDraft)
contract(admin_theme_builder_draft_delete_route, BuilderDraftDeletedOut)
contract(admin_theme_css_check_route, CssCheckOut, CssCheckRequest)


# A theme of the older format moved into the editor (config/theme_packages/migrate.py).


class MigrationPreviewOut(BaseModel):
    """What moving a theme gives, before it is made: its name and the report."""

    name: str
    report: MigrationReport


class MigrateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source: str = Field(min_length=1, max_length=KEY_LIMIT)
    name: str = Field(min_length=1, max_length=BUILDER_NAME_LIMIT)
    expected_generation: int = Field(ge=0)


class AdoptFileRequest(BaseModel):
    """A file of the theme's package (a picture, a font) put into the media library."""

    model_config = ConfigDict(extra="forbid")

    path: str = Field(min_length=1, max_length=300)
    kind: Literal["picture", "font"]


class AdoptFileOut(BaseModel):
    url: str


@package_route
async def admin_theme_migration_route(request: web.Request) -> web.Response:
    plan = await asyncio.to_thread(plan_migration, root_for(request), request.match_info["key"])
    return _ok(MigrationPreviewOut(name=plan.name, report=plan.report).model_dump(mode="json"))


@package_route
async def admin_theme_migrate_route(request: web.Request) -> web.Response:
    body = await parse_body_or_400(request, MigrateRequest)
    taken = frozenset(theme.key for theme in catalog_for(request).themes)

    def make_key(used: Callable[[str], bool]) -> str | None:
        return unique_key(
            [transliterate(body.name), f"{body.source}-builder"],
            lambda key: used(key) or key in taken,
            reserved=BUILTINS,
            limit=KEY_LIMIT,
            fallback="theme",
        )

    result = await asyncio.to_thread(
        migrate_theme,
        root_for(request),
        body.source,
        body.name,
        body.expected_generation,
        default_webapp_theme_descriptors(),
        make_key,
    )
    return await refreshed(request, result)


@package_route
async def admin_theme_adopt_file_route(request: web.Request) -> web.Response:
    body = await parse_body_or_400(request, AdoptFileRequest)
    data = await asyncio.to_thread(
        package_file, root_for(request), request.match_info["key"], body.path
    )
    try:
        asset = prepare_theme_font(data) if body.kind == "font" else prepare_checkout_asset(data)
    except CheckoutAssetError as exc:
        return _error(400, exc.code, str(exc))
    await store_asset(request, asset)
    return _ok(AdoptFileOut(url=asset.url).model_dump(mode="json"))


def setup_theme_migration(router: web.UrlDispatcher) -> None:
    router.add_get(BASE_PATH + "/migration/{key}", admin_theme_migration_route)
    router.add_post(BASE_PATH + "/migrate", admin_theme_migrate_route)
    router.add_post(BASE_PATH + "/{key}/adopt", admin_theme_adopt_file_route)


contract(admin_theme_migration_route, MigrationPreviewOut)
contract(admin_theme_migrate_route, MutationOut, MigrateRequest)
contract(admin_theme_adopt_file_route, AdoptFileOut, AdoptFileRequest)
