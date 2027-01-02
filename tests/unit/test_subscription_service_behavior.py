import asyncio
import json
import tempfile
import unittest
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import ANY, AsyncMock, patch

from bot.infra.event_payloads import ReferralBonusGrantedPayload, TrialActivatedPayload
from bot.services.panel_api_service import PanelApiService
from bot.services.subscription_service_impl.core import SubscriptionService
from bot.services.subscription_service_impl.panel_identity import (
    PanelUserCreateOptions,
    PanelUserLink,
)
from bot.utils.date_utils import add_months
from config.settings import Settings
from db.dal.subscription_dal import (
    _subscription_model_payload,
    _with_tariff_binding_metadata,
)
from db.database_setup import _trial_premium_baseline_bytes

GIB = 1024**3


def _tariffs_config_payload() -> dict:
    return {
        "default_tariff": "standard",
        "tariffs": [
            {
                "key": "standard",
                "names": {"en": "Standard"},
                "descriptions": {"en": "Base period plan"},
                "squad_uuids": ["main-squad", "shared-squad"],
                "premium_squad_uuids": ["premium-squad"],
                "premium_monthly_gb": 25,
                "billing_model": "period",
                "monthly_gb": 100,
                "prices_rub": {"1": 150},
                "prices_stars": {"1": 0},
                "enabled_periods": [1],
                "hwid_device_limit": 3,
                "enabled": True,
            },
            {
                "key": "traffic",
                "names": {"en": "Traffic"},
                "descriptions": {"en": "Traffic package"},
                "squad_uuids": ["traffic-squad"],
                "billing_model": "traffic",
                "monthly_gb": 0,
                "traffic_packages": {"rub": [{"gb": 50, "price": 400}], "stars": []},
                "enabled": True,
            },
        ],
    }


def _make_settings(payload: dict, tmpdir: str, **overrides) -> Settings:
    config_path = Path(tmpdir) / "tariffs.json"
    config_path.write_text(json.dumps(payload), encoding="utf-8")
    values = {
        "_env_file": None,
        "BOT_TOKEN": "token",
        "POSTGRES_USER": "app_user",
        "POSTGRES_PASSWORD": "app_password",
        "TARIFFS_CONFIG_PATH": str(config_path),
    }
    values.update(overrides)
    return Settings(**values)


def _make_service(settings: Settings) -> SubscriptionService:
    panel_service = AsyncMock(spec=PanelApiService)
    return SubscriptionService(settings, panel_service)


async def _echo_panel_expiry(_panel_uuid, payload, *_args, **_kwargs):
    return {
        **payload,
        "uuid": _panel_uuid,
        "subscriptionUrl": "https://panel/sub",
        "shortUuid": "short",
    }


class SubscriptionTariffBindingMetadataTests(unittest.TestCase):
    def test_new_tariff_binding_gets_default_provenance(self):
        payload = _with_tariff_binding_metadata(
            {"tariff_key": " standard "},
            previous_tariff_key=None,
        )

        self.assertEqual(payload["tariff_key"], "standard")
        self.assertEqual(payload["tariff_binding_source"], "application")
        self.assertIsInstance(payload["tariff_bound_at"], datetime)

    def test_clearing_tariff_also_clears_provenance(self):
        payload = _with_tariff_binding_metadata(
            {"tariff_key": None},
            previous_tariff_key="standard",
            existing_source="payment",
        )

        self.assertIsNone(payload["tariff_key"])
        self.assertIsNone(payload["tariff_binding_source"])
        self.assertIsNone(payload["tariff_bound_at"])
        self.assertIsNone(payload["tariff_binding_note"])

    def test_unchanged_tariff_does_not_overwrite_existing_provenance(self):
        payload = _with_tariff_binding_metadata(
            {"tariff_key": "standard"},
            previous_tariff_key="standard",
            existing_source="payment",
        )

        self.assertEqual(payload, {"tariff_key": "standard"})


def _configure_persisted_panel_echo(
    service: SubscriptionService,
    *,
    initial: dict | None = None,
) -> None:
    persisted = dict(initial or {})

    async def update_user(panel_uuid, payload, *_args, **_kwargs):
        response = await _echo_panel_expiry(panel_uuid, payload)
        persisted.update(response)
        return response

    async def get_user(_panel_uuid, *_args, **_kwargs):
        return dict(persisted) if persisted else None

    async def reset_traffic(_panel_uuid):
        persisted["userTraffic"] = {"usedTrafficBytes": 0}
        persisted["lastTrafficResetAt"] = datetime.now(UTC).isoformat()
        return True

    service.panel_service.update_user_details_on_panel = AsyncMock(side_effect=update_user)
    service.panel_service.get_user_by_uuid = AsyncMock(side_effect=get_user)
    service.panel_service.reset_user_traffic = AsyncMock(side_effect=reset_traffic)


