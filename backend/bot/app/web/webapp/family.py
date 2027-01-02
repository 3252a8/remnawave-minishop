"""Shared access in the customer's cabinet: the owner's side and the invited person's."""

from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable
from datetime import datetime
from typing import Annotated, Literal

from aiohttp import web
from pydantic import Field
from sqlalchemy.ext.asyncio import AsyncSession

from bot.app.web.context import (
    get_bot_username,
    get_session_factory,
    get_settings,
    get_subscription_service,
)
from bot.app.web.http_contracts import HttpBodyModel, HttpResponseModel
from bot.app.web.request_parsing import parse_body_or_400
from bot.services import family_access
from bot.services.account_roles import is_admin
from bot.services.family_access import FamilyAccessError, FamilyPlan, family_access_available
from bot.services.family_links import family_telegram_url, family_url
from bot.services.subscription_service_impl.core import SubscriptionService
from config.settings import Settings
from db.dal import device_name_dal, family_dal, subscription_dal, user_dal
from db.family_models import FamilyMember
from db.models import User

from .assets import _enforce_webapp_rate_limit
from .auth_common import _public_webapp_base_url
from .common import _invalidate_webapp_user_caches, _json_error, _require_user_id
from .devices import _device_hwid_token, _normalize_devices_response, _serialize_device
from .response_helpers import json_response

logger = logging.getLogger(__name__)

FamilyName = Annotated[str, Field(min_length=1, max_length=200)]
FamilyDevices = Annotated[int, Field(ge=1, le=1000)]


class FamilyInviteBody(HttpBodyModel):
    name: FamilyName
    devices: FamilyDevices
    share_premium: bool = False
    # The owner's own device card the invitation was started from.
    device_token: str | None = Field(default=None, max_length=128)


class FamilyMemberBody(HttpBodyModel):
    id: int
    name: FamilyName
    devices: FamilyDevices
    share_premium: bool = False


class FamilyCloseBody(HttpBodyModel):
    id: int
    # How the owner sees the person: a cancelled invitation must not end accepted access.
    status: Literal["invited", "active"] | None = None


class FamilyKeepBody(HttpBodyModel):
    ids: list[int] = Field(max_length=50)


class FamilyTokenBody(HttpBodyModel):
    token: str = Field(pattern=r"^[A-Za-z0-9_-]{43}$")


class FamilyDeviceView(HttpResponseModel):
    token: str
    name: str


class FamilyMemberView(HttpResponseModel):
    id: int
    name: str
    status: Literal["invited", "active"]
    devices: int
    occupied: int | None = None
    share_premium: bool
    invite_expires_at: datetime | None = None
    url: str | None = None
    telegram_url: str | None = None
    choose_until: datetime | None = None
    # The device this person used under the owner's account and still occupies there.
    old_device: FamilyDeviceView | None = None


class FamilyPlanView(HttpResponseModel):
    tariff_title: str
    seats: int
    capacity: int
    # None while the panel does not answer.
    occupied: int | None = None
    devices_left: int
    premium_title: str | None = None
    bigger_tariff_title: str | None = None
    bigger_tariff_seats: int | None = None
    bigger_tariff_devices: int | None = None


class FamilyAccessView(HttpResponseModel):
    """The access this customer has from somebody else."""

    owner_name: str
    devices: int
    occupied: int | None = None
    share_premium: bool
    ends_at: datetime | None = None


class FamilyInvitationView(HttpResponseModel):
    owner_name: str
    devices: int
    share_premium: bool
    conflict: str = ""
    own_subscription_ends_at: datetime | None = None


def _owner_name(owner: User | None) -> str:
    return str(getattr(owner, "first_name", "") or getattr(owner, "username", "") or "")


async def _panel_devices(
    service: SubscriptionService, panel_user_uuid: str | None
) -> list[dict[str, object]] | None:
    """Connected devices, ``None`` while the panel does not answer."""
    if not panel_user_uuid:
        return None
    try:
        response = await service.panel_service.get_user_devices(panel_user_uuid)
    except Exception:
        logger.exception("Failed to count devices for shared access")
        return None
    return None if response is None else _normalize_devices_response(response)


async def _occupied(
    session: AsyncSession, service: SubscriptionService, user_id: int
) -> list[dict[str, object]] | None:
    sub = await subscription_dal.get_active_subscription_by_user_id(session, user_id)
    return await _panel_devices(service, sub.panel_user_uuid if sub else None)


async def _owner_occupied(
    session: AsyncSession,
    service: SubscriptionService,
    owner_id: int,
    *,
    except_token: str | None = None,
) -> int:
    """Devices the owner uses. The one being handed over will leave the count."""
    devices = await _occupied(session, service, owner_id)
    if devices is None:
        raise FamilyAccessError("family_panel_unavailable", 502)
    return sum(_device_hwid_token(str(item.get("hwid") or "")) != except_token for item in devices)


