from __future__ import annotations

import logging
from datetime import UTC, datetime
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from bot.services.subscription_service_impl.core import SubscriptionService
from bot.services.subscription_service_impl.profile import ProfileSubscription
from config.settings import Settings
from config.tariffs_config import default_currency_key_for_settings, payment_currency_code
from db.dal import tariff_dal

from .billing_checkout_bundle import (
    CheckoutPricingContext,
    checkout_pricing_windows_from_records,
    price_checkout_addon_definitions,
)
from .billing_common import _subscription_is_trial

logger = logging.getLogger(__name__)


async def attach_checkout_pricing_context_to_plans(
    session: AsyncSession,
    settings: Settings,
    *,
    local_sub: Any | None,
    plans: list[dict[str, Any]],
    profile: ProfileSubscription | None = None,
) -> None:
    if local_sub is None or not settings.tariffs_config:
        return
    if _subscription_is_trial(local_sub):
        for plan in plans:
            if str(plan.get("sale_mode") or "subscription") != "subscription":
                continue
            plan.pop("tariff_switch_required", None)
        return
    try:
        active_tariff = settings.tariffs_config.require_configured(local_sub.tariff_key)
    except Exception:
        active_tariff = None
    pricing_now = profile.at if profile is not None else datetime.now(UTC)
    local_end_at = local_sub.end_date
    if local_end_at.tzinfo is None:
        local_end_at = local_end_at.replace(tzinfo=UTC)
    flexible_records = (
        await tariff_dal.get_active_flexible_traffic_limit_records(
            session,
            subscription_id=int(local_sub.subscription_id),
            at=pricing_now,
        )
        if active_tariff is not None
        else {}
    )
    flexible_window_records = (
        await tariff_dal.list_flexible_traffic_limit_records_in_window(
            session,
            subscription_id=int(local_sub.subscription_id),
            valid_from=pricing_now,
            valid_until=local_end_at,
        )
        if active_tariff is not None
        else []
    )
    hwid_summary: dict[str, Any] = {}
    if active_tariff is not None:
        hwid_summary = (
            await profile.hwid_summary(session)
            if profile is not None
            else await tariff_dal.get_hwid_device_entitlement_summary(
                session,
                subscription_id=int(local_sub.subscription_id),
                at=pricing_now,
                include_future=True,
            )
        )
    next_hwid_window = hwid_summary.get("next_valid_from")
    if next_hwid_window is not None and next_hwid_window.tzinfo is None:
        next_hwid_window = next_hwid_window.replace(tzinfo=UTC)
    has_future_hwid_window = bool(next_hwid_window is not None and next_hwid_window < local_end_at)
    for plan in plans:
        if str(plan.get("sale_mode") or "subscription") != "subscription":
            continue
        target_key = str(plan.get("tariff_key") or "").strip()
        if active_tariff is None or target_key != active_tariff.key:
            plan["checkout_addons"] = {}
            plan["tariff_switch_required"] = True
            continue
        definitions = plan.get("checkout_addons")
        if not isinstance(definitions, dict) or not definitions:
            continue
        definitions = dict(definitions)
        if has_future_hwid_window:
            definitions.pop("devices", None)
        if not definitions:
            plan["checkout_addons"] = {}
            continue
        current_regular_limit_gb = float(
            local_sub.tier_baseline_bytes or active_tariff.monthly_bytes or 0
        ) / (1024**3)
        current_premium_limit_gb = float(
            local_sub.premium_baseline_bytes or active_tariff.premium_monthly_bytes or 0
        ) / (1024**3)
        current_regular_monthly_price = float(
            getattr(flexible_records.get("traffic"), "monthly_amount", 0) or 0
        )
        current_premium_monthly_price = float(
            getattr(flexible_records.get("premium_traffic"), "monthly_amount", 0) or 0
        )
        current_regular_monthly_stars = int(
            getattr(flexible_records.get("traffic"), "monthly_stars_amount", 0) or 0
        )
        current_premium_monthly_stars = int(
            getattr(
                flexible_records.get("premium_traffic"),
                "monthly_stars_amount",
                0,
            )
            or 0
        )
        context = CheckoutPricingContext(
            active_subscription_id=int(local_sub.subscription_id),
            active_tariff_key=active_tariff.key,
            active_end_at=local_end_at,
            current_device_count=max(0, int(local_sub.extra_hwid_devices or 0)),
            current_regular_limit_gb=current_regular_limit_gb,
            current_premium_limit_gb=current_premium_limit_gb,
            current_regular_monthly_price=current_regular_monthly_price,
            current_premium_monthly_price=current_premium_monthly_price,
            current_regular_monthly_stars=current_regular_monthly_stars,
            current_premium_monthly_stars=current_premium_monthly_stars,
            regular_windows=checkout_pricing_windows_from_records(
                flexible_window_records,
                kind="traffic",
                start_at=pricing_now,
                end_at=local_end_at,
                fallback_units=current_regular_limit_gb,
                fallback_monthly_price=current_regular_monthly_price,
                fallback_monthly_stars=current_regular_monthly_stars,
            ),
            premium_windows=checkout_pricing_windows_from_records(
                flexible_window_records,
                kind="premium_traffic",
                start_at=pricing_now,
                end_at=local_end_at,
                fallback_units=current_premium_limit_gb,
                fallback_monthly_price=current_premium_monthly_price,
                fallback_monthly_stars=current_premium_monthly_stars,
            ),
        )
        priced = price_checkout_addon_definitions(definitions, context)
        requested_initials = {
            "devices": float(context.current_device_count),
            "traffic": float(context.current_regular_limit_gb or 0),
            "premium_traffic": float(context.current_premium_limit_gb or 0),
        }
        for kind, definition in priced.items():
            candidates = sorted(
                float(option.get("extra_units") if kind == "devices" else option.get("total_units"))
                for option in list(definition.get("options") or [])
            )
            requested = requested_initials.get(kind, 0.0)
            initial = next((value for value in candidates if value >= requested), None)
            if initial is None and candidates:
                initial = candidates[-1]
            if initial is not None:
                definition["initial_units"] = initial
        plan["checkout_addons"] = priced


