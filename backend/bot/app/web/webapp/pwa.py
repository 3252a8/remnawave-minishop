"""Install metadata for the public customer cabinet."""

from aiohttp import web

from bot.app.web.context import get_settings

from .asset_paths import ASSET_DIR, WEBAPP_DEFAULT_FAVICON_DIGEST, WEBAPP_FAVICON_PATH
from .assets import _webapp_page_title
from .assets_branding import (
    _resolve_webapp_favicon_url,
    _resolve_webapp_logo_url,
    _webapp_generated_favicon_digest,
)
from .response_helpers import json_response


async def pwa_manifest_route(request: web.Request) -> web.Response:
    settings = get_settings(request)
    if not settings.WEBAPP_ENABLED:
        raise web.HTTPNotFound()
    name = _webapp_page_title(settings)
    mark = _resolve_webapp_favicon_url(settings, _resolve_webapp_logo_url(settings))
    digest = _webapp_generated_favicon_digest(mark)
    if digest and mark.endswith("/favicon.svg"):
        icons = [{"src": mark, "sizes": "any", "type": "image/svg+xml"}]
    else:
        base = f"{WEBAPP_FAVICON_PATH}/{digest or WEBAPP_DEFAULT_FAVICON_DIGEST}"
        icons = [
            {"src": f"{base}/icon-{size}.png", "sizes": f"{size}x{size}", "type": "image/png"}
            for size in (192, 512)
        ]
    return json_response(
        {
            "id": "/home",
            "start_url": "/home",
            "scope": "/",
            "name": name,
            "short_name": name[:32],
            "display": "standalone",
            "icons": icons,
        },
        content_type="application/manifest+json",
        headers={"Cache-Control": "no-store"},
    )


async def pwa_worker_route(request: web.Request) -> web.StreamResponse:
    if not get_settings(request).WEBAPP_ENABLED:
        raise web.HTTPNotFound()
    response = web.FileResponse(
        ASSET_DIR / "webapp-sw.js",
        headers={"Cache-Control": "no-cache", "Service-Worker-Allowed": "/"},
    )
    response.content_type = "text/javascript"
    return response
