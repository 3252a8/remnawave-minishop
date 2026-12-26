from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal
from math import isclose, isfinite
from typing import Any

from config.subscription_periods import legacy_months_to_days

from .partner_common import currency_scale, minor_to_decimal_string

PROMO_APPLIES_TO_ALL = "all"
PROMO_APPLIES_TO_SUBSCRIPTION = "subscription"
PROMO_APPLIES_TO_TRAFFIC = "traffic"
PROMO_APPLIES_TO_TRAFFIC_TOPUP = "traffic_topup"
PROMO_APPLIES_TO_HWID = "hwid"

ALLOWED_PROMO_SCOPES = frozenset(
    {
        PROMO_APPLIES_TO_ALL,
        PROMO_APPLIES_TO_SUBSCRIPTION,
        PROMO_APPLIES_TO_TRAFFIC,
        PROMO_APPLIES_TO_TRAFFIC_TOPUP,
        PROMO_APPLIES_TO_HWID,
    }
)

PROMO_TRAFFIC_GRANT_MIN_GB = 0.001
PROMO_TRAFFIC_GRANT_MAX_GB = 1_000_000.0
PROMO_BALANCE_MAX_MINOR = 10**15


class PromoEffectsValidationError(ValueError):
    """Raised when a bonus-code effect set is not internally consistent."""


def _optional_float(value: Any) -> float | None:
    if value is None:
        return None
    if isinstance(value, Decimal):
        return float(value)
    try:
        text = str(value).strip()
        if not text:
            return None
        return float(text)
    except (TypeError, ValueError):
        return None


def _optional_int(value: Any) -> int | None:
    number = _optional_float(value)
    if number is None:
        return None
    return int(number)


def sale_mode_bonus_scope(sale_mode_base: str) -> str:
    base = str(sale_mode_base or "subscription").split("@", 1)[0].split("|", 1)[0]
    if base == "subscription":
        return PROMO_APPLIES_TO_SUBSCRIPTION
    if base in {"traffic", "traffic_package"}:
        return PROMO_APPLIES_TO_TRAFFIC
    if base in {"topup", "premium_topup"}:
        return PROMO_APPLIES_TO_TRAFFIC_TOPUP
    if base in {"hwid_device", "hwid_devices", "hwid_devices_renewal"}:
        return PROMO_APPLIES_TO_HWID
    return base


