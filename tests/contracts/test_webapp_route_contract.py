import asyncio
import json
import unittest
from pathlib import Path
from types import SimpleNamespace
from typing import ClassVar
from unittest.mock import AsyncMock, patch

from aiohttp import web
from aiohttp.test_utils import make_mocked_request

from bot.app.web import admin_api, subscription_webapp
from bot.app.web.admin_api_impl import auth as admin_auth_routes
from bot.app.web.webapp import routes as webapp_routes
from bot.app.web.webapp_auth import create_webapp_session_token
from config.webapp_themes_config import WebappThemesConfig
from tests.support.settings_stub import settings_stub

REPO_ROOT = Path(__file__).resolve().parents[2]


class _Request(dict):
    def __init__(self, *, path="/", app=None, headers=None, cookies=None):
        super().__init__()
        self.path = path
        self.app = app or {}
        self.headers = headers or {}
        self.cookies = cookies or {}


class _AsyncSessionFactory:
    def __call__(self):
        return self

    async def __aenter__(self):
        return object()

    async def __aexit__(self, exc_type, exc, tb):
        return False


class _I18n:
    locales_data: ClassVar[dict[str, dict[str, str]]] = {
        "en": {
            "wa_app_launch_title": "Localized launch",
            "wa_app_launch_opening_hint": "Localized opening hint",
            "wa_app_launch_hint": "Localized manual hint",
            "wa_app_launch_button": "Localized open",
            "wa_app_launch_retry_button": "Localized retry",
            "wa_app_launch_done_title": "Localized done",
            "wa_app_launch_done_hint": "Localized done hint",
            "wa_app_launch_close_button": "Localized close",
            "wa_app_launch_unavailable_title": "Localized unavailable",
            "wa_app_launch_unavailable_hint": "Localized unavailable hint",
        }
    }

    def gettext(self, lang_code, key, **kwargs):
        return self.locales_data.get(lang_code, {}).get(key, key)


def _route_map(app: web.Application) -> dict[tuple[str, str], str]:
    routes: dict[tuple[str, str], str] = {}
    for route in app.router.routes():
        resource = route.resource
        if route.method == "HEAD" or resource is None:
            continue
        routes[(route.method, resource.canonical)] = route.handler.__name__
    return routes


