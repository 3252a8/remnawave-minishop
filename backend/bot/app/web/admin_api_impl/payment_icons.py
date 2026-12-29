"""Serve the payment icons uploaded before they moved to the media library.

A shop's settings may still name one; a new picture is uploaded and chosen in the library
(``checkout_layouts.py``).
"""

from aiohttp import web

from bot.payment_providers.icon_assets import PAYMENT_ICON_FILENAME, PAYMENT_ICON_PATH

from .themes import WEBAPP_UPLOADED_LOGO_DIR

ICON_DIR = WEBAPP_UPLOADED_LOGO_DIR.parent / "payment-icons"


async def payment_icon_asset_route(request: web.Request) -> web.StreamResponse:
    name = request.match_info["filename"]
    if not PAYMENT_ICON_FILENAME.fullmatch(name) or not (ICON_DIR / name).is_file():
        raise web.HTTPNotFound()
    response = web.FileResponse(
        ICON_DIR / name,
        headers={
            "Cache-Control": "public, max-age=31536000, immutable",
            "X-Content-Type-Options": "nosniff",
            "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; sandbox",
        },
    )
    response.content_type = "image/svg+xml" if name.endswith(".svg") else "image/png"
    return response


def setup_payment_icon_routes(router: web.UrlDispatcher) -> None:
    router.add_get(PAYMENT_ICON_PATH + "/{filename}", payment_icon_asset_route)
