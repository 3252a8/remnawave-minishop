from __future__ import annotations

import asyncio
import hashlib
import hmac
import logging
import time
from types import SimpleNamespace
from typing import Any, cast
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from aiogram import types
from aiohttp import web
from aiohttp.test_utils import TestServer

from bot.payment_providers.base import WebAppPaymentContext
from bot.payment_providers.rollypay import SPECS, RollyPayConfig, RollyPayService
from bot.payment_providers.rollypay import service as rollypay_service
from bot.payment_providers.rollypay.subscriptions import (
    _subscription_create_payload,
    interval_for_checkout,
    interval_for_months,
    subscription_context_supported,
)
from bot.payment_providers.shared import CreatePaymentRequest
from bot.services.rollypay_reconciliation_worker import RollyPayReconciliationWorker
from bot.services.settings_override_service import apply_overrides
from config.subscription_periods import with_period_days


def test_payment_creation_uses_a_persisted_admin_api_url() -> None:
    async def scenario() -> None:
        received: list[dict[str, object]] = []

        async def create(request: web.Request) -> web.Response:
            assert request.headers["X-API-Key"] == "api-key"
            received.append(await request.json())
            return web.json_response(
                {"payment": {"id": "payment-110", "payment_url": "https://pay.example.com/110"}}
            )

        app = web.Application()
        app.router.add_post("/api/v1/payments", create)
        server = TestServer(app)
        await server.start_server()
        from bot.payment_providers import registry

        registry.build_provider_configs(force=True)
        service = _service()
        bundle = registry.get_provider_bundle("rollypay_service")
        assert bundle is not None and isinstance(bundle.config, RollyPayConfig)
        service.config = bundle.config
        try:
            # Startup creates the env bundle before loading the DB overrides.
            assert (
                apply_overrides(
                    service.settings,
                    {
                        "ROLLYPAY_ENABLED": True,
                        "ROLLYPAY_API_KEY": "api-key",
                        "ROLLYPAY_SIGNING_SECRET": "signing-secret",
                        "ROLLYPAY_BASE_URL": str(server.make_url("/api/v1")),
                    },
                )
                == 4
            )
            ok, data = await service.create_payment(
                CreatePaymentRequest(
                    payment=SimpleNamespace(payment_id=110),
                    user_id=42,
                    amount=1500,
                    currency="RUB",
                    description="Subscription",
                    months=1,
                    sale_mode="subscription@basic",
                ),
                variant="all_methods",
            )
            assert ok and data["id"] == "payment-110"
            assert data["payment_url"] == "https://pay.example.com/110"
            assert len(received) == 1 and received[0]["order_id"] == "minishop-110"
        finally:
            await service.close()
            await server.close()
            registry.build_provider_configs(force=True)

    asyncio.run(scenario())


@pytest.mark.parametrize("spec", SPECS, ids=lambda spec: spec.id)
@pytest.mark.parametrize("promo", ["", "|p12"])
def test_imported_tariff_checkout_callbacks_fit_telegram_limit(spec, promo: str) -> None:
    sale_mode = with_period_days("subscription@imported_tariff_12345", 90) + "|bot" + promo
    data = spec.callback_data(value="3", rub_price=1500.0, stars_price=None, sale_mode=sale_mode)

    assert data is not None
    assert data.startswith("pay_")  # Preserve the shared payment cooldown classification.
    assert len(data.encode("utf-8")) <= 64
    assert data.split(":", 3)[1:] == ["3", "1500.0", sale_mode]


@pytest.mark.parametrize(
    ("index", "legacy_prefix"),
    list(
        enumerate(
            (
                "pay_rollypay_all",
                "pay_rollypay_sbp",
                "pay_rollypay_card",
                "pay_rollypay_intl",
                "pay_rollypay_crypto",
                "pay_rollypay_sub",
            )
        )
    ),
)
def test_compact_and_existing_buttons_route_to_same_method(index, legacy_prefix) -> None:
    async def scenario() -> None:
        spec = SPECS[index]
        for prefix in (legacy_prefix, spec.callback_prefix):
            callback = types.CallbackQuery(
                id="test",
                from_user=types.User(id=42, is_bot=False, first_name="Test"),
                chat_instance="test",
                data=f"{prefix}:3:1500.0:subscription@basic|d90|bot",
            )
            handled, _ = await rollypay_service.router.callback_query.handlers[0].check(callback)
            assert handled
            run = AsyncMock()
            with patch.object(rollypay_service, "run_callback_payment", run):
                await rollypay_service.pay_rollypay_callback_handler(
                    callback, AsyncMock(), {}, _service(), AsyncMock()
                )
            run.assert_awaited_once()
            assert run.await_args is not None
            assert run.await_args.args[0].spec is spec
            assert run.await_args.args[1] is callback

    asyncio.run(scenario())


