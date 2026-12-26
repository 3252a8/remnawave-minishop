from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from types import SimpleNamespace
from typing import Any

from aiohttp import web
from sqlalchemy.ext.asyncio import AsyncSession

from config.subscription_periods import (
    days_to_legacy_months,
    payment_uses_fixed_days,
    positive_period,
    sale_mode_duration_days,
)
from db.dal import payment_checkout_dal, payment_dal
from db.models import Payment

from ..base import WebAppPaymentContext, normalize_payment_currency_code

Translator = Callable[..., str]


def make_translator(i18n: Any, language: str) -> Translator:
    """Return a ``_(key, **kw)`` callable that falls back to the key when i18n is absent."""

    def _(key: str, **kwargs: Any) -> str:
        if i18n is None:
            return key
        return str(i18n.gettext(language, key, **kwargs))

    return _


def format_decimal_amount(amount: Any, places: int = 2) -> Decimal:
    """Quantize ``amount`` to the given decimal places using half-up rounding."""
    return Decimal(str(amount)).quantize(Decimal(10) ** -places, rounding=ROUND_HALF_UP)


def decimal_amounts_equal(left: Any, right: Any, places: int = 2) -> bool:
    """True when both values round to the same fixed-point representation."""
    return format_decimal_amount(left, places) == format_decimal_amount(right, places)


def payment_amount_matches(
    *,
    expected_amount: Any,
    received_amount: Any,
    places: int | None = 2,
    allow_overpayment: bool = False,
) -> bool:
    """Return whether a provider's settled amount covers its issued invoice.

    The locally stored amount is normalized to the precision used when the
    invoice is created.  A callback must already be expressed at that
    precision: rounding it would make a distinct, signed settlement look like
    the expected amount. ``allow_overpayment`` accepts only an amount at or
    above the invoice; it never makes a lower amount valid.
    """
    if received_amount is None:
        return False
    try:
        expected_decimal = Decimal(str(expected_amount).strip())
        received_decimal = Decimal(str(received_amount).strip())
        if not expected_decimal.is_finite() or not received_decimal.is_finite():
            return False
        if places is None:
            return (
                received_decimal >= expected_decimal
                if allow_overpayment
                else expected_decimal == received_decimal
            )
        quantum = Decimal(10) ** -places
        expected_fixed = expected_decimal.quantize(quantum, rounding=ROUND_HALF_UP)
        received_fixed = received_decimal.quantize(quantum, rounding=ROUND_HALF_UP)
        if received_decimal != received_fixed:
            return False
        return (
            received_fixed >= expected_fixed
            if allow_overpayment
            else expected_fixed == received_fixed
        )
    except (InvalidOperation, TypeError, ValueError):
        return False


def payment_amount_and_currency_match(
    *,
    expected_amount: Any,
    expected_currency: Any,
    received_amount: Any,
    received_currency: Any,
    places: int | None = 2,
    allow_overpayment: bool = False,
) -> bool:
    """Return whether a provider confirmation matches the stored payment exactly.

    Payment providers must not finalize a payment when their successful callback
    omits either monetary field: treating a missing currency as the default
    currency would turn an unverified callback into a paid order.

    ``places=None`` selects an exact finite ``Decimal`` comparison for payment
    rails that use crypto-asset precision rather than a fixed fiat scale.
    ``allow_overpayment`` keeps the currency check strict while accepting an
    amount at or above the invoice.
    """
    if received_amount is None or received_currency is None:
        return False
    received_currency_code = normalize_payment_currency_code(received_currency, default="")
    expected_currency_code = normalize_payment_currency_code(expected_currency, default="")
    if not received_currency_code or received_currency_code != expected_currency_code:
        return False
    return payment_amount_matches(
        expected_amount=expected_amount,
        received_amount=received_amount,
        places=places,
        allow_overpayment=allow_overpayment,
    )


def parse_positive_int_units(value: Any) -> int | None:
    """Return a positive integer only when the input represents whole units exactly."""
    if isinstance(value, bool):
        return None
    try:
        decimal_value = Decimal(str(value).strip())
    except (InvalidOperation, ValueError):
        return None
    if not decimal_value.is_finite() or decimal_value != decimal_value.to_integral_value():
        return None
    integer_value = int(decimal_value)
    return integer_value if integer_value > 0 else None