@dataclass(frozen=True)
class PromoEffects:
    bonus_days: int = 0
    regular_traffic_gb: float = 0.0
    premium_traffic_gb: float = 0.0
    discount_percent: float | None = None
    duration_multiplier: float = 1.0
    traffic_multiplier: float = 1.0
    bonus_requires_payment: bool = False
    new_customers_only: bool = False
    applies_to: str = PROMO_APPLIES_TO_ALL
    min_subscription_months: int | None = None
    min_subscription_days: int | None = None
    target_tariff_key: str | None = None
    subscription_tariff_key: str | None = None
    exact_subscription_days: int | None = None
    min_traffic_gb: float | None = None
    balance_amount_minor: int = 0
    balance_currency: str | None = None

    @classmethod
    def from_model(cls, promo: Any) -> PromoEffects:
        discount = _optional_float(getattr(promo, "discount_percent", None))
        duration_multiplier = _optional_float(getattr(promo, "duration_multiplier", None))
        traffic_multiplier = _optional_float(getattr(promo, "traffic_multiplier", None))
        applies_to = str(getattr(promo, "applies_to", None) or PROMO_APPLIES_TO_ALL).strip()
        min_subscription_months = _optional_int(getattr(promo, "min_subscription_months", None))
        min_traffic_gb = _optional_float(getattr(promo, "min_traffic_gb", None))
        regular_traffic_gb = _optional_float(getattr(promo, "regular_traffic_gb", None))
        premium_traffic_gb = _optional_float(getattr(promo, "premium_traffic_gb", None))
        return cls(
            bonus_days=max(0, int(getattr(promo, "bonus_days", 0) or 0)),
            regular_traffic_gb=regular_traffic_gb if regular_traffic_gb is not None else 0.0,
            premium_traffic_gb=premium_traffic_gb if premium_traffic_gb is not None else 0.0,
            balance_amount_minor=int(getattr(promo, "balance_amount_minor", 0) or 0),
            balance_currency=getattr(promo, "balance_currency", None),
            discount_percent=discount if discount and discount > 0 else None,
            duration_multiplier=duration_multiplier if duration_multiplier else 1.0,
            traffic_multiplier=traffic_multiplier if traffic_multiplier else 1.0,
            bonus_requires_payment=bool(getattr(promo, "bonus_requires_payment", False)),
            new_customers_only=bool(getattr(promo, "new_customers_only", False)),
            applies_to=applies_to if applies_to in ALLOWED_PROMO_SCOPES else PROMO_APPLIES_TO_ALL,
            min_subscription_months=min_subscription_months,
            min_subscription_days=_optional_int(getattr(promo, "min_subscription_days", None)),
            target_tariff_key=getattr(promo, "target_tariff_key", None),
            subscription_tariff_key=getattr(promo, "subscription_tariff_key", None),
            exact_subscription_days=_optional_int(getattr(promo, "exact_subscription_days", None)),
            min_traffic_gb=min_traffic_gb,
        )

    @classmethod
    def from_payload(cls, payload: Mapping[str, Any]) -> PromoEffects:
        model = type("PromoEffectsPayload", (), dict(payload))()
        return cls.from_model(model)

    @classmethod
    def from_payment_snapshot(cls, payment: Any) -> PromoEffects | None:
        summary = getattr(payment, "promo_effect_summary", None)
        has_snapshot = summary is not None or any(
            getattr(payment, attr, None) is not None
            for attr in (
                "promo_bonus_days",
                "promo_regular_traffic_gb",
                "promo_premium_traffic_gb",
                "promo_discount_percent",
                "promo_duration_multiplier",
                "promo_traffic_multiplier",
                "promo_applies_to",
                "promo_min_subscription_months",
                "promo_min_traffic_gb",
            )
        )
        if not has_snapshot:
            return None
        discount = _optional_float(getattr(payment, "promo_discount_percent", None))
        applies_to = str(getattr(payment, "promo_applies_to", None) or PROMO_APPLIES_TO_ALL).strip()
        return cls(
            bonus_days=max(0, int(getattr(payment, "promo_bonus_days", 0) or 0)),
            regular_traffic_gb=(
                _optional_float(getattr(payment, "promo_regular_traffic_gb", None)) or 0.0
            ),
            premium_traffic_gb=(
                _optional_float(getattr(payment, "promo_premium_traffic_gb", None)) or 0.0
            ),
            discount_percent=discount if discount and discount > 0 else None,
            duration_multiplier=_optional_float(getattr(payment, "promo_duration_multiplier", None))
            or 1.0,
            traffic_multiplier=_optional_float(getattr(payment, "promo_traffic_multiplier", None))
            or 1.0,
            bonus_requires_payment=False,
            new_customers_only=bool(getattr(payment, "promo_new_customers_only", False)),
            applies_to=applies_to if applies_to in ALLOWED_PROMO_SCOPES else PROMO_APPLIES_TO_ALL,
            min_subscription_months=_optional_int(
                getattr(payment, "promo_min_subscription_months", None)
            ),
            min_subscription_days=_optional_int(
                getattr(payment, "promo_min_subscription_days", None)
            ),
            subscription_tariff_key=getattr(payment, "promo_subscription_tariff_key", None),
            exact_subscription_days=_optional_int(
                getattr(payment, "promo_exact_subscription_days", None)
            ),
            min_traffic_gb=_optional_float(getattr(payment, "promo_min_traffic_gb", None)),
        )

    @property
    def has_discount(self) -> bool:
        return self.discount_percent is not None and self.discount_percent > 0

    @property
    def has_multiplier(self) -> bool:
        return self.duration_multiplier > 1.0 or self.traffic_multiplier > 1.0

    @property
    def has_threshold(self) -> bool:
        return (
            self.min_subscription_days is not None
            or self.min_subscription_months is not None
            or self.min_traffic_gb is not None
            or self.has_subscription_restrictions
        )

    @property
    def has_traffic_grant(self) -> bool:
        return self.regular_traffic_gb > 0 or self.premium_traffic_gb > 0

    @property
    def has_fixed_grant(self) -> bool:
        return self.bonus_days > 0 or self.has_traffic_grant

    @property
    def has_balance_credit(self) -> bool:
        return self.balance_amount_minor > 0

    @property
    def has_checkout_effect(self) -> bool:
        return self.has_discount or self.has_multiplier

    @property
    def has_effect(self) -> bool:
        return (
            bool(self.target_tariff_key)
            or self.has_fixed_grant
            or self.has_checkout_effect
            or self.has_balance_credit
        )

    @property
    def active_effect_count(self) -> int:
        return sum(
            (
                self.bonus_days > 0,
                self.regular_traffic_gb > 0,
                self.premium_traffic_gb > 0,
                self.has_balance_credit,
                self.has_discount,
                self.duration_multiplier > 1.0,
                self.traffic_multiplier > 1.0,
            )
        )

    @property
    def is_bonus_days_only(self) -> bool:
        return (
            self.bonus_days > 0
            and not self.has_traffic_grant
            and not self.has_balance_credit
            and not self.has_discount
            and not self.has_multiplier
            and self.applies_to in {PROMO_APPLIES_TO_ALL, PROMO_APPLIES_TO_SUBSCRIPTION}
        )

    @property
    def allows_repeat_purchases(self) -> bool:
        return (
            not self.can_apply_standalone
            and (self.has_checkout_effect or self.bonus_requires_payment)
            and (self.discount_percent or 0) < 100
            and not self.new_customers_only
        )

    def validate_user_limit(self, maximum: int | None) -> None:
        if maximum is not None and (type(maximum) is not int or not 1 <= maximum <= 2147483647):
            raise ValueError("invalid_activation_limit")
        if maximum != 1 and self.new_customers_only:
            raise ValueError("new_customers_only_single_use")
        if maximum != 1 and not self.allows_repeat_purchases:
            raise ValueError("repeat_requires_paid_purchase")

    @property
    def can_apply_standalone(self) -> bool:
        if self.target_tariff_key or self.has_balance_credit:
            return True
        return (
            self.has_fixed_grant
            and not self.has_checkout_effect
            and not self.bonus_requires_payment
            and not self.has_threshold
            and self.applies_to in {PROMO_APPLIES_TO_ALL, PROMO_APPLIES_TO_SUBSCRIPTION}
        )

    def applies_to_sale_mode(self, sale_mode_base: str) -> bool:
        if self.target_tariff_key:
            return sale_mode_base == "standalone"
        scope = sale_mode_bonus_scope(sale_mode_base)
        return self.applies_to == PROMO_APPLIES_TO_ALL or self.applies_to == scope

    @property
    def has_subscription_restrictions(self) -> bool:
        return self.subscription_tariff_key is not None or self.exact_subscription_days is not None

    def matches_subscription(
        self, sale_mode_base: str, tariff_key: str | None, duration_days: int | None
    ) -> bool:
        if not self.has_subscription_restrictions:
            return True
        return (
            sale_mode_base == "subscription"
            and (self.subscription_tariff_key is None or self.subscription_tariff_key == tariff_key)
            and (
                self.exact_subscription_days is None
                or self.exact_subscription_days == duration_days
            )
        )

    def meets_threshold(
        self,
        *,
        sale_mode_base: str,
        months: int | None,
        traffic_gb: float | None,
        duration_days: int | None = None,
    ) -> bool:
        scope = sale_mode_bonus_scope(sale_mode_base)
        if scope == PROMO_APPLIES_TO_SUBSCRIPTION and (
            duration_days is not None or self.min_subscription_days is not None
        ):
            threshold = self.min_subscription_days
            if threshold is None and self.min_subscription_months is not None:
                threshold = legacy_months_to_days(self.min_subscription_months)
            actual = duration_days
            if actual is None and months is not None and months > 0:
                actual = legacy_months_to_days(months)
            return threshold is None or (actual is not None and actual >= threshold)
        if scope == PROMO_APPLIES_TO_SUBSCRIPTION and self.min_subscription_months is not None:
            return months is not None and int(months) >= self.min_subscription_months
        if (
            scope
            in {
                PROMO_APPLIES_TO_TRAFFIC,
                PROMO_APPLIES_TO_TRAFFIC_TOPUP,
            }
            and self.min_traffic_gb is not None
        ):
            return traffic_gb is not None and float(traffic_gb) >= self.min_traffic_gb
        return True


