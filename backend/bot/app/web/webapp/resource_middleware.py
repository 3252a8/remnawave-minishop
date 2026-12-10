"""Resource protection runs before route handlers and database-backed auditing."""

import re

from aiohttp import web
from aiohttp.typedefs import Handler

from bot.app.web.context import get_settings
from bot.app.web.session import extract_authenticated_user_id
from config.telegram_menu import CUSTOM_EMOJI_ID_RE

from .rate_limits import check_request_limits, client_ip, enforce_action_limit
from .response_helpers import json_response

_CODE_ROUTES = {
    "/api/promo/status",
    "/api/promo/apply",
    "/api/subscription/quote-promo",
    "/api/subscription/quote",
    "/api/payments",
    "/api/tariffs/change-payment",
}
_EMOJI_MEDIA_PREFIX = "/api/admin/telegram-emoji/media/"
_TICKET_EMOJI_MEDIA_RE = re.compile(
    r"/api/support/tickets/([1-9][0-9]{0,18})/emoji/([1-9][0-9]{0,19})"
)

# Plugin and theme effect files: content-addressed, the digest is in the path.
_PACKAGE_ASSET_RE = re.compile(
    r"/api/(?:extensions/assets/[a-z][a-z0-9-]{1,63}|theme-effects/assets/[A-Za-z0-9_-]{1,64})"
    r"/[a-f0-9]{64}/(?P<relative>.+)"
)


def _is_package_asset_path(path: str) -> bool:
    match = _PACKAGE_ASSET_RE.fullmatch(path)
    if match is None:
        return False
    relative = match["relative"]
    return "\\" not in relative and all(
        part not in {"", ".", ".."} and ":" not in part for part in relative.split("/")
    )


def _is_emoji_media_path(path: str) -> bool:
    if path == "/api/admin/telegram-emoji/previews":
        return True
    if path.startswith(_EMOJI_MEDIA_PREFIX):
        return CUSTOM_EMOJI_ID_RE.fullmatch(path.removeprefix(_EMOJI_MEDIA_PREFIX)) is not None
    match = _TICKET_EMOJI_MEDIA_RE.fullmatch(path)
    return bool(match and int(match[1]) <= 2_147_483_647)


@web.middleware
async def api_resource_middleware(request: web.Request, handler: Handler) -> web.StreamResponse:
    if request.path.startswith("/api/"):
        settings = get_settings(request)
        maximum = max(1, settings.WEBAPP_RATE_LIMIT_MAX_REQUESTS)
        user_id = extract_authenticated_user_id(request)
        quota = "api"
        multiplier = 4
        if user_id is not None and request.method == "GET" and _is_emoji_media_path(request.path):
            # Palettes and ticket messages load one protected image per emoji.
            # Keep reads bounded and independent of account actions; admin or
            # ticket ownership checks still run in the downstream media route.
            quota = "telegram-emoji-media"
            multiplier = 16
        elif (
            user_id is not None and request.method == "GET" and _is_package_asset_path(request.path)
        ):
            # A cold start loads the script, styles and assets of every plugin
            # view and of the theme effect at once. Counted against the API
            # quota, they pushed the plugin list and account requests into 429;
            # access checks still run in the asset routes.
            quota = "package-assets"
            multiplier = 16
        limits = [(f"{quota}:ip:{client_ip(request)}", maximum * multiplier * 2)]
        if user_id is not None:
            limits.append((f"{quota}:user:{user_id}", maximum * multiplier))
        blocked = await check_request_limits(
            request, limits, window_seconds=settings.WEBAPP_RATE_LIMIT_TTL_SECONDS
        )
        if blocked is not None:
            return blocked
        if user_id is not None:
            action = None
            if request.path in {"/api/tariffs/change", "/api/tariffs/change-payment"}:
                action = (
                    "payments_create"
                    if request.path.endswith("change-payment")
                    else "tariff_change"
                )
            elif request.path.startswith("/api/payments/"):
                action = "payment_status"
            if action:
                blocked = await enforce_action_limit(request, user_id=user_id, action=action)
                if blocked is not None:
                    return blocked
    return await handler(request)


@web.middleware
async def checkout_resource_middleware(
    request: web.Request, handler: Handler
) -> web.StreamResponse:
    if request.path in _CODE_ROUTES and request.can_read_body:
        if request.content_length is not None and request.content_length > 16384:
            return json_response({"ok": False, "error": "payload_too_large"}, status=413)
        request = request.clone(client_max_size=16384)
    if request.path in _CODE_ROUTES:
        user_id = extract_authenticated_user_id(request)
        if user_id is not None:
            blocked = await enforce_action_limit(request, user_id=user_id, action="code_checks")
            if blocked is not None:
                return blocked
    return await handler(request)