class WebAppRouteContractTests(unittest.TestCase):
    def test_subscription_webapp_registers_public_and_api_routes(self):
        app = web.Application()

        subscription_webapp.setup_subscription_webapp_routes(app)

        routes = _route_map(app)
        expected = {
            ("GET", "/"): "index_route",
            ("GET", "/login/password"): "index_route",
            ("GET", "/home"): "index_route",
            ("GET", "/plans"): "index_route",
            ("GET", "/install"): "index_route",
            ("GET", "/trial"): "index_route",
            ("GET", "/open-app"): "app_deeplink_route",
            ("GET", "/s/{share_token}"): "subscription_gateway_route",
            ("GET", "/s/{share_token}/{client_type}"): "subscription_gateway_route",
            ("GET", "/invite"): "index_route",
            ("GET", "/invite/{subsection}"): "index_route",
            ("GET", "/partner/{subsection}"): "index_route",
            ("GET", "/devices"): "index_route",
            ("GET", "/family"): "index_route",
            ("GET", "/settings"): "index_route",
            ("GET", "/settings/notifications"): "index_route",
            ("GET", "/settings/payments"): "index_route",
            ("GET", "/status"): "index_route",
            ("GET", "/support/new"): "index_route",
            ("GET", "/admin"): "index_route",
            ("GET", "/admin/"): "index_route",
            ("GET", "/admin/{section}"): "plugin_admin_index_route",
            ("GET", "/admin/settings/{settings_path}"): "index_route",
            ("GET", "/admin/users/{user_id}"): "index_route",
            ("GET", "/auth/telegram/start"): "telegram_oauth_start_route",
            ("GET", "/auth/telegram/callback"): "telegram_oauth_callback_route",
            ("GET", "/health"): "health_route",
            ("GET", "/robots.txt"): "robots_txt_route",
            ("GET", "/webapp-logo"): "webapp_logo_route",
            ("GET", "/webapp-uploaded-logo/{filename}"): "webapp_uploaded_logo_route",
            ("GET", "/subscription_webapp.css"): "css_asset_route",
            ("GET", "/subscription_webapp_admin.css"): "admin_css_asset_route",
            ("GET", "/webapp-theme-css/{path}"): "theme_css_asset_route",
            ("GET", "/subscription_webapp.min.{asset_hash}.js"): "js_asset_route",
            ("GET", "/subscription_webapp.js"): "js_asset_route",
            ("GET", "/subscription_webapp_admin.min.{asset_hash}.js"): "admin_js_asset_route",
            ("GET", "/subscription_webapp_admin.js"): "admin_js_asset_route",
            ("POST", "/api/auth/telegram/nonce"): "telegram_oauth_nonce_route",
            ("POST", "/api/auth/token"): "auth_token_route",
            ("POST", "/api/auth/email/request"): "email_auth_request_route",
            ("POST", "/api/auth/email/verify"): "email_auth_verify_route",
            ("POST", "/api/auth/email/magic"): "email_auth_magic_route",
            ("POST", "/api/auth/email/password"): "email_password_auth_route",
            ("POST", "/api/auth/logout"): "logout_route",
            ("GET", "/api/me"): "me_route",
            ("GET", "/api/payments/history"): "payment_history_route",
            ("GET", "/api/status"): "server_status_route",
            ("GET", "/api/pages/{page_path}"): "information_page_content_route",
            ("GET", "/api/subscription-guides"): "subscription_guides_route",
            (
                "GET",
                "/api/subscription-guides/public/{share_token}",
            ): "public_subscription_guides_route",
            ("GET", "/api/account/avatar"): "account_avatar_route",
            ("POST", "/api/account/language"): "account_language_route",
            ("POST", "/api/account/email/request"): "account_email_request_route",
            ("POST", "/api/account/email/verify"): "account_email_verify_route",
            ("POST", "/api/account/password/request"): "account_password_request_route",
            ("POST", "/api/account/password/confirm"): "account_password_confirm_route",
            ("POST", "/api/account/telegram/link"): "account_telegram_link_route",
            ("POST", "/api/promo/apply"): "apply_promo_route",
            ("POST", "/api/promo/status"): "promo_status_route",
            ("POST", "/api/trial/activate"): "activate_trial_route",
            ("GET", "/api/devices"): "devices_route",
            ("POST", "/api/devices/disconnect"): "disconnect_device_route",
            ("GET", "/api/devices/topup-options"): "device_topup_options_route",
            ("GET", "/api/tariffs/topup-options"): "tariff_topup_options_route",
            ("GET", "/api/tariffs/change-options"): "tariff_change_options_route",
            ("POST", "/api/tariffs/change"): "tariff_change_route",
            ("POST", "/api/tariffs/change-payment"): "tariff_change_payment_route",
            ("POST", "/api/payments"): "create_payment_route",
            ("GET", "/api/payments/{payment_id}"): "payment_status_route",
            ("POST", "/api/payments/{payment_id}/cancel"): "cancel_payment_route",
            ("POST", "/api/payments/{payment_id}/qa/complete"): "complete_qa_payment_route",
            ("GET", "/{page_path}"): "information_page_route",
        }

        for key, handler_name in expected.items():
            self.assertEqual(routes.get(key), handler_name, key)

    def test_robots_txt_disallows_crawling_webapp(self):
        response = asyncio.run(subscription_webapp.robots_txt_route(_Request()))

        self.assertEqual(response.status, 200)
        self.assertEqual(response.content_type, "text/plain")
        self.assertEqual(response.headers["Cache-Control"], "public, max-age=3600")
        self.assertIn("User-agent: *", response.text)
        self.assertIn("User-agent: OAI-SearchBot", response.text)
        self.assertIn("User-agent: GPTBot", response.text)
        self.assertIn("Disallow: /", response.text)

    def test_admin_api_registers_expected_routes(self):
        app = web.Application()

        admin_api.setup_admin_routes(app)

        routes = _route_map(app)
        expected = {
            ("GET", "/api/admin/me"): "admin_me_route",
            ("GET", "/api/admin/stats"): "admin_stats_route",
            ("GET", "/api/admin/users"): "admin_users_list_route",
            ("GET", "/api/admin/users/{user_id}"): "admin_user_detail_route",
            ("GET", "/api/admin/users/{user_id}/referrals"): "admin_user_referrals_route",
            ("GET", "/api/admin/users/{user_id}/avatar"): "admin_user_avatar_route",
            ("POST", "/api/admin/users/{user_id}/ban"): "admin_user_ban_route",
            ("POST", "/api/admin/users/{user_id}/message"): "admin_user_message_route",
            (
                "POST",
                "/api/admin/users/{user_id}/message/preview",
            ): "admin_user_message_preview_route",
            ("POST", "/api/admin/users/{user_id}/reset-trial"): "admin_user_reset_trial_route",
            (
                "POST",
                "/api/admin/users/{user_id}/hwid-devices/reset",
            ): "admin_user_hwid_devices_reset_route",
            (
                "PATCH",
                "/api/admin/users/{user_id}/squad-overrides",
            ): "admin_user_squad_overrides_route",
            (
                "POST",
                "/api/admin/users/{user_id}/squad-overrides/refresh",
            ): "admin_user_squad_overrides_refresh_route",
            ("POST", "/api/admin/users/{user_id}/extend"): "admin_user_extend_route",
            ("POST", "/api/admin/users/{user_id}/tariff"): "admin_user_tariff_route",
            (
                "POST",
                "/api/admin/users/{user_id}/premium-override",
            ): "admin_user_premium_override_route",
            (
                "POST",
                "/api/admin/users/{user_id}/regular-traffic-override",
            ): "admin_user_regular_traffic_override_route",
            (
                "POST",
                "/api/admin/users/{user_id}/hwid-device-limit",
            ): "admin_user_hwid_device_limit_route",
            ("POST", "/api/admin/users/{user_id}/traffic-grant"): "admin_user_traffic_grant_route",
            ("POST", "/api/admin/users/{user_id}/traffic-reset"): "admin_user_traffic_reset_route",
            ("DELETE", "/api/admin/users/{user_id}"): "admin_user_delete_route",
            ("GET", "/api/admin/payments"): "admin_payments_list_route",
            ("GET", "/api/admin/payments/export.csv"): "admin_payments_export_route",
            ("GET", "/api/admin/promos"): "admin_promos_list_route",
            ("POST", "/api/admin/promos"): "admin_promo_create_route",
            ("GET", "/api/admin/promos/{promo_id}"): "admin_promo_detail_route",
            (
                "GET",
                "/api/admin/promos/{promo_id}/activations",
            ): "admin_promo_activations_route",
            ("PATCH", "/api/admin/promos/{promo_id}"): "admin_promo_update_route",
            ("DELETE", "/api/admin/promos/{promo_id}"): "admin_promo_delete_route",
            ("GET", "/api/admin/logs"): "admin_logs_route",
            (
                "GET",
                "/api/admin/broadcast/audience-counts",
            ): "admin_broadcast_audience_counts_route",
            ("POST", "/api/admin/broadcast"): "admin_broadcast_route",
            ("POST", "/api/admin/sync"): "admin_sync_route",
            ("GET", "/api/admin/ads"): "admin_ads_list_route",
            ("POST", "/api/admin/ads"): "admin_ad_create_route",
            ("POST", "/api/admin/ads/{campaign_id}/toggle"): "admin_ad_toggle_route",
            ("DELETE", "/api/admin/ads/{campaign_id}"): "admin_ad_delete_route",
            ("GET", "/api/admin/settings"): "admin_settings_get_route",
            ("PATCH", "/api/admin/settings"): "admin_settings_patch_route",
            ("GET", "/api/admin/information-pages"): "admin_information_page_get_route",
            ("PUT", "/api/admin/information-pages"): "admin_information_page_save_route",
            ("GET", "/api/admin/translations"): "admin_translations_get_route",
            ("PATCH", "/api/admin/translations"): "admin_translations_patch_route",
            ("GET", "/api/admin/tariffs"): "admin_tariffs_get_route",
            ("PUT", "/api/admin/tariffs"): "admin_tariffs_save_route",
            (
                "GET",
                "/api/admin/tariffs/reconciliation",
            ): "admin_tariff_reconciliation_get_route",
            (
                "POST",
                "/api/admin/tariffs/reconciliation",
            ): "admin_tariff_reconciliation_apply_route",
            (
                "GET",
                "/api/admin/tariffs/tribute/catalog",
            ): "admin_tariffs_tribute_catalog_route",
            ("GET", "/api/admin/themes"): "admin_themes_get_route",
            ("GET", "/api/admin/themes/library"): "admin_theme_library_route",
            ("POST", "/api/admin/themes/imports"): "admin_theme_import_route",
            ("GET", "/api/admin/themes/imports/{operation_id}"): "admin_theme_import_status_route",
            (
                "DELETE",
                "/api/admin/themes/imports/{operation_id}",
            ): "admin_theme_import_cancel_route",
            (
                "POST",
                "/api/admin/themes/imports/{operation_id}/install",
            ): "admin_theme_install_route",
            (
                "GET",
                "/api/admin/themes/imports/{operation_id}/preview/{key}",
            ): "admin_theme_preview_route",
            (
                "GET",
                "/api/admin/themes/library/{key}/preview",
            ): "admin_theme_installed_preview_route",
            ("DELETE", "/api/admin/themes/library/{key}"): "admin_theme_remove_route",
            ("POST", "/api/admin/themes/library/{key}/rollback"): "admin_theme_rollback_route",
            ("POST", "/api/admin/themes/export"): "admin_theme_export_route",
            ("POST", "/api/admin/themes/builder"): "admin_theme_builder_create_route",
            ("GET", "/api/admin/themes/builder/{key}"): "admin_theme_builder_read_route",
            ("PUT", "/api/admin/themes/builder/{key}"): "admin_theme_builder_publish_route",
            ("PUT", "/api/admin/themes/builder/{key}/draft"): "admin_theme_builder_draft_route",
            (
                "DELETE",
                "/api/admin/themes/builder/{key}/draft",
            ): "admin_theme_builder_draft_delete_route",
            ("PUT", "/api/admin/themes"): "admin_themes_save_route",
            ("POST", "/api/admin/appearance/logo"): "admin_appearance_logo_upload_route",
            ("POST", "/api/admin/appearance/favicon"): "admin_appearance_favicon_upload_route",
            ("GET", "/api/admin/backups"): "admin_backups_list_route",
            ("GET", "/api/admin/backup-archives/{archive_name}"): "admin_backup_detail_route",
            ("POST", "/api/admin/backups/create"): "admin_backups_create_route",
            ("POST", "/api/admin/backups/upload"): "admin_backups_upload_route",
            ("POST", "/api/admin/backups/restore"): "admin_backups_restore_route",
            ("GET", "/api/admin/panel/internal-squads"): "admin_panel_internal_squads_route",
        }

        for key, handler_name in expected.items():
            self.assertEqual(routes.get(key), handler_name, key)

    def test_marketing_pages_open_directly(self):
        app = web.Application()
        subscription_webapp.setup_subscription_webapp_routes(app)
        for path in ("/admin/audiences", "/admin/surveys", "/home/surveys?survey=1"):
            with self.subTest(path=path):
                request = make_mocked_request("GET", path, app=app)
                match = asyncio.run(app.router.resolve(request))
                self.assertEqual(match.handler.__name__, "index_route")

    def test_admin_themes_page_route_is_not_registered(self):
        app = web.Application()
        subscription_webapp.setup_subscription_webapp_routes(app)

        request = make_mocked_request("GET", "/admin/themes", app=app)
        match_info = asyncio.run(app.router.resolve(request))

        self.assertEqual(match_info.handler.__name__, "plugin_admin_index_route")
        with (
            patch.object(webapp_routes, "_active_frontends", return_value=(0, [])),
            self.assertRaises(web.HTTPNotFound),
        ):
            asyncio.run(
                webapp_routes.plugin_admin_index_route(
                    SimpleNamespace(match_info={"section": "themes"})
                )
            )

    def test_admin_appearance_page_route_is_registered(self):
        app = web.Application()
        subscription_webapp.setup_subscription_webapp_routes(app)

        request = make_mocked_request("GET", "/admin/appearance", app=app)
        match_info = asyncio.run(app.router.resolve(request))

        self.assertEqual(match_info.handler.__name__, "index_route")

    def test_admin_plugins_page_route_is_registered(self):
        app = web.Application()
        subscription_webapp.setup_subscription_webapp_routes(app)

        request = make_mocked_request("GET", "/admin/plugins", app=app)
        match_info = asyncio.run(app.router.resolve(request))

        self.assertEqual(match_info.handler.__name__, "index_route")

    def test_runtime_plugin_admin_page_routes_are_registered(self):
        app = web.Application()
        subscription_webapp.setup_subscription_webapp_routes(app)

        for path in ("/admin/pro-license", "/admin/pro-analytics", "/admin/pro-leads"):
            request = make_mocked_request("GET", path, app=app)
            match_info = asyncio.run(app.router.resolve(request))
            self.assertEqual(match_info.handler.__name__, "plugin_admin_index_route")

    def test_runtime_plugin_admin_page_requires_an_active_declared_section(self):
        plugins = [
            {
                "sections": [
                    {"id": "pro-analytics", "routeAliases": ["pro-leads"]},
                    {"id": "pro-license"},
                ]
            }
        ]
        response = web.Response(text="spa")
        with (
            patch.object(webapp_routes, "_active_frontends", return_value=(6, plugins)),
            patch.object(webapp_routes, "index_route", new_callable=AsyncMock) as index,
        ):
            index.return_value = response
            for section in ("pro-license", "pro-analytics", "pro-leads"):
                request = SimpleNamespace(match_info={"section": section})
                self.assertIs(
                    asyncio.run(webapp_routes.plugin_admin_index_route(request)), response
                )
            with self.assertRaises(web.HTTPNotFound):
                asyncio.run(
                    webapp_routes.plugin_admin_index_route(
                        SimpleNamespace(match_info={"section": "missing-plugin"})
                    )
                )

    def test_admin_translations_page_route_is_registered(self):
        app = web.Application()
        subscription_webapp.setup_subscription_webapp_routes(app)

        request = make_mocked_request("GET", "/admin/translations", app=app)
        match_info = asyncio.run(app.router.resolve(request))

        self.assertEqual(match_info.handler.__name__, "index_route")

    def test_admin_backups_page_route_is_registered(self):
        app = web.Application()
        subscription_webapp.setup_subscription_webapp_routes(app)

        request = make_mocked_request("GET", "/admin/backups", app=app)
        match_info = asyncio.run(app.router.resolve(request))

        self.assertEqual(match_info.handler.__name__, "index_route")

    def test_admin_documents_page_route_is_registered(self):
        app = web.Application()
        subscription_webapp.setup_subscription_webapp_routes(app)

        request = make_mocked_request("GET", "/admin/documents", app=app)
        match_info = asyncio.run(app.router.resolve(request))

        self.assertEqual(match_info.handler.__name__, "index_route")

    def test_admin_root_route_with_trailing_slash_is_registered(self):
        app = web.Application()
        subscription_webapp.setup_subscription_webapp_routes(app)

        request = make_mocked_request("GET", "/admin/", app=app)
        match_info = asyncio.run(app.router.resolve(request))

        self.assertEqual(match_info.handler.__name__, "index_route")

    def test_admin_settings_nested_page_route_is_registered(self):
        app = web.Application()
        subscription_webapp.setup_subscription_webapp_routes(app)

        for path in (
            "/admin/settings/payments",
            "/admin/settings/payments/platega",
            "/admin/settings/payments/platega/sbp",
        ):
            request = make_mocked_request("GET", path, app=app)
            match_info = asyncio.run(app.router.resolve(request))

            self.assertEqual(match_info.handler.__name__, "index_route")

    def test_webapp_favicon_asset_route_is_registered(self):
        app = web.Application()
        subscription_webapp.setup_subscription_webapp_routes(app)

        request = make_mocked_request(
            "GET",
            "/webapp-favicon/abcdef1234567890/icon-180.png",
            app=app,
        )
        match_info = asyncio.run(app.router.resolve(request))

        self.assertEqual(match_info.handler.__name__, "webapp_favicon_route")

    def test_webapp_root_icon_alias_routes_are_registered(self):
        app = web.Application()
        subscription_webapp.setup_subscription_webapp_routes(app)

        for path in (
            "/favicon.ico",
            "/apple-touch-icon.png",
            "/apple-touch-icon-precomposed.png",
            "/icon-192.png",
            "/icon-512.png",
        ):
            request = make_mocked_request("GET", path, app=app)
            match_info = asyncio.run(app.router.resolve(request))

            self.assertEqual(match_info.handler.__name__, "webapp_current_favicon_route")

    def test_app_deeplink_gateway_keeps_target_in_fragment(self):
        request = _Request(
            app={
                "settings": settings_stub(
                    WEBAPP_ENABLED=True,
                    WEBAPP_TITLE="/minishop",
                    DEFAULT_LANGUAGE="en",
                )
            }
        )
        request["csp_nonce"] = "nonce-value"

        response = asyncio.run(subscription_webapp.app_deeplink_route(request))

        self.assertEqual(response.status, 200)
        self.assertEqual(response.headers["Cache-Control"], "no-store")
        self.assertIn('nonce="nonce-value"', response.text)
        self.assertNotIn("__MESSAGES_JSON__", response.text)
        self.assertIn("window.location.hash", response.text)
        self.assertIn("URLSearchParams", response.text)
        self.assertIn("Settings added", response.text)
        self.assertIn("window.close()", response.text)
        self.assertNotIn('window.addEventListener("blur", notePageLeft)', response.text)
        self.assertNotIn("window.setTimeout(tryCloseWindow, 120)", response.text)
        self.assertIn("const CLOSE_ATTEMPT_DELAY_MS = 2500", response.text)
        self.assertIn("if (pageLeft || document.hidden) tryCloseWindow();", response.text)
        self.assertIn("function isAllowedAppTarget(value)", response.text)
        self.assertIn(r"/Telegram-(?:Android|iOS)\//i", response.text)
        self.assertIn('if (isTelegramInAppBrowser) {\n          render("manual");', response.text)
        self.assertIn('id="copy-button"', response.text)
        self.assertIn("navigator.clipboard.writeText(target)", response.text)
        self.assertIn("Open this page in your browser", response.text)

    def test_app_deeplink_gateway_uses_i18n_template(self):
        request = _Request(
            app={
                "settings": settings_stub(
                    WEBAPP_ENABLED=True,
                    WEBAPP_TITLE="/minishop",
                    DEFAULT_LANGUAGE="en",
                ),
                "i18n": _I18n(),
            }
        )
        request["csp_nonce"] = "nonce-value"

        response = asyncio.run(subscription_webapp.app_deeplink_route(request))

        self.assertEqual(response.status, 200)
        self.assertIn("Localized launch", response.text)
        self.assertIn("Localized done hint", response.text)
        self.assertIn("<title>/minishop - Localized launch</title>", response.text)
        self.assertTrue(
            (REPO_ROOT / "backend/bot/app/web/templates/open_app_gateway.html").is_file()
        )

    def test_app_deeplink_gateway_uses_webapp_theme_accent(self):
        catalog = WebappThemesConfig(
            default_theme="custom",
            themes=[
                {
                    "key": "custom",
                    "enabled": True,
                    "default": True,
                    "tokens": {"color_scheme": "dark", "accent": "#123abc"},
                }
            ],
        )
        request = _Request(
            app={
                "settings": settings_stub(
                    WEBAPP_ENABLED=True,
                    WEBAPP_TITLE="/minishop",
                    DEFAULT_LANGUAGE="en",
                    WEBAPP_PRIMARY_COLOR="#00fe7a",
                    webapp_themes_catalog=catalog,
                )
            }
        )
        request["csp_nonce"] = "nonce-value"

        response = asyncio.run(subscription_webapp.app_deeplink_route(request))

        self.assertEqual(response.status, 200)
        self.assertIn('id="webapp-initial-theme"', response.text)
        self.assertIn("--accent:#123abc", response.text)
        self.assertIn("background: var(--accent)", response.text)
        self.assertNotIn("background: #14b86f;", response.text)

    def test_app_deeplink_gateway_injects_scheme_allowlist_and_drops_payment_mode(self):
        buttons = [
            {"link": "customvpn://add/{{SUBSCRIPTION_LINK}}"},
            {"link": "https://apps.apple.com/app/id123"},
            {"link": "file:///etc/passwd"},
        ]
        guide_config = {"platforms": {"ios": {"apps": [{"blocks": [{"buttons": buttons}]}]}}}
        request = _Request(
            app={
                "settings": settings_stub(
                    WEBAPP_ENABLED=True, WEBAPP_TITLE="/minishop", DEFAULT_LANGUAGE="en"
                ),
                "subscription_guides_config_cache": {
                    "status": {"enabled": True, "config": guide_config}
                },
            }
        )
        request["csp_nonce"] = "nonce-value"

        response = asyncio.run(subscription_webapp.app_deeplink_route(request))

        self.assertEqual(response.status, 200)
        self.assertNotIn("__ALLOWED_SCHEMES_JSON__", response.text)
        self.assertNotIn("paymentDestination", response.text)
        self.assertIn('const rawAllowedSchemes = ["customvpn"];', response.text)
        for scheme in ("happ", "vless", "incy"):
            self.assertIn(scheme, response.text.split("DEFAULT_ALLOWED_SCHEMES")[1])
        self.assertNotIn('"file"', response.text.split("DEFAULT_ALLOWED_SCHEMES")[1])
        self.assertNotIn('"https"', response.text.split("DEFAULT_ALLOWED_SCHEMES")[1])

    def test_app_launch_i18n_keys_are_available_to_webapp_bootstrap(self):
        required_keys = {
            "wa_app_launch_title",
            "wa_app_launch_opening_hint",
            "wa_app_launch_hint",
            "wa_app_launch_button",
            "wa_app_launch_retry_button",
            "wa_app_launch_done_title",
            "wa_app_launch_done_hint",
            "wa_app_launch_close_button",
            "wa_app_launch_unavailable_title",
            "wa_app_launch_unavailable_hint",
        }
        for locale in ("en", "ru"):
            messages = json.loads((REPO_ROOT / f"locales/{locale}.json").read_text("utf-8"))
            self.assertLessEqual(required_keys, set(messages))


