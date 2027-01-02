import json
from contextlib import ExitStack
from decimal import Decimal
from types import SimpleNamespace
from typing import Any
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, MagicMock, patch

from aiohttp import web

from bot.app.web.webapp import billing_options, billing_payments
from bot.app.web.webapp.payloads import WebAppPaymentCreatePayload
from bot.services.subscription_service_impl.tariff_change_quote import (
    TariffChangePreflightResult,
    TariffChangePreflightStatus,
    build_tariff_change_quote_snapshot,
    parse_tariff_change_quote_snapshot,
    preflight_paid_tariff_change,
)
from bot.services.user_balance_service import UserBalanceAllocation


class _SessionContext:
    async def __aenter__(self) -> AsyncMock:
        self.session = AsyncMock()
        return self.session

    async def __aexit__(self, *_args: object) -> None:
        return None


def _quoted_payment(**overrides: object) -> Any:
    values: dict[str, object] = {
        "user_id": 42,
        "amount": 75.5,
        "currency": "RUB",
        "sale_mode": "tariff_upgrade@pro",
        "tariff_key": "pro",
        "tariff_change_quote_snapshot": build_tariff_change_quote_snapshot(
            source_tariff_key="basic",
            target_tariff_key="pro",
            required_amount=75.5,
            currency="RUB",
            convertible_hwid_purchase_ids=[],
        ),
    }
    values.update(overrides)
    return SimpleNamespace(**values)


def _active_subscription(**overrides: object) -> Any:
    values: dict[str, object] = {
        "user_id": 42,
        "tariff_key": "basic",
        "provider": "yookassa",
        "auto_renew_enabled": False,
    }
    values.update(overrides)
    return SimpleNamespace(**values)


def _preflight(
    payment: Any,
    active_subscription: Any,
    *,
    configured_tariffs: tuple[str, ...] = ("basic", "pro"),
) -> TariffChangePreflightResult:
    tariffs = {key: SimpleNamespace(key=key, billing_model="period") for key in configured_tariffs}
    config: Any = SimpleNamespace(
        require=lambda key: tariffs[key],
        require_configured=lambda key: tariffs[key],
    )
    return preflight_paid_tariff_change(
        payment=payment,
        active_subscription=active_subscription,
        tariffs_config=config,
        expected_user_id=42,
        expected_target_tariff_key="pro",
    )


def _route_settings(tariffs: dict[str, Any]) -> Any:
    config = SimpleNamespace(require=lambda k: tariffs[k], require_configured=lambda k: tariffs[k])
    return SimpleNamespace(
        CHECKOUT_VERIFIED_EMAIL_REQUIRED=False,
        tariffs_config=config,
        DEFAULT_LANGUAGE="en",
        DEFAULT_CURRENCY_SYMBOL="RUB",
        MIGRATION_REMNASHOP_PROMO_CODE_COMPAT_ENABLED=False,
    )


def _patch_route_deps(
    stack: ExitStack, *, settings: Any, sub: Any, payload: Any, sub_service: Any = None
) -> None:
    user = SimpleNamespace(is_banned=False, panel_user_uuid="panel-user", language_code="en")
    bo = billing_options
    for ctx in (
        patch.object(bo, "_require_user_id", return_value=42),
        patch.object(bo, "_parse_model_payload", AsyncMock(return_value=payload)),
        patch.object(bo, "get_settings", return_value=settings),
        patch.object(bo, "default_payment_currency_code_for_settings", return_value="RUB"),
        patch.object(bo, "get_session_factory", return_value=lambda: _SessionContext()),
        patch.object(bo, "get_subscription_service", return_value=sub_service or SimpleNamespace()),
        patch.object(bo.user_dal, "get_user_by_id", AsyncMock(return_value=user)),
        patch.object(
            bo.subscription_dal, "get_active_subscription_by_user_id", AsyncMock(return_value=sub)
        ),
    ):
        stack.enter_context(ctx)


