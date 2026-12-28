"""Admin API for checkout appearance templates and the public picture route."""

from __future__ import annotations

import asyncio
from datetime import datetime
from functools import partial
from pathlib import Path
from typing import Any, Literal

from aiohttp import BodyPartReader, web
from pydantic import BaseModel, ValidationError
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import defer

from bot.app.web.admin_api_impl.auth import _require_admin_user_id
from bot.app.web.admin_api_impl.common import _error, _ok
from bot.app.web.context import get_session_factory, get_settings
from bot.app.web.http_contracts import HttpBodyModel
from bot.app.web.request_parsing import parse_body_or_400
from bot.app.web.response_helpers import json_response
from bot.app.web.route_contracts import (
    BINARY_RESPONSE_SCHEMA,
    GENERIC_OK_RESPONSE,
    RouteContract,
    ok_envelope_for,
    register_contract,
)
from bot.services.appearance_assets import (
    CHECKOUT_ASSET_CONTENT_TYPES,
    CHECKOUT_ASSET_MAX_BYTES,
    CheckoutAssetError,
    asset_url,
    extension_for,
    prepare_checkout_asset,
)
from bot.services.appearance_picture_uses import (
    BLOCKING_PLACES,
    PaymentUse,
    TariffUse,
    ThemeUse,
    payment_uses,
    tariff_uses,
    theme_uses,
)
from bot.services.checkout_layout_builtins import BUILTIN_LAYOUT_ORDER, BUILTIN_LAYOUTS, CLASSIC_KEY
from bot.services.checkout_layout_pictures import (
    missing_pictures,
    templates_by_picture,
    without_pictures,
)
from bot.services.checkout_layout_reading import CheckoutLayoutState
from bot.services.checkout_layout_schema import (
    CheckoutLayout,
    CheckoutLayoutDraft,
    LayoutKey,
    LocalizedName,
)
from bot.services.checkout_layout_store import (
    clear_active_key_if_selected,
    delete_record,
    get_active_key,
    get_record,
    invalidate_active_layout_cache,
    layout_by_key,
    list_records,
    read_record,
    record_layout,
    save_record,
    set_active_key,
    stored_keys,
    utc,
)
from bot.services.checkout_layouts import (
    CheckoutLayoutError,
    builtin_layout,
    classic_layout_for,
    error_from_validation,
    flatten_draft,
    is_builtin,
    layout_payload,
    resolve_layout,
    stored_draft,
    unique_layout_key,
)
from config.checkout_art import (
    CHECKOUT_LAYOUT_ASSET_PATH,
)
from config.theme_packages.models import PackageError
from db.checkout_layout_models import CheckoutLayoutAsset, CheckoutLayoutRecord
from db.dal import message_log_dal

_ASSET_ROUTE = CHECKOUT_LAYOUT_ASSET_PATH + "/{sha256:[0-9a-f]{64}}.{ext:png|jpg|webp|svg}"
# Every lost race means that another template was saved: this many at once are plenty.
_KEY_ATTEMPTS = 20
_ASSET_HEADERS = {
    "Cache-Control": "public, max-age=31536000, immutable",
    "X-Content-Type-Options": "nosniff",
    "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; sandbox",
}


class CheckoutLayoutItem(BaseModel):
    key: str
    name: dict[str, str]
    builtin: bool
    based_on: str | None
    updated_at: datetime | None
    # Whether this version understood the whole stored template; saving over one it did
    # not takes `replace_unread`.
    state: CheckoutLayoutState = "ok"
    # Where the template came from: `theme:<key>/<file>` for one a theme brought.
    origin: str | None = None
    layout: CheckoutLayout

    @classmethod
    def from_builtin(cls, layout: CheckoutLayout) -> CheckoutLayoutItem:
        return cls(
            key=layout.key,
            name=dict(layout.name),
            builtin=True,
            based_on=None,
            updated_at=None,
            layout=layout,
        )

    @classmethod
    def from_orm_record(cls, record: CheckoutLayoutRecord) -> CheckoutLayoutItem:
        values = record.__dict__
        layout, state = read_record(record)
        return cls(
            key=str(values["key"]),
            name=dict(layout.name),
            builtin=False,
            based_on=values.get("based_on"),
            updated_at=utc(values.get("updated_at")),
            state=state,
            origin=values.get("origin"),
            layout=layout,
        )