class AdminApiAuthContractTests(unittest.IsolatedAsyncioTestCase):
    def _settings(self):
        return SimpleNamespace(
            ADMIN_IDS=[999],
            WEBAPP_SESSION_SECRET="session-secret",
            WEBAPP_SESSION_TTL_SECONDS=3600,
        )

    async def test_admin_auth_middleware_resolves_role_from_webapp_session(self):
        settings = self._settings()
        token = create_webapp_session_token(settings, 42)
        request = _Request(
            path="/api/admin/me",
            app={
                "settings": settings,
                "async_session_factory": _AsyncSessionFactory(),
            },
            headers={},
            cookies={"rw_webapp_session": token},
        )
        handler = AsyncMock(return_value=web.json_response({"ok": True}))
        db_user = SimpleNamespace(user_id=42, telegram_id=999, is_banned=False)

        with (
            patch.object(
                admin_auth_routes.user_dal,
                "get_user_by_id",
                AsyncMock(return_value=db_user),
            ),
            patch.object(admin_auth_routes, "is_admin", AsyncMock(return_value=True)),
        ):
            response = await admin_api.admin_auth_middleware(request, handler)

        self.assertEqual(response.status, 200)
        self.assertTrue(request["admin_authorized"])
        self.assertEqual(request["admin_telegram_id"], 999)
        handler.assert_awaited_once_with(request)

    async def test_admin_auth_middleware_leaves_email_only_admin_without_telegram_chat(self):
        settings = self._settings()
        request = _Request(
            path="/api/admin/me",
            app={
                "settings": settings,
                "async_session_factory": _AsyncSessionFactory(),
            },
            headers={},
            cookies={"rw_webapp_session": create_webapp_session_token(settings, 42)},
        )
        handler = AsyncMock(return_value=web.json_response({"ok": True}))
        db_user = SimpleNamespace(user_id=42, telegram_id=None, is_banned=False)

        with (
            patch.object(
                admin_auth_routes.user_dal, "get_user_by_id", AsyncMock(return_value=db_user)
            ),
            patch.object(admin_auth_routes, "is_admin", AsyncMock(return_value=True)),
        ):
            response = await admin_api.admin_auth_middleware(request, handler)

        self.assertEqual(response.status, 200)
        self.assertTrue(request["admin_authorized"])
        self.assertNotIn("admin_telegram_id", request)

    async def test_admin_auth_middleware_rejects_banned_admin_session(self):
        settings = self._settings()
        token = create_webapp_session_token(settings, 42)
        request = _Request(
            path="/api/admin/me",
            app={
                "settings": settings,
                "async_session_factory": _AsyncSessionFactory(),
            },
            headers={},
            cookies={"rw_webapp_session": token},
        )
        handler = AsyncMock(return_value=web.json_response({"ok": True}))
        db_user = SimpleNamespace(user_id=42, telegram_id=999, is_banned=True)

        with (
            patch.object(
                admin_auth_routes.user_dal,
                "get_user_by_id",
                AsyncMock(return_value=db_user),
            ),
            self.assertRaises(web.HTTPForbidden) as raised,
        ):
            await admin_api.admin_auth_middleware(request, handler)

        self.assertEqual(raised.exception.status, 403)
        handler.assert_not_awaited()

    async def test_admin_route_rejects_authenticated_non_admin(self):
        settings = self._settings()
        token = create_webapp_session_token(settings, 42)
        request = _Request(
            path="/api/admin/me",
            app={"settings": settings},
            headers={},
            cookies={"rw_webapp_session": token},
        )
        request["admin_telegram_id"] = 123

        with self.assertRaises(web.HTTPForbidden) as raised:
            await admin_api.admin_me_route(request)

        self.assertEqual(raised.exception.status, 403)
