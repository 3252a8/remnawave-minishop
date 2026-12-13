"""Reconcile restricted panel access without extending the local paid term."""

import logging
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

from sqlalchemy import and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from bot.services.subscription_service_impl.core import SubscriptionService
from bot.utils.traffic_reset import aware_utc, parse_panel_datetime
from db.dal import auto_renew_dal, subscription_dal, user_dal
from db.dal import user_panel_squad_override_dal as override_dal
from db.models import Payment, Subscription

logger = logging.getLogger(__name__)


def grace_uuid(raw: str | None) -> str | None:
    try:
        return str(UUID(str(raw)))
    except ValueError:
        return None


def visible_grace_until(sub: Any, now: datetime | None = None) -> datetime | None:
    until = parse_panel_datetime(getattr(sub, "grace_until", None))
    if not until or until <= (now or datetime.now(UTC)):
        return None
    return (
        until
        if getattr(sub, "grace_applied_at", None) and not getattr(sub, "grace_finished_at", None)
        else None
    )


async def reconcile_grace(session: AsyncSession, service: SubscriptionService) -> None:
    settings = service.settings
    if settings.panel_dry_run_enabled:
        return
    now = datetime.now(UTC)
    days = settings.subscription_grace_duration if settings.SUBSCRIPTION_GRACE_ENABLED else 0
    internal = grace_uuid(settings.SUBSCRIPTION_GRACE_INTERNAL_UUID)
    external = grace_uuid(settings.SUBSCRIPTION_GRACE_EXTERNAL_UUID)
    # A positive payment for a period plan on this account/provider is needed for old rows, too.
    paid = (
        select(Payment.payment_id)
        .where(
            Payment.user_id == Subscription.user_id,
            Payment.provider == Subscription.provider,
            Payment.status == "succeeded",
            Payment.amount > 0,
            or_(Payment.subscription_duration_months > 0, Payment.subscription_duration_days > 0),
        )
        .exists()
    )
    candidate = Subscription.grace_until.is_not(None)
    if days and internal:
        candidate = or_(
            candidate,
            and_(
                paid,
                Subscription.end_date > now - timedelta(days=days),
                Subscription.suspended_at.is_(None),
                Subscription.provider.not_in(("trial", "admin", "gift")),
            ),
        )
    cursor = 0
    while True:
        rows = (
            await session.execute(
                select(Subscription.subscription_id, Subscription.user_id)
                .where(
                    candidate,
                    Subscription.grace_finished_at.is_(None),
                    Subscription.end_date <= now,
                    Subscription.subscription_id > cursor,
                )
                .order_by(Subscription.subscription_id)
                .limit(100)
            )
        ).all()
        if not rows:
            return
        cursor = int(rows[-1][0])
        for sid, uid in rows:
            try:
                await _reconcile_one(
                    session, service, int(sid), int(uid), now, days, internal, external
                )
                await session.commit()
            except Exception:
                await session.rollback()
                logger.exception("Restricted access reconciliation failed for subscription %s", sid)


async def _reconcile_one(
    session: AsyncSession,
    service: SubscriptionService,
    sid: int,
    uid: int,
    now: datetime,
    days: int,
    internal: str | None,
    external: str | None,
) -> None:
    user = await user_dal.lock_user_by_id(session, uid, with_suspension=True)
    sub = await subscription_dal.get_subscription_by_id_for_update(session, sid)
    if (
        not user
        or not sub
        or sub.grace_finished_at
        or (parse_panel_datetime(sub.end_date) or now) > now
    ):
        return
    ref = str(sub.panel_user_uuid or "")
    latest = await subscription_dal.get_latest_subscription_by_user_id(session, uid)
    if not latest or latest.subscription_id != sid or ref != str(user.panel_user_uuid or ""):
        if sub.grace_until:
            sub.grace_finished_at = now
        return
    disabled = user.is_banned or user.suspended_subscription_id or sub.suspended_at
    if not sub.grace_until and (
        disabled
        or not days
        or not internal
        or service._subscription_billing_model(sub) == "traffic"
    ):
        return
    paid_end = aware_utc(sub.end_date)
    assert paid_end is not None
    grace_end = aware_utc(sub.grace_until) if sub.grace_until else paid_end + timedelta(days=days)
    assert grace_end is not None
    finishing = bool(disabled or not internal or not days or now >= grace_end)
    if not sub.grace_until and finishing:
        return
    if not sub.grace_until and sub.auto_renew_enabled:
        cycle = await auto_renew_dal.get_cycle_by_subscription_anchor(
            session, subscription_id=sid, cycle_anchor=paid_end.date()
        )
        # Let the first scheduled charge and any in-flight provider result finish.
        if cycle and cycle.state in {"scheduled", "dispatching", "waiting_provider"}:
            return
        if not cycle and now < paid_end + timedelta(minutes=15):
            return
    panel = service.panel_service
    snapshot = await panel.get_user_by_uuid(ref, use_cache=False)
    if not snapshot:
        return
    status = str(snapshot.get("status") or "").upper()
    if status not in {"ACTIVE", "EXPIRED"}:
        if not sub.grace_until:
            return
        finishing = True
    remote_end = parse_panel_datetime(snapshot.get("expireAt"))
    if not remote_end:
        return
    if remote_end > now and all(
        abs((remote_end - end).total_seconds()) > 60 for end in (paid_end, grace_end)
    ):
        # A newly purchased or manually extended remote entitlement supersedes this row.
        if sub.grace_until:
            sub.grace_finished_at = now
        return
    if not sub.grace_until:
        managed, _ = service._managed_panel_squad_uuids_for_subscription(sub)
        await service.capture_panel_squad_overrides(
            session,
            user_id=uid,
            panel_user_uuid=ref,
            managed_internal_squads=managed,
            panel_user_snapshot=snapshot,
            external_default_uuid=sub.tariff_managed_external_uuid,
        )
        sub.grace_until = grace_end
        sub.grace_internal_squad_uuid = internal
        sub.grace_external_squad_uuid = external or sub.tariff_managed_external_uuid
        # Persist intent first, so a restart after the remote write cannot import its extended date.
        await session.commit()
        return await _reconcile_one(session, service, sid, uid, now, days, internal, external)
    manual = await override_dal.get_active_external_override(
        session, user_id=uid, panel_user_uuid=ref
    )
    inherited = service.settings.parsed_user_external_squad_uuid or None
    external_target = (
        manual.squad_uuid
        if manual
        else (inherited if finishing else sub.grace_external_squad_uuid or inherited)
    )
    fields: dict[str, Any] = {
        "uuid": ref,
        "expireAt": (paid_end if finishing else grace_end).isoformat(),
        "activeInternalSquads": [] if finishing else [sub.grace_internal_squad_uuid],
        "externalSquadUuid": external_target,
    }
    if not finishing:
        fields["status"] = "ACTIVE"
    if (
        sub.grace_applied_at
        and not finishing
        and not service._panel_entitlement_mismatches(snapshot, fields)
    ):
        return
    result = await panel.update_user_details_on_panel(ref, fields)
    if not await service._confirmed_panel_entitlement(
        ref, result, fields, source="subscription_grace"
    ):
        return
    await panel.drop_user_connections(ref)
    if finishing:
        sub.grace_finished_at = now
        sub.tariff_managed_external_uuid = None
        sub.is_active = False
        sub.status_from_panel = "EXPIRED"
    else:
        sub.grace_applied_at = sub.grace_applied_at or now
