"""Reserve first-link history in the transaction that verifies a login credential."""

from sqlalchemy.ext.asyncio import AsyncSession

from bot.services.email_auth_service import is_disposable_email
from bot.services.reward_service import GIB, Reward, grant_reward
from config.settings import Settings
from db.dal.login_reward_dal import reserve_method

METHODS = frozenset(("email", "telegram", "google", "yandex", "discord", "passkey"))


async def record_method(
    session: AsyncSession,
    settings: Settings,
    user_id: int,
    method: str,
    subject: str,
    *,
    explicit_link: bool,
) -> None:
    if method not in METHODS:
        return
    eligible = await reserve_method(session, user_id, method, subject)
    prefix = "LINK_REWARD_" + method.upper()
    if not (explicit_link and eligible and getattr(settings, prefix + "_ENABLED", False)):
        return
    if method == "email" and is_disposable_email(subject, settings):
        return
    days = int(getattr(settings, prefix + "_DAYS"))
    regular = round(float(getattr(settings, prefix + "_REGULAR_GB")) * GIB)
    premium = round(float(getattr(settings, prefix + "_PREMIUM_GB")) * GIB)
    amount_minor = int(getattr(settings, prefix + "_BALANCE_MINOR", 0) or 0)
    if amount_minor and not settings.balance_settings.enabled:
        amount_minor = 0
    if days or regular or premium or amount_minor:
        await grant_reward(
            session,
            settings,
            user_id=user_id,
            source="login_method",
            event_key=method,
            reward=Reward(
                days=days, regular_bytes=regular, premium_bytes=premium, amount_minor=amount_minor
            ),
        )
