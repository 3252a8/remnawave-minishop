"""Resolve activation promo codes for admin subscription payloads."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from bot.infra.payment_events import sale_mode_base
from bot.services.subscription_gifts import is_gift_sale
from db.models import Payment, PromoCode, PromoCodeActivation

_HISTORICAL_MATCH_GRACE = timedelta(minutes=5)
_SUBSCRIPTION_CHECKOUT_SALE_MODE_BASES = frozenset(
    {"", "subscription", "traffic", "traffic_package"}
)


@dataclass(frozen=True)
class SubscriptionPromoInfo:
    promo_code_id: int | None
    promo_code: str | None


@dataclass(frozen=True)
class _CandidateActivation:
    promo_code_id: int
    promo_code: str
    activated_at: datetime | None
    is_checkout_promo: bool


def is_promo_subscription_provider(sub: Any) -> bool:
    return str(getattr(sub, "provider", "") or "").strip().lower() == "promo"


def _display_promo_code(promo: PromoCode) -> str | None:
    raw = getattr(promo, "archived_code", None) or getattr(promo, "code", None)
    code = str(raw or "").strip()
    return code or None


def _as_utc(value: Any) -> datetime | None:
    if not isinstance(value, datetime):
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def _is_standalone_subscription_activation(
    activation: PromoCodeActivation,
    promo: PromoCode,
) -> bool:
    if activation.balance_amount_minor is not None and int(activation.balance_amount_minor) > 0:
        return False
    if str(activation.to_tariff_key or "").strip():
        return False
    regular_traffic = activation.granted_regular_traffic_gb or activation.regular_traffic_gb
    premium_traffic = activation.granted_premium_traffic_gb or activation.premium_traffic_gb
    if float(regular_traffic or 0) > 0 or float(premium_traffic or 0) > 0:
        return False
    if activation.granted_days is not None or activation.bonus_days is not None:
        return int(activation.granted_days or 0) > 0 or int(activation.bonus_days or 0) > 0
    # Legacy rows created before effect snapshots rely on the promo code definition.
    return (
        int(promo.bonus_days or 0) > 0
        and float(promo.regular_traffic_gb or 0) == 0
        and float(promo.premium_traffic_gb or 0) == 0
        and not promo.balance_amount_minor
        and not str(promo.target_tariff_key or "").strip()
        and not bool(promo.bonus_requires_payment)
    )


def _candidate_from_row(
    activation: PromoCodeActivation,
    promo: PromoCode,
    payment_provider: str | None,
    payment_status: str | None,
    payment_sale_mode: str | None,
) -> _CandidateActivation | None:
    code = _display_promo_code(promo)
    if not code:
        return None
    if activation.payment_id is not None:
        normalized_sale_mode = str(payment_sale_mode or "").strip().lower()
        if (
            str(payment_provider or "").strip().lower() != "promo"
            or str(payment_status or "").strip().lower() != "succeeded"
            or is_gift_sale(normalized_sale_mode)
            or sale_mode_base(normalized_sale_mode) not in _SUBSCRIPTION_CHECKOUT_SALE_MODE_BASES
        ):
            return None
        return _CandidateActivation(
            promo_code_id=int(promo.promo_code_id),
            promo_code=code,
            activated_at=_as_utc(activation.activated_at),
            is_checkout_promo=True,
        )
    if not _is_standalone_subscription_activation(activation, promo):
        return None
    return _CandidateActivation(
        promo_code_id=int(promo.promo_code_id),
        promo_code=code,
        activated_at=_as_utc(activation.activated_at),
        is_checkout_promo=False,
    )


def _match_historical_activation(
    sub: Any,
    candidates: Sequence[_CandidateActivation],
) -> _CandidateActivation | None:
    if not candidates:
        return None
    sub_start = _as_utc(getattr(sub, "start_date", None))
    sub_end = _as_utc(getattr(sub, "end_date", None))
    eligible = [
        candidate
        for candidate in candidates
        if sub_end is None
        or candidate.activated_at is None
        or candidate.activated_at <= sub_end + _HISTORICAL_MATCH_GRACE
    ]
    if not eligible:
        return None
    if sub_start is None:
        # Imported subscriptions can lack a start date. A later extension
        # must not be attributed to the original activation.
        return eligible[0] if len({item.promo_code_id for item in eligible}) == 1 else None

    near_start = [
        candidate
        for candidate in eligible
        if candidate.activated_at is not None
        and abs(candidate.activated_at - sub_start) <= _HISTORICAL_MATCH_GRACE
    ]
    if near_start:
        closest = min(
            abs((candidate.activated_at or sub_start) - sub_start) for candidate in near_start
        )
        matches = [
            item
            for item in near_start
            if abs((item.activated_at or sub_start) - sub_start) == closest
        ]
        return matches[0] if len({item.promo_code_id for item in matches}) == 1 else None

    in_window = [
        candidate
        for candidate in eligible
        if candidate.activated_at is not None
        and candidate.activated_at >= sub_start - _HISTORICAL_MATCH_GRACE
    ]
    if not in_window:
        return None
    checkout_matches = [candidate for candidate in in_window if candidate.is_checkout_promo]
    if checkout_matches:
        return checkout_matches[-1]
    return in_window[0]


async def resolve_subscription_promo_codes(
    session: AsyncSession,
    subscriptions: Sequence[Any],
) -> dict[int, SubscriptionPromoInfo]:
    """Resolve activation promo code metadata for promo-provider subscriptions."""

    unique_subs: dict[int, Any] = {}
    for sub in subscriptions:
        if sub is None or not is_promo_subscription_provider(sub):
            continue
        raw_sub_id = getattr(sub, "subscription_id", None)
        if raw_sub_id is None:
            continue
        sub_id = int(raw_sub_id)
        if sub_id not in unique_subs:
            unique_subs[sub_id] = sub

    if not unique_subs:
        return {}

    resolved: dict[int, SubscriptionPromoInfo] = {}
    direct_subs: list[tuple[int, int]] = []
    fallback_subs: list[tuple[int, Any]] = []
    for sub_id, sub in unique_subs.items():
        raw_promo_id = getattr(sub, "promo_code_id", None)
        if raw_promo_id:
            direct_subs.append((sub_id, int(raw_promo_id)))
        else:
            fallback_subs.append((sub_id, sub))

    if direct_subs:
        promo_ids = sorted({promo_id for _, promo_id in direct_subs})
        promo_rows = (
            (await session.execute(select(PromoCode).where(PromoCode.promo_code_id.in_(promo_ids))))
            .scalars()
            .all()
        )
        promos_by_id = {int(promo.promo_code_id): promo for promo in promo_rows}
        for sub_id, promo_id in direct_subs:
            promo = promos_by_id.get(promo_id)
            code = _display_promo_code(promo) if promo is not None else None
            if promo is not None and code:
                resolved[sub_id] = SubscriptionPromoInfo(
                    promo_code_id=int(promo.promo_code_id),
                    promo_code=code,
                )
            else:
                fallback_subs.append((sub_id, unique_subs[sub_id]))

    if fallback_subs:
        user_ids = sorted(
            {
                int(user_id)
                for _, sub in fallback_subs
                for user_id in (getattr(sub, "user_id", None),)
                if user_id is not None
            }
        )
        if user_ids:
            stmt = (
                select(
                    PromoCodeActivation,
                    PromoCode,
                    Payment.provider,
                    Payment.status,
                    Payment.sale_mode,
                )
                .join(PromoCode, PromoCode.promo_code_id == PromoCodeActivation.promo_code_id)
                .outerjoin(Payment, Payment.payment_id == PromoCodeActivation.payment_id)
                .where(PromoCodeActivation.user_id.in_(user_ids))
                .order_by(
                    PromoCodeActivation.activated_at.asc(),
                    PromoCodeActivation.activation_id.asc(),
                )
            )
            candidates_by_user: dict[int, list[_CandidateActivation]] = {}
            for activation, promo, payment_provider, payment_status, payment_sale_mode in (
                await session.execute(stmt)
            ).all():
                candidate = _candidate_from_row(
                    activation,
                    promo,
                    payment_provider,
                    payment_status,
                    payment_sale_mode,
                )
                if candidate is not None:
                    candidates_by_user.setdefault(int(activation.user_id), []).append(candidate)

            for sub_id, sub in fallback_subs:
                raw_user_id = getattr(sub, "user_id", None)
                if raw_user_id is None:
                    continue
                match = _match_historical_activation(
                    sub,
                    candidates_by_user.get(int(raw_user_id), ()),
                )
                if match is not None:
                    resolved[sub_id] = SubscriptionPromoInfo(
                        promo_code_id=match.promo_code_id,
                        promo_code=match.promo_code,
                    )

    return resolved


async def resolve_subscription_promo_code(
    session: AsyncSession,
    subscription: Any,
) -> SubscriptionPromoInfo | None:
    if subscription is None or not is_promo_subscription_provider(subscription):
        return None
    raw_sub_id = getattr(subscription, "subscription_id", None)
    if raw_sub_id is None:
        return None
    resolved = await resolve_subscription_promo_codes(session, (subscription,))
    return resolved.get(int(raw_sub_id))
