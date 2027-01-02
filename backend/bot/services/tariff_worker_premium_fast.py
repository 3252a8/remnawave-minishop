"""Fast re-check lane for premium squad limits.

The full tariff tick walks every active subscription and therefore runs on a slow
interval. Premium squads are access control, not a report: a subscription that is
about to exhaust its premium quota has to be re-checked far more often than the
full tick allows, otherwise the client keeps burning premium traffic until the
next full pass. This lane re-checks only the subscriptions that are close to the
premium limit (or already limited) so the extra panel load stays proportional to
the users that can actually cross the limit right now.
"""

import asyncio
import logging
from datetime import UTC, datetime
from itertools import batched
from typing import TYPE_CHECKING, Any, cast

from sqlalchemy import Select, and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from bot.infra.performance import performance_phase
from bot.services.family_premium_pool import READ_ONLY_PASS
from bot.services.panel_api_service import PanelApiService
from bot.services.panel_user_snapshot import panel_user_count_hint
from bot.services.subscription_service_impl.core import SubscriptionService
from bot.utils.traffic_reset import panel_last_traffic_reset_at, panel_traffic_stats
from config.settings import Settings
from config.traffic_strategy import canonical_traffic_limit_strategy
from db.dal.tariff_read_batch import clear_tariff_read_batch, prefetch_tariff_read_batch
from db.models import Subscription

from .tariff_worker_prefetch import BatchTariffs, PremiumPrefetchWorker, prefetch_premium_periods
from .tariff_worker_shared import (
    TARIFF_WORKER_BATCH_SIZE,
    TARIFF_WORKER_BULK_PANEL_FETCH_THRESHOLD,
    TARIFF_WORKER_PANEL_CONCURRENCY,
    canonical_subscriptions_per_panel_user,
    tracked_subscription_filter,
)
from .tariff_worker_squads import panel_active_squad_uuid_set, usable_fast_squads

logger = logging.getLogger(__name__)

# A fast tick is more frequent than a full pass. Only trade several waves of
# point reads for one small page, never a scan of a large shared panel.
_FAST_FETCH_THRESHOLD = 3 * TARIFF_WORKER_PANEL_CONCURRENCY
_FAST_MAX_USERS_PER_CANDIDATE = 16