def format_human_units(value: Any) -> str:
    """Render numeric units the way the UI expects: integers w/o decimals, floats with %g."""
    numeric = float(value)
    return str(int(numeric)) if numeric.is_integer() else f"{numeric:g}"


def build_payment_description(
    translator: Translator,
    *,
    months: Any,
    sale_mode: str,
    human_value: str | None = None,
) -> str:
    """Render the standard user-visible payment description.

    Mirrors the branching every callback handler used to repeat
    (traffic / hwid_devices / subscription).
    """
    base = sale_mode_base(sale_mode)
    if base in {"traffic", "traffic_package", "topup", "premium_topup"}:
        return translator(
            "payment_description_traffic",
            traffic_gb=human_value if human_value is not None else format_human_units(months),
        )
    if base in {"hwid_device", "hwid_devices", "hwid_devices_renewal"}:
        return translator("payment_description_hwid_devices", count=int(float(months)))
    if base == "trial":
        return translator("payment_description_trial")
    days = sale_mode_duration_days(sale_mode)
    if days is not None:
        return translator("payment_description_subscription_days", days=days)
    return translator("payment_description_subscription", months=int(float(months)))


def build_payment_record_payload(
    *,
    user_id: int,
    amount: float,
    currency: str,
    status: str,
    description: str,
    months: Any,
    provider: str,
    sale_mode: str,
    provider_method: str | None = None,
    duration_days: int | None = None,
    subscription_terms_snapshot: str | None = None,
    hwid_quote: dict | None = None,
    is_auto_renew: bool = False,
    renewal_subscription_id: int | None = None,
    renewal_cycle_end: Any = None,
    entitlement_context_snapshot: str | None = None,
    checkout_bundle_snapshot: str | None = None,
    checkout_promo: Any | None = None,
) -> dict:
    """Assemble the payment-record dict that every callback handler used to inline.

    For the ``traffic`` sale modes, ``purchased_gb`` is taken from ``months``
    (callbacks encode the GB amount in the ``months`` slot); webapp creators
    use the ``payment_record_amounts`` helper directly to split the two.
    """
    base = sale_mode_base(sale_mode)
    is_traffic = sale_mode_is_traffic(sale_mode)
    is_hwid = sale_mode_is_hwid_devices(sale_mode)
    hwid_devices = int(float(months)) if is_hwid else None
    if hwid_quote:
        quote_devices = parse_positive_int_units(hwid_quote.get("device_count"))
        if quote_devices is not None:
            hwid_devices = quote_devices
    payload = {
        "user_id": user_id,
        "amount": amount,
        "currency": currency,
        "status": status,
        "description": description,
        "subscription_duration_months": (
            days_to_legacy_months(duration_days)
            if duration_days is not None
            else int(float(months))
            if base == "subscription"
            else None
        ),
        "subscription_duration_days": duration_days if base == "subscription" else None,
        "subscription_terms_snapshot": subscription_terms_snapshot,
        "period_semantics": "fixed_days" if duration_days is not None else None,
        "provider": provider,
        "is_auto_renew": bool(is_auto_renew),
        "renewal_subscription_id": renewal_subscription_id,
        "renewal_cycle_end": renewal_cycle_end,
        "sale_mode": sale_mode,
        "tariff_key": sale_mode_tariff_key(sale_mode),
        "purchased_gb": float(months) if is_traffic else None,
        "purchased_hwid_devices": hwid_devices,
    }
    if hwid_quote and hwid_devices is not None:
        payload.update(
            {
                "hwid_valid_from": hwid_quote.get("valid_from"),
                "hwid_valid_until": hwid_quote.get("valid_until"),
                "hwid_pricing_period_months": hwid_quote.get("pricing_period_months"),
                "hwid_pricing_period_days": hwid_quote.get("pricing_period_days"),
                "hwid_proration_ratio": hwid_quote.get("proration_ratio"),
                "hwid_full_price": hwid_quote.get("full_price"),
                "hwid_traffic_bonus_bytes": hwid_quote.get("traffic_bonus_bytes"),
            }
        )
    if provider_method is not None:
        payload["provider_method"] = provider_method
    if entitlement_context_snapshot is not None:
        payload["entitlement_context_snapshot"] = entitlement_context_snapshot
    if checkout_bundle_snapshot is not None:
        payload["checkout_bundle_snapshot"] = checkout_bundle_snapshot
    if checkout_promo is not None:
        from bot.services.checkout_promos import checkout_promo_payment_fields

        payload.update(checkout_promo_payment_fields(checkout_promo))
    return payload


