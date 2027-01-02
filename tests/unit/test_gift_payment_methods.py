import asyncio
import json
from collections.abc import Callable, Coroutine
from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, patch

import pytest
from aiohttp import web

from bot.app.web.webapp import billing_checkout_quote, billing_payments
from bot.app.web.webapp.billing_balance_method import gift_payment_method_available
from bot.app.web.webapp.payloads import (
    WebAppPaymentCreatePayload,
    WebAppSubscriptionQuotePayload,
)
from bot.payment_providers import iter_provider_specs
from bot.payment_providers.base import PaymentProviderSpec
from bot.services.checkout_promos import CheckoutPromoResult
from bot.services.promo_effects import PromoEffects
from config.subscription_periods import MAX_DURATION_DAYS

GIFT_PAYMENT_METHODS = (
    ("anore", True),
    ("cryptomus", True),
    ("cryptomus_subscription", False),
    ("cispay", True),
    ("cispay_subscription_card", False),
    ("cispay_subscription_sbp", False),
    ("payhot", True),
    ("freekassa", True),
    ("platega_sbp", True),
    ("platega_card", True),
    ("platega_crypto", True),
    ("platega_international", True),
    ("platega_all_methods", True),
    ("platega_subscription", False),
    ("rollypay", True),
    ("rollypay_sbp", True),
    ("rollypay_card", True),
    ("rollypay_international", True),
    ("rollypay_crypto", True),
    ("rollypay_subscription", False),
    ("rivarapay_sbp", True),
    ("rivarapay_crypto", True),
    ("severpay", True),
    ("wata", True),
    ("wata_crypto", True),
    ("wata_subscription", False),
    ("yookassa", True),
    ("yookassa_sbp", True),
    ("yookassa_bank_card", True),
    ("stars", True),
    ("cryptopay", True),
    ("heleket", True),
    ("paykilla", True),
    ("lava", True),
    ("pally", True),
    ("cloudpayments", True),
    ("overpay", True),
    ("oxapay", True),
    ("stripe", True),
    ("tribute", False),
    ("qa", True),
)
PLATEGA_ONE_OFF_METHODS = (
    "platega",
    "platega_sbp",
    "platega_card",
    "platega_crypto",
    "platega_international",
    "platega_all_methods",
)


class _SessionContext:
    async def __aenter__(self) -> AsyncMock:
        return AsyncMock()

    async def __aexit__(self, *_args: object) -> None:
        return None


def _error_code(response: web.Response) -> str:
    assert response.text is not None
    return str(json.loads(response.text)["error"])


@pytest.mark.parametrize("bonus_days", [7, MAX_DURATION_DAYS])
def test_gift_checkout_validates_adjusted_duration_and_charges_adjusted_price(
    bonus_days: int,
) -> None:
    provider_response = web.json_response({"ok": True})
    create_payment = AsyncMock(return_value=provider_response)
    provider_spec = PaymentProviderSpec(
        id="platega_sbp",
        provider_key="platega",
        label="SBP",
        pending_status="pending_provider",
        enabled=lambda _settings: True,
        requires_configured_service=False,
        create_webapp_payment=create_payment,
    )
    promo_result = CheckoutPromoResult(
        promo_code_id=91,
        code="GIFT50",
        effects=PromoEffects(discount_percent=50, bonus_days=bonus_days),
        base_amount=500.0,
        effective_amount=250.0,
        effective_stars=None,
        discount_percent=50.0,
        discount_amount=250.0,
        effect_summary="discount:50",
        charged_months=3,
        charged_gb=None,
        quoted_at=datetime.now(UTC),
    )
    settings = SimpleNamespace(user_traffic_limit_bytes=None, USER_HWID_DEVICE_LIMIT=0)

    with (
        patch.object(billing_payments, "get_settings", return_value=settings),
        patch.object(billing_payments, "get_i18n", return_value=None),
        patch.object(
            billing_payments,
            "_resolve_checkout_promo",
            AsyncMock(return_value=(promo_result, None)),
        ),
        patch.object(
            billing_payments.subscription_dal, "get_active_subscription_by_user_id", AsyncMock()
        ) as get_active_subscription,
        patch("bot.payment_providers.get_provider_spec", return_value=provider_spec),
    ):
        response = asyncio.run(
            billing_payments._create_subscription_payment(
                request=SimpleNamespace(app={}),
                session=AsyncMock(),
                user_id=42,
                method="platega_sbp",
                months=3,
                price=500.0,
                stars_price=None,
                lang="en",
                currency="RUB",
                sale_mode="subscription@standard|gift",
                promo_code="GIFT50",
            )
        )

    get_active_subscription.assert_not_awaited()
    if bonus_days == MAX_DURATION_DAYS:
        assert response.status == 400
        assert _error_code(response) == "invalid_plan"
        create_payment.assert_not_awaited()
    else:
        assert response is provider_response
        create_payment.assert_awaited_once()
        awaited_call = create_payment.await_args
        assert awaited_call is not None
        context = awaited_call.args[0]
        assert context.price == 250.0
        assert context.duration_days == 90
        assert context.promo_code_id == 91
        assert context.promo_bonus_days == 7