class CheckoutLayoutListOut(BaseModel):
    active_key: str | None
    layouts: list[CheckoutLayoutItem]


class CheckoutLayoutItemOut(BaseModel):
    item: CheckoutLayoutItem


class CheckoutLayoutImportOut(CheckoutLayoutItemOut):
    # Different pictures of the template this store does not have.
    missing_pictures: int


class CheckoutLayoutActiveOut(BaseModel):
    active_key: str | None


class CheckoutLayoutAssetOut(BaseModel):
    url: str
    sha256: str


class CheckoutPictureTemplate(BaseModel):
    """A template that shows a picture."""

    key: str
    name: dict[str, str]
    active: bool


class AppearancePictureTheme(BaseModel):
    """A theme that names a picture: its current revision, its draft or an older revision."""

    key: str
    name: dict[str, str]
    place: Literal["current", "draft", "revision"]


class AppearancePictureTariff(BaseModel):
    """A tariff whose look is a picture."""

    key: str
    name: dict[str, str]


class AppearancePicturePayment(BaseModel):
    """A payment button whose icon is a picture."""

    key: str
    name: dict[str, str]


class CheckoutPicture(BaseModel):
    """An uploaded picture of the store, without its bytes."""

    url: str
    sha256: str
    content_type: str
    size: int
    created_at: datetime
    used_in: list[CheckoutPictureTemplate]
    themes: list[AppearancePictureTheme] = []
    tariffs: list[AppearancePictureTariff] = []
    payments: list[AppearancePicturePayment] = []


class CheckoutPictureListOut(BaseModel):
    pictures: list[CheckoutPicture]


class CheckoutPictureInUseOut(BaseModel):
    ok: Literal[False] = False
    error: Literal["checkout_picture_in_use"] = "checkout_picture_in_use"
    used_in: list[CheckoutPictureTemplate]


class CheckoutPictureBlockedOut(BaseModel):
    """A picture a theme, a tariff or a payment button shows: it is taken out there first."""

    ok: Literal[False] = False
    error: Literal["checkout_picture_blocked"] = "checkout_picture_blocked"
    themes: list[AppearancePictureTheme]
    tariffs: list[AppearancePictureTariff]
    payments: list[AppearancePicturePayment] = []


class CheckoutLayoutCopyBody(HttpBodyModel):
    based_on: LayoutKey
    name: LocalizedName | None = None


class CheckoutLayoutSaveBody(HttpBodyModel):
    layout: CheckoutLayoutDraft


class CheckoutLayoutUpdateBody(CheckoutLayoutSaveBody):
    # Agrees to lose what this version could not read of the stored template.
    replace_unread: bool = False


class CheckoutLayoutActiveBody(HttpBodyModel):
    key: LayoutKey | None


def _invalid(exc: CheckoutLayoutError) -> web.Response:
    return json_response(
        {
            "ok": False,
            "error": "checkout_layout_invalid",
            "message": exc.message,
            "path": exc.path,
        },
        status=400,
    )


def _invalid_body(exc: ValidationError) -> web.Response:
    return _invalid(error_from_validation(exc))


def _item_payload(item: CheckoutLayoutItem) -> dict[str, Any]:
    return item.model_dump(mode="json") | {"layout": layout_payload(item.layout)}


def _item(item: CheckoutLayoutItem) -> web.Response:
    return _ok({"item": _item_payload(item)})


