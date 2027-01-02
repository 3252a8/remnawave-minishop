"""Immutable tariff and referral terms of a newly issued fixed-day order."""

import json
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from bot.services.registration_invite_gate import referral_program_enabled
from config.subscription_periods import days_to_legacy_months, sale_mode_duration_days
from config.tariffs_config import Tariff


@dataclass(frozen=True)
class SubscriptionOrderTerms:
    duration_days: int
    tariff: Tariff | None
    inviter_days: int
    referee_days: int
    legacy_limits: dict[str, int | None] | None = None
    referee_balance_currency: str | None = None

    @property
    def referee_balance_minor(self) -> int:
        if not self.referee_balance_currency or not self.tariff:
            return 0
        period = self.tariff.period_for_days(self.duration_days)
        return self.tariff.referral_referee_balance_minor.get(str(period), 0)


def subscription_limits(
    terms: SubscriptionOrderTerms | None, tariff: Tariff | None, settings: Any
) -> tuple[int, int | None]:
    if terms and terms.legacy_limits is not None:
        return int(terms.legacy_limits["traffic"] or 0), terms.legacy_limits["devices"]
    traffic = tariff.monthly_bytes if tariff else settings.user_traffic_limit_bytes
    devices = (
        tariff.hwid_device_limit
        if tariff and tariff.hwid_device_limit is not None
        else settings.USER_HWID_DEVICE_LIMIT
    )
    return int(traffic or 0), int(devices) if devices is not None else None


def gift_entitlement_snapshot(provider: str, payment: Any) -> str | None:
    return getattr(payment, "subscription_terms_snapshot", None) if provider == "gift" else None


def family_terms_snapshot(tariff: Tariff) -> str:
    return json.dumps(
        {"version": 1, "tariff": tariff.model_dump(mode="json")},
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )


def gift_tariff(subscription: Any) -> Tariff | None:
    """Frozen terms of a redeemed gift or of access shared by another customer.

    They govern the entitlement everywhere, including worker quota/squad reconciliation.
    """
    raw = getattr(subscription, "gift_terms_snapshot", None)
    if (
        not isinstance(raw, str)
        or not raw
        or getattr(subscription, "provider", None) not in {"gift", "family"}
    ):
        return None
    data = json.loads(raw)
    tariff = Tariff.model_validate(data["tariff"]) if data.get("tariff") else None
    return tariff if tariff and tariff.key == getattr(subscription, "tariff_key", None) else None


def paid_period_end(
    start: datetime, days: int, authoritative_end: datetime | None, bonus_days: int = 0
) -> datetime:
    """Respect provider-calculated periods and add only independently granted gift bonuses."""
    if authoritative_end is not None:
        return max(start, authoritative_end) + timedelta(days=bonus_days)
    return start + timedelta(days=days)


# Providers that report the end of their own term, counted from their own billing
# date rather than from the local subscription end.
PROVIDER_TERM_PROVIDERS = frozenset({"tribute"})


def provider_term_end(
    provider_end: datetime,
    *,
    period_start: datetime,
    now: datetime,
    renews_provider_term: bool,
    previous_provider_end: datetime | None,
) -> datetime:
    """Place days the subscription already has on top of a provider's own term.

    A payment that replaces another provider adds the days a regular payment would
    start after (the remaining term, a pending accrual) to the provider's end once.
    A renewal of the provider's term keeps the days the subscription has beyond the
    provider's previous end, or beyond now once that end has passed, so the new
    provider end never cuts them back. Without a remembered provider end nothing is
    carried, as before.
    """
    if not renews_provider_term:
        base = now
    elif previous_provider_end is not None:
        base = max(previous_provider_end, now)
    else:
        base = period_start
    return max(period_start, provider_end + max(timedelta(0), period_start - base))


