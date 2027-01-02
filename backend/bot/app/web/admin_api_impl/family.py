"""Who shares access with whom, for the administrator."""

from __future__ import annotations

import logging
from collections.abc import Mapping, Sequence
from datetime import datetime
from typing import Literal

from aiohttp import web

from bot.app.web.context import get_session_factory, get_settings, get_subscription_service
from bot.app.web.http_contracts import HttpResponseModel
from bot.app.web.route_contracts import RouteContract, ok_envelope_for, register_contract
from bot.services import family_access
from bot.services.family_access import FamilyAccessError
from db.dal import family_dal, message_log_dal
from db.family_models import FamilyMember

from .auth import _require_admin_user_id
from .common import _error, _ok
from .user_brief_schema import AdminUserBriefOut
from .user_briefs import load_user_briefs
from .users_listing import _invalidate_after_admin_user_mutation

logger = logging.getLogger(__name__)

PAGE_SIZE = 25


class AdminFamilyMemberOut(HttpResponseModel):
    id: int
    name: str
    status: Literal["invited", "active"]
    paused: bool
    devices: int
    share_premium: bool
    person: AdminUserBriefOut | None = None
    joined_at: datetime | None = None
    invite_expires_at: datetime | None = None
    choose_until: datetime | None = None

    @classmethod
    def from_orm_member(
        cls, member: FamilyMember, people: Mapping[int, AdminUserBriefOut]
    ) -> AdminFamilyMemberOut:
        return cls(
            id=member.id,
            name=member.name,
            status="active" if member.status == family_dal.ACTIVE else "invited",
            paused=member.paused_at is not None,
            devices=member.devices,
            share_premium=member.share_premium,
            person=people.get(int(member.member_id or 0)),
            joined_at=member.joined_at,
            invite_expires_at=member.invite_expires_at,
            choose_until=member.choose_until,
        )


class AdminFamilyOut(HttpResponseModel):
    owner: AdminUserBriefOut
    tariff_title: str
    ends_at: datetime | None = None
    # 0 means that the tariff has no device limit.
    capacity: int
    members: list[AdminFamilyMemberOut]


class AdminFamilyTotalsOut(HttpResponseModel):
    owners: int
    active: int
    invited: int
    own_subscription: int


class AdminFamiliesOut(HttpResponseModel):
    families: list[AdminFamilyOut]
    total: int
    page_size: int
    totals: AdminFamilyTotalsOut


class AdminUserFamilyOut(HttpResponseModel):
    """Both sides of one customer: whom they share with and who shares with them."""

    given: list[AdminFamilyMemberOut]
    received: AdminFamilyMemberOut | None = None
    owner: AdminUserBriefOut | None = None


register_contract(
    "admin_families_route",
    RouteContract(
        response_schema=ok_envelope_for(AdminFamiliesOut),
        models=(AdminFamiliesOut, AdminFamilyOut, AdminFamilyMemberOut, AdminFamilyTotalsOut),
    ),
)
register_contract(
    "admin_user_family_route",
    RouteContract(
        response_schema=ok_envelope_for(AdminUserFamilyOut),
        models=(AdminUserFamilyOut, AdminFamilyMemberOut),
    ),
)
register_contract(
    "admin_family_close_route",
    RouteContract(
        response_schema=ok_envelope_for(AdminUserFamilyOut),
        models=(AdminUserFamilyOut, AdminFamilyMemberOut),
    ),
)


async def admin_families_route(request: web.Request) -> web.Response:
    _require_admin_user_id(request)
    try:
        page = max(0, int(request.query.get("page", "0")))
    except ValueError:
        return _error(400, "invalid_page")
    settings = get_settings(request)
    service = get_subscription_service(request)
    async with get_session_factory(request)() as session:
        owners, total = await family_dal.search_owners(
            session, query=request.query.get("q", "")[:128], page=page, page_size=PAGE_SIZE
        )
        members = await family_dal.open_for_owners(session, owners)
        people = await load_user_briefs(
            session, [*owners, *(member.member_id for member in members)]
        )
        families = []
        for owner_id in owners:
            brief = people.get(owner_id)
            if brief is None:
                continue
            plan = await family_access.owner_plan(session, service, owner_id)
            families.append(
                AdminFamilyOut(
                    owner=brief,
                    tariff_title=plan.tariff.name(settings.DEFAULT_LANGUAGE) if plan.tariff else "",
                    ends_at=plan.subscription.end_date if plan.subscription else None,
                    capacity=plan.capacity,
                    members=_members(members, owner_id, people),
                )
            )
        result = AdminFamiliesOut(
            families=families,
            total=total,
            page_size=PAGE_SIZE,
            totals=AdminFamilyTotalsOut(**await family_dal.totals(session)),
        )
    return _ok(result.model_dump(mode="json"))


def _members(
    members: Sequence[FamilyMember], owner_id: int, people: Mapping[int, AdminUserBriefOut]
) -> list[AdminFamilyMemberOut]:
    return [
        AdminFamilyMemberOut.from_orm_member(member, people)
        for member in members
        if member.owner_id == owner_id
    ]


async def _user_family(request: web.Request, user_id: int) -> AdminUserFamilyOut:
    async with get_session_factory(request)() as session:
        given = await family_dal.open_for_owner(session, user_id)
        received = await family_dal.active_for_member(session, user_id)
        people = await load_user_briefs(
            session,
            [
                *(member.member_id for member in given),
                received.owner_id if received else None,
            ],
        )
        return AdminUserFamilyOut(
            given=_members(given, user_id, people),
            received=AdminFamilyMemberOut.from_orm_member(received, people) if received else None,
            owner=people.get(int(received.owner_id)) if received else None,
        )


async def admin_user_family_route(request: web.Request) -> web.Response:
    _require_admin_user_id(request)
    result = await _user_family(request, int(request.match_info["user_id"]))
    return _ok(result.model_dump(mode="json"))


async def admin_family_close_route(request: web.Request) -> web.Response:
    """Close access for either side and answer with the card it was closed from."""
    actor_id = _require_admin_user_id(request)
    user_id = int(request.match_info["user_id"])
    member_id = int(request.match_info["member_id"])
    settings = get_settings(request)
    async with get_session_factory(request)() as session:
        member = await session.get(FamilyMember, member_id)
        if member is None or user_id not in {member.owner_id, member.member_id}:
            return _error(404, "family_member_not_found")
        owner_id, person_id = int(member.owner_id), member.member_id
        try:
            await family_access.close(
                session, get_subscription_service(request), owner_id, member_id, by_admin=True
            )
            await message_log_dal.create_message_log_no_commit(
                session,
                {
                    "user_id": actor_id,
                    "target_user_id": user_id,
                    "event_type": "admin_family_access_closed",
                    "is_admin_event": True,
                    "content": f"membership_id={member_id} owner_id={owner_id} "
                    f"member_id={person_id}",
                },
            )
            await session.commit()
        except FamilyAccessError as exc:
            await session.rollback()
            return _error(exc.status, exc.code)
    for affected in {owner_id, int(person_id or owner_id)}:
        await _invalidate_after_admin_user_mutation(settings, affected)
    result = await _user_family(request, user_id)
    return _ok(result.model_dump(mode="json"))
