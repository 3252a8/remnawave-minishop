"""Admin giveaway overview and CSV export endpoints."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from aiohttp import web

from bot.app.web.context import get_session_factory, get_settings
from bot.app.web.http_contracts import HttpResponseModel
from bot.app.web.route_contracts import RouteContract, ok_envelope_for, register_contract
from bot.services.giveaway_service import (
    AccessStatus,
    AdminGiveawayOverview,
    AdminGiveawayParticipant,
    get_admin_giveaway_overview,
    render_giveaway_csv,
)

from .auth import _require_admin_user_id
from .common import _error, _ok


class AdminGiveawayParticipantOut(HttpResponseModel):
    user_id: int
    telegram_id: int | None = None
    username: str
    masked_participant: str
    joined_at: datetime
    active_access_status: AccessStatus
    channel_verified: bool | None = None
    eligible: bool
    disqualification_reason: str
    base_tickets: int
    payment_tickets: int
    qualifying_payment_id: int | None = None
    referral_tickets: int
    qualified_referrals_count: int
    total_tickets: int
    ticket_from: int | None = None
    ticket_to: int | None = None

    @classmethod
    def from_participant(cls, item: AdminGiveawayParticipant) -> AdminGiveawayParticipantOut:
        return cls(
            user_id=item.user_id,
            telegram_id=item.telegram_id,
            username=item.username,
            masked_participant=item.masked_participant,
            joined_at=item.joined_at,
            active_access_status=item.active_access_status,
            channel_verified=item.channel_verified,
            eligible=item.eligible,
            disqualification_reason=item.disqualification_reason,
            base_tickets=item.base_tickets,
            payment_tickets=item.payment_tickets,
            qualifying_payment_id=item.qualifying_payment_id,
            referral_tickets=item.referral_tickets,
            qualified_referrals_count=item.qualified_referrals_count,
            total_tickets=item.total_tickets,
            ticket_from=item.ticket_from,
            ticket_to=item.ticket_to,
        )


class AdminGiveawayOverviewOut(HttpResponseModel):
    enabled: bool
    slug: str
    channel_required: bool
    channel_url: str | None = None
    starts_at: datetime | None = None
    ends_at: datetime | None = None
    min_payment_rub: float
    min_payment_xtr: int
    confirmations_total: int
    eligible_participants: int
    disqualified_participants: int
    total_tickets: int
    payment_bonuses_count: int
    qualified_referrals_total: int
    participants: list[AdminGiveawayParticipantOut]

    @classmethod
    def from_overview(cls, overview: AdminGiveawayOverview) -> AdminGiveawayOverviewOut:
        return cls(
            enabled=overview.enabled,
            slug=overview.slug,
            channel_required=overview.channel_required,
            channel_url=overview.channel_url,
            starts_at=overview.starts_at,
            ends_at=overview.ends_at,
            min_payment_rub=overview.min_payment_rub,
            min_payment_xtr=overview.min_payment_xtr,
            confirmations_total=overview.confirmations_total,
            eligible_participants=overview.eligible_participants,
            disqualified_participants=overview.disqualified_participants,
            total_tickets=overview.total_tickets,
            payment_bonuses_count=overview.payment_bonuses_count,
            qualified_referrals_total=overview.qualified_referrals_total,
            participants=[
                AdminGiveawayParticipantOut.from_participant(item) for item in overview.participants
            ],
        )


async def admin_giveaway_overview_route(request: web.Request) -> web.Response:
    _require_admin_user_id(request)
    settings = get_settings(request)
    async with get_session_factory(request)() as session:
        overview = await get_admin_giveaway_overview(session, settings)
    return _ok(
        {"giveaway": AdminGiveawayOverviewOut.from_overview(overview).model_dump(mode="json")}
    )


async def admin_giveaway_export_route(request: web.Request) -> web.Response:
    _require_admin_user_id(request)
    raw_kind = (request.query.get("kind") or "internal").strip().lower()
    if raw_kind not in {"internal", "public"}:
        return _error(400, "invalid_giveaway_export_kind")
    kind: Literal["internal", "public"] = "public" if raw_kind == "public" else "internal"
    settings = get_settings(request)
    async with get_session_factory(request)() as session:
        overview = await get_admin_giveaway_overview(session, settings)
    csv_body = render_giveaway_csv(overview, kind=kind)
    filename = f"giveaway-{overview.slug}-{kind}.csv"
    response = web.Response(
        body=csv_body.encode("utf-8-sig"),
        content_type="text/csv",
        charset="utf-8",
    )
    response.headers["Content-Disposition"] = f'attachment; filename="{filename}"'
    return response


def setup_admin_giveaway_routes(router: web.UrlDispatcher) -> None:
    router.add_get("/api/admin/giveaway", admin_giveaway_overview_route)
    router.add_get("/api/admin/giveaway/export.csv", admin_giveaway_export_route)
    register_contract(
        "admin_giveaway_overview_route",
        RouteContract(
            response_schema=ok_envelope_for(AdminGiveawayOverviewOut, key="giveaway"),
            models=(AdminGiveawayOverviewOut, AdminGiveawayParticipantOut),
        ),
    )
    register_contract(
        "admin_giveaway_export_route",
        RouteContract(
            response_schema={"type": "string", "contentMediaType": "text/csv"},
            response_content_type="text/csv",
        ),
    )
