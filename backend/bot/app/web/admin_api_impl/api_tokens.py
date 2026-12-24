"""Administrator API tokens: issue, list and revoke credentials for agents.

These routes are reachable only from a signed-in admin session: the ``api-tokens``
area is denied to API tokens themselves, so a token can never mint or extend
access. Every administrator manages their own tokens; owners see and can revoke
every administrator's tokens.
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime
from typing import Literal

from aiohttp import web
from pydantic import BaseModel, Field

from bot.app.web.admin_mcp.catalog import AdminCatalog, admin_catalog_for
from bot.app.web.context import get_session_factory
from bot.app.web.request_parsing import parse_body_or_400
from bot.app.web.route_contracts import RouteContract, ok_envelope_for, register_contract
from bot.services.account_roles import ROLE_OWNER, has_role
from bot.services.admin_api_tokens import (
    MAX_EXPIRY_DAYS,
    MAX_SCOPES,
    TOKEN_NAME_MAX_LENGTH,
    TOKEN_PREFIX,
    InvalidScopesError,
    expiry_from_days,
    is_active,
    issue_token,
    normalize_name,
    normalize_scopes,
)
from db.auth_models import AdminApiToken
from db.dal import admin_api_token_dal, message_log_dal
from db.models import User

from .auth import _require_admin_user_id
from .common import _error, _ok

logger = logging.getLogger(__name__)

MCP_PATH = "/api/admin/mcp"

TokenStatus = Literal["active", "expired", "revoked"]


class AdminApiTokenCreateBody(BaseModel):
    name: str = Field(min_length=1, max_length=TOKEN_NAME_MAX_LENGTH)
    scopes: list[str] = Field(min_length=1, max_length=MAX_SCOPES)
    expires_in_days: int | None = Field(default=90, ge=1, le=MAX_EXPIRY_DAYS)


class AdminApiTokenOut(BaseModel):
    token_id: int
    name: str
    token_hint: str
    scopes: list[str]
    status: TokenStatus
    owner_user_id: int
    owner_label: str | None
    is_own: bool
    created_at: str | None
    expires_at: str | None
    last_used_at: str | None
    last_used_ip: str | None
    revoked_at: str | None


class AdminApiAreaOut(BaseModel):
    area: str
    read_operations: int
    write_operations: int
    high_risk_read: bool
    high_risk_write: bool


class AdminApiTokensListOut(BaseModel):
    tokens: list[AdminApiTokenOut]
    areas: list[AdminApiAreaOut]
    mcp_path: str
    token_prefix: str
    is_owner: bool


class AdminApiTokenCreatedOut(BaseModel):
    token: AdminApiTokenOut
    secret: str


register_contract(
    "admin_api_tokens_list_route",
    RouteContract(
        response_schema=ok_envelope_for(AdminApiTokensListOut),
        models=(AdminApiTokensListOut, AdminApiTokenOut, AdminApiAreaOut),
    ),
)
register_contract(
    "admin_api_token_create_route",
    RouteContract(
        request_model=AdminApiTokenCreateBody,
        response_schema=ok_envelope_for(AdminApiTokenCreatedOut),
        models=(AdminApiTokenCreateBody, AdminApiTokenCreatedOut, AdminApiTokenOut),
    ),
)
register_contract(
    "admin_api_token_revoke_route",
    RouteContract(
        response_schema=ok_envelope_for(AdminApiTokenOut, key="token"),
        models=(AdminApiTokenOut,),
    ),
)


def _iso(value: datetime | None) -> str | None:
    return value.isoformat() if value is not None else None


def _owner_label(owner: User | None) -> str | None:
    if owner is None:
        return None
    for value in (owner.email, owner.username, owner.minishop_id):
        if value:
            return str(value)
    return str(owner.user_id)


def _token_status(token: AdminApiToken, now: datetime) -> TokenStatus:
    if token.revoked_at is not None:
        return "revoked"
    if not is_active(revoked_at=None, expires_at=token.expires_at, now=now):
        return "expired"
    return "active"


def _token_out(
    token: AdminApiToken,
    owner: User | None,
    *,
    actor_id: int,
    now: datetime,
) -> AdminApiTokenOut:
    return AdminApiTokenOut(
        token_id=int(token.token_id),
        name=str(token.name),
        token_hint=str(token.token_hint),
        scopes=[str(scope) for scope in (token.scopes or [])],
        status=_token_status(token, now),
        owner_user_id=int(token.owner_user_id),
        owner_label=_owner_label(owner),
        is_own=int(token.owner_user_id) == actor_id,
        created_at=_iso(token.created_at),
        expires_at=_iso(token.expires_at),
        last_used_at=_iso(token.last_used_at),
        last_used_ip=token.last_used_ip,
        revoked_at=_iso(token.revoked_at),
    )


def _areas_out(catalog: AdminCatalog) -> list[AdminApiAreaOut]:
    return [
        AdminApiAreaOut(
            area=area.area,
            read_operations=area.read_operations,
            write_operations=area.write_operations,
            high_risk_read=area.high_risk_read,
            high_risk_write=area.high_risk_write,
        )
        for area in catalog.areas
    ]


async def _audit(
    request: web.Request,
    *,
    actor: User | None,
    actor_id: int,
    event: str,
    content: str,
) -> None:
    try:
        async with get_session_factory(request)() as session:
            await message_log_dal.create_message_log(
                session,
                {
                    "user_id": actor_id,
                    "telegram_username": getattr(actor, "username", None),
                    "telegram_first_name": getattr(actor, "first_name", None),
                    "event_type": f"admin_api_token:{event}",
                    "content": content,
                    "is_admin_event": True,
                    "target_user_id": None,
                    "timestamp": datetime.now(UTC),
                },
            )
    except Exception:
        logger.exception("Failed to audit admin API token %s", event)


async def admin_api_tokens_list_route(request: web.Request) -> web.Response:
    actor_id = _require_admin_user_id(request)
    now = datetime.now(UTC)
    async with get_session_factory(request)() as session:
        is_owner = await has_role(session, actor_id, ROLE_OWNER)
        rows = await admin_api_token_dal.list_tokens(
            session, owner_user_id=None if is_owner else actor_id
        )
        tokens = [_token_out(token, owner, actor_id=actor_id, now=now) for token, owner in rows]
    listing = AdminApiTokensListOut(
        tokens=tokens,
        areas=_areas_out(admin_catalog_for(request.app)),
        mcp_path=MCP_PATH,
        token_prefix=TOKEN_PREFIX,
        is_owner=is_owner,
    )
    return _ok(listing.model_dump())


async def admin_api_token_create_route(request: web.Request) -> web.Response:
    actor_id = _require_admin_user_id(request)
    payload = await parse_body_or_400(request, AdminApiTokenCreateBody)
    catalog = admin_catalog_for(request.app)
    try:
        name = normalize_name(payload.name)
        scopes = normalize_scopes(payload.scopes, catalog.area_names)
        expires_at = expiry_from_days(payload.expires_in_days)
    except InvalidScopesError as exc:
        return _error(400, exc.code, exc.scope or exc.code)
    except ValueError as exc:
        return _error(400, str(exc))

    issued = issue_token()
    now = datetime.now(UTC)
    async with get_session_factory(request)() as session:
        token = await admin_api_token_dal.create_token(
            session,
            owner_user_id=actor_id,
            name=name,
            token_hash=issued.token_hash,
            token_hint=issued.hint,
            scopes=scopes,
            expires_at=expires_at,
        )
        await session.commit()
        await session.refresh(token)
        actor = await session.get(User, actor_id)
        token_out = _token_out(token, actor, actor_id=actor_id, now=now)

    expiry = token_out.expires_at or "never"
    await _audit(
        request,
        actor=actor,
        actor_id=actor_id,
        event="created",
        content=(
            f'api token #{token_out.token_id} "{name}" created; '
            f"scopes={','.join(scopes)}; expires={expiry}"
        ),
    )
    created = AdminApiTokenCreatedOut(token=token_out, secret=issued.secret)
    return _ok(created.model_dump())


async def admin_api_token_revoke_route(request: web.Request) -> web.Response:
    actor_id = _require_admin_user_id(request)
    try:
        token_id = int(request.match_info["token_id"])
    except (KeyError, TypeError, ValueError):
        return _error(400, "invalid_token_id")
    now = datetime.now(UTC)
    async with get_session_factory(request)() as session:
        token = await admin_api_token_dal.get_token(session, token_id)
        if token is None:
            return _error(404, "api_token_not_found")
        is_owner = await has_role(session, actor_id, ROLE_OWNER)
        if int(token.owner_user_id) != actor_id and not is_owner:
            return _error(403, "forbidden")
        revoked = await admin_api_token_dal.revoke_token(
            session, token, actor_user_id=actor_id, now=now
        )
        owner = await session.get(User, int(token.owner_user_id))
        actor = await session.get(User, actor_id)
        token_out = _token_out(token, owner, actor_id=actor_id, now=now)
        await session.commit()

    if revoked:
        await _audit(
            request,
            actor=actor,
            actor_id=actor_id,
            event="revoked",
            content=f'api token #{token_out.token_id} "{token_out.name}" revoked',
        )
    return _ok({"token": token_out.model_dump()})
