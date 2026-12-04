"""Authenticated Mini App giveaway status and participation endpoints."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from aiohttp import web

from bot.app.web.context import get_bot, get_session_factory, get_settings
from bot.app.web.http_contracts import HttpResponseModel
from bot.app.web.route_contracts import RouteContract, ok_envelope_for, register_contract
from bot.services.giveaway_service import (
    AccessStatus,
    ChannelVerifiedState,
    GiveawayUserStatus,
    check_giveaway_channel_membership,
    get_user_giveaway_status,
    giveaway_slug,
    parse_channel_target,
    record_giveaway_join,
)
from db.dal import user_dal

from .assets import _enforce_webapp_rate_limit
from .common import _json_error, _require_user_id
from .response_helpers import json_response

GiveawayJoinState = Literal[
    "joined",
    "already_joined",
    "channel_required",
    "channel_check_failed",
    "telegram_required",
]


class GiveawayStatusOut(HttpResponseModel):
    enabled: bool
    slug: str
    joined: bool
    joined_at: datetime | None = None
    channel_required: bool
    channel_verified: bool | None = None
    channel_url: str | None = None
    telegram_linked: bool
    has_active_access: bool
    active_access_status: AccessStatus
    eligible: bool
    base_tickets: int
    payment_qualified: bool
    payment_tickets: int
    qualified_referrals_count: int
    referral_tickets: int
    total_tickets: int
    starts_at: datetime | None = None
    ends_at: datetime | None = None
    min_payment_rub: float
    min_payment_xtr: int
    join_state: GiveawayJoinState | None = None

    @classmethod
    def from_status(
        cls,
        status: GiveawayUserStatus,
        *,
        join_state: GiveawayJoinState | None = None,
    ) -> GiveawayStatusOut:
        return cls(
            enabled=status.enabled,
            slug=status.slug,
            joined=status.joined,
            joined_at=status.joined_at,
            channel_required=status.channel_required,
            channel_verified=status.channel_verified,
            channel_url=status.channel_url,
            telegram_linked=status.telegram_linked,
            has_active_access=status.has_active_access,
            active_access_status=status.active_access_status,
            eligible=status.eligible,
            base_tickets=status.base_tickets,
            payment_qualified=status.payment_qualified,
            payment_tickets=status.payment_tickets,
            qualified_referrals_count=status.qualified_referrals_count,
            referral_tickets=status.referral_tickets,
            total_tickets=status.total_tickets,
            starts_at=status.starts_at,
            ends_at=status.ends_at,
            min_payment_rub=status.min_payment_rub,
            min_payment_xtr=status.min_payment_xtr,
            join_state=join_state,
        )


async def giveaway_status_route(request: web.Request) -> web.Response:
    user_id = _require_user_id(request)
    settings = get_settings(request)
    async with get_session_factory(request)() as session:
        user = await user_dal.get_user_by_id(session, user_id)
        if user is None:
            return _json_error(404, "user_not_found", "User not found")
        status = await get_user_giveaway_status(session, settings, user)
    return json_response(
        {
            "ok": True,
            "giveaway": GiveawayStatusOut.from_status(status).model_dump(mode="json"),
        }
    )


async def giveaway_join_route(request: web.Request) -> web.Response:
    user_id = _require_user_id(request)
    limited = await _enforce_webapp_rate_limit(
        request,
        user_id=user_id,
        action="giveaway-join",
    )
    if limited is not None:
        return limited
    settings = get_settings(request)
    if not settings.GIVEAWAY_ENABLED:
        return _json_error(403, "giveaway_disabled", "Giveaway is disabled")

    async with get_session_factory(request)() as session:
        user = await user_dal.get_user_by_id(session, user_id)
        if user is None:
            return _json_error(404, "user_not_found", "User not found")

        channel_required = parse_channel_target(settings.GIVEAWAY_CHANNEL_CHAT_ID) is not None
        channel_verified: ChannelVerifiedState = "not_configured"
        if channel_required:
            if user.telegram_id is None:
                status = await get_user_giveaway_status(session, settings, user)
                return json_response(
                    {
                        "ok": True,
                        "giveaway": GiveawayStatusOut.from_status(
                            status, join_state="telegram_required"
                        ).model_dump(mode="json"),
                    }
                )
            bot = get_bot(request)
            is_member = await check_giveaway_channel_membership(
                bot, settings, int(user.telegram_id)
            )
            if is_member is None:
                status = await get_user_giveaway_status(session, settings, user)
                return json_response(
                    {
                        "ok": True,
                        "giveaway": GiveawayStatusOut.from_status(
                            status, join_state="channel_check_failed"
                        ).model_dump(mode="json"),
                    }
                )
            if not is_member:
                status = await get_user_giveaway_status(session, settings, user)
                return json_response(
                    {
                        "ok": True,
                        "giveaway": GiveawayStatusOut.from_status(
                            status, join_state="channel_required"
                        ).model_dump(mode="json"),
                    }
                )
            channel_verified = "true"

        _, already_joined = await record_giveaway_join(
            session,
            user,
            slug=giveaway_slug(settings),
            channel_verified=channel_verified,
        )
        status = await get_user_giveaway_status(session, settings, user)
        join_state: GiveawayJoinState = "already_joined" if already_joined else "joined"
    return json_response(
        {
            "ok": True,
            "giveaway": GiveawayStatusOut.from_status(status, join_state=join_state).model_dump(
                mode="json"
            ),
        }
    )


def setup_giveaway_webapp_routes(router: web.UrlDispatcher) -> None:
    router.add_get("/api/giveaway/status", giveaway_status_route)
    router.add_post("/api/giveaway/join", giveaway_join_route)
    register_contract(
        "giveaway_status_route",
        RouteContract(
            response_schema=ok_envelope_for(GiveawayStatusOut, key="giveaway"),
            models=(GiveawayStatusOut,),
        ),
    )
    register_contract(
        "giveaway_join_route",
        RouteContract(
            response_schema=ok_envelope_for(GiveawayStatusOut, key="giveaway"),
            models=(GiveawayStatusOut,),
        ),
    )
