"""Deliver the panel-dependent parts after the earning transaction commits."""

import asyncio
import logging
from datetime import UTC, datetime, timedelta

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import sessionmaker

from bot.services.referral_accruals import utc_date
from bot.services.reward_service import GIB, complete_grant, post_reward_balance
from bot.services.subscription_order_terms import gift_tariff
from bot.services.subscription_service_impl.core import SubscriptionService
from bot.services.subscription_service_impl.entitlement_helpers import (
    subscription_is_shared,
    subscription_is_trial,
)
from db.dal import family_dal, subscription_dal, user_dal
from db.reward_models import RewardGrant

logger = logging.getLogger(__name__)
MAX_ATTEMPTS = 12


class RewardWorker:
    def __init__(self, sessions: sessionmaker, subscriptions: SubscriptionService):
        self.sessions = sessions
        self.subscriptions = subscriptions

    async def run(self) -> None:
        while True:
            try:
                await self.tick()
            except Exception:
                logger.exception("Could not scan scheduled reward deliveries")
            await asyncio.sleep(30)

    async def tick(self) -> None:
        now = datetime.now(UTC)
        due = or_(RewardGrant.next_attempt_at.is_(None), RewardGrant.next_attempt_at <= now)
        async with self.sessions() as session:
            jobs = (
                await session.execute(
                    select(RewardGrant.id, RewardGrant.user_id)
                    .where(
                        RewardGrant.status == "pending",
                        due,
                        # Grants of people on shared access wait and must not fill the batch.
                        or_(
                            RewardGrant.balance_pending.is_(True),
                            ~family_dal.shares_access(RewardGrant.user_id),
                        ),
                    )
                    .order_by(RewardGrant.id)
                    .limit(50)
                )
            ).all()
        for grant_id, user_id in jobs:
            async with self.sessions() as session:
                await user_dal.lock_user_entitlement(session, user_id)
                grant = await session.scalar(
                    select(RewardGrant)
                    .where(
                        RewardGrant.id == grant_id,
                        RewardGrant.user_id == user_id,
                        RewardGrant.status == "pending",
                        due,
                    )
                    .with_for_update()
                )
                if grant is None:
                    continue
                try:
                    async with session.begin_nested():
                        await self.deliver(session, grant)
                except Exception:
                    logger.exception("Reward grant %s delivery failed", grant_id)
                    await session.refresh(grant)
                    self.retry(grant, "delivery_error")
                await session.commit()

    @staticmethod
    def retry(grant: RewardGrant, reason: str, *, waiting: bool = False) -> None:
        grant.last_error = reason
        if not waiting:
            grant.attempts += 1
        if grant.attempts >= MAX_ATTEMPTS and not grant.balance_pending:
            grant.status = "failed"
            grant.next_attempt_at = None
        else:
            delay = 300 if waiting else min(3600, 60 * 2 ** min(6, grant.attempts))
            grant.next_attempt_at = datetime.now(UTC) + timedelta(seconds=delay)

    async def deliver(self, session: AsyncSession, grant: RewardGrant) -> None:
        user = await user_dal.get_user_by_id(session, grant.user_id, with_suspension=True)
        if not user or user.is_banned or user.suspended_subscription_id:
            self.retry(grant, "account_unavailable", waiting=True)
            return
        if grant.balance_pending:
            balance = self.subscriptions.settings.balance_settings
            if balance.enabled and balance.currency == grant.currency:
                await post_reward_balance(session, grant)
                if not (grant.days_applied and grant.traffic_applied):
                    # Commit the available funds independently of external panel delivery.
                    grant.next_attempt_at = None
                    return
            elif grant.attempts >= MAX_ATTEMPTS:
                self.retry(grant, "awaiting_balance_currency", waiting=True)
                return
        sub = await subscription_dal.get_active_subscription_by_user_id_for_update(
            session, grant.user_id
        )
        waits = not (grant.days_applied or grant.skip_days) or not (
            grant.traffic_applied or grant.skip_traffic
        )
        if waits and (
            subscription_is_shared(sub)
            or (sub is None and await family_dal.holds_access(session, grant.user_id))
        ):
            # Another customer sets the end and the traffic; see ReferralAccrualWorker.
            self.retry(grant, "shared_access", waiting=True)
            return
        if not grant.days_applied and not grant.skip_days:
            if grant.target_end_date is None:
                now = datetime.now(UTC)
                base = utc_date(sub.end_date) if sub is not None else None
                reserved = utc_date(user.period_accrual_reserved_until)
                grant.target_end_date = max(base or now, reserved or now, now) + timedelta(
                    days=grant.days
                )
                user.period_accrual_reserved_until = grant.target_end_date
            end = await self.subscriptions.extend_active_subscription_days(
                session,
                grant.user_id,
                grant.days,
                reason="account bonus",
                extend_hwid_devices=False,
                tariff_key=grant.tariff_key,
                target_end_date=grant.target_end_date,
            )
            if end is None:
                self.retry(grant, "days_unconfirmed")
                return
            grant.days_applied = True
            sub = await subscription_dal.get_active_subscription_by_user_id_for_update(
                session, grant.user_id
            )
        if not grant.traffic_applied and not grant.skip_traffic:
            if sub is None:
                self.retry(grant, "awaiting_subscription", waiting=True)
                return
            if grant.premium_bytes:
                tariff = gift_tariff(sub) or (
                    self.subscriptions._resolve_tariff(sub.tariff_key) if sub.tariff_key else None
                )
                available = (
                    self.subscriptions._trial_premium_squad_uuids()
                    if subscription_is_trial(sub)
                    else tariff.premium_squad_uuids
                    if tariff
                    else ()
                )
                if not available:
                    self.retry(grant, "awaiting_premium_tariff", waiting=True)
                    return
            result = await self.subscriptions.grant_promo_entitlements(
                session,
                grant.user_id,
                regular_traffic_gb=grant.regular_bytes / GIB,
                premium_traffic_gb=grant.premium_bytes / GIB,
                permanent_traffic=grant.permanent,
            )
            if result is None:
                self.retry(grant, "traffic_unconfirmed")
                return
            grant.traffic_applied = True
        if grant.balance_pending:
            self.retry(grant, "awaiting_balance_currency", waiting=True)
            return
        complete_grant(session, grant)
