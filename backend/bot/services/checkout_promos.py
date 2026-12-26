from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from bot.infra.pricing import PriceContext, resolve_effective_price
from bot.infra.promo_policies import (
    PromoRedemptionContext,
    evaluate_promo_access,
    evaluate_promo_redemption,
)
from bot.services.activation_code_input import validate_code_input
from bot.services.code_attempts import check_code_attempt
from bot.services.promo_effects import PromoEffects, summarize_effects, validate_effects
from config.settings import Settings
from config.subscription_periods import checkout_duration_days
from config.tariffs_config import default_payment_currency_code_for_settings
from db.dal import promo_code_dal, user_dal
from db.models import PromoCode


@dataclass(frozen=True)
class CheckoutPromoResult:
    promo_code_id: int
    code: str
    effects: PromoEffects
    base_amount: float
    effective_amount: float
    effective_stars: int | None
    discount_percent: float
    discount_amount: float
    effect_summary: str
    charged_months: int | None
    charged_gb: float | None
    quoted_at: datetime
    max_uses_per_user: int | None = 1
    charged_days: int | None = None


@dataclass(frozen=True)
class CheckoutPromoError:
    status: int
    code: str
    message: str
    retry_after: int | None = None
    period_mismatch: tuple[str, PromoEffects] | None = None


def _sale_mode_base(sale_mode: str) -> str:
    return str(sale_mode or "").split("@", 1)[0].split("|", 1)[0]


def _sale_mode_tariff_key(sale_mode: str) -> str | None:
    if "@" not in str(sale_mode or ""):
        return None
    return str(sale_mode).split("@", 1)[1].split("|", 1)[0] or None


def _sale_mode_is_traffic(sale_mode: str) -> bool:
    return _sale_mode_base(sale_mode) in {
        "traffic",
        "traffic_package",
        "topup",
        "premium_topup",
    }


async def _promo_model(
    session: AsyncSession,
    settings: Settings,
    *,
    code_input: Any = None,
    promo_code_id: int | None = None,
    lock_for_checkout: bool = False,
) -> PromoCode | None:
    if promo_code_id is not None:
        promo = await promo_code_dal.get_promo_code_by_id(
            session,
            int(promo_code_id),
            for_update=lock_for_checkout,
        )
        if promo is None or getattr(promo, "archived_at", None) is not None:
            return None
        return promo

    try:
        code = validate_code_input(code_input)
    except ValueError:
        return None
    if not code:
        return None
    preserve_case = bool(settings.MIGRATION_REMNASHOP_PROMO_CODE_COMPAT_ENABLED)
    lookup_code = code if preserve_case else code.upper()
    return await promo_code_dal.get_active_promo_code_by_code_str(
        session,
        lookup_code,
        preserve_case=preserve_case,
        for_update=lock_for_checkout,
    )