def _builtin_for(request: web.Request, key: str) -> CheckoutLayout:
    if key == CLASSIC_KEY:
        settings = get_settings(request)
        return classic_layout_for(
            settings.PAYMENT_METHODS_DISPLAY_MODE,
            addons_expanded=settings.WEBAPP_CHECKOUT_ADDON_EDITOR_EXPANDED_BY_DEFAULT,
            animate_values=settings.WEBAPP_CHECKOUT_ADDON_VALUE_ANIMATION_ENABLED,
        )
    return builtin_layout(key)


async def _rebased(session: Any, draft: CheckoutLayoutDraft, own_key: str | None) -> Any:
    """Point a draft at a built-in base, inheriting a stored base's settings."""

    based_on = draft.based_on
    if based_on is None or is_builtin(based_on):
        return draft
    if based_on == own_key:
        raise CheckoutLayoutError("based_on", "a layout cannot be based on itself")
    record = await get_record(session, based_on)
    if record is None:
        raise CheckoutLayoutError("based_on", f"unknown base layout {based_on!r}")
    return flatten_draft(draft, record_layout(record))


async def admin_checkout_layouts_route(request: web.Request) -> web.Response:
    _require_admin_user_id(request)
    async with get_session_factory(request)() as session:
        records = await list_records(session)
        active_key = await get_active_key(session)
        stored = [CheckoutLayoutItem.from_orm_record(record) for record in records]
    builtins = [
        CheckoutLayoutItem.from_builtin(_builtin_for(request, key)) for key in BUILTIN_LAYOUT_ORDER
    ]
    layouts = [_item_payload(item) for item in (*builtins, *stored)]
    return _ok({"active_key": active_key, "layouts": layouts})


async def _store_new(
    request: web.Request,
    draft: CheckoutLayoutDraft,
    candidates: list[str],
    *,
    imported: bool = False,
) -> web.Response:
    for _ in range(_KEY_ATTEMPTS - 1):
        try:
            return await _store_under_free_key(request, draft, candidates, imported=imported)
        except IntegrityError:
            # Another template took the key at the same moment: look for a free one again.
            continue
    return await _store_under_free_key(request, draft, candidates, imported=imported)


async def _store_under_free_key(
    request: web.Request, draft: CheckoutLayoutDraft, candidates: list[str], *, imported: bool
) -> web.Response:
    async with get_session_factory(request)() as session:
        try:
            draft = await _rebased(session, draft, None)
            taken = await stored_keys(session)
            key = unique_layout_key(candidates, taken.__contains__)
            layout = resolve_layout(draft, key=key)
        except CheckoutLayoutError as exc:
            return _invalid(exc)
        stored = stored_draft(draft, layout)
        record = await save_record(session, key=key, draft=draft, stored=stored)
        # A reused key must not activate a new template implicitly.
        await clear_active_key_if_selected(session, key)
        item = CheckoutLayoutItem.from_orm_record(record)
        missing = len(await missing_pictures(session, layout)) if imported else 0
        await session.commit()
    invalidate_active_layout_cache()
    if imported:
        return _ok({"item": _item_payload(item), "missing_pictures": missing})
    return _item(item)


async def admin_checkout_layout_copy_route(request: web.Request) -> web.Response:
    _require_admin_user_id(request)
    body = await parse_body_or_400(
        request, CheckoutLayoutCopyBody, validation_error_response_factory=_invalid_body
    )
    async with get_session_factory(request)() as session:
        base = await layout_by_key(session, body.based_on)
    if base is None:
        return _invalid(CheckoutLayoutError("based_on", f"unknown base layout {body.based_on!r}"))
    name = dict(body.name) if body.name else dict(base.name)
    draft = CheckoutLayoutDraft(based_on=body.based_on, name=name)
    if body.based_on == CLASSIC_KEY:
        shown = _builtin_for(request, CLASSIC_KEY)
        if shown.blocks != base.blocks:
            draft = draft.model_copy(update={"blocks": shown.blocks})
        if shown.animate_values != base.animate_values:
            draft = draft.model_copy(update={"animate_values": shown.animate_values})
    candidates = [*(name.get(lang, "") for lang in ("en", *sorted(name))), f"{base.key}-copy"]
    return await _store_new(request, draft, candidates)