def _plan_view(
    settings: Settings,
    plan: FamilyPlan,
    members: list[FamilyMember],
    occupied: int | None,
    language: str,
) -> FamilyPlanView | None:
    if plan.subscription is None or plan.tariff is None:
        return None
    catalog = settings.tariffs_config
    bigger = min(
        (
            item
            for item in (catalog.enabled_tariffs if catalog else [])
            if item.family_members > plan.seats
        ),
        key=lambda item: item.family_members,
        default=None,
    )
    if not plan.seats and bigger is None and not members:
        return None
    return FamilyPlanView(
        tariff_title=plan.tariff.name(language),
        seats=plan.seats,
        capacity=plan.capacity,
        occupied=occupied,
        # Without an answer of the panel nothing is offered that may be in use.
        devices_left=plan.devices_left(members, occupied) if occupied is not None else 0,
        premium_title=(plan.tariff.premium_name(language) or None)
        if plan.tariff.premium_squad_uuids
        else None,
        bigger_tariff_title=bigger.name(language) if bigger else None,
        bigger_tariff_seats=bigger.family_members if bigger else None,
        bigger_tariff_devices=(bigger.hwid_device_limit or 0) if bigger else None,
    )


async def _members_view(
    session: AsyncSession,
    service: SubscriptionService,
    members: list[FamilyMember],
    owner_devices: list[dict[str, object]],
    owner_id: int,
    *,
    base_url: str,
    bot_username: str | None,
) -> list[FamilyMemberView]:
    names = await device_name_dal.get_device_names(session, owner_id)
    views = []
    for member in members:
        view = FamilyMemberView(
            id=member.id,
            name=member.name,
            status="active" if member.status == family_dal.ACTIVE else "invited",
            devices=member.devices,
            share_premium=member.share_premium,
            choose_until=member.choose_until,
        )
        if member.status == family_dal.INVITED and member.token:
            view.invite_expires_at = member.invite_expires_at
            view.url = family_url(base_url, member.token)
            view.telegram_url = family_telegram_url(bot_username, member.token)
        elif member.member_id:
            used = await _occupied(session, service, int(member.member_id))
            view.occupied = len(used) if used is not None else None
            if used and member.device_token:
                for index, device in enumerate(owner_devices, start=1):
                    if _device_hwid_token(str(device.get("hwid") or "")) == member.device_token:
                        shown = _serialize_device(device, index, names, for_owner=True)
                        view.old_device = FamilyDeviceView(
                            token=member.device_token, name=str(shown.get("name") or "")
                        )
        views.append(view)
    return views


async def family_route(request: web.Request) -> web.Response:
    user_id = _require_user_id(request)
    settings = get_settings(request)
    service = get_subscription_service(request)
    async with get_session_factory(request)() as session:
        user = await user_dal.get_user_by_id(session, user_id)
        if user is None or user.is_banned:
            return _json_error(403, "access_denied", "Access denied")
        members = list(await family_dal.open_for_owner(session, user_id))
        enabled = family_access_available(settings, is_admin=await is_admin(session, user_id))
        access = None
        given = await family_dal.active_for_member(session, user_id)
        if given is not None:
            used = None if given.paused_at else await _occupied(session, service, user_id)
            sub = await subscription_dal.get_active_subscription_by_user_id(session, user_id)
            access = FamilyAccessView(
                owner_name=_owner_name(await user_dal.get_user_by_id(session, int(given.owner_id))),
                devices=given.devices,
                occupied=len(used) if used is not None else None,
                share_premium=given.share_premium,
                ends_at=sub.end_date if sub else None,
            )
        plan_view, member_views = None, []
        if enabled or members:
            plan = await family_access.owner_plan(session, service, user_id)
            devices = (
                await _panel_devices(service, plan.subscription.panel_user_uuid)
                if plan.subscription
                else []
            )
            language = user.language_code or settings.DEFAULT_LANGUAGE
            plan_view = _plan_view(
                settings, plan, members, None if devices is None else len(devices), language
            )
            member_views = await _members_view(
                session,
                service,
                members,
                devices or [],
                user_id,
                base_url=_public_webapp_base_url(settings, request),
                bot_username=get_bot_username(request),
            )
    return json_response(
        {
            "ok": True,
            "enabled": enabled,
            "plan": plan_view.model_dump(mode="json") if plan_view else None,
            "members": [view.model_dump(mode="json") for view in member_views],
            "access": access.model_dump(mode="json") if access else None,
        }
    )


