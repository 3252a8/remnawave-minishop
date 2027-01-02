import asyncio
import gzip
import io
import json
import os
import tempfile
import unittest
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from aiohttp import web
from PIL import Image, ImageOps

from bot.app.web import subscription_webapp
from bot.app.web.admin_api_impl import themes as admin_themes
from bot.app.web.webapp import assets as webapp_assets
from bot.app.web.webapp import assets_branding, assets_static, cache_helpers
from bot.app.web.webapp.serializers_billing_options import (
    _serialize_tariff_change_target,
    serialize_changed_tariff,
)
from bot.services import legal_document_links
from config.settings import Settings
from config.webapp_themes_config import WebappThemesConfig, builtin_webapp_themes_config


class WebAppAssetTests(unittest.IsolatedAsyncioTestCase):
    def test_cached_json_response_reuses_gzip_body_and_honors_etag(self):
        payload = {"ok": True, "i18n": {"ru": {"message": "Привет" * 200}}}
        request = SimpleNamespace(headers={"Accept-Encoding": "gzip"})

        response = webapp_assets._cached_json_response(
            request,
            payload,
            cache_control="no-cache",
            cache_namespace="test-i18n",
        )

        self.assertEqual(response.headers["Content-Encoding"], "gzip")
        self.assertEqual(response.headers["Vary"], "Accept-Encoding")
        self.assertEqual(response.headers["Cache-Control"], "no-cache")
        self.assertEqual(json.loads(gzip.decompress(response.body)), payload)
        etag = response.headers["ETag"]

        cached_response = webapp_assets._cached_json_response(
            SimpleNamespace(headers={"Accept-Encoding": "gzip", "If-None-Match": etag}),
            payload,
            cache_control="no-cache",
            cache_namespace="test-i18n",
        )

        self.assertEqual(cached_response.status, 304)
        self.assertEqual(cached_response.headers["ETag"], etag)
        self.assertEqual(cached_response.headers["Vary"], "Accept-Encoding")

    def test_serialize_plans_prefers_tariffs_config_over_legacy_packages(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir) / "tariffs.json"
            path.write_text(
                json.dumps(
                    {
                        "default_tariff": "standard",
                        "tariffs": [
                            {
                                "key": "standard",
                                "names": {"en": "Standard"},
                                "descriptions": {"en": "100 GB monthly"},
                                "squad_uuids": ["uuid"],
                                "billing_model": "period",
                                "monthly_gb": 100,
                                "traffic_limit_strategy": "WEEK",
                                "hwid_device_limit": 5,
                                "premium_squad_uuids": ["premium-uuid"],
                                "premium_monthly_gb": 25,
                                "premium_names": {"en": "Fast lane", "ru": "Быстрый доступ"},
                                "premium_traffic_limit_strategy": "DAY",
                                "hwid_device_packages": {
                                    "rub": [{"count": 1, "price": 99}],
                                    "stars": [{"count": 1, "price": 2500}],
                                },
                                "prices_rub": {"1": 150},
                                "prices_stars": {"1": 0},
                                "enabled_periods": [1],
                                "enabled": True,
                            },
                            {
                                "key": "traffic",
                                "names": {"en": "Traffic"},
                                "descriptions": {"en": "Pay as you go"},
                                "squad_uuids": ["uuid"],
                                "billing_model": "traffic",
                                "traffic_packages": {
                                    "rub": [{"gb": 50, "price": 799}],
                                    "stars": [{"gb": 50, "price": 2500}],
                                },
                                "enabled": True,
                            },
                            {
                                "key": "private",
                                "access_code": "ab" * 16,
                                "names": {"en": "Private"},
                                "descriptions": {"en": "Assigned by an administrator"},
                                "squad_uuids": ["uuid"],
                                "billing_model": "period",
                                "monthly_gb": 200,
                                "prices_rub": {"1": 250},
                                "prices_stars": {"1": 0},
                                "enabled_periods": [1],
                                "enabled": False,
                            },
                        ],
                    }
                ),
                encoding="utf-8",
            )
            settings = Settings(
                _env_file=None,
                BOT_TOKEN="token",
                POSTGRES_USER="app_user",
                POSTGRES_PASSWORD="app_password",
                TARIFFS_CONFIG_PATH=str(path),
                TRAFFIC_PACKAGES="10:199",
                USER_HWID_DEVICE_LIMIT=7,
            )

            plans = subscription_webapp._serialize_plans(settings, "en")
            russian_plans = subscription_webapp._serialize_plans(settings, "ru")
            assigned_plans = subscription_webapp._serialize_plans(
                settings,
                "en",
                assigned_tariff_key="private",
            )
            linked_plans = subscription_webapp._serialize_plans(
                settings,
                "en",
                tariff_access_code="ab" * 16,
            )
            config = settings.tariffs_config
            assert config is not None
            target = _serialize_tariff_change_target(
                settings,
                config,
                config.require_configured("standard"),
                {"mode": "period_to_period"},
                "en",
            )
            traffic_target = _serialize_tariff_change_target(
                settings,
                config,
                config.require_configured("traffic"),
                {"mode": "period_to_traffic"},
                "en",
            )

        # The comparison of a tariff change reads the same limits from both sides.
        current = serialize_changed_tariff(settings, config.require_configured("standard"), "en")
        self.assertEqual(
            current, {k: v for k, v in target.items() if k not in {"options", "actions"}}
        )
        self.assertEqual(current["effective_hwid_device_limit"], 5)
        self.assertIn("premium_title", current)

        self.assertEqual([plan["tariff_key"] for plan in plans], ["standard", "traffic"])
        self.assertEqual(
            [plan["tariff_key"] for plan in assigned_plans],
            ["standard", "traffic", "private"],
        )
        self.assertEqual(
            [plan["tariff_key"] for plan in linked_plans],
            ["standard", "traffic", "private"],
        )
        self.assertNotIn("access_via_link", assigned_plans[-1])
        self.assertTrue(linked_plans[-1]["access_via_link"])
        self.assertEqual(plans[0]["sale_mode"], "subscription")
        self.assertTrue(plans[0]["is_default_tariff"])
        self.assertEqual(plans[0]["months"], 1)
        self.assertEqual(plans[0]["hwid_device_limit"], 5)
        self.assertEqual(plans[0]["effective_hwid_device_limit"], 5)
        self.assertTrue(plans[0]["premium_enabled"])
        self.assertTrue(plans[0]["shop_premium_enabled"])
        self.assertEqual(plans[0]["premium_title"], "Fast lane")
        self.assertEqual(russian_plans[0]["premium_title"], "Быстрый доступ")
        self.assertEqual(plans[0]["premium_monthly_gb"], 25)
        self.assertFalse(plans[0]["premium_unlimited"])
        self.assertEqual(plans[0]["traffic_limit_strategy"], "WEEK")
        self.assertEqual(plans[0]["premium_traffic_limit_strategy"], "DAY")
        self.assertEqual(plans[0]["hwid_device_packages"][0]["device_count"], 1)
        self.assertEqual(plans[1]["sale_mode"], "traffic_package")
        self.assertFalse(plans[1]["premium_enabled"])
        self.assertTrue(plans[1]["shop_premium_enabled"])
        self.assertFalse(plans[1]["is_default_tariff"])
        self.assertEqual(plans[1]["traffic_gb"], 50.0)
        self.assertEqual(plans[1]["stars_price"], 2500)
        self.assertEqual(plans[1]["traffic_limit_strategy"], "NO_RESET")
        self.assertEqual(plans[1]["premium_traffic_limit_strategy"], "NO_RESET")
        self.assertEqual(target["effective_hwid_device_limit"], 5)
        self.assertEqual(target["monthly_gb"], 100)
        self.assertTrue(target["premium_enabled"])
        self.assertEqual(target["premium_title"], "Fast lane")
        self.assertEqual(target["premium_monthly_gb"], 25)
        self.assertFalse(target["premium_unlimited"])
        self.assertEqual(target["traffic_limit_strategy"], "WEEK")
        self.assertEqual(target["premium_traffic_limit_strategy"], "DAY")
        self.assertEqual(traffic_target["effective_hwid_device_limit"], 7)
        self.assertFalse(traffic_target["premium_enabled"])
        self.assertEqual(traffic_target["traffic_packages"], [50])
        self.assertEqual(traffic_target["traffic_limit_strategy"], "NO_RESET")

    def test_serialize_plans_preserves_enabled_period_order(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir) / "tariffs.json"
            path.write_text(
                json.dumps(
                    {
                        "default_tariff": "standard",
                        "tariffs": [
                            {
                                "key": "standard",
                                "names": {"en": "Standard"},
                                "descriptions": {"en": "Custom order"},
                                "squad_uuids": ["uuid"],
                                "billing_model": "period",
                                "monthly_gb": 100,
                                "prices_rub": {"1": 150, "3": 400, "6": 700, "12": 1200},
                                "prices_stars": {},
                                # Deliberately unsorted: the storefront must follow this order.
                                "enabled_periods": [12, 1, 6, 3],
                                "enabled": True,
                            }
                        ],
                    }
                ),
                encoding="utf-8",
            )
            settings = Settings(
                _env_file=None,
                BOT_TOKEN="token",
                POSTGRES_USER="app_user",
                POSTGRES_PASSWORD="app_password",
                TARIFFS_CONFIG_PATH=str(path),
            )

            plans = subscription_webapp._serialize_plans(settings, "en")

        self.assertEqual([plan["months"] for plan in plans], [12, 1, 6, 3])
        self.assertTrue(all(plan["shop_premium_enabled"] is False for plan in plans))

    def test_serialize_plans_preserves_traffic_package_order(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir) / "tariffs.json"
            path.write_text(
                json.dumps(
                    {
                        "default_tariff": "traffic",
                        "tariffs": [
                            {
                                "key": "traffic",
                                "names": {"en": "Traffic"},
                                "descriptions": {"en": "Pay as you go"},
                                "squad_uuids": ["uuid"],
                                "billing_model": "traffic",
                                "traffic_packages": {
                                    # Deliberately unsorted by volume.
                                    "rub": [
                                        {"gb": 100, "price": 999},
                                        {"gb": 10, "price": 199},
                                        {"gb": 50, "price": 599},
                                    ],
                                    "stars": [{"gb": 250, "price": 2500}],
                                },
                                "enabled": True,
                            }
                        ],
                    }
                ),
                encoding="utf-8",
            )
            settings = Settings(
                _env_file=None,
                BOT_TOKEN="token",
                POSTGRES_USER="app_user",
                POSTGRES_PASSWORD="app_password",
                TARIFFS_CONFIG_PATH=str(path),
            )

            plans = subscription_webapp._serialize_plans(settings, "en")

        # default-currency order first, then Stars-only volumes appended.
        self.assertEqual([plan["traffic_gb"] for plan in plans], [100.0, 10.0, 50.0, 250.0])

    def test_referral_bonus_details_use_custom_tariff_periods(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir) / "tariffs.json"
            path.write_text(
                json.dumps(
                    {
                        "default_tariff": "standard",
                        "tariffs": [
                            {
                                "key": "standard",
                                "names": {"en": "Standard"},
                                "descriptions": {"en": "Custom periods"},
                                "squad_uuids": ["uuid"],
                                "billing_model": "period",
                                "monthly_gb": 100,
                                "prices_rub": {
                                    "2": 400,
                                    "4": 800,
                                    "8": 1600,
                                    "16": 3200,
                                },
                                "prices_stars": {},
                                "referral_bonus_days_inviter": {
                                    "2": 5,
                                    "4": 10,
                                    "16": 40,
                                },
                                "referral_bonus_days_referee": {
                                    "2": 1,
                                    "4": 2,
                                    "8": 4,
                                },
                                "enabled_periods": [2, 4, 8, 16],
                                "enabled": True,
                            }
                        ],
                    }
                ),
                encoding="utf-8",
            )
            settings = Settings(
                _env_file=None,
                BOT_TOKEN="token",
                POSTGRES_USER="app_user",
                POSTGRES_PASSWORD="app_password",
                TARIFFS_CONFIG_PATH=str(path),
            )

            details = subscription_webapp._serialize_referral_bonus_details(settings, "en")

        self.assertEqual(
            details,
            [
                {
                    "id": "standard:60",
                    "tariff_key": "standard",
                    "tariff_name": "Standard",
                    "months": 2,
                    "duration_days": 60,
                    "title": "2 months",
                    "inviter_days": 5,
                    "friend_days": 1,
                },
                {
                    "id": "standard:120",
                    "tariff_key": "standard",
                    "tariff_name": "Standard",
                    "months": 4,
                    "duration_days": 120,
                    "title": "4 months",
                    "inviter_days": 10,
                    "friend_days": 2,
                },
                {
                    "id": "standard:240",
                    "tariff_key": "standard",
                    "tariff_name": "Standard",
                    "months": 8,
                    "duration_days": 240,
                    "title": "8 months",
                    "inviter_days": 0,
                    "friend_days": 4,
                },
                {
                    "id": "standard:485",
                    "tariff_key": "standard",
                    "tariff_name": "Standard",
                    "months": 16,
                    "duration_days": 485,
                    "title": "485 days",
                    "inviter_days": 40,
                    "friend_days": 0,
                },
            ],
        )

    def test_referral_bonus_details_group_multiple_tariffs(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir) / "tariffs.json"
            path.write_text(
                json.dumps(
                    {
                        "default_tariff": "standard",
                        "tariffs": [
                            {
                                "key": "standard",
                                "names": {"en": "Standard"},
                                "descriptions": {},
                                "squad_uuids": ["standard"],
                                "billing_model": "period",
                                "monthly_gb": 100,
                                "prices_rub": {"2": 400, "4": 800},
                                "prices_stars": {},
                                "referral_bonus_days_inviter": {"2": 5, "4": 10},
                                "referral_bonus_days_referee": {"2": 1, "4": 2},
                                "enabled_periods": [2, 4],
                                "enabled": True,
                            },
                            {
                                "key": "premium",
                                "names": {"en": "Premium"},
                                "descriptions": {},
                                "squad_uuids": ["premium"],
                                "billing_model": "period",
                                "monthly_gb": 500,
                                "prices_rub": {"1": 700, "3": 1800},
                                "prices_stars": {},
                                "referral_bonus_days_inviter": {"1": 8, "3": 24},
                                "referral_bonus_days_referee": {"1": 3, "3": 9},
                                "enabled_periods": [1, 3],
                                "enabled": True,
                            },
                        ],
                    }
                ),
                encoding="utf-8",
            )
            settings = Settings(
                _env_file=None,
                BOT_TOKEN="token",
                POSTGRES_USER="app_user",
                POSTGRES_PASSWORD="app_password",
                TARIFFS_CONFIG_PATH=str(path),
            )

            details = subscription_webapp._serialize_referral_bonus_details(settings, "en")

        self.assertEqual([item["type"] for item in details], ["tariff_summary", "tariff_summary"])
        self.assertEqual(details[0]["title"], "Standard")
        self.assertEqual(details[0]["inviter_min_days"], 5)
        self.assertEqual(details[0]["inviter_max_days"], 10)
        self.assertEqual(details[0]["friend_min_days"], 1)
        self.assertEqual(details[0]["friend_max_days"], 2)
        self.assertEqual(
            [item["title"] for item in details[0]["details"]],
            ["2 months", "4 months"],
        )
        self.assertEqual(details[1]["title"], "Premium")
        self.assertEqual(details[1]["inviter_min_days"], 8)
        self.assertEqual(details[1]["inviter_max_days"], 24)

    def test_subscription_template_does_not_block_on_telegram_sdk(self):
        html = subscription_webapp.TEMPLATE_PATH.read_text(encoding="utf-8")

        self.assertNotIn("https://telegram.org/js/telegram-web-app.js", html)
        self.assertNotIn("https://fonts.googleapis.com", html)
        self.assertNotIn('id="logo-preload"', html)
        self.assertNotIn('href=""', html)
        self.assertNotIn("<title>/minishop</title>", html)
        self.assertIn("<title>Subscription</title>", html)
        self.assertLess(html.index("/subscription_webapp.css"), html.index("WEBAPP_JS_SCRIPT"))

    def test_mobile_bottom_nav_many_items_uses_compact_phone_layout(self):
        css_path = Path(__file__).resolve().parents[2] / "frontend/src/styles/webapp.css"
        css = css_path.read_text(encoding="utf-8")

        self.assertIn("@media (max-width: 460px)", css)
        self.assertIn(".bottom-nav.bottom-nav-many", css)
        self.assertIn(".bottom-nav.bottom-nav-many .bottom-nav-label", css)
        self.assertIn("display: none;", css)

    def test_checkout_button_price_pair_inherits_contrast_color(self):
        css_path = Path(__file__).resolve().parents[2] / "frontend/src/styles/webapp.css"
        css = css_path.read_text(encoding="utf-8")

        self.assertIn(
            ".payment-submit-button .promo-price-pair s,\n"
            ".payment-submit-button .promo-price-pair b {\n"
            "  color: inherit;\n"
            "}",
            css,
        )

    def test_server_status_defaults_to_settings_and_home_card_is_opt_in(self):
        root = Path(__file__).resolve().parents[2]
        app_mode_source = (root / "frontend/src/webapp/AppModeContent.svelte").read_text(
            encoding="utf-8"
        )
        card_source = (root / "frontend/src/webapp/ServerStatusCard.svelte").read_text(
            encoding="utf-8"
        )
        # The home screen is made of blocks (webapp/home); homeLayout.ts orders them.
        home_source = (root / "frontend/src/webapp/home/HomeServerStatusBlock.svelte").read_text(
            encoding="utf-8"
        )
        layout_source = (root / "frontend/src/lib/webapp/homeLayout.ts").read_text(encoding="utf-8")
        settings_source = (root / "frontend/src/webapp/screens/SettingsScreen.svelte").read_text(
            encoding="utf-8"
        )
        authenticated_screens_source = (
            root / "frontend/src/webapp/AuthenticatedScreens.svelte"
        ).read_text(encoding="utf-8")

        self.assertEqual(home_source.count("<ServerStatusCard"), 1)
        self.assertIn("{#if serverStatusShowOnHome}", home_source)
        # By default the status stands after the traffic and before the main buttons.
        self.assertIn(
            'return ["logo", "sections", "hero", "banners", ...middle, '
            '"server_status", "actions"];',
            layout_source,
        )
        self.assertIn(
            "const STATUS_GROUP: readonly HomeBlock[] = "
            '["subscription", "traffic", "premium_traffic", "trial"];',
            layout_source,
        )
        self.assertIn("{#if status?.enabled}", card_source)
        self.assertIn("settings-row-status", settings_source)
        self.assertIn('t("wa_server_status_title", {}, "Server status")', settings_source)
        self.assertIn("serverStatusInternal", authenticated_screens_source)
        self.assertIn('goStatus={() => goStatus("home")}', authenticated_screens_source)
        self.assertIn('openServerStatus={() => goStatus("settings")}', authenticated_screens_source)
        self.assertIn(
            "const serverStatusShowOnHome = $derived(cfg.serverStatusShowOnHome === true)",
            app_mode_source,
        )

    def test_subscription_reissue_settings_action_and_dialog_use_danger_layout(self):
        root = Path(__file__).resolve().parents[2]
        webapp_css = (root / "frontend/src/styles/webapp.css").read_text(encoding="utf-8")
        dialogs_css = (root / "frontend/src/styles/dialogs.css").read_text(encoding="utf-8")
        dialog_source = (
            root / "frontend/src/webapp/payment-dialogs/SubscriptionReissueDialog.svelte"
        ).read_text(encoding="utf-8")
        security_source = (root / "frontend/src/webapp/screens/SecurityScreen.svelte").read_text(
            encoding="utf-8"
        )
        settings_source = (root / "frontend/src/webapp/screens/SettingsScreen.svelte").read_text(
            encoding="utf-8"
        )
        devices_source = (root / "frontend/src/webapp/screens/DevicesScreen.svelte").read_text(
            encoding="utf-8"
        )

        self.assertIn(
            ".settings-row-subscription-reissue {\n  grid-column: 1 / -1;\n}",
            webapp_css,
        )
        self.assertIn("{#snippet titleIcon()}", dialog_source)
        self.assertIn("<TriangleAlert size={23} />", dialog_source)
        self.assertIn("{titleIcon}", dialog_source)
        self.assertIn(".webapp-subscription-reissue-dialog .dialog-title-with-icon", dialogs_css)
        self.assertIn("background: var(--danger-soft);", dialogs_css)
        self.assertIn(
            ".webapp-subscription-reissue-dialog .device-danger-button",
            dialogs_css,
        )
        self.assertIn('data-webapp-action="open-subscription-reissue"', security_source)
        self.assertNotIn('data-webapp-action="open-subscription-reissue"', settings_source)
        self.assertNotIn('data-webapp-action="open-subscription-reissue"', devices_source)

    def test_confirmation_dialogs_hide_redundant_close_button(self):
        root = Path(__file__).resolve().parents[2]
        shared_dialog_source = (root / "frontend/src/lib/components/ui/dialog.svelte").read_text(
            encoding="utf-8"
        )
        dialogs_css = (root / "frontend/src/styles/dialogs.css").read_text(encoding="utf-8")
        confirmation_sources = [
            root / "frontend/src/webapp/payment-dialogs/SubscriptionReissueDialog.svelte",
            root / "frontend/src/webapp/payment-dialogs/DeviceDisconnectDialog.svelte",
            root / "frontend/src/webapp/payment-dialogs/PendingPaymentCard.svelte",
            root / "frontend/src/webapp/TariffDialogs.svelte",
        ]

        self.assertIn("showCloseButton?: boolean;", shared_dialog_source)
        self.assertIn("showCloseButton = true,", shared_dialog_source)
        self.assertIn("{#if showCloseButton}", shared_dialog_source)
        self.assertIn(".dialog-head-no-close", dialogs_css)
        for source_path in confirmation_sources:
            self.assertIn(
                "showCloseButton={false}",
                source_path.read_text(encoding="utf-8"),
                source_path.name,
            )

    @patch.dict(os.environ, {"WEBAPP_USER_THEME_EFFECTS_TOGGLE_ENABLED": "true"})
    def test_webapp_bootstrap_exposes_server_status_url(self):
        settings = Settings(
            _env_file=None,
            BOT_TOKEN="123456:token",
            POSTGRES_USER="app_user",
            POSTGRES_PASSWORD="app_password",
            SERVER_STATUS_ENABLED=True,
            SERVER_STATUS_PROVIDER="url",
            SERVER_STATUS_URL="https://status.example.com",
            SERVER_STATUS_SHOW_ON_HOME=True,
            WEBAPP_COMPACT_HOME_ENABLED=True,
            WEBAPP_ADMIN_THEME_EFFECTS_ENABLED=True,
            WEBAPP_CHECKOUT_ADDON_VALUE_ANIMATION_ENABLED=False,
            WEBAPP_CHECKOUT_ADDON_EDITOR_EXPANDED_BY_DEFAULT=True,
            WEBAPP_REFERRAL_BONUS_LIST_COLLAPSIBLE=False,
            SUPPORT_LINK="https://t.me/support",
            PRIVACY_POLICY_URL="https://example.com/privacy",
            USER_AGREEMENT_URL="https://example.com/agreement",
        )
        i18n = SimpleNamespace(
            locales_data={
                "en": {
                    "menu_support_button": "Support",
                    "menu_server_status_button": "Server status",
                    "wa_server_status_title": "Custom app status",
                    "wa_nav_admin": "Admin panel",
                    "wa_promo_requires_checkout": "Apply this code at checkout.",
                    "admin_settings_title": "Admin settings",
                },
                "ru": {
                    "wa_server_status_title": "Статус в приложении",
                    "wa_nav_admin": "Админ-панель",
                    "wa_promo_requires_checkout": "Примените этот промокод при оплате.",
                },
            },
            base_locales_data={"en": {}, "ru": {}},
            reload_overrides_from_file=lambda: None,
        )
        request = SimpleNamespace(
            app={
                "settings": settings,
                "webapp_settings_cache": {"ts": 0.0, "data": {}},
                "i18n": i18n,
            },
            query={},
        )

        payload = subscription_webapp._build_webapp_bootstrap_payload(request)

        self.assertEqual(payload["config"]["serverStatusUrl"], "https://status.example.com")
        self.assertFalse(payload["config"]["serverStatusInternal"])
        self.assertTrue(payload["config"]["serverStatusShowOnHome"])
        self.assertEqual(payload["config"]["apiBase"], "/api")
        self.assertTrue(payload["config"]["userThemeModeEnabled"])
        self.assertNotIn("compactHomeEnabled", payload["config"])
        self.assertTrue(payload["config"]["adminThemeEffectsEnabled"])
        self.assertFalse(payload["config"]["userThemeEffectsToggleEnabled"])
        self.assertFalse(payload["config"]["checkoutAddonValueAnimationEnabled"])
        self.assertTrue(payload["config"]["checkoutAddonEditorExpandedByDefault"])
        self.assertNotIn("referralBonusListCollapsible", payload["config"])
        self.assertEqual(
            request.app["webapp_settings_cache"]["data"]["server_status_url"],
            "https://status.example.com",
        )
        self.assertEqual(set(payload["i18n"]), {"ru"})
        self.assertEqual(payload["i18n"]["ru"]["wa_server_status_title"], "Статус в приложении")
        self.assertEqual(payload["i18n"]["ru"]["wa_nav_admin"], "Админ-панель")
        self.assertEqual(
            payload["i18n"]["ru"]["wa_promo_requires_checkout"],
            "Примените этот промокод при оплате.",
        )
        request.cookies = {webapp_assets.WEBAPP_LANGUAGE_COOKIE: "en"}
        english_payload = subscription_webapp._build_webapp_bootstrap_payload(request)
        self.assertEqual(english_payload["config"]["language"], "en")
        self.assertEqual(set(english_payload["i18n"]), {"en"})
        self.assertEqual(
            english_payload["i18n"]["en"]["wa_server_status_title"], "Custom app status"
        )
        self.assertEqual(english_payload["i18n"]["en"]["menu_support_button"], "Support")
        self.assertNotIn("admin_settings_title", english_payload["i18n"]["en"])

    def test_webapp_bootstrap_hides_server_status_url_outside_enabled_url_mode(self):
        for enabled, provider in ((False, "url"), (True, "uptime-kuma")):
            with self.subTest(enabled=enabled, provider=provider):
                settings = Settings(
                    _env_file=None,
                    BOT_TOKEN="123456:token",
                    POSTGRES_USER="app_user",
                    POSTGRES_PASSWORD="app_password",
                    SERVER_STATUS_ENABLED=enabled,
                    SERVER_STATUS_PROVIDER=provider,
                    SERVER_STATUS_URL="https://status.example.com",
                )
                request = SimpleNamespace(
                    app={
                        "settings": settings,
                        "webapp_settings_cache": {"ts": 0.0, "data": {}},
                        "i18n": None,
                    },
                    query={},
                )

                payload = subscription_webapp._build_webapp_bootstrap_payload(request)

                self.assertEqual(payload["config"]["serverStatusUrl"], "")
                self.assertEqual(
                    payload["config"]["serverStatusInternal"],
                    enabled and provider != "url",
                )
                self.assertFalse(payload["config"]["serverStatusShowOnHome"])

    def test_webapp_bootstrap_prefers_native_legal_documents(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            legal_dir = root / "data" / "legal"
            legal_dir.mkdir(parents=True)
            (legal_dir / "policy.md").write_text("# Policy", encoding="utf-8")
            (legal_dir / "terms.md").write_text("# Terms", encoding="utf-8")
            settings = Settings(
                _env_file=None,
                BOT_TOKEN="123456:token",
                POSTGRES_USER="app_user",
                POSTGRES_PASSWORD="app_password",
                SUBSCRIPTION_MINI_APP_URL="https://app.example.com/webapp?lang=ru",
                PRIVACY_POLICY_URL="https://legacy.example/privacy",
                USER_AGREEMENT_URL="https://legacy.example/terms",
            )
            request = SimpleNamespace(
                app={
                    "settings": settings,
                    "webapp_settings_cache": {"ts": 0.0, "data": {}},
                    "i18n": None,
                },
                query={},
            )

            with patch.object(legal_document_links, "APP_ROOT", root):
                payload = subscription_webapp._build_webapp_bootstrap_payload(request)

        self.assertEqual(
            payload["config"]["privacyPolicyUrl"],
            "https://app.example.com/webapp/privacy-policy?lang=ru",
        )
        self.assertEqual(
            payload["config"]["userAgreementUrl"],
            "https://app.example.com/webapp/user-agreement?lang=ru",
        )

    def test_i18n_language_selection_rejects_unknown_and_accepts_regional_codes(self):
        locales = {"en": {"wa_title": "Title"}, "ru": {"wa_title": "Название"}}

        self.assertEqual(webapp_assets._match_webapp_language("en-US", locales), "en")
        self.assertEqual(webapp_assets._match_webapp_language("xx", locales), "")
        self.assertEqual(webapp_assets._match_webapp_language("*", locales), "")
        self.assertEqual(
            webapp_assets._filter_webapp_i18n_payload(locales, "webapp", "en"),
            {"en": {"wa_title": "Title"}},
        )

    def test_server_status_polling_starts_only_after_authenticated_data_loads(self):
        root = Path(__file__).resolve().parents[2]
        app_source = (root / "frontend/src/App.svelte").read_text(encoding="utf-8")

        self.assertIn('if (mode !== "app" || !data?.user) return;', app_source)
        self.assertIn("untrack(() => serverStatusStore.start())", app_source)

    def test_webapp_bootstrap_exposes_disabled_user_theme_mode_selection(self):
        settings = Settings(
            _env_file=None,
            BOT_TOKEN="123456:token",
            POSTGRES_USER="app_user",
            POSTGRES_PASSWORD="app_password",
            WEBAPP_USER_THEME_MODE_ENABLED=False,
        )
        request = SimpleNamespace(
            app={
                "settings": settings,
                "webapp_settings_cache": {"ts": 0.0, "data": {}},
                "i18n": None,
            },
            query={},
        )

        payload = subscription_webapp._build_webapp_bootstrap_payload(request)

        self.assertFalse(payload["config"]["userThemeModeEnabled"])

    def test_webapp_shell_preload_markup_includes_public_guide_fetch(self):
        token = "8f559061460e8fede78ef18dce887236"

        markup = webapp_assets._webapp_shell_preload_markup(
            "subscription_webapp.min.abcdef12.js",
            token,
        )
        install_markup = webapp_assets._webapp_shell_preload_markup(
            "subscription_webapp.min.abcdef12.js"
        )

        self.assertIn('href="/subscription_webapp.min.abcdef12.js"', markup)
        self.assertIn('rel="modulepreload"', markup)
        self.assertIn(f'href="/api/subscription-guides/public/{token}"', markup)
        self.assertIn('as="fetch"', markup)
        self.assertIn('crossorigin="use-credentials"', markup)
        self.assertNotIn("/api/subscription-guides/public/", install_markup)

    def test_webapp_shell_preloads_what_the_first_screen_imports(self):
        main = "subscription_webapp.min.abcdef12.js"
        startup = "subscription_webapp.startup.aB-_1234.js"
        view = "subscription_webapp.HomeStageView.cDeF5678.js"
        part = "subscription_webapp.homeFacts.gHiJ9012.js"
        files = {
            main: f'import{{a as b}}from"./{startup}";import("./{view}");',
            startup: "export{a};",
            view: f'import{{b}}from"./{startup}";import"./{part}";',
            part: "export{};",
        }
        stale = {"subscription_webapp.HomeStageView.0ldBuild.js": "export{};"}
        self.addCleanup(assets_static._CHUNK_IMPORTS_CACHE.clear)
        with tempfile.TemporaryDirectory() as tmpdir:
            for name, source in {**files, **stale}.items():
                (Path(tmpdir) / name).write_text(source, encoding="utf-8")
            with patch.object(assets_static, "ASSET_DIR", Path(tmpdir)):
                plain = webapp_assets._webapp_shell_preload_markup(main)
                staged = webapp_assets._webapp_shell_preload_markup(main, home_views=["stage"])

        # A screen opened later stays out until the theme draws the home screen with it.
        self.assertEqual(plain.count("modulepreload"), 2)
        self.assertIn(f'<link rel="modulepreload" href="/{startup}">', plain)
        self.assertEqual(staged.count("modulepreload"), 4)
        for name in files:
            self.assertIn(f'<link rel="modulepreload" href="/{name}">', staged)

    def test_webapp_shell_preloads_admin_assets_only_when_requested(self):
        default_markup = webapp_assets._webapp_shell_preload_markup(
            "subscription_webapp.min.abcdef12.js"
        )
        admin_markup = webapp_assets._webapp_shell_preload_markup(
            "subscription_webapp.min.abcdef12.js",
            admin_js_asset_name="/subscription_webapp_admin.min.12345678.js",
            admin_css_asset_name="/subscription_webapp_admin.87654321.css",
        )

        self.assertNotIn("subscription_webapp_admin", default_markup)
        self.assertIn(
            '<link rel="preload" href="/subscription_webapp_admin.87654321.css" as="style">',
            admin_markup,
        )
        self.assertIn(
            '<link rel="modulepreload" href="/subscription_webapp_admin.min.12345678.js">',
            admin_markup,
        )

    def test_frontend_starts_public_install_preload_before_mount(self):
        main_source = Path("frontend/src/main.ts").read_text(encoding="utf-8")
        public_install_actions_source = Path(
            "frontend/src/lib/webapp/publicInstallActions.ts"
        ).read_text(encoding="utf-8")
        store_source = Path(
            "frontend/src/lib/webapp/stores/installGuidesStore.svelte.ts"
        ).read_text(encoding="utf-8")

        self.assertIn("__RW_PUBLIC_INSTALL_PRELOAD__", main_source)
        self.assertIn("startPublicInstallPreload();", main_source)
        self.assertIn("loadPublicInstallGuides", public_install_actions_source)
        self.assertIn("installGuidesStore.hydrate", public_install_actions_source)
        self.assertIn("hydrate,", store_source)

    def test_home_screen_hides_unlimited_traffic_limit_cards(self):
        root = Path(__file__).resolve().parents[2]
        # The home screen derives its flags in HomeView and draws the traffic in its block.
        home_source = (root / "frontend/src/lib/webapp/homeView.svelte.ts").read_text(
            encoding="utf-8"
        )
        traffic_block_source = (
            root / "frontend/src/webapp/home/HomeTrafficBlock.svelte"
        ).read_text(encoding="utf-8")
        billing_view_source = (root / "frontend/src/lib/webapp/billingView.ts").read_text(
            encoding="utf-8"
        )
        traffic_source = (root / "frontend/src/lib/webapp/traffic.ts").read_text(encoding="utf-8")

        self.assertIn("export function regularTrafficLimitVisible", traffic_source)
        self.assertIn("!sub?.regular_unlimited_override", traffic_source)
        self.assertIn("Number(sub?.traffic_limit_bytes || 0) > 0", traffic_source)
        self.assertIn("export function premiumTrafficLimitVisible", traffic_source)
        self.assertIn("!sub?.premium_unlimited_override", traffic_source)
        self.assertIn("sub?.premium_traffic_limited === true", traffic_source)
        self.assertIn("showRegularTraffic = $derived(", home_source)
        self.assertIn(
            "this.subscription.active && regularTrafficLimitVisible(this.subscription)",
            home_source,
        )
        self.assertIn("{:else if home.showRegularTraffic}", traffic_block_source)
        self.assertIn("showPremiumTraffic = $derived.by(", home_source)
        self.assertIn(
            "sub.active && !regularTrafficDepleted(sub) && premiumTrafficLimitVisible(sub)",
            home_source,
        )
        self.assertIn("{:else if home.showPremiumTraffic}", traffic_block_source)
        self.assertNotIn("wa_premium_unlimited", traffic_block_source)
        self.assertIn("regularTrafficLimitVisible(subscription)", billing_view_source)
        self.assertIn("premiumTrafficLimitVisible(subscription)", billing_view_source)

    def test_https_webapp_logo_uses_same_origin_proxy(self):
        settings = SimpleNamespace(WEBAPP_LOGO_URL="https://cdn.example.com/logo.png")

        self.assertRegex(
            subscription_webapp._resolve_webapp_logo_url(settings),
            r"^/webapp-logo\?v=[0-9a-f]{12}$",
        )

    def test_uploaded_webapp_logo_url_is_served_directly(self):
        settings = SimpleNamespace(
            WEBAPP_LOGO_URL="/webapp-uploaded-logo/logo-abcdef1234567890.png"
        )

        self.assertEqual(
            subscription_webapp._resolve_webapp_logo_url(settings),
            "/webapp-uploaded-logo/logo-abcdef1234567890.png",
        )

    def test_default_webapp_logo_is_used_without_admin_upload(self):
        settings = SimpleNamespace(WEBAPP_LOGO_URL="")

        self.assertEqual(
            subscription_webapp._resolve_webapp_logo_url(settings),
            subscription_webapp.WEBAPP_DEFAULT_LOGO_PATH,
        )

    async def test_webapp_logo_route_serves_configured_uploaded_logo(self):
        settings = SimpleNamespace(
            WEBAPP_LOGO_URL="/webapp-uploaded-logo/logo-1111111111111111.png",
        )
        request = SimpleNamespace(app={"settings": settings})

        with tempfile.TemporaryDirectory() as tmpdir:
            logo_dir = Path(tmpdir)
            (logo_dir / "logo-1111111111111111.png").write_bytes(b"logo")
            with patch.object(assets_branding, "WEBAPP_UPLOADED_LOGO_DIR", logo_dir):
                response = await webapp_assets.webapp_logo_route(request)

        self.assertEqual(response.status, 200)
        self.assertEqual(response.content_type, "image/png")
        self.assertEqual(response.body, b"logo")

    def test_custom_webapp_favicon_takes_precedence(self):
        settings = SimpleNamespace(
            WEBAPP_FAVICON_USE_CUSTOM=True,
            WEBAPP_FAVICON_URL="/webapp-favicon/abcdef1234567890/icon-180.png",
            WEBAPP_LOGO_FAVICON_URL="/webapp-favicon/1111111111111111/icon-180.png",
        )

        self.assertEqual(
            subscription_webapp._resolve_webapp_favicon_url(settings, "/logo.png"),
            "/webapp-favicon/abcdef1234567890/icon-180.png",
        )

    def test_logo_generated_favicon_is_used_when_custom_disabled(self):
        settings = SimpleNamespace(
            WEBAPP_FAVICON_USE_CUSTOM=False,
            WEBAPP_FAVICON_URL="/webapp-favicon/abcdef1234567890/icon-180.png",
            WEBAPP_LOGO_FAVICON_URL="/webapp-favicon/1111111111111111/icon-180.png",
        )

        self.assertEqual(
            subscription_webapp._resolve_webapp_favicon_url(settings, "/logo.png"),
            "/webapp-favicon/1111111111111111/icon-180.png",
        )

    def test_default_favicon_is_used_without_logo_favicon(self):
        settings = SimpleNamespace(
            WEBAPP_FAVICON_USE_CUSTOM=False,
            WEBAPP_FAVICON_URL="/webapp-favicon/abcdef1234567890/icon-180.png",
            WEBAPP_LOGO_FAVICON_URL="/webapp-favicon/1111111111111111/icon-180.png",
        )

        self.assertEqual(
            subscription_webapp._resolve_webapp_favicon_url(settings, ""),
            subscription_webapp.WEBAPP_DEFAULT_FAVICON_URL,
        )

    def test_favicon_head_markup_includes_touch_icon(self):
        markup = subscription_webapp._favicon_head_markup(
            "/webapp-favicon/abcdef1234567890/icon-180.png"
        )

        self.assertIn('rel="apple-touch-icon"', markup)
        self.assertIn("/webapp-favicon/abcdef1234567890/icon-32.png", markup)

    def test_webapp_head_metadata_replaces_static_title_and_favicon(self):
        html = (
            '<html><head><link id="app-favicon" rel="icon" href="data:," sizes="any" />'
            "<title>/minishop</title></head><body></body></html>"
        )

        rendered = subscription_webapp._apply_webapp_head_metadata(
            html,
            "Brand & <VPN>",
            "/webapp-favicon/abcdef1234567890/icon-180.png",
        )

        self.assertIn("<title>Brand &amp; &lt;VPN&gt;</title>", rendered)
        self.assertIn('property="og:title" content="Brand &amp; &lt;VPN&gt;"', rendered)
        self.assertIn("/webapp-favicon/abcdef1234567890/icon-32.png", rendered)
        self.assertNotIn('href="data:,"', rendered)

    def test_favicon_set_generation_writes_common_icon_sizes(self):
        buffer = io.BytesIO()
        Image.new("RGBA", (2, 2), (0, 254, 122, 255)).save(buffer, format="PNG")
        png_body = buffer.getvalue()
        with tempfile.TemporaryDirectory() as tmpdir:
            with patch.object(admin_themes, "WEBAPP_FAVICON_DIR", Path(tmpdir)):
                payload = admin_themes._write_favicon_set(png_body, "image/png", "icon.png")

            self.assertRegex(
                payload["favicon_url"],
                r"^/webapp-favicon/[0-9a-f]{16}/icon-180\.png$",
            )
            digest = payload["favicon_url"].split("/")[2]
            self.assertTrue((Path(tmpdir) / digest / "icon-32.png").exists())
            self.assertTrue((Path(tmpdir) / digest / "apple-touch-icon.png").exists())
            self.assertTrue((Path(tmpdir) / digest / "favicon.ico").exists())

    async def test_current_favicon_alias_serves_generated_apple_touch_icon(self):
        digest = "abcdef1234567890"
        with tempfile.TemporaryDirectory() as tmpdir:
            icon_dir = Path(tmpdir) / digest
            icon_dir.mkdir()
            (icon_dir / "apple-touch-icon.png").write_bytes(b"touch-icon")
            settings = SimpleNamespace(
                WEBAPP_ENABLED=True,
                WEBAPP_LOGO_URL="",
                WEBAPP_FAVICON_USE_CUSTOM=True,
                WEBAPP_FAVICON_URL=f"/webapp-favicon/{digest}/icon-180.png",
                WEBAPP_LOGO_FAVICON_URL="",
            )
            request = SimpleNamespace(
                app={"settings": settings},
                path="/apple-touch-icon-precomposed.png",
            )

            with patch.object(assets_branding, "WEBAPP_FAVICON_DIR", Path(tmpdir)):
                response = await webapp_assets.webapp_current_favicon_route(request)

        self.assertEqual(response.status, 200)
        self.assertEqual(response.content_type, "image/png")
        self.assertEqual(response.body, b"touch-icon")
        self.assertEqual(response.headers["Cache-Control"], "no-cache")

    async def test_current_favicon_alias_serves_default_icon_when_unconfigured(self):
        settings = SimpleNamespace(
            WEBAPP_ENABLED=True,
            WEBAPP_LOGO_URL="",
            WEBAPP_FAVICON_USE_CUSTOM=False,
            WEBAPP_FAVICON_URL="",
            WEBAPP_LOGO_FAVICON_URL="",
        )
        request = SimpleNamespace(app={"settings": settings}, path="/icon-192.png")

        response = await webapp_assets.webapp_current_favicon_route(request)

        self.assertEqual(response.status, 200)
        self.assertEqual(response.content_type, "image/png")
        self.assertGreater(len(response.body), 0)
        self.assertEqual(response.headers["Cache-Control"], "no-cache")

    async def test_current_favicon_alias_redirect_is_not_cached(self):
        settings = SimpleNamespace(
            WEBAPP_ENABLED=True,
            WEBAPP_LOGO_URL="",
            WEBAPP_FAVICON_USE_CUSTOM=True,
            WEBAPP_FAVICON_URL="/uploaded-icon.png",
            WEBAPP_LOGO_FAVICON_URL="",
        )
        request = SimpleNamespace(app={"settings": settings}, path="/icon-192.png")

        with self.assertRaises(web.HTTPFound) as exc:
            await webapp_assets.webapp_current_favicon_route(request)

        self.assertEqual(exc.exception.location, "/uploaded-icon.png")
        self.assertEqual(exc.exception.headers["Cache-Control"], "no-cache")

    async def test_default_logo_route_serves_bundled_logo(self):
        settings = SimpleNamespace(WEBAPP_ENABLED=True)
        request = SimpleNamespace(app={"settings": settings})

        response = await webapp_assets.webapp_default_logo_route(request)

        self.assertEqual(response.status, 200)
        self.assertEqual(response.content_type, "image/webp")
        self.assertGreater(len(response.body), 0)

    def test_default_favicon_set_uses_middle_animation_frame(self):
        def visible_bytes(image: Image.Image) -> bytes:
            rgba = bytearray(image.convert("RGBA").tobytes())
            for offset in range(0, len(rgba), 4):
                if rgba[offset + 3] == 0:
                    rgba[offset : offset + 3] = b"\x00\x00\x00"
            return bytes(rgba)

        with Image.open(subscription_webapp.WEBAPP_DEFAULT_LOGO_FILE) as source:
            frame_count = getattr(source, "n_frames", 1)
            self.assertGreater(frame_count, 1)
            durations = []
            for frame_index in range(frame_count):
                source.seek(frame_index)
                durations.append(int(source.info.get("duration") or 0))
            middle_index = frame_count // 2
            if any(durations):
                midpoint = sum(durations) / 2
                elapsed = 0
                for frame_index, duration in enumerate(durations):
                    elapsed += duration
                    if elapsed >= midpoint:
                        middle_index = frame_index
                        break

            source.seek(0)
            first_frame = ImageOps.exif_transpose(source).convert("RGBA")
            source.seek(middle_index)
            middle_frame = ImageOps.exif_transpose(source).convert("RGBA")

        with Image.open(subscription_webapp.WEBAPP_DEFAULT_FAVICON_DIR / "icon-512.png") as icon:
            rendered_icon = icon.convert("RGBA")

        self.assertEqual(rendered_icon.size, (512, 512))
        self.assertEqual(visible_bytes(rendered_icon), visible_bytes(middle_frame))
        self.assertNotEqual(visible_bytes(rendered_icon), visible_bytes(first_frame))

    def test_static_webapp_template_exposes_ios_icon_aliases(self):
        template = Path("backend/bot/app/web/templates/subscription_webapp.html").read_text(
            encoding="utf-8"
        )

        self.assertIn('rel="apple-touch-icon"', template)
        self.assertIn('href="/apple-touch-icon.png"', template)

    def test_static_webapp_boot_spinner_uses_theme_accent(self):
        template = Path("backend/bot/app/web/templates/subscription_webapp.html").read_text(
            encoding="utf-8"
        )

        self.assertIn("border-top-color: var(--accent, #00fe7a)", template)
        self.assertIn('href="/favicon.ico"', template)

    def test_frontend_runtime_fallback_title_is_not_minishop_path(self):
        app_source = Path("frontend/src/App.svelte").read_text(encoding="utf-8")
        browser_source = Path("frontend/src/lib/webapp/browser.ts").read_text(encoding="utf-8")
        preview_source = Path("frontend/src/PreviewBoard.svelte").read_text(encoding="utf-8")
        admin_source = Path("frontend/src/admin/AdminPanel.svelte").read_text(encoding="utf-8")

        self.assertNotIn('title: "/minishop"', app_source)
        self.assertNotIn('CFG.title || "/minishop"', app_source)
        self.assertNotIn('brand.title || "/minishop"', browser_source)
        self.assertNotIn('config.title || "/minishop"', preview_source)
        self.assertNotIn('brandTitle = "/minishop"', admin_source)

    def test_frontend_nginx_proxies_root_icon_aliases(self):
        nginx_conf = Path("deploy/docker/frontend/nginx.conf").read_text(encoding="utf-8")

        self.assertIn("apple-touch-icon", nginx_conf)
        self.assertIn("favicon\\.ico", nginx_conf)
        self.assertIn("/webapp-default-logo.webp", nginx_conf)
        self.assertIn("proxy_pass ${WEBAPP_BACKEND_UPSTREAM};", nginx_conf)
        self.assertIn("proxy_set_header ${MINISHOP_EDGE_TOKEN_HEADER_VALUE}", nginx_conf)

    def test_frontend_nginx_proxies_shell_routes_for_dynamic_theme(self):
        nginx_conf = Path("deploy/docker/frontend/nginx.conf").read_text(encoding="utf-8")
        marker = 'location ~ "^/(?:$|login/password$|home$|plans$|checkout'

        self.assertIn(marker, nginx_conf)
        start = nginx_conf.index(marker)
        shell_block = nginx_conf[start : nginx_conf.index("\n\n", start)]

        self.assertIn("proxy_pass ${WEBAPP_BACKEND_UPSTREAM};", shell_block)
        self.assertIn("proxy_intercept_errors on;", shell_block)
        self.assertIn("error_page 502 503 504 = @webapp_static_shell;", shell_block)
        self.assertNotIn("try_files /index.html =404;", shell_block)
        self.assertIn("checkout(?:/[a-fA-F0-9]{32})?$", shell_block)
        self.assertIn("settings(?:/(?:security|notifications|payments))?$", shell_block)
        self.assertIn("invite(?:/(?:referrals|gifts(?:/new)?|codes))?$", shell_block)
        self.assertIn(
            "partner(?:/(?:links|balance|clients|commissions|withdrawals))?$", shell_block
        )
        self.assertIn("support(?:/(?:new|[0-9]+))?$", shell_block)
        self.assertIn("devices$", shell_block)
        self.assertIn("|family$|", shell_block)
        self.assertIn("admin(?:/.*)?$", shell_block)

        fallback_start = nginx_conf.index("location @webapp_static_shell")
        fallback_block = nginx_conf[fallback_start : nginx_conf.index("\n\n", fallback_start)]
        self.assertIn("try_files /index.html =404;", fallback_block)

    def test_home_logo_scale_rules_beat_late_loaded_admin_brand_styles(self):
        css = Path("frontend/src/styles/webapp.css").read_text(encoding="utf-8")
        base_css = Path("frontend/src/styles/base.css").read_text(encoding="utf-8")

        self.assertIn(".app-shell .home-brand .brand-mark.brand-mark-xl", css)
        self.assertIn(".app-shell .login-brand-auth .brand-mark.brand-mark-xl", css)
        self.assertIn(".app-shell .loader .brand-mark.brand-mark-lg", css)
        self.assertIn("--home-logo-scale-effective", css)
        self.assertIn("--home-logo-scale-mobile", base_css)
        self.assertIn("--home-logo-scale-desktop", base_css)

    def test_builtin_looks_cover_admin_range_and_sortable_controls(self):
        themes_root = Path("backend/bot/app/web/themes")
        required_selectors = (
            "ui-range-input",
            "ui-range-input__thumb",
            "ui-sortable-item",
            "ui-sortable-handle",
            "is-drop-target",
            "ui-sortable-item.is-drop-target::before",
        )

        for theme in ("ascii", "windows95"):
            css = (themes_root / theme / "style.css").read_text(encoding="utf-8")
            for selector in required_selectors:
                self.assertIn(selector, css, f"{theme} theme must style {selector}")

        windows95_css = (themes_root / "windows95" / "style.css").read_text(encoding="utf-8")
        self.assertIn("lucide-grip-vertical", windows95_css)

    def test_prune_unused_appearance_assets_keeps_only_referenced_logo_and_favicons(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            uploads = root / "uploads"
            favicons = root / "favicons"
            uploads.mkdir()
            favicons.mkdir()
            (uploads / "logo-1111111111111111.png").write_bytes(b"keep")
            (uploads / "logo-2222222222222222.png").write_bytes(b"remove")
            (uploads / "logo-3333333333333333.png").write_bytes(b"keep-extra")
            (favicons / "aaaaaaaaaaaaaaaa").mkdir()
            (favicons / "bbbbbbbbbbbbbbbb").mkdir()
            (favicons / "cccccccccccccccc").mkdir()
            (favicons / "dddddddddddddddd").mkdir()
            (favicons / "aaaaaaaaaaaaaaaa" / "icon-180.png").write_bytes(b"keep")
            (favicons / "bbbbbbbbbbbbbbbb" / "icon-180.png").write_bytes(b"keep")
            (favicons / "cccccccccccccccc" / "icon-180.png").write_bytes(b"remove")
            (favicons / "dddddddddddddddd" / "icon-180.png").write_bytes(b"keep-extra")
            settings = SimpleNamespace(
                WEBAPP_LOGO_URL="/webapp-uploaded-logo/logo-1111111111111111.png",
                WEBAPP_FAVICON_URL="/webapp-favicon/aaaaaaaaaaaaaaaa/icon-180.png",
                WEBAPP_LOGO_FAVICON_URL="/webapp-favicon/bbbbbbbbbbbbbbbb/icon-180.png",
            )

            with (
                patch.object(admin_themes, "WEBAPP_UPLOADED_LOGO_DIR", uploads),
                patch.object(admin_themes, "WEBAPP_FAVICON_DIR", favicons),
            ):
                admin_themes.prune_unused_appearance_assets(
                    settings,
                    extra_keep_urls=[
                        "/webapp-uploaded-logo/logo-3333333333333333.png",
                        "/webapp-favicon/dddddddddddddddd/icon-180.png",
                    ],
                )

            self.assertTrue((uploads / "logo-1111111111111111.png").exists())
            self.assertFalse((uploads / "logo-2222222222222222.png").exists())
            self.assertTrue((uploads / "logo-3333333333333333.png").exists())
            self.assertTrue((favicons / "aaaaaaaaaaaaaaaa").exists())
            self.assertTrue((favicons / "bbbbbbbbbbbbbbbb").exists())
            self.assertFalse((favicons / "cccccccccccccccc").exists())
            self.assertTrue((favicons / "dddddddddddddddd").exists())

    async def test_persist_appearance_upload_writes_overrides_and_clears_caches(self):
        settings = SimpleNamespace()
        request = SimpleNamespace(
            app={
                "settings": settings,
                "async_session_factory": object(),
                "webapp_settings_cache": {"ts": 123.0, "data": {"stale": True}},
                "webapp_logo_cache": ("url", b"body", "image/png"),
            }
        )
        updates = {
            "WEBAPP_LOGO_URL": "/webapp-uploaded-logo/logo-1111111111111111.png",
        }

        with (
            patch.object(
                admin_themes,
                "update_overrides",
                AsyncMock(return_value={"ok": True}),
            ) as update_mock,
            patch.object(admin_themes, "prune_unused_appearance_assets") as prune_mock,
        ):
            persisted = await admin_themes._persist_appearance_upload(request, updates, 42)

        self.assertTrue(persisted)
        update_mock.assert_awaited_once_with(
            settings,
            request.app["async_session_factory"],
            updates=updates,
            deletes=[],
            actor_id=42,
        )
        self.assertEqual(request.app["webapp_settings_cache"], {"ts": 0.0, "data": {}})
        self.assertIsNone(request.app["webapp_logo_cache"])
        prune_mock.assert_called_once_with(
            settings,
            extra_keep_urls=["/webapp-uploaded-logo/logo-1111111111111111.png"],
        )

    def test_initial_theme_head_markup_includes_css_and_tokens(self):
        cfg = builtin_webapp_themes_config("#123456")
        theme = cfg.theme_by_key("dark")
        theme.active_variant = "light"
        theme.variants["light"].home_logo_scale = 135
        theme.variants["light"].home_logo_scale_desktop = 150
        theme.variants["light"].home_logo_scale_mobile = 85
        request = SimpleNamespace(get=lambda key, default="": "nonce-value")

        markup = subscription_webapp._initial_theme_head_markup(request, theme, "#123456")

        self.assertNotIn("/webapp-theme-css/light/style.css", markup)
        self.assertIn('nonce="nonce-value"', markup)
        self.assertIn("--accent:#123456", markup)
        self.assertIn(".app-shell,.app-boot-fallback{", markup)
        self.assertIn("--bg:#f7f8fb", markup)
        self.assertIn("--home-logo-scale:1.35", markup)
        self.assertIn("--home-logo-scale-desktop:1.5", markup)
        self.assertIn("--home-logo-scale-mobile:0.85", markup)
        self.assertIn("color-scheme:light", markup)

    def test_initial_theme_head_markup_quotes_separator_token(self):
        cfg = builtin_webapp_themes_config("#123456")
        theme = cfg.theme_by_key("dark")
        theme.tokens.separator = "|"
        request = SimpleNamespace(get=lambda key, default="": "nonce-value")

        markup = subscription_webapp._initial_theme_head_markup(request, theme, "#123456")

        self.assertIn('--separator:"|"', markup)

        theme.tokens.separator = ""
        markup = subscription_webapp._initial_theme_head_markup(request, theme, "#123456")

        self.assertIn('--separator:""', markup)

    def test_theme_asset_version_bumps_for_saved_default_css_theme(self):
        previous = WebappThemesConfig(
            default_theme="dark",
            themes=[
                {
                    "key": "dark",
                    "default": True,
                    "tokens": {"color_scheme": "dark"},
                },
                {
                    "key": "custom",
                    "default": False,
                    "css_file": "style.css",
                    "assets_version": 3,
                    "tokens": {"color_scheme": "dark"},
                },
            ],
        )
        updated = WebappThemesConfig(
            default_theme="custom",
            themes=[
                {
                    "key": "dark",
                    "default": False,
                    "tokens": {"color_scheme": "dark"},
                },
                {
                    "key": "custom",
                    "default": True,
                    "css_file": "style.css",
                    "assets_version": 3,
                    "tokens": {"color_scheme": "dark"},
                },
            ],
        )

        bumped = admin_themes._bump_theme_asset_versions(updated, previous)

        self.assertEqual(bumped.theme_by_key("custom").assets_version, 4)

    def test_telegram_avatar_url_uses_same_origin_account_route(self):
        avatar = SimpleNamespace(
            user_id=123,
            image_bytes=b"avatar",
            updated_at=datetime(2026, 5, 6, 12, 0, tzinfo=UTC),
        )

        self.assertEqual(
            subscription_webapp._telegram_avatar_url(avatar),
            f"/api/account/avatar?v={int(avatar.updated_at.timestamp())}",
        )

    def test_select_compact_telegram_photo_size_prefers_small_suitable_photo(self):
        small = SimpleNamespace(width=80, height=80, file_size=5000)
        medium = SimpleNamespace(width=160, height=160, file_size=12000)
        large = SimpleNamespace(width=640, height=640, file_size=90000)

        self.assertIs(
            subscription_webapp._select_compact_telegram_photo_size([small, large, medium]),
            medium,
        )

    def test_select_full_telegram_photo_size_prefers_largest_photo(self):
        from bot.app.web.webapp.common import _select_full_telegram_photo_size

        small = SimpleNamespace(width=80, height=80, file_size=5000)
        medium = SimpleNamespace(width=160, height=160, file_size=12000)
        large = SimpleNamespace(width=640, height=640, file_size=90000)

        self.assertIs(
            _select_full_telegram_photo_size([small, large, medium]),
            large,
        )

    def test_serialize_plans_uses_traffic_packages_in_traffic_mode(self):
        settings = Settings(
            _env_file=None,
            BOT_TOKEN="token",
            POSTGRES_USER="app_user",
            POSTGRES_PASSWORD="app_password",
            TARIFFS_CONFIG_PATH="missing-tariffs.json",
            TRAFFIC_PACKAGES="10:199,50:799",
            STARS_TRAFFIC_PACKAGES="50:2500",
        )

        plans = subscription_webapp._serialize_plans(settings, "en")

        self.assertEqual([plan["traffic_gb"] for plan in plans], [10.0, 50.0])
        self.assertEqual(plans[0]["sale_mode"], "traffic")
        self.assertEqual(plans[0]["price"], 199.0)
        self.assertEqual(plans[1]["stars_price"], 2500)

    def test_serialize_payment_methods_respects_runtime_provider_toggles(self):
        # Provider toggles now live in per-provider BaseSettings models. Disable
        # all providers by giving each one an empty bundle (default ENABLED is
        # False for everything except cryptopay/yookassa, so override those too).
        from bot.payment_providers import (
            build_provider_configs,
            current_provider_configs,
        )

        build_provider_configs(force=True)
        configs = current_provider_configs()
        for service_key in ("cryptopay_service", "yookassa_service"):
            bundle = configs.get(service_key)
            if bundle and bundle.config is not None and hasattr(bundle.config, "ENABLED"):
                bundle.config.ENABLED = False

        settings = Settings(
            _env_file=None,
            BOT_TOKEN="token",
            POSTGRES_USER="app_user",
            POSTGRES_PASSWORD="app_password",
            TARIFFS_CONFIG_PATH="missing-tariffs.json",
            YOOKASSA_ENABLED=False,
            PLATEGA_ENABLED=False,
            STARS_ENABLED=False,
        )
        configured_service = SimpleNamespace(configured=True)
        app = {
            "cryptopay_service": configured_service,
            "freekassa_service": configured_service,
            "severpay_service": configured_service,
            "yookassa_service": configured_service,
            "platega_service": configured_service,
        }

        methods = subscription_webapp._serialize_payment_methods(settings, app)

        self.assertEqual(methods, [])

    def test_serialize_payment_methods_includes_provider_presentation(self):
        from bot.payment_providers import (
            build_provider_configs,
            get_provider_bundle,
            get_spec_presentation,
        )

        build_provider_configs(force=True)
        bundle = get_provider_bundle("yookassa_service")
        if bundle and bundle.config is not None:
            bundle.config.ENABLED = True
        presentation = get_spec_presentation("yookassa")
        if presentation is not None:
            presentation.WEBAPP_LABEL_RU = "Карта"
            presentation.WEBAPP_LABEL_EN = "Bank card"
            presentation.WEBAPP_ICON = "WalletCards"

        settings = Settings(
            _env_file=None,
            BOT_TOKEN="token",
            POSTGRES_USER="app_user",
            POSTGRES_PASSWORD="app_password",
            TARIFFS_CONFIG_PATH="missing-tariffs.json",
            PAYMENT_METHODS_ORDER="yookassa",
            STARS_ENABLED=False,
        )
        app = {"yookassa_service": SimpleNamespace(configured=True)}

        methods = subscription_webapp._serialize_payment_methods(settings, app, "en")

        # Only yookassa is configured/enabled; every other provider gets
        # filtered out by is_visible even though they're auto-appended to the
        # order list now.
        self.assertEqual(
            methods,
            [
                {
                    "id": "yookassa",
                    "group": "fiat",
                    "provider_id": "yookassa_service",
                    "name": "Bank card",
                    "icon": "WalletCards",
                    "balance_supported": True,
                }
            ],
        )

    def test_serialize_payment_methods_includes_wata_from_provider_config(self):
        from bot.payment_providers import build_provider_configs, get_provider_bundle

        build_provider_configs(force=True)
        bundle = get_provider_bundle("wata_service")
        self.assertIsNotNone(bundle)
        bundle.config.ENABLED = True
        bundle.config.API_TOKEN = "wata-token"

        settings = Settings(
            _env_file=None,
            BOT_TOKEN="token",
            POSTGRES_USER="app_user",
            POSTGRES_PASSWORD="app_password",
            TARIFFS_CONFIG_PATH="missing-tariffs.json",
            PAYMENT_METHODS_ORDER="wata",
            STARS_ENABLED=False,
        )
        app = {"wata_service": SimpleNamespace(configured=True)}

        methods = subscription_webapp._serialize_payment_methods(settings, app, "en")

        self.assertEqual(
            methods,
            [
                {
                    "id": "wata",
                    "group": "fiat",
                    "provider_id": "wata_service",
                    "name": "Wata",
                    "icon": "WalletCards",
                    "balance_supported": True,
                }
            ],
        )

    async def test_invalidate_all_webapp_user_caches_clears_cached_me_payload(self):
        settings = Settings(
            _env_file=None,
            BOT_TOKEN="token",
            POSTGRES_USER="app_user",
            POSTGRES_PASSWORD="app_password",
            REDIS_URL=None,
        )
        calls = 0

        async def loader():
            nonlocal calls
            calls += 1
            return {"payment_methods": [{"id": f"method-{calls}"}]}

        first = await cache_helpers.webapp_cached_user_payload(settings, "me", 42, 60, loader)
        second = await cache_helpers.webapp_cached_user_payload(settings, "me", 42, 60, loader)

        self.assertEqual(first, {"payment_methods": [{"id": "method-1"}]})
        self.assertEqual(second, first)
        self.assertEqual(calls, 1)

        await cache_helpers.invalidate_all_webapp_user_caches(settings)
        third = await cache_helpers.webapp_cached_user_payload(settings, "me", 42, 60, loader)

        self.assertEqual(third, {"payment_methods": [{"id": "method-2"}]})
        self.assertEqual(calls, 2)

    def test_serialize_plans_includes_stars_only_subscription_options(self):
        settings = Settings(
            _env_file=None,
            BOT_TOKEN="token",
            POSTGRES_USER="app_user",
            POSTGRES_PASSWORD="app_password",
            YOOKASSA_ENABLED=False,
            CRYPTOPAY_ENABLED=False,
            TARIFFS_CONFIG_PATH="missing-tariffs.json",
            MONTH_3_ENABLED=False,
            MONTH_6_ENABLED=False,
            MONTH_12_ENABLED=False,
            RUB_PRICE_1_MONTH=None,
            STARS_PRICE_1_MONTH=250,
        )

        plans = subscription_webapp._serialize_plans(settings, "en")

        self.assertEqual(len(plans), 1)
        self.assertEqual(plans[0]["months"], 1)
        self.assertEqual(plans[0]["price"], 0.0)
        self.assertEqual(plans[0]["stars_price"], 250)

    def test_resolve_webapp_js_asset_name_prefers_latest_minified_build(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            asset_dir = Path(tmpdir)
            (asset_dir / "subscription_webapp.js").write_text(
                "console.log('fallback');", encoding="utf-8"
            )
            old_asset = asset_dir / "subscription_webapp.min.11111111.js"
            new_asset = asset_dir / "subscription_webapp.min.22222222.js"
            old_asset.write_text("console.log('old');", encoding="utf-8")
            new_asset.write_text("console.log('new');", encoding="utf-8")
            os.utime(old_asset, (1, 1))
            os.utime(new_asset, (2, 2))

            with patch.object(assets_static, "ASSET_DIR", asset_dir):
                self.assertEqual(
                    subscription_webapp._resolve_webapp_js_asset_name(),
                    "subscription_webapp.min.22222222.js",
                )

    def test_resolve_webapp_asset_names_version_stable_fallbacks(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            asset_dir = Path(tmpdir)
            (asset_dir / "subscription_webapp.js").write_text(
                "console.log('fallback');", encoding="utf-8"
            )
            (asset_dir / "subscription_webapp.css").write_text(".app{color:red}", encoding="utf-8")

            with patch.object(assets_static, "ASSET_DIR", asset_dir):
                webapp_assets._ASSET_NAME_CACHE.clear()
                self.assertRegex(
                    subscription_webapp._resolve_webapp_js_asset_name(),
                    r"^subscription_webapp\.js\?v=[0-9a-f]{8}$",
                )
                self.assertRegex(
                    subscription_webapp._resolve_webapp_css_asset_name(),
                    r"^subscription_webapp\.css\?v=[0-9a-f]{8}$",
                )

    def test_resolve_webapp_admin_asset_names_prefer_latest_hashed_builds(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            asset_dir = Path(tmpdir)
            (asset_dir / "subscription_webapp_admin.js").write_text(
                "console.log('admin fallback');", encoding="utf-8"
            )
            (asset_dir / "subscription_webapp_admin.css").write_text(
                ".admin{color:red}", encoding="utf-8"
            )
            old_js = asset_dir / "subscription_webapp_admin.min.11111111.js"
            new_js = asset_dir / "subscription_webapp_admin.min.22222222.js"
            old_css = asset_dir / "subscription_webapp_admin.11111111.css"
            new_css = asset_dir / "subscription_webapp_admin.22222222.css"
            old_js.write_text("console.log('old');", encoding="utf-8")
            new_js.write_text("console.log('new');", encoding="utf-8")
            old_css.write_text(".old{}", encoding="utf-8")
            new_css.write_text(".new{}", encoding="utf-8")
            os.utime(old_js, (1, 1))
            os.utime(old_css, (1, 1))
            os.utime(new_js, (2, 2))
            os.utime(new_css, (2, 2))

            with patch.object(assets_static, "ASSET_DIR", asset_dir):
                webapp_assets._ASSET_NAME_CACHE.clear()
                self.assertEqual(
                    subscription_webapp._resolve_webapp_admin_js_asset_name(),
                    "subscription_webapp_admin.min.22222222.js",
                )
                self.assertEqual(
                    subscription_webapp._resolve_webapp_admin_css_asset_name(),
                    "subscription_webapp_admin.22222222.css",
                )

    def test_resolve_webapp_admin_asset_names_fall_back_to_runtime_builds(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            asset_dir = Path(tmpdir)
            (asset_dir / "subscription_webapp_admin.js").write_text(
                "console.log('admin fallback');", encoding="utf-8"
            )
            (asset_dir / "subscription_webapp_admin.css").write_text(
                ".admin{color:red}", encoding="utf-8"
            )

            with patch.object(assets_static, "ASSET_DIR", asset_dir):
                webapp_assets._ASSET_NAME_CACHE.clear()
                self.assertRegex(
                    subscription_webapp._resolve_webapp_admin_js_asset_name(),
                    r"^subscription_webapp_admin\.js\?v=[0-9a-f]{8}$",
                )
                self.assertRegex(
                    subscription_webapp._resolve_webapp_admin_css_asset_name(),
                    r"^subscription_webapp_admin\.css\?v=[0-9a-f]{8}$",
                )

    async def test_provider_logo_route_serves_valid_png_name(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            asset_dir = Path(tmpdir)
            logo_dir = asset_dir / "provider-logos"
            logo_dir.mkdir()
            (logo_dir / "cryptopay.png").write_bytes(b"\x89PNG\r\n\x1a\nlogo")

            request = SimpleNamespace(
                app={"settings": SimpleNamespace(WEBAPP_ENABLED=True)},
                match_info={"filename": "cryptopay.png"},
            )

            with patch.object(assets_static, "ASSET_DIR", asset_dir):
                response = await assets_static.provider_logo_asset_route(request)

            self.assertEqual(response.content_type, "image/png")
            self.assertEqual(response.body, b"\x89PNG\r\n\x1a\nlogo")

    async def test_provider_logo_route_rejects_invalid_names(self):
        asset_dir = Path("/nonexistent-provider-logo-dir")
        for bad_name in (
            "../../etc/passwd.png",
            "evil.PNG",
            ".png",
            "logo.svg",
            "a" * 65 + ".png",
            "sub/dir.png",
        ):
            request = SimpleNamespace(
                app={"settings": SimpleNamespace(WEBAPP_ENABLED=True)},
                match_info={"filename": bad_name},
            )
            with (
                patch.object(assets_static, "ASSET_DIR", asset_dir),
                self.assertRaises(web.HTTPNotFound),
            ):
                await assets_static.provider_logo_asset_route(request)

    async def test_flag_font_route_serves_local_woff2_asset(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            asset_dir = Path(tmpdir)
            font_dir = asset_dir / "fonts"
            font_dir.mkdir()
            (font_dir / assets_static.FLAG_FONT_FILENAME).write_bytes(b"wOF2font")

            request = SimpleNamespace(app={"settings": SimpleNamespace(WEBAPP_ENABLED=True)})

            with patch.object(assets_static, "ASSET_DIR", asset_dir):
                response = await assets_static.flag_font_asset_route(request)

            self.assertEqual(response.content_type, "font/woff2")
            self.assertEqual(response.body, b"wOF2font")
            self.assertEqual(
                response.headers["Cache-Control"], "public, max-age=31536000, immutable"
            )

    async def test_checkout_font_route_serves_the_bundled_fonts(self):
        request = SimpleNamespace(app={"settings": SimpleNamespace(WEBAPP_ENABLED=True)})

        for filename in assets_static.CHECKOUT_FONT_FILENAMES:
            request.match_info = {"filename": filename}
            # Without a frontend build the file of the repository is served.
            with (
                tempfile.TemporaryDirectory() as tmpdir,
                patch.object(assets_static, "ASSET_DIR", Path(tmpdir)),
            ):
                response = await assets_static.checkout_font_asset_route(request)

            self.assertEqual(response.content_type, "font/woff2")
            self.assertTrue(response.body.startswith(b"wOF2"))
            self.assertEqual(
                response.headers["Cache-Control"], "public, max-age=31536000, immutable"
            )

        request.match_info = {"filename": "Unknown.woff2"}
        with self.assertRaises(web.HTTPNotFound):
            await assets_static.checkout_font_asset_route(request)

        request.match_info = {"filename": "Spectral.woff2"}
        request.app["settings"].WEBAPP_ENABLED = False
        with self.assertRaises(web.HTTPNotFound):
            await assets_static.checkout_font_asset_route(request)

    async def test_checkout_art_route_serves_only_the_pictures_of_the_set(self):
        def request(filename: str) -> SimpleNamespace:
            return SimpleNamespace(
                app={"settings": SimpleNamespace(WEBAPP_ENABLED=True)},
                match_info={"filename": filename},
            )

        response = await assets_static.checkout_art_asset_route(request("wave-dark.webp"))
        self.assertEqual(response.content_type, "image/webp")
        self.assertEqual(response.body[:4], b"RIFF")
        self.assertEqual(response.headers["Cache-Control"], "public, max-age=31536000, immutable")
        for bad_name in ("wave.webp", "../fonts/x.webp", "unknown-dark.webp", ""):
            with self.assertRaises(web.HTTPNotFound):
                await assets_static.checkout_art_asset_route(request(bad_name))

        # The forms of the background «shapes», named by the drawings of the settings.
        screen = await assets_static.checkout_screen_asset_route(request("wave-dark.webp"))
        self.assertEqual(screen.content_type, "image/webp")
        self.assertNotEqual(screen.body, response.body)
        for bad_name in ("grain.webp", "missing-dark.webp", "../wave-dark.webp"):
            with self.assertRaises(web.HTTPNotFound):
                await assets_static.checkout_screen_asset_route(request(bad_name))

        shape = await assets_static.background_shape_asset_route(request("ribbons-light.webp"))
        self.assertEqual(shape.body[:4], b"RIFF")
        garland = await assets_static.background_shape_asset_route(request("garland-odd.webp"))
        self.assertEqual(garland.body[:4], b"RIFF")
        for bad_name in ("soft-dark.webp", "rings.webp", "../grain.webp"):
            with self.assertRaises(web.HTTPNotFound):
                await assets_static.background_shape_asset_route(request(bad_name))

    async def test_checkout_glass_route_serves_stills_and_clips_of_the_set(self):
        def request(filename: str) -> SimpleNamespace:
            return SimpleNamespace(
                app={"settings": SimpleNamespace(WEBAPP_ENABLED=True)},
                match_info={"filename": filename},
            )

        still = await assets_static.checkout_glass_asset_route(request("ring-light-75.webp"))
        self.assertEqual((still.content_type, still.body[:4]), ("image/webp", b"RIFF"))
        clip = await assets_static.checkout_glass_asset_route(request("coin-rub-dark.mp4"))
        self.assertEqual((clip.content_type, clip.body[4:8]), ("video/mp4", b"ftyp"))
        self.assertEqual(clip.headers["Cache-Control"], "public, max-age=31536000, immutable")
        for bad_name in (
            "wave-dark.webp",
            "crystal.webp",
            "../wave-dark.webp",
            "ring-9.webp",
            "ring--light.webp",
            "ring-" + "light-" * 100 + "75.webp",
            "ring-../ring-light.webp",
            "",
        ):
            with self.assertRaises(web.HTTPNotFound):
                await assets_static.checkout_glass_asset_route(request(bad_name))

    async def test_js_asset_route_sets_immutable_cache_control_for_minified_asset(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            asset_dir = Path(tmpdir)
            minified_asset = asset_dir / "subscription_webapp.min.abcdef12.js"
            minified_asset.write_text("console.log('minified');", encoding="utf-8")

            request = SimpleNamespace(
                app={"settings": SimpleNamespace(WEBAPP_ENABLED=True)},
                match_info={"asset_hash": "abcdef12"},
            )

            with patch.object(assets_static, "ASSET_DIR", asset_dir):
                response = await subscription_webapp.js_asset_route(request)

            self.assertEqual(
                response.headers["Cache-Control"], "public, max-age=31536000, immutable"
            )
            self.assertEqual(response.text, "console.log('minified');")

    async def test_admin_js_asset_route_serves_admin_bundle(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            asset_dir = Path(tmpdir)
            minified_asset = asset_dir / "subscription_webapp_admin.min.abcdef12.js"
            minified_asset.write_text("console.log('admin');", encoding="utf-8")

            request = SimpleNamespace(
                app={"settings": SimpleNamespace(WEBAPP_ENABLED=True)},
                match_info={"asset_hash": "abcdef12"},
            )

            with patch.object(assets_static, "ASSET_DIR", asset_dir):
                response = await subscription_webapp.admin_js_asset_route(request)

            self.assertEqual(
                response.headers["Cache-Control"], "public, max-age=31536000, immutable"
            )
            self.assertEqual(response.text, "console.log('admin');")

    async def test_js_asset_route_prefers_precompressed_brotli_asset(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            asset_dir = Path(tmpdir)
            minified_asset = asset_dir / "subscription_webapp.min.abcdef12.js"
            minified_asset.write_text("console.log('minified');", encoding="utf-8")
            (asset_dir / "subscription_webapp.min.abcdef12.js.br").write_bytes(b"br-body")

            request = SimpleNamespace(
                app={"settings": SimpleNamespace(WEBAPP_ENABLED=True)},
                match_info={"asset_hash": "abcdef12"},
                headers={"Accept-Encoding": "gzip, br"},
            )

            with patch.object(assets_static, "ASSET_DIR", asset_dir):
                response = await subscription_webapp.js_asset_route(request)

            self.assertEqual(response.body, b"br-body")
            self.assertEqual(response.headers["Content-Encoding"], "br")
            self.assertEqual(response.headers["Vary"], "Accept-Encoding")
            self.assertEqual(
                response.headers["Cache-Control"], "public, max-age=31536000, immutable"
            )

    async def test_css_asset_route_falls_back_to_precompressed_gzip_asset(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            asset_dir = Path(tmpdir)
            css_asset = asset_dir / "subscription_webapp.abcdef12.css"
            css_asset.write_text(".app{color:red}", encoding="utf-8")
            (asset_dir / "subscription_webapp.abcdef12.css.gz").write_bytes(b"gz-body")

            request = SimpleNamespace(
                app={"settings": SimpleNamespace(WEBAPP_ENABLED=True)},
                match_info={"asset_hash": "abcdef12"},
                headers={"Accept-Encoding": "gzip"},
            )

            with patch.object(assets_static, "ASSET_DIR", asset_dir):
                response = await subscription_webapp.css_asset_route(request)

            self.assertEqual(response.body, b"gz-body")
            self.assertEqual(response.headers["Content-Encoding"], "gzip")
            self.assertEqual(response.headers["Vary"], "Accept-Encoding")
            self.assertEqual(
                response.headers["Cache-Control"], "public, max-age=31536000, immutable"
            )

    async def test_theme_css_asset_route_serves_file_from_configured_directory(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            themes_dir = Path(tmpdir)
            (themes_dir / "custom").mkdir()
            (themes_dir / "custom" / "theme.css").write_text(
                ".theme-key-custom { --bg: red; }", encoding="utf-8"
            )
            request = SimpleNamespace(
                app={
                    "settings": SimpleNamespace(
                        WEBAPP_ENABLED=True,
                        WEBAPP_THEMES_DIR=str(themes_dir),
                    )
                },
                match_info={"path": "custom/theme.css"},
            )

            response = await subscription_webapp.theme_css_asset_route(request)

            self.assertEqual(response.content_type, "text/css")
            self.assertEqual(response.headers["Cache-Control"], "no-cache")
            self.assertIn("ETag", response.headers)
            self.assertIn("--bg: red", response.text)

    async def test_theme_css_asset_route_uses_immutable_cache_when_versioned(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            themes_dir = Path(tmpdir)
            (themes_dir / "custom").mkdir()
            (themes_dir / "custom" / "theme.css").write_text(
                ".theme-key-custom { --bg: red; }", encoding="utf-8"
            )
            request = SimpleNamespace(
                app={
                    "settings": SimpleNamespace(
                        WEBAPP_ENABLED=True,
                        WEBAPP_THEMES_DIR=str(themes_dir),
                    )
                },
                match_info={"path": "custom/theme.css"},
                query={"v": "2"},
            )

            response = await subscription_webapp.theme_css_asset_route(request)

            self.assertEqual(
                response.headers["Cache-Control"], "public, max-age=31536000, immutable"
            )

    async def test_theme_css_asset_route_returns_not_modified_for_matching_etag(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            themes_dir = Path(tmpdir)
            (themes_dir / "custom").mkdir()
            (themes_dir / "custom" / "theme.css").write_text(
                ".theme-key-custom { --bg: red; }", encoding="utf-8"
            )
            request = SimpleNamespace(
                app={
                    "settings": SimpleNamespace(
                        WEBAPP_ENABLED=True,
                        WEBAPP_THEMES_DIR=str(themes_dir),
                    )
                },
                match_info={"path": "custom/theme.css"},
                headers={},
            )

            response = await subscription_webapp.theme_css_asset_route(request)
            etag = response.headers["ETag"]
            cached_request = SimpleNamespace(
                app=request.app,
                match_info=request.match_info,
                headers={"If-None-Match": etag},
            )

            cached_response = await subscription_webapp.theme_css_asset_route(cached_request)

            self.assertEqual(cached_response.status, 304)
            self.assertEqual(cached_response.headers["ETag"], etag)
            self.assertEqual(cached_response.headers["Cache-Control"], "no-cache")

    async def test_theme_css_asset_route_serves_cached_gzip_when_accepted(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            themes_dir = Path(tmpdir)
            (themes_dir / "custom").mkdir()
            (themes_dir / "custom" / "theme.css").write_text(
                ".theme-key-custom { --bg: red; }\n", encoding="utf-8"
            )
            request = SimpleNamespace(
                app={
                    "settings": SimpleNamespace(
                        WEBAPP_ENABLED=True,
                        WEBAPP_THEMES_DIR=str(themes_dir),
                    )
                },
                match_info={"path": "custom/theme.css"},
                headers={"Accept-Encoding": "gzip"},
            )

            response = await subscription_webapp.theme_css_asset_route(request)

            self.assertEqual(response.headers["Content-Encoding"], "gzip")
            self.assertEqual(response.headers["Vary"], "Accept-Encoding")
            # A theme placed on the server predates the contract: it is served
            # in the core's layer, core.base.
            self.assertEqual(
                gzip.decompress(response.body).decode("utf-8"),
                "@layer core.reset, core.base, core.looks, plugins, theme.style, theme.custom;\n"
                "@layer core.base {\n.theme-key-custom { --bg: red; }\n}\n",
            )

    async def test_theme_asset_route_serves_default_theme_asset_from_theme_folder(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            request = SimpleNamespace(
                app={
                    "settings": SimpleNamespace(
                        WEBAPP_ENABLED=True,
                        WEBAPP_THEMES_DIR=tmpdir,
                    )
                },
                match_info={"path": "windows95/icons/save.png"},
                query={},
                headers={},
            )

            response = await subscription_webapp.theme_asset_route(request)

            self.assertEqual(response.content_type, "image/png")
            self.assertTrue((Path(tmpdir) / "windows95" / "theme.json").exists())
            self.assertTrue((Path(tmpdir) / "windows95" / "builder.json").exists())
            self.assertFalse((Path(tmpdir) / "windows95" / "style.css").exists())

    async def test_theme_css_asset_route_rejects_path_traversal(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            request = SimpleNamespace(
                app={
                    "settings": SimpleNamespace(
                        WEBAPP_ENABLED=True,
                        WEBAPP_THEMES_DIR=tmpdir,
                    )
                },
                match_info={"path": "../secret.css"},
            )

            with self.assertRaises(webapp_assets.web.HTTPNotFound):
                await subscription_webapp.theme_css_asset_route(request)

    async def test_theme_asset_route_serves_image_from_configured_directory(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            themes_dir = Path(tmpdir)
            (themes_dir / "custom" / "icons").mkdir(parents=True)
            (themes_dir / "custom" / "icons" / "save.png").write_bytes(b"png-bytes")
            request = SimpleNamespace(
                app={
                    "settings": SimpleNamespace(
                        WEBAPP_ENABLED=True,
                        WEBAPP_THEMES_DIR=str(themes_dir),
                    )
                },
                match_info={"path": "custom/icons/save.png"},
            )

            response = await subscription_webapp.theme_asset_route(request)

            self.assertEqual(response.content_type, "image/png")
            self.assertEqual(response.headers["Cache-Control"], "public, max-age=3600")
            self.assertIn("ETag", response.headers)
            self.assertEqual(response.body, b"png-bytes")

    async def test_theme_asset_route_returns_not_modified_for_matching_etag(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            themes_dir = Path(tmpdir)
            (themes_dir / "custom" / "icons").mkdir(parents=True)
            (themes_dir / "custom" / "icons" / "save.png").write_bytes(b"png-bytes")
            request = SimpleNamespace(
                app={
                    "settings": SimpleNamespace(
                        WEBAPP_ENABLED=True,
                        WEBAPP_THEMES_DIR=str(themes_dir),
                    )
                },
                match_info={"path": "custom/icons/save.png"},
                query={},
                headers={},
            )

            response = await subscription_webapp.theme_asset_route(request)
            etag = response.headers["ETag"]
            cached_request = SimpleNamespace(
                app=request.app,
                match_info=request.match_info,
                query={},
                headers={"If-None-Match": etag},
            )

            cached_response = await subscription_webapp.theme_asset_route(cached_request)

            self.assertEqual(cached_response.status, 304)
            self.assertEqual(cached_response.headers["ETag"], etag)
            self.assertEqual(cached_response.headers["Cache-Control"], "public, max-age=3600")

    async def test_theme_asset_route_uses_immutable_cache_for_versioned_assets(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            themes_dir = Path(tmpdir)
            (themes_dir / "custom" / "icons").mkdir(parents=True)
            (themes_dir / "custom" / "icons" / "save.png").write_bytes(b"png-bytes")
            request = SimpleNamespace(
                app={
                    "settings": SimpleNamespace(
                        WEBAPP_ENABLED=True,
                        WEBAPP_THEMES_DIR=str(themes_dir),
                    )
                },
                match_info={"path": "custom/icons/save.png"},
                query={"v": "6"},
            )

            response = await subscription_webapp.theme_asset_route(request)

            self.assertEqual(
                response.headers["Cache-Control"], "public, max-age=31536000, immutable"
            )

    async def test_theme_asset_route_serves_default_theme_icon_from_theme_folder(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            request = SimpleNamespace(
                app={
                    "settings": SimpleNamespace(
                        WEBAPP_ENABLED=True,
                        WEBAPP_THEMES_DIR=tmpdir,
                    )
                },
                match_info={"path": "windows95/icons/save.png"},
            )

            response = await subscription_webapp.theme_asset_route(request)

            self.assertEqual(response.content_type, "image/png")
            self.assertGreater(len(response.body), 0)
            self.assertTrue((Path(tmpdir) / "windows95" / "theme.json").exists())
            self.assertTrue((Path(tmpdir) / "windows95" / "icons" / "save.png").exists())

    async def test_theme_asset_route_rejects_path_traversal(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            request = SimpleNamespace(
                app={
                    "settings": SimpleNamespace(
                        WEBAPP_ENABLED=True,
                        WEBAPP_THEMES_DIR=tmpdir,
                    )
                },
                match_info={"path": "../secret.png"},
            )

            with self.assertRaises(webapp_assets.web.HTTPNotFound):
                await subscription_webapp.theme_asset_route(request)

    async def test_theme_asset_route_rejects_non_image_suffix(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            request = SimpleNamespace(
                app={
                    "settings": SimpleNamespace(
                        WEBAPP_ENABLED=True,
                        WEBAPP_THEMES_DIR=tmpdir,
                    )
                },
                match_info={"path": "custom/icons/readme.txt"},
            )

            with self.assertRaises(webapp_assets.web.HTTPNotFound):
                await subscription_webapp.theme_asset_route(request)

    def test_webapp_logo_disk_cache_roundtrip(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            logo_url = "https://cdn.example.com/logo.png"
            logo = (b"png-bytes", "image/png")

            with patch.object(assets_branding, "WEBAPP_LOGO_CACHE_DIR", Path(tmpdir)):
                subscription_webapp._write_webapp_logo_to_disk(logo_url, logo)

                self.assertEqual(subscription_webapp._read_webapp_logo_from_disk(logo_url), logo)

    async def test_warm_webapp_logo_cache_uses_disk_cache(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            logo_url = "https://cdn.example.com/logo.png"
            logo = (b"cached-logo", "image/png")
            app = {
                "settings": SimpleNamespace(WEBAPP_LOGO_URL=logo_url),
                "webapp_logo_cache": None,
                "webapp_logo_cache_lock": asyncio.Lock(),
            }

            with (
                patch.object(assets_branding, "WEBAPP_LOGO_CACHE_DIR", Path(tmpdir)),
                patch.object(
                    assets_branding,
                    "_hostname_resolves_to_public_address",
                    return_value=True,
                ),
                patch.object(assets_branding, "_fetch_webapp_logo") as fetch_logo,
            ):
                subscription_webapp._write_webapp_logo_to_disk(logo_url, logo)

                await subscription_webapp._warm_webapp_logo_cache(app)

            fetch_logo.assert_not_called()
            self.assertEqual(app["webapp_logo_cache"], (logo_url, logo[0], logo[1]))
