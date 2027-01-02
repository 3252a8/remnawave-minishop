from datetime import UTC, datetime
from typing import Any

from bot.services.subscription_grace import visible_grace_until
from config.settings import Settings
from config.subscription_periods import legacy_months_to_days, positive_period

from .billing_common import _yields_to_purchase


def _paid_days(local_sub: Any) -> int | None:
    """Length of the last paid period; null for trials, grants and traffic packages."""

    # An expired trial may still carry a duration even after the panel drops its status.
    if _yields_to_purchase(local_sub):
        return None
    try:
        if days := getattr(local_sub, "duration_days", None):
            return positive_period(days)
        months = getattr(local_sub, "duration_months", None)
        return legacy_months_to_days(months) if months else None
    except ValueError:
        return None


def checkout_subscription_fields(
    settings: Settings, local_sub: Any | None, *, is_trial: bool = False
) -> dict[str, Any]:
    """What the checkout templates need to know about the customer's subscription.

    The tariff and length of the last paid period (both null when there is none)
    and, on a trial, whether a purchase keeps the trial's remaining days.
    """

    duration_days = None if local_sub is None or is_trial else _paid_days(local_sub)
    tariff_key = None
    if duration_days:
        key = str(getattr(local_sub, "tariff_key", None) or "").strip()
        tariff = settings.tariffs_config.get(key) if key and settings.tariffs_config else None
        # A renamed tariff answers to its old key; the client knows only the current one.
        tariff_key = tariff.key if tariff else (key or None)
    return {
        "last_paid_tariff_key": tariff_key,
        "last_paid_duration_days": duration_days,
        "trial_days_strategy": settings.TRIAL_DAYS_STRATEGY if is_trial else None,
    }


def serialize_inactive_subscription(
    local_sub: Any | None,
    *,
    remaining_text: str,
) -> dict[str, Any]:
    end_date = getattr(local_sub, "end_date", None)
    if end_date and end_date.tzinfo is None:
        end_date = end_date.replace(tzinfo=UTC)
    local_status = str(getattr(local_sub, "status_from_panel", "") or "").strip().upper()
    expired = bool(local_status == "EXPIRED" or (end_date and end_date <= datetime.now(UTC)))
    grace = visible_grace_until(local_sub)
    return {
        "active": False,
        "provider": getattr(local_sub, "provider", None),
        "grace_until": grace.isoformat() if grace else None,
        "status": "EXPIRED" if expired else local_status or "INACTIVE",
        "end_date": end_date.isoformat() if end_date else None,
        "end_date_text": end_date.strftime("%d.%m.%Y %H:%M") if end_date else None,
        "remaining_text": remaining_text,
        "days_left": 0,
        "config_link": None,
        "connect_url": None,
        "panel_short_uuid": None,
        "install_share_token": None,
        "install_share_url": None,
    }
