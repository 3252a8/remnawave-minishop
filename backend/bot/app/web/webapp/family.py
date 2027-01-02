"""Shared access in the customer's cabinet: the owner's side and the invited person's."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable, Mapping, Sequence
from dataclasses import replace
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
from bot.services.family_access import (
    MAX_DEVICES,
    FamilyAccessError,
    FamilyPlan,
    family_access_available,
)
from bot.services.family_links import family_telegram_url, family_url
from bot.services.subscription_order_terms import gift_tariff
from bot.services.subscription_service_impl.core import SubscriptionService
from bot.services.subscription_service_impl.entitlement_helpers import subscription_is_shared
from bot.utils.text_sanitizer import name_for_others
from config.settings import Settings
from db.dal import device_name_dal, family_dal, subscription_dal, user_dal
from db.family_models import FamilyMember
from db.models import User

from .assets import _enforce_webapp_rate_limit
from .auth_common import _public_webapp_base_url
from .common import (
    _extract_authenticated_user_id,
    _invalidate_webapp_user_caches,
    _json_error,
    _require_user_id,
)
from .devices import _device_hwid_token, _normalize_devices_response, _serialize_device
from .family_avatar import embedded_avatar, owner_avatar_url
from .rate_limits import enforce_visitor_limit
from .response_helpers import json_response

logger = logging.getLogger(__name__)

FamilyName = Annotated[str, Field(min_length=1, max_length=200)]
# 0 is no limit: only a tariff without a device limit can give it.
FamilyDevices = Annotated[int, Field(ge=0, le=MAX_DEVICES)]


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


class FamilyTokenBody(HttpBodyModel):
    token: str = Field(pattern=r"^[A-Za-z0-9_-]{43}$")


class FamilyDeviceView(HttpResponseModel):
    token: str
    name: str


class FamilyMemberView(HttpResponseModel):
    id: int
    name: str
    status: Literal["invited", "active"]
    # 0 means no limit, as on the owner's tariff.
    devices: int
    occupied: int | None = None
    share_premium: bool
    invite_expires_at: datetime | None = None
    url: str | None = None
    telegram_url: str | None = None
    # There is no room for this person: the access closes then unless the owner frees some.
    closes_at: datetime | None = None
    # The device this person used under the owner's account and still occupies there.
    old_device: FamilyDeviceView | None = None


class FamilyPlanView(HttpResponseModel):
    tariff_title: str
    seats: int
    # 0 means no device limit: nothing is divided then.
    capacity: int
    # Most devices of one person on such a tariff; 0 means that it sets none.
    person_limit: int = 0
    # Regular traffic is one allowance for the owner and their people.
    shares_traffic: bool = False
    # None while the panel does not answer.
    occupied: int | None = None
    devices_left: int
    premium_title: str | None = None


class FamilyOfferView(HttpResponseModel):
    """The smallest tariff that lets this customer share with more people than now."""

    tariff_title: str
    seats: int
    # 0 means no device limit.
    devices: int
    # Most devices of one person there; 0 means that the tariff sets none.
    person_limit: int = 0


class FamilyExcessView(HttpResponseModel):
    """What has to be freed after the owner moved to a smaller tariff."""

    people: int
    devices: int
    # Unknown for a moment, until the shop has set the day and told the owner.
    until: datetime | None = None


class FamilyAccessView(HttpResponseModel):
    """The access this customer has from somebody else."""

    owner_name: str
    owner_avatar_url: str | None = None
    devices: int
    occupied: int | None = None
    share_premium: bool
    shares_traffic: bool = False
    ends_at: datetime | None = None


class FamilyInvitationView(HttpResponseModel):
    owner_name: str
    # The picture itself: whoever holds the link may have no account yet.
    owner_avatar_url: str | None = None
    devices: int
    share_premium: bool
    shares_traffic: bool = False
    conflict: str = ""
    own_subscription_ends_at: datetime | None = None


def _owner_name(owner: User | None) -> str:
    return name_for_others(owner.first_name, owner.username) if owner else ""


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
    session: AsyncSession,
    service: SubscriptionService,
    user_id: int,
    *,
    except_token: str | None = None,
) -> int:
    """Devices a customer uses. The one being handed over will leave the count."""
    sub = await subscription_dal.get_active_subscription_by_user_id(session, user_id)
    if sub is None:
        # Ended or suspended: nothing can be connected.
        return 0
    devices = await _panel_devices(service, sub.panel_user_uuid)
    if devices is None:
        raise FamilyAccessError("family_panel_unavailable", 502)
    return sum(_device_hwid_token(str(item.get("hwid") or "")) != except_token for item in devices)


def _plan_view(
    plan: FamilyPlan,
    members: list[FamilyMember],
    occupied: int | None,
    language: str,
) -> FamilyPlanView | None:
    if plan.subscription is None or plan.tariff is None:
        return None
    return FamilyPlanView(
        tariff_title=plan.tariff.name(language),
        seats=plan.seats,
        capacity=plan.capacity,
        person_limit=plan.person_limit,
        shares_traffic=bool(plan.tariff.monthly_gb),
        occupied=occupied,
        # Without an answer of the panel nothing is offered that may be in use.
        devices_left=0
        if plan.capacity and occupied is None
        else plan.devices_left(members, occupied or 0),
        premium_title=(plan.tariff.premium_name(language) or None)
        if plan.tariff.premium_squad_uuids
        else None,
    )


def _offer_view(
    service: SubscriptionService, plan: FamilyPlan, language: str
) -> FamilyOfferView | None:
    catalog = service.settings.tariffs_config
    tariff = min(
        (
            item
            for item in (catalog.enabled_tariffs if catalog else [])
            if item.family_members > plan.seats
        ),
        key=lambda item: item.family_members,
        default=None,
    )
    if tariff is None:
        return None
    devices = service._base_hwid_limit_for_tariff(tariff) or 0
    return FamilyOfferView(
        tariff_title=tariff.name(language),
        seats=tariff.family_members,
        devices=devices,
        person_limit=0 if devices else tariff.family_member_devices or 0,
    )


def _excess_view(plan: FamilyPlan, members: Sequence[FamilyMember]) -> FamilyExcessView | None:
    if plan.subscription is None or plan.tariff is None or plan.fits(members):
        return None
    return FamilyExcessView(
        people=max(0, len(members) - plan.seats),
        # The owner keeps one device.
        devices=max(0, plan.given(members) - plan.capacity + 1) if plan.capacity else 0,
        until=next((item.choose_until for item in members if item.choose_until), None),
    )


def _members_view(
    plan: FamilyPlan,
    members: list[FamilyMember],
    member_devices: Mapping[int, list[dict[str, object]] | None],
    owner_devices: list[dict[str, object]],
    names: dict[str, str],
    *,
    base_url: str,
    bot_username: str | None,
) -> list[FamilyMemberView]:
    views = []
    staying = {member.id for member in plan.staying(members)} if plan.tariff else set()
    for member in members:
        view = FamilyMemberView(
            id=member.id,
            name=member.name,
            status="active" if member.status == family_dal.ACTIVE else "invited",
            devices=plan.devices_of(member),
            share_premium=member.share_premium,
            closes_at=member.choose_until if plan.tariff and member.id not in staying else None,
        )
        if member.status == family_dal.INVITED and member.token:
            view.invite_expires_at = member.invite_expires_at
            view.url = family_url(base_url, member.token)
            view.telegram_url = family_telegram_url(bot_username, member.token)
        elif member.member_id:
            used = member_devices.get(member.id)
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
        # Panel profiles whose devices are counted: the person's own, the owner's, the members'.
        used_profile: str | None = None
        owner_profile: str | None = None
        member_profiles: dict[int, str | None] = {}
        given = await family_dal.active_for_member(session, user_id)
        if given is not None:
            sub = await subscription_dal.get_active_subscription_by_user_id(session, user_id)
            terms = gift_tariff(sub) if subscription_is_shared(sub) else None
            access = FamilyAccessView(
                owner_name=_owner_name(await user_dal.get_user_by_id(session, int(given.owner_id))),
                owner_avatar_url=await owner_avatar_url(session, int(given.owner_id)),
                devices=(terms.hwid_device_limit or 0) if terms else given.devices,
                # The owner's tariff may have lost its premium servers since.
                share_premium=bool(given.share_premium and terms and terms.premium_squad_uuids),
                shares_traffic=bool(terms and terms.monthly_gb),
                ends_at=sub.end_date if sub else None,
            )
            used_profile = sub.panel_user_uuid if sub and not given.paused_at else None
        plan = None
        names: dict[str, str] = {}
        if enabled or members:
            plan = await family_access.with_last_given(
                session,
                service,
                await family_access.owner_plan(session, service, user_id),
                members,
            )
            owner_profile = plan.subscription.panel_user_uuid if plan.subscription else None
            names = await device_name_dal.get_device_names(session, user_id)
        for member in members:
            if member.member_id:
                sub = await subscription_dal.get_active_subscription_by_user_id(
                    session, int(member.member_id)
                )
                member_profiles[member.id] = sub.panel_user_uuid if sub else None
    # Outside the session: a slow panel must not hold a database connection.
    used, devices, *member_devices = await asyncio.gather(
        *(
            _panel_devices(service, profile)
            for profile in (used_profile, owner_profile, *member_profiles.values())
        )
    )
    if access is not None:
        access.occupied = len(used) if used is not None else None
    plan_view, offer, excess, member_views = None, None, None, []
    if plan is not None:
        connected = dict(zip(member_profiles, member_devices, strict=True))
        plan = replace(plan, in_use={key: len(items or []) for key, items in connected.items()})
        language = user.language_code or settings.DEFAULT_LANGUAGE
        plan_view = _plan_view(plan, members, None if devices is None else len(devices), language)
        offer = _offer_view(service, plan, language) if enabled else None
        excess = _excess_view(plan, members)
        member_views = _members_view(
            plan,
            members,
            connected,
            devices or [],
            names,
            base_url=_public_webapp_base_url(settings, request),
            bot_username=get_bot_username(request),
        )
    return json_response(
        {
            "ok": True,
            "enabled": enabled,
            "active": plan is not None and plan.subscription is not None,
            "plan": plan_view.model_dump(mode="json") if plan_view else None,
            "offer": offer.model_dump(mode="json") if offer else None,
            "excess": excess.model_dump(mode="json") if excess else None,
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
        plan = await family_access.owner_plan(session, service, user_id)
        await family_access.invite(
            session,
            service,
            user_id,
            name=body.name,
            devices=body.devices,
            share_premium=body.share_premium,
            # Without a device limit the panel has no say: its silence must not stop the owner.
            occupied=await _occupied(session, service, user_id, except_token=body.device_token)
            if plan.capacity
            else None,
            device_token=body.device_token,
        )
        return []

    return await _act(request, "family-invite", run)


async def family_member_route(request: web.Request) -> web.Response:
    body = await parse_body_or_400(request, FamilyMemberBody)

    async def run(session: AsyncSession, service: SubscriptionService, user_id: int) -> list[int]:
        member = await session.get(FamilyMember, body.id)
        if member is None or member.owner_id != user_id:
            raise FamilyAccessError("family_member_not_found", 404)
        person = int(member.member_id) if member.member_id else None
        plan = await family_access.owner_plan(session, service, user_id)
        # A new name alone changes nothing in the panel.
        counted = body.devices not in (member.devices, plan.devices_of(member))
        await family_access.change(
            session,
            service,
            user_id,
            body.id,
            name=body.name,
            devices=body.devices,
            share_premium=body.share_premium,
            occupied=await _occupied(session, service, user_id)
            if counted and plan.capacity
            else None,
            member_occupied=await _occupied(session, service, person)
            if counted and body.devices and person
            else 0,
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


async def family_leave_route(request: web.Request) -> web.Response:
    async def run(session: AsyncSession, service: SubscriptionService, user_id: int) -> list[int]:
        member = await family_dal.active_for_member(session, user_id)
        await family_access.leave(session, service, user_id)
        return [int(member.owner_id)] if member else []

    return await _act(request, "family-leave", run)


async def family_invitation_route(request: web.Request) -> web.Response:
    """Who invites and to what, also before signing in: the link itself is the secret."""
    user_id = _extract_authenticated_user_id(request)
    body = await parse_body_or_400(request, FamilyTokenBody)
    action = "family-invitation"
    limited = (
        await _enforce_webapp_rate_limit(request, user_id=user_id, action=action)
        if user_id
        else await enforce_visitor_limit(request, action=action)
    )
    if limited is not None:
        return limited
    async with get_session_factory(request)() as session:
        try:
            member = await family_access.invitation(
                session, get_settings(request), body.token, user_id
            )
        except FamilyAccessError as exc:
            return _json_error(exc.status, exc.code, exc.code)
        owner_id = int(member.owner_id)
        service = get_subscription_service(request)
        plan = await family_access.owner_plan(session, service, owner_id)
        avatar = await user_dal.get_user_telegram_avatar(session, owner_id)
        view = FamilyInvitationView(
            owner_name=_owner_name(await user_dal.get_user_by_id(session, owner_id)),
            devices=plan.devices_of(member),
            share_premium=bool(
                member.share_premium and plan.tariff and plan.tariff.premium_squad_uuids
            ),
            shares_traffic=bool(plan.tariff and plan.tariff.monthly_gb),
        )
        if user_id:
            view.conflict, view.own_subscription_ends_at = await family_access.acceptance_conflict(
                session, user_id
            )
        view.conflict = view.conflict or await family_access.owner_conflict(
            session, service, owner_id
        )
    view.owner_avatar_url = await embedded_avatar(avatar)
    return json_response({"ok": True, "invitation": view.model_dump(mode="json")})


async def family_accept_route(request: web.Request) -> web.Response:
    body = await parse_body_or_400(request, FamilyTokenBody)

    async def run(session: AsyncSession, service: SubscriptionService, user_id: int) -> list[int]:
        member = await family_access.accept(session, service, token=body.token, user_id=user_id)
        return [int(member.owner_id)]

    return await _act(request, "family-accept", run)