def validate_effects(
    effects: PromoEffects,
    *,
    max_duration_multiplier: float = 12.0,
    max_traffic_multiplier: float = 12.0,
) -> None:
    errors: list[str] = []
    if not 0 <= effects.balance_amount_minor <= PROMO_BALANCE_MAX_MINOR:
        errors.append("invalid_promo_balance_amount")
    if effects.has_balance_credit and (
        effects.target_tariff_key
        or effects.has_fixed_grant
        or effects.has_checkout_effect
        or effects.has_threshold
        or effects.bonus_requires_payment
        or effects.applies_to != PROMO_APPLIES_TO_ALL
    ):
        errors.append("promo_balance_exclusive")
    if effects.target_tariff_key and (
        effects.has_fixed_grant
        or effects.has_checkout_effect
        or effects.has_threshold
        or effects.bonus_requires_payment
        or effects.new_customers_only
        or effects.applies_to not in {"all", "subscription"}
    ):
        errors.append("promo_tariff_exclusive")
    if effects.applies_to not in ALLOWED_PROMO_SCOPES:
        errors.append("invalid_applies_to")
    if not effects.has_effect:
        errors.append("empty_effect")
    if effects.bonus_requires_payment and not effects.has_fixed_grant:
        errors.append("bonus_payment_mode_requires_fixed_grant")
    if effects.has_fixed_grant and effects.has_threshold and not effects.bonus_requires_payment:
        errors.append("bonus_threshold_requires_payment_mode")
    if effects.bonus_days < 0:
        errors.append("invalid_bonus_days")
    for field_name, value in (
        ("regular_traffic", effects.regular_traffic_gb),
        ("premium_traffic", effects.premium_traffic_gb),
    ):
        finite = isfinite(value)
        rounded = round(value, 3) if finite else value
        if (
            not finite
            or value < 0
            or value > PROMO_TRAFFIC_GRANT_MAX_GB
            or (value > 0 and value < PROMO_TRAFFIC_GRANT_MIN_GB)
            or not isclose(value, rounded, rel_tol=0, abs_tol=1e-12)
        ):
            errors.append(f"invalid_{field_name}_gb")
    if effects.discount_percent is not None and not (0 < effects.discount_percent <= 100):
        errors.append("invalid_discount_percent")
    if not (1.0 <= effects.duration_multiplier <= max_duration_multiplier):
        errors.append("invalid_duration_multiplier")
    if not (1.0 <= effects.traffic_multiplier <= max_traffic_multiplier):
        errors.append("invalid_traffic_multiplier")
    if effects.min_subscription_months is not None and effects.min_subscription_months <= 0:
        errors.append("invalid_min_subscription_months")
    if (
        effects.min_subscription_days is not None
        and not 0 < effects.min_subscription_days <= 2147483647
    ):
        errors.append("invalid_min_subscription_days")
    if (
        effects.min_subscription_days is not None
        and effects.min_subscription_months is not None
        and legacy_months_to_days(effects.min_subscription_months) != effects.min_subscription_days
    ):
        errors.append("conflicting_subscription_thresholds")
    if effects.has_subscription_restrictions and effects.applies_to not in {
        PROMO_APPLIES_TO_ALL,
        PROMO_APPLIES_TO_SUBSCRIPTION,
    }:
        errors.append("subscription_threshold_scope_mismatch")
    if effects.exact_subscription_days is not None:
        minimum_days = effects.min_subscription_days or (
            legacy_months_to_days(effects.min_subscription_months)
            if effects.min_subscription_months and effects.min_subscription_months > 0
            else 1
        )
        if not minimum_days <= effects.exact_subscription_days <= 2147483647:
            errors.append("invalid_exact_subscription_days")
    if effects.min_traffic_gb is not None and effects.min_traffic_gb <= 0:
        errors.append("invalid_min_traffic_gb")
    if (
        effects.min_subscription_days is not None or effects.min_subscription_months is not None
    ) and effects.applies_to not in {
        PROMO_APPLIES_TO_ALL,
        PROMO_APPLIES_TO_SUBSCRIPTION,
    }:
        errors.append("subscription_threshold_scope_mismatch")
    if effects.min_traffic_gb is not None and effects.applies_to not in {
        PROMO_APPLIES_TO_ALL,
        PROMO_APPLIES_TO_TRAFFIC,
        PROMO_APPLIES_TO_TRAFFIC_TOPUP,
    }:
        errors.append("traffic_threshold_scope_mismatch")
    if effects.bonus_days > 0 and effects.applies_to not in {
        PROMO_APPLIES_TO_ALL,
        PROMO_APPLIES_TO_SUBSCRIPTION,
    }:
        errors.append("bonus_days_scope_mismatch")
    if effects.has_traffic_grant and effects.applies_to not in {
        PROMO_APPLIES_TO_ALL,
        PROMO_APPLIES_TO_SUBSCRIPTION,
    }:
        errors.append("fixed_traffic_scope_mismatch")
    if effects.has_fixed_grant and effects.traffic_multiplier > 1.0:
        errors.append("fixed_grant_traffic_multiplier_mismatch")
    if effects.has_fixed_grant and effects.min_traffic_gb is not None:
        errors.append("fixed_grant_traffic_threshold_mismatch")
    if effects.duration_multiplier > 1.0 and effects.applies_to not in {
        PROMO_APPLIES_TO_ALL,
        PROMO_APPLIES_TO_SUBSCRIPTION,
    }:
        errors.append("duration_multiplier_scope_mismatch")
    if effects.traffic_multiplier > 1.0 and effects.applies_to not in {
        PROMO_APPLIES_TO_ALL,
        PROMO_APPLIES_TO_TRAFFIC,
        PROMO_APPLIES_TO_TRAFFIC_TOPUP,
    }:
        errors.append("traffic_multiplier_scope_mismatch")
    if effects.applies_to == PROMO_APPLIES_TO_HWID and not effects.has_discount:
        errors.append("hwid_scope_requires_discount")
    if errors:
        raise PromoEffectsValidationError(",".join(errors))


