"""Durable subscription transitions shared by admin and plugin callers."""

from datetime import UTC, datetime, timedelta

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import sessionmaker

from bot.infra import events
from bot.infra.event_payloads import SubscriptionResumedPayload, SubscriptionSuspendedPayload
from bot.services.account_roles import can_ban_account
from bot.services.panel_api_service import PanelApiService
from bot.utils.traffic_reset import aware_utc, parse_panel_datetime
from config.settings import Settings
from db.advisory_locks import acquire_subscription_background_sync_lock
from db.dal import account_cleanup_dal, subscription_dal, user_dal
from db.models import Subscription, User


class SubscriptionOperationError(Exception):
    """Stable domain error for a rejected or unconfirmed operation."""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


async def invalidate_subscription_views(settings: Settings, user_id: int) -> None:
    from bot.app.web.admin_api_impl.users_listing import _invalidate_after_admin_user_mutation

    await _invalidate_after_admin_user_mutation(settings, user_id)


async def lock_subscription(
    session: AsyncSession, target: int, subscription_id: int
) -> tuple[User, Subscription]:
    user = await user_dal.lock_user_by_id(session, target, with_suspension=True)
    sub = await subscription_dal.get_subscription_by_id_for_update(session, subscription_id)
    if user is None or sub is None or sub.user_id != target:
        raise SubscriptionOperationError("not_found")
    if user.is_banned:
        raise SubscriptionOperationError("account_banned")
    reference = sub.panel_user_uuid
    if (
        not reference
        or (user.panel_user_uuid and user.panel_user_uuid != reference)
        or await account_cleanup_dal.panel_identity_is_shared(session, target, reference)
    ):
        raise SubscriptionOperationError("subscription_not_current")

    return user, sub


async def set_subscription_suspended(
    factory: sessionmaker,
    settings: Settings,
    panel: PanelApiService,
    *,
    target: int,
    subscription_id: int,
    suspended: bool,
    actor: int | None = None,
) -> Subscription:
    """Own the transaction boundary, including the intent commit before disabling."""
    async with factory() as session:
        # A durable intent precedes the panel write. Reacquire the locks after
        # committing it so a lost response or a restart can be retried safely.
        reserved = False
        while True:
            await acquire_subscription_background_sync_lock(session)
            if suspended and not await can_ban_account(session, actor, target):
                raise SubscriptionOperationError("forbidden")
            user, sub = await lock_subscription(session, target, subscription_id)
            reference = sub.panel_user_uuid
            if sub.suspended_at is None:
                current = await subscription_dal.get_active_subscription_by_user_id(
                    session, target, user.panel_user_uuid
                )
                if (
                    reserved
                    or user.suspended_subscription_id
                    or current is None
                    or current.subscription_id != sub.subscription_id
                ):
                    raise SubscriptionOperationError("subscription_not_current")
                if not suspended:
                    return sub
                before = await panel.get_user_by_uuid(reference, use_cache=False)
                if not before:
                    raise SubscriptionOperationError("panel_status_update_failed")
                expiry = parse_panel_datetime(before.get("expireAt"))
                now = datetime.now(UTC)
                if before.get("status") != "ACTIVE" or expiry is None or expiry <= now:
                    raise SubscriptionOperationError("subscription_not_current")
                sub.suspended_at = now
                sub.suspension_end_date = expiry
                await session.commit()
                reserved = True
                continue
            break

        if suspended:
            if not sub.is_active:
                return sub
            # A previous attempt may already have disabled the panel user.
            snapshot = await panel.get_user_by_uuid(reference, use_cache=False)
            if not snapshot:
                raise SubscriptionOperationError("panel_status_update_failed")
            if snapshot.get("status") != "DISABLED":
                if not reserved:
                    sub.suspended_at = datetime.now(UTC)
                if not await panel.update_user_status_on_panel(reference, False):
                    checked = await panel.get_user_by_uuid(reference, use_cache=False)
                    if not checked or checked.get("status") != "DISABLED":
                        if checked and checked.get("status") in {
                            "ACTIVE",
                            "LIMITED",
                            "EXPIRED",
                        }:
                            # Known failure: there was no pause to compensate. An
                            # unknown result keeps the intent for a later retry.
                            sub.suspended_at = None
                            sub.suspension_end_date = None
                            await session.commit()
                            await invalidate_subscription_views(settings, target)
                        raise SubscriptionOperationError("panel_status_update_failed")
            sub.is_active = False
            sub.status_from_panel = "DISABLED"
        else:
            original_end = aware_utc(sub.suspension_end_date)
            paused_at = aware_utc(sub.suspended_at)
            if sub.is_active or original_end is None or paused_at is None:
                raise SubscriptionOperationError("subscription_not_current")
            snapshot = await panel.get_user_by_uuid(reference, use_cache=False)
            if not snapshot:
                raise SubscriptionOperationError("panel_status_update_failed")
            # If enable succeeded but the local commit failed, adopt the exact
            # confirmed expiry. Never add a second pause to an extended date.
            expiry = parse_panel_datetime(snapshot.get("expireAt"))
            if snapshot.get("status") != "ACTIVE" or expiry is None or expiry <= original_end:
                now = datetime.now(UTC)
                expected = original_end + max(now - paused_at, timedelta())
                updated = await panel.update_user_details_on_panel(
                    reference, {"expireAt": expected.isoformat()}
                )
                expiry = parse_panel_datetime((updated or {}).get("expireAt"))
                if expiry is None or abs(expiry - expected) >= timedelta(seconds=1):
                    raise SubscriptionOperationError("panel_status_update_failed")
                if not await panel.update_user_status_on_panel(reference, True):
                    checked = await panel.get_user_by_uuid(reference, use_cache=False)
                    confirmed = parse_panel_datetime((checked or {}).get("expireAt"))
                    if (
                        not checked
                        or checked.get("status") != "ACTIVE"
                        or confirmed is None
                        or abs(confirmed - expected) >= timedelta(seconds=1)
                    ):
                        raise SubscriptionOperationError("panel_status_update_failed")
                    expiry = confirmed
            sub.end_date = expiry
            sub.is_active = True
            sub.status_from_panel = "ACTIVE"
            sub.suspended_at = None
            sub.suspension_end_date = None
        event = (SubscriptionSuspendedPayload if suspended else SubscriptionResumedPayload)(
            user_id=target,
            subscription_id=subscription_id,
            suspended_at=aware_utc(sub.suspended_at),
            end_date=aware_utc(sub.end_date) or sub.end_date,
        )
        await session.commit()
    await invalidate_subscription_views(settings, target)
    await events.emit_model(event)
    return sub
