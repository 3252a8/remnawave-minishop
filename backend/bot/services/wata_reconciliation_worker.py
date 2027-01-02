from __future__ import annotations

import asyncio
import contextlib
import logging
import time

from sqlalchemy.orm import sessionmaker

from bot.infra.redis import redis_lock
from bot.payment_providers.shared.common import detached_payment_snapshot
from bot.payment_providers.wata.service import WataService
from config.settings import Settings
from db.dal import payment_dal, wata_reconciliation_dal

logger = logging.getLogger(__name__)

WATA_RECONCILIATION_LOCK = "wata-payment-reconciliation"
DEFAULT_WATA_RECONCILIATION_TICK_SECONDS = 60
DEFAULT_WATA_RECONCILIATION_GRACE_SECONDS = 30
DEFAULT_WATA_RECONCILIATION_BATCH_SIZE = 100


class WataReconciliationWorker:
    """Finalize Wata links whose configured hosted-checkout lifetime elapsed."""

    def __init__(
        self,
        settings: Settings,
        session_factory: sessionmaker,
        wata_service: WataService,
    ) -> None:
        self.settings = settings
        self.session_factory = session_factory
        self.wata_service = wata_service
        self._stopped = asyncio.Event()

    async def run(self) -> None:
        was_enabled: bool | None = None
        while not self._stopped.is_set():
            try:
                if not self.wata_service.configured:
                    if was_enabled is not False:
                        logger.info(
                            "Wata reconciliation worker disabled: provider is not configured"
                        )
                        was_enabled = False
                else:
                    if was_enabled is False:
                        logger.info("Wata reconciliation worker enabled: provider is configured")
                    was_enabled = True
                    async with redis_lock(
                        self.settings,
                        WATA_RECONCILIATION_LOCK,
                        ttl_seconds=max(60, self._tick_seconds()),
                    ) as acquired:
                        if not acquired:
                            logger.info("Wata reconciliation tick skipped: Redis lock is held")
                        else:
                            started = time.monotonic()
                            await self.tick()
                            logger.info(
                                "metric worker_tick_duration_seconds=%.3f "
                                "worker=wata_reconciliation",
                                time.monotonic() - started,
                            )
            except Exception:
                logger.exception("Wata reconciliation worker tick failed")
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(self._stopped.wait(), timeout=self._tick_seconds())

    def stop(self) -> None:
        self._stopped.set()

    def _tick_seconds(self) -> int:
        return DEFAULT_WATA_RECONCILIATION_TICK_SECONDS

    def _grace_seconds(self) -> int:
        return DEFAULT_WATA_RECONCILIATION_GRACE_SECONDS

    def _batch_size(self) -> int:
        return DEFAULT_WATA_RECONCILIATION_BATCH_SIZE

    async def tick(self) -> None:
        async with self.session_factory() as session:
            payments = await wata_reconciliation_dal.list_candidates(
                session,
                limit=self._batch_size(),
                grace_seconds=self._grace_seconds(),
            )
            candidates = [detached_payment_snapshot(payment) for payment in payments]

        for candidate in candidates:
            try:
                if not self.wata_service.payment_link_expired_locally(
                    candidate,
                    grace_seconds=self._grace_seconds(),
                ):
                    await self._defer_candidate(candidate.payment_id)
                    continue
                resolved = await self._reconcile_candidate(candidate.payment_id)
            except Exception:
                await self._defer_candidate(candidate.payment_id)
                logger.exception("Failed to reconcile Wata payment %s", candidate.payment_id)
            else:
                if not resolved:
                    await self._defer_candidate(candidate.payment_id)

    async def _reconcile_candidate(self, payment_id: int) -> bool:
        async with self.session_factory() as session:
            payment = await payment_dal.get_payment_by_db_id(
                session,
                payment_id,
                fresh=True,
            )
            if payment is None:
                return True
            payment_snapshot = detached_payment_snapshot(payment)
            if not wata_reconciliation_dal.is_reconcilable_status(payment_snapshot.status):
                return True
            if not self.wata_service.payment_link_expired_locally(
                payment_snapshot,
                grace_seconds=self._grace_seconds(),
            ):
                return False
            await session.rollback()
            refreshed = await self.wata_service.refresh_payment_status(session, payment_snapshot)
            status = getattr(refreshed, "status", None)
            if isinstance(status, str) and status.strip():
                return not wata_reconciliation_dal.is_reconcilable_status(status)
            return False

    async def _defer_candidate(self, payment_id: int) -> None:
        try:
            async with self.session_factory() as session:
                await wata_reconciliation_dal.mark_reconciliation_checked(session, payment_id)
                await session.commit()
        except Exception:
            logger.exception("Failed to mark Wata payment %s as checked", payment_id)
