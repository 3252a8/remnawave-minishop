"""The action button of a home banner: what an administrator may attach and what a customer gets.

The first and only kind opens subscription checkout with a promo code applied. The
period comes from the code's own conditions, so a banner follows later edits of the
code, and a customer to whom the code cannot apply is never sent to a checkout error.
"""

from dataclasses import dataclass
from typing import Literal

from sqlalchemy.ext.asyncio import AsyncSession

from bot.services.checkout_promos import subscription_checkout_promo_allowed, usable_checkout_promo
from bot.services.promo_effects import PromoEffects
from config.settings import Settings
from config.tariffs_config import Tariff, default_currency_key_for_settings
from db.dal import promo_code_dal, subscription_dal, user_dal
from db.models import PromoCode

BannerPromoProblem = Literal["not_found", "personal", "plugin", "not_checkout"]


@dataclass(frozen=True)
class CheckoutPromoOffer:
    promo_code: str
    # The checkout plan to open; None keeps checkout's usual choice.
    plan_id: str | None


async def banner_promo_problem(
    session: AsyncSession, settings: Settings, code: str
) -> BannerPromoProblem | None:
    """Why ``code`` cannot be offered to everyone in checkout, or None.

    An expired or exhausted code is accepted: it may be extended, and customers do
    not see the button until then.
    """

    promo = await promo_code_dal.get_promo_code_by_code(
        session,
        code,
        preserve_case=bool(settings.MIGRATION_REMNASHOP_PROMO_CODE_COMPAT_ENABLED),
    )
    return _promo_problem(promo)


def _promo_problem(promo: PromoCode | None) -> BannerPromoProblem | None:
    if promo is None or promo.archived_at is not None:
        return "not_found"
    if promo.user_id is not None:
        return "personal"
    if promo.owner_plugin_id:
        return "plugin"
    effects = PromoEffects.from_model(promo)
    if (
        effects.can_apply_standalone
        or not effects.applies_to_sale_mode("subscription")
        or not (effects.has_checkout_effect or effects.has_fixed_grant)
    ):
        return "not_checkout"
    return None


def _has_period_condition(effects: PromoEffects) -> bool:
    return (
        effects.exact_subscription_days is not None
        or effects.min_subscription_days is not None
        or effects.min_subscription_months is not None
    )


def _sold_periods(settings: Settings, tariff: Tariff) -> list[tuple[int, int]]:
    """(period key, days) the tariff sells, in its configured order (as /api/me lists them)."""

    currency = default_currency_key_for_settings(settings)
    periods = []
    for period in tariff.enabled_periods:
        price = tariff.period_price(int(period), currency)
        stars = tariff.period_price(int(period), "stars")
        if price is None and (stars is None or int(stars) <= 0):
            continue
        periods.append((int(period), tariff.period_duration_days(int(period))))
    return periods


async def customer_tariff_key(session: AsyncSession, user_id: int) -> str | None:
    """Find the tariff on the current panel account, including an expired subscription."""

    user = await user_dal.get_user_by_id(session, user_id)
    if user is None or not user.panel_user_uuid:
        return None
    subscription = await subscription_dal.get_active_subscription_by_user_id(
        session, user_id, user.panel_user_uuid
    )
    if subscription is None:
        subscription = await subscription_dal.get_latest_subscription_by_user_id(
            session, user_id, user.panel_user_uuid
        )
    return subscription.tariff_key if subscription is not None else None


async def checkout_promo_offer(
    session: AsyncSession,
    settings: Settings,
    *,
    user_id: int,
    promo_code: str,
    assigned_tariff_key: str | None,
    tariff_access_code: str | None = None,
) -> CheckoutPromoOffer | None:
    """The checkout a banner button opens for this customer, or None when it would fail.

    The tariff is the code's own when it has one, otherwise the customer's (or the
    default) one. A code with a period condition opens the shortest period that
    meets it. Otherwise, checkout opens at the tariff's first configured offer.
    """

    promo = await usable_checkout_promo(session, settings, promo_code)
    if promo is None or _promo_problem(promo) is not None:
        return None
    effects = PromoEffects.from_model(promo)
    code = str(promo.code or promo_code)
    tariffs_config = settings.tariffs_config
    if not tariffs_config:
        # Without tariffs checkout has no plan to preselect: only codes that any
        # period accepts can be offered.
        if (
            settings.traffic_sale_mode
            or _has_period_condition(effects)
            or effects.subscription_tariff_key
        ):
            return None
        allowed = await subscription_checkout_promo_allowed(
            session=session,
            settings=settings,
            user_id=user_id,
            promo=promo,
            tariff_key=None,
            duration_days=None,
            months=None,
        )
        return CheckoutPromoOffer(code, None) if allowed else None

    tariffs = tariffs_config.available_tariffs_for_user(assigned_tariff_key, tariff_access_code)
    wanted = effects.subscription_tariff_key or (
        assigned_tariff_key
        if any(tariff.key == assigned_tariff_key for tariff in tariffs)
        else tariffs_config.default_tariff
    )
    tariff = next((item for item in tariffs if item.key == wanted), None)
    if tariff is None or tariff.billing_model != "period":
        return None
    candidates = [
        (period, days)
        for period, days in _sold_periods(settings, tariff)
        if effects.matches_subscription("subscription", tariff.key, days)
        and effects.meets_threshold(
            sale_mode_base="subscription", months=period, duration_days=days, traffic_gb=None
        )
    ]
    if not candidates:
        return None
    period, days = (
        min(candidates, key=lambda item: item[1])
        if _has_period_condition(effects)
        else candidates[0]
    )
    allowed = await subscription_checkout_promo_allowed(
        session=session,
        settings=settings,
        user_id=user_id,
        promo=promo,
        tariff_key=tariff.key,
        duration_days=days,
        months=period,
    )
    if not allowed:
        return None
    return CheckoutPromoOffer(code, f"{tariff.key}:period:{period}")
