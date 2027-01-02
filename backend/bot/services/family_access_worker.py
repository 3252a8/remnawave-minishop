"""Keep shared access in step with the owners' subscriptions."""

import asyncio
import logging
from datetime import UTC, datetime

from sqlalchemy.orm import sessionmaker

from bot.app.web.webapp.cache_helpers import invalidate_webapp_user_caches
from bot.services.family_access import FamilyAccessError, lock_people, reconcile_owner
from bot.services.subscription_service_impl.core import SubscriptionService
from db.dal import family_dal

logger = logging.getLogger(__name__)

TICK_SECONDS = 60
# Terms compared only in Python (devices, squads, prices of a changed catalog).
FULL_PASS_EVERY_TICKS = 30


async def reconcile_and_commit(
    session_factory: sessionmaker, service: SubscriptionService, owner_id: int
) -> None:
    """One transaction per owner: a panel failure must not undo another family."""
    async with session_factory() as session:
        people = [
            int(member.member_id)
            for member in await family_dal.open_for_owner(session, owner_id)
            if member.member_id
        ]
        await reconcile_owner(session, service, owner_id)
        await session.commit()
    await invalidate_webapp_user_caches(service.settings, owner_id, *people, include_devices=True)


async def family_access_tick(
    session_factory: sessionmaker, service: SubscriptionService, *, full: bool = False
) -> None:
    now = datetime.now(UTC)
    async with session_factory() as session:
        owners = (
            await family_dal.all_owners(session)
            if full
            else await family_dal.owners_to_check(session, now)
        )
        abandoned = await family_dal.abandoned_members(session, now)
    for owner_id in owners:
        try:
            await reconcile_and_commit(session_factory, service, int(owner_id))
        except FamilyAccessError as exc:
            logger.warning("Shared access of owner %s deferred: %s", owner_id, exc.code)
        except Exception:
            logger.exception("Shared access of owner %s was not updated", owner_id)
    for user_id in abandoned:
        try:
            async with session_factory() as session:
                await lock_people(session, int(user_id))
                if await family_dal.holds_access(session, int(user_id)):
                    # Accepted another invitation after the list was read.
                    continue
                if await service.end_family_access(session, int(user_id)):
                    await session.commit()
            await invalidate_webapp_user_caches(service.settings, int(user_id))
        except Exception:
            logger.exception("Abandoned shared access of user %s was not ended", user_id)


async def run_family_access_worker(
    session_factory: sessionmaker, service: SubscriptionService
) -> None:
    tick = 0
    while True:
        try:
            await family_access_tick(
                session_factory, service, full=tick % FULL_PASS_EVERY_TICKS == 0
            )
        except Exception:
            logger.exception("Shared access tick failed")
        tick += 1
        await asyncio.sleep(TICK_SECONDS)