class TariffChangeQuoteSnapshotTests(IsolatedAsyncioTestCase):
    async def test_payment_route_persists_exact_source_amount_and_hwid_quote(self) -> None:
        tariffs = {
            "legacy-basic": SimpleNamespace(key="basic"),
            "pro": SimpleNamespace(key="pro"),
        }
        config = SimpleNamespace(
            require=lambda key: tariffs[key],
            require_configured=lambda key: tariffs[key],
        )
        settings = SimpleNamespace(
            CHECKOUT_VERIFIED_EMAIL_REQUIRED=False,
            tariffs_config=config,
            DEFAULT_LANGUAGE="en",
        )
        subscription = SimpleNamespace(
            tariff_key="legacy-basic",
            tribute_subscription_id=None,
        )
        payment_response = web.json_response({"ok": True})
        create_payment = AsyncMock(return_value=payment_response)

        with (
            patch.object(billing_options, "_require_user_id", return_value=42),
            patch.object(
                billing_options,
                "_parse_model_payload",
                AsyncMock(
                    return_value=WebAppPaymentCreatePayload(method="yookassa", tariff_key="pro")
                ),
            ),
            patch.object(billing_options, "get_settings", return_value=settings),
            patch.object(
                billing_options,
                "default_payment_currency_code_for_settings",
                return_value="RUB",
            ),
            patch.object(
                billing_options,
                "get_session_factory",
                return_value=lambda: _SessionContext(),
            ),
            patch.object(
                billing_options,
                "get_subscription_service",
                return_value=SimpleNamespace(
                    calculate_tariff_switch_options_with_hwid=AsyncMock(
                        return_value={
                            "mode": "period_to_period",
                            "paid_diff_rub": 75.5,
                            "convertible_hwid_purchase_ids": [7, 9],
                        }
                    )
                ),
            ),
            patch.object(
                billing_options.user_dal,
                "get_user_by_id",
                AsyncMock(
                    return_value=SimpleNamespace(
                        is_banned=False,
                        panel_user_uuid="panel-user",
                        language_code="en",
                    )
                ),
            ),
            patch.object(
                billing_options.subscription_dal,
                "get_active_subscription_by_user_id",
                AsyncMock(return_value=subscription),
            ),
            patch.object(billing_options, "_active_tribute_recurrence", return_value=False),
            patch("bot.services.account_roles.is_admin", AsyncMock(return_value=False)),
            patch.object(billing_options, "_create_subscription_payment", create_payment),
        ):
            response = await billing_options.tariff_change_payment_route(SimpleNamespace())

        self.assertIs(response, payment_response)
        create_args = create_payment.await_args
        assert create_args is not None
        raw_snapshot = create_args.kwargs["tariff_change_quote_snapshot"]
        snapshot = parse_tariff_change_quote_snapshot(raw_snapshot)
        self.assertIsNotNone(snapshot)
        assert snapshot is not None
        self.assertEqual(snapshot.source_tariff_key, "basic")
        self.assertEqual(snapshot.target_tariff_key, "pro")
        self.assertEqual(snapshot.required_amount, Decimal("75.5"))
        self.assertEqual(snapshot.currency, "RUB")
        self.assertEqual(snapshot.convertible_hwid_purchase_ids, (7, 9))

    def test_snapshot_amount_comparison_uses_currency_precision(self) -> None:
        raw_snapshot = build_tariff_change_quote_snapshot(
            source_tariff_key="basic",
            target_tariff_key="pro",
            required_amount=75.5,
            currency="rub",
            convertible_hwid_purchase_ids=[],
        )
        snapshot = parse_tariff_change_quote_snapshot(raw_snapshot)

        assert snapshot is not None
        self.assertTrue(snapshot.charged_amount_matches(75.5000001))
        self.assertFalse(snapshot.charged_amount_matches(75.49))

    def test_preflight_rejects_cross_payment_identity_amount_and_currency(self) -> None:
        invalid_payments = (
            _quoted_payment(user_id=777),
            _quoted_payment(amount=75.49),
            _quoted_payment(currency="USD"),
            _quoted_payment(sale_mode="tariff_upgrade@other"),
            _quoted_payment(tariff_key="other"),
        )

        for payment in invalid_payments:
            with self.subTest(payment=payment):
                result = _preflight(payment, _active_subscription())
                self.assertEqual(result.status, TariffChangePreflightStatus.INVALID)

    def test_preflight_classifies_only_deterministic_state_drift_as_stale(self) -> None:
        cases = (
            (
                _active_subscription(tariff_key="pro"),
                ("basic", "pro"),
                "source_tariff_changed",
            ),
            (
                _active_subscription(),
                ("basic",),
                "target_tariff_unconfigured",
            ),
            (
                _active_subscription(provider="tribute", auto_renew_enabled=True),
                ("basic", "pro"),
                "active_tribute_recurrence",
            ),
        )

        for active_subscription, configured_tariffs, reason in cases:
            with self.subTest(reason=reason):
                result = _preflight(
                    _quoted_payment(),
                    active_subscription,
                    configured_tariffs=configured_tariffs,
                )
                self.assertEqual(
                    result.status,
                    TariffChangePreflightStatus.DETERMINISTIC_STALE,
                )
                self.assertEqual(result.reason, reason)

    def test_mixed_payment_must_cover_the_full_quote(self) -> None:
        for source in ("user", "partner"):
            internal = _quoted_payment(
                provider=source + "_balance",
                checkout_total_amount=75.5,
                **{f"{source}_balance_amount_minor": 7550, f"{source}_balance_currency_scale": 2},
            )
            self.assertTrue(_preflight(internal, _active_subscription()).allowed)
            for external, minor, scale, valid in [
                (55.5, 2000, 2, True),
                (55.49, 2000, 2, False),
                (55.5, 2000, 0, False),
                (55.5, 1999, 2, False),
            ]:
                payment = _quoted_payment(
                    amount=external,
                    checkout_total_amount=75.5,
                    **{
                        f"{source}_balance_amount_minor": minor,
                        f"{source}_balance_currency_scale": scale,
                    },
                )
                self.assertEqual(_preflight(payment, _active_subscription()).allowed, valid)

    def test_preflight_accepts_matching_immutable_quote(self) -> None:
        result = _preflight(_quoted_payment(), _active_subscription())

        self.assertEqual(result.status, TariffChangePreflightStatus.OK)
        self.assertTrue(result.allowed)

    def test_preflight_rejects_billing_model_drift_under_the_same_keys(self) -> None:
        tariffs = {
            "basic": SimpleNamespace(key="basic", billing_model="period"),
            "pro": SimpleNamespace(key="pro", billing_model="traffic"),
        }
        config: Any = SimpleNamespace(require=lambda key: tariffs[key])

        result = preflight_paid_tariff_change(
            payment=_quoted_payment(),
            active_subscription=_active_subscription(),
            tariffs_config=config,
            expected_user_id=42,
            expected_target_tariff_key="pro",
        )

        self.assertEqual(
            result.status,
            TariffChangePreflightStatus.DETERMINISTIC_STALE,
        )
        self.assertEqual(result.reason, "target_tariff_changed")

    async def test_change_payment_route_user_balance_full_and_partial(self) -> None:
        settings = _route_settings(
            {"basic": SimpleNamespace(key="basic"), "pro": SimpleNamespace(key="pro")}
        )
        sub = _active_subscription(tribute_subscription_id=None)
        sub_service = SimpleNamespace(
            calculate_tariff_switch_options_with_hwid=AsyncMock(
                return_value={"paid_diff_rub": 75.5, "convertible_hwid_purchase_ids": []}
            )
        )
        external_resp = web.json_response({"ok": True, "url": "https://pay.test"})
        completed = web.json_response({"ok": True, "action": "completed"})
        provider_create = AsyncMock(return_value=external_resp)
        is_visible = MagicMock(return_value=True)
        ok_fn = MagicMock(return_value=True)
        ext_spec = SimpleNamespace(
            create_webapp_payment=provider_create,
            is_visible_for_user=is_visible,
            is_usable_for_payment_currency=ok_fn,
            is_usable_for_payment_context=ok_fn,
            is_usable_for_payment_amount=ok_fn,
            manages_recurring=False,
            reuse_webapp_payment=False,
        )
        bp = billing_payments
        for method, applied_minor, expected in (
            ("balance", 7550, completed),
            ("yookassa", 2000, external_resp),
        ):
            with self.subTest(method=method):
                payload = WebAppPaymentCreatePayload(
                    method=method,
                    tariff_key="pro",
                    balance_source="user",
                    payer_email="user@example.com",
                    payer_phone="+79990001122",
                )
                alloc = UserBalanceAllocation(42, "RUB", 2, 7550, applied_minor)
                allocate = AsyncMock(return_value=alloc)
                finalize = AsyncMock(return_value=completed)
                with ExitStack() as stack:
                    _patch_route_deps(
                        stack, settings=settings, sub=sub, payload=payload, sub_service=sub_service
                    )
                    for patcher in (
                        patch.object(bp, "allocate_checkout_balance", allocate),
                        patch.object(bp, "create_fully_balance_funded_payment", finalize),
                        patch.object(bp, "get_settings", return_value=settings),
                        patch.object(bp, "get_i18n", return_value=None),
                        patch.object(
                            bp, "snapshot_current_entitlement_context", AsyncMock(return_value="s")
                        ),
                        patch("bot.services.account_roles.is_admin", AsyncMock(return_value=True)),
                        patch("bot.payment_providers.get_provider_spec", return_value=ext_spec),
                    ):
                        stack.enter_context(patcher)
                    req: Any = SimpleNamespace(app={})
                    response = await billing_options.tariff_change_payment_route(req)
                self.assertIs(response, expected)
                assert allocate.await_args is not None
                self.assertEqual(allocate.await_args.kwargs["balance_source"], "user")
                if method == "balance":
                    assert finalize.await_args is not None
                    ctx = finalize.await_args.kwargs["payment_context"]
                    self.assertEqual(ctx.price, 0)
                else:
                    assert provider_create.await_args is not None
                    ctx = provider_create.await_args.args[0]
                    self.assertEqual(ctx.price, 55.5)
                    self.assertEqual(ctx.user_balance_amount_minor, 2000)
                    is_visible.assert_called_once_with(settings, {}, is_admin=True)
                self.assertEqual(ctx.payer_email, "user@example.com")
                self.assertEqual(ctx.payer_phone, "+79990001122")

    async def test_tariff_routes_return_400_for_deleted_or_disabled_tariff(self) -> None:
        settings = _route_settings({"basic": SimpleNamespace(key="basic", enabled=True)})
        cases: tuple[tuple[Any, str | None, str, str], ...] = (
            (billing_options.tariff_topup_options_route, "gone", "basic", "invalid_plan"),
            (billing_options.tariff_change_options_route, "gone", "basic", "invalid_plan"),
            (billing_options.tariff_change_payment_route, "basic", "disabled", "invalid_plan"),
            (billing_options.tariff_change_payment_route, "gone", "basic", "invalid_plan"),
            (billing_options.tariff_change_payment_route, None, "basic", "subscription_required"),
        )
        for route, sub_key, target_key, expected_error in cases:
            with self.subTest(route=route.__name__, sub_key=sub_key, target_key=target_key):
                sub = _active_subscription(tariff_key=sub_key, tribute_subscription_id=None)
                payload = WebAppPaymentCreatePayload(method="yookassa", tariff_key=target_key)
                with ExitStack() as stack:
                    _patch_route_deps(stack, settings=settings, sub=sub, payload=payload)
                    response = await route(SimpleNamespace(query={}))
                self.assertEqual(response.status, 400)
                self.assertEqual(json.loads(response.text)["error"], expected_error)