def _service(**config_overrides: object) -> RollyPayService:
    config = RollyPayConfig(
        ENABLED=True,
        API_KEY="api-key",
        SIGNING_SECRET="signing-secret",
        TERMINAL_ID="terminal-id",
        **config_overrides,
    )
    return RollyPayService(
        bot=SimpleNamespace(),
        settings=SimpleNamespace(
            PAYMENT_REQUEST_TIMEOUT_SECONDS=10,
            ADMIN_IDS=[42],
            DEFAULT_LANGUAGE="en",
        ),
        config=config,
        i18n=SimpleNamespace(),
        async_session_factory=SimpleNamespace(),
        subscription_service=SimpleNamespace(),
        referral_service=SimpleNamespace(),
        default_return_url="https://t.me/example_bot",
    )


def test_specs_cover_all_documented_checkout_methods_and_provider_managed_recurring() -> None:
    assert [spec.id for spec in SPECS] == [
        "rollypay",
        "rollypay_sbp",
        "rollypay_card",
        "rollypay_international",
        "rollypay_crypto",
        "rollypay_subscription",
    ]
    assert SPECS[-1].manages_recurring is True
    assert SPECS[-1].supports_recurring is False
    assert SPECS[-1].supported_currencies == ("RUB",)
    assert SPECS[-1].enabled(RollyPayConfig(ENABLED=True, SUBSCRIPTION_ENABLED=True)) is False
    assert (
        SPECS[-1].enabled(
            RollyPayConfig(
                ENABLED=True,
                SUBSCRIPTION_ENABLED=True,
                TERMINAL_ID="terminal-id",
            )
        )
        is True
    )
    assert _service(SUBSCRIPTION_ENABLED=False).manages_recurrence is True


def test_subscription_periods_match_rollypay_plans_and_exclude_sandbox() -> None:
    assert interval_for_months(1) == "month"
    assert interval_for_months(3) == "quarter"
    assert interval_for_months(12) == "year"
    assert interval_for_months(6) is None
    assert subscription_context_supported(RollyPayConfig(), 1, "subscription") is True
    assert (
        subscription_context_supported(RollyPayConfig(TEST_MODE=True), 1, "subscription") is False
    )
    assert subscription_context_supported(RollyPayConfig(), 1, "traffic") is False


@pytest.mark.parametrize(
    ("days", "interval"),
    [(30, "month"), (90, "quarter"), (365, "year"), (60, None), (31, None)],
)
def test_fixed_day_subscription_requires_an_exact_rollypay_interval(
    days: int, interval: str | None
) -> None:
    sale_mode = with_period_days("subscription@base", days)
    assert interval_for_checkout(days, sale_mode) == interval
    assert subscription_context_supported(RollyPayConfig(), days, sale_mode) is (
        interval is not None
    )
    assert interval_for_checkout(days, with_period_days("balance_topup", days)) is None


def test_fixed_plan_creation_uses_stable_payer_without_variable_amount() -> None:
    plan = {"id": "fixed-30", "payer_amount_rub": "500.00", "interval": "month"}
    payload = _subscription_create_payload(
        plan, terminal_id="terminal", payment_id=7, user_id=42, amount=500.0
    )
    assert payload == {
        "terminal_id": "terminal",
        "plan_id": "fixed-30",
        "merchant_subscription_ref": "minishop-7",
        "payer_id": "ms_42",
    }


@pytest.mark.parametrize(
    "variant",
    ["all_methods", "sbp", "card", "international", "crypto", "subscription"],
)
def test_webapp_context_variants_allow_missing_traffic(variant: str) -> None:
    ctx = WebAppPaymentContext(
        request=SimpleNamespace(),
        session=SimpleNamespace(),
        user_id=42,
        method="rollypay",
        months=1,
        price=100.0,
        stars_price=None,
        description="One month",
        sale_mode="subscription",
    )

    context = rollypay_service._webapp_context_for_variant(variant)(ctx)

    assert context == {
        "rollypay_variant": variant,
        "source": "webapp",
        "traffic_gb": None,
        "hwid_device_count": None,
    }


