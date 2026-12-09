import json
import tempfile
import unittest
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from bot.services.panel_api_service import PanelApiService
from bot.services.subscription_service_impl.core import SubscriptionService
from bot.services.subscription_service_impl.tariff_change_quote import (
    build_tariff_change_quote_snapshot,
)
from config.settings import Settings


def _tariffs_payload() -> dict:
    return {
        "default_tariff": "basic",
        "tariffs": [
            {
                "key": "basic",
                "names": {"en": "Basic"},
                "descriptions": {"en": "Basic"},
                "squad_uuids": ["basic"],
                "billing_model": "period",
                "monthly_gb": 100,
                "prices_rub": {"1": 100},
                "enabled_periods": [1],
                "hwid_device_limit": 3,
                "enabled": True,
            },
            {
                "key": "pro",
                "names": {"en": "Pro"},
                "descriptions": {"en": "Pro"},
                "squad_uuids": ["pro"],
                "billing_model": "period",
                "monthly_gb": 200,
                "prices_rub": {"1": 200},
                "enabled_periods": [1],
                "hwid_device_limit": 5,
                "enabled": True,
            },
        ],
    }


def _settings(tmpdir: str) -> Settings:
    return _settings_from_payload(_tariffs_payload(), tmpdir)


def _settings_from_payload(payload: dict, tmpdir: str) -> Settings:
    config_path = Path(tmpdir) / "tariffs.json"
    config_path.write_text(json.dumps(payload), encoding="utf-8")
    return Settings(
        _env_file=None,
        BOT_TOKEN="token",
        POSTGRES_USER="u",
        POSTGRES_PASSWORD="p",
        TARIFFS_CONFIG_PATH=str(config_path),
    )


async def _echo_panel_entitlement(panel_uuid, payload, *_args, **_kwargs):
    return {**payload, "uuid": panel_uuid}


def _service(settings: Settings) -> SubscriptionService:
    panel = AsyncMock(spec=PanelApiService)
    persisted: dict = {}

    async def update(panel_uuid, payload, *_args, **_kwargs):
        persisted.update(await _echo_panel_entitlement(panel_uuid, payload))
        return dict(persisted)

    async def get_user(_panel_uuid, *_args, **_kwargs):
        return dict(persisted) if persisted else None

    panel.update_user_details_on_panel = AsyncMock(side_effect=update)
    panel.get_user_by_uuid = AsyncMock(side_effect=get_user)
    return SubscriptionService(settings, panel)


