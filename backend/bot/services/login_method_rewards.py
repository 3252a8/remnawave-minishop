"""Reserve first-link history in the transaction that verifies a login credential."""

from typing import Literal, TypedDict

from sqlalchemy.ext.asyncio import AsyncSession

from bot.services.email_auth_service import is_disposable_email
from bot.services.reward_service import (
    GIB,
    Reward,
    RewardDeliveryStatus,
    delivery_status,
    grant_reward,
    start_reward_delivery,
)
from config.settings import Settings
from db.dal import login_reward_dal, reward_dal, user_dal

METHODS = frozenset(("email", "telegram", "google", "yandex", "discord", "passkey"))


class LoginMethodRewardView(TypedDict):
    method: str
    status: Literal["available", "awaiting_payment"] | RewardDeliveryStatus
    requires_purchase: bool
    days: int
    regular_gb: float
    premium_gb: float
    amount_minor: int
    currency: str


def _configured_reward(settings: Settings, method: str) -> Reward | None:
    prefix = "LINK_REWARD_" + method.upper()
    days = int(getattr(settings, prefix + "_DAYS"))
    regular = round(float(getattr(settings, prefix + "_REGULAR_GB")) * GIB)
    premium = round(float(getattr(settings, prefix + "_PREMIUM_GB")) * GIB)
    amount = int(getattr(settings, prefix + "_BALANCE_MINOR", 0) or 0)
    if amount and not settings.balance_settings.enabled:
        amount = 0
    if not (days or regular or premium or amount):
        return None
    return Reward(days=days, regular_bytes=regular, premium_bytes=premium, amount_minor=amount)


async def reward_views(
    session: AsyncSession, settings: Settings, user_id: int, linked_methods: set[str]
) -> list[LoginMethodRewardView]:
    grants = {
        g.event_key: g for g in await reward_dal.login_method_grants(session, user_id, METHODS)
    }
    offers = {
        method: reward
        for method in settings.webapp_auth_providers
        if method in METHODS
        and method not in linked_methods
        and method not in grants
        and getattr(settings, f"LINK_REWARD_{method.upper()}_ENABLED")
        and (reward := _configured_reward(settings, method)) is not None
    }
    if offers:
        for method in await login_reward_dal.used_methods(session, user_id):
            offers.pop(method, None)
    requires_purchase = bool(
        offers
        and settings.LINK_REWARD_REQUIRES_PAID_SUBSCRIPTION
        and not await login_reward_dal.has_active_paid_subscription(session, user_id)
    )
    result: list[LoginMethodRewardView] = [
        {
            "method": method,
            "status": "available",
            "requires_purchase": requires_purchase,
            "days": reward.days,
            "regular_gb": reward.regular_bytes / GIB,
            "premium_gb": reward.premium_bytes / GIB,
            "amount_minor": reward.amount_minor,
            "currency": settings.balance_settings.currency if reward.amount_minor else "",
        }
        for method, reward in offers.items()
    ]
    for method, grant in sorted(grants.items()):
        status: Literal["awaiting_payment"] | RewardDeliveryStatus = (
            "awaiting_payment"
            if grant.status == reward_dal.AWAITING_PAYMENT
            else delivery_status(grant)
        )
        result.append(
            {
                "method": method,
                "status": status,
                "requires_purchase": status == "awaiting_payment",
                "days": grant.days,
                "regular_gb": grant.regular_bytes / GIB,
                "premium_gb": grant.premium_bytes / GIB,
                "amount_minor": grant.amount_minor,
                "currency": grant.currency,
            }
        )
    return result


async def record_method(
    session: AsyncSession,
    settings: Settings,
    user_id: int,
    method: str,
    subject: str,
    *,
    explicit_link: bool,
) -> int | None:
    """Return a grant ID only for the link that earned it, never for a replay."""
    if method not in METHODS:
        return None
    prefix = "LINK_REWARD_" + method.upper()
    reward_enabled = explicit_link and getattr(settings, prefix + "_ENABLED", False)
    requires_purchase = reward_enabled and settings.LINK_REWARD_REQUIRES_PAID_SUBSCRIPTION
    if requires_purchase:
        # Payment finalizers take this same lock before they activate and release rewards.
        await user_dal.lock_user_entitlement(session, user_id)
    eligible = await login_reward_dal.reserve_method(session, user_id, method, subject)
    if not (reward_enabled and eligible):
        return None
    if method == "email" and is_disposable_email(subject, settings):
        return None
    reward = _configured_reward(settings, method)
    if reward is None:
        return None
    wait_for_purchase = (
        requires_purchase
        and not await login_reward_dal.has_active_paid_subscription(session, user_id)
    )
    grant = await grant_reward(
        session,
        settings,
        user_id=user_id,
        source="login_method",
        event_key=method,
        reward=reward,
        wait_for_purchase=wait_for_purchase,
    )
    return grant.id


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