@dataclass(frozen=True)
class PaymentRecordAmounts:
    months: int
    purchased_gb: float | None
    purchased_hwid_devices: int | None
    tariff_key: str | None
    traffic_sale: bool
    hwid_devices_sale: bool


def sale_mode_base(sale_mode: str) -> str:
    return str(sale_mode or "").split("@", 1)[0].split("|", 1)[0]


def sale_mode_is_traffic(sale_mode: str) -> bool:
    return sale_mode_base(sale_mode) in {"traffic", "traffic_package", "topup", "premium_topup"}


def sale_mode_is_hwid_devices(sale_mode: str) -> bool:
    return sale_mode_base(sale_mode) in {"hwid_device", "hwid_devices", "hwid_devices_renewal"}


def sale_mode_tariff_key(sale_mode: str) -> str | None:
    if "@" not in str(sale_mode or ""):
        return None
    return str(sale_mode).split("@", 1)[1].split("|", 1)[0] or None


def format_number_for_payload(value: Any) -> str:
    value_float = float(value)
    return str(int(value_float)) if value_float.is_integer() else f"{value_float:g}"


def payment_record_amounts(
    *,
    months: Any,
    sale_mode: str,
    traffic_gb: float | None = None,
    hwid_device_count: int | None = None,
) -> PaymentRecordAmounts:
    traffic_sale = sale_mode_is_traffic(sale_mode)
    hwid_devices_sale = sale_mode_is_hwid_devices(sale_mode)
    units = traffic_gb if traffic_sale and traffic_gb is not None else months
    purchased_hwid_devices = int(float(months)) if hwid_devices_sale else None
    if not hwid_devices_sale and hwid_device_count is not None:
        parsed_hwid_devices = parse_positive_int_units(hwid_device_count)
        if parsed_hwid_devices is not None:
            purchased_hwid_devices = parsed_hwid_devices
    return PaymentRecordAmounts(
        months=int(float(units)) if traffic_sale else int(float(months)),
        purchased_gb=float(units) if traffic_sale else None,
        purchased_hwid_devices=purchased_hwid_devices,
        tariff_key=sale_mode_tariff_key(sale_mode),
        traffic_sale=traffic_sale,
        hwid_devices_sale=hwid_devices_sale,
    )


def payment_units_for_activation(payment: Any, sale_mode: str) -> Any:
    """Resolve purchased units from a payment record for webhook activation."""
    base = sale_mode_base(sale_mode)
    if sale_mode_is_traffic(base):
        return (
            getattr(payment, "purchased_gb", None)
            or getattr(payment, "subscription_duration_months", None)
            or 1
        )
    if sale_mode_is_hwid_devices(base):
        return (
            getattr(payment, "purchased_hwid_devices", None)
            or getattr(payment, "subscription_duration_months", None)
            or 1
        )
    if payment_uses_fixed_days(payment):
        return days_to_legacy_months(getattr(payment, "subscription_duration_days", None)) or 0
    return getattr(payment, "subscription_duration_months", None) or 1


def json_error(status: int, code: str, message: str) -> web.Response:
    return web.json_response({"ok": False, "error": code, "message": message}, status=status)


def payment_unavailable() -> web.Response:
    return json_error(400, "payment_unavailable", "Payment method unavailable")


def payment_failed(
    message: str = "Failed to create payment", *, provider_unavailable: bool = False
) -> web.Response:
    code = "payment_provider_unavailable" if provider_unavailable else "payment_failed"
    return json_error(502, code, message)


def payment_provider_unavailable(
    provider_response: Any,
    *,
    api_success: bool,
    payment_url: str | None,
    provider_payment_id: str | None,
) -> bool:
    """Offer another gateway only after a rejection without a created checkout.

    A transport exception, a malformed success or a persistence failure leaves
    the provider's state uncertain and must retain the ordinary error flow.
    """
    if api_success or payment_url or provider_payment_id:
        return False
    status = payment_creation_failure_metadata(provider_response, api_success=False)[
        "failure_http_status"
    ]
    return status in {401, 403, 429} or (status is not None and 500 <= status <= 599)