def activation_period_end(
    provider: str,
    subscription: object,
    *,
    start: datetime,
    days: int,
    authoritative_end: datetime | None,
    now: datetime,
    bonus_days: int,
) -> tuple[datetime, datetime | None]:
    """Return the local end and the provider term to keep for later renewals."""
    provider_key = str(provider or "").strip().lower()
    if provider_key not in PROVIDER_TERM_PROVIDERS:
        return paid_period_end(start, days, authoritative_end, bonus_days), None
    renews_provider_term = (
        str(getattr(subscription, "provider", "") or "").strip().lower() == provider_key
    )
    previous_provider_end: datetime | None = (
        getattr(subscription, "provider_period_end_at", None) if renews_provider_term else None
    )
    if previous_provider_end is not None and previous_provider_end.tzinfo is None:
        previous_provider_end = previous_provider_end.replace(tzinfo=UTC)
    if authoritative_end is None:
        # A payment without a provider end preserves the previous renewal anchor.
        return paid_period_end(start, days, None, bonus_days), previous_provider_end
    provider_end = max(previous_provider_end or authoritative_end, authoritative_end)
    local_end = provider_term_end(
        authoritative_end,
        period_start=start,
        now=now,
        renews_provider_term=renews_provider_term,
        previous_provider_end=previous_provider_end,
    )
    return paid_period_end(start, days, local_end, bonus_days), provider_end


def freeze_subscription_terms(settings: Any, sale_mode: str) -> str | None:
    days = sale_mode_duration_days(sale_mode)
    if days is None or sale_mode.split("@", 1)[0].split("|", 1)[0] != "subscription":
        return None
    key = sale_mode.split("@", 1)[1].split("|", 1)[0] if "@" in sale_mode else None
    try:
        config = settings.tariffs_config
    except AttributeError:
        config = None
    tariff = config.get(key) if config is not None and key else None
    referee_currency = None
    if tariff is not None:
        if "gift" in sale_mode.split("|")[1:]:
            tariff = tariff.model_copy(
                update={
                    "hwid_device_limit": tariff.hwid_device_limit
                    if tariff.hwid_device_limit is not None
                    else int(settings.USER_HWID_DEVICE_LIMIT or 0),
                    "traffic_limit_strategy": tariff.traffic_limit_strategy
                    or settings.USER_TRAFFIC_STRATEGY,
                }
            )
        period = tariff.period_for_days(days)
        inviter = tariff.referral_inviter_bonus_days(period) if period is not None else 0
        referee = tariff.referral_referee_bonus_days(period) if period is not None else 0
        if (
            tariff.referral_referee_balance_minor.get(str(period), 0)
            and "gift" not in sale_mode.split("|")[1:]
            and referral_program_enabled(settings)
            and settings.balance_settings.enabled
        ):
            referee_currency = settings.balance_settings.currency
    else:
        alias = days_to_legacy_months(days)
        try:
            inviter = settings.referral_bonus_inviter.get(alias, 0)
            referee = settings.referral_bonus_referee.get(alias, 0)
        except AttributeError:
            inviter, referee = 0, 0
    return json.dumps(
        {
            "version": 1,
            "duration_days": days,
            "tariff": tariff.model_dump(mode="json") if tariff is not None else None,
            "inviter_days": int(inviter or 0),
            "referee_days": int(referee or 0),
            **({"referee_balance_currency": referee_currency} if referee_currency else {}),
            **(
                {
                    "legacy_limits": {
                        "traffic": settings.user_traffic_limit_bytes,
                        "devices": settings.USER_HWID_DEVICE_LIMIT,
                    }
                }
                if tariff is None and "gift" in sale_mode.split("|")[1:]
                else {}
            ),
        },
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )


def read_subscription_terms(payment: Any) -> SubscriptionOrderTerms | None:
    raw = getattr(payment, "subscription_terms_snapshot", None)
    if not isinstance(raw, str) or not raw:
        return None
    data = json.loads(raw)
    if data.get("version") != 1 or data.get("duration_days") != payment.subscription_duration_days:
        raise ValueError("Subscription order terms do not match the saved duration")
    tariff = Tariff.model_validate(data["tariff"]) if data.get("tariff") else None
    if tariff is not None and tariff.key != payment.tariff_key:
        raise ValueError("Subscription order terms do not match the saved tariff")
    return SubscriptionOrderTerms(
        data["duration_days"],
        tariff,
        int(data["inviter_days"]),
        int(data["referee_days"]),
        data.get("legacy_limits"),
        data.get("referee_balance_currency"),
    )