class HwidTariffSwitchConversionTests(unittest.IsolatedAsyncioTestCase):
    async def test_hwid_remaining_rub_value_is_converted_to_target_tariff_days(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            settings = _settings(tmpdir)
            service = _service(settings)
            now = datetime(2099, 1, 15, tzinfo=UTC)
            sub = SimpleNamespace(subscription_id=11)

            with patch(
                "bot.services.subscription_service_impl.tariffs.tariff_dal.get_hwid_device_value_entries",
                AsyncMock(
                    return_value=[
                        {
                            "purchase_id": 7,
                            "purchased_devices": 1,
                            "valid_from": now - timedelta(days=15),
                            "valid_until": now + timedelta(days=15),
                            "created_at": now - timedelta(days=15),
                            "amount": 100,
                            "currency": "RUB",
                        }
                    ]
                ),
            ):
                credit = await service._hwid_conversion_credit(
                    AsyncMock(),
                    sub,
                    at=now,
                )

        self.assertEqual(credit["purchase_ids"], [7])
        self.assertAlmostEqual(credit["value_rub"], 50)

    async def test_switch_expires_converted_hwid_purchases_and_audits_value(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            settings = _settings(tmpdir)
            service = _service(settings)
            user = SimpleNamespace(
                user_id=42,
                telegram_id=42,
                panel_user_uuid="panel-user",
                email=None,
                username="u",
                first_name="U",
                last_name="L",
            )
            sub = SimpleNamespace(
                subscription_id=11,
                user_id=42,
                panel_user_uuid="panel-user",
                panel_subscription_uuid="panel-sub",
                tariff_key="basic",
                start_date=datetime(2099, 1, 1, tzinfo=UTC),
                end_date=datetime(2099, 2, 1, tzinfo=UTC),
                effective_monthly_price_rub=100,
                premium_topup_balance_bytes=0,
                premium_topup_used_bytes=0,
                premium_used_bytes=0,
                topup_balance_bytes=0,
                regular_bonus_bytes=0,
                regular_unlimited_override=False,
                traffic_used_bytes=0,
                extra_hwid_devices=1,
                hwid_device_limit=3,
            )
            updated = SimpleNamespace(**{**sub.__dict__, "tariff_key": "pro"})
            updated.hwid_device_limit = 5
            updated.extra_hwid_devices = 0
            updated.traffic_limit_bytes = 200 * (1024**3)
            updated.premium_is_limited = False
            updated.effective_monthly_price_rub = 200

            with (
                patch(
                    "bot.services.subscription_service_impl.lifecycle.user_dal.get_user_by_id",
                    AsyncMock(return_value=user),
                ),
                patch(
                    "bot.services.subscription_service_impl.lifecycle.subscription_dal.get_active_subscription_by_user_id",
                    AsyncMock(return_value=sub),
                ),
                patch.object(
                    service,
                    "calculate_tariff_switch_options_with_hwid",
                    AsyncMock(
                        return_value={
                            "mode": "period_to_period",
                            "remaining_days": 20,
                            "recalc_days": 25,
                            "paid_diff_rub": 0,
                            "target_monthly_rub": 200,
                            "converted_hwid_value_rub": 50,
                            "converted_hwid_days": 7,
                            "convertible_hwid_purchase_ids": [7],
                        }
                    ),
                ),
                patch(
                    "bot.services.subscription_service_impl.lifecycle.tariff_dal.expire_hwid_device_purchases",
                    AsyncMock(return_value=1),
                ) as expire_purchases,
                patch(
                    "bot.services.subscription_service_impl.lifecycle.tariff_dal.sum_active_hwid_devices",
                    AsyncMock(return_value=0),
                ),
                patch(
                    "bot.services.subscription_service_impl.lifecycle.subscription_dal.update_subscription",
                    AsyncMock(return_value=updated),
                ),
                patch(
                    "bot.services.subscription_service_impl.lifecycle.subscription_dal.deactivate_other_active_subscriptions",
                    AsyncMock(),
                ),
                patch(
                    "bot.services.subscription_service_impl.lifecycle.tariff_dal.create_tariff_change",
                    AsyncMock(),
                ) as create_change,
            ):
                result = await service.switch_tariff_without_payment(
                    AsyncMock(),
                    user_id=42,
                    target_tariff_key="pro",
                    mode="recalc_days",
                )

        self.assertEqual(result["tariff_key"], "pro")
        expire_purchases.assert_awaited_once()
        change_payload = create_change.await_args.args[1]
        self.assertEqual(change_payload["converted_hwid_value_rub"], 50)
        self.assertEqual(change_payload["converted_hwid_days"], 7)

    async def test_recalculated_term_moves_the_accrual_reservation_with_it(self):
        end = datetime(2099, 2, 1, tzinfo=UTC)
        # An applied accrual leaves its target at the old end; a pending one keeps
        # only the days it reserved beyond that end.
        for reserved, pending_days in ((end, None), (end + timedelta(days=5), 5)):
            with self.subTest(reserved=reserved), tempfile.TemporaryDirectory() as tmpdir:
                service = _service(_settings(tmpdir))
                user = SimpleNamespace(
                    user_id=42,
                    telegram_id=42,
                    panel_user_uuid="panel-user",
                    email=None,
                    username="u",
                    first_name="U",
                    last_name="L",
                    period_accrual_reserved_until=reserved,
                )
                sub = SimpleNamespace(
                    subscription_id=11,
                    user_id=42,
                    panel_user_uuid="panel-user",
                    panel_subscription_uuid="panel-sub",
                    tariff_key="basic",
                    start_date=datetime(2099, 1, 1, tzinfo=UTC),
                    end_date=end,
                    effective_monthly_price_rub=100,
                    premium_topup_balance_bytes=0,
                    premium_topup_used_bytes=0,
                    premium_used_bytes=0,
                    topup_balance_bytes=0,
                    regular_bonus_bytes=0,
                    regular_unlimited_override=False,
                    traffic_used_bytes=0,
                    extra_hwid_devices=0,
                    hwid_device_limit=3,
                )

                async def update_subscription(_session, _subscription_id, data, sub=sub):
                    return SimpleNamespace(**{**sub.__dict__, **data, "premium_is_limited": False})

                with (
                    patch(
                        "bot.services.subscription_service_impl.lifecycle.user_dal.get_user_by_id",
                        AsyncMock(return_value=user),
                    ),
                    patch(
                        "bot.services.subscription_service_impl.lifecycle.user_dal.lock_user_by_id",
                        AsyncMock(return_value=user),
                    ) as lock_user,
                    patch(
                        "bot.services.subscription_service_impl.lifecycle.subscription_dal.get_active_subscription_by_user_id",
                        AsyncMock(return_value=sub),
                    ),
                    patch.object(
                        service,
                        "calculate_tariff_switch_options_with_hwid",
                        AsyncMock(
                            return_value={
                                "mode": "period_to_period",
                                "remaining_days": 20,
                                "recalc_days": 10,
                                "paid_diff_rub": 0,
                                "convertible_hwid_purchase_ids": [],
                            }
                        ),
                    ),
                    patch(
                        "bot.services.subscription_service_impl.lifecycle.tariff_dal.sum_active_hwid_devices",
                        AsyncMock(return_value=0),
                    ),
                    patch(
                        "bot.services.subscription_service_impl.lifecycle.subscription_dal.update_subscription",
                        AsyncMock(side_effect=update_subscription),
                    ) as update_sub,
                    patch(
                        "bot.services.subscription_service_impl.lifecycle.subscription_dal.deactivate_other_active_subscriptions",
                        AsyncMock(),
                    ),
                    patch(
                        "bot.services.subscription_service_impl.lifecycle.tariff_dal.create_tariff_change",
                        AsyncMock(),
                    ),
                ):
                    result = await service.switch_tariff_without_payment(
                        AsyncMock(),
                        user_id=42,
                        target_tariff_key="pro",
                        mode="recalc_days",
                    )

                self.assertEqual(result["tariff_key"], "pro")
                lock_user.assert_awaited_once()
                new_end = update_sub.await_args.args[2]["end_date"]
                self.assertEqual(
                    user.period_accrual_reserved_until,
                    new_end + timedelta(days=pending_days) if pending_days else None,
                )

    async def test_switch_counts_granted_premium_bonus_in_the_premium_limit(self):
        gib = 1024**3
        with tempfile.TemporaryDirectory() as tmpdir:
            payload = _tariffs_payload()
            payload["tariffs"][1].update(
                {"premium_squad_uuids": ["premium"], "premium_monthly_gb": 10}
            )
            service = _service(_settings_from_payload(payload, tmpdir))
            user = SimpleNamespace(
                user_id=42,
                telegram_id=42,
                panel_user_uuid="panel-user",
                email=None,
                username="u",
                first_name="U",
                last_name="L",
                period_accrual_reserved_until=None,
            )
            # 12 GiB used: above the 10 GiB tariff baseline, below it plus the 5 GiB bonus.
            sub = SimpleNamespace(
                subscription_id=11,
                user_id=42,
                panel_user_uuid="panel-user",
                panel_subscription_uuid="panel-sub",
                tariff_key="basic",
                start_date=datetime(2099, 1, 1, tzinfo=UTC),
                end_date=datetime(2099, 2, 1, tzinfo=UTC),
                effective_monthly_price_rub=100,
                premium_topup_balance_bytes=0,
                premium_topup_used_bytes=0,
                premium_used_bytes=12 * gib,
                premium_bonus_bytes=5 * gib,
                topup_balance_bytes=0,
                regular_bonus_bytes=0,
                regular_unlimited_override=False,
                traffic_used_bytes=0,
                extra_hwid_devices=0,
                hwid_device_limit=3,
            )

            async def update_subscription(_session, _subscription_id, data):
                return SimpleNamespace(**{**sub.__dict__, **data})

            with (
                patch(
                    "bot.services.subscription_service_impl.lifecycle.user_dal.get_user_by_id",
                    AsyncMock(return_value=user),
                ),
                patch(
                    "bot.services.subscription_service_impl.lifecycle.subscription_dal.get_active_subscription_by_user_id",
                    AsyncMock(return_value=sub),
                ),
                patch.object(
                    service,
                    "calculate_tariff_switch_options_with_hwid",
                    AsyncMock(
                        return_value={
                            "mode": "period_to_period",
                            "remaining_days": 20,
                            "recalc_days": 10,
                            "paid_diff_rub": 0,
                            "convertible_hwid_purchase_ids": [],
                        }
                    ),
                ),
                patch(
                    "bot.services.subscription_service_impl.lifecycle.tariff_dal.sum_active_hwid_devices",
                    AsyncMock(return_value=0),
                ),
                patch(
                    "bot.services.subscription_service_impl.lifecycle.subscription_dal.update_subscription",
                    AsyncMock(side_effect=update_subscription),
                ) as update_sub,
                patch(
                    "bot.services.subscription_service_impl.lifecycle.subscription_dal.deactivate_other_active_subscriptions",
                    AsyncMock(),
                ),
                patch(
                    "bot.services.subscription_service_impl.lifecycle.tariff_dal.create_tariff_change",
                    AsyncMock(),
                ),
            ):
                result = await service.switch_tariff_without_payment(
                    AsyncMock(),
                    user_id=42,
                    target_tariff_key="pro",
                    mode="recalc_days",
                )

            self.assertEqual(result["tariff_key"], "pro")
            self.assertFalse(update_sub.await_args.args[2]["premium_is_limited"])

    async def test_active_tribute_recurrence_blocks_customer_tariff_switch_modes(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            service = _service(_settings(tmpdir))
            user = SimpleNamespace(
                user_id=42,
                panel_user_uuid="panel-user",
            )
            sub = SimpleNamespace(
                subscription_id=11,
                user_id=42,
                panel_user_uuid="panel-user",
                tariff_key="basic",
                provider="tribute",
                auto_renew_enabled=True,
            )
            calculate = AsyncMock()

            with (
                patch(
                    "bot.services.subscription_service_impl.lifecycle.user_dal.get_user_by_id",
                    AsyncMock(return_value=user),
                ),
                patch(
                    "bot.services.subscription_service_impl.lifecycle.subscription_dal.get_active_subscription_by_user_id",
                    AsyncMock(return_value=sub),
                ),
                patch.object(
                    service,
                    "calculate_tariff_switch_options_with_hwid",
                    calculate,
                ),
            ):
                for mode in ("recalc_days", "paid_diff"):
                    with self.subTest(mode=mode):
                        result = await service.switch_tariff_without_payment(
                            AsyncMock(),
                            user_id=42,
                            target_tariff_key="pro",
                            mode=mode,
                            payment_id=85 if mode == "paid_diff" else None,
                        )
                        self.assertIsNone(result)

            calculate.assert_not_awaited()

    async def test_admin_tribute_switch_keeps_renewal_when_shop_cancellation_fails(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            service = _service(_settings(tmpdir))
            user = SimpleNamespace(user_id=42, panel_user_uuid="panel-user")
            sub = SimpleNamespace(
                subscription_id=11,
                user_id=42,
                panel_user_uuid="panel-user",
                tariff_key="basic",
                provider="tribute",
                auto_renew_enabled=True,
            )
            tribute_service = SimpleNamespace(
                cancel_shop_recurrence_for_user=AsyncMock(return_value=False)
            )
            with (
                patch(
                    "bot.services.subscription_service_impl.lifecycle.user_dal.get_user_by_id",
                    AsyncMock(return_value=user),
                ),
                patch(
                    "bot.services.subscription_service_impl.lifecycle.subscription_dal.get_active_subscription_by_user_id",
                    AsyncMock(return_value=sub),
                ),
                patch(
                    "db.dal.tribute_dal.get_other_active_shop_order_uuid",
                    AsyncMock(return_value="shop-order"),
                ),
                patch(
                    "bot.infra.auto_renew.managed_recurring_service_for",
                    return_value=tribute_service,
                ),
                patch(
                    "bot.services.subscription_service_impl.lifecycle.subscription_dal.set_auto_renew",
                    AsyncMock(),
                ) as set_auto_renew,
            ):
                result = await service.switch_tariff_without_payment(
                    AsyncMock(), 42, "pro", "admin_assign"
                )

            self.assertIsNone(result)
            tribute_service.cancel_shop_recurrence_for_user.assert_awaited_once()
            set_auto_renew.assert_not_awaited()

    async def test_active_wata_recurrence_must_stop_before_tariff_switch(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            service = _service(_settings(tmpdir))
            user = SimpleNamespace(user_id=42, panel_user_uuid="panel-user")
            sub = SimpleNamespace(
                subscription_id=11,
                user_id=42,
                panel_user_uuid="panel-user",
                tariff_key="basic",
                provider="wata",
                auto_renew_enabled=True,
            )
            calculate = AsyncMock()

            with (
                patch(
                    "bot.services.subscription_service_impl.lifecycle_switch.user_dal.get_user_by_id",
                    AsyncMock(return_value=user),
                ),
                patch(
                    "bot.services.subscription_service_impl.lifecycle_switch.subscription_dal.get_active_subscription_by_user_id",
                    AsyncMock(return_value=sub),
                ),
                patch(
                    "bot.infra.auto_renew.stop_provider_managed_recurrence",
                    AsyncMock(return_value=False),
                ) as stop_recurrence,
                patch.object(service, "calculate_tariff_switch_options_with_hwid", calculate),
            ):
                result = await service.switch_tariff_without_payment(
                    AsyncMock(),
                    user_id=42,
                    target_tariff_key="pro",
                    mode="recalc_days",
                )

            self.assertIsNone(result)
            stop_recurrence.assert_awaited_once()
            calculate.assert_not_awaited()

    async def test_admin_assign_converts_trial_subscription_to_admin_tariff(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            settings = _settings(tmpdir)
            service = _service(settings)
            user = SimpleNamespace(
                user_id=42,
                telegram_id=42,
                panel_user_uuid="panel-user",
                email=None,
                username="u",
                first_name="U",
                last_name="L",
            )
            sub = SimpleNamespace(
                subscription_id=11,
                user_id=42,
                panel_user_uuid="panel-user",
                panel_subscription_uuid="panel-sub",
                tariff_key="basic",
                start_date=datetime(2099, 1, 1, tzinfo=UTC),
                end_date=datetime(2099, 1, 8, tzinfo=UTC),
                duration_months=0,
                provider="trial",
                status_from_panel="ACTIVE",
                effective_monthly_price_rub=0,
                premium_topup_balance_bytes=0,
                premium_topup_used_bytes=0,
                premium_used_bytes=0,
                topup_balance_bytes=0,
                regular_bonus_bytes=0,
                regular_unlimited_override=False,
                traffic_used_bytes=0,
                extra_hwid_devices=0,
                hwid_device_limit=3,
            )
            updated = SimpleNamespace(**{**sub.__dict__, "tariff_key": "pro"})
            updated.provider = "admin"
            updated.status_from_panel = "ACTIVE"
            updated.duration_months = 1
            updated.hwid_device_limit = 5
            updated.extra_hwid_devices = 0
            updated.traffic_limit_bytes = 200 * (1024**3)
            updated.premium_is_limited = False
            updated.effective_monthly_price_rub = 200

            with (
                patch(
                    "bot.services.subscription_service_impl.lifecycle.user_dal.get_user_by_id",
                    AsyncMock(return_value=user),
                ),
                patch(
                    "bot.services.subscription_service_impl.lifecycle.subscription_dal.get_active_subscription_by_user_id",
                    AsyncMock(return_value=sub),
                ),
                patch(
                    "bot.services.subscription_service_impl.lifecycle.tariff_dal.sum_active_hwid_devices",
                    AsyncMock(return_value=0),
                ),
                patch(
                    "bot.services.subscription_service_impl.lifecycle.subscription_dal.update_subscription",
                    AsyncMock(return_value=updated),
                ) as update_subscription,
                patch(
                    "bot.services.subscription_service_impl.lifecycle.subscription_dal.deactivate_other_active_subscriptions",
                    AsyncMock(),
                ),
                patch(
                    "bot.services.subscription_service_impl.lifecycle.tariff_dal.create_tariff_change",
                    AsyncMock(),
                ),
            ):
                result = await service.switch_tariff_without_payment(
                    AsyncMock(),
                    user_id=42,
                    target_tariff_key="pro",
                    mode="admin_assign",
                )

        self.assertEqual(result["tariff_key"], "pro")
        update_data = update_subscription.await_args.args[2]
        self.assertEqual(update_data["tariff_key"], "pro")
        self.assertEqual(update_data["provider"], "admin")
        self.assertEqual(update_data["status_from_panel"], "ACTIVE")
        self.assertEqual(update_data["duration_months"], 1)
        self.assertEqual(update_data["hwid_device_limit"], 3)
        self.assertFalse(update_data["skip_notifications"])
        self.assertFalse(update_data["suppress_early_expiry_notifications"])

    async def test_admin_assign_overrides_creator_renewal_and_applies_hwid_limit(self):
        await self._assign_higher_tariff("admin_assign")

    async def test_promo_assign_keeps_original_price_and_expiry(self):
        await self._assign_higher_tariff("promo_assign")

    async def _assign_higher_tariff(self, mode):
        with tempfile.TemporaryDirectory() as tmpdir:
            settings = _settings(tmpdir)
            service = _service(settings)
            user = SimpleNamespace(
                user_id=42,
                telegram_id=42,
                panel_user_uuid="panel-user",
                email=None,
                username="u",
                first_name="U",
                last_name="L",
            )
            sub = SimpleNamespace(
                subscription_id=11,
                user_id=42,
                panel_user_uuid="panel-user",
                panel_subscription_uuid="panel-sub",
                tariff_key="basic",
                start_date=datetime(2099, 1, 1, tzinfo=UTC),
                end_date=datetime(2099, 2, 1, tzinfo=UTC),
                effective_monthly_price_rub=100,
                premium_topup_balance_bytes=0,
                premium_topup_used_bytes=0,
                premium_used_bytes=0,
                topup_balance_bytes=0,
                regular_bonus_bytes=0,
                regular_unlimited_override=False,
                traffic_used_bytes=0,
                extra_hwid_devices=1,
                hwid_device_limit=0,
                provider="tribute",
                auto_renew_enabled=True,
            )
            updated = SimpleNamespace(**{**sub.__dict__, "tariff_key": "pro"})
            updated.hwid_device_limit = 5
            updated.extra_hwid_devices = 1
            updated.traffic_limit_bytes = 200 * (1024**3)
            updated.premium_is_limited = False
            updated.effective_monthly_price_rub = 200

            with (
                patch(
                    "bot.services.subscription_service_impl.lifecycle.user_dal.get_user_by_id",
                    AsyncMock(return_value=user),
                ),
                patch(
                    "bot.services.subscription_service_impl.lifecycle.subscription_dal.get_active_subscription_by_user_id",
                    AsyncMock(return_value=sub),
                ),
                patch(
                    "bot.services.subscription_service_impl.lifecycle.tariff_dal.sum_active_hwid_devices",
                    AsyncMock(return_value=1),
                ),
                patch(
                    "bot.services.subscription_service_impl.lifecycle.subscription_dal.update_subscription",
                    AsyncMock(return_value=updated),
                ) as update_subscription,
                patch(
                    "bot.services.subscription_service_impl.lifecycle.subscription_dal.deactivate_other_active_subscriptions",
                    AsyncMock(),
                ),
                patch(
                    "bot.services.subscription_service_impl.lifecycle.tariff_dal.create_tariff_change",
                    AsyncMock(),
                ),
                patch(
                    "db.dal.tribute_dal.get_other_active_shop_order_uuid",
                    AsyncMock(return_value=None),
                ),
                patch(
                    "bot.services.subscription_service_impl.lifecycle.subscription_dal.set_auto_renew",
                    AsyncMock(),
                ) as set_auto_renew,
            ):
                result = await service.switch_tariff_without_payment(
                    AsyncMock(),
                    user_id=42,
                    target_tariff_key="pro",
                    mode=mode,
                    promo_code_id=17 if mode == "promo_assign" else None,
                    apply_tariff_hwid_limit=True,
                )

        self.assertEqual(result["tariff_key"], "pro")
        set_auto_renew.assert_awaited_once()
        update_data = update_subscription.await_args.args[2]
        self.assertEqual(update_data["hwid_device_limit"], 5)
        if mode == "promo_assign":
            self.assertEqual(update_data["effective_monthly_price_rub"], 100)
            self.assertNotIn("end_date", update_data)
            self.assertEqual(update_data["tariff_binding_source"], "promo")
        panel_payload = service.panel_service.update_user_details_on_panel.await_args.args[1]
        self.assertEqual(panel_payload["hwidDeviceLimit"], 6)

    async def test_paid_switch_records_payment_id_in_single_tariff_change(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            settings = _settings(tmpdir)
            service = _service(settings)
            user = SimpleNamespace(
                user_id=42,
                telegram_id=42,
                panel_user_uuid="panel-user",
                email=None,
                username="u",
                first_name="U",
                last_name="L",
            )
            sub = SimpleNamespace(
                subscription_id=11,
                user_id=42,
                panel_user_uuid="panel-user",
                panel_subscription_uuid="panel-sub",
                tariff_key="basic",
                start_date=datetime(2099, 1, 1, tzinfo=UTC),
                end_date=datetime(2099, 2, 1, tzinfo=UTC),
                effective_monthly_price_rub=100,
                premium_topup_balance_bytes=0,
                premium_topup_used_bytes=0,
                premium_used_bytes=0,
                topup_balance_bytes=0,
                regular_bonus_bytes=0,
                regular_unlimited_override=False,
                traffic_used_bytes=0,
                extra_hwid_devices=0,
                hwid_device_limit=3,
            )
            updated = SimpleNamespace(**{**sub.__dict__, "tariff_key": "pro"})
            updated.hwid_device_limit = 5
            updated.extra_hwid_devices = 0
            updated.traffic_limit_bytes = 200 * (1024**3)
            updated.premium_is_limited = False
            updated.effective_monthly_price_rub = 200

            with (
                patch(
                    "bot.services.subscription_service_impl.lifecycle.user_dal.get_user_by_id",
                    AsyncMock(return_value=user),
                ),
                patch(
                    "bot.services.subscription_service_impl.lifecycle.subscription_dal.get_active_subscription_by_user_id",
                    AsyncMock(return_value=sub),
                ),
                patch(
                    "bot.services.subscription_service_impl.lifecycle.payment_dal.get_payment_by_db_id",
                    AsyncMock(
                        return_value=SimpleNamespace(
                            payment_id=99,
                            user_id=42,
                            amount=50,
                            sale_mode="tariff_upgrade",
                            tariff_key="pro",
                        )
                    ),
                ),
                patch.object(
                    service,
                    "calculate_tariff_switch_options_with_hwid",
                    AsyncMock(
                        return_value={
                            "mode": "period_to_period",
                            "remaining_days": 20,
                            "recalc_days": 20,
                            "paid_diff_rub": 50,
                            "target_monthly_rub": 200,
                            "converted_hwid_value_rub": 0,
                            "converted_hwid_days": 0,
                            "convertible_hwid_purchase_ids": [],
                        }
                    ),
                ),
                patch(
                    "bot.services.subscription_service_impl.lifecycle.tariff_dal.sum_active_hwid_devices",
                    AsyncMock(return_value=0),
                ),
                patch(
                    "bot.services.subscription_service_impl.lifecycle.subscription_dal.update_subscription",
                    AsyncMock(return_value=updated),
                ) as update_subscription,
                patch(
                    "bot.services.subscription_service_impl.lifecycle.subscription_dal.deactivate_other_active_subscriptions",
                    AsyncMock(),
                ),
                patch(
                    "bot.services.subscription_service_impl.lifecycle.tariff_dal.create_tariff_change",
                    AsyncMock(),
                ) as create_change,
            ):
                result = await service.switch_tariff_without_payment(
                    AsyncMock(),
                    user_id=42,
                    target_tariff_key="pro",
                    mode="paid_diff",
                    payment_id=99,
                )

        self.assertEqual(result["tariff_key"], "pro")
        update_data = update_subscription.await_args.args[2]
        self.assertEqual(update_data["hwid_device_limit"], 5)
        panel_payload = service.panel_service.update_user_details_on_panel.await_args.args[1]
        self.assertEqual(panel_payload["hwidDeviceLimit"], 5)
        create_change.assert_awaited_once()
        change_payload = create_change.await_args.args[1]
        self.assertEqual(change_payload["payment_id"], 99)
        self.assertEqual(change_payload["mode"], "paid_diff")

    async def test_paid_switch_uses_frozen_quote_and_expires_only_quoted_hwid(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            settings = _settings(tmpdir)
            service = _service(settings)
            user = SimpleNamespace(
                user_id=42,
                telegram_id=42,
                panel_user_uuid="panel-user",
                email=None,
                username="u",
                first_name="U",
                last_name="L",
            )
            sub = SimpleNamespace(
                subscription_id=11,
                user_id=42,
                panel_user_uuid="panel-user",
                panel_subscription_uuid="panel-sub",
                tariff_key="basic",
                start_date=datetime(2099, 1, 1, tzinfo=UTC),
                end_date=datetime(2099, 2, 1, tzinfo=UTC),
                effective_monthly_price_rub=100,
                premium_topup_balance_bytes=0,
                premium_topup_used_bytes=0,
                premium_used_bytes=0,
                topup_balance_bytes=0,
                regular_bonus_bytes=0,
                regular_unlimited_override=False,
                traffic_used_bytes=0,
                extra_hwid_devices=2,
                hwid_device_limit=3,
            )
            updated = SimpleNamespace(**{**sub.__dict__, "tariff_key": "pro"})
            updated.hwid_device_limit = 5
            updated.extra_hwid_devices = 1
            updated.traffic_limit_bytes = 200 * (1024**3)
            updated.premium_is_limited = False
            updated.effective_monthly_price_rub = 200
            frozen_quote = build_tariff_change_quote_snapshot(
                source_tariff_key="basic",
                target_tariff_key="pro",
                required_amount=50,
                currency="RUB",
                convertible_hwid_purchase_ids=[7],
            )
            current_quote = AsyncMock(
                return_value={
                    "mode": "period_to_period",
                    "paid_diff_rub": 500,
                    "convertible_hwid_purchase_ids": [7, 8],
                }
            )

            with (
                patch(
                    "bot.services.subscription_service_impl.lifecycle.user_dal.get_user_by_id",
                    AsyncMock(return_value=user),
                ),
                patch(
                    "bot.services.subscription_service_impl.lifecycle."
                    "subscription_dal.get_active_subscription_by_user_id",
                    AsyncMock(return_value=sub),
                ),
                patch(
                    "bot.services.subscription_service_impl.lifecycle."
                    "payment_dal.get_payment_by_db_id",
                    AsyncMock(
                        return_value=SimpleNamespace(
                            payment_id=99,
                            user_id=42,
                            amount=50,
                            currency="RUB",
                            sale_mode="tariff_upgrade@pro",
                            tariff_key="pro",
                            tariff_change_quote_snapshot=frozen_quote,
                        )
                    ),
                ),
                patch.object(
                    service,
                    "calculate_tariff_switch_options_with_hwid",
                    current_quote,
                ),
                patch(
                    "bot.services.subscription_service_impl.lifecycle."
                    "tariff_dal.expire_hwid_device_purchases",
                    AsyncMock(),
                ) as expire_hwid,
                patch(
                    "bot.services.subscription_service_impl.lifecycle."
                    "tariff_dal.sum_active_hwid_devices",
                    AsyncMock(return_value=1),
                ),
                patch(
                    "bot.services.subscription_service_impl.lifecycle."
                    "subscription_dal.update_subscription",
                    AsyncMock(return_value=updated),
                ),
                patch(
                    "bot.services.subscription_service_impl.lifecycle."
                    "subscription_dal.deactivate_other_active_subscriptions",
                    AsyncMock(),
                ),
                patch(
                    "bot.services.subscription_service_impl.lifecycle."
                    "tariff_dal.create_tariff_change",
                    AsyncMock(),
                ),
            ):
                result = await service.switch_tariff_without_payment(
                    AsyncMock(),
                    user_id=42,
                    target_tariff_key="pro",
                    mode="paid_diff",
                    payment_id=99,
                )

        self.assertEqual(result["tariff_key"], "pro")
        current_quote.assert_not_awaited()
        expire_hwid.assert_awaited_once()
        self.assertEqual(expire_hwid.await_args.kwargs["purchase_ids"], [7])

    async def test_paid_switch_without_payment_id_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            settings = _settings(tmpdir)
            service = _service(settings)
            user = SimpleNamespace(user_id=42, panel_user_uuid="panel-user")
            sub = SimpleNamespace(
                subscription_id=11,
                user_id=42,
                panel_user_uuid="panel-user",
                panel_subscription_uuid="panel-sub",
                tariff_key="basic",
                start_date=datetime(2099, 1, 1, tzinfo=UTC),
                end_date=datetime(2099, 2, 1, tzinfo=UTC),
                effective_monthly_price_rub=100,
            )

            with (
                patch(
                    "bot.services.subscription_service_impl.lifecycle.user_dal.get_user_by_id",
                    AsyncMock(return_value=user),
                ),
                patch(
                    "bot.services.subscription_service_impl.lifecycle.subscription_dal.get_active_subscription_by_user_id",
                    AsyncMock(return_value=sub),
                ),
                patch.object(
                    service,
                    "calculate_tariff_switch_options_with_hwid",
                    AsyncMock(
                        return_value={
                            "mode": "period_to_period",
                            "remaining_days": 20,
                            "recalc_days": 20,
                            "paid_diff_rub": 50,
                            "target_monthly_rub": 200,
                            "convertible_hwid_purchase_ids": [],
                        }
                    ),
                ),
                patch(
                    "bot.services.subscription_service_impl.lifecycle.subscription_dal.update_subscription",
                    AsyncMock(),
                ) as update_subscription,
                patch(
                    "bot.services.subscription_service_impl.lifecycle.tariff_dal.create_tariff_change",
                    AsyncMock(),
                ) as create_change,
            ):
                result = await service.switch_tariff_without_payment(
                    AsyncMock(),
                    user_id=42,
                    target_tariff_key="pro",
                    mode="paid_diff",
                )

        self.assertIsNone(result)
        update_subscription.assert_not_awaited()
        create_change.assert_not_awaited()

    async def test_paid_switch_underpaid_payment_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            settings = _settings(tmpdir)
            service = _service(settings)
            user = SimpleNamespace(user_id=42, panel_user_uuid="panel-user")
            sub = SimpleNamespace(
                subscription_id=11,
                user_id=42,
                panel_user_uuid="panel-user",
                panel_subscription_uuid="panel-sub",
                tariff_key="basic",
                start_date=datetime(2099, 1, 1, tzinfo=UTC),
                end_date=datetime(2099, 2, 1, tzinfo=UTC),
                effective_monthly_price_rub=100,
            )

            with (
                patch(
                    "bot.services.subscription_service_impl.lifecycle.user_dal.get_user_by_id",
                    AsyncMock(return_value=user),
                ),
                patch(
                    "bot.services.subscription_service_impl.lifecycle.subscription_dal.get_active_subscription_by_user_id",
                    AsyncMock(return_value=sub),
                ),
                patch(
                    "bot.services.subscription_service_impl.lifecycle.payment_dal.get_payment_by_db_id",
                    AsyncMock(
                        return_value=SimpleNamespace(
                            payment_id=99,
                            user_id=42,
                            amount=49,
                            sale_mode="tariff_upgrade@pro",
                        )
                    ),
                ),
                patch.object(
                    service,
                    "calculate_tariff_switch_options_with_hwid",
                    AsyncMock(
                        return_value={
                            "mode": "period_to_period",
                            "remaining_days": 20,
                            "recalc_days": 20,
                            "paid_diff_rub": 50,
                            "target_monthly_rub": 200,
                            "convertible_hwid_purchase_ids": [],
                        }
                    ),
                ),
                patch(
                    "bot.services.subscription_service_impl.lifecycle.subscription_dal.update_subscription",
                    AsyncMock(),
                ) as update_subscription,
                patch(
                    "bot.services.subscription_service_impl.lifecycle.tariff_dal.create_tariff_change",
                    AsyncMock(),
                ) as create_change,
            ):
                result = await service.switch_tariff_without_payment(
                    AsyncMock(),
                    user_id=42,
                    target_tariff_key="pro",
                    mode="paid_diff",
                    payment_id=99,
                )

        self.assertIsNone(result)
        update_subscription.assert_not_awaited()
        create_change.assert_not_awaited()

    async def test_legacy_missing_effective_price_uses_current_tariff_price(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            settings = _settings(tmpdir)
            service = _service(settings)
            target = settings.tariffs_config.require("pro")
            sub = SimpleNamespace(
                tariff_key="basic",
                end_date=datetime.now(UTC) + timedelta(days=20, hours=1),
                effective_monthly_price_rub=None,
            )

            options = service.calculate_tariff_switch_options(sub, target)

        self.assertEqual(options["mode"], "period_to_period")
        self.assertEqual(options["remaining_days"], 20)
        self.assertEqual(options["recalc_days"], 10)
        self.assertEqual(options["paid_diff_rub"], 67)

    async def test_day_conversion_uses_the_target_coefficient_for_each_price_direction(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            settings = _settings(tmpdir)
            service = _service(settings)
            target = settings.tariffs_config.require("pro").model_copy(
                update={"day_conversion_from_cheaper": 0.29, "day_conversion_from_dearer": 1.25}
            )
            sub = SimpleNamespace(
                tariff_key="basic",
                end_date=datetime.now(UTC) + timedelta(days=100, hours=1),
                effective_monthly_price_rub=100,
            )

            cheaper = service.calculate_tariff_switch_options(sub, target)
            sub.effective_monthly_price_rub = 300
            dearer = service.calculate_tariff_switch_options(sub, target)

        self.assertEqual(cheaper["recalc_days"], 29)
        self.assertEqual(cheaper["paid_diff"], 334)
        self.assertEqual(dearer["recalc_days"], 125)
        self.assertEqual(dearer["paid_diff"], 0)

    async def test_multi_month_target_price_is_normalized_to_monthly_equivalent(self):
        payload = {
            "default_tariff": "basic",
            "tariffs": [
                {
                    "key": "basic",
                    "names": {"en": "Basic"},
                    "descriptions": {"en": "Basic"},
                    "squad_uuids": ["basic"],
                    "billing_model": "period",
                    "monthly_gb": 100,
                    "prices_rub": {"1": 100},
                    "enabled_periods": [1],
                    "enabled": True,
                },
                {
                    "key": "pro",
                    "names": {"en": "Pro"},
                    "descriptions": {"en": "Pro"},
                    "squad_uuids": ["pro"],
                    "billing_model": "period",
                    "monthly_gb": 200,
                    "prices_rub": {"3": 270},
                    "enabled_periods": [3],
                    "enabled": True,
                },
            ],
        }
        with tempfile.TemporaryDirectory() as tmpdir:
            settings = _settings_from_payload(payload, tmpdir)
            service = _service(settings)
            target = settings.tariffs_config.require("pro")
            sub = SimpleNamespace(
                tariff_key="basic",
                end_date=datetime.now(UTC) + timedelta(days=30, hours=1),
                effective_monthly_price_rub=100,
            )

            options = service.calculate_tariff_switch_options(sub, target)

        self.assertEqual(options["remaining_days"], 30)
        self.assertEqual(options["target_monthly_rub"], 90)
        self.assertEqual(options["recalc_days"], 33)
        self.assertEqual(options["paid_diff_rub"], 0)


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
