"""Free account changes must be visible in the next ``/api/me`` response."""

import json
from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, patch

from aiohttp import web

import bot.app.web.subscription_webapp  # noqa: F401
from bot.app.web.webapp import account as account_module
from bot.app.web.webapp import (
    billing_options,
    billing_subscription,
    billing_subscription_days,
)
from bot.app.web.webapp.cache_helpers import webapp_cached_user_payload
from bot.app.web.webapp.payloads import WebAppPaymentCreatePayload
from bot.services.promo_code_service import (
    PromoCheckoutRequired,
    PromoTariffAssigned,
    PromoTariffPreview,
)
from tests.support.settings_stub import settings_stub

USER_ID = 42
END_DATE = datetime(2030, 1, 1, tzinfo=UTC)


class _SessionFactory:
    def __init__(self, session: Any) -> None:
        self.session = session

    def __call__(self) -> "_SessionFactory":
        return self

    async def __aenter__(self) -> Any:
        return self.session

    async def __aexit__(self, *_exc: object) -> bool:
        return False


class WebAppEntitlementCacheTests(IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        # What the database holds: routes stage a tariff and commit makes it visible.
        self.committed = "basic"
        self.staged = "basic"
        self.settings: Any = settings_stub(
            REDIS_URL=None,
            WEBAPP_ME_CACHE_TTL_SECONDS=60,
            WEBAPP_DEVICES_CACHE_TTL_SECONDS=60,
            DEFAULT_LANGUAGE="en",
            tariffs_config=SimpleNamespace(),
        )
        self.request: Any = SimpleNamespace(query={}, headers={}, match_info={})
        self.session = SimpleNamespace(
            commit=AsyncMock(side_effect=self._commit), rollback=AsyncMock()
        )
        self.user = SimpleNamespace(
            user_id=USER_ID, is_banned=False, panel_user_uuid="panel-user", language_code="en"
        )
        for module in (
            account_module,
            billing_options,
            billing_subscription,
            billing_subscription_days,
        ):
            self._patch(module, "get_settings", return_value=self.settings)
            self._patch(module, "get_session_factory", return_value=_SessionFactory(self.session))
            self._patch(module.user_dal, "get_user_by_id", AsyncMock(return_value=self.user))
        for module in (account_module, billing_options, billing_subscription):
            self._patch(module, "_require_user_id", return_value=USER_ID)
        self._patch(account_module, "_build_user_payload", AsyncMock(side_effect=self._payload))

    def _patch(self, target: Any, name: str, *args: Any, **kwargs: Any) -> None:
        patcher = patch.object(target, name, *args, **kwargs)
        patcher.start()
        self.addCleanup(patcher.stop)

    async def _commit(self) -> None:
        self.committed = self.staged

    async def _payload(self, *_args: object) -> dict[str, str]:
        return {"tariff_key": self.committed}

    async def _shown(self) -> tuple[str, str]:
        """The tariff behind the cached home and devices payloads."""
        response = await account_module.me_route(self.request)
        devices = await webapp_cached_user_payload(
            self.settings, "devices", USER_ID, 60, self._payload
        )
        return json.loads(response.text or "")["tariff_key"], devices["tariff_key"]

    async def _change_tariff(self, *, succeeds: bool = True) -> web.Response:
        async def switch(*_args: object) -> dict[str, str] | None:
            self.staged = "pro"
            return {"tariff_key": "pro"} if succeeds else None

        with (
            patch.object(
                billing_options,
                "_parse_model_payload",
                AsyncMock(return_value=SimpleNamespace(mode="recalc_days", tariff_key="pro")),
            ),
            patch.object(
                billing_options,
                "get_subscription_service",
                return_value=SimpleNamespace(switch_tariff_without_payment=switch),
            ),
            patch.object(
                billing_options.subscription_dal,
                "get_active_subscription_by_user_id",
                AsyncMock(return_value=SimpleNamespace(tariff_key="basic")),
            ),
            patch.object(billing_options, "_active_tribute_recurrence", return_value=False),
        ):
            response: web.Response = await billing_options.tariff_change_route(self.request)
        return response

    async def _apply_code(self, result: object) -> web.Response:
        async def apply(*_args: object, **_kwargs: object) -> tuple[bool, object]:
            self.staged = "pro"
            return True, result

        with (
            patch.object(
                billing_subscription,
                "_parse_model_payload",
                AsyncMock(return_value=SimpleNamespace(code="GIFT", confirmed_target=None)),
            ),
            patch.object(
                billing_subscription,
                "get_promo_code_service",
                return_value=SimpleNamespace(apply_promo_code=apply),
            ),
        ):
            response: web.Response = await billing_subscription.apply_promo_route(self.request)
        return response

    async def test_free_tariff_change_is_visible_at_once(self) -> None:
        self.assertEqual(await self._shown(), ("basic", "basic"))

        response = await self._change_tariff()

        self.assertEqual(response.status, 200)
        self.assertEqual(await self._shown(), ("pro", "pro"))

    async def test_rejected_tariff_change_keeps_the_cached_payload(self) -> None:
        await self._shown()

        with patch.object(
            billing_options, "_invalidate_webapp_user_caches", AsyncMock()
        ) as invalidate:
            response = await self._change_tariff(succeeds=False)

        self.assertEqual(response.status, 400)
        invalidate.assert_not_awaited()

    async def test_applied_code_is_visible_at_once(self) -> None:
        for result in (END_DATE, PromoTariffAssigned(tariff_key="pro", end_date=END_DATE)):
            with self.subTest(result=type(result).__name__):
                self.committed = self.staged = "basic"
                await account_module._invalidate_webapp_user_caches(
                    self.settings, USER_ID, include_devices=True
                )
                self.assertEqual(await self._shown(), ("basic", "basic"))

                response = await self._apply_code(result)

                self.assertEqual(response.status, 200)
                self.assertEqual(await self._shown(), ("pro", "pro"))

    async def test_code_that_only_needs_an_answer_keeps_the_cached_payload(self) -> None:
        for result in (
            PromoCheckoutRequired(code="GIFT", effect_summary="", applies_to="all"),
            PromoTariffPreview(code="GIFT", target="pro", message=""),
        ):
            with (
                self.subTest(result=type(result).__name__),
                patch.object(
                    billing_subscription, "_invalidate_webapp_user_caches", AsyncMock()
                ) as invalidate,
            ):
                response = await self._apply_code(result)

                self.assertEqual(response.status, 200)
                invalidate.assert_not_awaited()

    async def test_addon_bought_with_days_is_visible_at_once(self) -> None:
        async def purchase(*_args: object, **_kwargs: object) -> SimpleNamespace:
            self.staged = "pro"
            return SimpleNamespace(payment_id=7)

        self.assertEqual(await self._shown(), ("basic", "basic"))
        with (
            patch.object(
                billing_subscription_days, "checkout_email_missing", AsyncMock(return_value=False)
            ),
            patch.object(billing_subscription_days, "get_i18n", return_value=None),
            patch.object(billing_subscription_days, "get_subscription_service"),
            patch.object(
                billing_subscription_days, "_localized_payment_description", return_value=""
            ),
            patch.object(billing_subscription_days, "purchase_with_days", purchase),
        ):
            response = await billing_subscription_days.create_subscription_days_payment(
                self.request,
                USER_ID,
                WebAppPaymentCreatePayload(
                    method="subscription_days",
                    quote_token="quote",
                    sale_mode="hwid_devices",
                    tariff_key="basic",
                    device_count=1,
                ),
            )

        self.assertEqual(response.status, 200)
        self.assertEqual(await self._shown(), ("pro", "pro"))
