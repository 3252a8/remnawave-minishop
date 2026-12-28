"""Fonts of themes: an upload for the theme editor and the address a theme names one by.

A font a theme sets for a role (``style.type.<role>.file`` of ``builder.json``) lives in
the shop's media library, the store of the pictures (``checkout_layout_assets``), and is
served from the same path with its own extension:
``/api/checkout-layouts/assets/<sha256>.<woff2|woff|ttf|otf>``. It is never offered as a
picture: the list of pictures shows images only, and an address of a picture never
matches a font. A ZIP of the theme carries a copy (``theme_files.py``, kind ``fonts``).
"""

from __future__ import annotations

from aiohttp import web
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import defer

from bot.app.web.admin_api_impl.auth import _require_admin_user_id
from bot.app.web.admin_api_impl.common import _error, _ok
from bot.app.web.checkout_layouts import (
    _ASSET_HEADERS,
    _UPLOAD_SCHEMA,
    CheckoutLayoutAssetOut,
    _read_upload,
)
from bot.app.web.context import get_session_factory
from bot.app.web.route_contracts import (
    BINARY_RESPONSE_SCHEMA,
    RouteContract,
    ok_envelope_for,
    register_contract,
)
from bot.services.appearance_assets import (
    THEME_FONT_CONTENT_TYPES,
    CheckoutAsset,
    CheckoutAssetError,
    prepare_theme_font,
)
from config.checkout_art import CHECKOUT_LAYOUT_ASSET_PATH
from db.checkout_layout_models import CheckoutLayoutAsset

APPEARANCE_FONTS_PATH = "/api/admin/appearance/fonts"
_FONT_ROUTE = (
    CHECKOUT_LAYOUT_ASSET_PATH
    + "/{sha256:[0-9a-f]{64}}.{ext:"
    + "|".join(THEME_FONT_CONTENT_TYPES)
    + "}"
)


async def store_asset(request: web.Request, asset: CheckoutAsset) -> None:
    """Keeps a checked file in the media library; the same file is kept once."""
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
            # The same file came twice at once: the other copy is as good.
            await session.rollback()


async def admin_appearance_font_upload_route(request: web.Request) -> web.Response:
    _require_admin_user_id(request)
    if request.content_type != "multipart/form-data":
        return _error(400, "theme_font_invalid", "multipart file is required")
    try:
        body, _content_type, _filename = await _read_upload(request)
        asset = prepare_theme_font(body)
    except CheckoutAssetError as exc:
        # The reader of uploads is the pictures': its refusals under the names of a font.
        return _error(400, exc.code.replace("checkout_asset_", "theme_font_"), str(exc))
    await store_asset(request, asset)
    return _ok(CheckoutLayoutAssetOut(url=asset.url, sha256=asset.sha256).model_dump(mode="json"))


async def theme_font_route(request: web.Request) -> web.Response:
    sha256 = request.match_info["sha256"]
    content_type = THEME_FONT_CONTENT_TYPES[request.match_info["ext"]]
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
        raise web.HTTPNotFound(headers={"Cache-Control": "no-store"})
    headers = {**_ASSET_HEADERS, "ETag": etag}
    if unchanged:
        return web.Response(status=304, headers=headers)
    return web.Response(body=asset.body, content_type=content_type, headers=headers)


def setup_theme_font_routes(router: web.UrlDispatcher) -> None:
    router.add_post(APPEARANCE_FONTS_PATH, admin_appearance_font_upload_route)
    router.add_get(_FONT_ROUTE, theme_font_route)
    register_contract(
        "admin_appearance_font_upload_route",
        RouteContract(
            request_content={"multipart/form-data": _UPLOAD_SCHEMA},
            response_schema=ok_envelope_for(CheckoutLayoutAssetOut),
            models=(CheckoutLayoutAssetOut,),
        ),
    )
    register_contract(
        "theme_font_route",
        RouteContract(
            response_schema=BINARY_RESPONSE_SCHEMA,
            response_content_type="font/*",
            security=[],
        ),
    )