def test_webhook_signature_binds_timestamp_and_raw_body(monkeypatch: pytest.MonkeyPatch) -> None:
    service = _service()
    now = 1_800_000_000
    monkeypatch.setattr(time, "time", lambda: now)
    raw = b'{"event":"payment.paid","data":{"payment_id":"pay-1"}}'
    timestamp = str(now)
    signature = hmac.new(
        b"signing-secret",
        timestamp.encode("ascii") + b"." + raw,
        hashlib.sha256,
    ).hexdigest()

    assert service.verify_webhook(raw, timestamp, signature) is True
    assert service.verify_webhook(raw + b" ", timestamp, signature) is False
    assert service.verify_webhook(raw, str(now - 301), signature) is False


@pytest.mark.parametrize(
    ("variant", "currency", "expected_method"),
    [
        ("all_methods", "RUB", None),
        ("sbp", "RUB", "sbp"),
        ("card", "RUB", "card"),
        ("international", "EUR", "intl_card"),
        ("crypto", "RUB", "crypto"),
    ],
)
def test_one_off_variants_use_expected_remote_method(
    variant: str,
    currency: str,
    expected_method: str | None,
) -> None:
    async def scenario() -> None:
        service = _service(TEST_MODE=True)
        api_request = AsyncMock(return_value=(True, {"payment_id": "pay-1"}))
        request = CreatePaymentRequest(
            payment=SimpleNamespace(payment_id=17, tariff_key="basic"),
            user_id=42,
            amount=12.5,
            currency=currency,
            description="One month",
            months=1,
            sale_mode="subscription",
            provider_context={"rollypay_variant": variant},
        )

        with patch.object(service, "api_request", api_request):
            success, _data = await service.create_payment(request, variant=variant)

        assert success is True
        assert api_request.await_args is not None
        payload = api_request.await_args.kwargs["json_body"]
        assert payload["metadata"]["rollypay_variant"] == variant
        if expected_method is None:
            assert "payment_method" not in payload
        else:
            assert payload["payment_method"] == expected_method

    asyncio.run(scenario())


def test_subscription_variant_uses_recurring_payment_flow() -> None:
    async def scenario() -> None:
        service = _service(SUBSCRIPTION_ENABLED=True)
        request = CreatePaymentRequest(
            payment=SimpleNamespace(payment_id=17, tariff_key="basic"),
            user_id=42,
            amount=12.5,
            currency="RUB",
            description="One month",
            months=1,
            sale_mode="subscription",
            provider_context={"rollypay_variant": "subscription"},
        )

        with patch.object(
            service,
            "create_rollypay_subscription",
            AsyncMock(return_value=(True, {"subscription_id": "sub-1"})),
        ) as create_subscription:
            success, data = await service.create_payment(request, variant="subscription")

        assert success is True
        assert data == {"subscription_id": "sub-1"}
        create_subscription.assert_awaited_once_with(request)

    asyncio.run(scenario())


def test_international_payment_uses_documented_method_and_correlation() -> None:
    async def scenario() -> None:
        service = _service(TEST_MODE=True)
        api_request = AsyncMock(return_value=(True, {"payment_id": "pay-1"}))
        payment = SimpleNamespace(payment_id=17, tariff_key="basic")
        request = CreatePaymentRequest(
            payment=payment,
            user_id=42,
            amount=12.5,
            currency="EUR",
            description="Three months",
            months=3,
            sale_mode="subscription",
            provider_context={"rollypay_variant": "international"},
        )

        with patch.object(service, "api_request", api_request):
            success, _data = await service.create_payment(request, variant="international")

        assert success is True
        assert api_request.await_args is not None
        kwargs = api_request.await_args.kwargs
        assert kwargs["json_body"] == {
            "amount": "12.50",
            "payment_currency": "EUR",
            "order_id": "minishop-17",
            "description": "Three months",
            "customer_id": "42",
            "metadata": {
                "payment_db_id": 17,
                "user_id": 42,
                "sale_mode": "subscription",
                "rollypay_variant": "international",
            },
            "test": True,
            "payment_method": "intl_card",
            "terminal_id": "terminal-id",
            "success_redirect_url": "https://t.me/example_bot",
            "redirect_url": "https://t.me/example_bot",
            "fail_redirect_url": "https://t.me/example_bot",
        }

    asyncio.run(scenario())


