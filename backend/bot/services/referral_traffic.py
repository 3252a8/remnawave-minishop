"""Map immutable tariff terms and the welcome setting into creditable rewards."""

from datetime import UTC, datetime

from sqlalchemy.ext.asyncio import AsyncSession

from bot.services.reward_service import GIB, Reward, grant_reward
from config.settings import Settings
from config.tariffs_config import Tariff
from db.models import User


def purchase_reward(
    tariff: Tariff | None, duration_days: int | None, period: int, role: str, days: int | None
) -> Reward | None:
    if tariff is None:
        return None
    selected = tariff.period_for_days(duration_days) if duration_days else period
    rows = tariff.referral_traffic_inviter if role == "inviter" else tariff.referral_traffic_referee
    traffic = rows.get(str(selected))
    if not traffic or not (traffic.regular_gb or traffic.premium_gb):
        return None
    return Reward(
        days=days or 0,
        regular_bytes=round(traffic.regular_gb * GIB),
        premium_bytes=round(traffic.premium_gb * GIB),
        permanent=traffic.permanent,
    )


def welcome_premium_gb(settings: Settings) -> float:
    return float(getattr(settings.referral_settings, "welcome_premium_gb", 0) or 0)


async def grant_welcome_traffic(session: AsyncSession, settings: Settings, user: User) -> None:
    await grant_reward(
        session,
        settings,
        user_id=int(user.user_id),
        source="referral_welcome",
        event_key="registration",
        reward=Reward(premium_bytes=round(welcome_premium_gb(settings) * GIB)),
    )
    user.referral_welcome_bonus_claimed_at = datetime.now(UTC)


def balance_rules_enabled(settings: Settings) -> bool:
    return bool(
        getattr(settings.referral_settings, "inviter_balance_enabled", False)
        and settings.balance_settings.enabled
    )


def balance_choice_available(settings: Settings) -> bool:
    if not balance_rules_enabled(settings) or not settings.tariffs_config:
        return False
    return any(
        tariff.referral_inviter_balance_minor.get(str(term), 0) > 0
        for tariff in settings.tariffs_config.enabled_tariffs
        if tariff.billing_model == "period"
        for term in tariff.enabled_periods
    )


def referee_reward_currency(settings: Settings) -> str | None:
    catalog = settings.tariffs_config
    if (
        catalog
        and any(
            tariff.referral_referee_balance_minor.get(str(period), 0)
            for tariff in catalog.enabled_tariffs
            if tariff.billing_model == "period"
            for period in tariff.enabled_periods
        )
        and settings.balance_settings.enabled
    ):
        return settings.balance_settings.currency
    return None


async def user_can_choose_reward(session: AsyncSession, settings: Settings, user: User) -> bool:
    from bot.services.partner_program_service import PartnerProgramService

    return (
        not user.is_banned
        and balance_choice_available(settings)
        and await PartnerProgramService(settings).referral_program_enabled_for_user(
            session, user_id=user.user_id
        )
    )


def inviter_balance_reward(
    tariff: Tariff | None, duration_days: int | None, period: int, traffic: Reward | None
) -> Reward | None:
    if not tariff:
        return traffic
    selected = tariff.period_for_days(duration_days) if duration_days else period
    amount_minor = tariff.referral_inviter_balance_minor.get(str(selected), 0)
    if not amount_minor:
        return traffic
    return Reward(
        amount_minor=amount_minor,
        regular_bytes=traffic.regular_bytes if traffic else 0,
        premium_bytes=traffic.premium_bytes if traffic else 0,
        permanent=traffic.permanent if traffic else False,
    )
