"""Authenticate admin API requests that carry an administrator API token."""

from __future__ import annotations

import logging
import secrets
from collections.abc import Awaitable, Callable, Mapping
from datetime import UTC, datetime

from aiohttp import web

from bot.app.web.context import ADMIN_API_TOKEN, get_session_factory, get_settings
from bot.app.web.response_helpers import json_response
from bot.plugins.loader import EXTERNAL_ADMIN_ROUTES
from bot.services.account_roles import api_token_actor_scope, is_admin
from bot.services.admin_api_tokens import (
    DENIED_AREAS,
    LAST_USED_TOUCH_INTERVAL,
    MCP_AREA,
    AdminApiTokenContext,
    access_for_method,
    area_for_path,
    hash_token,
    is_active,
    should_touch_last_used,
)
from bot.utils.request_security import request_client_ip
from db.dal import admin_api_token_dal, message_log_dal, user_dal

logger = logging.getLogger(__name__)

MCP_VIA_HEADER = "X-Minishop-Via"
MCP_VIA_VALUE = secrets.token_urlsafe(32)
_REALM = 'Bearer realm="minishop-admin"'

Handler = Callable[[web.Request], Awaitable[web.StreamResponse]]


def _unauthorized(code: str) -> web.Response:
    return json_response(
        {"ok": False, "error": code, "message": code},
        status=401,
        headers={"WWW-Authenticate": f'{_REALM}, error="invalid_token"'},
    )


def _forbidden(code: str, *, required_scope: str | None = None) -> web.Response:
    body: dict[str, object] = {"ok": False, "error": code, "message": code}
    headers: dict[str, str] = {}
    if required_scope is not None:
        body["required_scope"] = required_scope
        headers["WWW-Authenticate"] = (
            f'{_REALM}, error="insufficient_scope", scope="{required_scope}"'
        )
    return json_response(body, status=403, headers=headers or None)


def _route_canonical(request: web.Request) -> str:
    resource = request.match_info.route.resource
    canonical = getattr(resource, "canonical", None) if resource is not None else None
    return str(canonical) if canonical else request.path


def token_client_ip(request: web.Request) -> str | None:
    settings = get_settings(request)
    return request_client_ip(request, trusted_proxies=settings.trusted_proxies) or request.remote


def is_api_token_request(request: web.Request) -> bool:
    """Return whether ``request`` was authenticated by an admin API token."""
    return isinstance(request, Mapping) and request.get(ADMIN_API_TOKEN) is not None


async def authenticate_admin_api_token(
    request: web.Request,
    handler: Handler,
    secret: str,
) -> web.StreamResponse:
    """Serve ``request`` as the token's owner, within the token's scopes."""

    try:
        token_hash = hash_token(secret)
    except ValueError:
        return _unauthorized("invalid_api_token")

    path = _route_canonical(request)
    external = request.app.get(EXTERNAL_ADMIN_ROUTES, set())
    area = area_for_path(path, external=(request.method, path) in external)
    access = access_for_method(request.method)
    now = datetime.now(UTC)
    async with get_session_factory(request)() as session:
        token = await admin_api_token_dal.get_token_by_hash(session, token_hash)
        if token is None or not is_active(
            revoked_at=token.revoked_at, expires_at=token.expires_at, now=now
        ):
            return _unauthorized("invalid_api_token")

        owner_id = int(token.owner_user_id)
        owner = await user_dal.get_user_by_id(session, owner_id)
        if (
            owner is None
            or bool(getattr(owner, "is_banned", False))
            or not await is_admin(session, owner_id)
        ):
            return _forbidden("api_token_owner_not_admin")

        context = AdminApiTokenContext(
            token_id=int(token.token_id),
            name=str(token.name),
            owner_user_id=owner_id,
            scopes=tuple(str(scope) for scope in (token.scopes or [])),
            expires_at=token.expires_at,
        )
        # Admin and token management stay closed whatever the scopes say, so no scope is named.
        # The MCP endpoint is a denied scope area too, but any valid token may call it.
        if area is None or (area in DENIED_AREAS and path != "/api/admin/mcp"):
            return _forbidden("api_token_forbidden_area")
        if area != MCP_AREA and not context.allows(area, access):
            return _forbidden("insufficient_scope", required_scope=f"{area}:{access}")

        if should_touch_last_used(token.last_used_at, now=now):
            await admin_api_token_dal.touch_last_used(
                session,
                context.token_id,
                now=now,
                stale_before=now - LAST_USED_TOUCH_INTERVAL,
                ip=token_client_ip(request),
            )
            await session.commit()
        owner_telegram_id = owner.telegram_id
        owner_username = owner.username
        owner_first_name = owner.first_name

    request["admin_authorized"] = True
    request[ADMIN_API_TOKEN] = context
    if owner_telegram_id is not None:
        request["admin_telegram_id"] = int(owner_telegram_id)

    with api_token_actor_scope():
        response = await handler(request)
    if access == "write" and area != MCP_AREA and response.status < 400:
        await _audit_token_write(
            request,
            context,
            status=response.status,
            username=owner_username,
            first_name=owner_first_name,
        )
    return response


async def _audit_token_write(
    request: web.Request,
    context: AdminApiTokenContext,
    *,
    status: int,
    username: str | None,
    first_name: str | None,
) -> None:
    via = " via MCP" if request.headers.get(MCP_VIA_HEADER) == MCP_VIA_VALUE else ""
    content = (
        f"{request.method} {_route_canonical(request)}; status={status}; "
        f'api token #{context.token_id} "{context.name}"{via}'
    )
    try:
        async with get_session_factory(request)() as session:
            await message_log_dal.create_message_log(
                session,
                {
                    "user_id": context.owner_user_id,
                    "telegram_username": username,
                    "telegram_first_name": first_name,
                    "event_type": "admin_api_token:write",
                    "content": content,
                    "is_admin_event": True,
                    "target_user_id": None,
                    "timestamp": datetime.now(UTC),
                },
            )
    except Exception:
        logger.exception("Failed to audit admin API token #%s write", context.token_id)