def test_plan_selection_enforces_interval_cap_and_latest_version() -> None:
    async def scenario() -> None:
        service = _service(SUBSCRIPTION_ENABLED=True)
        api_request = AsyncMock(
            return_value=(
                True,
                {
                    "data": [
                        {
                            "id": "old",
                            "interval": "quarter",
                            "version": 1,
                            "cap_amount_rub": "9000",
                        },
                        {
                            "id": "current",
                            "interval": "quarter",
                            "version": 2,
                            "cap_amount_rub": "9000",
                        },
                        {
                            "id": "month",
                            "interval": "month",
                            "version": 99,
                            "cap_amount_rub": "4000",
                        },
                    ]
                },
            )
        )

        with patch.object(service, "api_request", api_request):
            selected = await service.choose_subscription_plan(months=3, amount=8999)
            cached = await service.choose_subscription_plan(months=3, amount=8999)

        assert selected and selected["id"] == "current"
        assert cached and cached["id"] == "current"
        api_request.assert_awaited_once()

    asyncio.run(scenario())


def test_fixed_day_plan_selection_rejects_calendar_and_wrong_amount_plans() -> None:
    async def scenario() -> None:
        service = _service(SUBSCRIPTION_ENABLED=True)
        api_request = AsyncMock(
            return_value=(
                True,
                {
                    "items": [
                        {"id": "calendar", "interval": "month", "cap_amount_rub": "1000"},
                        {"id": "wrong", "interval": "month", "payer_amount_rub": "600"},
                        {
                            "id": "fixed-old",
                            "interval": "month",
                            "payer_amount_rub": "500.00",
                            "version": 1,
                        },
                        {
                            "id": "fixed-new",
                            "interval": "month",
                            "payer_amount_rub": "500",
                            "version": 2,
                        },
                    ]
                },
            )
        )
        with patch.object(service, "api_request", api_request):
            selected = await service.choose_subscription_plan(
                months=30, amount=500, sale_mode="subscription@base|d30"
            )
            unsupported = await service.choose_subscription_plan(
                months=60, amount=500, sale_mode="subscription@base|d60"
            )

        assert selected and selected["id"] == "fixed-new"
        assert unsupported is None
        api_request.assert_awaited_once()

    asyncio.run(scenario())


class _SessionContext:
    def __init__(self, session: object) -> None:
        self.session = session

    async def __aenter__(self) -> object:
        return self.session

    async def __aexit__(self, *_exc: object) -> None:
        return None


@pytest.mark.parametrize(
    ("remote_status", "local_status"),
    [("refunded", "refunded"), ("chargeback", "reversed")],
)
def test_one_off_reversal_goes_through_the_status_path(
    remote_status: str, local_status: str
) -> None:
    service = _service()
    session = AsyncMock()
    payment = SimpleNamespace(
        payment_id=7,
        provider="rollypay",
        provider_payment_id="pay-7",
        user_id=42,
        amount=100,
        currency="RUB",
    )
    update_status = AsyncMock()
    provider_update = AsyncMock()
    with (
        patch.object(service, "async_session_factory", lambda: _SessionContext(session)),
        patch.object(
            rollypay_service.payment_dal, "get_payment_by_db_id", AsyncMock(return_value=payment)
        ),
        patch.object(rollypay_service.payment_dal, "update_payment_status_by_db_id", update_status),
        patch.object(
            rollypay_service.payment_dal, "update_provider_payment_and_status", provider_update
        ),
    ):
        response = asyncio.run(
            service._handle_one_off_payment(
                {
                    "payment_id": "pay-7",
                    "order_id": "minishop-7",
                    "status": remote_status,
                    "amount": "100.00",
                    "currency": "RUB",
                }
            )
        )

    assert response.status == 200
    update_status.assert_awaited_once_with(session, 7, local_status)
    provider_update.assert_not_awaited()


def test_reconciliation_worker_enables_dynamically(caplog: pytest.LogCaptureFixture) -> None:
    service, states = _service(), [False, True, False]
    service.config.ENABLED = False
    worker = RollyPayReconciliationWorker(cast(Any, SimpleNamespace()), service)
    mod = "bot.services.rollypay_reconciliation_worker"
    lock_cm = MagicMock(__aenter__=AsyncMock(return_value=True), __aexit__=AsyncMock())

    async def _wait(coro: Any, **_kwargs: Any) -> None:
        coro.close()
        if states:
            service.config.ENABLED = states.pop(0)
            raise TimeoutError
        worker.stop()

    with (
        caplog.at_level(logging.INFO, logger=mod),
        patch.object(worker, "tick", AsyncMock()) as tick,
        patch(f"{mod}.redis_lock", return_value=lock_cm) as lock,
        patch(f"{mod}.asyncio.wait_for", side_effect=_wait),
    ):
        asyncio.run(worker.run())
    counts = [sum(w in r.message for r in caplog.records) for w in ("disabled", "enabled")]
    assert (tick.await_count, lock.call_count, *counts) == (1, 1, 2, 1)