async def admin_checkout_layout_import_route(request: web.Request) -> web.Response:
    _require_admin_user_id(request)
    body = await parse_body_or_400(
        request, CheckoutLayoutSaveBody, validation_error_response_factory=_invalid_body
    )
    draft = body.layout
    name = dict(draft.name or {})
    candidates = [draft.key or "", *(name.get(lang, "") for lang in ("en", *sorted(name)))]
    return await _store_new(request, draft, [*candidates, "imported"], imported=True)


async def admin_checkout_layout_save_route(request: web.Request) -> web.Response:
    _require_admin_user_id(request)
    key = request.match_info["key"]
    if key in BUILTIN_LAYOUTS:
        return _error(400, "checkout_layout_builtin")
    body = await parse_body_or_400(
        request, CheckoutLayoutUpdateBody, validation_error_response_factory=_invalid_body
    )
    draft = body.layout
    async with get_session_factory(request)() as session:
        record = await get_record(session, key, lock=True)
        if record is None:
            return _error(404, "checkout_layout_not_found")
        stored = read_record(record)
        if stored.state != "ok" and not body.replace_unread:
            return _error(409, "checkout_layout_partly_read")
        if "based_on" not in draft.model_fields_set:
            draft = draft.model_copy(update={"based_on": stored.layout.based_on})
        if draft.name is None:
            draft = draft.model_copy(update={"name": dict(stored.layout.name)})
        try:
            draft = await _rebased(session, draft, key)
            layout = resolve_layout(draft, key=key)
        except CheckoutLayoutError as exc:
            return _invalid(exc)
        record = await save_record(
            session, key=key, draft=draft, stored=stored_draft(draft, layout), record=record
        )
        item = CheckoutLayoutItem.from_orm_record(record)
        await session.commit()
    invalidate_active_layout_cache()
    return _item(item)


async def admin_checkout_layout_delete_route(request: web.Request) -> web.Response:
    _require_admin_user_id(request)
    key = request.match_info["key"]
    if key in BUILTIN_LAYOUTS:
        return _error(400, "checkout_layout_builtin")
    async with get_session_factory(request)() as session:
        if not await delete_record(session, key):
            return _error(404, "checkout_layout_not_found")
        await clear_active_key_if_selected(session, key)
        await session.commit()
    invalidate_active_layout_cache()
    return _ok({})


async def admin_checkout_layout_active_route(request: web.Request) -> web.Response:
    _require_admin_user_id(request)
    body = await parse_body_or_400(request, CheckoutLayoutActiveBody)
    key = body.key
    async with get_session_factory(request)() as session:
        # Locked till the commit: a delete at the same time then sees the key as active.
        stored = key is not None and not is_builtin(key)
        if key and stored and await get_record(session, key, lock=True) is None:
            return _error(404, "checkout_layout_not_found")
        await set_active_key(session, key)
        await session.commit()
    invalidate_active_layout_cache()
    return _ok(CheckoutLayoutActiveOut(active_key=key).model_dump(mode="json"))


async def _read_upload(request: web.Request) -> tuple[bytes, str, str]:
    try:
        return await _read_file_field(request)
    except CheckoutAssetError:
        raise
    except ValueError as exc:
        raise CheckoutAssetError("checkout_asset_invalid", "broken multipart body") from exc


async def _read_file_field(request: web.Request) -> tuple[bytes, str, str]:
    reader = await request.multipart()
    async for part in reader:
        if not isinstance(part, BodyPartReader) or part.name != "file":
            continue
        body = bytearray()
        while chunk := await part.read_chunk(size=64 * 1024):
            body.extend(chunk)
            if len(body) > CHECKOUT_ASSET_MAX_BYTES:
                raise CheckoutAssetError("checkout_asset_too_large", "file is larger than 300 KB")
        return bytes(body), part.headers.get("Content-Type", ""), part.filename or ""
    raise CheckoutAssetError("checkout_asset_invalid", "file field is required")