def payment_link_response(
    *,
    payment_url: str,
    payment_id: int | None,
    action: str = "open_link",
) -> web.Response:
    return web.json_response(
        {
            "ok": True,
            "action": action,
            "payment_url": payment_url,
            "payment_id": payment_id,
        }
    )


def _provider_failure_code(value: Any) -> str | None:
    if isinstance(value, Mapping):
        for key in ("code", "error_code", "message", "error"):
            resolved = _provider_failure_code(value.get(key))
            if resolved:
                return resolved
        return None
    if isinstance(value, (list, tuple)):
        for item in value:
            resolved = _provider_failure_code(item)
            if resolved:
                return resolved
        return None
    if value is None or isinstance(value, bool):
        return None
    text = " ".join(str(value).split()).strip()
    return text[:128] or None


def payment_creation_failure_metadata(
    provider_response: Any,
    *,
    api_success: bool,
) -> dict[str, Any]:
    """Extract safe, bounded diagnostics from a failed provider creation response."""

    http_status: int | None = None
    provider_code: str | None = None
    if isinstance(provider_response, Mapping):
        try:
            parsed_status = int(str(provider_response.get("status") or ""))
        except (TypeError, ValueError):
            parsed_status = 0
        if 100 <= parsed_status <= 599:
            http_status = parsed_status
        for key in ("message", "error", "code", "error_code", "errors"):
            provider_code = _provider_failure_code(provider_response.get(key))
            if provider_code:
                break
    return {
        "failure_kind": (
            "provider_response_invalid" if api_success else "provider_request_rejected"
        ),
        "failure_http_status": http_status,
        "failure_provider_code": provider_code,
    }


def detached_payment_snapshot(payment: Any) -> SimpleNamespace:
    """Copy scalar payment columns so external calls do not keep a DB transaction open."""
    return SimpleNamespace(
        **{column.name: getattr(payment, column.name, None) for column in Payment.__table__.columns}
    )