async def resolve_checkout_promo(
    *,
    session: AsyncSession,
    settings: Settings,
    user_id: int,
    sale_mode: str,
    payment_units: int | float,
    traffic_gb: float | None,
    method: str,
    base_amount: float,
    base_stars: int | None,
    code_input: Any = None,
    promo_code_id: int | None = None,
    lock_for_checkout: bool = False,
    preview_subscription_period: bool = False,
) -> tuple[CheckoutPromoResult | None, CheckoutPromoError | None]:
    try:
        code = validate_code_input(code_input) if code_input not in (None, "") else ""
    except ValueError:
        return None, CheckoutPromoError(400, "invalid_activation_code", "Invalid activation code")
    if not code and promo_code_id is None:
        return None, None
    throttle = await check_code_attempt(session, settings, user_id)
    if throttle.locked:
        return None, CheckoutPromoError(429, "rate_limited", "rate_limited", throttle.retry_after)
    if lock_for_checkout:
        # Acquire the user lock before promo_codes FOR UPDATE so checkout and
        # payment-finalization paths share the same users -> promo_codes lock order.
        await user_dal.lock_user_by_id(session, user_id)
    promo = await _promo_model(
        session,
        settings,
        code_input=code,
        promo_code_id=promo_code_id,
        lock_for_checkout=lock_for_checkout,
    )
    if promo is None:
        throttle = await check_code_attempt(session, settings, user_id, failed=True)
        if throttle.locked:
            return None, CheckoutPromoError(
                429, "rate_limited", "rate_limited", throttle.retry_after
            )
        return None, CheckoutPromoError(400, "promo_code_not_found", "Code is not available")

    effects = PromoEffects.from_model(promo)
    if getattr(promo, "partner_id", None) and not settings.PARTNER_PROGRAM_ENABLED:
        return None, CheckoutPromoError(400, "promo_code_not_found", "Code is not available")
    access = await evaluate_promo_access(
        PromoRedemptionContext(
            session=session,
            user_id=user_id,
            promo_model=promo,
            effects=effects,
            sale_mode_base=_sale_mode_base(sale_mode),
            months=int(payment_units) if _sale_mode_base(sale_mode) == "subscription" else None,
            traffic_gb=traffic_gb,
        ),
        include_policies=False,
    )
    if not access.allowed:
        throttle = await check_code_attempt(session, settings, user_id, failed=True)
        if throttle.locked:
            return None, CheckoutPromoError(
                429, "rate_limited", "rate_limited", throttle.retry_after
            )
        return None, CheckoutPromoError(400, "promo_code_not_found", "Code is not available")
    try:
        validate_effects(
            effects,
            max_duration_multiplier=float(settings.PROMO_DURATION_MULTIPLIER_MAX),
            max_traffic_multiplier=float(settings.PROMO_TRAFFIC_MULTIPLIER_MAX),
        )
    except ValueError:
        return None, CheckoutPromoError(400, "promo_code_invalid", "Code is not available")

    if effects.can_apply_standalone:
        return None, CheckoutPromoError(
            400,
            "promo_code_direct_activation_required",
            "Activate this code outside checkout",
        )

    sale_base = _sale_mode_base(sale_mode)
    months = int(payment_units) if sale_base == "subscription" else None
    traffic_units = traffic_gb if _sale_mode_is_traffic(sale_mode) else None
    tariff_key = _sale_mode_tariff_key(sale_mode)
    if effects.premium_traffic_gb > 0 and sale_base == "subscription":
        tariffs_config = settings.tariffs_config
        grant_tariff_key = tariff_key or getattr(tariffs_config, "default_tariff", None)
        try:
            tariff = (
                tariffs_config.require_configured(grant_tariff_key)
                if tariffs_config and grant_tariff_key
                else None
            )
        except (KeyError, ValueError):
            tariff = None
        if tariff is None or not tariff.premium_squad_uuids:
            return None, CheckoutPromoError(
                400,
                "promo_code_premium_traffic_unavailable",
                "Premium traffic is unavailable for this tariff",
            )
    if not effects.applies_to_sale_mode(sale_base):
        return None, CheckoutPromoError(
            400,
            "promo_code_not_applicable",
            "Code does not apply to this purchase",
        )
    if effects.has_fixed_grant and sale_base != "subscription":
        return None, CheckoutPromoError(
            400,
            "promo_code_not_applicable",
            "Code does not apply to this purchase",
        )

    duration_days = checkout_duration_days(settings, payment_units, sale_mode)
    matches_subscription = effects.matches_subscription(sale_base, tariff_key, duration_days)
    can_preview_period = (
        preview_subscription_period
        and sale_base == "subscription"
        and effects.matches_subscription(sale_base, tariff_key, effects.exact_subscription_days)
    )
    if not matches_subscription and not can_preview_period:
        return None, CheckoutPromoError(
            400, "promo_code_not_applicable", "Code does not apply to this purchase"
        )
    promo_code = str(promo.code or code)
    decision = await evaluate_promo_redemption(
        PromoRedemptionContext(
            session=session,
            user_id=user_id,
            promo_model=promo,
            effects=effects,
            sale_mode_base=sale_base,
            months=months,
            duration_days=duration_days,
            traffic_gb=traffic_units,
        )
    )
    if not decision.allowed:
        reason_key = decision.reason_key or "promo_code_not_applicable"
        message = reason_key
        if reason_key == "promo_code_min_days_required":
            from bot.middlewares.i18n import get_i18n_instance

            message = get_i18n_instance().gettext(
                settings.DEFAULT_LANGUAGE,
                "promo_code_min_days_required",
                days=effects.min_subscription_days,
            )
        elif reason_key == "promo_code_min_period_required":
            message = f"Code applies from {effects.min_subscription_months} months"
        elif reason_key == "promo_code_min_traffic_required":
            required_gb = float(effects.min_traffic_gb or 0)
            message = f"Code applies from {required_gb:g} GB"
        elif reason_key == "promo_code_pending_payment_exists":
            message = "A pending payment already uses this code"
        elif reason_key == "promo_code_already_used_by_user":
            message = "This code has already been used"
        elif reason_key == "promo_code_new_customers_only":
            from bot.middlewares.i18n import get_i18n_instance

            message = get_i18n_instance().gettext(
                settings.DEFAULT_LANGUAGE,
                "promo_code_new_customers_only",
            )
        period_mismatch = (
            (promo_code, effects)
            if can_preview_period
            and reason_key in {"promo_code_min_days_required", "promo_code_min_period_required"}
            and not effects.meets_threshold(
                sale_mode_base=sale_base,
                months=months,
                duration_days=duration_days,
                traffic_gb=traffic_units,
            )
            else None
        )
        return None, CheckoutPromoError(400, reason_key, message, period_mismatch=period_mismatch)

    if not matches_subscription:
        return None, CheckoutPromoError(
            400,
            "promo_code_not_applicable",
            "Code does not apply to this purchase",
            period_mismatch=(promo_code, effects),
        )

    effective = resolve_effective_price(
        PriceContext(
            sale_mode=sale_mode,
            sale_mode_base=sale_base,
            tariff_key=tariff_key,
            units=payment_units,
            currency=(
                "XTR" if method == "stars" else default_payment_currency_code_for_settings(settings)
            ),
            is_stars=method == "stars",
            user_id=user_id,
            base_amount=base_amount,
            base_stars=base_stars,
            promo=effects,
            promo_code_id=int(promo.promo_code_id),
            months=months,
            duration_days=duration_days,
            traffic_gb=traffic_units,
        )
    )
    maximum = getattr(promo, "max_uses_per_user", 1)
    # Stacked reductions or currency rounding can turn a partial discount into a free order.
    charge = effective.stars if method == "stars" else effective.amount
    if maximum != 1 and not (charge and charge > 0):
        return None, CheckoutPromoError(
            400, "promo_code_not_applicable", "Repeated use requires a paid purchase"
        )
    return (
        CheckoutPromoResult(
            promo_code_id=int(promo.promo_code_id),
            code=promo_code,
            effects=effects,
            base_amount=base_amount,
            effective_amount=effective.amount,
            effective_stars=effective.stars,
            discount_percent=effective.total_discount_percent,
            discount_amount=effective.discount_amount,
            effect_summary=summarize_effects(effects),
            charged_months=months,
            charged_days=checkout_duration_days(settings, payment_units, sale_mode),
            charged_gb=traffic_units,
            quoted_at=datetime.now(UTC),
            max_uses_per_user=maximum,
        ),
        None,
    )