async def admin_checkout_layout_asset_upload_route(request: web.Request) -> web.Response:
    _require_admin_user_id(request)
    if request.content_type != "multipart/form-data":
        return _error(400, "checkout_asset_invalid", "multipart file is required")
    try:
        asset = prepare_checkout_asset(*(await _read_upload(request)))
    except CheckoutAssetError as exc:
        return _error(400, exc.code, str(exc))
    async with get_session_factory(request)() as session:
        exists = await session.scalar(
            select(CheckoutLayoutAsset.sha256).where(CheckoutLayoutAsset.sha256 == asset.sha256)
        )
        if exists is None:
            session.add(
                CheckoutLayoutAsset(
                    sha256=asset.sha256,
                    content_type=asset.content_type,
                    body=asset.body,
                    size=len(asset.body),
                )
            )
        try:
            await session.commit()
        except IntegrityError:
            # The same picture came twice at once: the other copy is as good.
            await session.rollback()
    # The active template may name this very picture and wait for it.
    invalidate_active_layout_cache()
    result = CheckoutLayoutAssetOut(url=asset.url, sha256=asset.sha256)
    return _ok(result.model_dump(mode="json"))


async def checkout_layout_asset_route(request: web.Request) -> web.Response:
    sha256 = request.match_info["sha256"]
    content_type = CHECKOUT_ASSET_CONTENT_TYPES.get(request.match_info["ext"])
    etag = f'"{sha256}"'
    unchanged = etag in {tag.strip() for tag in request.headers.get("If-None-Match", "").split(",")}
    async with get_session_factory(request)() as session:
        query = select(CheckoutLayoutAsset).where(
            CheckoutLayoutAsset.sha256 == sha256, CheckoutLayoutAsset.content_type == content_type
        )
        asset = await session.scalar(
            query.options(defer(CheckoutLayoutAsset.body)) if unchanged else query
        )
        if asset is None:
            # Uploaded again, the same file comes back to the same address.
            raise web.HTTPNotFound(headers={"Cache-Control": "no-store"})
        headers = {**_ASSET_HEADERS, "ETag": etag}
        if unchanged:
            return web.Response(status=304, headers=headers)
        return web.Response(body=asset.body, content_type=content_type, headers=headers)


def _shown_by(
    records: list[CheckoutLayoutRecord], active_key: str | None
) -> list[CheckoutPictureTemplate]:
    return [
        CheckoutPictureTemplate(
            key=record.key,
            name=dict(read_record(record).layout.name),
            active=record.key == active_key,
        )
        for record in records
    ]


def _themes_root(request: web.Request) -> Path:
    return Path(get_settings(request).WEBAPP_THEMES_DIR).expanduser()


def _themes_out(uses: list[ThemeUse]) -> list[AppearancePictureTheme]:
    return [AppearancePictureTheme(key=use.key, name=use.names, place=use.place) for use in uses]


def _tariffs_out(uses: list[TariffUse]) -> list[AppearancePictureTariff]:
    return [AppearancePictureTariff(key=use.key, name=use.names) for use in uses]


def _payments_out(uses: list[PaymentUse]) -> list[AppearancePicturePayment]:
    return [AppearancePicturePayment(key=use.key, name=use.names) for use in uses]