async def create_base_payment_record(
    session: AsyncSession,
    *,
    user_id: int,
    amount: float,
    currency: str,
    status: str,
    description: str,
    months: int,
    provider: str,
    provider_method: str | None = None,
    sale_mode: str | None = None,
    tariff_key: str | None = None,
    purchased_gb: float | None = None,
    purchased_hwid_devices: int | None = None,
    hwid_valid_from: Any | None = None,
    hwid_valid_until: Any | None = None,
    hwid_pricing_period_months: int | None = None,
    hwid_pricing_period_days: int | None = None,
    hwid_proration_ratio: float | None = None,
    hwid_full_price: float | None = None,
    hwid_traffic_bonus_bytes: int | None = None,
    promo_code_id: int | None = None,
    promo_effect_summary: str | None = None,
    promo_bonus_days: int | None = None,
    promo_regular_traffic_gb: float | None = None,
    promo_premium_traffic_gb: float | None = None,
    promo_discount_percent: float | None = None,
    promo_duration_multiplier: float | None = None,
    promo_traffic_multiplier: float | None = None,
    promo_applies_to: str | None = None,
    promo_min_subscription_months: int | None = None,
    promo_new_customers_only: bool = False,
    promo_max_uses_per_user: int | None = 1,
    promo_min_subscription_days: int | None = None,
    promo_subscription_tariff_key: str | None = None,
    promo_exact_subscription_days: int | None = None,
    promo_min_traffic_gb: float | None = None,
    checkout_base_amount: float | None = None,
    checkout_discount_amount: float | None = None,
    checkout_charged_months: int | None = None,
    checkout_charged_days: int | None = None,
    checkout_charged_gb: float | None = None,
    checkout_quoted_at: Any | None = None,
    checkout_total_amount: float | None = None,
    user_balance_user_id: int | None = None,
    user_balance_amount_minor: int | None = None,
    user_balance_currency_scale: int | None = None,
    partner_balance_partner_id: int | None = None,
    partner_balance_amount_minor: int | None = None,
    partner_balance_currency_scale: int | None = None,
    funding_source: str = "external",
    balance_auto_renew: bool = False,
    duration_days: int | None = None,
    subscription_terms_snapshot: str | None = None,
    tariff_change_quote_snapshot: str | None = None,
    entitlement_context_snapshot: str | None = None,
    checkout_bundle_snapshot: str | None = None,
    checkout_bundle_hash: str | None = None,
) -> Payment:
    payment = await payment_dal.create_payment_record(
        session,
        {
            "user_id": user_id,
            "amount": amount,
            "currency": currency,
            "status": status,
            "description": description,
            "subscription_terms_snapshot": subscription_terms_snapshot,
            "subscription_duration_months": days_to_legacy_months(duration_days)
            if duration_days is not None
            else months,
            "subscription_duration_days": positive_period(duration_days)
            if duration_days is not None
            else None,
            "period_semantics": "fixed_days" if duration_days is not None else None,
            "provider": provider,
            **({"provider_method": provider_method} if provider_method is not None else {}),
            "funding_source": funding_source,
            "balance_auto_renew": balance_auto_renew,
            "sale_mode": sale_mode,
            "tariff_key": tariff_key,
            "purchased_gb": purchased_gb,
            "purchased_hwid_devices": purchased_hwid_devices,
            "hwid_valid_from": hwid_valid_from,
            "hwid_valid_until": hwid_valid_until,
            "hwid_pricing_period_months": hwid_pricing_period_months,
            "hwid_pricing_period_days": hwid_pricing_period_days,
            "hwid_proration_ratio": hwid_proration_ratio,
            "hwid_full_price": hwid_full_price,
            "hwid_traffic_bonus_bytes": hwid_traffic_bonus_bytes,
            "promo_code_id": promo_code_id,
            "promo_effect_summary": promo_effect_summary,
            "promo_bonus_days": promo_bonus_days,
            "promo_regular_traffic_gb": promo_regular_traffic_gb,
            "promo_premium_traffic_gb": promo_premium_traffic_gb,
            "promo_discount_percent": promo_discount_percent,
            "promo_duration_multiplier": promo_duration_multiplier,
            "promo_traffic_multiplier": promo_traffic_multiplier,
            "promo_applies_to": promo_applies_to,
            "promo_min_subscription_months": promo_min_subscription_months,
            "promo_new_customers_only": bool(promo_new_customers_only),
            "promo_max_uses_per_user": promo_max_uses_per_user,
            "promo_min_subscription_days": promo_min_subscription_days,
            "promo_subscription_tariff_key": promo_subscription_tariff_key,
            "promo_exact_subscription_days": promo_exact_subscription_days,
            "promo_min_traffic_gb": promo_min_traffic_gb,
            "checkout_base_amount": checkout_base_amount,
            "checkout_discount_amount": checkout_discount_amount,
            "checkout_charged_months": checkout_charged_months,
            "checkout_charged_days": checkout_charged_days,
            "checkout_charged_gb": checkout_charged_gb,
            "checkout_quoted_at": checkout_quoted_at,
            "checkout_total_amount": checkout_total_amount,
            "user_balance_amount_minor": user_balance_amount_minor,
            "user_balance_currency_scale": user_balance_currency_scale,
            "partner_balance_amount_minor": partner_balance_amount_minor,
            "partner_balance_currency_scale": partner_balance_currency_scale,
            "tariff_change_quote_snapshot": tariff_change_quote_snapshot,
            "entitlement_context_snapshot": entitlement_context_snapshot,
            "checkout_bundle_snapshot": checkout_bundle_snapshot,
            "checkout_bundle_hash": checkout_bundle_hash,
        },
    )
    if user_balance_amount_minor:
        if (
            user_balance_user_id is None
            or user_balance_currency_scale is None
            or checkout_total_amount is None
        ):
            raise ValueError("Incomplete user balance allocation")
        from bot.services.partner_common import amount_to_minor
        from bot.services.user_balance_service import (
            UserBalanceAllocation,
            UserBalanceService,
        )

        allocation = UserBalanceAllocation(
            user_id=user_balance_user_id,
            currency=currency.upper(),
            currency_scale=user_balance_currency_scale,
            checkout_total_minor=amount_to_minor(
                checkout_total_amount,
                scale=user_balance_currency_scale,
            ),
            applied_minor=user_balance_amount_minor,
        )
        await UserBalanceService.reserve(
            session,
            payment_id=int(payment.payment_id),
            allocation=allocation,
        )
    if partner_balance_amount_minor:
        if (
            partner_balance_partner_id is None
            or partner_balance_currency_scale is None
            or checkout_total_amount is None
        ):
            raise ValueError("Incomplete partner balance allocation")
        from bot.services.partner_checkout_balance import (
            PartnerCheckoutBalanceAllocation,
            PartnerCheckoutBalanceService,
        )
        from bot.services.partner_common import amount_to_minor

        allocation = PartnerCheckoutBalanceAllocation(
            partner_id=partner_balance_partner_id,
            currency=currency.upper(),
            currency_scale=partner_balance_currency_scale,
            checkout_total_minor=amount_to_minor(
                checkout_total_amount,
                scale=partner_balance_currency_scale,
            ),
            applied_minor=partner_balance_amount_minor,
        )
        await PartnerCheckoutBalanceService.reserve(
            session,
            payment_id=int(payment.payment_id),
            allocation=allocation,
        )
    await session.commit()
    return payment


