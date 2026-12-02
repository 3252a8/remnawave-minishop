"""Reserve first-link history in the transaction that verifies a login credential."""

from sqlalchemy.ext.asyncio import AsyncSession

from bot.services.email_auth_service import is_disposable_email
from bot.services.reward_service import GIB, Reward, grant_reward, start_reward_delivery
from config.settings import Settings
from db.dal import login_reward_dal, reward_dal, user_dal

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
    prefix = "LINK_REWARD_" + method.upper()
    reward_enabled = explicit_link and getattr(settings, prefix + "_ENABLED", False)
    requires_purchase = reward_enabled and settings.LINK_REWARD_REQUIRES_PAID_SUBSCRIPTION
    if requires_purchase:
        # Payment finalizers take this same lock before they activate and release rewards.
        await user_dal.lock_user_entitlement(session, user_id)
    eligible = await login_reward_dal.reserve_method(session, user_id, method, subject)
    if not (reward_enabled and eligible):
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
        wait_for_purchase = (
            requires_purchase
            and not await login_reward_dal.has_active_paid_subscription(session, user_id)
        )
        await grant_reward(
            session,
            settings,
            user_id=user_id,
            source="login_method",
            event_key=method,
            reward=Reward(
                days=days, regular_bytes=regular, premium_bytes=premium, amount_minor=amount_minor
            ),
            wait_for_purchase=wait_for_purchase,
        )


async def release_after_purchase(
    session: AsyncSession,
    settings: Settings,
    user_id: int,
    *,
    mode: str,
    amount: float,
) -> None:
    """Release deferred rewards under the payment finalizer's existing user lock."""
    if mode not in login_reward_dal.SUBSCRIPTION_PURCHASE_MODES or not amount > 0:
        return
    rewards = await reward_dal.awaiting_login_rewards(session, user_id)
    for grant in rewards:
        balance = settings.balance_settings
        await start_reward_delivery(
            session, grant, can_post_balance=balance.enabled and grant.currency == balance.currency
        )
