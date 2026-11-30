"""Account merging shared by email confirmation in the bot and the cabinet."""

import logging
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from bot.infra.auto_renew import managed_recurring_service_for, stop_provider_managed_recurrence
from bot.payment_providers.shared import service_manages_recurrence
from bot.services.subscription_service_impl.core import SubscriptionService
from db.dal import subscription_dal, user_dal
from db.models import User

logger = logging.getLogger(__name__)


async def merge_confirmed_accounts(
    subscription_service: SubscriptionService | None,
    session: AsyncSession,
    *,
    source_user_id: int,
    target_user_id: int,
    reason: str,
    send_user_email: bool,
) -> User:
    """Merge two users while keeping at most one recurring billing agreement."""

    async def cancel_source_recurring(
        merge_session: AsyncSession,
        user_id: int,
        subscription: Any,
        managed_providers: tuple[str, ...],
    ) -> bool:
        try:
            for provider in managed_providers:
                managed_service = managed_recurring_service_for(
                    subscription_service,
                    provider,
                )
                if not service_manages_recurrence(managed_service):
                    return False
                if not await stop_provider_managed_recurrence(
                    subscription_service,
                    merge_session,
                    user_id=user_id,
                    provider=provider,
                ):
                    return False
            if subscription is not None:
                await subscription_dal.set_auto_renew(
                    merge_session,
                    int(subscription.subscription_id),
                    False,
                    stop_reason="account_merged",
                )
            return True
        except Exception:
            logger.exception(
                "Failed to cancel recurring billing before merging user %s",
                user_id,
            )
            return False

    return await user_dal.merge_users(
        session,
        source_user_id=source_user_id,
        target_user_id=target_user_id,
        reason=reason,
        send_user_email=send_user_email,
        cancel_source_recurring=cancel_source_recurring,
    )
