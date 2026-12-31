import asyncio
import json
import unittest
from types import SimpleNamespace
from typing import cast
from unittest.mock import AsyncMock, patch

from aiohttp import web

import bot.app.web.subscription_webapp  # noqa: F401
from bot.app.web.admin_api_impl import stats as stats_module
from bot.app.web.admin_api_impl.schemas import AdminStatsOut


class AdminStatsSerializationTests(unittest.IsolatedAsyncioTestCase):
    async def test_plan_groups_preserve_required_nulls_in_actual_route_response(self) -> None:
        payload = {
            "users": {"active_subscriptions": 3},
            "financial": {},
            "panel_sync": {"status": "never_run", "users_processed": 0, "subscriptions_synced": 0},
            "recent_payments": [],
            "active_tariff_counts": [
                {"is_trial": True, "tariff_key": None, "active_users": 1},
                {"is_trial": False, "tariff_key": None, "active_users": 1},
                {"is_trial": False, "tariff_key": "removed", "active_users": 1},
            ],
        }
        settings = SimpleNamespace(tariffs_config=None, MAINTENANCE_MODE_ENABLED=True)
        with (
            patch.object(stats_module, "_require_admin_user_id", return_value=42),
            patch.object(stats_module, "get_settings", return_value=settings),
            patch.object(stats_module, "get_session_factory", return_value=object()),
            patch.object(stats_module, "_load_admin_db_stats", AsyncMock(return_value=payload)),
            patch.object(stats_module, "get_panel_service", return_value=None),
            patch.object(stats_module, "get_queue_manager", return_value=None),
            patch.object(
                stats_module, "default_payment_currency_code_for_settings", return_value="USD"
            ),
        ):
            request = cast(web.Request, SimpleNamespace(query={}))
            response = await stats_module.admin_stats_route(request)
            settings.MAINTENANCE_MODE_ENABLED = False
            disabled_response = await stats_module.admin_stats_route(request)
            panel_disabled = await stats_module.admin_panel_stats_route(request)
            panel_data = {"system": {"users": {"totalUsers": 3}}}
            with (
                patch.object(stats_module, "get_panel_service", return_value=object()) as get_panel,
                patch.object(
                    stats_module, "_load_admin_panel_stats", AsyncMock(return_value=panel_data)
                ),
            ):
                local_request = cast(web.Request, SimpleNamespace(query={"include_panel": "false"}))
                local_response = await stats_module.admin_stats_route(local_request)
                get_panel.assert_not_called()
                with patch.object(stats_module, "get_session_factory") as get_db:
                    panel_response = await stats_module.admin_panel_stats_route(request)
                    get_db.assert_not_called()
                combined_response = await stats_module.admin_stats_route(request)
        local = json.loads(local_response.text or "{}")
        self.assertNotIn("panel", local)
        self.assertEqual(json.loads(panel_disabled.text or "{}"), {"ok": True, "panel": None})
        self.assertEqual(json.loads(panel_response.text or "{}"), {"ok": True, "panel": panel_data})
        self.assertEqual(json.loads(combined_response.text or "{}"), {**local, "panel": panel_data})
        self.assertEqual(response.status, 200)
        body = json.loads(response.text or "{}")
        self.assertTrue(body["ok"])
        self.assertIs(body["manual_maintenance_enabled"], True)
        self.assertIs(
            json.loads(disabled_response.text or "{}")["manual_maintenance_enabled"], False
        )
        self.assertNotIn("panel", body)
        self.assertNotIn("queue", body)
        self.assertNotIn("last_sync_time", body["panel_sync"])
        groups = {row["kind"]: row for row in body["active_tariffs"]}
        self.assertEqual(set(groups), {"tariff", "trial", "unassigned"})
        for kind in ("trial", "unassigned"):
            self.assertIn("tariff_key", groups[kind])
            self.assertIsNone(groups[kind]["tariff_key"])
        self.assertEqual(groups["tariff"]["tariff_key"], "removed")
        for group in groups.values():
            self.assertIn("is_enabled", group)
            self.assertIsNone(group["is_enabled"])
        validated = AdminStatsOut.model_validate(body)
        self.assertEqual(sum(row.active_users for row in validated.active_tariffs), 3)


class AdminPanelStatsCacheTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        stats_module._ADMIN_PANEL_STATS_CACHES.clear()
        stats_module._ADMIN_DB_STATS_CACHES.clear()

    async def asyncTearDown(self):
        stats_module._ADMIN_PANEL_STATS_CACHES.clear()
        stats_module._ADMIN_DB_STATS_CACHES.clear()

    def _settings(self):
        return SimpleNamespace(
            ADMIN_PANEL_STATS_CACHE_TTL_SECONDS=15,
            REDIS_URL="redis://redis:6379/0",
            REDIS_KEY_PREFIX="shop",
        )

    def _panel_service(self):
        return SimpleNamespace(
            get_system_stats=AsyncMock(return_value={"users": {"totalUsers": 10}}),
            get_bandwidth_stats=AsyncMock(return_value={"current": 123}),
            get_nodes_statistics=AsyncMock(return_value={"nodes": []}),
            get_nodes_bandwidth_usage=AsyncMock(return_value={"topNodes": []}),
            get_nodes_online_lookups=AsyncMock(return_value={"byUuid": {}, "byName": {}}),
        )

    async def test_admin_panel_stats_are_cached_between_requests(self):
        settings = self._settings()
        panel_service = self._panel_service()
        cache_store = {}

        async def fake_get(_settings, key, *, bulk_json=False):
            return cache_store.get(key)

        async def fake_set(_settings, key, value, ttl, *, bulk_json=False):
            cache_store[key] = value

        with (
            patch("bot.infra.redis.cache_get_json", fake_get),
            patch("bot.infra.redis.cache_set_json", fake_set),
        ):
            first = await stats_module._load_admin_panel_stats(None, settings, panel_service)
            second = await stats_module._load_admin_panel_stats(None, settings, panel_service)

        self.assertEqual(first, second)
        panel_service.get_system_stats.assert_awaited_once()
        panel_service.get_bandwidth_stats.assert_awaited_once()
        panel_service.get_nodes_statistics.assert_awaited_once()
        panel_service.get_nodes_bandwidth_usage.assert_awaited_once()
        panel_service.get_nodes_online_lookups.assert_awaited_once()


class AdminDbStatsCacheTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        stats_module._ADMIN_DB_STATS_CACHES.clear()

    async def asyncTearDown(self):
        stats_module._ADMIN_DB_STATS_CACHES.clear()

    def _settings(self):
        return SimpleNamespace(
            ADMIN_DB_STATS_CACHE_TTL_SECONDS=15,
            REDIS_URL="redis://redis:6379/0",
            REDIS_KEY_PREFIX="shop",
        )

    class _SessionFactory:
        def __call__(self):
            return self

        async def __aenter__(self):
            return SimpleNamespace()

        async def __aexit__(self, exc_type, exc, tb):
            return None

    async def test_admin_db_stats_are_cached_between_requests(self):
        settings = self._settings()
        cache_store = {}

        async def fake_get(_settings, key, *, bulk_json=False):
            return cache_store.get(key)

        async def fake_set(_settings, key, value, ttl, *, bulk_json=False):
            cache_store[key] = value

        user_stats = AsyncMock(
            return_value={
                "total_users": 10,
                "banned_users": 1,
                "active_today": 2,
                "active_subscriptions": 8,
                "paid_subscriptions": 7,
                "trial_users": 1,
                "free_subscription_users": 0,
                "inactive_users": 2,
                "expired_subscription_users": 1,
                "referral_users": 3,
            }
        )
        financial_stats = AsyncMock(
            return_value={
                "today_revenue": 1.0,
                "week_revenue": 2.0,
                "month_revenue": 3.0,
                "all_time_revenue": 4.0,
                "today_payments_count": 1,
                "daily_series": [],
            }
        )
        sync_status = AsyncMock(
            return_value=SimpleNamespace(
                status="success",
                last_sync_time=None,
                details=None,
                users_processed_from_panel=10,
                subscriptions_synced=7,
            )
        )
        recent_payments = AsyncMock(
            return_value=[
                SimpleNamespace(
                    payment_id=1,
                    user_id=10,
                    provider="test",
                    provider_payment_id="provider-1",
                    amount=123.45,
                    currency="RUB",
                    status="succeeded",
                    description="Test payment",
                    subscription_duration_months=1,
                    sale_mode=None,
                    tariff_key=None,
                    purchased_gb=None,
                    purchased_hwid_devices=None,
                    created_at=None,
                )
            ]
        )

        with (
            patch("bot.infra.redis.cache_get_json", fake_get),
            patch("bot.infra.redis.cache_set_json", fake_set),
            patch.object(
                stats_module, "load_reporting_fee_rates", AsyncMock(return_value={})
            ) as fees,
            patch.object(stats_module.user_dal, "get_enhanced_user_statistics", user_stats),
            patch.object(
                stats_module.user_subscription_plans,
                "get_active_subscription_plan_counts",
                AsyncMock(return_value=[]),
            ),
            patch.object(stats_module.payment_dal, "get_financial_statistics", financial_stats),
            patch.object(
                stats_module, "get_active_subscription_mrr", AsyncMock(return_value=100)
            ) as subscription_mrr,
            patch.object(stats_module, "audience_history", AsyncMock(return_value=[])),
            patch.object(stats_module, "active_source_counts", AsyncMock(return_value={"self": 1})),
            patch.object(stats_module, "read_forecast", AsyncMock(return_value=None)),
            patch.object(stats_module.panel_sync_dal, "get_panel_sync_status", sync_status),
            patch.object(
                stats_module.payment_dal,
                "get_recent_payment_logs_with_user",
                recent_payments,
            ),
            patch.object(stats_module, "load_user_briefs", AsyncMock(return_value={})),
        ):
            factory = self._SessionFactory()
            first, concurrent = await asyncio.gather(
                stats_module._load_admin_db_stats(settings, factory, "RUB"),
                stats_module._load_admin_db_stats(settings, factory, "RUB"),
            )
            self.assertEqual(first, concurrent)
            fees.assert_awaited_once()
            second = await stats_module._load_admin_db_stats(settings, factory, "RUB")
            self.assertEqual(fees.await_count, 2)
            financial_stats.assert_awaited_once()
            fees.return_value = {"provider": {"card": 2.5}}
            await stats_module._load_admin_db_stats(settings, factory, "RUB")
            self.assertEqual(financial_stats.await_count, 2)
            self.assertEqual(
                financial_stats.await_args.kwargs["provider_fee_rates"], fees.return_value
            )

        self.assertEqual(first, second)
        self.assertEqual(first["recent_payments"][0]["payment_id"], 1)
        self.assertEqual(first["subscription_mrr"], 100)
        self.assertEqual(user_stats.await_count, 2)
        self.assertEqual(subscription_mrr.await_count, 2)
        self.assertEqual(sync_status.await_count, 2)
        self.assertEqual(recent_payments.await_count, 2)


if __name__ == "__main__":
    unittest.main()