def test_gift_payment_matrix_covers_every_registered_method() -> None:
    assert {method for method, _available in GIFT_PAYMENT_METHODS} == {
        spec.id for spec in iter_provider_specs()
    }


@pytest.mark.parametrize(("method", "available"), GIFT_PAYMENT_METHODS)
def test_gift_payment_availability_is_method_specific(method: str, available: bool) -> None:
    assert gift_payment_method_available(method) is available


def test_a_gift_can_be_paid_from_the_balance() -> None:
    # Not a provider, so the matrix of the registered methods does not have it.
    assert gift_payment_method_available("balance") is True
    assert gift_payment_method_available("unknown") is False


@pytest.mark.parametrize("method", PLATEGA_ONE_OFF_METHODS)
def test_gift_quote_accepts_platega_one_off_methods(method: str) -> None:
    payload = WebAppSubscriptionQuotePayload.model_validate(
        {"method": method, "months": 1, "gift": True}
    )
    settings = SimpleNamespace(GIFTS_ENABLED=True)

    with (
        patch.object(billing_checkout_quote, "_require_user_id", return_value=42),
        patch.object(
            billing_checkout_quote,
            "_parse_model_payload",
            AsyncMock(return_value=payload),
        ),
        patch.object(billing_checkout_quote, "get_settings", return_value=settings),
        patch.object(
            billing_checkout_quote,
            "get_subscription_service",
            return_value=SimpleNamespace(),
        ),
        patch.object(
            billing_checkout_quote,
            "get_session_factory",
            return_value=lambda: _SessionContext(),
        ),
        patch.object(
            billing_checkout_quote.user_dal,
            "get_user_by_id",
            AsyncMock(return_value=None),
        ),
    ):
        response = asyncio.run(billing_checkout_quote.subscription_quote_route(SimpleNamespace()))

    assert response.status == 403
    assert _error_code(response) == "access_denied"


@pytest.mark.parametrize("method", PLATEGA_ONE_OFF_METHODS)
def test_gift_payment_accepts_platega_one_off_methods(method: str) -> None:
    payload = WebAppPaymentCreatePayload.model_validate(
        {"method": method, "months": 1, "gift": True}
    )
    settings = SimpleNamespace(
        GIFTS_ENABLED=True,
        DEFAULT_CURRENCY_SYMBOL="RUB",
        tariffs_config=None,
        traffic_sale_mode=False,
    )

    with (
        patch.object(billing_payments, "_require_user_id", return_value=42),
        patch.object(
            billing_payments,
            "_enforce_webapp_rate_limit",
            AsyncMock(return_value=None),
        ),
        patch.object(
            billing_payments,
            "_parse_model_payload",
            AsyncMock(return_value=payload),
        ),
        patch.object(billing_payments, "get_settings", return_value=settings),
        patch.object(
            billing_payments,
            "get_subscription_service",
            return_value=SimpleNamespace(),
        ),
        patch.object(
            billing_payments,
            "_get_cached_webapp_settings",
            return_value={"subscription_options": {}, "stars_subscription_options": {}},
        ),
    ):
        response = asyncio.run(billing_payments.create_payment_route(SimpleNamespace()))

    assert response.status == 400
    assert _error_code(response) == "invalid_plan"


@pytest.mark.parametrize(
    ("route", "payload_type"),
    (
        (billing_checkout_quote.subscription_quote_route, WebAppSubscriptionQuotePayload),
        (billing_payments.create_payment_route, WebAppPaymentCreatePayload),
    ),
)
def test_gift_routes_reject_provider_managed_subscription_method(
    route: Callable[[Any], Coroutine[Any, Any, web.Response]],
    payload_type: type[WebAppPaymentCreatePayload],
) -> None:
    payload = payload_type.model_validate(
        {"method": "platega_subscription", "months": 1, "gift": True}
    )
    settings = SimpleNamespace(
        GIFTS_ENABLED=True,
        DEFAULT_CURRENCY_SYMBOL="RUB",
        tariffs_config=None,
        traffic_sale_mode=False,
    )
    module = (
        billing_checkout_quote
        if route is billing_checkout_quote.subscription_quote_route
        else billing_payments
    )

    patches = [
        patch.object(module, "_require_user_id", return_value=42),
        patch.object(module, "_parse_model_payload", AsyncMock(return_value=payload)),
        patch.object(module, "get_settings", return_value=settings),
    ]
    if module is billing_payments:
        patches.extend(
            (
                patch.object(
                    module,
                    "_enforce_webapp_rate_limit",
                    AsyncMock(return_value=None),
                ),
                patch.object(
                    module,
                    "get_subscription_service",
                    return_value=SimpleNamespace(),
                ),
                patch.object(
                    module,
                    "_get_cached_webapp_settings",
                    return_value={
                        "subscription_options": {},
                        "stars_subscription_options": {},
                    },
                ),
            )
        )
    for current in patches:
        current.start()
    try:
        response: web.Response = asyncio.run(route(SimpleNamespace()))
    finally:
        for current in reversed(patches):
            current.stop()

    assert response.status == 400
    assert _error_code(response) == "gift_purchase_unavailable"
