"""Remove stale HWID registrations only for accounts that enabled cleanup."""

import asyncio
import logging
from collections import defaultdict
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import sessionmaker

from bot.app.web.webapp.cache_helpers import invalidate_webapp_user_caches
from bot.infra.redis import redis_lock
from bot.services.device_platform_audiences import visit_device_inventory
from bot.services.panel_api_service import PanelApiService
from bot.utils.traffic_reset import parse_panel_datetime
from config.settings import Settings
from db.dal import message_log_dal, user_dal
from db.models import Subscription, User

logger = logging.getLogger(__name__)


def stale_hwid(row: dict[str, Any], cutoff: datetime) -> str | None:
    # Remnawave timestamps subscription requests separately for each registered HWID.
    updated = parse_panel_datetime(row.get("updatedAt"))
    hwid = row.get("hwid")
    return hwid if isinstance(hwid, str) and hwid.strip() and updated and updated < cutoff else None


class DeviceCleanupWorker:
    def __init__(self, settings: Settings, session_factory: sessionmaker, panel: PanelApiService):
        self.settings = settings
        self.session_factory = session_factory
        self.panel = panel
        self.cursor: int | None = None

    async def run(self) -> None:
        while True:
            try:
                if (
                    self.settings.MY_DEVICES_SECTION_ENABLED
                    and not self.settings.panel_dry_run_enabled
                ):
                    async with redis_lock(
                        self.settings, "inactive-device-cleanup", ttl_seconds=900
                    ) as acquired:
                        if acquired:
                            await self.tick()
            except Exception:
                logger.exception("Inactive device cleanup failed")
            await asyncio.sleep(300)

    async def tick(self) -> None:
        now = datetime.now(UTC)
        cutoff = now - timedelta(days=30)
        active = (
            select(Subscription.subscription_id)
            .where(
                Subscription.user_id == User.user_id,
                Subscription.is_active.is_(True),
                Subscription.suspended_at.is_(None),
                Subscription.end_date > now,
            )
            .exists()
        )
        async with self.session_factory() as session:
            query = select(User.user_id, User.panel_user_uuid).where(
                active,
                User.inactive_device_cleanup.is_(True),
                User.is_banned.is_(False),
                User.panel_user_uuid.is_not(None),
            )
            if self.cursor is not None:
                query = query.where(User.user_id > self.cursor)
            rows = (await session.execute(query.order_by(User.user_id).limit(100))).all()
        if not rows:
            self.cursor = None
            return
        owners = {str(ref): {int(uid)} for uid, ref in rows if ref}
        candidates: dict[int, set[str]] = defaultdict(set)

        def collect(row: dict[str, Any], users: set[int]) -> None:
            hwid = stale_hwid(row, cutoff)
            if hwid:
                for user_id in users:
                    candidates[user_id].add(hwid)

        await visit_device_inventory(self.panel, owners, collect, allow_bulk=False)
        for uid, ref in rows:
            if int(uid) in candidates:
                async with self.session_factory() as session:
                    await self.clean(session, int(uid), str(ref), candidates[int(uid)], cutoff)
        self.cursor = int(rows[-1][0]) if len(rows) == 100 else None

    async def clean(
        self, session: AsyncSession, uid: int, ref: str, candidates: set[str], cutoff: datetime
    ) -> None:
        user = await user_dal.lock_user_by_id(session, uid)
        if (
            not user
            or not user.inactive_device_cleanup
            or user.is_banned
            or user.panel_user_uuid != ref
        ):
            return
        active = await session.scalar(
            select(Subscription)
            .where(
                Subscription.user_id == uid,
                Subscription.is_active.is_(True),
                Subscription.end_date > datetime.now(UTC),
                Subscription.suspended_at.is_(None),
            )
            .limit(1)
        )
        if not active:
            return
        snapshot = await self.panel.get_user_by_uuid(ref, use_cache=False)
        limit = (snapshot or {}).get("hwidDeviceLimit")
        if (snapshot or {}).get("status") != "ACTIVE" or type(limit) is not int or limit <= 0:
            return
        removed = False
        for hwid in sorted(candidates):
            # Another client may have refreshed while earlier removals were in flight.
            current = await self.panel.get_user_devices(ref, force_refresh=True)
            if current is None:
                break
            device = next((row for row in current if row.get("hwid") == hwid), None)
            if (
                device
                and stale_hwid(device, cutoff)
                and await self.panel.disconnect_device(ref, hwid)
            ):
                removed = True
                await message_log_dal.create_message_log_no_commit(
                    session,
                    {
                        "user_id": uid,
                        "target_user_id": uid,
                        "event_type": "inactive_hwid_removed",
                        "content": "Device removed after 30 days without a subscription refresh.",
                    },
                )
        if removed:
            await session.commit()
            await invalidate_webapp_user_caches(
                self.settings, uid, include_devices=True, include_me=False
            )