class SubscriptionServiceCalculationTests(unittest.TestCase):
    def test_zero_premium_quota_limits_access_until_balance_is_added(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            payload = _tariffs_config_payload()
            payload["tariffs"][0]["premium_monthly_gb"] = 0
            settings = _make_settings(payload, tmpdir)
            service = _make_service(settings)
            tariff = settings.tariffs_config.require("standard")

            self.assertTrue(
                service._premium_access_should_be_limited(
                    tariff,
                    premium_limit_bytes=0,
                    premium_used_bytes=0,
                )
            )
            self.assertFalse(
                service._premium_access_should_be_limited(
                    tariff,
                    premium_limit_bytes=10 * GIB,
                    premium_used_bytes=0,
                )
            )
            self.assertFalse(
                service._premium_access_should_be_limited(
                    tariff,
                    premium_limit_bytes=0,
                    premium_used_bytes=0,
                    premium_unlimited_override=True,
                )
            )

    def test_panel_squads_for_tariff_deduplicates_and_can_hide_premium(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            settings = _make_settings(_tariffs_config_payload(), tmpdir)
            service = _make_service(settings)
            tariff = settings.tariffs_config.require("standard")

            self.assertEqual(
                service._panel_squads_for_tariff(tariff),
                ["main-squad", "shared-squad", "premium-squad"],
            )
            self.assertEqual(
                service._panel_squads_for_tariff(tariff, include_premium=False),
                ["main-squad", "shared-squad"],
            )

    def test_panel_squads_defensively_remove_premium_overlap_when_limited(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            settings = _make_settings(_tariffs_config_payload(), tmpdir)
            service = _make_service(settings)
            conflicting_tariff = SimpleNamespace(
                squad_uuids=["main-squad", "premium-squad"],
                premium_squad_uuids=["premium-squad"],
            )

            self.assertEqual(
                service._panel_squads_for_tariff(
                    conflicting_tariff,
                    include_premium=False,
                ),
                ["main-squad"],
            )

    def test_panel_squads_falls_back_to_default_settings_without_tariff(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            settings = _make_settings(
                _tariffs_config_payload(),
                tmpdir,
                USER_SQUAD_UUIDS="fallback-a, fallback-b",
            )
            service = _make_service(settings)

            self.assertEqual(
                service._panel_squads_for_tariff(None),
                ["fallback-a", "fallback-b"],
            )

    def test_trial_premium_baseline_uses_separate_trial_premium_limit(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            settings = _make_settings(
                _tariffs_config_payload(),
                tmpdir,
                TRIAL_TRAFFIC_LIMIT_GB=7,
                TRIAL_PREMIUM_TRAFFIC_LIMIT_GB=3,
                TRIAL_SQUAD_UUIDS="main-squad",
                TRIAL_PREMIUM_SQUAD_UUIDS="premium-squad",
            )
            service = _make_service(settings)

            self.assertEqual(service._trial_premium_squad_uuids(), ["premium-squad"])
            self.assertEqual(service._trial_premium_baseline_bytes(), 3 * GIB)
            self.assertEqual(_trial_premium_baseline_bytes(settings), 3 * GIB)

    def test_trial_premium_baseline_is_zero_without_configured_premium_squad(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            settings = _make_settings(
                _tariffs_config_payload(),
                tmpdir,
                TRIAL_TRAFFIC_LIMIT_GB=7,
                TRIAL_PREMIUM_TRAFFIC_LIMIT_GB=3,
                TRIAL_SQUAD_UUIDS="main-squad,premium-squad",
            )
            service = _make_service(settings)

            self.assertEqual(service._trial_premium_squad_uuids(), [])
            self.assertEqual(service._trial_panel_squad_uuids(), ["main-squad"])
            self.assertEqual(service._trial_all_panel_squad_uuids(), ["main-squad"])
            self.assertEqual(service._trial_premium_baseline_bytes(), 0)

    def test_main_traffic_limit_includes_topup_bonus_and_unlimited_zero(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            settings = _make_settings(_tariffs_config_payload(), tmpdir)
            service = _make_service(settings)

            regular_limit = service._compute_main_traffic_limit_bytes(
                tier_baseline_bytes=100 * GIB,
                topup_balance_bytes=10 * GIB,
                regular_bonus_bytes=5 * GIB,
                regular_unlimited_override=False,
                traffic_used_bytes=500 * GIB,
            )
            self.assertEqual(regular_limit, 115 * GIB)

            unlimited_limit = service._compute_main_traffic_limit_bytes(
                tier_baseline_bytes=100 * GIB,
                topup_balance_bytes=0,
                regular_bonus_bytes=0,
                regular_unlimited_override=True,
                traffic_used_bytes=2 * (1024**5),
            )
            self.assertEqual(unlimited_limit, 0)

    def test_premium_effective_limit_ignores_negative_balances(self):
        self.assertEqual(
            SubscriptionService._premium_effective_limit_bytes(
                premium_baseline_bytes=25 * GIB,
                premium_topup_balance_bytes=-5 * GIB,
                premium_topup_used_bytes=3 * GIB,
                premium_bonus_bytes=-1 * GIB,
            ),
            28 * GIB,
        )

    def test_period_tariff_strategy_overrides_global_and_legacy_tariff_falls_back(self):
        payload = _tariffs_config_payload()
        payload["tariffs"][0]["traffic_limit_strategy"] = "WEEK"
        with tempfile.TemporaryDirectory() as tmpdir:
            settings = _make_settings(payload, tmpdir, USER_TRAFFIC_STRATEGY="DAY")
            service = _make_service(settings)

            self.assertEqual(
                service._period_tariff_traffic_strategy(
                    settings.tariffs_config.require("standard")
                ),
                "WEEK",
            )

        payload["tariffs"][0].pop("traffic_limit_strategy")
        with tempfile.TemporaryDirectory() as tmpdir:
            settings = _make_settings(payload, tmpdir, USER_TRAFFIC_STRATEGY="DAY")
            service = _make_service(settings)

            self.assertEqual(
                service._period_tariff_traffic_strategy(
                    settings.tariffs_config.require("standard")
                ),
                "DAY",
            )

    def test_trial_premium_accounting_uses_trial_strategy(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            settings = _make_settings(
                _tariffs_config_payload(),
                tmpdir,
                USER_TRAFFIC_STRATEGY="DAY",
                TRIAL_TRAFFIC_STRATEGY="MONTH_ROLLING",
            )
            service = _make_service(settings)
            trial_sub = SimpleNamespace(
                tariff_key=None,
                provider="trial",
                status_from_panel="TRIAL",
            )

            self.assertEqual(
                service._premium_traffic_strategy_for_subscription(trial_sub),
                "MONTH_ROLLING",
            )

    def test_premium_strategy_inherits_effective_regular_strategy_by_default(self):
        payload = _tariffs_config_payload()
        payload["tariffs"][0]["traffic_limit_strategy"] = "WEEK"
        with tempfile.TemporaryDirectory() as tmpdir:
            settings = _make_settings(payload, tmpdir, USER_TRAFFIC_STRATEGY="DAY")
            service = _make_service(settings)
            period_sub = SimpleNamespace(
                tariff_key="standard",
                provider="admin",
                status_from_panel="ACTIVE",
            )
            traffic_sub = SimpleNamespace(
                tariff_key="traffic",
                provider="admin",
                status_from_panel="ACTIVE",
            )

            self.assertTrue(service._premium_traffic_strategy_inherits_regular(period_sub))
            self.assertEqual(
                service._premium_traffic_strategy_for_subscription(
                    period_sub,
                    panel_user_data={"trafficLimitStrategy": "DAY"},
                ),
                "DAY",
            )
            self.assertEqual(
                service._premium_traffic_strategy_for_subscription(traffic_sub),
                "NO_RESET",
            )

    def test_explicit_premium_strategy_is_independent_from_regular_panel_strategy(self):
        payload = _tariffs_config_payload()
        payload["tariffs"][0]["traffic_limit_strategy"] = "NO_RESET"
        payload["tariffs"][0]["premium_traffic_limit_strategy"] = "MONTH"
        payload["tariffs"][1]["premium_traffic_limit_strategy"] = "MONTH"
        with tempfile.TemporaryDirectory() as tmpdir:
            settings = _make_settings(payload, tmpdir, USER_TRAFFIC_STRATEGY="DAY")
            service = _make_service(settings)
            for tariff_key in ("standard", "traffic"):
                sub = SimpleNamespace(
                    tariff_key=tariff_key,
                    provider="admin",
                    status_from_panel="ACTIVE",
                )
                with self.subTest(tariff_key=tariff_key):
                    self.assertFalse(service._premium_traffic_strategy_inherits_regular(sub))
                    self.assertEqual(
                        service._premium_traffic_strategy_for_subscription(
                            sub,
                            panel_user_data={"trafficLimitStrategy": "NO_RESET"},
                        ),
                        "MONTH",
                    )

    def test_explicit_premium_month_rolling_uses_subscription_start(self):
        payload = _tariffs_config_payload()
        payload["tariffs"][0]["premium_traffic_limit_strategy"] = "MONTH_ROLLING"
        with tempfile.TemporaryDirectory() as tmpdir:
            settings = _make_settings(payload, tmpdir, USER_TRAFFIC_STRATEGY="NO_RESET")
            service = _make_service(settings)
            sub = SimpleNamespace(
                tariff_key="standard",
                provider="admin",
                status_from_panel="ACTIVE",
                start_date=datetime(2026, 5, 3, 12, 30, tzinfo=UTC),
                premium_period_start_at=datetime(2026, 7, 15, 9, tzinfo=UTC),
            )

            period_start = service._premium_accounting_period_start(
                sub,
                datetime(2026, 8, 20, 9, tzinfo=UTC),
                panel_user_data={
                    "trafficLimitStrategy": "MONTH_ROLLING",
                    "lastTrafficResetAt": "2026-06-15T12:30:00Z",
                },
            )

        self.assertEqual(period_start, datetime(2026, 8, 3, 12, 30, tzinfo=UTC))

    def test_explicit_premium_month_rolling_keeps_legacy_saved_period_fallback(self):
        payload = _tariffs_config_payload()
        payload["tariffs"][0]["premium_traffic_limit_strategy"] = "MONTH_ROLLING"
        with tempfile.TemporaryDirectory() as tmpdir:
            settings = _make_settings(payload, tmpdir)
            service = _make_service(settings)
            saved_period_start = datetime(2026, 7, 15, 9, tzinfo=UTC)

            for subscription_start in (None, datetime(2026, 9, 3, tzinfo=UTC)):
                sub = SimpleNamespace(
                    tariff_key="standard",
                    provider="admin",
                    status_from_panel="ACTIVE",
                    start_date=subscription_start,
                    premium_period_start_at=saved_period_start,
                )

                with self.subTest(subscription_start=subscription_start):
                    self.assertEqual(
                        service._premium_accounting_period_start(
                            sub,
                            datetime(2026, 8, 20, 9, tzinfo=UTC),
                        ),
                        datetime(2026, 8, 15, 9, tzinfo=UTC),
                    )


class SubscriptionServicePremiumAccessTests(unittest.IsolatedAsyncioTestCase):
    async def test_premium_access_hides_hidden_and_disabled_hosts(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            settings = _make_settings(_tariffs_config_payload(), tmpdir)
            service = _make_service(settings)
            tariff = settings.tariffs_config.require("standard")
            tariff.premium_squad_uuids.append("secondary-premium-squad")
            service.panel_service.get_internal_squads = AsyncMock(
                return_value=[
                    {
                        "uuid": "premium-squad",
                        "name": "Premium",
                        "inbounds": [
                            {"uuid": "in-visible"},
                            {"uuid": "in-hidden"},
                            {"uuid": "in-disabled"},
                        ],
                    },
                    {
                        "uuid": "secondary-premium-squad",
                        "name": "Shared Premium",
                        "inbounds": [{"uuid": "in-shared"}],
                    },
                ]
            )
            service.panel_service.get_internal_squad = AsyncMock(return_value=None)
            service.panel_service.get_internal_squad_accessible_nodes = AsyncMock(return_value=[])
            service.panel_service.get_hosts = AsyncMock(
                return_value=[
                    {
                        "remark": "Visible Premium",
                        "inbound": {"configProfileInboundUuid": "in-visible"},
                        "isHidden": False,
                        "isDisabled": False,
                    },
                    {
                        "remark": "Hidden Premium",
                        "inbound": {"configProfileInboundUuid": "in-hidden"},
                        "isHidden": True,
                        "isDisabled": False,
                    },
                    {
                        "remark": "Disabled Premium",
                        "inboundUuid": "in-disabled",
                        "isHidden": False,
                        "isDisabled": True,
                    },
                    {
                        "remark": "Shared Visible",
                        "configProfileInboundUuid": "in-shared",
                    },
                ]
            )

            access = await service.premium_access_for_tariff(tariff)

            self.assertEqual(access["node_labels"], ["Visible Premium", "Shared Visible"])
            self.assertNotIn("Hidden Premium", access["node_labels"])
            self.assertNotIn("Disabled Premium", access["node_labels"])


class SubscriptionServicePanelPayloadTests(unittest.TestCase):
    def test_build_panel_update_payload_preserves_panel_contract_fields(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            settings = _make_settings(
                _tariffs_config_payload(),
                tmpdir,
                USER_SQUAD_UUIDS="squad-a,squad-b",
                USER_EXTERNAL_SQUAD_UUID="external-squad",
                USER_TRAFFIC_STRATEGY="MONTH",
            )
            service = _make_service(settings)
            expire_at = datetime(2026, 5, 13, 12, 34, 56, 789000, tzinfo=UTC)

            payload = service._build_panel_update_payload(
                panel_user_uuid="panel-uuid",
                expire_at=expire_at,
                status="ACTIVE",
                traffic_limit_bytes=12345,
                traffic_limit_strategy="MONTH",
                hwid_device_limit="4",
            )

            self.assertEqual(payload["uuid"], "panel-uuid")
            self.assertEqual(payload["expireAt"], "2026-05-13T12:34:56.789Z")
            self.assertEqual(payload["status"], "ACTIVE")
            self.assertEqual(payload["trafficLimitBytes"], 12345)
            self.assertEqual(payload["trafficLimitStrategy"], "MONTH")
            self.assertEqual(payload["hwidDeviceLimit"], 4)
            self.assertEqual(payload["activeInternalSquads"], ["squad-a", "squad-b"])
            self.assertEqual(payload["externalSquadUuid"], "external-squad")

    def test_build_panel_update_payload_omits_strategy_unless_explicit(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            settings = _make_settings(
                _tariffs_config_payload(),
                tmpdir,
                USER_TRAFFIC_STRATEGY="NO_RESET",
            )
            service = _make_service(settings)

            payload = service._build_panel_update_payload(
                panel_user_uuid="panel-uuid",
                traffic_limit_bytes=12345,
            )

            self.assertEqual(payload["trafficLimitBytes"], 12345)
            self.assertNotIn("trafficLimitStrategy", payload)

    def test_extract_panel_traffic_details_accepts_nested_and_top_level_shapes(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            settings = _make_settings(_tariffs_config_payload(), tmpdir)
            service = _make_service(settings)

            self.assertEqual(
                service._extract_panel_traffic_details(
                    {
                        "userTraffic": {
                            "usedTrafficBytes": "15",
                            "trafficLimitStrategy": "MONTH",
                        },
                        "trafficLimitBytes": 100.0,
                    }
                ),
                (15, 100, "MONTH"),
            )
            self.assertEqual(
                service._extract_panel_traffic_details(
                    {
                        "usedTrafficBytes": 20,
                        "trafficLimitBytes": 200,
                        "trafficLimitStrategy": "NO_RESET",
                    }
                ),
                (20, 200, "NO_RESET"),
            )


class SubscriptionServiceActivationDispatchTests(unittest.IsolatedAsyncioTestCase):
    async def test_panel_link_prefers_existing_local_uuid_among_duplicate_telegram_matches(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            settings = _make_settings(_tariffs_config_payload(), tmpdir)
            service = _make_service(settings)
            linked_user = {
                "uuid": "linked-panel-user",
                "subscriptionUuid": "linked-subscription",
                "shortUuid": "linked-short",
                "username": "tg_42",
                "telegramId": 42,
            }
            stale_user = {
                "uuid": "stale-panel-user",
                "subscriptionUuid": "stale-subscription",
                "shortUuid": "stale-short",
                "username": "legacy_42",
                "telegramId": 42,
            }
            service.panel_service.get_users_by_filter = AsyncMock(
                return_value=[stale_user, linked_user]
            )
            service.panel_service.get_user_by_uuid = AsyncMock()
            service.panel_service.create_panel_user = AsyncMock()
            db_user = SimpleNamespace(
                user_id=42,
                telegram_id=42,
                panel_user_uuid="linked-panel-user",
                minishop_id="ms_1234567890abcdef1234567890abcdef",
                panel_username=None,
                referral_code=None,
                email=None,
                username="trial-user",
                first_name="Trial",
                last_name="User",
            )

            with patch(
                "bot.services.subscription_service_impl.panel_identity.user_dal.get_user_by_panel_uuid",
                AsyncMock(return_value=db_user),
            ):
                link = await service._get_or_create_panel_user_link(AsyncMock(), 42, db_user)

            self.assertEqual(link.panel_user_uuid, "linked-panel-user")
            self.assertEqual(link.panel_subscription_uuid, "linked-subscription")
            self.assertEqual(link.panel_short_uuid, "linked-short")
            self.assertFalse(link.local_link_updated_now)
            service.panel_service.get_users_by_filter.assert_awaited_once_with(telegram_id=42)
            service.panel_service.get_user_by_uuid.assert_not_awaited()
            service.panel_service.create_panel_user.assert_not_awaited()

    async def test_panel_link_rejects_duplicate_telegram_matches_without_local_uuid_match(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            settings = _make_settings(_tariffs_config_payload(), tmpdir)
            service = _make_service(settings)
            service.panel_service.get_users_by_filter = AsyncMock(
                return_value=[
                    {"uuid": "panel-a", "telegramId": 42},
                    {"uuid": "panel-b", "telegramId": 42},
                ]
            )
            service.panel_service.get_user_by_uuid = AsyncMock()
            service.panel_service.create_panel_user = AsyncMock()
            db_user = SimpleNamespace(
                user_id=42,
                telegram_id=42,
                panel_user_uuid="missing-panel-user",
                minishop_id="ms_1234567890abcdef1234567890abcdef",
                panel_username=None,
                referral_code=None,
                email=None,
                username="trial-user",
                first_name="Trial",
                last_name="User",
            )

            link = await service._get_or_create_panel_user_link(AsyncMock(), 42, db_user)

            self.assertIsNone(link.panel_user_uuid)
            self.assertIsNone(link.panel_user)
            service.panel_service.get_user_by_uuid.assert_not_awaited()
            service.panel_service.create_panel_user.assert_not_awaited()

    async def test_panel_link_reconnects_stale_v2_uuid_by_username_after_v3_upgrade(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            settings = _make_settings(_tariffs_config_payload(), tmpdir)
            service = _make_service(settings)
            upgraded_user = {
                "id": 42,
                "uuid": "42",
                "username": "tg_42",
                "shortUuid": "short",
                "telegramId": None,
            }
            service.panel_service.get_users_by_filter = AsyncMock(side_effect=[[], [upgraded_user]])
            service.panel_service.get_user_by_uuid = AsyncMock()
            service.panel_service.create_panel_user = AsyncMock()
            session = AsyncMock()
            db_user = SimpleNamespace(
                user_id=42,
                telegram_id=42,
                panel_user_uuid="old-v2-uuid",
                minishop_id="ms_1234567890abcdef1234567890abcdef",
                panel_username="tg_42",
                referral_code=None,
                email=None,
                username="trial-user",
                first_name="Trial",
                last_name="User",
            )

            with (
                patch(
                    "bot.services.subscription_service_impl.panel_identity.user_dal.get_user_by_panel_uuid",
                    AsyncMock(return_value=None),
                ),
                patch(
                    "bot.services.subscription_service_impl.panel_identity.user_dal.update_user",
                    AsyncMock(),
                ) as update_user,
                patch(
                    "bot.services.subscription_service_impl.panel_identity.user_panel_squad_override_dal.merge_panel_user_uuid",
                    AsyncMock(return_value=1),
                ) as merge_overrides,
                patch(
                    "bot.services.subscription_service_impl.panel_identity.subscription_panel_identity_dal.relink_panel_subscriptions",
                    AsyncMock(return_value=2),
                ) as relink_subscriptions,
            ):
                link = await service._get_or_create_panel_user_link(session, 42, db_user)

            self.assertEqual(link.panel_user_uuid, "42")
            self.assertTrue(link.local_link_updated_now)
            service.panel_service.get_user_by_uuid.assert_not_awaited()
            service.panel_service.create_panel_user.assert_not_awaited()
            update_user.assert_awaited_once_with(session, 42, {"panel_user_uuid": "42"})
            merge_overrides.assert_awaited_once_with(
                session,
                user_id=42,
                old_panel_user_uuid="old-v2-uuid",
                new_panel_user_uuid="42",
            )
            relink_subscriptions.assert_awaited_once_with(
                session,
                user_id=42,
                old_panel_user_uuid="old-v2-uuid",
                new_panel_user_uuid="42",
                panel_subscription_uuid="short",
            )

    async def test_panel_link_creation_uses_operation_specific_access(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            settings = _make_settings(
                _tariffs_config_payload(),
                tmpdir,
                USER_TRAFFIC_LIMIT_GB=500,
                USER_SQUAD_UUIDS="default-squad",
            )
            service = _make_service(settings)
            service.panel_service.get_users_by_filter = AsyncMock(return_value=[])
            service.panel_service.create_panel_user = AsyncMock(
                return_value={
                    "response": {
                        "uuid": "panel-user",
                        "subscriptionUuid": "panel-sub",
                        "shortUuid": "short",
                        "telegramId": 42,
                        "subscriptionUrl": "https://example.test/sub",
                    }
                }
            )
            session = AsyncMock()
            db_user = SimpleNamespace(
                user_id=42,
                telegram_id=42,
                panel_user_uuid=None,
                minishop_id="ms_1234567890abcdef1234567890abcdef",
                panel_username=None,
                referral_code=None,
                email=None,
                username="trial-user",
                first_name="Trial",
                last_name="User",
            )
            create_options = PanelUserCreateOptions(
                default_expire_days=3,
                default_traffic_limit_bytes=10 * GIB,
                default_traffic_limit_strategy="NO_RESET",
                expire_at=datetime(2026, 1, 2, tzinfo=UTC),
                hwid_device_limit=2,
                specific_squad_uuids=("trial-squad",),
                tag="standard",
            )

            with (
                patch(
                    "bot.services.subscription_service_impl.panel_identity.user_dal.get_user_by_panel_uuid",
                    AsyncMock(return_value=None),
                ),
                patch(
                    "bot.services.subscription_service_impl.panel_identity.user_dal.update_user",
                    AsyncMock(),
                ),
            ):
                link = await service._get_or_create_panel_user_link(
                    session,
                    42,
                    db_user,
                    create_options=create_options,
                )

            self.assertTrue(link.panel_user_created_now)
            self.assertEqual(link.panel_user_uuid, "panel-user")
            create_kwargs = service.panel_service.create_panel_user.await_args.kwargs
            self.assertEqual(create_kwargs["default_expire_days"], 3)
            self.assertEqual(create_kwargs["expire_at"], create_options.expire_at)
            self.assertEqual(create_kwargs["hwid_device_limit"], 2)
            self.assertEqual(create_kwargs["default_traffic_limit_bytes"], 10 * GIB)
            self.assertEqual(create_kwargs["default_traffic_limit_strategy"], "NO_RESET")
            self.assertEqual(create_kwargs["specific_squad_uuids"], ["trial-squad"])
            self.assertEqual(create_kwargs["tag"], "STANDARD")

    async def test_activate_trial_keeps_panel_strategy_out_of_local_subscription_payload(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            settings = _make_settings(
                _tariffs_config_payload(),
                tmpdir,
                TRIAL_ENABLED=True,
                TRIAL_DURATION_DAYS=3,
                TRIAL_TRAFFIC_LIMIT_GB=5,
                TRIAL_HWID_DEVICE_LIMIT=2,
                TRIAL_TRAFFIC_STRATEGY="MONTHLY",
                USER_SQUAD_UUIDS="fallback-squad",
                TRIAL_SQUAD_UUIDS="trial-squad",
            )
            service = _make_service(settings)
            service.has_trial_blocking_subscription = AsyncMock(return_value=False)
            service._get_or_create_panel_user_link = AsyncMock(
                return_value=PanelUserLink("panel-user", "panel-sub", "short", False, False, None)
            )
            _configure_persisted_panel_echo(service)
            session = AsyncMock()
            db_user = SimpleNamespace(
                user_id=42,
                telegram_id=42,
                panel_user_uuid="panel-user",
                email=None,
                username="trial-user",
                first_name="Trial",
                last_name="User",
            )

            with (
                patch(
                    "bot.services.subscription_service_impl.trial.user_dal.lock_user_by_id",
                    AsyncMock(return_value=db_user),
                ),
                patch(
                    "bot.services.subscription_service_impl.trial.subscription_dal.deactivate_other_active_subscriptions",
                    AsyncMock(),
                ),
                patch(
                    "bot.services.subscription_service_impl.trial.subscription_dal.upsert_subscription",
                    AsyncMock(),
                ) as upsert_subscription,
            ):
                result = await service.activate_trial_subscription(session, user_id=42)

            self.assertTrue(result["activated"])
            sub_payload = upsert_subscription.await_args.args[1]
            self.assertNotIn("traffic_limit_strategy", sub_payload)
            self.assertEqual(sub_payload["traffic_limit_bytes"], 5 * GIB)
            self.assertEqual(sub_payload["hwid_device_limit"], 2)

            panel_payload = service.panel_service.update_user_details_on_panel.await_args.args[1]
            self.assertEqual(panel_payload["trafficLimitStrategy"], "MONTH")
            self.assertEqual(panel_payload["hwidDeviceLimit"], 2)
            self.assertEqual(panel_payload["activeInternalSquads"], ["trial-squad"])

    async def test_activate_trial_adds_pending_referral_welcome_bonus_days(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            settings = _make_settings(
                _tariffs_config_payload(),
                tmpdir,
                TRIAL_ENABLED=True,
                TRIAL_DURATION_DAYS=7,
                TRIAL_TRAFFIC_LIMIT_GB=5,
                REFERRAL_WELCOME_BONUS_DAYS=3,
                REFERRAL_WELCOME_BONUS_ADDS_TO_TRIAL=True,
            )
            service = _make_service(settings)
            service.has_trial_blocking_subscription = AsyncMock(return_value=False)
            service._get_or_create_panel_user_link = AsyncMock(
                return_value=PanelUserLink("panel-user", "panel-sub", "short", False, False, None)
            )
            _configure_persisted_panel_echo(service)
            session = AsyncMock()
            db_user = SimpleNamespace(
                user_id=42,
                telegram_id=42,
                panel_user_uuid="panel-user",
                email=None,
                username="trial-user",
                first_name="Trial",
                last_name="User",
                referred_by_id=7,
                referral_welcome_bonus_claimed_at=None,
            )

            with (
                patch(
                    "bot.services.subscription_service_impl.trial.user_dal.lock_user_by_id",
                    AsyncMock(return_value=db_user),
                ),
                patch(
                    "bot.services.subscription_service_impl.trial.subscription_dal.deactivate_other_active_subscriptions",
                    AsyncMock(),
                ),
                patch(
                    "bot.services.subscription_service_impl.trial.subscription_dal.upsert_subscription",
                    AsyncMock(),
                ) as upsert_subscription,
                patch(
                    "bot.services.subscription_service_impl.trial.events.emit_model",
                    AsyncMock(),
                ) as emit_model,
            ):
                result = await service.activate_trial_subscription(session, user_id=42)

            self.assertTrue(result["activated"])
            self.assertEqual(result["days"], 10)
            sub_payload = upsert_subscription.await_args.args[1]
            self.assertEqual(
                sub_payload["end_date"] - sub_payload["start_date"], timedelta(days=10)
            )
            create_options = service._get_or_create_panel_user_link.await_args.kwargs[
                "create_options"
            ]
            self.assertEqual(create_options.default_expire_days, 10)
            self.assertIsNotNone(db_user.referral_welcome_bonus_claimed_at)
            payloads = [call.args[0] for call in emit_model.await_args_list]
            bonus = [p for p in payloads if isinstance(p, ReferralBonusGrantedPayload)]
            self.assertEqual(len(bonus), 1)
            self.assertEqual(bonus[0].referee_bonus_days, 3)
            trial = [p for p in payloads if isinstance(p, TrialActivatedPayload)]
            self.assertEqual(trial[0].days, 10)

    async def test_activate_trial_provisions_new_panel_user_with_trial_access_once(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            settings = _make_settings(
                _tariffs_config_payload(),
                tmpdir,
                TRIAL_ENABLED=True,
                TRIAL_DURATION_DAYS=3,
                TRIAL_TRAFFIC_LIMIT_GB=10,
                TRIAL_HWID_DEVICE_LIMIT=1,
                TRIAL_TRAFFIC_STRATEGY="NO_RESET",
                USER_TRAFFIC_LIMIT_GB=500,
                USER_SQUAD_UUIDS="default-squad",
                TRIAL_SQUAD_UUIDS="trial-squad",
            )
            service = _make_service(settings)
            service.has_trial_blocking_subscription = AsyncMock(return_value=False)
            created_panel_user = {
                "uuid": "panel-user",
                "subscriptionUuid": "panel-sub",
                "shortUuid": "short",
                "subscriptionUrl": "https://example.test/sub",
                "trafficLimitBytes": 10 * GIB,
                "tag": "TRIAL",
                "activeInternalSquads": ["trial-squad"],
            }
            service._get_or_create_panel_user_link = AsyncMock(
                return_value=PanelUserLink(
                    "panel-user",
                    "panel-sub",
                    "short",
                    True,
                    True,
                    created_panel_user,
                )
            )
            service.panel_service.update_user_details_on_panel = AsyncMock()
            service.panel_service.get_user_by_uuid = AsyncMock(return_value=created_panel_user)
            session = AsyncMock()
            db_user = SimpleNamespace(
                user_id=42,
                telegram_id=42,
                panel_user_uuid=None,
                email=None,
                username="trial-user",
                first_name="Trial",
                last_name="User",
            )

            with (
                patch(
                    "bot.services.subscription_service_impl.trial.user_dal.lock_user_by_id",
                    AsyncMock(return_value=db_user),
                ),
                patch(
                    "bot.services.subscription_service_impl.trial.subscription_dal.deactivate_other_active_subscriptions",
                    AsyncMock(),
                ),
                patch(
                    "bot.services.subscription_service_impl.trial.subscription_dal.upsert_subscription",
                    AsyncMock(),
                ) as upsert_subscription,
            ):
                result = await service.activate_trial_subscription(session, user_id=42)

            self.assertTrue(result["activated"])
            self.assertEqual(result["traffic_gb"], 10)
            self.assertEqual(result["subscription_url"], "https://example.test/sub")
            create_options = service._get_or_create_panel_user_link.await_args.kwargs[
                "create_options"
            ]
            self.assertEqual(create_options.default_expire_days, 3)
            self.assertEqual(create_options.default_traffic_limit_bytes, 10 * GIB)
            self.assertEqual(create_options.default_traffic_limit_strategy, "NO_RESET")
            self.assertEqual(create_options.hwid_device_limit, 1)
            self.assertEqual(create_options.specific_squad_uuids, ("trial-squad",))
            self.assertTrue(create_options.is_trial)
            self.assertEqual(db_user.managed_panel_tariff_tag, "TRIAL")
            sub_payload = upsert_subscription.await_args.args[1]
            self.assertEqual(sub_payload["provider"], "trial")
            self.assertEqual(sub_payload["traffic_limit_bytes"], 10 * GIB)
            self.assertEqual(sub_payload["hwid_device_limit"], 1)
            service.panel_service.update_user_details_on_panel.assert_not_awaited()
            session.commit.assert_awaited_once()
            session.rollback.assert_not_awaited()

    async def test_activate_trial_records_premium_baseline_from_trial_premium_limit(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            settings = _make_settings(
                _tariffs_config_payload(),
                tmpdir,
                TRIAL_ENABLED=True,
                TRIAL_DURATION_DAYS=9,
                TRIAL_TRAFFIC_LIMIT_GB=20,
                TRIAL_PREMIUM_TRAFFIC_LIMIT_GB=0,
                TRIAL_HWID_DEVICE_LIMIT=1,
                TRIAL_TELEGRAM_DURATION_DAYS=5,
                TRIAL_TELEGRAM_TRAFFIC_LIMIT_GB=2,
                TRIAL_TELEGRAM_PREMIUM_TRAFFIC_LIMIT_GB=3,
                TRIAL_TELEGRAM_HWID_DEVICE_LIMIT=2,
                TRIAL_EMAIL_DURATION_DAYS=2,
                TRIAL_EMAIL_TRAFFIC_LIMIT_GB=7,
                TRIAL_EMAIL_PREMIUM_TRAFFIC_LIMIT_GB=1,
                TRIAL_EMAIL_HWID_DEVICE_LIMIT=4,
                TRIAL_SQUAD_UUIDS="main-squad",
                TRIAL_PREMIUM_SQUAD_UUIDS="premium-squad",
            )
            service = _make_service(settings)
            service.has_trial_blocking_subscription = AsyncMock(return_value=False)
            service._get_or_create_panel_user_link = AsyncMock(
                return_value=PanelUserLink("panel-user", "panel-sub", "short", False, False, None)
            )
            _configure_persisted_panel_echo(service)
            session = AsyncMock()
            db_user = SimpleNamespace(
                user_id=42,
                telegram_id=42,
                panel_user_uuid="panel-user",
                email="trial@example.test",
                username="trial-user",
                first_name="Trial",
                last_name="User",
            )

            with (
                patch(
                    "db.dal.reward_dal.permanent_traffic",
                    AsyncMock(return_value=(5 * GIB, 2 * GIB)),
                ),
                patch(
                    "bot.services.subscription_service_impl.trial.user_dal.lock_user_by_id",
                    AsyncMock(return_value=db_user),
                ),
                patch(
                    "bot.services.subscription_service_impl.trial.subscription_dal.deactivate_other_active_subscriptions",
                    AsyncMock(),
                ),
                patch(
                    "bot.services.subscription_service_impl.trial.subscription_dal.upsert_subscription",
                    AsyncMock(),
                ) as upsert_subscription,
            ):
                result = await service.activate_trial_subscription(session, user_id=42)

            self.assertTrue(result["activated"])
            self.assertEqual(result["days"], 5)
            self.assertEqual(result["traffic_gb"], 7)
            sub_payload = upsert_subscription.await_args.args[1]
            self.assertIsNone(sub_payload.get("tariff_key"))
            self.assertEqual(sub_payload["tier_baseline_bytes"], 7 * GIB)
            self.assertEqual(sub_payload["hwid_device_limit"], 4)
            self.assertEqual(sub_payload["traffic_limit_bytes"], 12 * GIB)
            self.assertEqual(sub_payload["regular_bonus_bytes"], 5 * GIB)
            self.assertEqual(sub_payload["premium_bonus_bytes"], 2 * GIB)
            self.assertEqual(sub_payload["premium_baseline_bytes"], 3 * GIB)
            self.assertEqual(sub_payload["premium_topup_balance_bytes"], 0)
            self.assertEqual(sub_payload["premium_used_bytes"], 0)

            panel_payload = service.panel_service.update_user_details_on_panel.await_args.args[1]
            self.assertEqual(panel_payload["hwidDeviceLimit"], 4)
            self.assertEqual(panel_payload["trafficLimitBytes"], 12 * GIB)
            self.assertEqual(panel_payload["activeInternalSquads"], ["main-squad", "premium-squad"])

    async def test_activate_trial_panel_exception_rolls_back_without_commit(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            settings = _make_settings(
                _tariffs_config_payload(),
                tmpdir,
                TRIAL_ENABLED=True,
                TRIAL_DURATION_DAYS=3,
                TRIAL_TRAFFIC_LIMIT_GB=5,
                TRIAL_SQUAD_UUIDS="trial-squad",
            )
            service = _make_service(settings)
            service.has_trial_blocking_subscription = AsyncMock(return_value=False)
            service._get_or_create_panel_user_link = AsyncMock(
                return_value=PanelUserLink("panel-user", "panel-sub", "short", False, False, None)
            )
            service.panel_service.update_user_details_on_panel = AsyncMock(
                side_effect=RuntimeError("panel down")
            )
            session = AsyncMock()
            db_user = SimpleNamespace(
                user_id=42,
                telegram_id=42,
                panel_user_uuid="panel-user",
                email=None,
                username="trial-user",
                first_name="Trial",
                last_name="User",
            )

            with (
                patch(
                    "bot.services.subscription_service_impl.trial.user_dal.lock_user_by_id",
                    AsyncMock(return_value=db_user),
                ),
                patch(
                    "bot.services.subscription_service_impl.trial.subscription_dal.deactivate_other_active_subscriptions",
                    AsyncMock(),
                ),
                patch(
                    "bot.services.subscription_service_impl.trial.subscription_dal.upsert_subscription",
                    AsyncMock(),
                ),
            ):
                result = await service.activate_trial_subscription(session, user_id=42)

            self.assertFalse(result["activated"])
            self.assertEqual(result["message_key"], "trial_activation_failed_panel_update")
            session.rollback.assert_awaited_once()
            session.commit.assert_not_awaited()

    async def test_activate_trial_falls_back_to_default_user_squads(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            settings = _make_settings(
                _tariffs_config_payload(),
                tmpdir,
                TRIAL_ENABLED=True,
                TRIAL_DURATION_DAYS=3,
                USER_SQUAD_UUIDS="fallback-a,fallback-b",
                TRIAL_SQUAD_UUIDS=" , ",
            )
            service = _make_service(settings)
            service.has_trial_blocking_subscription = AsyncMock(return_value=False)
            service._get_or_create_panel_user_link = AsyncMock(
                return_value=PanelUserLink("panel-user", "panel-sub", "short", False, False, None)
            )
            _configure_persisted_panel_echo(service)
            session = AsyncMock()
            db_user = SimpleNamespace(
                user_id=42,
                telegram_id=42,
                panel_user_uuid="panel-user",
                email=None,
                username="trial-user",
                first_name="Trial",
                last_name="User",
            )

            with (
                patch(
                    "bot.services.subscription_service_impl.trial.user_dal.lock_user_by_id",
                    AsyncMock(return_value=db_user),
                ),
                patch(
                    "bot.services.subscription_service_impl.trial.subscription_dal.deactivate_other_active_subscriptions",
                    AsyncMock(),
                ),
                patch(
                    "bot.services.subscription_service_impl.trial.subscription_dal.upsert_subscription",
                    AsyncMock(),
                ),
            ):
                result = await service.activate_trial_subscription(session, user_id=42)

            self.assertTrue(result["activated"])
            panel_payload = service.panel_service.update_user_details_on_panel.await_args.args[1]
            self.assertEqual(panel_payload["activeInternalSquads"], ["fallback-a", "fallback-b"])

    async def test_activate_trial_rejects_users_with_blocking_subscription_history(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            settings = _make_settings(
                _tariffs_config_payload(),
                tmpdir,
                TRIAL_ENABLED=True,
                TRIAL_DURATION_DAYS=3,
            )
            service = _make_service(settings)
            service.has_trial_blocking_subscription = AsyncMock(return_value=True)
            service._get_or_create_panel_user_link = AsyncMock()
            service.panel_service.update_user_details_on_panel = AsyncMock()
            session = AsyncMock()
            db_user = SimpleNamespace(
                user_id=42,
                telegram_id=42,
                email=None,
                username="trial-user",
                first_name="Trial",
                last_name="User",
            )

            with (
                patch(
                    "bot.services.subscription_service_impl.trial.user_dal.lock_user_by_id",
                    AsyncMock(return_value=db_user),
                ),
                patch(
                    "bot.services.subscription_service_impl.trial.subscription_dal.upsert_subscription",
                    AsyncMock(),
                ) as upsert_subscription,
            ):
                result = await service.activate_trial_subscription(session, user_id=42)

            self.assertFalse(result["activated"])
            self.assertFalse(result["eligible"])
            self.assertEqual(result["message_key"], "trial_already_had_subscription_or_trial")
            service._get_or_create_panel_user_link.assert_not_awaited()
            service.panel_service.update_user_details_on_panel.assert_not_awaited()
            upsert_subscription.assert_not_awaited()

    async def test_activate_subscription_dispatches_traffic_sale_mode(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            settings = _make_settings(_tariffs_config_payload(), tmpdir)
            service = _make_service(settings)
            service._activate_traffic_package = AsyncMock(return_value={"kind": "traffic"})

            result = await service.activate_subscription(
                session=AsyncMock(),
                user_id=42,
                months=3,
                payment_amount=500,
                payment_db_id=9,
                provider="stars",
                sale_mode="traffic@traffic",
            )

            self.assertEqual(result, {"kind": "traffic"})
            service._activate_traffic_package.assert_awaited_once()
            kwargs = service._activate_traffic_package.await_args.kwargs
            self.assertEqual(kwargs["user_id"], 42)
            self.assertEqual(kwargs["traffic_gb"], 3.0)
            self.assertEqual(kwargs["payment_db_id"], 9)
            self.assertEqual(kwargs["provider"], "stars")
            self.assertEqual(kwargs["tariff_key"], "traffic")
            self.assertEqual(kwargs["sale_mode"], "traffic_package")

    async def test_tariff_scoped_activation_rejects_missing_catalog(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            settings = Settings(
                _env_file=None,
                BOT_TOKEN="token",
                POSTGRES_USER="app_user",
                POSTGRES_PASSWORD="app_password",
                TARIFFS_CONFIG_PATH=str(Path(tmpdir) / "missing-tariffs.json"),
            )
            service = _make_service(settings)

            with patch(
                "bot.services.subscription_service_impl.lifecycle.payment_dal.get_payment_by_db_id",
                AsyncMock(return_value=None),
            ):
                result = await service.activate_subscription(
                    session=AsyncMock(),
                    user_id=42,
                    months=1,
                    payment_amount=249,
                    payment_db_id=34,
                    provider="yookassa",
                    sale_mode="subscription@pro",
                )

            self.assertIsNone(result)
            service.panel_service.update_user_details_on_panel.assert_not_awaited()

    async def test_tariff_scoped_activation_rejects_unknown_tariff(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            settings = _make_settings(_tariffs_config_payload(), tmpdir)
            service = _make_service(settings)

            with patch(
                "bot.services.subscription_service_impl.lifecycle.payment_dal.get_payment_by_db_id",
                AsyncMock(return_value=None),
            ):
                result = await service.activate_subscription(
                    session=AsyncMock(),
                    user_id=42,
                    months=1,
                    payment_amount=249,
                    payment_db_id=34,
                    provider="yookassa",
                    sale_mode="subscription@pro",
                )

            self.assertIsNone(result)
            service.panel_service.update_user_details_on_panel.assert_not_awaited()

    async def test_paid_subscription_activation_rejects_missing_tariff_key(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            settings = _make_settings(_tariffs_config_payload(), tmpdir)
            service = _make_service(settings)
            service._record_payment_context = AsyncMock()

            with patch(
                "bot.services.subscription_service_impl.lifecycle.payment_dal.get_payment_by_db_id",
                AsyncMock(return_value=None),
            ):
                result = await service.activate_subscription(
                    session=AsyncMock(),
                    user_id=42,
                    months=1,
                    payment_amount=249,
                    payment_db_id=34,
                    provider="yookassa",
                    sale_mode="subscription",
                )

            self.assertIsNone(result)
            service._record_payment_context.assert_not_awaited()
            service.panel_service.update_user_details_on_panel.assert_not_awaited()

    async def test_period_renewal_reloads_updated_tariff_traffic_baseline(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            payload = _tariffs_config_payload()
            payload["tariffs"][0]["monthly_gb"] = 500
            settings = _make_settings(payload, tmpdir)
            service = _make_service(settings)
            service._record_payment_context = AsyncMock()
            service._get_or_create_panel_user_link_details = AsyncMock(
                return_value=("panel-user", "panel-sub", "short", False)
            )
            service._send_payment_success_email = AsyncMock()
            service.deactivate_panel_managed_internal_overrides = AsyncMock(return_value=0)
            service.build_effective_panel_squad_fields = AsyncMock(return_value={})
            _configure_persisted_panel_echo(
                service,
                initial={"trafficLimitBytes": 500 * GIB},
            )

            now = datetime.now(UTC)
            current_sub = SimpleNamespace(
                subscription_id=10,
                start_date=now - timedelta(days=30),
                end_date=now + timedelta(days=1),
                tariff_key="standard",
                tier_baseline_bytes=1000 * GIB,
                topup_balance_bytes=0,
                extra_hwid_devices=0,
                premium_baseline_bytes=25 * GIB,
                premium_topup_balance_bytes=0,
                premium_topup_used_bytes=0,
                premium_used_bytes=0,
                premium_period_start_at=None,
                regular_bonus_bytes=0,
                regular_unlimited_override=False,
            )
            db_user = SimpleNamespace(
                user_id=42,
                panel_user_uuid="panel-user",
                telegram_id=42,
                username="renewal-user",
                email=None,
                language_code="en",
            )
            payment = SimpleNamespace(
                sale_mode="subscription@standard",
                tariff_key="standard",
                checkout_bundle_snapshot=json.dumps(
                    {
                        "version": 2,
                        "items": [],
                        "active_context": {
                            "subscription_id": 10,
                            "end_at": (current_sub.end_date - timedelta(days=3)).isoformat(),
                        },
                    }
                ),
                purchased_hwid_devices=0,
                hwid_full_price=0,
                hwid_valid_from=None,
                hwid_valid_until=None,
            )
            updated_sub = SimpleNamespace(subscription_id=10)

            with (
                patch(
                    "bot.services.subscription_service_impl.lifecycle_activation.user_dal.get_user_by_id",
                    AsyncMock(return_value=db_user),
                ),
                patch(
                    "bot.services.subscription_service_impl.lifecycle_activation.payment_dal.get_payment_by_db_id",
                    AsyncMock(return_value=payment),
                ),
                patch(
                    "bot.services.subscription_service_impl.lifecycle_activation.subscription_dal.get_active_subscription_by_user_id",
                    AsyncMock(return_value=current_sub),
                ),
                patch(
                    "bot.services.subscription_service_impl.lifecycle_activation.subscription_dal.deactivate_other_active_subscriptions",
                    AsyncMock(),
                ),
                patch(
                    "bot.services.subscription_service_impl.lifecycle_activation.subscription_dal.upsert_subscription",
                    AsyncMock(return_value=updated_sub),
                ) as upsert_subscription,
                patch(
                    "bot.services.subscription_service_impl.lifecycle_activation.tariff_dal.get_hwid_device_entitlement_summary",
                    AsyncMock(return_value={"active_devices": 0, "active_until": None}),
                ),
                patch(
                    "bot.services.subscription_service_impl.traffic.tariff_dal.get_active_flexible_traffic_limits",
                    AsyncMock(return_value={}),
                ),
                patch(
                    "bot.services.tariff_worker_shared.tariff_dal.get_flexible_traffic_limit_history_start",
                    AsyncMock(return_value=None),
                ),
            ):
                rejected = await service.activate_subscription(
                    session=AsyncMock(),
                    user_id=42,
                    months=1,
                    payment_amount=150,
                    payment_db_id=99,
                    provider="qa",
                    sale_mode="subscription@standard",
                )
                self.assertIsNone(rejected)
                upsert_subscription.assert_not_awaited()
                result = await service.activate_subscription(
                    session=AsyncMock(),
                    user_id=42,
                    months=1,
                    payment_amount=150,
                    payment_db_id=99,
                    provider="qa",
                    sale_mode="subscription@standard",
                    allow_subscription_end_change=True,
                )

            self.assertIsNotNone(result)
            sub_payload = upsert_subscription.await_args.args[1]
            self.assertEqual(sub_payload["end_date"], add_months(current_sub.end_date, 1))
            self.assertEqual(sub_payload["tier_baseline_bytes"], 500 * GIB)
            self.assertEqual(sub_payload["traffic_limit_bytes"], 500 * GIB)
            panel_payload = service.panel_service.update_user_details_on_panel.await_args.args[1]
            self.assertEqual(panel_payload["trafficLimitBytes"], 500 * GIB)

    async def test_paid_activation_from_trial_applies_day_strategy_and_checkout_terms(self):
        cases = (
            (False, "add_remaining"),
            (False, "start_from_payment"),
            (True, "add_remaining"),
        )
        for expired, trial_days_strategy in cases:
            with (
                self.subTest(expired=expired, trial_days_strategy=trial_days_strategy),
                patch("db.dal.reward_dal.permanent_traffic", AsyncMock(return_value=(0, 0))),
                tempfile.TemporaryDirectory() as tmpdir,
            ):
                payload = _tariffs_config_payload()
                payload["tariffs"][0]["premium_squad_uuids"] = []
                payload["tariffs"][0]["premium_monthly_gb"] = 0
                settings = _make_settings(
                    payload,
                    tmpdir,
                    TRIAL_SQUAD_UUIDS="trial-main",
                    TRIAL_PREMIUM_SQUAD_UUIDS="trial-premium",
                )
                service = _make_service(settings)
                service._record_payment_context = AsyncMock()
                service._get_or_create_panel_user_link_details = AsyncMock(
                    return_value=("panel-user", "panel-sub", "short", False)
                )
                service._send_payment_success_email = AsyncMock()
                service.deactivate_panel_managed_internal_overrides = AsyncMock(return_value=2)
                service.build_effective_panel_squad_fields = AsyncMock(
                    return_value={
                        "activeInternalSquads": ["main-squad", "shared-squad"],
                    }
                )
                _configure_persisted_panel_echo(
                    service,
                    initial={
                        "activeInternalSquads": ["trial-main", "trial-premium"],
                    },
                )

                now = datetime.now(UTC)
                trial_sub = SimpleNamespace(
                    subscription_id=10,
                    start_date=now - timedelta(days=3),
                    end_date=now - timedelta(hours=1) if expired else now + timedelta(days=1),
                    tariff_key=None,
                    provider="trial",
                    status_from_panel="TRIAL",
                    topup_balance_bytes=0,
                    extra_hwid_devices=0,
                    premium_topup_balance_bytes=0,
                    premium_topup_used_bytes=0,
                    premium_used_bytes=0,
                    premium_period_start_at=None,
                    regular_bonus_bytes=0,
                    regular_unlimited_override=False,
                )
                db_user = SimpleNamespace(
                    user_id=42,
                    panel_user_uuid="panel-user",
                    telegram_id=42,
                    username="trial-user",
                    email=None,
                    language_code="en",
                )
                payment = SimpleNamespace(
                    purchased_hwid_devices=0,
                    hwid_full_price=0,
                    hwid_valid_from=None,
                    hwid_valid_until=None,
                    subscription_duration_months=1,
                    subscription_duration_days=30,
                    period_semantics="fixed_days",
                    checkout_bundle_snapshot=(
                        json.dumps(
                            {
                                "version": 3,
                                "tariff_key": "standard",
                                "months": 1,
                                "duration_days": 30,
                                "addon_period_factor": 1,
                                "base_subscription_amount": 150,
                                "addons_amount": 40,
                                "trial_days_strategy": trial_days_strategy,
                                "items": [
                                    {
                                        "kind": "traffic",
                                        "extra_units": 50,
                                        "total_units": 150,
                                        "future_amount": 40,
                                        "future_stars_amount": 20,
                                        "immediate_applies": True,
                                    }
                                ],
                                "active_context": {
                                    "subscription_id": 10,
                                    "tariff_key": None,
                                    "end_at": trial_sub.end_date.isoformat(),
                                },
                            }
                        )
                        if not expired
                        else None
                    ),
                )
                latest_panel_sub = AsyncMock(return_value=trial_sub)
                create_flexible_limit = AsyncMock()

                with (
                    patch(
                        "bot.services.subscription_service_impl.lifecycle_activation.user_dal.get_user_by_id",
                        AsyncMock(return_value=db_user),
                    ),
                    patch(
                        "bot.services.subscription_service_impl.lifecycle_activation.payment_dal.get_payment_by_db_id",
                        AsyncMock(return_value=payment),
                    ),
                    patch(
                        "bot.services.subscription_service_impl.lifecycle_activation.subscription_dal.get_active_subscription_by_user_id",
                        AsyncMock(return_value=None if expired else trial_sub),
                    ),
                    patch(
                        "bot.services.subscription_service_impl.lifecycle_activation.subscription_dal.get_active_subscription_by_user_id_for_update",
                        AsyncMock(return_value=None if expired else trial_sub),
                    ),
                    patch(
                        "bot.services.subscription_service_impl.lifecycle_activation.subscription_dal.get_subscription_by_panel_subscription_uuid",
                        latest_panel_sub,
                    ),
                    patch(
                        "bot.services.subscription_service_impl.lifecycle_activation.subscription_dal.deactivate_other_active_subscriptions",
                        AsyncMock(),
                    ),
                    patch(
                        "bot.services.subscription_service_impl.lifecycle_activation.subscription_dal.upsert_subscription",
                        AsyncMock(return_value=SimpleNamespace(subscription_id=10)),
                    ),
                    patch(
                        "bot.services.subscription_service_impl.lifecycle_activation.tariff_dal.get_hwid_device_entitlement_summary",
                        AsyncMock(return_value={"active_devices": 0, "active_until": None}),
                    ),
                    patch(
                        "bot.services.subscription_service_impl.lifecycle_activation.tariff_dal.create_flexible_traffic_limit",
                        create_flexible_limit,
                    ),
                ):
                    activation_started_at = datetime.now(UTC)
                    result = await service.activate_subscription(
                        session=AsyncMock(),
                        user_id=42,
                        months=1,
                        payment_amount=190,
                        payment_db_id=99,
                        provider="qa",
                        sale_mode="subscription@standard",
                    )
                    activation_finished_at = datetime.now(UTC)

                self.assertIsNotNone(result)
                cleanup_kwargs = (
                    service.deactivate_panel_managed_internal_overrides.await_args.kwargs
                )
                self.assertEqual(cleanup_kwargs["user_id"], 42)
                self.assertEqual(cleanup_kwargs["panel_user_uuid"], "panel-user")
                self.assertEqual(
                    cleanup_kwargs["managed_internal_squads"],
                    ["trial-main", "trial-premium"],
                )
                squad_kwargs = service.build_effective_panel_squad_fields.await_args.kwargs
                self.assertEqual(
                    squad_kwargs["managed_internal_squads"],
                    ["main-squad", "shared-squad"],
                )
                self.assertEqual(
                    squad_kwargs["override_detection_managed_internal_squads"],
                    [
                        "trial-main",
                        "trial-premium",
                        "main-squad",
                        "shared-squad",
                    ],
                )
                panel_payload = service.panel_service.update_user_details_on_panel.await_args.args[
                    1
                ]
                self.assertEqual(
                    panel_payload["activeInternalSquads"],
                    ["main-squad", "shared-squad"],
                )
                if expired:
                    latest_panel_sub.assert_awaited_once_with(
                        ANY,
                        "panel-sub",
                    )
                    create_flexible_limit.assert_not_awaited()
                else:
                    latest_panel_sub.assert_not_awaited()
                    assert result is not None
                    if trial_days_strategy == "add_remaining":
                        self.assertEqual(
                            result["end_date"], trial_sub.end_date + timedelta(days=30)
                        )
                        self.assertEqual(create_flexible_limit.await_count, 2)
                    else:
                        self.assertGreaterEqual(
                            result["end_date"], activation_started_at + timedelta(days=30)
                        )
                        self.assertLessEqual(
                            result["end_date"], activation_finished_at + timedelta(days=30)
                        )
                        self.assertEqual(create_flexible_limit.await_count, 1)
                    self.assertEqual(panel_payload["trafficLimitBytes"], 150 * GIB)

    async def test_period_purchase_after_traffic_starts_now_and_carries_remaining_package(
        self,
    ):
        payload = _tariffs_config_payload()
        payload["tariffs"][0]["traffic_limit_strategy"] = "WEEK"
        with tempfile.TemporaryDirectory() as tmpdir:
            settings = _make_settings(payload, tmpdir)
            service = _make_service(settings)
            service._get_or_create_panel_user_link_details = AsyncMock(
                return_value=("panel-user", "panel-sub", "short", False)
            )
            service._send_payment_success_email = AsyncMock()
            service.build_effective_panel_squad_fields = AsyncMock(
                return_value={"activeInternalSquads": ["main-squad", "shared-squad"]}
            )
            _configure_persisted_panel_echo(
                service,
                initial={
                    "usedTrafficBytes": 15 * GIB,
                    "trafficLimitBytes": 50 * GIB,
                },
            )
            session = AsyncMock()
            db_user = SimpleNamespace(
                user_id=42,
                telegram_id=42,
                panel_user_uuid="panel-user",
                email=None,
                username="traffic-user",
                first_name="Traffic",
                last_name="User",
                language_code="en",
            )
            active_traffic = SimpleNamespace(
                subscription_id=7,
                user_id=42,
                panel_user_uuid="panel-user",
                panel_subscription_uuid="panel-sub",
                tariff_key="traffic",
                start_date=datetime.now(UTC) - timedelta(days=1),
                end_date=datetime(2099, 1, 1, tzinfo=UTC),
                duration_months=0,
                traffic_limit_bytes=50 * GIB,
                traffic_used_bytes=15 * GIB,
                topup_balance_bytes=50 * GIB,
                premium_topup_balance_bytes=0,
                premium_topup_used_bytes=0,
                premium_used_bytes=0,
                premium_period_start_at=None,
                extra_hwid_devices=0,
                regular_bonus_bytes=0,
                regular_unlimited_override=False,
                last_notification_sent=None,
            )
            payment = SimpleNamespace(
                payment_id=31,
                purchased_hwid_devices=0,
                hwid_full_price=0,
                hwid_valid_from=None,
                hwid_valid_until=None,
                sale_mode=None,
                tariff_key=None,
                purchased_gb=None,
            )

            async def upsert_subscription(_session, payload):
                return SimpleNamespace(subscription_id=7, **payload)

            with (
                patch(
                    "bot.services.subscription_service_impl.lifecycle_activation.user_dal.get_user_by_id",
                    AsyncMock(return_value=db_user),
                ),
                patch(
                    "bot.services.subscription_service_impl.lifecycle_activation.payment_dal.get_payment_by_db_id",
                    AsyncMock(return_value=payment),
                ),
                patch(
                    "bot.services.subscription_service_impl.lifecycle_activation.subscription_dal.get_active_subscription_by_user_id",
                    AsyncMock(return_value=active_traffic),
                ),
                patch(
                    "bot.services.subscription_service_impl.lifecycle_activation.subscription_dal.deactivate_other_active_subscriptions",
                    AsyncMock(),
                ),
                patch(
                    "bot.services.subscription_service_impl.lifecycle_activation.subscription_dal.upsert_subscription",
                    AsyncMock(side_effect=upsert_subscription),
                ) as upsert,
                patch(
                    "bot.services.subscription_service_impl.lifecycle_activation.tariff_dal.get_hwid_device_entitlement_summary",
                    AsyncMock(return_value={"active_devices": 0, "active_until": None}),
                ),
                patch(
                    "bot.services.subscription_service_impl.payments.user_billing_dal.user_has_saved_payment_method",
                    AsyncMock(return_value=False),
                ),
                patch(
                    "bot.services.subscription_service_impl.lifecycle_activation.record_subscription_panel_activity",
                    AsyncMock(),
                ),
            ):
                before = datetime.now(UTC)
                result = await service.activate_subscription(
                    session=session,
                    user_id=42,
                    months=1,
                    payment_amount=150,
                    payment_db_id=31,
                    provider="qa",
                    sale_mode="subscription@standard",
                )

            payload = upsert.await_args.args[1]
            self.assertIsNotNone(result)
            self.assertGreaterEqual(payload["start_date"], before)
            self.assertLess(payload["end_date"], datetime(2099, 1, 1, tzinfo=UTC))
            self.assertEqual(payload["topup_balance_bytes"], 35 * GIB)
            self.assertEqual(payload["traffic_limit_bytes"], 135 * GIB)
            create_options = service._get_or_create_panel_user_link_details.await_args.kwargs[
                "create_options"
            ]
            self.assertEqual(create_options.default_traffic_limit_strategy, "WEEK")
            panel_payload = service.panel_service.update_user_details_on_panel.await_args.args[1]
            self.assertEqual(panel_payload["trafficLimitBytes"], 135 * GIB)
            self.assertEqual(panel_payload["trafficLimitStrategy"], "WEEK")

    async def test_traffic_purchase_after_period_does_not_carry_monthly_baseline(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            settings = _make_settings(_tariffs_config_payload(), tmpdir)
            service = _make_service(settings)
            service._get_or_create_panel_user_link_details = AsyncMock(
                return_value=("panel-user", "panel-sub", "short", False)
            )
            service._send_payment_success_email = AsyncMock()
            service._active_hwid_extra_devices_for_sub = AsyncMock(return_value=0)
            service.build_effective_panel_squad_fields = AsyncMock(
                return_value={"activeInternalSquads": ["traffic-squad"]}
            )
            _configure_persisted_panel_echo(
                service,
                initial={
                    "usedTrafficBytes": 0,
                    "trafficLimitBytes": 110 * GIB,
                },
            )
            session = AsyncMock()
            db_user = SimpleNamespace(
                user_id=42,
                telegram_id=42,
                panel_user_uuid="panel-user",
                email=None,
                username="period-user",
                first_name="Period",
                last_name="User",
                language_code="en",
            )
            active_period = SimpleNamespace(
                subscription_id=8,
                user_id=42,
                panel_user_uuid="panel-user",
                panel_subscription_uuid="panel-sub",
                tariff_key="standard",
                start_date=datetime.now(UTC),
                end_date=datetime.now(UTC) + timedelta(days=30),
                duration_months=1,
                traffic_limit_bytes=110 * GIB,
                traffic_used_bytes=0,
                tier_baseline_bytes=100 * GIB,
                topup_balance_bytes=10 * GIB,
                premium_topup_balance_bytes=0,
                premium_topup_used_bytes=0,
                premium_used_bytes=0,
                premium_period_start_at=None,
                extra_hwid_devices=0,
                hwid_device_limit=3,
                regular_bonus_bytes=0,
                regular_unlimited_override=False,
            )
            payment = SimpleNamespace(
                payment_id=32,
                sale_mode=None,
                tariff_key=None,
                purchased_gb=None,
            )

            async def upsert_subscription(_session, payload):
                return SimpleNamespace(subscription_id=8, **payload)

            with (
                patch(
                    "bot.services.subscription_service_impl.traffic.user_dal.get_user_by_id",
                    AsyncMock(return_value=db_user),
                ),
                patch(
                    "bot.services.subscription_service_impl.traffic.payment_dal.get_payment_by_db_id",
                    AsyncMock(return_value=payment),
                ),
                patch(
                    "bot.services.subscription_service_impl.traffic.subscription_dal.get_active_subscription_by_user_id",
                    AsyncMock(return_value=active_period),
                ),
                patch(
                    "bot.services.subscription_service_impl.traffic.subscription_dal.deactivate_other_active_subscriptions",
                    AsyncMock(),
                ),
                patch(
                    "bot.services.subscription_service_impl.traffic.subscription_dal.upsert_subscription",
                    AsyncMock(side_effect=upsert_subscription),
                ) as upsert,
                patch(
                    "bot.services.subscription_service_impl.traffic.tariff_dal.create_traffic_topup",
                    AsyncMock(),
                ),
                patch(
                    "bot.services.subscription_service_impl.traffic.tariff_dal.clear_period_warnings",
                    AsyncMock(return_value=0),
                ) as clear_warnings,
                patch(
                    "bot.services.subscription_service_impl.traffic.record_subscription_panel_activity",
                    AsyncMock(),
                ),
            ):
                result = await service._activate_traffic_package(
                    session=session,
                    user_id=42,
                    traffic_gb=50,
                    payment_amount=400,
                    payment_db_id=32,
                    provider="qa",
                    tariff_key="traffic",
                    sale_mode="traffic_package",
                )

            payload = upsert.await_args.args[1]
            self.assertIsNotNone(result)
            self.assertEqual(payload["topup_balance_bytes"], 60 * GIB)
            self.assertEqual(payload["traffic_limit_bytes"], 60 * GIB)
            self.assertEqual(payload["tier_baseline_bytes"], 0)
            self.assertEqual(payload["tariff_key"], "traffic")
            clear_warnings.assert_awaited_once_with(session, 8)
            create_options = service._get_or_create_panel_user_link_details.await_args.kwargs[
                "create_options"
            ]
            self.assertEqual(create_options.default_traffic_limit_bytes, 60 * GIB)
            self.assertEqual(create_options.specific_squad_uuids, ("traffic-squad",))
            self.assertEqual(create_options.default_traffic_limit_strategy, "NO_RESET")

    async def test_repeated_traffic_purchase_adds_to_actual_remaining_balance(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            settings = _make_settings(_tariffs_config_payload(), tmpdir)
            service = _make_service(settings)
            service._get_or_create_panel_user_link_details = AsyncMock(
                return_value=("panel-user", "panel-sub", "short", False)
            )
            service._send_payment_success_email = AsyncMock()
            service._active_hwid_extra_devices_for_sub = AsyncMock(return_value=0)
            service.build_effective_panel_squad_fields = AsyncMock(return_value={})
            _configure_persisted_panel_echo(
                service,
                initial={
                    "usedTrafficBytes": 15 * GIB,
                    "trafficLimitBytes": 50 * GIB,
                },
            )
            session = AsyncMock()
            db_user = SimpleNamespace(
                user_id=42,
                telegram_id=42,
                panel_user_uuid="panel-user",
                email=None,
                username="traffic-user",
                first_name="Traffic",
                last_name="User",
                language_code="en",
            )
            original_start = datetime.now(UTC) - timedelta(days=90)
            active_traffic = SimpleNamespace(
                subscription_id=9,
                user_id=42,
                panel_user_uuid="panel-user",
                panel_subscription_uuid="panel-sub",
                tariff_key="traffic",
                start_date=original_start,
                end_date=datetime(2099, 1, 1, tzinfo=UTC),
                traffic_limit_bytes=50 * GIB,
                traffic_used_bytes=15 * GIB,
                topup_balance_bytes=50 * GIB,
                extra_hwid_devices=0,
                regular_bonus_bytes=0,
                regular_unlimited_override=False,
            )
            payment = SimpleNamespace(
                payment_id=33, sale_mode=None, tariff_key=None, purchased_gb=None
            )

            async def upsert_subscription(_session, payload):
                return SimpleNamespace(subscription_id=9, **payload)

            with (
                patch(
                    "bot.services.subscription_service_impl.traffic.user_dal.get_user_by_id",
                    AsyncMock(return_value=db_user),
                ),
                patch(
                    "bot.services.subscription_service_impl.traffic.payment_dal.get_payment_by_db_id",
                    AsyncMock(return_value=payment),
                ),
                patch(
                    "bot.services.subscription_service_impl.traffic.subscription_dal.get_active_subscription_by_user_id",
                    AsyncMock(return_value=active_traffic),
                ),
                patch(
                    "bot.services.subscription_service_impl.traffic.subscription_dal.deactivate_other_active_subscriptions",
                    AsyncMock(),
                ),
                patch(
                    "bot.services.subscription_service_impl.traffic.subscription_dal.upsert_subscription",
                    AsyncMock(side_effect=upsert_subscription),
                ) as upsert,
                patch(
                    "bot.services.subscription_service_impl.traffic.tariff_dal.create_traffic_topup",
                    AsyncMock(),
                ),
                patch(
                    "bot.services.subscription_service_impl.traffic.record_subscription_panel_activity",
                    AsyncMock(),
                ),
            ):
                await service._activate_traffic_package(
                    session=session,
                    user_id=42,
                    traffic_gb=50,
                    payment_amount=400,
                    payment_db_id=33,
                    provider="qa",
                    tariff_key="traffic",
                    sale_mode="traffic_package",
                )

            payload = upsert.await_args.args[1]
            self.assertEqual(payload["start_date"], original_start)
            self.assertEqual(payload["topup_balance_bytes"], 85 * GIB)
            self.assertEqual(payload["traffic_limit_bytes"], 100 * GIB)

    async def test_period_to_traffic_switch_keeps_only_paid_topup_remainder(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            settings = _make_settings(_tariffs_config_payload(), tmpdir)
            service = _make_service(settings)
            service.build_effective_panel_squad_fields = AsyncMock(
                return_value={"activeInternalSquads": ["traffic-squad"]}
            )
            _configure_persisted_panel_echo(
                service,
                initial={
                    "usedTrafficBytes": 120 * GIB,
                    "trafficLimitBytes": 130 * GIB,
                },
            )
            session = AsyncMock()
            user = SimpleNamespace(
                user_id=42,
                telegram_id=42,
                panel_user_uuid="panel-user",
                email=None,
                username="period-user",
                first_name="Period",
                last_name="User",
            )
            sub = SimpleNamespace(
                subscription_id=10,
                user_id=42,
                panel_user_uuid="panel-user",
                panel_subscription_uuid="panel-sub",
                tariff_key="standard",
                start_date=datetime.now(UTC) - timedelta(days=10),
                end_date=datetime.now(UTC) + timedelta(days=20),
                effective_monthly_price_rub=150,
                premium_topup_balance_bytes=0,
                premium_topup_used_bytes=0,
                premium_used_bytes=0,
                topup_balance_bytes=30 * GIB,
                regular_bonus_bytes=0,
                regular_unlimited_override=False,
                traffic_used_bytes=120 * GIB,
                traffic_limit_bytes=130 * GIB,
                extra_hwid_devices=0,
                hwid_device_limit=3,
            )

            async def update_subscription(_session, _subscription_id, update_data):
                return SimpleNamespace(**{**sub.__dict__, **update_data})

            with (
                patch(
                    "bot.services.subscription_service_impl.lifecycle_switch.user_dal.get_user_by_id",
                    AsyncMock(return_value=user),
                ),
                patch(
                    "bot.services.subscription_service_impl.lifecycle_switch.subscription_dal.get_active_subscription_by_user_id",
                    AsyncMock(return_value=sub),
                ),
                patch.object(
                    service,
                    "calculate_tariff_switch_options_with_hwid",
                    AsyncMock(
                        return_value={
                            "mode": "period_to_traffic",
                            "remaining_days": 20,
                            "converted_gb": 5,
                            "converted_hwid_value_rub": 0,
                            "convertible_hwid_purchase_ids": [],
                        }
                    ),
                ),
                patch(
                    "bot.services.subscription_service_impl.lifecycle_switch.tariff_dal.sum_active_hwid_devices",
                    AsyncMock(return_value=0),
                ),
                patch(
                    "bot.services.subscription_service_impl.lifecycle_switch.subscription_dal.update_subscription",
                    AsyncMock(side_effect=update_subscription),
                ) as update_sub,
                patch(
                    "bot.services.subscription_service_impl.lifecycle_switch.subscription_dal.deactivate_other_active_subscriptions",
                    AsyncMock(),
                ),
                patch(
                    "bot.services.subscription_service_impl.lifecycle_switch.tariff_dal.create_tariff_change",
                    AsyncMock(),
                ),
                patch(
                    "bot.services.subscription_service_impl.lifecycle_switch.tariff_dal.create_traffic_topup",
                    AsyncMock(),
                ) as create_topup,
                patch(
                    "bot.services.subscription_service_impl.lifecycle_switch.record_subscription_panel_activity",
                    AsyncMock(),
                ),
            ):
                result = await service.switch_tariff_without_payment(
                    session=session,
                    user_id=42,
                    target_tariff_key="traffic",
                    mode="convert_days_to_gb",
                )

            self.assertEqual(result["tariff_key"], "traffic")
            update_data = update_sub.await_args.args[2]
            self.assertEqual(update_data["topup_balance_bytes"], 15 * GIB)
            self.assertEqual(update_data["traffic_limit_bytes"], 135 * GIB)
            self.assertEqual(update_data["traffic_used_bytes"], 120 * GIB)
            self.assertEqual(update_data["tier_baseline_bytes"], 0)
            self.assertEqual(update_data["tariff_binding_source"], "user")
            panel_payload = service.panel_service.update_user_details_on_panel.await_args.args[1]
            self.assertEqual(panel_payload["trafficLimitBytes"], 135 * GIB)
            create_topup.assert_awaited_once()
            self.assertEqual(create_topup.await_args.kwargs["purchased_bytes"], 5 * GIB)

    async def test_activate_subscription_dispatches_regular_topup_sale_mode(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            settings = _make_settings(_tariffs_config_payload(), tmpdir)
            service = _make_service(settings)
            service.activate_topup = AsyncMock(return_value={"kind": "topup"})

            result = await service.activate_subscription(
                session=AsyncMock(),
                user_id=42,
                months=1,
                payment_amount=250,
                payment_db_id=10,
                provider="yookassa",
                sale_mode="topup@standard",
                traffic_gb=12.5,
            )

            self.assertEqual(result, {"kind": "topup"})
            service.activate_topup.assert_awaited_once()
            kwargs = service.activate_topup.await_args.kwargs
            self.assertEqual(kwargs["user_id"], 42)
            self.assertEqual(kwargs["tariff_key"], "standard")
            self.assertEqual(kwargs["traffic_gb"], 12.5)
            self.assertEqual(kwargs["payment_amount"], 250)
            self.assertEqual(kwargs["payment_db_id"], 10)

    async def test_activate_subscription_regular_topup_uses_active_subscription_tariff(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            settings = _make_settings(_tariffs_config_payload(), tmpdir)
            service = _make_service(settings)
            service.activate_topup = AsyncMock(return_value={"kind": "topup"})
            session = AsyncMock()
            active_user = SimpleNamespace(panel_user_uuid="panel-user")
            active_sub = SimpleNamespace(tariff_key="standard")

            with (
                patch(
                    "bot.services.subscription_service_impl.lifecycle.user_dal.get_user_by_id",
                    AsyncMock(return_value=active_user),
                ) as get_user,
                patch(
                    "bot.services.subscription_service_impl.lifecycle.subscription_dal.get_active_subscription_by_user_id",
                    AsyncMock(return_value=active_sub),
                ) as get_active_subscription,
            ):
                result = await service.activate_subscription(
                    session=session,
                    user_id=42,
                    months=7,
                    payment_amount=250,
                    payment_db_id=10,
                    provider="yookassa",
                    sale_mode="topup",
                    traffic_gb=None,
                )

            self.assertEqual(result, {"kind": "topup"})
            get_user.assert_awaited_once_with(session, 42)
            get_active_subscription.assert_awaited_once_with(session, 42, "panel-user")
            service.activate_topup.assert_awaited_once()
            kwargs = service.activate_topup.await_args.kwargs
            self.assertEqual(kwargs["tariff_key"], "standard")
            self.assertEqual(kwargs["traffic_gb"], 7.0)

    async def test_activate_subscription_regular_topup_without_active_subscription_returns_none(
        self,
    ):
        with tempfile.TemporaryDirectory() as tmpdir:
            settings = _make_settings(_tariffs_config_payload(), tmpdir)
            service = _make_service(settings)
            service.activate_topup = AsyncMock(return_value={"kind": "topup"})
            session = AsyncMock()

            with (
                patch(
                    "bot.services.subscription_service_impl.lifecycle.user_dal.get_user_by_id",
                    AsyncMock(return_value=SimpleNamespace(panel_user_uuid="panel-user")),
                ),
                patch(
                    "bot.services.subscription_service_impl.lifecycle.subscription_dal.get_active_subscription_by_user_id",
                    AsyncMock(return_value=None),
                ),
            ):
                result = await service.activate_subscription(
                    session=session,
                    user_id=42,
                    months=7,
                    payment_amount=250,
                    payment_db_id=10,
                    sale_mode="topup",
                )

            self.assertIsNone(result)
            service.activate_topup.assert_not_awaited()

    async def test_activate_subscription_dispatches_premium_topup_sale_mode(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            settings = _make_settings(_tariffs_config_payload(), tmpdir)
            service = _make_service(settings)
            service.activate_premium_topup = AsyncMock(return_value={"kind": "premium"})

            result = await service.activate_subscription(
                session=AsyncMock(),
                user_id=77,
                months=1,
                payment_amount=350,
                payment_db_id=11,
                provider="cryptopay",
                sale_mode="premium_topup|standard",
                traffic_gb=20,
            )

            self.assertEqual(result, {"kind": "premium"})
            service.activate_premium_topup.assert_awaited_once()
            kwargs = service.activate_premium_topup.await_args.kwargs
            self.assertEqual(kwargs["user_id"], 77)
            self.assertEqual(kwargs["tariff_key"], "standard")
            self.assertEqual(kwargs["traffic_gb"], 20)
            self.assertEqual(kwargs["provider"], "cryptopay")

    async def test_activate_subscription_premium_topup_uses_active_subscription_tariff(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            settings = _make_settings(_tariffs_config_payload(), tmpdir)
            service = _make_service(settings)
            service.activate_premium_topup = AsyncMock(return_value={"kind": "premium"})
            session = AsyncMock()
            active_user = SimpleNamespace(panel_user_uuid="panel-user")
            active_sub = SimpleNamespace(tariff_key="standard")

            with (
                patch(
                    "bot.services.subscription_service_impl.lifecycle.user_dal.get_user_by_id",
                    AsyncMock(return_value=active_user),
                ) as get_user,
                patch(
                    "bot.services.subscription_service_impl.lifecycle.subscription_dal.get_active_subscription_by_user_id",
                    AsyncMock(return_value=active_sub),
                ) as get_active_subscription,
            ):
                result = await service.activate_subscription(
                    session=session,
                    user_id=77,
                    months=9,
                    payment_amount=350,
                    payment_db_id=11,
                    provider="cryptopay",
                    sale_mode="premium_topup",
                    traffic_gb=None,
                )

            self.assertEqual(result, {"kind": "premium"})
            get_user.assert_awaited_once_with(session, 77)
            get_active_subscription.assert_awaited_once_with(session, 77, "panel-user")
            service.activate_premium_topup.assert_awaited_once()
            kwargs = service.activate_premium_topup.await_args.kwargs
            self.assertEqual(kwargs["tariff_key"], "standard")
            self.assertEqual(kwargs["traffic_gb"], 9.0)
            self.assertEqual(kwargs["provider"], "cryptopay")

    async def test_activate_subscription_premium_topup_without_active_subscription_returns_none(
        self,
    ):
        with tempfile.TemporaryDirectory() as tmpdir:
            settings = _make_settings(_tariffs_config_payload(), tmpdir)
            service = _make_service(settings)
            service.activate_premium_topup = AsyncMock(return_value={"kind": "premium"})
            session = AsyncMock()

            with (
                patch(
                    "bot.services.subscription_service_impl.lifecycle.user_dal.get_user_by_id",
                    AsyncMock(return_value=SimpleNamespace(panel_user_uuid="panel-user")),
                ),
                patch(
                    "bot.services.subscription_service_impl.lifecycle.subscription_dal.get_active_subscription_by_user_id",
                    AsyncMock(return_value=None),
                ),
            ):
                result = await service.activate_subscription(
                    session=session,
                    user_id=77,
                    months=9,
                    payment_amount=350,
                    payment_db_id=11,
                    sale_mode="premium_topup",
                )

            self.assertIsNone(result)
            service.activate_premium_topup.assert_not_awaited()

    async def test_activate_subscription_dispatches_hwid_device_sale_mode(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            settings = _make_settings(_tariffs_config_payload(), tmpdir)
            service = _make_service(settings)
            service.activate_hwid_device_topup = AsyncMock(return_value={"kind": "hwid"})

            result = await service.activate_subscription(
                session=AsyncMock(),
                user_id=88,
                months=2,
                payment_amount=150,
                payment_db_id=12,
                sale_mode="hwid_devices@standard",
            )

            self.assertEqual(result, {"kind": "hwid"})
            service.activate_hwid_device_topup.assert_awaited_once()
            kwargs = service.activate_hwid_device_topup.await_args.kwargs
            self.assertEqual(kwargs["user_id"], 88)
            self.assertEqual(kwargs["device_count"], 2)
            self.assertEqual(kwargs["tariff_key"], "standard")
            self.assertEqual(kwargs["payment_db_id"], 12)

    async def test_activate_subscription_records_hwid_renewal_without_inflating_tariff_price(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            settings = _make_settings(_tariffs_config_payload(), tmpdir)
            service = _make_service(settings)
            service._get_or_create_panel_user_link_details = AsyncMock(
                return_value=("panel-user", "short-uuid", "short", False)
            )
            _configure_persisted_panel_echo(service)
            service._send_payment_success_email = AsyncMock()
            now = datetime.now(UTC)
            original_start = now - timedelta(days=120)
            current_end = now + timedelta(days=20)
            provider_end = current_end + timedelta(days=31)
            current_sub = SimpleNamespace(
                subscription_id=10,
                start_date=original_start,
                end_date=current_end,
                tariff_key="standard",
                topup_balance_bytes=0,
                extra_hwid_devices=1,
                premium_topup_balance_bytes=0,
                premium_topup_used_bytes=0,
                premium_used_bytes=0,
                premium_period_start_at=None,
                regular_bonus_bytes=0,
                regular_unlimited_override=False,
            )
            updated_sub = SimpleNamespace(subscription_id=10)
            payment = SimpleNamespace(
                purchased_hwid_devices=1,
                hwid_valid_from=current_end,
                hwid_valid_until=current_end + timedelta(days=30),
                hwid_full_price=50,
                hwid_pricing_period_months=1,
                hwid_proration_ratio=1.0,
            )
            db_user = SimpleNamespace(
                user_id=42,
                panel_user_uuid="panel-user",
                telegram_id=42,
                username="alice",
                email=None,
                language_code="en",
            )

            with (
                patch(
                    "bot.services.subscription_service_impl.lifecycle.user_dal.get_user_by_id",
                    AsyncMock(return_value=db_user),
                ),
                patch(
                    "bot.services.subscription_service_impl.lifecycle.payment_dal.get_payment_by_db_id",
                    AsyncMock(return_value=payment),
                ),
                patch(
                    "bot.services.subscription_service_impl.lifecycle.subscription_dal.get_active_subscription_by_user_id",
                    AsyncMock(return_value=current_sub),
                ),
                patch(
                    "bot.services.subscription_service_impl.lifecycle.subscription_dal.deactivate_other_active_subscriptions",
                    AsyncMock(),
                ),
                patch(
                    "bot.services.subscription_service_impl.lifecycle.subscription_dal.upsert_subscription",
                    AsyncMock(return_value=updated_sub),
                ) as upsert_subscription,
                patch(
                    "bot.services.subscription_service_impl.lifecycle.tariff_dal.get_hwid_device_entitlement_summary",
                    AsyncMock(
                        return_value={
                            "active_devices": 1,
                            "active_until": current_end,
                        }
                    ),
                ),
                patch(
                    "bot.services.subscription_service_impl.lifecycle.tariff_dal.create_hwid_device_purchase",
                    AsyncMock(),
                ) as create_hwid_purchase,
            ):
                result = await service.activate_subscription(
                    session=AsyncMock(),
                    user_id=42,
                    months=1,
                    payment_amount=150,
                    payment_db_id=99,
                    sale_mode="subscription@standard",
                    authoritative_end_at=provider_end,
                )

        self.assertEqual(result["hwid_devices_renewed_count"], 1)
        sub_payload = upsert_subscription.await_args.args[1]
        self.assertEqual(sub_payload["start_date"], original_start)
        self.assertEqual(sub_payload["end_date"], provider_end)
        self.assertEqual(sub_payload["effective_monthly_price_rub"], 100)
        create_options = service._get_or_create_panel_user_link_details.await_args.kwargs[
            "create_options"
        ]
        self.assertEqual(create_options.default_traffic_limit_bytes, 100 * GIB)
        self.assertEqual(
            create_options.specific_squad_uuids,
            ("main-squad", "shared-squad", "premium-squad"),
        )
        self.assertEqual(create_options.hwid_device_limit, 4)
        create_hwid_purchase.assert_awaited_once()
        purchase_kwargs = create_hwid_purchase.await_args.kwargs
        self.assertEqual(purchase_kwargs["payment_id"], 99)
        self.assertEqual(purchase_kwargs["purchased_devices"], 1)
        self.assertEqual(purchase_kwargs["valid_from"], current_end)

    async def test_tribute_term_carries_days_of_the_replaced_provider_across_renewals(self):
        now = datetime.now(UTC)
        carried = timedelta(days=20)
        month = timedelta(days=30)
        tribute_end = now + month
        # current provider, current end, remembered Tribute end, Tribute's new end,
        # expected local end, expected remembered Tribute end
        cases = (
            # The remaining days of another provider are added to Tribute's term once.
            ("yookassa", now + carried, None, tribute_end, tribute_end + carried, tribute_end),
            # A renewal keeps them instead of cutting the end back to Tribute's end.
            (
                "tribute",
                tribute_end + carried,
                tribute_end,
                tribute_end + month,
                tribute_end + month + carried,
                tribute_end + month,
            ),
            # A late renewal carries only the local days still ahead.
            (
                "tribute",
                now + timedelta(days=15),
                now - timedelta(days=5),
                tribute_end,
                tribute_end + timedelta(days=15),
                tribute_end,
            ),
            # Days left from an earlier Tribute term are Tribute's own, not carried.
            ("tribute", now + carried, None, tribute_end, tribute_end, tribute_end),
            # A delayed earlier period moves neither end back.
            (
                "tribute",
                tribute_end + carried,
                tribute_end,
                tribute_end - month,
                tribute_end + carried,
                tribute_end,
            ),
            # A Tribute payment without a term of its own (a product) keeps the
            # remembered Tribute end, so its days also survive the next renewal.
            (
                "tribute",
                tribute_end + carried,
                tribute_end,
                None,
                add_months(tribute_end + carried, 1),
                tribute_end,
            ),
        )
        for current_provider, current_end, remembered, provider_end, end, anchor in cases:
            with (
                self.subTest(provider=current_provider, remembered=remembered, end=provider_end),
                tempfile.TemporaryDirectory() as tmpdir,
            ):
                service = _make_service(_make_settings(_tariffs_config_payload(), tmpdir))
                service._get_or_create_panel_user_link_details = AsyncMock(
                    return_value=("panel-user", "short-uuid", "short", False)
                )
                _configure_persisted_panel_echo(service)
                service._send_payment_success_email = AsyncMock()
                current_sub = SimpleNamespace(
                    subscription_id=10,
                    start_date=now - month,
                    end_date=current_end,
                    provider=current_provider,
                    provider_period_end_at=remembered,
                    tariff_key="standard",
                    topup_balance_bytes=0,
                    extra_hwid_devices=0,
                    premium_topup_balance_bytes=0,
                    premium_topup_used_bytes=0,
                    premium_used_bytes=0,
                    premium_period_start_at=None,
                    regular_bonus_bytes=0,
                    regular_unlimited_override=False,
                )
                db_user = SimpleNamespace(
                    user_id=42,
                    panel_user_uuid="panel-user",
                    telegram_id=42,
                    username="alice",
                    email=None,
                    language_code="en",
                )
                with (
                    patch(
                        "bot.services.subscription_service_impl.lifecycle.user_dal.get_user_by_id",
                        AsyncMock(return_value=db_user),
                    ),
                    patch(
                        "bot.services.subscription_service_impl.lifecycle.payment_dal.get_payment_by_db_id",
                        AsyncMock(return_value=SimpleNamespace()),
                    ),
                    patch(
                        "bot.services.subscription_service_impl.lifecycle.subscription_dal.get_active_subscription_by_user_id",
                        AsyncMock(return_value=current_sub),
                    ),
                    patch(
                        "bot.services.subscription_service_impl.lifecycle.subscription_dal.deactivate_other_active_subscriptions",
                        AsyncMock(),
                    ),
                    patch(
                        "bot.services.subscription_service_impl.lifecycle.subscription_dal.upsert_subscription",
                        AsyncMock(return_value=SimpleNamespace(subscription_id=10)),
                    ) as upsert_subscription,
                    patch(
                        "bot.services.subscription_service_impl.lifecycle.tariff_dal.get_hwid_device_entitlement_summary",
                        AsyncMock(return_value={"active_devices": 0, "active_until": None}),
                    ),
                ):
                    await service.activate_subscription(
                        session=AsyncMock(),
                        user_id=42,
                        months=1,
                        payment_amount=150,
                        payment_db_id=99,
                        provider="tribute",
                        sale_mode="subscription@standard",
                        authoritative_end_at=provider_end,
                    )

                sub_payload = upsert_subscription.await_args.args[1]
                # Carried days count from the activation moment, a few ms after `now`.
                self.assertAlmostEqual(sub_payload["end_date"], end, delta=timedelta(seconds=30))
                self.assertLessEqual(sub_payload["end_date"], end)
                self.assertEqual(sub_payload["provider_period_end_at"], anchor)

    async def test_fixed_day_order_ignores_callback_months_and_current_catalog_periods(self):
        from bot.payment_providers.shared.common import payment_units_for_activation

        for days, is_gift, semantics in (
            (7, False, "fixed_days"),
            (7, False, "provider_managed"),
            (365, False, "fixed_days"),
            (7, True, "fixed_days"),
            (365, True, "fixed_days"),
        ):
            with tempfile.TemporaryDirectory() as tmpdir:
                settings = _make_settings(_tariffs_config_payload(), tmpdir)
                service = _make_service(settings)
                service._get_or_create_panel_user_link_details = AsyncMock(
                    return_value=("panel-user", "short-uuid", "short", False)
                )
                _configure_persisted_panel_echo(service)
                service._send_payment_success_email = AsyncMock()
                now = datetime.now(UTC)
                original_start = now - timedelta(days=120)
                current_end = now + timedelta(days=20)
                provider_end = current_end + timedelta(days=days)
                current_sub = SimpleNamespace(
                    subscription_id=10,
                    start_date=original_start,
                    end_date=current_end,
                    tariff_key="standard",
                    topup_balance_bytes=0,
                    extra_hwid_devices=1,
                    premium_topup_balance_bytes=0,
                    premium_topup_used_bytes=0,
                    premium_used_bytes=0,
                    premium_period_start_at=None,
                    regular_bonus_bytes=0,
                    regular_unlimited_override=False,
                )
                updated_sub = SimpleNamespace(subscription_id=10)
                from bot.services.subscription_order_terms import freeze_subscription_terms

                frozen = freeze_subscription_terms(
                    settings, f"subscription@standard|d{days}" + ("|gift" if is_gift else "")
                )
                await asyncio.to_thread(Path(settings.TARIFFS_CONFIG_PATH).unlink)
                payment = SimpleNamespace(
                    subscription_terms_snapshot=frozen,
                    tariff_key="standard",
                    subscription_duration_days=days,
                    subscription_duration_months=0 if semantics == "provider_managed" else None,
                    period_semantics=semantics,
                    purchased_hwid_devices=1,
                    hwid_valid_from=current_end,
                    hwid_valid_until=current_end + timedelta(days=30),
                    hwid_full_price=50,
                    hwid_pricing_period_months=1,
                    hwid_proration_ratio=1.0,
                )
                if semantics == "provider_managed":
                    self.assertEqual(
                        payment_units_for_activation(payment, f"subscription@standard|d{days}"), 0
                    )
                db_user = SimpleNamespace(
                    user_id=42,
                    panel_user_uuid="panel-user",
                    telegram_id=42,
                    username="alice",
                    email=None,
                    language_code="en",
                )

                with (
                    patch(
                        "bot.services.subscription_service_impl.lifecycle_activation.gift_activation_bonuses",
                        AsyncMock(return_value=(0, 0.0, 0.0)),
                    ),
                    patch(
                        "bot.services.subscription_service_impl.lifecycle.user_dal.get_user_by_id",
                        AsyncMock(return_value=db_user),
                    ),
                    patch(
                        "bot.services.subscription_service_impl.lifecycle.payment_dal.get_payment_by_db_id",
                        AsyncMock(return_value=payment),
                    ),
                    patch(
                        "bot.services.subscription_service_impl.lifecycle.subscription_dal.get_active_subscription_by_user_id",
                        AsyncMock(return_value=current_sub),
                    ),
                    patch(
                        "bot.services.subscription_service_impl.lifecycle.subscription_dal.deactivate_other_active_subscriptions",
                        AsyncMock(),
                    ),
                    patch(
                        "bot.services.subscription_service_impl.lifecycle.subscription_dal.upsert_subscription",
                        AsyncMock(return_value=updated_sub),
                    ) as upsert_subscription,
                    patch(
                        "bot.services.subscription_service_impl.lifecycle.tariff_dal.get_hwid_device_entitlement_summary",
                        AsyncMock(
                            return_value={
                                "active_devices": 1,
                                "active_until": current_end,
                            }
                        ),
                    ),
                    patch(
                        "bot.services.subscription_service_impl.lifecycle.tariff_dal.create_hwid_device_purchase",
                        AsyncMock(),
                    ) as create_hwid_purchase,
                ):
                    result = await service.activate_subscription(
                        session=AsyncMock(),
                        user_id=42,
                        months=0 if semantics == "provider_managed" else 999,
                        payment_amount=150,
                        payment_db_id=99,
                        sale_mode="subscription@standard",
                        provider="gift" if is_gift else "manual",
                    )

            self.assertEqual(result["hwid_devices_renewed_count"], 1)
            sub_payload = upsert_subscription.await_args.args[1]
            self.assertEqual(sub_payload["gift_terms_snapshot"], frozen if is_gift else None)
            if is_gift:
                preserved = service._tariff_for_subscription(SimpleNamespace(**sub_payload))
                assert preserved is not None
                self.assertEqual(preserved.monthly_bytes, 100 * GIB)
                self.assertEqual(preserved.hwid_device_limit, 3)
            self.assertEqual(sub_payload["start_date"], original_start)
            self.assertEqual(sub_payload["end_date"], provider_end)
            self.assertAlmostEqual(sub_payload["effective_monthly_price_rub"], 100 * 30 / days)
            self.assertEqual(sub_payload["duration_days"], days)
            self.assertEqual(sub_payload["period_semantics"], "fixed_days")
            create_options = service._get_or_create_panel_user_link_details.await_args.kwargs[
                "create_options"
            ]
            self.assertEqual(create_options.default_traffic_limit_bytes, 100 * GIB)
            self.assertEqual(
                create_options.specific_squad_uuids,
                ("main-squad", "shared-squad", "premium-squad"),
            )
            self.assertEqual(create_options.hwid_device_limit, 4)
            create_hwid_purchase.assert_awaited_once()
            purchase_kwargs = create_hwid_purchase.await_args.kwargs
            self.assertEqual(purchase_kwargs["payment_id"], 99)
            self.assertEqual(purchase_kwargs["purchased_devices"], 1)
            self.assertEqual(purchase_kwargs["valid_from"], current_end)


class SubscriptionServiceBonusExtensionTests(unittest.IsolatedAsyncioTestCase):
    async def test_promo_bonus_without_active_subscription_uses_default_tariff_squads(self):
        payload = _tariffs_config_payload()
        payload["tariffs"][0]["traffic_limit_strategy"] = "WEEK"
        with tempfile.TemporaryDirectory() as tmpdir:
            settings = _make_settings(
                payload,
                tmpdir,
                USER_TRAFFIC_LIMIT_GB=999,
                USER_EXTERNAL_SQUAD_UUID="external-squad",
            )
            service = _make_service(settings)
            service._get_or_create_panel_user_link_details = AsyncMock(
                return_value=("panel-user", "short-uuid", "short", False)
            )
            _configure_persisted_panel_echo(service)
            updated_sub = SimpleNamespace(
                subscription_id=10,
                end_date=datetime.now(UTC) + timedelta(days=7),
                traffic_limit_bytes=105 * GIB,
                tariff_key="standard",
                hwid_device_limit=3,
            )

            with (
                patch(
                    "db.dal.reward_dal.permanent_traffic",
                    AsyncMock(return_value=(5 * GIB, 2 * GIB)),
                ),
                patch(
                    "bot.services.subscription_service_impl.lifecycle.user_dal.get_user_by_id",
                    AsyncMock(return_value=SimpleNamespace(user_id=42)),
                ),
                patch(
                    "bot.services.subscription_service_impl.lifecycle.subscription_dal.get_active_subscription_by_user_id",
                    AsyncMock(return_value=None),
                ),
                patch(
                    "bot.services.subscription_service_impl.lifecycle.subscription_dal.deactivate_other_active_subscriptions",
                    AsyncMock(),
                ),
                patch(
                    "bot.services.subscription_service_impl.lifecycle.subscription_dal.upsert_subscription",
                    AsyncMock(return_value=updated_sub),
                ) as upsert_subscription,
            ):
                await service.extend_active_subscription_days(
                    session=AsyncMock(),
                    user_id=42,
                    bonus_days=7,
                    reason="promo code HELLO",
                    tariff_key="standard",
                    promo_code_id=17,
                )

            sub_payload = upsert_subscription.await_args.args[1]
            self.assertEqual(sub_payload["tariff_key"], "standard")
            self.assertEqual(sub_payload["traffic_limit_bytes"], 105 * GIB)
            self.assertEqual(sub_payload["tier_baseline_bytes"], 100 * GIB)
            self.assertEqual(sub_payload["regular_bonus_bytes"], 5 * GIB)
            self.assertEqual(sub_payload["premium_bonus_bytes"], 2 * GIB)
            self.assertEqual(sub_payload["premium_baseline_bytes"], 25 * GIB)
            self.assertEqual(sub_payload["hwid_device_limit"], 3)
            self.assertEqual(sub_payload["provider"], "promo")
            self.assertEqual(sub_payload["promo_code_id"], 17)

            create_options = service._get_or_create_panel_user_link_details.await_args.kwargs[
                "create_options"
            ]
            self.assertEqual(create_options.default_traffic_limit_bytes, 105 * GIB)
            self.assertEqual(create_options.default_traffic_limit_strategy, "WEEK")
            self.assertEqual(
                create_options.specific_squad_uuids,
                ("main-squad", "shared-squad", "premium-squad"),
            )
            self.assertEqual(create_options.hwid_device_limit, 3)

            panel_payload = service.panel_service.update_user_details_on_panel.await_args.args[1]
            self.assertEqual(panel_payload["trafficLimitBytes"], 105 * GIB)
            self.assertEqual(panel_payload["trafficLimitStrategy"], "WEEK")
            self.assertEqual(panel_payload["hwidDeviceLimit"], 3)
            self.assertEqual(
                panel_payload["activeInternalSquads"],
                ["main-squad", "shared-squad", "premium-squad"],
            )
            self.assertEqual(panel_payload["externalSquadUuid"], "external-squad")

    async def test_wrong_new_bonus_create_state_deletes_local_and_panel_user(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            settings = _make_settings(_tariffs_config_payload(), tmpdir)
            service = _make_service(settings)
            service._get_or_create_panel_user_link_details = AsyncMock(
                return_value=("panel-user", "short-uuid", "short", True)
            )
            service.panel_service.update_user_details_on_panel = AsyncMock()
            service.panel_service.get_user_by_uuid = AsyncMock(
                return_value={"uuid": "panel-user", "expireAt": "2020-01-01T00:00:00.000Z"}
            )
            service.panel_service.delete_user_from_panel = AsyncMock(return_value=True)
            session = AsyncMock()
            rejected_sub = SimpleNamespace(
                subscription_id=10,
                traffic_limit_bytes=100 * GIB,
                tariff_key="standard",
                hwid_device_limit=3,
            )

            with (
                patch(
                    "bot.services.subscription_service_impl.lifecycle.user_dal.get_user_by_id",
                    AsyncMock(return_value=SimpleNamespace(user_id=42, panel_user_uuid=None)),
                ),
                patch(
                    "bot.services.subscription_service_impl.lifecycle.subscription_dal.get_active_subscription_by_user_id",
                    AsyncMock(return_value=None),
                ),
                patch(
                    "bot.services.subscription_service_impl.lifecycle.subscription_dal.deactivate_other_active_subscriptions",
                    AsyncMock(),
                ),
                patch(
                    "bot.services.subscription_service_impl.lifecycle.subscription_dal.upsert_subscription",
                    AsyncMock(return_value=rejected_sub),
                ),
                patch(
                    "bot.services.subscription_service_impl.lifecycle.subscription_dal.update_subscription",
                    AsyncMock(),
                ) as update_subscription,
                patch(
                    "bot.services.subscription_service_impl.panel_identity.user_dal.update_user",
                    AsyncMock(),
                ) as update_user,
            ):
                result = await service.extend_active_subscription_days(
                    session=session,
                    user_id=42,
                    bonus_days=7,
                    reason="promo code HELLO",
                    tariff_key="standard",
                )

            self.assertIsNone(result)
            session.delete.assert_awaited_once_with(rejected_sub)
            session.flush.assert_awaited_once()
            update_subscription.assert_not_awaited()
            self.assertEqual(service.panel_service.update_user_details_on_panel.await_count, 2)
            service.panel_service.delete_user_from_panel.assert_awaited_once_with("panel-user")
            update_user.assert_awaited_once_with(
                session,
                42,
                {"panel_user_uuid": None},
            )

    async def test_referral_extension_preserves_existing_tariff_limit(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            settings = _make_settings(
                _tariffs_config_payload(),
                tmpdir,
                USER_TRAFFIC_LIMIT_GB=999,
            )
            service = _make_service(settings)
            service._get_or_create_panel_user_link_details = AsyncMock(
                return_value=("panel-user", "short-uuid", "short", False)
            )
            _configure_persisted_panel_echo(service)
            active_sub = SimpleNamespace(
                subscription_id=10,
                end_date=datetime.now(UTC) + timedelta(days=5),
                traffic_limit_bytes=100 * GIB,
                tariff_key="standard",
            )
            updated_sub = SimpleNamespace(
                subscription_id=10,
                end_date=active_sub.end_date + timedelta(days=3),
                traffic_limit_bytes=100 * GIB,
                tariff_key="standard",
            )

            with (
                patch(
                    "bot.services.subscription_service_impl.lifecycle.user_dal.get_user_by_id",
                    AsyncMock(return_value=SimpleNamespace(user_id=42)),
                ),
                patch(
                    "bot.services.subscription_service_impl.lifecycle.subscription_dal.get_active_subscription_by_user_id",
                    AsyncMock(return_value=active_sub),
                ),
                patch(
                    "bot.services.subscription_service_impl.lifecycle.subscription_dal.update_subscription_end_date",
                    AsyncMock(return_value=updated_sub),
                ),
                patch(
                    "bot.services.subscription_service_impl.lifecycle.subscription_dal.update_subscription",
                    AsyncMock(),
                ) as update_subscription,
                patch(
                    "bot.services.subscription_service_impl.lifecycle.tariff_dal.extend_hwid_device_purchases_for_subscription_bonus",
                    AsyncMock(return_value=1),
                ) as extend_hwid,
            ):
                await service.extend_active_subscription_days(
                    session=AsyncMock(),
                    user_id=42,
                    bonus_days=3,
                    reason="referral bonus from Alice",
                )

            update_subscription.assert_not_awaited()
            extend_hwid.assert_awaited_once()
            self.assertEqual(extend_hwid.await_args.kwargs["subscription_id"], 10)
            self.assertEqual(extend_hwid.await_args.kwargs["delta"], timedelta(days=3))
            payload = service.panel_service.update_user_details_on_panel.await_args.args[1]
            self.assertNotIn("trafficLimitBytes", payload)
            self.assertNotIn("trafficLimitStrategy", payload)

    async def test_referral_extension_verifies_missing_patch_expiry_with_panel_lookup(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            settings = _make_settings(
                _tariffs_config_payload(),
                tmpdir,
                USER_TRAFFIC_LIMIT_GB=999,
            )
            service = _make_service(settings)
            service._get_or_create_panel_user_link_details = AsyncMock(
                return_value=("panel-user", "short-uuid", "short", False)
            )
            service.panel_service.update_user_details_on_panel = AsyncMock(
                return_value={"ok": True}
            )

            async def get_panel_user(panel_uuid, *_args, **_kwargs):
                payload = service.panel_service.update_user_details_on_panel.await_args.args[1]
                return {"uuid": panel_uuid, "expireAt": payload["expireAt"]}

            service.panel_service.get_user_by_uuid = AsyncMock(side_effect=get_panel_user)
            current_end = datetime.now(UTC) + timedelta(days=5)
            active_sub = SimpleNamespace(
                subscription_id=10,
                end_date=current_end,
                traffic_limit_bytes=100 * GIB,
                tariff_key="standard",
            )
            updated_sub = SimpleNamespace(
                subscription_id=10,
                end_date=current_end + timedelta(days=3),
                traffic_limit_bytes=100 * GIB,
                tariff_key="standard",
            )

            with (
                patch(
                    "bot.services.subscription_service_impl.lifecycle.user_dal.get_user_by_id",
                    AsyncMock(return_value=SimpleNamespace(user_id=42)),
                ),
                patch(
                    "bot.services.subscription_service_impl.lifecycle.subscription_dal.get_active_subscription_by_user_id",
                    AsyncMock(return_value=active_sub),
                ),
                patch(
                    "bot.services.subscription_service_impl.lifecycle.subscription_dal.update_subscription_end_date",
                    AsyncMock(return_value=updated_sub),
                ),
                patch(
                    "bot.services.subscription_service_impl.lifecycle.tariff_dal.extend_hwid_device_purchases_for_subscription_bonus",
                    AsyncMock(return_value=1),
                ) as extend_hwid,
            ):
                result = await service.extend_active_subscription_days(
                    session=AsyncMock(),
                    user_id=42,
                    bonus_days=3,
                    reason="referral bonus from Alice",
                )

            self.assertEqual(result, current_end + timedelta(days=3))
            service.panel_service.get_user_by_uuid.assert_awaited_once()
            extend_hwid.assert_awaited_once()

    async def test_referral_extension_reverts_when_panel_keeps_old_expiry(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            settings = _make_settings(
                _tariffs_config_payload(),
                tmpdir,
                USER_TRAFFIC_LIMIT_GB=999,
            )
            service = _make_service(settings)
            service._get_or_create_panel_user_link_details = AsyncMock(
                return_value=("panel-user", "short-uuid", "short", False)
            )
            current_end = datetime.now(UTC) + timedelta(days=5)
            service.panel_service.update_user_details_on_panel = AsyncMock(
                return_value={
                    "uuid": "panel-user",
                    "expireAt": current_end.isoformat(timespec="milliseconds").replace(
                        "+00:00", "Z"
                    ),
                }
            )
            active_sub = SimpleNamespace(
                subscription_id=10,
                end_date=current_end,
                traffic_limit_bytes=100 * GIB,
                tariff_key="standard",
                is_active=True,
                status_from_panel="ACTIVE",
                last_notification_sent=datetime(2026, 1, 1, tzinfo=UTC),
            )
            updated_sub = SimpleNamespace(
                **{**active_sub.__dict__, "end_date": current_end + timedelta(days=3)}
            )
            session = AsyncMock()

            with (
                patch(
                    "bot.services.subscription_service_impl.lifecycle.user_dal.get_user_by_id",
                    AsyncMock(return_value=SimpleNamespace(user_id=42)),
                ),
                patch(
                    "bot.services.subscription_service_impl.lifecycle.subscription_dal.get_active_subscription_by_user_id",
                    AsyncMock(return_value=active_sub),
                ),
                patch(
                    "bot.services.subscription_service_impl.lifecycle.subscription_dal.update_subscription_end_date",
                    AsyncMock(return_value=updated_sub),
                ),
                patch(
                    "bot.services.subscription_service_impl.lifecycle.subscription_dal.update_subscription",
                    AsyncMock(return_value=active_sub),
                ) as update_subscription,
                patch(
                    "bot.services.subscription_service_impl.lifecycle.tariff_dal.extend_hwid_device_purchases_for_subscription_bonus",
                    AsyncMock(return_value=1),
                ) as extend_hwid,
            ):
                result = await service.extend_active_subscription_days(
                    session=session,
                    user_id=42,
                    bonus_days=3,
                    reason="referral bonus from Alice",
                )

            self.assertIsNone(result)
            update_subscription.assert_awaited_once_with(
                session,
                10,
                {
                    "end_date": current_end,
                    "last_notification_sent": active_sub.last_notification_sent,
                    "is_active": True,
                    "status_from_panel": "ACTIVE",
                    "tariff_key": "standard",
                    "traffic_limit_bytes": 100 * GIB,
                },
            )
            extend_hwid.assert_not_awaited()

    async def test_admin_extension_can_skip_hwid_purchase_extension(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            settings = _make_settings(
                _tariffs_config_payload(),
                tmpdir,
                USER_TRAFFIC_LIMIT_GB=999,
            )
            service = _make_service(settings)
            service._get_or_create_panel_user_link_details = AsyncMock(
                return_value=("panel-user", "short-uuid", "short", False)
            )
            _configure_persisted_panel_echo(service)
            active_sub = SimpleNamespace(
                subscription_id=10,
                end_date=datetime.now(UTC) + timedelta(days=5),
                traffic_limit_bytes=100 * GIB,
                tariff_key="standard",
            )
            updated_sub = SimpleNamespace(
                subscription_id=10,
                end_date=active_sub.end_date + timedelta(days=3),
                traffic_limit_bytes=100 * GIB,
                tariff_key="standard",
            )

            with (
                patch(
                    "bot.services.subscription_service_impl.lifecycle.user_dal.get_user_by_id",
                    AsyncMock(return_value=SimpleNamespace(user_id=42)),
                ),
                patch(
                    "bot.services.subscription_service_impl.lifecycle.subscription_dal.get_active_subscription_by_user_id",
                    AsyncMock(return_value=active_sub),
                ),
                patch(
                    "bot.services.subscription_service_impl.lifecycle.subscription_dal.update_subscription_end_date",
                    AsyncMock(return_value=updated_sub),
                ),
                patch(
                    "bot.services.subscription_service_impl.lifecycle.tariff_dal.extend_hwid_device_purchases_for_subscription_bonus",
                    AsyncMock(return_value=1),
                ) as extend_hwid,
            ):
                await service.extend_active_subscription_days(
                    session=AsyncMock(),
                    user_id=42,
                    bonus_days=3,
                    reason="admin_extend_subscription_webapp",
                    extend_hwid_devices=False,
                )

            extend_hwid.assert_not_awaited()

    async def test_admin_extension_preserves_manual_hwid_limit_for_selected_tariff(self):
        payload = _tariffs_config_payload()
        payload["tariffs"].append(
            {
                "key": "plus",
                "names": {"en": "Plus"},
                "descriptions": {"en": "Plus period plan"},
                "squad_uuids": ["plus-squad"],
                "premium_squad_uuids": ["plus-premium"],
                "premium_monthly_gb": 50,
                "billing_model": "period",
                "monthly_gb": 200,
                "prices_rub": {"1": 300},
                "prices_stars": {"1": 0},
                "enabled_periods": [1],
                "hwid_device_limit": 5,
                "enabled": True,
            }
        )
        with tempfile.TemporaryDirectory() as tmpdir:
            settings = _make_settings(payload, tmpdir, USER_EXTERNAL_SQUAD_UUID="external-squad")
            service = _make_service(settings)
            service._get_or_create_panel_user_link_details = AsyncMock(
                return_value=("panel-user", "short-uuid", "short", False)
            )
            _configure_persisted_panel_echo(service)
            current_end = datetime.now(UTC) + timedelta(days=5)
            active_sub = SimpleNamespace(
                subscription_id=10,
                end_date=current_end,
                traffic_limit_bytes=100 * GIB,
                traffic_used_bytes=7 * GIB,
                tariff_key="standard",
                topup_balance_bytes=3 * GIB,
                regular_bonus_bytes=4 * GIB,
                regular_unlimited_override=False,
                premium_topup_balance_bytes=2 * GIB,
                premium_topup_used_bytes=1 * GIB,
                premium_used_bytes=10 * GIB,
                premium_bonus_bytes=6 * GIB,
                hwid_device_limit=0,
                extra_hwid_devices=1,
                effective_monthly_price_rub=150,
            )
            extended_sub = SimpleNamespace(
                **{**active_sub.__dict__, "end_date": current_end + timedelta(days=10)}
            )
            updated_sub = SimpleNamespace(
                **{
                    **extended_sub.__dict__,
                    "tariff_key": "plus",
                    "traffic_limit_bytes": 207 * GIB,
                    "tier_baseline_bytes": 200 * GIB,
                    "premium_baseline_bytes": 50 * GIB,
                    "premium_is_limited": False,
                    "hwid_device_limit": 0,
                    "extra_hwid_devices": 2,
                }
            )

            with (
                patch(
                    "bot.services.subscription_service_impl.lifecycle.user_dal.get_user_by_id",
                    AsyncMock(return_value=SimpleNamespace(user_id=42)),
                ),
                patch(
                    "bot.services.subscription_service_impl.lifecycle.subscription_dal.get_active_subscription_by_user_id",
                    AsyncMock(return_value=active_sub),
                ),
                patch(
                    "bot.services.subscription_service_impl.lifecycle.subscription_dal.update_subscription_end_date",
                    AsyncMock(return_value=extended_sub),
                ),
                patch(
                    "bot.services.subscription_service_impl.lifecycle.subscription_dal.update_subscription",
                    AsyncMock(return_value=updated_sub),
                ) as update_subscription,
                patch(
                    "bot.services.subscription_service_impl.lifecycle.tariff_dal.sum_active_hwid_devices",
                    AsyncMock(return_value=2),
                ),
                patch(
                    "bot.services.subscription_service_impl.lifecycle.tariff_dal.extend_hwid_device_purchases_for_subscription_bonus",
                    AsyncMock(return_value=0),
                ),
                patch(
                    "bot.services.subscription_service_impl.lifecycle.tariff_dal.create_tariff_change",
                    AsyncMock(),
                ) as create_tariff_change,
            ):
                result = await service.extend_active_subscription_days(
                    session=AsyncMock(),
                    user_id=42,
                    bonus_days=10,
                    reason="admin_manual_extension",
                    tariff_key="plus",
                )

            self.assertEqual(result, current_end + timedelta(days=10))
            update_data = update_subscription.await_args.args[2]
            self.assertEqual(update_data["tariff_key"], "plus")
            self.assertEqual(update_data["traffic_limit_bytes"], 207 * GIB)
            self.assertEqual(update_data["premium_baseline_bytes"], 50 * GIB)
            self.assertEqual(update_data["hwid_device_limit"], 0)
            self.assertEqual(update_data["extra_hwid_devices"], 2)
            create_tariff_change.assert_awaited_once()

            panel_payload = service.panel_service.update_user_details_on_panel.await_args.args[1]
            self.assertEqual(panel_payload["trafficLimitBytes"], 207 * GIB)
            self.assertEqual(panel_payload["trafficLimitStrategy"], "NO_RESET")
            self.assertEqual(panel_payload["hwidDeviceLimit"], 0)
            self.assertEqual(panel_payload["activeInternalSquads"], ["plus-squad", "plus-premium"])
            self.assertEqual(panel_payload["externalSquadUuid"], "external-squad")

    async def test_admin_extension_can_apply_selected_tariff_hwid_limit(self):
        payload = _tariffs_config_payload()
        payload["tariffs"].append(
            {
                "key": "plus",
                "names": {"en": "Plus"},
                "descriptions": {"en": "Plus period plan"},
                "squad_uuids": ["plus-squad"],
                "premium_squad_uuids": ["plus-premium"],
                "premium_monthly_gb": 50,
                "billing_model": "period",
                "monthly_gb": 200,
                "prices_rub": {"1": 300},
                "prices_stars": {"1": 0},
                "enabled_periods": [1],
                "hwid_device_limit": 5,
                "enabled": True,
            }
        )
        with tempfile.TemporaryDirectory() as tmpdir:
            settings = _make_settings(payload, tmpdir)
            service = _make_service(settings)
            service._get_or_create_panel_user_link_details = AsyncMock(
                return_value=("panel-user", "short-uuid", "short", False)
            )
            _configure_persisted_panel_echo(service)
            current_end = datetime.now(UTC) + timedelta(days=5)
            active_sub = SimpleNamespace(
                subscription_id=10,
                end_date=current_end,
                traffic_limit_bytes=100 * GIB,
                traffic_used_bytes=7 * GIB,
                tariff_key="standard",
                topup_balance_bytes=3 * GIB,
                regular_bonus_bytes=4 * GIB,
                regular_unlimited_override=False,
                premium_topup_balance_bytes=2 * GIB,
                premium_topup_used_bytes=1 * GIB,
                premium_used_bytes=10 * GIB,
                premium_bonus_bytes=6 * GIB,
                hwid_device_limit=0,
                extra_hwid_devices=1,
                effective_monthly_price_rub=150,
            )
            extended_sub = SimpleNamespace(
                **{**active_sub.__dict__, "end_date": current_end + timedelta(days=10)}
            )
            updated_sub = SimpleNamespace(
                **{
                    **extended_sub.__dict__,
                    "tariff_key": "plus",
                    "traffic_limit_bytes": 207 * GIB,
                    "tier_baseline_bytes": 200 * GIB,
                    "premium_baseline_bytes": 50 * GIB,
                    "premium_is_limited": False,
                    "hwid_device_limit": 5,
                    "extra_hwid_devices": 2,
                }
            )

            with (
                patch(
                    "bot.services.subscription_service_impl.lifecycle.user_dal.get_user_by_id",
                    AsyncMock(return_value=SimpleNamespace(user_id=42)),
                ),
                patch(
                    "bot.services.subscription_service_impl.lifecycle.subscription_dal.get_active_subscription_by_user_id",
                    AsyncMock(return_value=active_sub),
                ),
                patch(
                    "bot.services.subscription_service_impl.lifecycle.subscription_dal.update_subscription_end_date",
                    AsyncMock(return_value=extended_sub),
                ),
                patch(
                    "bot.services.subscription_service_impl.lifecycle.subscription_dal.update_subscription",
                    AsyncMock(return_value=updated_sub),
                ) as update_subscription,
                patch(
                    "bot.services.subscription_service_impl.lifecycle.tariff_dal.sum_active_hwid_devices",
                    AsyncMock(return_value=2),
                ),
                patch(
                    "bot.services.subscription_service_impl.lifecycle.tariff_dal.extend_hwid_device_purchases_for_subscription_bonus",
                    AsyncMock(return_value=0),
                ),
                patch(
                    "bot.services.subscription_service_impl.lifecycle.tariff_dal.create_tariff_change",
                    AsyncMock(),
                ),
            ):
                result = await service.extend_active_subscription_days(
                    session=AsyncMock(),
                    user_id=42,
                    bonus_days=10,
                    reason="admin_manual_extension",
                    tariff_key="plus",
                    apply_tariff_hwid_limit=True,
                )

            self.assertEqual(result, current_end + timedelta(days=10))
            update_data = update_subscription.await_args.args[2]
            self.assertEqual(update_data["hwid_device_limit"], 5)

            panel_payload = service.panel_service.update_user_details_on_panel.await_args.args[1]
            self.assertEqual(panel_payload["hwidDeviceLimit"], 7)

    async def test_admin_tariff_assignment_does_not_record_change_before_panel_confirmation(self):
        payload = _tariffs_config_payload()
        payload["tariffs"].append(
            {
                "key": "plus",
                "names": {"en": "Plus"},
                "descriptions": {"en": "Plus period plan"},
                "squad_uuids": ["plus-squad"],
                "premium_squad_uuids": ["plus-premium"],
                "premium_monthly_gb": 50,
                "billing_model": "period",
                "monthly_gb": 200,
                "prices_rub": {"1": 300},
                "prices_stars": {"1": 0},
                "enabled_periods": [1],
                "hwid_device_limit": 5,
                "enabled": True,
            }
        )
        with tempfile.TemporaryDirectory() as tmpdir:
            settings = _make_settings(payload, tmpdir, USER_EXTERNAL_SQUAD_UUID="external-squad")
            service = _make_service(settings)
            service._get_or_create_panel_user_link_details = AsyncMock(
                return_value=("panel-user", "short-uuid", "short", False)
            )
            current_end = datetime.now(UTC) + timedelta(days=5)
            service.panel_service.update_user_details_on_panel = AsyncMock(
                return_value={
                    "uuid": "panel-user",
                    "expireAt": current_end.isoformat(timespec="milliseconds").replace(
                        "+00:00",
                        "Z",
                    ),
                }
            )
            service.panel_service.get_user_by_uuid = AsyncMock(
                return_value={
                    "uuid": "panel-user",
                    "expireAt": current_end.isoformat(timespec="milliseconds").replace(
                        "+00:00",
                        "Z",
                    ),
                }
            )
            active_sub = SimpleNamespace(
                subscription_id=10,
                end_date=current_end,
                is_active=True,
                status_from_panel="ACTIVE",
                last_notification_sent=None,
                traffic_limit_bytes=100 * GIB,
                traffic_used_bytes=7 * GIB,
                tariff_key="standard",
                tier_baseline_bytes=100 * GIB,
                topup_balance_bytes=3 * GIB,
                regular_bonus_bytes=4 * GIB,
                regular_unlimited_override=False,
                premium_baseline_bytes=25 * GIB,
                premium_topup_balance_bytes=2 * GIB,
                premium_topup_used_bytes=1 * GIB,
                premium_used_bytes=10 * GIB,
                premium_bonus_bytes=6 * GIB,
                premium_is_limited=False,
                premium_period_start_at=None,
                period_start_at=None,
                is_throttled=False,
                hwid_device_limit=3,
                extra_hwid_devices=1,
                effective_monthly_price_rub=150,
            )
            extended_sub = SimpleNamespace(
                **{**active_sub.__dict__, "end_date": current_end + timedelta(days=10)}
            )
            updated_sub = SimpleNamespace(
                **{
                    **extended_sub.__dict__,
                    "tariff_key": "plus",
                    "traffic_limit_bytes": 207 * GIB,
                    "tier_baseline_bytes": 200 * GIB,
                    "premium_baseline_bytes": 50 * GIB,
                    "premium_is_limited": False,
                    "hwid_device_limit": 5,
                    "extra_hwid_devices": 2,
                }
            )

            with (
                patch(
                    "bot.services.subscription_service_impl.lifecycle.user_dal.get_user_by_id",
                    AsyncMock(return_value=SimpleNamespace(user_id=42)),
                ),
                patch(
                    "bot.services.subscription_service_impl.lifecycle.subscription_dal.get_active_subscription_by_user_id",
                    AsyncMock(return_value=active_sub),
                ),
                patch(
                    "bot.services.subscription_service_impl.lifecycle.subscription_dal.update_subscription_end_date",
                    AsyncMock(return_value=extended_sub),
                ),
                patch(
                    "bot.services.subscription_service_impl.lifecycle.subscription_dal.update_subscription",
                    AsyncMock(return_value=updated_sub),
                ) as update_subscription,
                patch(
                    "bot.services.subscription_service_impl.lifecycle.tariff_dal.sum_active_hwid_devices",
                    AsyncMock(return_value=2),
                ),
                patch(
                    "bot.services.subscription_service_impl.lifecycle.tariff_dal.extend_hwid_device_purchases_for_subscription_bonus",
                    AsyncMock(return_value=0),
                ),
                patch(
                    "bot.services.subscription_service_impl.lifecycle.tariff_dal.create_tariff_change",
                    AsyncMock(),
                ) as create_tariff_change,
            ):
                result = await service.extend_active_subscription_days(
                    session=AsyncMock(),
                    user_id=42,
                    bonus_days=10,
                    reason="admin_manual_extension",
                    tariff_key="plus",
                )

            self.assertIsNone(result)
            create_tariff_change.assert_not_awaited()
            rollback_data = update_subscription.await_args_list[-1].args[2]
            self.assertEqual(rollback_data["tariff_key"], "standard")
            self.assertEqual(rollback_data["traffic_limit_bytes"], 100 * GIB)
            self.assertEqual(rollback_data["hwid_device_limit"], 3)
            self.assertEqual(rollback_data["extra_hwid_devices"], 1)


class SubscriptionServiceActiveDetailsTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        alone = patch(
            "bot.services.family_traffic_pool.family_dal.shares_traffic",
            AsyncMock(return_value=False),
        )
        alone.start()
        self.addCleanup(alone.stop)

    def _local_active_sub(self) -> SimpleNamespace:
        return SimpleNamespace(
            subscription_id=7,
            user_id=42,
            panel_user_uuid="panel-user",
            panel_subscription_uuid="short-uuid",
            end_date=datetime.now(UTC) + timedelta(days=10),
            is_active=True,
            status_from_panel="ACTIVE",
            traffic_limit_bytes=1000,
            traffic_used_bytes=100,
            tariff_key=None,
            tier_baseline_bytes=None,
            topup_balance_bytes=0,
            regular_bonus_bytes=0,
            regular_unlimited_override=False,
            premium_baseline_bytes=0,
            premium_topup_balance_bytes=0,
            premium_topup_used_bytes=0,
            premium_used_bytes=0,
            premium_bonus_bytes=0,
            premium_unlimited_override=False,
            premium_is_limited=False,
            premium_period_start_at=None,
            period_start_at=None,
            is_throttled=False,
            hwid_device_limit=None,
            extra_hwid_devices=0,
        )

    async def test_fast_details_use_panel_public_subscription_url(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            settings = _make_settings(
                _tariffs_config_payload(),
                tmpdir,
                PANEL_API_URL="http://remnawave:3000/api",
            )
            service = _make_service(settings)
            service.panel_service.get_user_by_uuid = AsyncMock(
                return_value={"subscriptionUrl": "https://subscribe.example.test/sub/short-uuid"}
            )
            session = AsyncMock()
            db_user = SimpleNamespace(
                user_id=42,
                panel_user_uuid="panel-user",
                username="alice",
                language_code="en",
            )

            with (
                patch(
                    "bot.services.subscription_service_impl.lifecycle.user_dal.get_user_by_id",
                    AsyncMock(return_value=db_user),
                ),
                patch(
                    "bot.services.subscription_service_impl.lifecycle.subscription_dal.get_active_subscription_by_user_id",
                    AsyncMock(return_value=self._local_active_sub()),
                ),
                patch(
                    "bot.services.subscription_service_impl.lifecycle.tariff_dal.get_hwid_device_entitlement_summary",
                    AsyncMock(return_value={"active_devices": 0}),
                ),
            ):
                result = await service.get_active_subscription_details(
                    session, user_id=42, prefer_local=True
                )

        self.assertIsNotNone(result)
        self.assertEqual(result["config_link"], "https://subscribe.example.test/sub/short-uuid")
        self.assertEqual(result["connect_button_url"], result["config_link"])
        self.assertEqual(result["http_url"], result["config_link"])
        service.panel_service.get_user_by_uuid.assert_awaited_once_with("panel-user")

    async def test_trial_details_keeps_panel_usage_while_exposing_premium_usage(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            settings = _make_settings(
                _tariffs_config_payload(),
                tmpdir,
                TRIAL_TRAFFIC_LIMIT_GB=9,
                TRIAL_PREMIUM_TRAFFIC_LIMIT_GB=3,
                TRIAL_PREMIUM_TITLE="Trial fast lane",
                TRIAL_SQUAD_UUIDS="main-squad",
                TRIAL_PREMIUM_SQUAD_UUIDS="premium-squad",
            )
            service = _make_service(settings)
            service.panel_service.get_user_by_uuid_lookup = AsyncMock(
                return_value={
                    "ok": True,
                    "user": {
                        "uuid": "panel-user",
                        "shortUuid": "short-uuid",
                        "status": "ACTIVE",
                        "expireAt": "2099-02-01T00:00:00Z",
                        "subscriptionUrl": "https://panel.example.test/sub/short-uuid",
                        "trafficLimitBytes": 9 * GIB,
                        "userTraffic": {
                            "usedTrafficBytes": 5 * GIB,
                        },
                    },
                }
            )
            session = AsyncMock()
            db_user = SimpleNamespace(
                user_id=42,
                panel_user_uuid="panel-user",
                username="alice",
                language_code="en",
                lifetime_used_traffic_bytes=0,
            )
            local_sub = self._local_active_sub()
            local_sub.provider = "trial"
            local_sub.status_from_panel = "TRIAL"
            local_sub.traffic_limit_bytes = 9 * GIB
            local_sub.premium_baseline_bytes = 3 * GIB
            local_sub.premium_used_bytes = 2 * GIB

            with (
                patch(
                    "bot.services.subscription_service_impl.lifecycle.user_dal.get_user_by_id",
                    AsyncMock(return_value=db_user),
                ),
                patch(
                    "bot.services.subscription_service_impl.lifecycle.subscription_dal.get_active_subscription_by_user_id",
                    AsyncMock(return_value=local_sub),
                ),
                patch(
                    "bot.services.subscription_service_impl.lifecycle.subscription_dal.update_subscription",
                    AsyncMock(),
                ) as update_subscription,
                patch(
                    "bot.services.subscription_service_impl.lifecycle.tariff_dal.get_hwid_device_entitlement_summary",
                    AsyncMock(return_value={"active_devices": 0}),
                ),
            ):
                result = await service.get_active_subscription_details(session, user_id=42)

        self.assertEqual(result["traffic_used_bytes"], 5 * GIB)
        self.assertEqual(result["premium_used_bytes"], 2 * GIB)
        self.assertEqual(result["premium_limit_bytes"], 3 * GIB)
        self.assertEqual(result["premium_title"], "Trial fast lane")
        self.assertTrue(result["premium_traffic_limited"])
        self.assertTrue(
            any(
                call.args[2].get("traffic_used_bytes") == 5 * GIB
                for call in update_subscription.await_args_list
            )
        )

    async def test_local_trial_details_show_only_finite_premium_traffic_limits(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            settings = _make_settings(
                _tariffs_config_payload(),
                tmpdir,
                TRIAL_PREMIUM_TRAFFIC_LIMIT_GB=3,
                TRIAL_PREMIUM_TITLE="Trial fast lane",
                TRIAL_PREMIUM_SQUAD_UUIDS="premium-squad",
            )
            service = _make_service(settings)
            db_user = SimpleNamespace(
                user_id=42, panel_user_uuid="panel-user", language_code="en", username="alice"
            )
            for provider, status, limit, expected in (
                ("trial", "ACTIVE", 3 * GIB, True),
                ("imported", "TRIAL", 3 * GIB, True),
                ("trial", "TRIAL", 0, False),
                ("imported", "ACTIVE", 3 * GIB, False),
            ):
                with self.subTest(provider=provider, status=status, limit=limit):
                    local_sub = self._local_active_sub()
                    local_sub.provider = provider
                    local_sub.status_from_panel = status
                    local_sub.premium_baseline_bytes = limit
                    result = await service._local_active_subscription_details_fallback(
                        db_user, local_sub, refresh_metadata=False, panel_lookup_failed=True
                    )
                    self.assertEqual(result["premium_limit_bytes"], limit)
                    self.assertEqual(result["premium_traffic_limited"], expected)
                    self.assertEqual(
                        result["premium_title"],
                        "Trial fast lane" if provider == "trial" or status == "TRIAL" else None,
                    )

    async def test_trial_premium_title_survives_fast_profile_and_panel_failure(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            settings = _make_settings(
                _tariffs_config_payload(), tmpdir, TRIAL_PREMIUM_TITLE="Trial fast lane"
            )
            db_user = SimpleNamespace(
                user_id=42, panel_user_uuid="panel-user", language_code="en", username="alice"
            )
            for prefer_local in (True, False):
                with self.subTest(prefer_local=prefer_local):
                    service = _make_service(settings)
                    service.panel_service.get_user_by_uuid_lookup = AsyncMock(
                        return_value={"ok": False, "user": None, "not_found": False}
                    )
                    service.panel_service.get_user_by_uuid = AsyncMock(return_value=None)
                    local_sub = self._local_active_sub()
                    local_sub.provider = "trial"
                    with (
                        patch(
                            "bot.services.subscription_service_impl.lifecycle_details.user_dal.get_user_by_id",
                            AsyncMock(return_value=db_user),
                        ),
                        patch(
                            "bot.services.subscription_service_impl.lifecycle_details.subscription_dal.get_active_subscription_by_user_id",
                            AsyncMock(return_value=local_sub),
                        ),
                        patch(
                            "bot.services.subscription_service_impl.lifecycle_details.tariff_dal.get_hwid_device_entitlement_summary",
                            AsyncMock(return_value={"active_devices": 0}),
                        ),
                    ):
                        result = await service.get_active_subscription_details(
                            AsyncMock(), user_id=42, prefer_local=prefer_local
                        )
                    self.assertEqual(result["premium_title"], "Trial fast lane")
                    if prefer_local:
                        service.panel_service.get_user_by_uuid_lookup.assert_not_awaited()
                    else:
                        service.panel_service.get_user_by_uuid_lookup.assert_awaited_once()

    async def test_trial_premium_title_does_not_override_bound_tariff_title(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            payload = _tariffs_config_payload()
            payload["tariffs"][0]["premium_names"] = {"en": "Paid fast lane"}
            settings = _make_settings(payload, tmpdir, TRIAL_PREMIUM_TITLE="Trial fast lane")
            service = _make_service(settings)
            local_sub = self._local_active_sub()
            local_sub.provider = "trial"
            local_sub.tariff_key = "standard"
            result = await service._local_active_subscription_details_fallback(
                SimpleNamespace(
                    user_id=42,
                    panel_user_uuid="panel-user",
                    language_code="en",
                    username="alice",
                ),
                local_sub,
                refresh_metadata=False,
                panel_lookup_failed=True,
            )
            self.assertEqual(result["premium_title"], "Paid fast lane")

    async def test_get_active_subscription_details_preserves_local_subscription_on_panel_error(
        self,
    ):
        with tempfile.TemporaryDirectory() as tmpdir:
            settings = _make_settings(_tariffs_config_payload(), tmpdir)
            service = _make_service(settings)
            service.panel_service.get_user_by_uuid_lookup = AsyncMock(
                return_value={
                    "ok": False,
                    "user": None,
                    "not_found": False,
                    "failure_reason": "classification=panel_lookup_failed status_code=-1 "
                    "message=Connection error",
                    "response": {"error": True, "status_code": -1},
                }
            )
            service.panel_service.get_user_by_uuid = AsyncMock()
            session = AsyncMock()
            db_user = SimpleNamespace(
                user_id=42,
                panel_user_uuid="panel-user",
                username="alice",
                language_code="en",
            )
            local_sub = self._local_active_sub()

            with (
                patch(
                    "bot.services.subscription_service_impl.lifecycle.user_dal.get_user_by_id",
                    AsyncMock(return_value=db_user),
                ),
                patch(
                    "bot.services.subscription_service_impl.lifecycle.subscription_dal.get_active_subscription_by_user_id",
                    AsyncMock(return_value=local_sub),
                ),
                patch(
                    "bot.services.subscription_service_impl.lifecycle.subscription_dal.deactivate_all_user_subscriptions",
                    AsyncMock(),
                ) as deactivate_all,
                patch(
                    "bot.services.subscription_service_impl.lifecycle.user_dal.update_user",
                    AsyncMock(),
                ) as update_user,
                patch(
                    "bot.services.subscription_service_impl.lifecycle_details.logger.warning",
                ) as warning_log,
            ):
                result = await service.get_active_subscription_details(session, user_id=42)

        self.assertIsNotNone(result)
        self.assertFalse(result["is_panel_data"])
        self.assertEqual(result["end_date"], local_sub.end_date)
        self.assertIsNone(result["config_link"])
        self.assertIsNone(result["http_url"])
        service.panel_service.get_user_by_uuid.assert_not_awaited()
        deactivate_all.assert_not_awaited()
        update_user.assert_not_awaited()
        warning_text = " ".join(str(call) for call in warning_log.call_args_list)
        self.assertIn("panel access/API problem", warning_text)
        self.assertIn("status_code=-1", warning_text)
        self.assertIn("Connection error", warning_text)

    async def test_local_active_subscription_fallback_includes_reset_dates(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            settings = _make_settings(
                _tariffs_config_payload(),
                tmpdir,
                USER_TRAFFIC_STRATEGY="MONTH",
            )
            service = _make_service(settings)
            service.panel_service.get_user_by_uuid_lookup = AsyncMock(
                return_value={
                    "ok": False,
                    "user": None,
                    "not_found": False,
                    "failure_reason": "classification=panel_lookup_failed status_code=-1",
                    "response": {"error": True, "status_code": -1},
                }
            )
            service.panel_service.get_subscription_link = AsyncMock(
                return_value="https://panel.example.test/sub/short-uuid"
            )
            session = AsyncMock()
            db_user = SimpleNamespace(
                user_id=42,
                panel_user_uuid="panel-user",
                username="alice",
                language_code="en",
            )
            period_start = datetime.now(UTC).replace(
                day=1,
                hour=0,
                minute=0,
                second=0,
                microsecond=0,
            )
            local_sub = self._local_active_sub()
            local_sub.tariff_key = "standard"
            local_sub.start_date = period_start - timedelta(days=10)
            local_sub.period_start_at = period_start
            local_sub.premium_period_start_at = period_start
            local_sub.premium_baseline_bytes = 25 * GIB

            with (
                patch(
                    "bot.services.subscription_service_impl.lifecycle.user_dal.get_user_by_id",
                    AsyncMock(return_value=db_user),
                ),
                patch(
                    "bot.services.subscription_service_impl.lifecycle.subscription_dal.get_active_subscription_by_user_id",
                    AsyncMock(return_value=local_sub),
                ),
                patch(
                    "bot.services.subscription_service_impl.lifecycle.subscription_dal.deactivate_all_user_subscriptions",
                    AsyncMock(),
                ),
                patch(
                    "bot.services.subscription_service_impl.lifecycle.user_dal.update_user",
                    AsyncMock(),
                ),
            ):
                result = await service.get_active_subscription_details(session, user_id=42)

        self.assertIsNotNone(result)
        self.assertFalse(result["is_panel_data"])
        self.assertEqual(result["traffic_limit_strategy"], "MONTH")
        self.assertEqual(result["period_start_at"], period_start)
        self.assertEqual(result["traffic_next_reset_at"], add_months(period_start, 1))
        self.assertEqual(result["premium_period_start_at"], period_start)
        self.assertEqual(result["premium_next_reset_at"], add_months(period_start, 1))

    async def test_get_active_subscription_details_clears_link_only_when_panel_confirms_absent(
        self,
    ):
        with tempfile.TemporaryDirectory() as tmpdir:
            settings = _make_settings(_tariffs_config_payload(), tmpdir)
            service = _make_service(settings)
            service.panel_service.get_user_by_uuid_lookup = AsyncMock(
                return_value={
                    "ok": False,
                    "user": None,
                    "not_found": True,
                    "failure_reason": "classification=confirmed_not_found status_code=404",
                    "response": {"error": True, "status_code": 404},
                }
            )
            session = AsyncMock()
            db_user = SimpleNamespace(
                user_id=42,
                panel_user_uuid="panel-user",
                username="alice",
                language_code="en",
            )

            with (
                patch(
                    "bot.services.subscription_service_impl.lifecycle.user_dal.get_user_by_id",
                    AsyncMock(return_value=db_user),
                ),
                patch(
                    "bot.services.subscription_service_impl.lifecycle.subscription_dal.get_active_subscription_by_user_id",
                    AsyncMock(return_value=self._local_active_sub()),
                ),
                patch(
                    "bot.services.subscription_service_impl.lifecycle.subscription_dal.deactivate_all_user_subscriptions",
                    AsyncMock(),
                ) as deactivate_all,
                patch(
                    "bot.services.subscription_service_impl.lifecycle.user_dal.update_user",
                    AsyncMock(),
                ) as update_user,
            ):
                result = await service.get_active_subscription_details(session, user_id=42)

        self.assertIsNone(result)
        deactivate_all.assert_awaited_once_with(session, 42)
        update_user.assert_awaited_once_with(session, 42, {"panel_user_uuid": None})

    async def test_get_active_subscription_details_includes_device_topup_renewal_fields(
        self,
    ):
        with tempfile.TemporaryDirectory() as tmpdir:
            settings = _make_settings(
                _tariffs_config_payload(),
                tmpdir,
                USER_TRAFFIC_STRATEGY="MONTH",
            )
            service = _make_service(settings)
            active_until = datetime(2099, 1, 2, 3, 4, tzinfo=UTC)
            service.panel_service.get_user_by_uuid_lookup = AsyncMock(
                return_value={
                    "ok": True,
                    "user": {
                        "uuid": "panel-user",
                        "shortUuid": "short-uuid",
                        "status": "ACTIVE",
                        "expireAt": "2099-02-01T00:00:00Z",
                        "subscriptionUrl": "https://panel.example.test/sub/short-uuid",
                        "trafficLimitBytes": 1000,
                        "trafficLimitStrategy": "MONTH",
                        "nextTrafficResetAt": "2099-01-01T00:00:00Z",
                        "userTraffic": {
                            "usedTrafficBytes": 100,
                            "lifetimeUsedTrafficBytes": 100,
                        },
                    },
                }
            )
            service.premium_access_for_tariff = AsyncMock(
                return_value={"squad_uuids": [], "squad_labels": [], "node_labels": []}
            )
            session = AsyncMock()
            db_user = SimpleNamespace(
                user_id=42,
                panel_user_uuid="panel-user",
                username="alice",
                language_code="en",
                lifetime_used_traffic_bytes=100,
            )
            local_sub = self._local_active_sub()
            local_sub.tariff_key = "standard"
            local_sub.extra_hwid_devices = 0
            local_sub.hwid_device_limit = 3
            local_sub.premium_baseline_bytes = 25 * GIB
            premium_period_start = datetime.now(UTC).replace(
                day=1,
                hour=0,
                minute=0,
                second=0,
                microsecond=0,
            )
            local_sub.premium_period_start_at = premium_period_start

            with (
                patch(
                    "bot.services.subscription_service_impl.lifecycle.user_dal.get_user_by_id",
                    AsyncMock(return_value=db_user),
                ),
                patch(
                    "bot.services.subscription_service_impl.lifecycle.subscription_dal.get_active_subscription_by_user_id",
                    AsyncMock(return_value=local_sub),
                ),
                patch(
                    "bot.services.subscription_service_impl.lifecycle.subscription_dal.update_subscription",
                    AsyncMock(),
                ),
                patch(
                    "bot.services.subscription_service_impl.lifecycle.tariff_dal.get_hwid_device_entitlement_summary",
                    AsyncMock(
                        return_value={
                            "active_devices": 1,
                            "active_until": active_until,
                            "next_valid_from": None,
                        }
                    ),
                ),
            ):
                result = await service.get_active_subscription_details(session, user_id=42)

        self.assertTrue(result["device_topup_renewal_available"])
        self.assertEqual(result["extra_hwid_devices"], 1)
        self.assertEqual(result["extra_hwid_devices_valid_until"], active_until)
        self.assertEqual(result["extra_hwid_devices_valid_until_text"], "02.01.2099 03:04")
        self.assertEqual(result["traffic_next_reset_at"], datetime(2099, 1, 1, tzinfo=UTC))
        self.assertEqual(result["premium_next_reset_at"], add_months(premium_period_start, 1))

    async def test_traffic_tariff_details_inherit_no_reset_for_premium_traffic(self):
        payload = _tariffs_config_payload()
        payload["tariffs"][1]["premium_squad_uuids"] = ["premium-squad"]
        payload["tariffs"][1]["premium_monthly_gb"] = 25
        with tempfile.TemporaryDirectory() as tmpdir:
            settings = _make_settings(payload, tmpdir, USER_TRAFFIC_STRATEGY="MONTH")
            service = _make_service(settings)
            period_start = datetime.now(UTC).replace(
                day=1,
                hour=0,
                minute=0,
                second=0,
                microsecond=0,
            )
            service.panel_service.get_user_by_uuid_lookup = AsyncMock(
                return_value={
                    "ok": True,
                    "user": {
                        "uuid": "panel-user",
                        "shortUuid": "short-uuid",
                        "status": "ACTIVE",
                        "expireAt": "2099-02-01T00:00:00Z",
                        "subscriptionUrl": "https://panel.example.test/sub/short-uuid",
                        "trafficLimitBytes": 1000,
                        "trafficLimitStrategy": "NO_RESET",
                        "userTraffic": {
                            "usedTrafficBytes": 100,
                            "lifetimeUsedTrafficBytes": 100,
                        },
                    },
                }
            )
            service.premium_access_for_tariff = AsyncMock(
                return_value={"squad_uuids": [], "squad_labels": [], "node_labels": []}
            )
            session = AsyncMock()
            db_user = SimpleNamespace(
                user_id=42,
                panel_user_uuid="panel-user",
                username="alice",
                language_code="en",
                lifetime_used_traffic_bytes=100,
            )
            local_sub = self._local_active_sub()
            local_sub.tariff_key = "traffic"
            local_sub.start_date = period_start - timedelta(days=10)
            local_sub.period_start_at = None
            local_sub.premium_period_start_at = period_start
            local_sub.premium_baseline_bytes = 25 * GIB

            with (
                patch(
                    "bot.services.subscription_service_impl.lifecycle.user_dal.get_user_by_id",
                    AsyncMock(return_value=db_user),
                ),
                patch(
                    "bot.services.subscription_service_impl.lifecycle.subscription_dal.get_active_subscription_by_user_id",
                    AsyncMock(return_value=local_sub),
                ),
                patch(
                    "bot.services.subscription_service_impl.lifecycle.subscription_dal.update_subscription",
                    AsyncMock(),
                ),
                patch(
                    "bot.services.subscription_service_impl.lifecycle.tariff_dal.get_hwid_device_entitlement_summary",
                    AsyncMock(return_value={"active_devices": 0}),
                ),
            ):
                result = await service.get_active_subscription_details(session, user_id=42)

        self.assertEqual(result["billing_model"], "traffic")
        self.assertEqual(result["traffic_limit_strategy"], "NO_RESET")
        self.assertIsNone(result["traffic_next_reset_at"])
        self.assertEqual(result["premium_traffic_limit_strategy"], "NO_RESET")
        self.assertEqual(result["premium_period_start_at"], local_sub.start_date)
        self.assertIsNone(result["premium_next_reset_at"])


class SubscriptionDalPayloadTests(unittest.TestCase):
    def test_subscription_model_payload_drops_panel_only_keys(self):
        payload = _subscription_model_payload(
            {
                "user_id": 42,
                "panel_user_uuid": "panel-user",
                "panel_subscription_uuid": "panel-sub",
                "end_date": datetime(2026, 1, 1, tzinfo=UTC),
                "traffic_limit_strategy": "WEEK",
            }
        )

        self.assertEqual(payload["user_id"], 42)
        self.assertNotIn("traffic_limit_strategy", payload)


if __name__ == "__main__":
    unittest.main()