async def admin_checkout_pictures_route(request: web.Request) -> web.Response:
    _require_admin_user_id(request)
    asset = CheckoutLayoutAsset
    async with get_session_factory(request)() as session:
        rows = await session.execute(
            select(asset.sha256, asset.content_type, asset.size, asset.created_at)
            # Fonts of themes share the store; the library of pictures shows images.
            .where(asset.content_type.in_(tuple(CHECKOUT_ASSET_CONTENT_TYPES.values())))
            .order_by(asset.created_at.desc(), asset.sha256)
        )
        stored = rows.all()
        templates = templates_by_picture(await list_records(session) if stored else [])
        active_key = await get_active_key(session)
    themes = await asyncio.to_thread(theme_uses, _themes_root(request)) if stored else {}
    settings = get_settings(request)
    tariffs = tariff_uses(settings.tariffs_config)
    payments = payment_uses(settings) if stored else {}
    pictures = [
        CheckoutPicture(
            url=asset_url(sha256, extension_for(content_type) or ""),
            sha256=sha256,
            content_type=content_type,
            size=size,
            created_at=utc(created_at) or created_at,
            used_in=_shown_by(templates.get(sha256, []), active_key),
            themes=_themes_out(themes.get(sha256, [])),
            tariffs=_tariffs_out(tariffs.get(sha256, [])),
            payments=_payments_out(payments.get(sha256, [])),
        )
        for sha256, content_type, size, created_at in stored
    ]
    return _ok(CheckoutPictureListOut(pictures=pictures).model_dump(mode="json"))


async def admin_checkout_picture_delete_route(request: web.Request) -> web.Response:
    """Delete an uploaded picture; its places in templates go back to the automatic one.

    `confirmed` lists the templates the administrator agreed to change. One more that
    shows the picture by now is an answer with all of them, and nothing is deleted.
    """

    actor_id = _require_admin_user_id(request)
    sha256 = request.match_info["sha256"]
    confirmed = {key for key in request.query.get("confirmed", "").split(",") if key}
    # A tariff's look is changed in «Tariffs», a theme in its editor, a button's icon in the
    # settings of its payment system, not from here: the picture stays. An older revision of
    # a theme does not keep it.
    settings = get_settings(request)
    tariffs = tariff_uses(settings.tariffs_config).get(sha256, [])
    payments = payment_uses(settings).get(sha256, [])
    try:
        uses = await asyncio.to_thread(partial(theme_uses, strict=True), _themes_root(request))
    except PackageError:
        # Which themes show it is not known: nothing is deleted.
        return _error(409, "checkout_picture_themes_unknown", "the theme registry cannot be read")
    themes = [use for use in uses.get(sha256, []) if use.place in BLOCKING_PLACES]
    if tariffs or themes or payments:
        blocked = CheckoutPictureBlockedOut(
            themes=_themes_out(themes),
            tariffs=_tariffs_out(tariffs),
            payments=_payments_out(payments),
        )
        return json_response(blocked.model_dump(mode="json"), status=409)
    async with get_session_factory(request)() as session:
        # Locked till the commit: a template saved meanwhile is not written over.
        records = await list_records(session, lock=True)
        asset = await session.scalar(
            select(CheckoutLayoutAsset)
            .options(defer(CheckoutLayoutAsset.body))
            .where(CheckoutLayoutAsset.sha256 == sha256)
            .with_for_update()
        )
        if asset is None:
            return _error(404, "checkout_picture_not_found")
        used_in = templates_by_picture(records).get(sha256, [])
        if not {record.key for record in used_in} <= confirmed:
            shown = _shown_by(used_in, await get_active_key(session))
            refusal = CheckoutPictureInUseOut(used_in=shown)
            return json_response(refusal.model_dump(mode="json"), status=409)
        url = asset_url(sha256, extension_for(asset.content_type) or "")
        for record in used_in:
            record.layout = without_pictures(record.layout, {url})
        await message_log_dal.create_message_log_no_commit(
            session,
            {
                "user_id": actor_id,
                "event_type": "admin_delete_checkout_picture_webapp",
                "content": (
                    f"Deleted checkout picture {sha256[:12]} "
                    f"({asset.content_type}, {asset.size} bytes); "
                    f"templates={','.join(record.key for record in used_in) or 'none'}"
                ),
                "is_admin_event": True,
            },
        )
        await session.delete(asset)
        await session.commit()
    invalidate_active_layout_cache()
    return _ok({})