async def resolve_best_checkout_promo(
    candidate_codes: Sequence[str],
    *,
    session: AsyncSession,
    settings: Settings,
    user_id: int,
    sale_mode: str,
    payment_units: int | float,
    base_amount: float,
    base_stars: int | None = None,
    method: str = "telegram",
    traffic_gb: float | None = None,
) -> CheckoutPromoResult | None:
    """Return the payable candidate with the largest monetary reduction."""

    best: CheckoutPromoResult | None = None
    for code in candidate_codes:
        result, error = await resolve_checkout_promo(
            session=session,
            settings=settings,
            user_id=user_id,
            code_input=code,
            sale_mode=sale_mode,
            payment_units=payment_units,
            traffic_gb=traffic_gb,
            method=method,
            base_amount=base_amount,
            base_stars=base_stars,
        )
        if error is not None or result is None or result.discount_amount <= 0:
            continue
        if method == "stars":
            if result.effective_stars is None or result.effective_stars <= 0:
                continue
        elif result.effective_amount <= 0:
            continue
        if best is None or (
            result.discount_amount,
            result.discount_percent,
        ) > (
            best.discount_amount,
            best.discount_percent,
        ):
            best = result
    return best


async def usable_checkout_promo(
    session: AsyncSession, settings: Settings, code_input: str
) -> PromoCode | None:
    """The promo code checkout would look up for ``code_input``, or None."""

    return await _promo_model(session, settings, code_input=code_input)


