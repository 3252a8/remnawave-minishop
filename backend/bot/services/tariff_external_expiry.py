"""Return completed subscriptions to their inherited external squad."""

from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from bot.services.subscription_service_impl.core import SubscriptionService
from bot.services.subscription_service_impl.squad_overrides import (
    normalize_panel_external_squad_uuid,
)
from db.dal import user_panel_squad_override_dal as override_dal
from db.models import Subscription


async def restore_expired_external_squads(
    session: AsyncSession, service: SubscriptionService
) -> None:
    now = datetime.now(UTC)
    cursor = 0
    while True:
        rows = (
            await session.scalars(
                select(Subscription.subscription_id)
                .where(
                    Subscription.subscription_id > cursor,
                    Subscription.tariff_managed_external_uuid.is_not(None),
                    Subscription.end_date <= now,
                    Subscription.grace_until.is_(None),
                    Subscription.suspended_at.is_(None),
                )
                .order_by(Subscription.subscription_id)
                .limit(100)
            )
        ).all()
        if not rows:
            return
        cursor = int(rows[-1])
        for subscription_id in rows:
            sub = await session.get(Subscription, subscription_id, with_for_update=True)
            if (
                not sub
                or not sub.tariff_managed_external_uuid
                or sub.end_date > now
                or sub.grace_until
                or sub.suspended_at
            ):
                await session.rollback()
                continue
            active = await session.scalar(
                select(Subscription.subscription_id)
                .where(
                    Subscription.user_id == sub.user_id,
                    Subscription.is_active.is_(True),
                    Subscription.end_date > now,
                )
                .limit(1)
            )
            if not active and sub.panel_user_uuid:
                ref = str(sub.panel_user_uuid)
                snapshot = await service.panel_service.get_user_by_uuid(ref, use_cache=False)
                known, current = normalize_panel_external_squad_uuid(snapshot)
                if not known:
                    await session.rollback()
                    continue
                if current == sub.tariff_managed_external_uuid:
                    manual = await override_dal.get_active_external_override(
                        session, user_id=int(sub.user_id), panel_user_uuid=ref
                    )
                    target = (
                        manual.squad_uuid
                        if manual
                        else service.settings.parsed_user_external_squad_uuid
                    ) or None
                    if current != target:
                        fields = {"uuid": ref, "externalSquadUuid": target}
                        result = await service.panel_service.update_user_details_on_panel(
                            ref, fields
                        )
                        if not await service._confirmed_panel_entitlement(
                            ref, result, fields, source="expired_external_squad"
                        ):
                            await session.rollback()
                            continue
            sub.tariff_managed_external_uuid = None
            await session.commit()
