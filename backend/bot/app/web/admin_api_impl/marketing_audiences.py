"""Manage named audience definitions and inspect the same membership used for delivery."""

from datetime import UTC, datetime
from typing import Annotated, Literal
from uuid import UUID

from aiohttp import web
from pydantic import Field, StringConstraints
from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from bot.app.web.context import get_session_factory
from bot.app.web.http_contracts import HttpBodyModel, HttpResponseModel
from bot.app.web.request_parsing import parse_body_or_400
from bot.app.web.route_contracts import RouteContract, ok_envelope_for, register_contract
from bot.services.audience_segmentation import AudienceNotFoundError, AudienceUnavailableError
from bot.services.client_version_audiences import parse_client_rule
from bot.services.device_platform_audiences import DeviceInventoryUnavailable
from bot.services.marketing_audiences import (
    AudienceFilters,
    matching_device_facts,
    matching_users,
    saved_definitions,
)
from bot.services.users_table_extensions import users_table_extensions
from bot.utils.traffic_reset import aware_utc
from db.client_audience import ClientAudience, SavedAudience
from db.dal.user_subscription_plans import get_user_subscription_plans
from db.models import User

from .auth import _require_admin_user_id
from .broadcast import _resolve_audience_service
from .common import _error, _ok, _premium_traffic_list_payload
from .users_common import _bulk_user_avatar_keys
from .users_detail import _bulk_active_subscriptions_for_users, _bulk_user_payment_summaries
from .users_listing import _bulk_user_statuses


class SavedAudienceItem(HttpResponseModel):
    target: str
    name: str
    filters: AudienceFilters


class AudienceCatalog(HttpResponseModel):
    saved: list[SavedAudienceItem]
    tariffs: dict[str, str]
    extension_filters: list[dict]


class AudienceEdit(HttpBodyModel):
    id: UUID
    action: Literal["save", "remove"] = "save"
    legacy_target: str | None = Field(default=None, max_length=64)
    name: Annotated[str, StringConstraints(strip_whitespace=True, max_length=100)] = ""
    filters: AudienceFilters = Field(default_factory=AudienceFilters)


class AudienceReference(HttpResponseModel):
    target: str


AudienceMemberSort = Literal[
    "user_asc",
    "user_desc",
    "status_asc",
    "status_desc",
    "expires_asc",
    "expires_desc",
    "registered_asc",
    "registered_desc",
    "payments_asc",
    "payments_desc",
]


class AudienceMembersBody(HttpBodyModel):
    target: str | None = Field(default=None, min_length=1, max_length=64)
    filters: AudienceFilters | None = None
    page: int = Field(default=0, ge=0)
    page_size: int = Field(default=25, ge=1, le=100)
    # Omitted: the stable internal id order. The order applies to the whole
    # audience, so every page continues the same sorted list.
    sort: AudienceMemberSort | None = None


class AudienceDeviceFact(HttpResponseModel):
    platform: str
    model: str
    client: str


class AudienceMember(HttpResponseModel):
    user_id: int
    minishop_id: str
    name: str
    # The users list builds its display name from these; ``name`` keeps the
    # combined fallback for older clients.
    first_name: str | None = None
    last_name: str | None = None
    username: str | None = None
    # The avatar sources of the users list: the cached Telegram photo behind
    # the admin proxy, the Telegram photo URL, and the email for Gravatar.
    avatar_url: str | None = None
    telegram_photo_url: str | None = None
    email: str | None = None
    status: str
    is_banned: bool
    tariff_key: str | None
    is_trial: bool
    registered_at: datetime | None
    expires_at: str | None
    payments_count: int
    has_telegram: bool
    has_email: bool
    has_referrer: bool
    premium_state: str | None
    devices: list[AudienceDeviceFact]


class AudienceMembers(HttpResponseModel):
    users: list[AudienceMember]
    total: int


# Keeps each IN (...) list well below the driver's bind-parameter limit.
_MEMBER_SORT_CHUNK = 5000
_MEMBER_STATUS_ORDER = {
    "active": 0,
    "limited": 1,
    "expired": 2,
    "disabled": 3,
    "bot_only": 4,
    "banned": 5,
}


def _member_name(
    first_name: str | None, last_name: str | None, username: str | None, email: str | None
) -> str:
    """The users list display name: full name, then @username, then email."""
    full = " ".join(x for x in (first_name, last_name) if x).strip()
    return full or (f"@{username}" if username else "") or (email or "")


