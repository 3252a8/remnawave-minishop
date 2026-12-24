from sqlalchemy.ext.asyncio import AsyncSession

from config.settings import Settings
from db.dal import subscription_dal
from db.models import User

from .auth_common import _referral_welcome_telegram_required_reason


async def resolve_referral_welcome_state(
    session: AsyncSession,
    settings: Settings,
    user: User,
    *,
    ordinary_referral_enabled_for_user: bool,
    partner_client_eligible: bool,
    has_subscription: bool,
) -> tuple[int, str | None]:
    from bot.services.referral_traffic import welcome_premium_gb

    configured_days = (
        0
        if welcome_premium_gb(settings)
        else max(0, int(settings.referral_settings.welcome_bonus_days or 0))
    )
    visible = ordinary_referral_enabled_for_user or partner_client_eligible
    welcome_days = configured_days if visible else 0
    eligible_source = (
        ordinary_referral_enabled_for_user and bool(user.referred_by_id)
    ) or partner_client_eligible
    already_claimed = getattr(user, "referral_welcome_bonus_claimed_at", None) is not None
    if (
        not eligible_source
        or already_claimed
        or has_subscription
        or (welcome_days <= 0 and not welcome_premium_gb(settings))
    ):
        return welcome_days, None
    reason = _referral_welcome_telegram_required_reason(settings, user)
    # The grant checks the entire account, including subscriptions on an old panel link.
    if reason and await subscription_dal.has_any_subscription_for_user(session, user.user_id):
        return welcome_days, None
    return welcome_days, reason