async def create_webapp_payment_record(
    ctx: WebAppPaymentContext,
    *,
    amount: float,
    currency: str,
    status: str,
    provider: str,
    provider_method: str | None = None,
    funding_source: str = "external",
    balance_auto_renew: bool = False,
) -> Payment:
    amounts = payment_record_amounts(
        months=ctx.months,
        sale_mode=ctx.sale_mode,
        traffic_gb=ctx.traffic_gb,
        hwid_device_count=ctx.hwid_device_count,
    )
    return await create_base_payment_record(
        ctx.session,
        user_id=ctx.user_id,
        amount=amount,
        currency=currency,
        status=status,
        description=ctx.description,
        months=amounts.months,
        duration_days=ctx.duration_days,
        subscription_terms_snapshot=ctx.subscription_terms_snapshot,
        provider=provider,
        provider_method=provider_method,
        sale_mode=ctx.sale_mode,
        tariff_key=amounts.tariff_key,
        purchased_gb=amounts.purchased_gb,
        purchased_hwid_devices=amounts.purchased_hwid_devices,
        hwid_valid_from=ctx.hwid_valid_from,
        hwid_valid_until=ctx.hwid_valid_until,
        hwid_pricing_period_months=ctx.hwid_pricing_period_months,
        hwid_pricing_period_days=ctx.hwid_pricing_period_days,
        hwid_proration_ratio=ctx.hwid_proration_ratio,
        hwid_full_price=ctx.hwid_full_price,
        hwid_traffic_bonus_bytes=ctx.hwid_traffic_bonus_bytes,
        promo_code_id=ctx.promo_code_id,
        promo_effect_summary=ctx.promo_effect_summary,
        promo_bonus_days=ctx.promo_bonus_days,
        promo_regular_traffic_gb=ctx.promo_regular_traffic_gb,
        promo_premium_traffic_gb=ctx.promo_premium_traffic_gb,
        promo_discount_percent=ctx.promo_discount_percent,
        promo_duration_multiplier=ctx.promo_duration_multiplier,
        promo_traffic_multiplier=ctx.promo_traffic_multiplier,
        promo_applies_to=ctx.promo_applies_to,
        promo_min_subscription_months=ctx.promo_min_subscription_months,
        promo_new_customers_only=ctx.promo_new_customers_only,
        promo_max_uses_per_user=ctx.promo_max_uses_per_user,
        promo_min_subscription_days=ctx.promo_min_subscription_days,
        promo_subscription_tariff_key=ctx.promo_subscription_tariff_key,
        promo_exact_subscription_days=ctx.promo_exact_subscription_days,
        promo_min_traffic_gb=ctx.promo_min_traffic_gb,
        checkout_base_amount=ctx.checkout_base_amount,
        checkout_discount_amount=ctx.checkout_discount_amount,
        checkout_charged_months=ctx.checkout_charged_months,
        checkout_charged_days=ctx.checkout_charged_days,
        checkout_charged_gb=ctx.checkout_charged_gb,
        checkout_quoted_at=ctx.checkout_quoted_at,
        checkout_total_amount=ctx.checkout_total_amount,
        user_balance_user_id=ctx.user_balance_user_id,
        user_balance_amount_minor=ctx.user_balance_amount_minor,
        user_balance_currency_scale=ctx.user_balance_currency_scale,
        partner_balance_partner_id=ctx.partner_balance_partner_id,
        partner_balance_amount_minor=ctx.partner_balance_amount_minor,
        partner_balance_currency_scale=ctx.partner_balance_currency_scale,
        funding_source=funding_source,
        balance_auto_renew=balance_auto_renew,
        tariff_change_quote_snapshot=ctx.tariff_change_quote_snapshot,
        entitlement_context_snapshot=ctx.entitlement_context_snapshot,
        checkout_bundle_snapshot=ctx.checkout_bundle_snapshot,
        checkout_bundle_hash=ctx.checkout_bundle_hash,
    )


