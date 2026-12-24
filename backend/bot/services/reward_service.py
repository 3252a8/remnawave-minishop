"""Persist immutable reward terms in the business transaction that earned them."""

import re
from datetime import UTC, datetime
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from bot.infra.event_payloads import RewardGrantedPayload
from bot.services.partner_common import currency_scale, minor_to_decimal_string
from bot.services.promo_effects import PROMO_TRAFFIC_GRANT_MAX_GB, PROMO_TRAFFIC_GRANT_MIN_GB
from config.settings import Settings
from db.activity_models import MessageLog
from db.dal import reward_dal, user_balance_dal, user_dal
from db.reward_models import RewardGrant
from db.transaction_events import defer_event_until_commit

GIB = 1024**3
MAX_BYTES = int(PROMO_TRAFFIC_GRANT_MAX_GB * GIB)
PROMO_CODE_REWARD_SOURCE = "promo_code"
RewardDeliveryStatus = Literal["pending", "applied", "failed"]
# complete_grant starts every journal line with the grant id, so readers can find its terms.
_JOURNAL_GRANT_ID = re.compile(r"#(\d+) · ")


class RewardBalanceUnavailable(ValueError):
    """The configured ledger cannot accept this monetary reward."""


def delivery_status(grant: RewardGrant) -> RewardDeliveryStatus:
    if grant.status == "applied":
        return "applied"
    if grant.status == "failed":
        return "failed"
    return "pending"


class Reward(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)
    days: int = Field(default=0, ge=0, le=36500)
    regular_bytes: int = Field(default=0, ge=0, le=MAX_BYTES)
    premium_bytes: int = Field(default=0, ge=0, le=MAX_BYTES)
    permanent: bool = False
    amount_minor: int = Field(default=0, ge=0, le=10**15)

    @model_validator(mode="after")
    def check_parts(self) -> Self:
        if not any((self.days, self.regular_bytes, self.premium_bytes, self.amount_minor)):
            raise ValueError("empty_reward")
        for count in (self.regular_bytes, self.premium_bytes):
            if 0 < count < round(PROMO_TRAFFIC_GRANT_MIN_GB * GIB):
                raise ValueError("reward_traffic_below_minimum")
        return self


def journal_grant_id(event_type: str | None, content: str | None) -> int | None:
    """The grant id at the start of a ``reward.granted`` journal line, if it is one."""
    if event_type != RewardGrantedPayload.EVENT_NAME:
        return None
    match = _JOURNAL_GRANT_ID.match(content or "")
    return int(match.group(1)) if match else None


def complete_grant(session: AsyncSession, grant: RewardGrant, *, at_creation: bool = False) -> None:
    if grant.status == "applied":
        return
    grant.status = "applied"
    grant.applied_at = datetime.now(UTC)
    grant.next_attempt_at = None
    grant.last_error = None
    parts = [f"#{grant.id}", grant.source]
    if grant.days:
        parts.append(f"{grant.days} days")
    if grant.regular_bytes or grant.premium_bytes:
        parts.append("permanent" if grant.permanent else "one-time")
        if grant.regular_bytes:
            parts.append(f"{grant.regular_bytes / GIB:g} GiB regular")
        if grant.premium_bytes:
            parts.append(f"{grant.premium_bytes / GIB:g} GiB premium")
    if grant.amount_minor:
        amount = minor_to_decimal_string(grant.amount_minor, scale=currency_scale(grant.currency))
        parts.append(f"{amount} {grant.currency}")
    session.add(
        MessageLog(
            target_user_id=grant.user_id,
            event_type=RewardGrantedPayload.EVENT_NAME,
            content=" · ".join(parts),
        )
    )
    defer_event_until_commit(
        session,
        RewardGrantedPayload(
            grant_id=grant.id,
            user_id=grant.user_id,
            source=grant.source,
            # Immediate credit is already included in the account link log.
            deferred_login_method=(
                grant.event_key if grant.source == "login_method" and not at_creation else None
            ),
            days=grant.days,
            regular_bytes=grant.regular_bytes,
            premium_bytes=grant.premium_bytes,
            permanent=grant.permanent,
            amount_minor=grant.amount_minor,
            currency=grant.currency,
        ),
    )


async def post_reward_balance(session: AsyncSession, grant: RewardGrant) -> None:
    await user_balance_dal.create_ledger_entry(
        session,
        user_id=grant.user_id,
        currency=grant.currency,
        currency_scale=currency_scale(grant.currency),
        amount_minor=grant.amount_minor,
        kind="reward_grant",
        state="posted",
        reference_type="reward",
        reference_id=str(grant.id),
        idempotency_key=f"reward:{grant.id}",
        reason=grant.source,
    )
    grant.balance_pending = False


async def start_reward_delivery(
    session: AsyncSession, grant: RewardGrant, *, can_post_balance: bool
) -> None:
    after_purchase = grant.status == reward_dal.AWAITING_PAYMENT
    grant.status = "pending"
    if grant.balance_pending and can_post_balance:
        await post_reward_balance(session, grant)
    if grant.days_applied and grant.traffic_applied and not grant.balance_pending:
        complete_grant(session, grant, at_creation=not after_purchase)


async def grant_reward(
    session: AsyncSession,
    settings: Settings,
    *,
    user_id: int,
    source: str,
    event_key: str,
    reward: Reward,
    tariff_key: str | None = None,
    expected_currency: str | None = None,
    wait_for_balance: bool = False,
    wait_for_purchase: bool = False,
) -> RewardGrant:
    if (
        not source
        or len(source) > 32
        or not event_key
        or len(event_key) > 180
        or event_key.startswith("merged:")
    ):
        raise ValueError("invalid_reward_identity")
    user = await user_dal.lock_user_by_id(session, user_id)
    if user is None:
        raise ValueError("reward_user_not_found")
    existing = await reward_dal.grant_for_event(session, user_id, source, event_key)
    if existing is not None:
        return existing
    if user.is_banned:
        raise ValueError("reward_account_blocked")
    currency = ""
    balance_pending = False
    if reward.amount_minor:
        balance = settings.balance_settings
        currency = expected_currency or balance.currency
        balance_pending = not balance.enabled or balance.currency != currency
        if balance_pending and not wait_for_balance:
            reason = "reward_currency_changed" if balance.enabled else "reward_balance_disabled"
            raise RewardBalanceUnavailable(reason)
    statement = (
        insert(RewardGrant)
        .values(
            user_id=user_id,
            source=source,
            event_key=event_key,
            tariff_key=tariff_key,
            currency=currency,
            balance_pending=bool(reward.amount_minor),
            status=reward_dal.AWAITING_PAYMENT if wait_for_purchase else "pending",
            days_applied=not reward.days,
            traffic_applied=not (reward.regular_bytes or reward.premium_bytes),
            **reward.model_dump(),
        )
        .on_conflict_do_nothing(index_elements=["user_id", "source", "event_key"])
        .returning(RewardGrant)
    )
    grant = await session.scalar(statement)
    if grant is None:
        existing = await reward_dal.grant_for_event(session, user_id, source, event_key)
        if existing is None:
            raise RuntimeError("Reward grant disappeared during delivery")
        return existing
    if not wait_for_purchase:
        await start_reward_delivery(session, grant, can_post_balance=not balance_pending)
    return grant
