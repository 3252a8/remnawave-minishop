from __future__ import annotations

from collections.abc import Mapping

from aiohttp import web

from bot.app.web.context import (
    ADMIN_API_TOKEN,
    get_settings,
)
from bot.app.web.webapp_auth import verify_webapp_session_token
from config.settings import Settings

WEBAPP_SESSION_COOKIE_NAME = "rw_webapp_session"


def extract_authenticated_user_id(request: web.Request) -> int | None:
    # Real requests are mappings with request-scoped storage; some callers pass
    # lightweight stand-ins that carry only headers and cookies.
    token_context = request.get(ADMIN_API_TOKEN) if isinstance(request, Mapping) else None
    if token_context is not None:
        return token_context.owner_user_id

    settings: Settings = get_settings(request)

    auth_header = request.headers.get("Authorization", "")
    if auth_header.startswith("Bearer "):
        user_id = verify_webapp_session_token(
            settings,
            auth_header.removeprefix("Bearer ").strip(),
        )
        if user_id:
            return user_id

    session_cookie = request.cookies.get(WEBAPP_SESSION_COOKIE_NAME)
    if session_cookie:
        return verify_webapp_session_token(settings, session_cookie)

    return None
