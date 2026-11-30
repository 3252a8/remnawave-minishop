"""Manage named audience definitions and inspect the same membership used for delivery."""

from datetime import UTC, datetime
from typing import Annotated, Literal
from uuid import UUID

from aiohttp import web
from pydantic import Field, StringConstraints
from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert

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


class AudienceMembersBody(HttpBodyModel):
    target: str | None = Field(default=None, min_length=1, max_length=64)
    filters: AudienceFilters | None = None
    page: int = Field(default=0, ge=0)
    page_size: int = Field(default=25, ge=1, le=100)


class AudienceDeviceFact(HttpResponseModel):
    platform: str
    model: str
    client: str


class AudienceMember(HttpResponseModel):
    user_id: int
    minishop_id: str
    name: str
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
        rows = list(
            await session.scalars(
                select(User).where(User.user_id.in_(page_ids)).order_by(User.user_id)
            )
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
                "name": " ".join(x for x in (u.first_name, u.last_name) if x)
                or u.username
                or str(u.minishop_id or uid),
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
