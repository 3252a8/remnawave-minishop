"""Helpers for payment-related domain event payloads.

The event bus intentionally carries plain dictionaries so plugins can subscribe
without importing ORM models. This module is the typed edge around those dicts:
publishers use it to build stable payloads, subscribers use it to resolve a
payment snapshot, and plugins may register extra purchase resolvers.
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any, cast

from sqlalchemy import inspect
from sqlalchemy.orm import InstanceState

from bot.infra.event_payloads import PaymentSucceededPayload
from db.payment_identity import payment_transaction_id

logger = logging.getLogger(__name__)

TRAFFIC_SALE_BASES = {"traffic", "traffic_package", "topup", "premium_topup"}
HWID_DEVICE_SALE_BASES = {"hwid_device", "hwid_devices", "hwid_devices_renewal"}


@dataclass(frozen=True)
class PaymentPurchase:
    """One purchased unit attached to a successful payment event."""

    kind: str
    amount: float
    unit: str
    scope: str | None = None
    label_key: str | None = None
    label_kwargs: Mapping[str, Any] = field(default_factory=dict)
    sort_order: int = 100


@dataclass(frozen=True)
class PaymentPurchaseContext:
    """Inputs available to purchase resolvers."""

    payload: Mapping[str, Any]
    payment: Any
    sale_mode: str
    sale_mode_base: str
    tariff_key: str | None


@dataclass(frozen=True)
class PaymentSuccessSnapshot:
    """Normalized view of a ``PAYMENT_SUCCEEDED`` payload."""

    user_id: int | None
    payment_db_id: int | None
    amount: float
    currency: str
    provider: str
    notification_provider: str
    sale_mode: str
    sale_mode_base: str
    tariff_key: str | None
    months: int
    traffic_gb: float | None
    traffic_is_premium: bool
    purchased_hwid_devices: int | None
    promo_code_id: int | None
    promo_code: str | None
    base_amount: float | None
    discount_amount: float | None
    purchases: tuple[PaymentPurchase, ...]
    duration_days: int | None = None
    transaction_id: str | None = None


PaymentPurchaseResolver = Callable[[PaymentPurchaseContext], Iterable[PaymentPurchase]]

_extra_purchase_resolvers: list[PaymentPurchaseResolver] = []


def sale_mode_base(sale_mode: Any) -> str:
    return str(sale_mode or "").split("@", 1)[0].split("|", 1)[0]


def sale_mode_tariff_key(sale_mode: Any) -> str | None:
    if "@" not in str(sale_mode or ""):
        return None
    return str(sale_mode).split("@", 1)[1].split("|", 1)[0] or None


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


def _first_optional_float(*values: Any) -> float | None:
    for value in values:
        parsed = _optional_float(value)
        if parsed is not None:
            return parsed
    return None


def _optional_positive_int(value: Any) -> int | None:
    number = _optional_float(value)
    if number is None or not number.is_integer():
        return None
    parsed = int(number)
    return parsed if parsed > 0 else None


def _optional_int(value: Any) -> int | None:
    number = _optional_float(value)
    if number is None:
        return None
    return int(number)


def _getattr_or_none(source: Any, name: str) -> Any:
    """Read loaded ORM values without triggering implicit database IO."""

    state = inspect(source, raiseerr=False)
    if isinstance(state, InstanceState):
        return state.dict.get(name)
    return getattr(source, name, None) if source is not None else None


def _payment_promo_code(payload: Mapping[str, Any], payment: Any) -> str | None:
    payload_code = str(payload.get("promo_code") or "").strip()
    if payload_code:
        return payload_code
    promo = _getattr_or_none(payment, "promo_code_used")
    code = str(
        _getattr_or_none(promo, "archived_code") or _getattr_or_none(promo, "code") or ""
    ).strip()
    return code or None


def _resolve_traffic_purchase(ctx: PaymentPurchaseContext) -> Iterable[PaymentPurchase]:
    amount = _optional_float(ctx.payload.get("traffic_gb"))
    payload_has_traffic = amount is not None
    if amount is None:
        amount = _optional_float(_getattr_or_none(ctx.payment, "purchased_gb"))
    if amount is None:
        return ()
    if not payload_has_traffic and ctx.sale_mode_base not in TRAFFIC_SALE_BASES:
        return ()
    scope = "premium" if ctx.sale_mode_base == "premium_topup" else "regular"
    return (
        PaymentPurchase(
            kind="traffic",
            amount=amount,
            unit="gb",
            scope=scope,
            sort_order=20,
        ),
    )


def _resolve_hwid_purchase(ctx: PaymentPurchaseContext) -> Iterable[PaymentPurchase]:
    amount = _optional_positive_int(ctx.payload.get("purchased_hwid_devices"))
    if amount is None:
        amount = _optional_positive_int(ctx.payload.get("hwid_devices"))
    if amount is None:
        amount = _optional_positive_int(_getattr_or_none(ctx.payment, "purchased_hwid_devices"))
    if amount is None:
        return ()
    return (
        PaymentPurchase(
            kind="hwid_devices",
            amount=float(amount),
            unit="device",
            sort_order=40,
        ),
    )


_CORE_PURCHASE_RESOLVERS: tuple[PaymentPurchaseResolver, ...] = (
    _resolve_traffic_purchase,
    _resolve_hwid_purchase,
)


def register_payment_purchase_resolver(resolver: PaymentPurchaseResolver) -> None:
    """Register a plugin purchase resolver for future payment event snapshots."""

    if not callable(resolver):
        raise TypeError("resolver must be callable")
    if resolver not in _extra_purchase_resolvers:
        _extra_purchase_resolvers.append(resolver)


def reset_payment_purchase_resolvers() -> None:
    """Remove plugin purchase resolvers while preserving core resolvers."""

    _extra_purchase_resolvers.clear()


def iter_payment_purchase_resolvers() -> tuple[PaymentPurchaseResolver, ...]:
    return (*_CORE_PURCHASE_RESOLVERS, *_extra_purchase_resolvers)


def resolve_payment_purchases(
    payload: Mapping[str, Any],
    payment: Any = None,
) -> tuple[PaymentPurchase, ...]:
    sale_mode = str(payload.get("sale_mode") or _getattr_or_none(payment, "sale_mode") or "")
    base = sale_mode_base(sale_mode)
    tariff_key = (
        payload.get("tariff_key")
        or _getattr_or_none(payment, "tariff_key")
        or sale_mode_tariff_key(sale_mode)
    )
    ctx = PaymentPurchaseContext(
        payload=payload,
        payment=payment,
        sale_mode=sale_mode,
        sale_mode_base=base,
        tariff_key=str(tariff_key) if tariff_key else None,
    )
    purchases: list[PaymentPurchase] = []
    for resolver in iter_payment_purchase_resolvers():
        try:
            purchases.extend(resolver(ctx) or ())
        except Exception:
            logger.exception(
                "Payment purchase resolver %r failed; skipping it",
                getattr(resolver, "__qualname__", resolver),
            )
    return tuple(sorted(purchases, key=lambda item: (item.sort_order, item.kind, item.unit)))


def payment_purchases_from_legacy_fields(
    *,
    traffic_gb: float | None = None,
    traffic_is_premium: bool = False,
    purchased_hwid_devices: int | None = None,
) -> tuple[PaymentPurchase, ...]:
    sale_mode = "premium_topup" if traffic_is_premium else "topup"
    payload = {
        "sale_mode": sale_mode,
        "traffic_gb": traffic_gb,
        "purchased_hwid_devices": purchased_hwid_devices,
    }
    return resolve_payment_purchases(payload)


def resolve_payment_success_snapshot(
    payload: Mapping[str, Any],
    payment: Any = None,
    *,
    default_currency: str = "RUB",
) -> PaymentSuccessSnapshot:
    sale_mode = str(payload.get("sale_mode") or _getattr_or_none(payment, "sale_mode") or "")
    base = sale_mode_base(sale_mode)
    tariff_key = (
        payload.get("tariff_key")
        or _getattr_or_none(payment, "tariff_key")
        or sale_mode_tariff_key(sale_mode)
    )
    purchases = resolve_payment_purchases(
        {**dict(payload), "sale_mode": sale_mode, "tariff_key": tariff_key},
        payment,
    )
    traffic_purchase = next((item for item in purchases if item.kind == "traffic"), None)
    hwid_purchase = next((item for item in purchases if item.kind == "hwid_devices"), None)
    months = 0
    if base == "subscription":
        months = int(
            _optional_int(payload.get("months"))
            or _optional_int(_getattr_or_none(payment, "subscription_duration_months"))
            or 0
        )
    amount = _optional_float(payload.get("amount"))
    if amount is None:
        amount = _optional_float(_getattr_or_none(payment, "amount")) or 0.0
    currency = str(
        payload.get("currency") or _getattr_or_none(payment, "currency") or default_currency
    )
    provider = str(payload.get("provider") or _getattr_or_none(payment, "provider") or "")
    notification_provider = str(payload.get("notification_provider") or provider)
    return PaymentSuccessSnapshot(
        user_id=_optional_int(payload.get("user_id")),
        payment_db_id=_optional_int(payload.get("payment_db_id")),
        transaction_id=(
            str(payload.get("transaction_id") or "").strip()
            or payment_transaction_id(payment)
            or None
        ),
        amount=float(amount),
        currency=currency,
        provider=provider,
        notification_provider=notification_provider,
        sale_mode=sale_mode,
        sale_mode_base=base,
        tariff_key=str(tariff_key) if tariff_key else None,
        months=months,
        duration_days=_optional_positive_int(
            payload.get("duration_days") or _getattr_or_none(payment, "subscription_duration_days")
        ),
        traffic_gb=traffic_purchase.amount if traffic_purchase else None,
        traffic_is_premium=bool(
            base == "premium_topup"
            or (traffic_purchase is not None and traffic_purchase.scope == "premium")
        ),
        purchased_hwid_devices=int(hwid_purchase.amount) if hwid_purchase else None,
        promo_code_id=_optional_int(
            payload.get("promo_code_id") or _getattr_or_none(payment, "promo_code_id")
        ),
        promo_code=_payment_promo_code(payload, payment),
        base_amount=_first_optional_float(
            payload.get("base_amount"),
            _getattr_or_none(payment, "checkout_base_amount"),
        ),
        discount_amount=_first_optional_float(
            payload.get("discount_amount"),
            _getattr_or_none(payment, "checkout_discount_amount"),
        ),
        purchases=purchases,
    )


def build_payment_succeeded_payload(
    *,
    user_id: int,
    payment_db_id: int,
    provider: str,
    notification_provider: str,
    amount: float,
    currency: str,
    sale_mode: str,
    tariff_key: str | None,
    months: int | None,
    traffic_gb: float | None,
    end_date: str | None,
    is_auto_renew: bool,
    renewal_subscription_id: int | None = None,
    payment: Any = None,
    activation: Mapping[str, Any] | None = None,
    purchased_hwid_devices: int | None = None,
    promo_code_id: int | None = None,
    base_amount: float | None = None,
    discount_amount: float | None = None,
) -> dict[str, Any]:
    activation = activation or {}
    payload: dict[str, Any] = {
        "user_id": user_id,
        "payment_db_id": payment_db_id,
        "transaction_id": payment_transaction_id(payment),
        "provider": provider,
        "notification_provider": notification_provider,
        "amount": amount,
        "currency": currency,
        "sale_mode": sale_mode,
        "tariff_key": tariff_key,
        "months": months or None,
        "duration_days": _getattr_or_none(payment, "subscription_duration_days")
        or activation.get("duration_days"),
        "traffic_gb": traffic_gb,
        "purchased_hwid_devices": (
            purchased_hwid_devices
            or activation.get("purchased_hwid_devices")
            or activation.get("hwid_devices_renewed_count")
        ),
        "promo_code_id": promo_code_id or _getattr_or_none(payment, "promo_code_id"),
        "base_amount": base_amount,
        "discount_amount": discount_amount,
        "end_date": end_date,
        "is_auto_renew": is_auto_renew,
        "renewal_subscription_id": renewal_subscription_id,
    }
    snapshot = resolve_payment_success_snapshot(payload, payment)
    payload["traffic_gb"] = snapshot.traffic_gb
    payload["purchased_hwid_devices"] = snapshot.purchased_hwid_devices
    payload["promo_code_id"] = snapshot.promo_code_id
    payload["base_amount"] = snapshot.base_amount
    payload["discount_amount"] = snapshot.discount_amount
    return cast(dict[str, Any], PaymentSucceededPayload(**payload).to_payload())