async def _sorted_member_ids(
    session: AsyncSession, ids: list[int], sort: AudienceMemberSort
) -> list[int]:
    """Order the whole audience by one column; rows without a value go last."""
    field, _, direction = sort.rpartition("_")
    # (number, text): counts and status ranks fill the number, names and ISO
    # dates (all UTC, so they sort as text) fill the text.
    keys: dict[int, tuple[int, str]] = {}
    for start in range(0, len(ids), _MEMBER_SORT_CHUNK):
        chunk = ids[start : start + _MEMBER_SORT_CHUNK]
        if field == "payments":
            summaries = await _bulk_user_payment_summaries(session, chunk)
            for uid in chunk:
                keys[uid] = (int(summaries.get(uid, {}).get("count") or 0), "")
            continue
        if field == "expires":
            statuses = await _bulk_user_statuses(session, chunk)
            for uid in chunk:
                if end_date := statuses[uid]["end_date"]:
                    keys[uid] = (0, end_date)
            continue
        rows = await session.execute(
            select(
                User.user_id,
                User.first_name,
                User.last_name,
                User.username,
                User.email,
                User.minishop_id,
                User.registration_date,
                User.is_banned,
            ).where(User.user_id.in_(chunk))
        )
        statuses = await _bulk_user_statuses(session, chunk) if field == "status" else {}
        for uid, first, last, username, email, minishop_id, registered, banned in rows:
            if field == "user":
                name = _member_name(first, last, username, email) or str(minishop_id or uid)
                keys[uid] = (0, name.lstrip("@").casefold())
            elif field == "registered":
                if registered_at := aware_utc(registered):
                    keys[uid] = (0, registered_at.isoformat())
            else:
                status = "banned" if banned else str(statuses[uid]["status"])
                keys[uid] = (_MEMBER_STATUS_ORDER.get(status, len(_MEMBER_STATUS_ORDER)), "")
    present = [uid for uid in ids if uid in keys]
    missing = [uid for uid in ids if uid not in keys]
    # ``ids`` is ascending, and a stable sort keeps that order between equal values.
    present.sort(key=keys.__getitem__, reverse=direction == "desc")
    return present + missing


async def admin_audiences_route(request: web.Request) -> web.Response:
    _require_admin_user_id(request)
    service = _resolve_audience_service(request)
    rows = await saved_definitions(get_session_factory(request))
    tariffs = getattr(getattr(service.settings, "tariffs_config", None), "tariffs", ())
    saved = [{"target": r.target, "name": r.name, "filters": r.filters} for r in rows]
    async with service.session_factory() as session:
        for key in await session.scalars(
            select(ClientAudience.target).order_by(ClientAudience.target)
        ):
            rule = parse_client_rule(key)
            if rule:
                saved.append(
                    {
                        "target": key,
                        "name": rule.label,
                        "filters": {
                            "app": rule.app,
                            "version": key.split(":")[3],
                            "comparison": "lt",
                            "platform": rule.platform,
                        },
                    }
                )
    return _ok(
        {
            "saved": saved,
            "tariffs": {
                str(t.key): str(
                    t.names.get(getattr(service.settings, "DEFAULT_LANGUAGE", "en"))
                    or t.names.get("en")
                    or t.key
                )
                for t in tariffs
            },
            "extension_filters": users_table_extensions().metadata()["extension_filters"],
        }
    )


async def admin_audience_save_route(request: web.Request) -> web.Response:
    _require_admin_user_id(request)
    body = await parse_body_or_400(request, AudienceEdit)
    target = f"saved:{body.id.hex}"
    if body.legacy_target and not parse_client_rule(body.legacy_target):
        return _error(400, "invalid_client_audience")
    if body.action == "save" and not body.name:
        return _error(400, "audience_name_required")
    async with get_session_factory(request)() as session, session.begin():
        if body.legacy_target:
            await session.execute(
                delete(ClientAudience).where(ClientAudience.target == body.legacy_target)
            )
        if body.action == "remove":
            await session.execute(delete(SavedAudience).where(SavedAudience.target == target))
        else:
            values = {"name": body.name, "filters": body.filters.model_dump(exclude_defaults=True)}
            await session.execute(
                insert(SavedAudience)
                .values(target=target, **values)
                .on_conflict_do_update(index_elements=["target"], set_=values)
            )
    return _ok({"target": target})