async def reusable_webapp_payment_response(
    ctx: WebAppPaymentContext,
    provider_spec: Any,
    *,
    since_minutes: int | None = None,
    match_reservations: bool = False,
    requested_promo_code: str | None = None,
    preserve_promo_code_case: bool = False,
    requested_partner_balance: bool = False,
) -> web.Response | None:
    resolver = getattr(provider_spec, "reuse_webapp_payment", None)
    if resolver is None:
        return None

    amounts = payment_record_amounts(
        months=ctx.months,
        sale_mode=ctx.sale_mode,
        traffic_gb=ctx.traffic_gb,
        hwid_device_count=ctx.hwid_device_count,
    )
    payment = None
    if not match_reservations:
        payment = await payment_dal.find_recent_pending_provider_payment(
            ctx.session,
            user_id=ctx.user_id,
            provider=provider_spec.provider_key,
            pending_status=provider_spec.pending_status,
            amount=ctx.price,
            currency=ctx.currency,
            sale_mode=ctx.sale_mode,
            months=amounts.months,
            purchased_gb=amounts.purchased_gb,
            purchased_hwid_devices=amounts.purchased_hwid_devices,
            hwid_traffic_bonus_bytes=ctx.hwid_traffic_bonus_bytes,
            tariff_key=amounts.tariff_key,
            promo_code_id=ctx.promo_code_id,
            promo_effect_summary=ctx.promo_effect_summary,
            requested_partner_balance=int(ctx.partner_balance_amount_minor or 0) > 0,
            tariff_change_quote_snapshot=ctx.tariff_change_quote_snapshot,
            entitlement_context_snapshot=ctx.entitlement_context_snapshot,
            checkout_bundle_hash=ctx.checkout_bundle_hash,
            since_minutes=since_minutes,
        )
    has_reservations = bool(
        match_reservations
        or ctx.promo_code_id is not None
        or int(ctx.partner_balance_amount_minor or 0) > 0
    )
    if payment is None and has_reservations:
        relaxed_payment = (
            await payment_checkout_dal.find_recent_pending_provider_payment_for_checkout(
                ctx.session,
                user_id=ctx.user_id,
                provider=provider_spec.provider_key,
                pending_status=provider_spec.pending_status,
                currency=ctx.currency,
                sale_mode=ctx.sale_mode,
                months=amounts.months,
                purchased_gb=amounts.purchased_gb,
                purchased_hwid_devices=amounts.purchased_hwid_devices,
                hwid_traffic_bonus_bytes=ctx.hwid_traffic_bonus_bytes,
                tariff_key=amounts.tariff_key,
                tariff_change_quote_snapshot=ctx.tariff_change_quote_snapshot,
                entitlement_context_snapshot=ctx.entitlement_context_snapshot,
                checkout_bundle_hash=ctx.checkout_bundle_hash,
                since_minutes=since_minutes,
                match_reservations=True,
                requested_promo_code=requested_promo_code,
                requested_promo_code_id=ctx.promo_code_id,
                preserve_promo_code_case=preserve_promo_code_case,
                requested_partner_balance=(
                    requested_partner_balance
                    if match_reservations
                    else int(ctx.partner_balance_amount_minor or 0) > 0
                ),
            )
        )
        if relaxed_payment is not None:
            payment = relaxed_payment
    if payment is None:
        return None

    payment_snapshot = detached_payment_snapshot(payment)
    await ctx.session.rollback()
    payment_url = await resolver(ctx, payment_snapshot)
    if not payment_url:
        return None
    return payment_link_response(payment_url=payment_url, payment_id=payment_snapshot.payment_id)


async def mark_payment_failed_creation(
    session: AsyncSession,
    payment_id: int,
    *,
    failure_kind: str | None = None,
    failure_http_status: int | None = None,
    failure_provider_code: str | None = None,
    suppress_failure_notification: bool = False,
) -> None:
    await payment_dal.update_payment_status_by_db_id(
        session,
        payment_id,
        "failed_creation",
        failure_kind=failure_kind,
        failure_http_status=failure_http_status,
        failure_provider_code=failure_provider_code,
        suppress_failure_notification=suppress_failure_notification,
    )
    await session.commit()