class TariffWorkerPremiumFastMixin:
    settings: Settings
    panel_service: PanelApiService
    subscription_service: SubscriptionService
    _premium_node_usage_tick_cache: dict[
        tuple[str, str, str],
        dict[str, dict[Any, int]] | None,
    ]
    _premium_usage_batch_tick_cache: dict[Any, Any]
    _premium_usage_completion_tick: dict[Any, bool]
    _premium_usage_user_limit_hint: int

    if TYPE_CHECKING:

        def _is_trial_subscription(self, sub: Subscription) -> bool: ...
        def _trial_premium_tariff(self, sub: Subscription | None = None) -> Any | None: ...
        async def _sync_premium_squad_limit(
            self,
            session: AsyncSession,
            sub: Subscription,
            tariff: Any,
            now: datetime,
            *,
            panel_username: str | None = None,
            panel_user_dict: dict | None = None,
            panel_view: str = "unknown",
            fast_snapshot: bool = False,
        ) -> None: ...
        def _begin_premium_panel_batch(self) -> None: ...
        async def _finish_premium_panel_batch(self, session: AsyncSession) -> None: ...

    def premium_fast_tick_seconds(self) -> int:
        """Interval of the premium fast lane, or 0 when it is disabled."""
        fast_seconds = int(getattr(self.settings, "TARIFF_PREMIUM_FAST_TICK_SECONDS", 0) or 0)
        if fast_seconds <= 0:
            return 0
        full_seconds = max(1, int(self.settings.TARIFF_WORKER_TICK_SECONDS or 0))
        if fast_seconds >= full_seconds:
            return 0
        return fast_seconds

    async def _fast_panel_users(
        self, watched: list[tuple[Subscription, Any]]
    ) -> dict[str, dict[str, Any]] | None:
        threshold = int(
            getattr(
                self.settings,
                "TARIFF_WORKER_BULK_PANEL_FETCH_THRESHOLD",
                TARIFF_WORKER_BULK_PANEL_FETCH_THRESHOLD,
            )
            or 0
        )
        if threshold <= 0 or len(watched) < min(threshold, _FAST_FETCH_THRESHOLD):
            return None
        total = await panel_user_count_hint(self.panel_service)
        page_size = min(
            1000, int(getattr(self.settings, "PANEL_ALL_USERS_PAGE_SIZE", 1000) or 1000)
        )
        # A full offset page on 2.8 triggers a second request.
        if not 0 < total < page_size or total > len(watched) * _FAST_MAX_USERS_PER_CANDIDATE:
            return None
        try:
            users = await self.panel_service.get_single_page_panel_users()
        except Exception:
            logger.exception("TariffTrafficWorker: premium snapshot failed; using point reads")
            return None
        if not isinstance(users, list):
            return None
        unique: dict[str, dict[str, Any] | None] = {}
        for user in users:
            if isinstance(user, dict) and user.get("uuid"):
                ref = str(user["uuid"])
                unique[ref] = user if ref not in unique else None
        result = {}
        for sub, tariff in watched:
            ref = str(sub.panel_user_uuid)
            row = unique.get(ref)
            if row and self._fast_panel_row_matches(row, sub, tariff):
                result[ref] = row
        logger.info(
            "metric premium_fast_snapshot candidates=%s panel_users=%s matched=%s",
            len(watched),
            len(users),
            len(result),
        )
        return result

    def _fast_panel_row_matches(self, row: dict[str, Any], sub: Subscription, tariff: Any) -> bool:
        # A compact list can omit fields or disagree with the individual user.
        # Resolve drift and manual overrides before taking the subscription lock.
        if (
            not usable_fast_squads(row, str(sub.panel_user_uuid))
            or not str(row.get("username") or "").strip()
        ):
            return False
        if "externalSquadUuid" not in row or (row["externalSquadUuid"] or None) != (
            getattr(tariff, "external_squad_uuid", None) or None
        ):
            return False
        if getattr(
            tariff, "billing_model", None
        ) == "period" and self.subscription_service._premium_traffic_strategy_inherits_regular(
            sub, tariff=tariff
        ):
            strategy = canonical_traffic_limit_strategy(
                row.get("trafficLimitStrategy")
                or panel_traffic_stats(row).get("trafficLimitStrategy")
            )
            if strategy is None or (
                strategy != "NO_RESET" and panel_last_traffic_reset_at(row) is None
            ):
                return False
        expected = self.subscription_service._panel_squads_for_tariff(
            tariff, include_premium=not sub.premium_is_limited
        )
        return panel_active_squad_uuid_set(row)[1] == set(expected or ())

    async def premium_fast_tick(self, session: AsyncSession) -> None:
        now = datetime.now(UTC)
        # Request de-duplication is per tick; completed aggregate snapshots also
        # have a short cross-tick TTL matching Remnawave's aggregation cadence.
        self._premium_node_usage_tick_cache = {}
        self._premium_usage_batch_tick_cache.clear()
        self._premium_usage_completion_tick = {}
        subs = canonical_subscriptions_per_panel_user(
            list((await session.execute(self._premium_fast_candidates_query(now))).scalars()),
            logger=logger,
        )
        if not subs:
            return

        tariffs = BatchTariffs(self.settings)
        watched: list[tuple[Subscription, Any]] = []
        for sub in subs:
            tariff = self._premium_fast_tariff_for(sub, tariffs)
            if tariff is None or not getattr(tariff, "premium_squad_uuids", None):
                continue
            watched.append((sub, tariff))
        if not watched:
            return

        self._premium_usage_user_limit_hint = len(watched)

        semaphore = asyncio.Semaphore(TARIFF_WORKER_PANEL_CONCURRENCY)

        async def _fetch_panel(sub: Subscription) -> dict[str, Any]:
            if snapshot is not None and str(sub.panel_user_uuid) in snapshot:
                return snapshot[str(sub.panel_user_uuid)]
            async with semaphore:
                try:
                    data = await self.panel_service.get_user_by_uuid(
                        sub.panel_user_uuid,
                        log_response=False,
                        use_cache=snapshot is None,
                    )
                except Exception:
                    logger.exception(
                        "TariffTrafficWorker: premium fast tick failed to fetch panel user %s",
                        sub.panel_user_uuid,
                    )
                    return {}
            if not isinstance(data, dict):
                return {}
            if snapshot is not None and not usable_fast_squads(data, str(sub.panel_user_uuid)):
                return {}
            return data

        with performance_phase("panel_user_snapshot"):
            snapshot = await self._fast_panel_users(watched)
            panel_payloads = await asyncio.gather(*(_fetch_panel(sub) for sub, _ in watched))
        ready = [
            (sub, tariff, data)
            for (sub, tariff), data in zip(watched, panel_payloads, strict=True)
            if data
        ]
        if ready and isinstance(session, AsyncSession):
            # Fetch node aggregates before taking any subscription row locks.
            await prefetch_premium_periods(
                cast(PremiumPrefetchWorker, self),
                [sub for sub, _, _ in ready],
                [data for _, _, data in ready],
                now,
                tariffs,
                session,
            )
            session.info[READ_ONLY_PASS] = True
        self._begin_premium_panel_batch()
        synced = 0
        for chunk in batched(ready, TARIFF_WORKER_BATCH_SIZE):
            if isinstance(session, AsyncSession):
                current = await self._refresh_fast_candidates(
                    session, [sub for sub, _, _ in chunk], now
                )
                chunk = tuple(row for row in chunk if row[0].subscription_id in current)
                with performance_phase("entitlement_prefetch"):
                    await prefetch_tariff_read_batch(session, list(current.values()))
            try:
                for sub, tariff, panel_data in chunk:
                    from_list = snapshot is not None and str(sub.panel_user_uuid) in snapshot
                    await self._sync_premium_squad_limit(
                        session,
                        sub,
                        tariff,
                        now,
                        panel_username=panel_data.get("username"),
                        panel_user_dict=panel_data,
                        panel_view="list" if from_list else "full_fetch",
                        fast_snapshot=from_list,
                    )
                    synced += 1
            finally:
                clear_tariff_read_batch(session)
            if isinstance(session, AsyncSession):
                await session.flush()
        await self._finish_premium_panel_batch(session)
        logger.info(
            "metric premium_fast_tick_subscriptions candidates=%s synced=%s",
            len(watched),
            synced,
        )

    async def _refresh_fast_candidates(
        self, session: AsyncSession, subs: list[Subscription], now: datetime
    ) -> dict[int, Subscription]:
        # A purchase, reset or relink can finish during panel I/O. Refresh balances
        # under lock and discard snapshots whose owner, tariff or period changed.
        def identity(sub: Subscription) -> tuple[object, ...]:
            return (
                sub.panel_user_uuid,
                sub.user_id,
                sub.tariff_key,
                sub.period_start_at,
                sub.premium_period_start_at,
                sub.premium_is_limited,
            )

        before = {sub.subscription_id: identity(sub) for sub in subs}
        refreshed = await session.scalars(
            self._premium_fast_candidates_query(now)
            .limit(None)
            .order_by(None)
            .where(Subscription.subscription_id.in_(before))
            .order_by(Subscription.subscription_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        return {
            sub.subscription_id: sub
            for sub in refreshed
            if identity(sub) == before[sub.subscription_id]
        }

    def _premium_fast_candidates_query(self, now: datetime) -> Select[Subscription]:
        watch_percent = self._premium_fast_watch_percent()
        premium_limit_bytes = (
            func.coalesce(Subscription.premium_baseline_bytes, 0)
            + func.coalesce(Subscription.premium_topup_balance_bytes, 0)
            + func.coalesce(Subscription.premium_topup_used_bytes, 0)
            + func.coalesce(Subscription.premium_bonus_bytes, 0)
        )
        near_premium_limit = and_(
            premium_limit_bytes > 0,
            func.coalesce(Subscription.premium_used_bytes, 0) * 100
            >= watch_percent * premium_limit_bytes,
        )
        tracked_subscriptions_filter = tracked_subscription_filter()
        query = (
            select(Subscription)
            .where(
                Subscription.is_active.is_(True),
                Subscription.suspended_at.is_(None),
                Subscription.end_date > now,
                Subscription.premium_unlimited_override.is_(False),
                tracked_subscriptions_filter,
                or_(Subscription.premium_is_limited.is_(True), near_premium_limit),
            )
            # Heaviest premium users first: they are the ones that can overshoot the
            # quota before the next tick when the batch cap truncates the lane.
            .order_by(
                func.coalesce(Subscription.premium_used_bytes, 0).desc(),
                Subscription.subscription_id.asc(),
            )
        )
        batch_limit = int(getattr(self.settings, "TARIFF_PREMIUM_FAST_BATCH_LIMIT", 0) or 0)
        if batch_limit > 0:
            query = query.limit(batch_limit)
        return query

    def _premium_fast_watch_percent(self) -> int:
        percent = int(getattr(self.settings, "TARIFF_PREMIUM_FAST_WATCH_PERCENT", 80) or 0)
        return min(100, max(0, percent))

    def _premium_fast_tariff_for(self, sub: Subscription, tariffs: BatchTariffs) -> Any | None:
        if not getattr(sub, "tariff_key", None):
            if not self._is_trial_subscription(sub):
                return None
            return self._trial_premium_tariff(sub)
        try:
            return tariffs.for_subscription(sub)
        except Exception:
            return None
