"""Exercise the actual panel adapters and premium decisions without a network or database."""

import time
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, Mock, patch

from sqlalchemy.ext.asyncio import AsyncSession

from bot.services.panel_api_compat import PanelApiCompatibility
from bot.services.panel_api_service import PanelApiService
from bot.services.subscription_service_impl.core import SubscriptionService
from bot.services.tariff_worker import TariffTrafficWorker
from config.tariffs_config import Tariff
from db.dal import tariff_dal, user_panel_squad_override_dal
from tests.support.settings_stub import settings_stub

GIB = 1024**3


def _row(uid, *, limited=False):
    return {
        "id": uid,
        "username": f"user-{uid}",
        "activeInternalSquads": [{"uuid": "regular"}] + ([] if limited else [{"uuid": "premium"}]),
        "externalSquadUuid": None,
        "trafficLimitStrategy": "MONTH",
        "lastTrafficResetAt": datetime.now(UTC)
        .replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        .isoformat(),
    }


class PremiumFastSnapshotTests(IsolatedAsyncioTestCase):
    def worker(self, count, *, total=448, threshold=50, version="3.4.5"):
        tariff = Tariff(
            key="plan",
            billing_model="period",
            monthly_gb=100,
            prices={"rub": {"1": 100}},
            enabled_periods=[1],
            squad_uuids=["regular"],
            premium_squad_uuids=["premium"],
            premium_monthly_gb=10,
        )
        settings = settings_stub(
            PANEL_API_URL="https://panel.example.test/api",
            TARIFF_WORKER_BULK_PANEL_FETCH_THRESHOLD=threshold,
            PANEL_ALL_USERS_PAGE_SIZE=1000,
            PANEL_USER_CACHE_TTL_SECONDS=0,
            PANEL_ALL_USERS_PAGE_DELAY_SECONDS=0,
            tariffs_config=SimpleNamespace(require_configured=lambda key: tariff),
        )
        panel = PanelApiService(settings)
        panel._panel_api_compatibility = PanelApiCompatibility.from_metadata(
            {"response": {"version": version}}
        )
        panel._panel_api_compatibility_detected_at = time.monotonic()
        panel.remember_panel_user_count(total)
        panel._request = AsyncMock()
        worker = TariffTrafficWorker(settings, Mock(), panel, SubscriptionService(settings, panel))
        subs = [
            SimpleNamespace(
                subscription_id=uid,
                user_id=uid,
                panel_user_uuid=str(uid),
                tariff_key="plan",
                premium_baseline_bytes=10 * GIB,
                premium_topup_balance_bytes=0,
                premium_topup_used_bytes=0,
                premium_used_bytes=9 * GIB,
                premium_is_limited=False,
                premium_period_start_at=datetime.now(UTC).replace(day=1),
                period_start_at=None,
                premium_unlimited_override=False,
                premium_bonus_bytes=0,
            )
            for uid in range(1, count + 1)
        ]
        session = AsyncMock()
        session.execute.return_value = SimpleNamespace(scalars=lambda: iter(subs))
        return worker, panel, subs, session

    async def test_one_uncached_stream_replaces_point_reads_for_a_small_panel(self):
        for count in (41, 42):
            for enabled in (False, True):
                with self.subTest(count=count, bulk=enabled):
                    worker, panel, _, session = self.worker(count, threshold=50 if enabled else 0)
                    worker._sync_premium_squad_limit = AsyncMock()
                    panel._all_users_cache.remember_local("page_size:1000", [])

                    async def request(method, endpoint, **kwargs):
                        if endpoint == "/users/stream":
                            return {"response": {"users": [_row(i) for i in range(1, 449)]}}
                        return {"response": _row(int(endpoint.split("/")[-1]))}

                    panel._request.side_effect = request
                    await worker.premium_fast_tick(session)
                    self.assertEqual(panel._request.await_count, 1 if enabled else count)
                    calls = worker._sync_premium_squad_limit.await_args_list
                    self.assertEqual(len(calls), count)
                    for call in calls:
                        self.assertEqual(
                            call.kwargs["panel_view"], "list" if enabled else "full_fetch"
                        )
                        self.assertEqual(
                            call.kwargs["panel_user_dict"]["uuid"], call.args[1].panel_user_uuid
                        )

    async def test_unknown_sparse_or_multipage_panels_and_small_batches_stay_pointwise(self):
        for count, total in ((42, 0), (42, 900), (42, 100000), (100, 1000), (29, 448)):
            with self.subTest(count=count, total=total):
                worker, panel, _, session = self.worker(count, total=total)
                panel.get_system_stats = AsyncMock(return_value=None)
                panel.get_user_by_uuid = AsyncMock(return_value=None)
                await worker.premium_fast_tick(session)
                panel._request.assert_not_awaited()
                self.assertEqual(panel.get_user_by_uuid.await_count, count)

    async def test_stale_size_hint_never_follows_a_cursor_or_applies_the_partial_page(self):
        worker, panel, _, session = self.worker(2, total=2, threshold=1)
        worker._sync_premium_squad_limit = AsyncMock()
        panel._request.return_value = {"response": {"users": [_row(1)], "nextCursor": "more"}}
        panel.get_user_by_uuid = AsyncMock(return_value=None)
        await worker.premium_fast_tick(session)
        panel._request.assert_awaited_once()
        self.assertEqual(panel.get_user_by_uuid.await_count, 2)
        worker._sync_premium_squad_limit.assert_not_awaited()

    async def test_changed_ownership_or_period_skips_stale_panel_results_under_lock(self):
        worker, _, subs, session = self.worker(5)

        async def refresh(statement):
            self.assertTrue(statement.get_execution_options()["populate_existing"])
            self.assertIn("FOR UPDATE", str(statement))
            subs[0].user_id += 20
            subs[1].panel_user_uuid = "moved"
            subs[2].premium_period_start_at = None
            subs[4].premium_is_limited = True
            return subs

        session.scalars = AsyncMock(side_effect=refresh)
        self.assertEqual(
            await worker._refresh_fast_candidates(session, subs, datetime.now(UTC)), {4: subs[3]}
        )

    async def test_incompatible_ids_and_missing_monthly_reset_require_point_reads(self):
        worker, panel, subs, _ = self.worker(1, total=1, threshold=1)
        tariff = worker.settings.tariffs_config.require_configured("plan")
        for row in ({**_row(2), "uuid": "1"}, {**_row(1), "lastTrafficResetAt": None}):
            panel._request.return_value = {"response": {"users": [row]}}
            self.assertEqual(await worker._fast_panel_users([(subs[0], tariff)]), {})
        _, legacy, _, _ = self.worker(1, total=1, threshold=1, version="2.8.1")
        legacy._request.return_value = {"response": {"users": [_row(1)]}}
        self.assertEqual(await legacy.get_single_page_panel_users(), [])

    async def test_legacy_offset_fallback_preserves_uuid(self):
        worker, panel, subs, session = self.worker(1, total=1, threshold=1, version="2.8.1")
        worker._sync_premium_squad_limit = AsyncMock()
        ref = "cbd380c7-41e6-4402-8176-81922d84a0d4"
        subs[0].panel_user_uuid = ref

        async def request(method, endpoint, **kwargs):
            if endpoint == "/users/stream":
                return {"error": True, "status_code": 404}
            return {"response": {"users": [{**_row(7), "uuid": ref}]}}

        panel._request.side_effect = request
        await worker.premium_fast_tick(session)
        self.assertEqual(panel._request.await_args.args[1], "/users")
        call = worker._sync_premium_squad_limit.await_args
        self.assertEqual(call.kwargs["panel_user_dict"]["uuid"], ref)
        self.assertEqual(call.kwargs["panel_view"], "list")
        worker.settings.PANEL_ALL_USERS_PAGE_SIZE = 2
        panel._request.reset_mock(side_effect=True)
        panel._request.return_value = {"response": {"users": [_row(1), _row(2)]}}
        self.assertIsNone(await panel.get_single_page_panel_users())
        panel._request.assert_awaited_once()

    async def test_ambiguous_incomplete_or_drifting_rows_use_independent_user_reads(self):
        worker, panel, _, session = self.worker(8, total=8, threshold=1)
        worker._sync_premium_squad_limit = AsyncMock()
        panel._request.return_value = {
            "response": {
                "users": [
                    _row(1),
                    _row(2),
                    _row(2),
                    {**_row(3), "activeInternalSquads": [{}]},
                    {**_row(4), "trafficLimitStrategy": None},
                    {**_row(5), "externalSquadUuid": "manual"},
                    _row(6, limited=True),
                ]
            }
        }

        async def lookup(ref, *, use_cache, **kwargs):
            self.assertFalse(use_cache)
            if ref == "7":
                return None
            return {**_row(int(ref)), "uuid": "other" if ref == "8" else ref}

        panel.get_user_by_uuid = AsyncMock(side_effect=lookup)
        await worker.premium_fast_tick(session)
        self.assertEqual(panel.get_user_by_uuid.await_count, 7)
        calls = worker._sync_premium_squad_limit.await_args_list
        self.assertEqual([call.args[1].user_id for call in calls], list(range(1, 7)))
        self.assertEqual(
            [call.kwargs["panel_view"] for call in calls], ["list"] + ["full_fetch"] * 5
        )

    async def test_failed_snapshot_preserves_point_read_and_skips_unavailable_users(self):
        worker, panel, _, session = self.worker(2, total=2, threshold=1)
        worker._sync_premium_squad_limit = AsyncMock()
        panel.get_single_page_panel_users = AsyncMock(side_effect=TimeoutError())
        panel.get_user_by_uuid = AsyncMock(side_effect=[{"uuid": "1"}, TimeoutError()])
        await worker.premium_fast_tick(session)
        self.assertEqual(panel.get_user_by_uuid.await_count, 2)
        worker._sync_premium_squad_limit.assert_awaited_once()
        self.assertEqual(
            worker._sync_premium_squad_limit.await_args.kwargs["panel_view"], "full_fetch"
        )

    async def test_manual_override_is_not_rewritten_based_on_list_when_confirmation_fails(self):
        worker, panel, subs, _ = self.worker(1, total=1, threshold=1)
        sub = subs[0]
        now = datetime.now(UTC)
        sub.premium_period_start_at = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        tariff = worker.settings.tariffs_config.require_configured("plan")
        worker._premium_node_uuids_for_tariff = AsyncMock(return_value=["node"])
        worker._premium_usage_for_user = AsyncMock(return_value=9 * GIB)
        worker._premium_topup_ledger_total = AsyncMock(return_value=0)
        panel.get_user_by_uuid = AsyncMock(return_value=None)
        service = worker.subscription_service
        service.deactivate_panel_managed_internal_overrides = AsyncMock()
        service.build_effective_panel_squad_fields = AsyncMock()
        with (
            patch.object(
                tariff_dal,
                "get_active_flexible_traffic_limits",
                return_value={"premium_traffic": 10 * GIB},
            ),
            patch.object(
                user_panel_squad_override_dal, "get_active_overrides", return_value=[Mock()]
            ) as overrides,
        ):
            await worker._sync_premium_squad_limit(
                AsyncMock(spec=AsyncSession),
                sub,
                tariff,
                now,
                panel_user_dict={**_row(1), "uuid": "1"},
                panel_view="list",
                fast_snapshot=True,
            )
        overrides.assert_awaited_once()
        panel.get_user_by_uuid.assert_awaited_once_with("1", log_response=False, use_cache=False)
        service.deactivate_panel_managed_internal_overrides.assert_not_awaited()
        service.build_effective_panel_squad_fields.assert_not_awaited()

    async def test_confirm_transitions_before_mutating_squads_or_dropping_connections(self):
        for limiting, confirmed in ((True, True), (False, True), (True, False), (False, False)):
            with self.subTest(limiting=limiting, confirmed=confirmed):
                worker, panel, subs, session = self.worker(1, total=1, threshold=1)
                sub = subs[0]
                sub.premium_is_limited = not limiting
                sub.premium_used_bytes = (9 if limiting else 10) * GIB
                previous = _row(1, limited=not limiting)
                panel._request.side_effect = [
                    {"response": {"users": [previous]}},
                    {"response": previous if confirmed else {"id": 1}},
                ]
                desired = ["regular"] if limiting else ["premium", "regular"]
                worker._remember_premium_squad_match(("1", tuple(desired)))
                worker._premium_node_uuids_for_tariff = AsyncMock(return_value=["node"])
                worker._premium_usage_for_user = AsyncMock(
                    return_value=(10 if limiting else 9) * GIB
                )
                worker._premium_usage_by_node = AsyncMock(return_value={"node": 10 * GIB})
                worker._maybe_warn_premium_squad_limit = AsyncMock()
                worker._maybe_send_premium_reset_notice = AsyncMock()
                panel.update_users_internal_squads_exact = AsyncMock(return_value=True)
                panel.drop_users_connections = AsyncMock(return_value=True)
                await worker.premium_fast_tick(session)
                self.assertEqual(
                    [call.args[1] for call in panel._request.await_args_list],
                    ["/users/stream", "/users/1"],
                )
                self.assertEqual(sub.premium_is_limited, limiting if confirmed else not limiting)
                if confirmed:
                    panel.update_users_internal_squads_exact.assert_awaited_once_with(
                        ["1"], desired
                    )
                else:
                    panel.update_users_internal_squads_exact.assert_not_awaited()
                if confirmed and limiting:
                    panel.drop_users_connections.assert_awaited_once_with(["1"], ["node"])
                else:
                    panel.drop_users_connections.assert_not_awaited()