def summarize_effects(effects: PromoEffects) -> str:
    if effects.target_tariff_key:
        return f"→ {effects.target_tariff_key}"
    if effects.has_balance_credit:
        currency = effects.balance_currency or ""
        amount = minor_to_decimal_string(
            effects.balance_amount_minor, scale=currency_scale(currency)
        )
        return f"+{amount} {currency}".rstrip()
    parts: list[str] = []
    if effects.discount_percent:
        parts.append(f"-{effects.discount_percent:g}%")
    if effects.duration_multiplier > 1.0:
        parts.append(f"x{effects.duration_multiplier:g} duration")
    if effects.traffic_multiplier > 1.0:
        parts.append(f"x{effects.traffic_multiplier:g} traffic")
    if effects.bonus_days > 0:
        parts.append(f"+{effects.bonus_days} days")
    if effects.regular_traffic_gb > 0:
        parts.append(f"+{effects.regular_traffic_gb:g} GB regular")
    if effects.premium_traffic_gb > 0:
        parts.append(f"+{effects.premium_traffic_gb:g} GB premium")
    if effects.subscription_tariff_key:
        parts.append(f"tariff {effects.subscription_tariff_key}")
    if effects.exact_subscription_days:
        parts.append(f"exactly {effects.exact_subscription_days} days")
    if effects.min_subscription_days:
        parts.append(f"from {effects.min_subscription_days} days")
    elif effects.min_subscription_months:
        parts.append(f"from {effects.min_subscription_months} months")
    if effects.min_traffic_gb:
        parts.append(f"from {effects.min_traffic_gb:g} GB")
    if effects.new_customers_only:
        parts.append("new customers only")
    return ", ".join(parts) or "bonus"