async def _act(
    request: web.Request,
    action: str,
    run: Callable[[AsyncSession, SubscriptionService, int], Awaitable[list[int]]],
) -> web.Response:
    """One locked change followed by the caches of everybody it touched."""
    user_id = _require_user_id(request)
    limited = await _enforce_webapp_rate_limit(request, user_id=user_id, action=action)
    if limited is not None:
        return limited
    async with get_session_factory(request)() as session:
        try:
            people = await run(session, get_subscription_service(request), user_id)
            await session.commit()
        except FamilyAccessError as exc:
            await session.rollback()
            return _json_error(exc.status, exc.code, exc.code)
        except Exception:
            await session.rollback()
            # The body of an acceptance holds a bearer token, so it is not logged.
            logger.exception("Shared access action %s failed for user %s", action, user_id)
            return _json_error(502, "family_panel_unavailable", "family_panel_unavailable")
    await _invalidate_webapp_user_caches(
        get_settings(request), user_id, *people, include_devices=True
    )
    return json_response({"ok": True})


async def _require_enabled(session: AsyncSession, settings: Settings, user_id: int) -> None:
    if not family_access_available(settings, is_admin=await is_admin(session, user_id)):
        raise FamilyAccessError("family_disabled", 403)


async def family_invite_route(request: web.Request) -> web.Response:
    body = await parse_body_or_400(request, FamilyInviteBody)

    async def run(session: AsyncSession, service: SubscriptionService, user_id: int) -> list[int]:
        await _require_enabled(session, service.settings, user_id)
        await family_access.invite(
            session,
            service,
            user_id,
            name=body.name,
            devices=body.devices,
            share_premium=body.share_premium,
            occupied=await _owner_occupied(
                session, service, user_id, except_token=body.device_token
            ),
            device_token=body.device_token,
        )
        return []

    return await _act(request, "family-invite", run)


async def family_member_route(request: web.Request) -> web.Response:
    body = await parse_body_or_400(request, FamilyMemberBody)

    async def run(session: AsyncSession, service: SubscriptionService, user_id: int) -> list[int]:
        member = await session.get(FamilyMember, body.id)
        person = int(member.member_id) if member is not None and member.member_id else None
        used = await _occupied(session, service, person) if person else []
        if used is None:
            raise FamilyAccessError("family_panel_unavailable", 502)
        await family_access.change(
            session,
            service,
            user_id,
            body.id,
            name=body.name,
            devices=body.devices,
            share_premium=body.share_premium,
            occupied=await _owner_occupied(session, service, user_id),
            member_occupied=len(used),
        )
        return [person] if person else []

    return await _act(request, "family-member", run)


async def family_close_route(request: web.Request) -> web.Response:
    body = await parse_body_or_400(request, FamilyCloseBody)

    async def run(session: AsyncSession, service: SubscriptionService, user_id: int) -> list[int]:
        member = await session.get(FamilyMember, body.id)
        person = int(member.member_id) if member is not None and member.member_id else None
        await family_access.close(session, service, user_id, body.id, seen_as=body.status)
        return [person] if person else []

    return await _act(request, "family-close", run)


async def family_keep_route(request: web.Request) -> web.Response:
    body = await parse_body_or_400(request, FamilyKeepBody)

    async def run(session: AsyncSession, service: SubscriptionService, user_id: int) -> list[int]:
        people = [
            int(member.member_id)
            for member in await family_dal.open_for_owner(session, user_id)
            if member.member_id
        ]
        await family_access.keep_only(session, service, user_id, body.ids)
        return people

    return await _act(request, "family-keep", run)


async def family_leave_route(request: web.Request) -> web.Response:
    async def run(session: AsyncSession, service: SubscriptionService, user_id: int) -> list[int]:
        member = await family_dal.active_for_member(session, user_id)
        await family_access.leave(session, service, user_id)
        return [int(member.owner_id)] if member else []

    return await _act(request, "family-leave", run)


async def family_invitation_route(request: web.Request) -> web.Response:
    user_id = _require_user_id(request)
    body = await parse_body_or_400(request, FamilyTokenBody)
    limited = await _enforce_webapp_rate_limit(request, user_id=user_id, action="family-invitation")
    if limited is not None:
        return limited
    async with get_session_factory(request)() as session:
        try:
            member = await family_access.invitation(session, body.token, user_id)
        except FamilyAccessError as exc:
            return _json_error(exc.status, exc.code, exc.code)
        view = FamilyInvitationView(
            owner_name=_owner_name(await user_dal.get_user_by_id(session, int(member.owner_id))),
            devices=member.devices,
            share_premium=member.share_premium,
        )
        view.conflict, view.own_subscription_ends_at = await family_access.acceptance_conflict(
            session, user_id
        )
    return json_response({"ok": True, "invitation": view.model_dump(mode="json")})


async def family_accept_route(request: web.Request) -> web.Response:
    body = await parse_body_or_400(request, FamilyTokenBody)

    async def run(session: AsyncSession, service: SubscriptionService, user_id: int) -> list[int]:
        member = await family_access.accept(session, service, token=body.token, user_id=user_id)
        return [int(member.owner_id)]

    return await _act(request, "family-accept", run)