async def admin_audience_members_route(request: web.Request) -> web.Response:
    _require_admin_user_id(request)
    body = await parse_body_or_400(request, AudienceMembersBody)
    service = _resolve_audience_service(request)
    target = body.target.strip().lower() if body.target is not None else None
    if (body.filters is None) == (target is None):
        return _error(400, "invalid_audience")
    try:
        if body.filters is not None:
            matched = await matching_users(
                service.session_factory, service.panel_service, service.settings, body.filters
            )
        elif target and service.has_target(target):
            if not service.is_target_available(target):
                raise AudienceUnavailableError(target)
            matched = await service.resolve_user_ids(target)
        else:
            return _error(404, "audience_not_found")
    except AudienceNotFoundError:
        return _error(404, "audience_not_found")
    except (AudienceUnavailableError, DeviceInventoryUnavailable):
        return _error(503, "audience_unavailable")
    ids = sorted(set(matched))
    if body.sort:
        async with get_session_factory(request)() as session:
            ids = await _sorted_member_ids(session, ids, body.sort)
    start = body.page * body.page_size
    page_ids = ids[start : start + body.page_size]
    if not page_ids:
        return _ok({"users": [], "total": len(ids)})
    sessions = get_session_factory(request)
    filters = body.filters
    async with sessions() as session:
        if target and target.startswith("saved:"):
            saved = await session.get(SavedAudience, target)
            if saved is None:
                return _error(404, "audience_not_found")
            filters = AudienceFilters.model_validate(saved.filters)
        elif target and (rule := parse_client_rule(target)):
            filters = AudienceFilters(
                app=rule.app, platform=rule.platform, version=target.split(":")[3]
            )
        position = {uid: index for index, uid in enumerate(page_ids)}
        rows = sorted(
            await session.scalars(select(User).where(User.user_id.in_(page_ids))),
            key=lambda user: position[int(user.user_id)],
        )
        statuses = await _bulk_user_statuses(session, page_ids)
        plans = await get_user_subscription_plans(session, page_ids, now=datetime.now(UTC))
        payments = await _bulk_user_payment_summaries(session, page_ids)
        avatar_keys = await _bulk_user_avatar_keys(session, page_ids)
        premium = (
            await _bulk_active_subscriptions_for_users(session, page_ids)
            if filters and filters.premium_traffic != "all"
            else {}
        )
    try:
        devices = await matching_device_facts(
            sessions, service.panel_service, page_ids, filters, target
        )
    except DeviceInventoryUnavailable:
        return _error(503, "audience_unavailable")
    users = []
    for u in rows:
        uid = int(u.user_id)
        plan = plans.get(uid) or {}
        status = statuses[uid]
        users.append(
            {
                "user_id": uid,
                "minishop_id": str(u.minishop_id or ""),
                "name": _member_name(u.first_name, u.last_name, u.username, u.email)
                or str(u.minishop_id or uid),
                "first_name": u.first_name,
                "last_name": u.last_name,
                "username": u.username,
                "avatar_url": (
                    f"/api/admin/users/{uid}/avatar?v={avatar_keys[uid]}"
                    if uid in avatar_keys
                    else None
                ),
                "telegram_photo_url": u.telegram_photo_url,
                "email": u.email,
                "is_banned": bool(u.is_banned),
                "status": status["status"],
                "expires_at": status["end_date"],
                "tariff_key": plan.get("tariff_key"),
                "is_trial": bool(plan.get("is_trial")),
                "registered_at": u.registration_date.isoformat() if u.registration_date else None,
                "payments_count": int(payments.get(uid, {}).get("count") or 0),
                "has_telegram": u.telegram_id is not None,
                "has_email": u.email is not None,
                "has_referrer": bool(u.referred_by_id),
                "premium_state": _premium_traffic_list_payload(premium.get(uid))["state"]
                if filters and filters.premium_traffic != "all"
                else None,
                "devices": devices.get(uid, []),
            }
        )
    return _ok({"users": users, "total": len(ids)})


register_contract(
    "admin_audiences_route",
    RouteContract(response_schema=ok_envelope_for(AudienceCatalog), models=(AudienceCatalog,)),
)
register_contract(
    "admin_audience_save_route",
    RouteContract(
        request_model=AudienceEdit,
        response_schema=ok_envelope_for(AudienceReference),
        models=(AudienceReference,),
    ),
)
register_contract(
    "admin_audience_members_route",
    RouteContract(
        request_model=AudienceMembersBody,
        response_schema=ok_envelope_for(AudienceMembers),
        models=(AudienceMembers,),
    ),
)