def _webapp_iso_datetime(value: Any | None) -> str | None:
    if not value:
        return None
    if isinstance(value, datetime):
        normalized = value if value.tzinfo else value.replace(tzinfo=UTC)
        return normalized.isoformat()
    return str(value)


def _webapp_datetime_text(value: Any | None) -> str | None:
    if not value:
        return None
    if isinstance(value, datetime):
        normalized = value if value.tzinfo else value.replace(tzinfo=UTC)
        return normalized.strftime("%d.%m.%Y %H:%M")
    return str(value)


async def _attach_hwid_renewal_quotes_to_plans(
    session: AsyncSession,
    subscription_service: SubscriptionService,
    *,
    user_id: int,
    settings: Settings,
    active: dict[str, Any] | None,
    profile: ProfileSubscription,
    plans: list[dict[str, Any]],
) -> None:
    quote_method = getattr(subscription_service, "quote_hwid_device_renewal_for_subscription", None)
    if not callable(quote_method):
        return
    if not active or not profile.active or not settings.tariffs_config:
        return
    if not active.get("end_date") or int(active.get("extra_hwid_devices") or 0) <= 0:
        return

    default_currency = default_currency_key_for_settings(settings)
    default_currency_code = payment_currency_code(default_currency)
    for plan in plans:
        if str(plan.get("sale_mode") or "subscription") != "subscription":
            continue
        target_tariff_key = str(plan.get("tariff_key") or "").strip()
        if not target_tariff_key:
            continue
        try:
            months = int(plan.get("period_key", plan.get("months")) or 0)
        except (TypeError, ValueError):
            continue
        if months <= 0:
            continue
        try:
            currency_quote = await quote_method(
                session,
                user_id=user_id,
                target_tariff_key=target_tariff_key,
                months=months,
                currency=default_currency,
                profile=profile,
            )
            stars_quote = await quote_method(
                session,
                user_id=user_id,
                target_tariff_key=target_tariff_key,
                months=months,
                currency="stars",
                profile=profile,
            )
        except Exception:
            logger.exception(
                "Failed to quote HWID renewal for plan %s/%s",
                target_tariff_key,
                months,
            )
            continue
        quote = currency_quote or stars_quote
        if not quote:
            continue
        valid_from = quote.get("valid_from")
        valid_until = quote.get("valid_until")
        active_until = quote.get("active_until")
        renewal = {
            "available": True,
            "device_count": int(quote.get("device_count") or 0),
            "price": float(currency_quote.get("price") if currency_quote else 0),
            "currency": default_currency_code,
            "valid_from": _webapp_iso_datetime(valid_from),
            "valid_from_text": _webapp_datetime_text(valid_from),
            "valid_until": _webapp_iso_datetime(valid_until),
            "valid_until_text": _webapp_datetime_text(valid_until),
            "active_until": _webapp_iso_datetime(active_until),
            "active_until_text": _webapp_datetime_text(active_until),
            "pricing_period_months": quote.get("pricing_period_months"),
            "pricing_period_days": quote.get("pricing_period_days"),
            "traffic_bonus_gb": float(quote.get("traffic_bonus_gb") or 0),
        }
        if stars_quote and int(stars_quote.get("price") or 0) > 0:
            renewal["stars_price"] = int(stars_quote["price"])
        plan["hwid_renewal"] = renewal
