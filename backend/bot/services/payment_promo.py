from __future__ import annotations

import logging
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from bot.infra.promo_policies import PromoRedemptionContext, evaluate_promo_access
from bot.services.promo_effects import PromoEffects, summarize_effects
from config.subscription_periods import legacy_months_to_days
from db.dal import promo_code_dal
from db.dal.promo_usage_dal import PromoUserLimit, can_repeat_activation

logger = logging.getLogger(__name__)


class PaymentPromoRedemptionError(RuntimeError):
    """Reject fulfillment when an attached one-time code cannot be consumed."""


def _optional_float(value: Any) -> float | None:
    if value is None:
        return None
    try:
        text = str(value).strip()
        if not text:
            return None
        return float(text)
    except (TypeError, ValueError):
        return None


async def load_payment_promo_effects(
    session: AsyncSession,
    payment_or_promo_code_id: Any | None,
) -> tuple[Any | None, PromoEffects | None]:
    payment = None
    promo_code_id = payment_or_promo_code_id
    if payment_or_promo_code_id is not None and not isinstance(payment_or_promo_code_id, int):
        payment = payment_or_promo_code_id
        promo_code_id = getattr(payment, "promo_code_id", None)
    if not promo_code_id:
        return None, None
    promo_model = await promo_code_dal.get_promo_code_by_id(session, promo_code_id)
    if promo_model is None:
        logger.warning("Attached code ID %s was not found.", promo_code_id)
        raise PaymentPromoRedemptionError("Attached code is unavailable")
    snapshot_effects = PromoEffects.from_payment_snapshot(payment) if payment is not None else None
    return promo_model, snapshot_effects or PromoEffects.from_model(promo_model)


async def consume_payment_promo(
    *,
    session: AsyncSession,
    user_id: int,
    promo_model: Any,
    effects: PromoEffects,
    payment_id: int,
    sale_mode_base: str,
    months: int | None,
    traffic_gb: float | None,
    payment: Any | None = None,
    granted_days: int | None = None,
    granted_gb: float | None = None,
    granted_regular_traffic_gb: float | None = None,
    granted_premium_traffic_gb: float | None = None,
) -> bool:
    promo_code_id = int(promo_model.promo_code_id)
    locked_promo = await promo_code_dal.get_promo_code_by_id(
        session, promo_code_id, for_update=True
    )
    if locked_promo is None:
        raise PaymentPromoRedemptionError("Attached code is unavailable")
    access = await evaluate_promo_access(
        PromoRedemptionContext(
            session=session,
            user_id=user_id,
            promo_model=locked_promo,
            effects=effects,
            sale_mode_base=sale_mode_base,
            months=months,
            traffic_gb=traffic_gb,
            payment_id=payment_id,
        )
    )
    if not access.allowed:
        raise PaymentPromoRedemptionError("Attached code is unavailable")
    existing = await promo_code_dal.get_user_activation_for_promo(
        session,
        promo_code_id,
        user_id,
        payment_id=payment_id,
    )
    allow_existing_user = bool(getattr(payment, "promo_conflict_override", False))
    if existing is not None:
        if int(getattr(existing, "payment_id", 0) or 0) == int(payment_id):
            return True
        maximum = (
            getattr(payment, "promo_max_uses_per_user", 1)
            if payment is not None
            else getattr(locked_promo, "max_uses_per_user", 1)
        )
        if (
            payment is not None
            and not allow_existing_user
            and maximum != 1
            and not (
                (getattr(payment, "amount", None) or 0) > 0
                or (getattr(payment, "user_balance_amount_minor", None) or 0) > 0
                or (getattr(payment, "partner_balance_amount_minor", None) or 0) > 0
            )
        ):
            raise PaymentPromoRedemptionError("Repeated use requires a paid purchase")
        if not allow_existing_user and not await can_repeat_activation(
            session, promo_code_id, user_id, maximum
        ):
            raise PaymentPromoRedemptionError("Attached code was consumed by another payment")

    duration_days = (
        getattr(payment, "subscription_duration_days", None)
        if getattr(payment, "period_semantics", None) == "fixed_days"
        else None
    )
    if (
        not effects.matches_subscription(
            sale_mode_base,
            getattr(payment, "tariff_key", None),
            duration_days or (legacy_months_to_days(months) if months else None),
        )
        or (effects.has_fixed_grant and sale_mode_base != "subscription")
        or not effects.applies_to_sale_mode(sale_mode_base)
        or not effects.meets_threshold(
            sale_mode_base=sale_mode_base,
            months=months,
            duration_days=duration_days,
            traffic_gb=traffic_gb,
        )
    ):
        logger.warning(
            "Attached code %s was denied at success for user %s: invoice scope mismatch",
            promo_code_id,
            user_id,
        )
        raise PaymentPromoRedemptionError("Attached code does not match the payment")

    activation = await promo_code_dal.consume_promo_activation(
        session,
        promo_code_id,
        user_id,
        payment_id=payment_id,
        enforce_limit=False,
        effect_summary=summarize_effects(effects),
        bonus_days=effects.bonus_days,
        regular_traffic_gb=effects.regular_traffic_gb or None,
        premium_traffic_gb=effects.premium_traffic_gb or None,
        discount_percent=effects.discount_percent,
        duration_multiplier=effects.duration_multiplier
        if effects.duration_multiplier != 1.0
        else None,
        traffic_multiplier=effects.traffic_multiplier
        if effects.traffic_multiplier != 1.0
        else None,
        applies_to=effects.applies_to,
        base_amount=_optional_float(getattr(payment, "checkout_base_amount", None)),
        discount_amount=_optional_float(getattr(payment, "checkout_discount_amount", None)),
        charged_months=months,
        charged_days=getattr(payment, "subscription_duration_days", None),
        charged_gb=traffic_gb,
        granted_days=granted_days,
        granted_gb=granted_gb,
        granted_regular_traffic_gb=granted_regular_traffic_gb,
        granted_premium_traffic_gb=granted_premium_traffic_gb,
        allow_existing_user=allow_existing_user,
        user_limit=PromoUserLimit(getattr(payment, "promo_max_uses_per_user", 1))
        if payment is not None
        else None,
    )
    if activation is None:
        raise PaymentPromoRedemptionError("Attached code could not be consumed")
    return True
