from typing import Any

from bot.services.referral_traffic import referee_reward_currency
from bot.utils.referral_links import build_webapp_referral_link
from config.settings import Settings
from config.subscription_periods import days_to_legacy_months, legacy_months_to_days

from .common import _format_days_title


def _legacy_referral_bonus_periods(settings: Settings) -> list[int]:
    if settings.traffic_sale_mode:
        return []
    return sorted(int(months) for months in settings.subscription_options)


def _serialize_tariff_period_referral_bonus_details(
    tariff: Any, lang: str, *, include_referee_balance: bool = False
) -> list[dict[str, Any]]:
    details: list[dict[str, Any]] = []
    for months in sorted(int(month) for month in tariff.enabled_periods):
        inviter_days = tariff.referral_inviter_bonus_days(months)
        friend_days = tariff.referral_referee_bonus_days(months)
        traffic = {
            role: terms.model_dump()
            for role, rules in (
                ("inviter", tariff.referral_traffic_inviter),
                ("referee", tariff.referral_traffic_referee),
            )
            if (terms := rules.get(str(months))) and (terms.regular_gb or terms.premium_gb)
        }
        money = tariff.referral_inviter_balance_minor.get(str(months), 0)
        friend_money = (
            tariff.referral_referee_balance_minor.get(str(months), 0)
            if include_referee_balance
            else 0
        )
        if (
            inviter_days is None
            and friend_days is None
            and not traffic
            and not money
            and not friend_money
        ):
            continue
        details.append(
            {
                "id": f"{tariff.key}:{months}",
                "tariff_key": tariff.key,
                "tariff_name": tariff.name(lang),
                "months": days_to_legacy_months(tariff.period_duration_days(int(months))),
                "duration_days": tariff.period_duration_days(int(months)),
                "title": _format_days_title(tariff.period_duration_days(int(months)), lang),
                "inviter_days": int(inviter_days or 0),
                "friend_days": int(friend_days or 0),
                **({"traffic": traffic} if traffic else {}),
                **({"inviter_balance_minor": money} if money else {}),
                **({"referee_balance_minor": friend_money} if friend_money else {}),
            }
        )
    return details


def _serialize_tariff_referral_bonus_details(settings: Settings, lang: str) -> list[dict[str, Any]]:
    tariffs_config = settings.tariffs_config
    if not tariffs_config:
        return []
    period_tariffs = [
        tariff for tariff in tariffs_config.enabled_tariffs if tariff.billing_model == "period"
    ]
    include_referee_balance = bool(referee_reward_currency(settings))
    if len(period_tariffs) <= 1:
        return (
            _serialize_tariff_period_referral_bonus_details(
                period_tariffs[0], lang, include_referee_balance=include_referee_balance
            )
            if period_tariffs
            else []
        )

    summaries: list[dict[str, Any]] = []
    groups: dict[tuple[object, ...], dict[str, Any]] = {}
    for tariff in period_tariffs:
        details = _serialize_tariff_period_referral_bonus_details(
            tariff, lang, include_referee_balance=include_referee_balance
        )
        if not details:
            continue
        inviter_values = [int(item["inviter_days"]) for item in details]
        friend_values = [int(item["friend_days"]) for item in details]
        # Compare every offered duration, including periods without rewards.
        # Access-controlled offers must retain their own applicability boundary.
        signature: tuple[object, ...] = (
            getattr(tariff, "access_code", None),
            tuple(
                sorted(
                    (
                        tariff.period_duration_days(int(period)),
                        tariff.referral_inviter_bonus_days(int(period)),
                        tariff.referral_referee_bonus_days(int(period)),
                        tariff.referral_inviter_balance_minor.get(str(period), 0),
                        tariff.referral_referee_balance_minor.get(str(period), 0)
                        if include_referee_balance
                        else 0,
                        repr(tariff.referral_traffic_inviter.get(str(period))),
                        repr(tariff.referral_traffic_referee.get(str(period))),
                    )
                    for period in tariff.enabled_periods
                )
            ),
        )
        if signature in groups:
            summary = groups[signature]
            summary["tariff_keys"].append(tariff.key)
            summary["tariff_names"].append(tariff.name(lang))
            summary["title"] = ", ".join(summary["tariff_names"])
            continue
        summary = {
            "id": f"tariff:{tariff.key}",
            "type": "tariff_summary",
            "tariff_key": tariff.key,
            "tariff_name": tariff.name(lang),
            "title": tariff.name(lang),
            "inviter_min_days": min(inviter_values),
            "inviter_max_days": max(inviter_values),
            "friend_min_days": min(friend_values),
            "friend_max_days": max(friend_values),
            "details": details,
            "tariff_keys": [tariff.key],
            "tariff_names": [tariff.name(lang)],
        }
        groups[signature] = summary
        summaries.append(summary)
    return summaries


def _serialize_referral_bonus_details(settings: Settings, lang: str) -> list[dict[str, Any]]:
    if settings.tariffs_config:
        return _serialize_tariff_referral_bonus_details(settings, lang)

    details: list[dict[str, Any]] = []
    for months in _legacy_referral_bonus_periods(settings):
        inviter_days = settings.referral_bonus_inviter.get(months)
        friend_days = settings.referral_bonus_referee.get(months)
        if inviter_days is None and friend_days is None:
            continue
        details.append(
            {
                "months": int(months),
                "title": _format_days_title(legacy_months_to_days(int(months)), lang),
                "inviter_days": int(inviter_days or 0),
                "friend_days": int(friend_days or 0),
            }
        )
    return details


def _build_webapp_referral_link(
    base_url: str | None,
    referral_code: str | None,
    prefix: str = "discount",
) -> str | None:
    return build_webapp_referral_link(base_url, referral_code, prefix)
