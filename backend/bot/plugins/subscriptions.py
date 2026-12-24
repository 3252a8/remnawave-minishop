"""Public subscription operations for trusted in-process plugins."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import TYPE_CHECKING

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import sessionmaker

from bot.services.subscription_reissue_access import AccessRotationBusy, reissue_subscription_access
from bot.services.subscription_suspension import (
    SubscriptionOperationError,
    invalidate_subscription_views,
    lock_subscription,
    set_subscription_suspended,
)
from bot.utils.traffic_reset import aware_utc
from db.advisory_locks import acquire_subscription_background_sync_lock
from db.dal import subscription_dal
from db.models import Subscription

if TYPE_CHECKING:
    from bot.services.subscription_service_impl.core import SubscriptionService


@dataclass(frozen=True, slots=True)
class SubscriptionSnapshot:
    """Scalar values only. A reserved pause is distinct from a confirmed pause."""

    user_id: int
    subscription_id: int
    tariff_key: str | None
    start_date: datetime | None
    end_date: datetime
    is_active: bool
    panel_status: str | None
    suspended_at: datetime | None
    suspension_pending: bool
    auto_renew_enabled: bool
    traffic_limit_bytes: int | None
    traffic_used_bytes: int | None
    hwid_device_limit: int | None
    extra_hwid_devices: int

    @classmethod
    def from_subscription(cls, sub: Subscription) -> SubscriptionSnapshot:
        end = aware_utc(sub.end_date)
        assert end is not None
        return cls(
            user_id=sub.user_id,
            subscription_id=sub.subscription_id,
            tariff_key=sub.tariff_key,
            start_date=aware_utc(sub.start_date),
            end_date=end,
            is_active=bool(sub.is_active and sub.suspended_at is None and end > datetime.now(UTC)),
            panel_status=sub.status_from_panel,
            suspended_at=aware_utc(sub.suspended_at),
            suspension_pending=bool(sub.suspended_at is not None and sub.is_active),
            auto_renew_enabled=bool(sub.auto_renew_enabled),
            traffic_limit_bytes=sub.traffic_limit_bytes,
            traffic_used_bytes=sub.traffic_used_bytes,
            hwid_device_limit=sub.hwid_device_limit,
            extra_hwid_devices=int(sub.extra_hwid_devices or 0),
        )


class SubscriptionManagement:
    """Each call owns its session. Never commit a plugin's unrelated pending work."""

    def __init__(self, factory: sessionmaker, service: SubscriptionService):
        self._factory = factory
        self._service = service

    async def get(self, user_id: int, subscription_id: int) -> SubscriptionSnapshot | None:
        async with self._factory() as session:
            sub = await session.scalar(
                select(Subscription).where(
                    Subscription.user_id == user_id, Subscription.subscription_id == subscription_id
                )
            )
            return SubscriptionSnapshot.from_subscription(sub) if sub else None

    async def history(
        self, user_id: int, *, before_id: int | None = None, limit: int = 50
    ) -> list[SubscriptionSnapshot]:
        if not 1 <= limit <= 100:
            raise ValueError("invalid_limit")
        query = select(Subscription).where(Subscription.user_id == user_id)
        if before_id is not None:
            query = query.where(Subscription.subscription_id < before_id)
        async with self._factory() as session:
            rows = await session.scalars(
                query.order_by(Subscription.subscription_id.desc()).limit(limit)
            )
            return [SubscriptionSnapshot.from_subscription(row) for row in rows]

    async def suspend(self, user_id: int, subscription_id: int) -> SubscriptionSnapshot:
        return await self._transition(user_id, subscription_id, True)

    async def resume(self, user_id: int, subscription_id: int) -> SubscriptionSnapshot:
        return await self._transition(user_id, subscription_id, False)

    async def _transition(
        self, user_id: int, subscription_id: int, suspended: bool
    ) -> SubscriptionSnapshot:
        sub = await set_subscription_suspended(
            self._factory,
            self._service.settings,
            self._service.panel_service,
            target=user_id,
            subscription_id=subscription_id,
            suspended=suspended,
        )
        return SubscriptionSnapshot.from_subscription(sub)

    async def _lock_active(
        self, session: AsyncSession, user_id: int, subscription_id: int
    ) -> Subscription:
        await acquire_subscription_background_sync_lock(session)
        user, sub = await lock_subscription(session, user_id, subscription_id)
        current = await subscription_dal.get_active_subscription_by_user_id(
            session, user_id, sub.panel_user_uuid
        )
        if (
            user.suspended_subscription_id
            or current is None
            or current.subscription_id != subscription_id
        ):
            raise SubscriptionOperationError("subscription_not_current")
        return sub

    async def set_device_limit(self, user_id: int, subscription_id: int, limit: int | None) -> int:
        """Return the effective limit including purchased extras after confirmation."""
        if limit is not None and (type(limit) is not int or not 0 <= limit <= 1_000_000):
            raise ValueError("invalid_hwid_device_limit")
        async with self._factory() as session:
            sub = await self._lock_active(session, user_id, subscription_id)
            sub.hwid_device_limit = limit
            sub.hwid_device_limit_is_override = limit is not None
            effective = await self._service.sync_hwid_device_limit_to_panel(session, user_id)
            if effective is None:
                raise SubscriptionOperationError("panel_update_failed")
            await session.commit()
        await invalidate_subscription_views(self._service.settings, user_id)
        return effective

    async def reissue_link(self, user_id: int, subscription_id: int) -> str | None:
        """Rotate access using the same durable lease as the shop, without sending email."""
        async with self._factory() as session:
            sub = await self._lock_active(session, user_id, subscription_id)
            try:
                updated, gateway = await reissue_subscription_access(
                    session,
                    self._service.panel_service,
                    user_id=user_id,
                    panel_user_uuid=sub.panel_user_uuid,
                    settings=self._service.settings,
                )
            except AccessRotationBusy as exc:
                raise SubscriptionOperationError("subscription_reissue_in_progress") from exc
            if not updated:
                raise SubscriptionOperationError("subscription_reissue_failed")
        await invalidate_subscription_views(self._service.settings, user_id)
        return gateway or str(updated.get("subscriptionUrl") or "") or None
