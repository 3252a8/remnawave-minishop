"""Localized messages for successfully fulfilled payments."""

from __future__ import annotations

import html
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from bot.utils.display_datetime import display_expiry

from .common import Translator, format_human_units, sale_mode_base

_TRAFFIC_MODES = {"traffic", "traffic_package", "topup", "premium_topup"}
_HWID_DEVICE_MODES = {"hwid_device", "hwid_devices", "hwid_devices_renewal"}


def is_traffic_sale_base(sale_base: str) -> bool:
    return sale_base in _TRAFFIC_MODES


@dataclass
class SuccessMessage:
    """Inputs for ``build_success_message``."""

    translator: Translator
    sale_mode: str
    months: Any
    base_end_date: datetime | None
    final_end_date: datetime | None
    applied_referee_bonus_days: int = 0
    applied_promo_bonus_days: int = 0
    inviter_name: str | None = None
    referee_bonus_source: str = "referral"
    fallback_date_text: str = ""
    duration_days: int | None = None
    transaction_id: str | None = None
    settings: object = None
    language: str = "en"


def append_transaction_id_note(
    text: str,
    translator: Translator,
    transaction_id: str | None,
) -> str:
    normalized = str(transaction_id or "").strip()
    if not normalized:
        return text
    line = translator("payment_transaction_id_line", transaction_id=html.escape(normalized))
    return f"{text}\n\n{line}"


def build_success_message(payload: SuccessMessage) -> str:
    """Render the post-payment user-facing text.

    Picks one of: ``payment_successful_traffic_full`` /
    ``payment_successful_with_referral_bonus_full`` /
    ``payment_successful_with_promo_full`` / ``payment_successful_full``.
    """
    base = sale_mode_base(payload.sale_mode)
    _ = payload.translator
    end_text = (
        display_expiry(payload.final_end_date, payload.settings, payload.language)
        or payload.fallback_date_text
    )

    if base == "tariff_upgrade":
        text = _("payment_successful_tariff_upgrade_full", end_date=end_text)
    elif is_traffic_sale_base(base):
        text = _(
            "payment_successful_traffic_full",
            traffic_gb=format_human_units(payload.months),
            end_date=end_text,
        )
    elif base in _HWID_DEVICE_MODES:
        text = _(
            "payment_successful_hwid_devices_full",
            count=format_human_units(payload.months),
        )
    elif base == "trial":
        text = _(
            "payment_successful_trial_full",
            days=format_human_units(payload.months),
            end_date=end_text,
        )
    elif payload.duration_days is not None:
        text = _("payment_successful_days_full", days=payload.duration_days, end_date=end_text)
        if payload.applied_referee_bonus_days:
            text += "\n" + _(
                "payment_successful_bonus_days", days=payload.applied_referee_bonus_days
            )
        if payload.applied_promo_bonus_days:
            text += "\n" + _("payment_successful_bonus_days", days=payload.applied_promo_bonus_days)
    elif payload.applied_referee_bonus_days and payload.final_end_date:
        base_end_text = (
            display_expiry(
                payload.base_end_date or payload.final_end_date, payload.settings, payload.language
            )
            or end_text
        )
        if payload.referee_bonus_source == "partner":
            text = _(
                "payment_successful_with_partner_client_bonus_full",
                months=payload.months,
                base_end_date=base_end_text,
                bonus_days=payload.applied_referee_bonus_days,
                final_end_date=end_text,
            )
        else:
            text = _(
                "payment_successful_with_referral_bonus_full",
                months=payload.months,
                base_end_date=base_end_text,
                bonus_days=payload.applied_referee_bonus_days,
                final_end_date=end_text,
                inviter_name=payload.inviter_name or _("friend_placeholder"),
            )
    elif payload.applied_promo_bonus_days and payload.final_end_date:
        text = _(
            "payment_successful_with_promo_full",
            months=payload.months,
            bonus_days=payload.applied_promo_bonus_days,
            end_date=end_text,
        )
    else:
        text = _(
            "payment_successful_full",
            months=payload.months,
            end_date=end_text,
        )
    return append_transaction_id_note(text, _, payload.transaction_id)


def append_hwid_renewal_note(
    text: str,
    translator: Translator,
    *,
    count: Any,
    valid_until: datetime | None,
    settings: object = None,
    language: str = "en",
) -> str:
    try:
        count_int = int(count or 0)
    except (TypeError, ValueError):
        count_int = 0
    if count_int <= 0:
        return text
    date_text = display_expiry(valid_until, settings, language)
    note = translator(
        "payment_successful_hwid_devices_renewal_note",
        count=format_human_units(count_int),
        date=date_text,
    )
    return f"{text}\n\n{note}"


def append_hwid_renewed_note(
    text: str,
    translator: Translator,
    *,
    count: Any,
    valid_until: datetime | None,
    settings: object = None,
    language: str = "en",
) -> str:
    try:
        count_int = int(count or 0)
    except (TypeError, ValueError):
        count_int = 0
    if count_int <= 0:
        return text
    date_text = display_expiry(valid_until, settings, language)
    note = translator(
        "payment_successful_hwid_devices_renewed_note",
        count=format_human_units(count_int),
        date=date_text,
    )
    return f"{text}\n\n{note}"