async def subscription_checkout_promo_allowed(
    *,
    session: AsyncSession,
    settings: Settings,
    user_id: int,
    promo: PromoCode,
    tariff_key: str | None,
    duration_days: int | None,
    months: int | None,
) -> bool:
    """Whether checkout would accept ``promo`` for this subscription period.

    The checks resolve_checkout_promo runs for a subscription purchase, without
    counting a typed code attempt (an offer shown to the customer is not one) and
    without pricing. Keep the two in step.
    """

    effects = PromoEffects.from_model(promo)
    if getattr(promo, "partner_id", None) and not settings.PARTNER_PROGRAM_ENABLED:
        return False
    context = PromoRedemptionContext(
        session=session,
        user_id=user_id,
        promo_model=promo,
        effects=effects,
        sale_mode_base="subscription",
        months=months,
        duration_days=duration_days,
    )
    if not (await evaluate_promo_access(context, include_policies=False)).allowed:
        return False
    try:
        validate_effects(
            effects,
            max_duration_multiplier=float(settings.PROMO_DURATION_MULTIPLIER_MAX),
            max_traffic_multiplier=float(settings.PROMO_TRAFFIC_MULTIPLIER_MAX),
        )
    except ValueError:
        return False
    if effects.can_apply_standalone or not effects.applies_to_sale_mode("subscription"):
        return False
    if effects.premium_traffic_gb > 0:
        tariffs_config = settings.tariffs_config
        grant_tariff_key = tariff_key or getattr(tariffs_config, "default_tariff", None)
        try:
            tariff = (
                tariffs_config.require_configured(grant_tariff_key)
                if tariffs_config and grant_tariff_key
                else None
            )
        except (KeyError, ValueError):
            tariff = None
        if tariff is None or not tariff.premium_squad_uuids:
            return False
    if not effects.matches_subscription("subscription", tariff_key, duration_days):
        return False
    return (await evaluate_promo_redemption(context)).allowed


def checkout_promo_payment_fields(promo: CheckoutPromoResult | None) -> Mapping[str, Any]:
    if promo is None:
        return {}
    return {
        "promo_code_id": promo.promo_code_id,
        "promo_new_customers_only": bool(promo.effects.new_customers_only),
        "promo_max_uses_per_user": promo.max_uses_per_user,
        "promo_effect_summary": promo.effect_summary,
        "promo_bonus_days": promo.effects.bonus_days,
        "promo_regular_traffic_gb": promo.effects.regular_traffic_gb or None,
        "promo_premium_traffic_gb": promo.effects.premium_traffic_gb or None,
        "promo_discount_percent": promo.effects.discount_percent,
        "promo_duration_multiplier": (
            promo.effects.duration_multiplier if promo.effects.duration_multiplier != 1.0 else None
        ),
        "promo_traffic_multiplier": (
            promo.effects.traffic_multiplier if promo.effects.traffic_multiplier != 1.0 else None
        ),
        "promo_applies_to": promo.effects.applies_to,
        "promo_min_subscription_months": promo.effects.min_subscription_months,
        "promo_min_traffic_gb": promo.effects.min_traffic_gb,
        "checkout_base_amount": promo.base_amount,
        "checkout_discount_amount": promo.discount_amount,
        "checkout_charged_months": promo.charged_months,
        "checkout_charged_days": promo.charged_days,
        "promo_min_subscription_days": promo.effects.min_subscription_days,
        "promo_subscription_tariff_key": promo.effects.subscription_tariff_key,
        "promo_exact_subscription_days": promo.effects.exact_subscription_days,
        "checkout_charged_gb": promo.charged_gb,
        "checkout_quoted_at": promo.quoted_at,
    }