_UPLOAD_SCHEMA: dict[str, Any] = {
    "type": "object",
    "required": ["file"],
    "properties": {"file": {"type": "string", "format": "binary"}},
}


def setup_checkout_layout_routes(router: web.UrlDispatcher) -> None:
    base = "/api/admin/checkout-layouts"
    router.add_get(base, admin_checkout_layouts_route)
    router.add_post(base, admin_checkout_layout_copy_route)
    router.add_post(f"{base}/import", admin_checkout_layout_import_route)
    # The shop's one picture library, for the template and the theme editors.
    router.add_post(f"{base}/assets", admin_checkout_layout_asset_upload_route)
    router.add_get(f"{base}/assets", admin_checkout_pictures_route)
    router.add_delete(base + "/assets/{sha256:[0-9a-f]{64}}", admin_checkout_picture_delete_route)
    # Registered before `{key}`: "active" is a reserved key.
    router.add_put(f"{base}/active", admin_checkout_layout_active_route)
    router.add_put(base + "/{key}", admin_checkout_layout_save_route)
    router.add_delete(base + "/{key}", admin_checkout_layout_delete_route)
    router.add_get(_ASSET_ROUTE, checkout_layout_asset_route)
    item_response = ok_envelope_for(CheckoutLayoutItemOut)
    register_contract(
        "admin_checkout_layouts_route",
        RouteContract(
            response_schema=ok_envelope_for(CheckoutLayoutListOut),
            models=(CheckoutLayoutListOut,),
        ),
    )
    register_contract(
        "admin_checkout_layout_copy_route",
        RouteContract(
            request_model=CheckoutLayoutCopyBody,
            response_schema=item_response,
            models=(CheckoutLayoutCopyBody, CheckoutLayoutItemOut),
        ),
    )
    register_contract(
        "admin_checkout_layout_import_route",
        RouteContract(
            request_model=CheckoutLayoutSaveBody,
            response_schema=ok_envelope_for(CheckoutLayoutImportOut),
            models=(CheckoutLayoutSaveBody, CheckoutLayoutImportOut),
        ),
    )
    register_contract(
        "admin_checkout_layout_save_route",
        RouteContract(
            request_model=CheckoutLayoutUpdateBody,
            response_schema=item_response,
            models=(CheckoutLayoutUpdateBody, CheckoutLayoutItemOut),
        ),
    )
    register_contract(
        "admin_checkout_layout_delete_route", RouteContract(response_schema=GENERIC_OK_RESPONSE)
    )
    register_contract(
        "admin_checkout_layout_active_route",
        RouteContract(
            request_model=CheckoutLayoutActiveBody,
            response_schema=ok_envelope_for(CheckoutLayoutActiveOut),
            models=(CheckoutLayoutActiveBody, CheckoutLayoutActiveOut),
        ),
    )
    upload = RouteContract(
        request_content={"multipart/form-data": _UPLOAD_SCHEMA},
        response_schema=ok_envelope_for(CheckoutLayoutAssetOut),
        models=(CheckoutLayoutAssetOut,),
    )
    pictures = RouteContract(
        response_schema=ok_envelope_for(CheckoutPictureListOut),
        models=(CheckoutPictureListOut, CheckoutPictureInUseOut, CheckoutPictureBlockedOut),
    )
    delete = RouteContract(
        response_schema=GENERIC_OK_RESPONSE,
        query_parameters=(
            {
                "name": "confirmed",
                "in": "query",
                "required": False,
                "description": "Keys of the templates that may lose the picture",
                "schema": {"type": "string"},
            },
        ),
    )
    for name, route_contract in (
        ("admin_checkout_layout_asset_upload_route", upload),
        ("admin_checkout_pictures_route", pictures),
        ("admin_checkout_picture_delete_route", delete),
    ):
        register_contract(name, route_contract)
    register_contract(
        "checkout_layout_asset_route",
        RouteContract(
            response_schema=BINARY_RESPONSE_SCHEMA,
            response_content_type="image/*",
            security=[],
        ),
    )
