"""Account merging shared by email confirmation in the bot and the cabinet."""

import logging
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from bot.infra.auto_renew import managed_recurring_service_for, stop_provider_managed_recurrence
from bot.payment_providers.shared import service_manages_recurrence
from bot.services import family_access_merge
from bot.services.family_access import FamilyAccessError
from bot.services.panel_api_service import PanelApiService
from bot.services.subscription_service_impl.core import SubscriptionService
from db.dal import subscription_dal, user_dal
from db.dal.user_merge_dal import UserMergeConflictError
from db.models import User

logger = logging.getLogger(__name__)


async def delete_merged_source_panel_user(
    panel_service: PanelApiService | None,
    *,
    source_panel_uuid: str | None,
    final_panel_uuid: str | None,
) -> bool:
    """Remove the merged-away panel user only once the surviving one is confirmed.

    The source panel user may be the only working VPN access. Deleting it before
    the surviving panel user is known to exist could leave the customer without one.
    """
    if not source_panel_uuid or not final_panel_uuid or source_panel_uuid == final_panel_uuid:
        return True
    if panel_service is None:
        return False
    try:
        surviving = await panel_service.get_user_by_uuid(final_panel_uuid, use_cache=False)
        if not isinstance(surviving, dict):
            logger.warning(
                "Merged panel user %s could not be confirmed; keeping source panel user %s",
                final_panel_uuid,
                source_panel_uuid,
            )
            return False
        return bool(
            await panel_service.delete_user_from_panel(source_panel_uuid, log_response=False)
        )
    except Exception as exc:
        logger.warning(
            "Failed to delete merged source panel user %s: %s",
            source_panel_uuid,
            exc,
        )
        return False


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

    shared_owners = (
        await family_access_merge.lock(session, source_user_id, target_user_id)
        if subscription_service is not None and source_user_id != target_user_id
        else set()
    )

    async def settle_shared_access() -> None:
        assert subscription_service is not None
        try:
            await family_access_merge.prepare(
                session,
                subscription_service,
                source_user_id=source_user_id,
                target_user_id=target_user_id,
            )
        except FamilyAccessError as exc:
            raise UserMergeConflictError(
                "Shared access could not be settled before the merge.",
                message_key=f"wa_{exc.code}",
                code="account_merge_conflict",
            ) from exc

    merged = await user_dal.merge_users(
        session,
        source_user_id=source_user_id,
        target_user_id=target_user_id,
        reason=reason,
        send_user_email=send_user_email,
        cancel_source_recurring=cancel_source_recurring,
        settle_shared_access=settle_shared_access if shared_owners else None,
    )
    if subscription_service is not None and shared_owners:
        try:
            async with session.begin_nested():
                await family_access_merge.finish(
                    session,
                    subscription_service,
                    shared_owners - {source_user_id} | {target_user_id},
                )
        except FamilyAccessError:
            # Nothing of it is stored, so the worker sees the difference and repeats it.
            logger.warning("Shared access of merged user %s waits for the worker", target_user_id)
            await session.refresh(merged)
    return merged
