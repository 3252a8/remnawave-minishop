import json
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, patch

from bot.app.web.webapp import billing_payment_cancel


class _SessionFactory:
    def __init__(self, session):
        self.session = session

    def __call__(self):
        return self

    async def __aenter__(self):
        return self.session

    async def __aexit__(self, exc_type, exc, tb):
        return False


def _payment(**overrides):
    values = {
        "payment_id": 17,
        "user_id": 42,
        "provider": "pally",
        "provider_payment_id": "bill-17",
        "yookassa_payment_id": None,
        "status": "pending_pally",
        "promo_code_id": 5,
    }
    values.update(overrides)
    return SimpleNamespace(**values)


def _payload(response):
    return json.loads(response.text)


class WebAppPendingPaymentCancelTests(IsolatedAsyncioTestCase):
    async def test_confirms_provider_cancellation_before_releasing_checkout(self):
        session = AsyncMock()
        payment = _payment()
        canceled = _payment(status="canceled")
        service = SimpleNamespace(
            configured=True,
            cancel_pending_bill=AsyncMock(return_value=(True, {"activity": False})),
        )
        request = SimpleNamespace(
            app={
                "settings": SimpleNamespace(),
                "async_session_factory": _SessionFactory(session),
                "pally_service": service,
            },
            match_info={"payment_id": "17"},
        )

        with (
            patch.object(billing_payment_cancel, "_require_user_id", return_value=42),
            patch.object(
                billing_payment_cancel,
                "_enforce_webapp_rate_limit",
                AsyncMock(return_value=None),
            ),
            patch.object(
                billing_payment_cancel.payment_dal,
                "get_payment_by_db_id",
                AsyncMock(return_value=payment),
            ),
            patch.object(
                billing_payment_cancel,
                "refresh_payment_status_for_request",
                AsyncMock(return_value=payment),
            ),
            patch.object(
                billing_payment_cancel.payment_dal,
                "transition_provider_payment_to_terminal",
                AsyncMock(return_value=(canceled, True)),
            ) as transition,
            patch.object(
                billing_payment_cancel,
                "_invalidate_webapp_user_caches",
                AsyncMock(),
            ) as invalidate,
        ):
            response = await billing_payment_cancel.cancel_payment_route(request)

        self.assertEqual(response.status, 200)
        self.assertEqual(_payload(response), {"ok": True, "payment_id": 17, "status": "canceled"})
        service.cancel_pending_bill.assert_awaited_once_with("bill-17")
        transition.assert_awaited_once_with(
            session,
            17,
            "bill-17",
            "canceled",
            failure_kind="customer_canceled_checkout",
            provider_cancellation_party="customer",
            provider_cancellation_reason="customer_requested_promo_reuse",
            suppress_failure_notification=True,
        )
        session.commit.assert_awaited_once()
        invalidate.assert_awaited_once_with(request.app["settings"], 42)

    async def test_keeps_reservation_when_provider_cannot_cancel_checkout(self):
        session = AsyncMock()
        payment = _payment()
        request = SimpleNamespace(
            app={
                "settings": SimpleNamespace(),
                "async_session_factory": _SessionFactory(session),
                "pally_service": SimpleNamespace(configured=True),
            },
            match_info={"payment_id": "17"},
        )

        with (
            patch.object(billing_payment_cancel, "_require_user_id", return_value=42),
            patch.object(
                billing_payment_cancel,
                "_enforce_webapp_rate_limit",
                AsyncMock(return_value=None),
            ),
            patch.object(
                billing_payment_cancel.payment_dal,
                "get_payment_by_db_id",
                AsyncMock(return_value=payment),
            ),
            patch.object(
                billing_payment_cancel,
                "refresh_payment_status_for_request",
                AsyncMock(return_value=payment),
            ),
            patch.object(
                billing_payment_cancel.payment_dal,
                "transition_provider_payment_to_terminal",
                AsyncMock(),
            ) as transition,
        ):
            response = await billing_payment_cancel.cancel_payment_route(request)

        self.assertEqual(response.status, 409)
        self.assertEqual(_payload(response)["error"], "payment_cancel_unavailable")
        transition.assert_not_awaited()
        session.commit.assert_not_awaited()

    async def test_rejects_payment_owned_by_another_user(self):
        session = AsyncMock()
        payment = _payment(user_id=99)
        request = SimpleNamespace(
            app={
                "settings": SimpleNamespace(),
                "async_session_factory": _SessionFactory(session),
            },
            match_info={"payment_id": "17"},
        )

        with (
            patch.object(billing_payment_cancel, "_require_user_id", return_value=42),
            patch.object(
                billing_payment_cancel,
                "_enforce_webapp_rate_limit",
                AsyncMock(return_value=None),
            ),
            patch.object(
                billing_payment_cancel.payment_dal,
                "get_payment_by_db_id",
                AsyncMock(return_value=payment),
            ),
            patch.object(
                billing_payment_cancel,
                "refresh_payment_status_for_request",
                AsyncMock(),
            ) as refresh,
        ):
            response = await billing_payment_cancel.cancel_payment_route(request)

        self.assertEqual(response.status, 404)
        refresh.assert_not_awaited()

    async def test_does_not_overwrite_success_that_wins_cancellation_race(self):
        session = AsyncMock()
        payment = _payment()
        succeeded = _payment(status="succeeded")
        service = SimpleNamespace(
            configured=True,
            cancel_pending_bill=AsyncMock(return_value=(True, {"activity": False})),
        )
        request = SimpleNamespace(
            app={
                "settings": SimpleNamespace(),
                "async_session_factory": _SessionFactory(session),
                "pally_service": service,
            },
            match_info={"payment_id": "17"},
        )

        with (
            patch.object(billing_payment_cancel, "_require_user_id", return_value=42),
            patch.object(
                billing_payment_cancel,
                "_enforce_webapp_rate_limit",
                AsyncMock(return_value=None),
            ),
            patch.object(
                billing_payment_cancel.payment_dal,
                "get_payment_by_db_id",
                AsyncMock(return_value=payment),
            ),
            patch.object(
                billing_payment_cancel,
                "refresh_payment_status_for_request",
                AsyncMock(return_value=payment),
            ),
            patch.object(
                billing_payment_cancel.payment_dal,
                "transition_provider_payment_to_terminal",
                AsyncMock(return_value=(succeeded, False)),
            ),
        ):
            response = await billing_payment_cancel.cancel_payment_route(request)

        self.assertEqual(response.status, 409)
        self.assertEqual(_payload(response)["error"], "payment_completed")
        session.commit.assert_not_awaited()

    async def test_cancels_regular_pending_payment_without_provider_cancel_api(self):
        session = AsyncMock()
        payment = _payment(
            provider="platega",
            provider_payment_id="tx-17",
            status="pending_platega",
            promo_code_id=None,
            partner_balance_amount_minor=0,
            user_balance_amount_minor=0,
        )
        canceled = _payment(
            provider="platega",
            provider_payment_id="tx-17",
            status="canceled",
            promo_code_id=None,
        )
        request = SimpleNamespace(
            app={
                "settings": SimpleNamespace(),
                "async_session_factory": _SessionFactory(session),
                "platega_service": SimpleNamespace(configured=True),
            },
            match_info={"payment_id": "17"},
        )

        with (
            patch.object(billing_payment_cancel, "_require_user_id", return_value=42),
            patch.object(
                billing_payment_cancel,
                "_enforce_webapp_rate_limit",
                AsyncMock(return_value=None),
            ),
            patch.object(
                billing_payment_cancel.payment_dal,
                "get_payment_by_db_id",
                AsyncMock(return_value=payment),
            ),
            patch.object(
                billing_payment_cancel,
                "refresh_payment_status_for_request",
                AsyncMock(return_value=payment),
            ),
            patch.object(
                billing_payment_cancel.payment_dal,
                "transition_provider_payment_to_terminal",
                AsyncMock(return_value=(canceled, True)),
            ) as transition,
            patch.object(
                billing_payment_cancel,
                "_invalidate_webapp_user_caches",
                AsyncMock(),
            ) as invalidate,
        ):
            response = await billing_payment_cancel.cancel_payment_route(request)

        self.assertEqual(response.status, 200)
        self.assertEqual(_payload(response), {"ok": True, "payment_id": 17, "status": "canceled"})
        transition.assert_awaited_once_with(
            session,
            17,
            "tx-17",
            "canceled",
            failure_kind="customer_canceled_checkout",
            provider_cancellation_party="customer",
            provider_cancellation_reason="customer_requested_cancel",
            suppress_failure_notification=True,
        )
        session.commit.assert_awaited_once()
        invalidate.assert_awaited_once_with(request.app["settings"], 42)

    async def test_cancels_regular_pending_payment_via_provider_when_supported(self):
        session = AsyncMock()
        payment = _payment(promo_code_id=None)
        canceled = _payment(promo_code_id=None, status="canceled")
        service = SimpleNamespace(
            configured=True,
            cancel_pending_bill=AsyncMock(return_value=(True, {"activity": False})),
        )
        request = SimpleNamespace(
            app={
                "settings": SimpleNamespace(),
                "async_session_factory": _SessionFactory(session),
                "pally_service": service,
            },
            match_info={"payment_id": "17"},
        )

        with (
            patch.object(billing_payment_cancel, "_require_user_id", return_value=42),
            patch.object(
                billing_payment_cancel,
                "_enforce_webapp_rate_limit",
                AsyncMock(return_value=None),
            ),
            patch.object(
                billing_payment_cancel.payment_dal,
                "get_payment_by_db_id",
                AsyncMock(return_value=payment),
            ),
            patch.object(
                billing_payment_cancel,
                "refresh_payment_status_for_request",
                AsyncMock(return_value=payment),
            ),
            patch.object(
                billing_payment_cancel.payment_dal,
                "transition_provider_payment_to_terminal",
                AsyncMock(return_value=(canceled, True)),
            ) as transition,
            patch.object(
                billing_payment_cancel,
                "_invalidate_webapp_user_caches",
                AsyncMock(),
            ),
        ):
            response = await billing_payment_cancel.cancel_payment_route(request)

        self.assertEqual(response.status, 200)
        service.cancel_pending_bill.assert_awaited_once_with("bill-17")
        transition.assert_awaited_once_with(
            session,
            17,
            "bill-17",
            "canceled",
            failure_kind="customer_canceled_checkout",
            provider_cancellation_party="customer",
            provider_cancellation_reason="customer_requested_cancel",
            suppress_failure_notification=True,
        )

    async def test_returns_502_when_provider_cancel_fails_for_regular_payment(self):
        session = AsyncMock()
        payment = _payment(promo_code_id=None)
        service = SimpleNamespace(
            configured=True,
            cancel_pending_bill=AsyncMock(return_value=(False, {"message": "bill_not_pending"})),
        )
        request = SimpleNamespace(
            app={
                "settings": SimpleNamespace(),
                "async_session_factory": _SessionFactory(session),
                "pally_service": service,
            },
            match_info={"payment_id": "17"},
        )

        with (
            patch.object(billing_payment_cancel, "_require_user_id", return_value=42),
            patch.object(
                billing_payment_cancel,
                "_enforce_webapp_rate_limit",
                AsyncMock(return_value=None),
            ),
            patch.object(
                billing_payment_cancel.payment_dal,
                "get_payment_by_db_id",
                AsyncMock(return_value=payment),
            ),
            patch.object(
                billing_payment_cancel,
                "refresh_payment_status_for_request",
                AsyncMock(return_value=payment),
            ),
            patch.object(
                billing_payment_cancel.payment_dal,
                "transition_provider_payment_to_terminal",
                AsyncMock(),
            ) as transition,
        ):
            response = await billing_payment_cancel.cancel_payment_route(request)

        self.assertEqual(response.status, 502)
        self.assertEqual(_payload(response)["error"], "payment_cancel_provider_failed")
        transition.assert_not_awaited()
        session.commit.assert_not_awaited()

    async def test_keeps_balance_reservation_when_provider_cannot_cancel(self):
        for field in ("partner_balance_amount_minor", "user_balance_amount_minor"):
            with self.subTest(field=field):
                session = AsyncMock()
                payment = _payment(
                    provider="platega",
                    provider_payment_id="tx-17",
                    status="pending_platega",
                    promo_code_id=None,
                    **{field: 10000},
                )
                request = SimpleNamespace(
                    app={
                        "settings": SimpleNamespace(),
                        "async_session_factory": _SessionFactory(session),
                        "platega_service": SimpleNamespace(configured=True),
                    },
                    match_info={"payment_id": "17"},
                )

                with (
                    patch.object(billing_payment_cancel, "_require_user_id", return_value=42),
                    patch.object(
                        billing_payment_cancel,
                        "_enforce_webapp_rate_limit",
                        AsyncMock(return_value=None),
                    ),
                    patch.object(
                        billing_payment_cancel.payment_dal,
                        "get_payment_by_db_id",
                        AsyncMock(return_value=payment),
                    ),
                    patch.object(
                        billing_payment_cancel,
                        "refresh_payment_status_for_request",
                        AsyncMock(return_value=payment),
                    ),
                    patch.object(
                        billing_payment_cancel.payment_dal,
                        "transition_provider_payment_to_terminal",
                        AsyncMock(),
                    ) as transition,
                ):
                    response = await billing_payment_cancel.cancel_payment_route(request)

                self.assertEqual(response.status, 409)
                self.assertEqual(_payload(response)["error"], "payment_cancel_unavailable")
                transition.assert_not_awaited()
                session.commit.assert_not_awaited()

    async def test_yookassa_only_calls_remote_cancel_for_waiting_for_capture(self):
        session = AsyncMock()
        pending_yk = _payment(
            provider="yookassa",
            provider_payment_id="yk-17",
            yookassa_payment_id="yk-17",
            status="pending",
            promo_code_id=None,
        )
        canceled = _payment(
            provider="yookassa",
            provider_payment_id="yk-17",
            yookassa_payment_id="yk-17",
            status="canceled",
            promo_code_id=None,
        )
        yk_service = SimpleNamespace(
            configured=True,
            cancel_payment=AsyncMock(return_value=True),
        )
        request = SimpleNamespace(
            app={
                "settings": SimpleNamespace(),
                "async_session_factory": _SessionFactory(session),
                "yookassa_service": yk_service,
            },
            match_info={"payment_id": "17"},
        )

        with (
            patch.object(billing_payment_cancel, "_require_user_id", return_value=42),
            patch.object(
                billing_payment_cancel,
                "_enforce_webapp_rate_limit",
                AsyncMock(return_value=None),
            ),
            patch.object(
                billing_payment_cancel.payment_dal,
                "get_payment_by_db_id",
                AsyncMock(return_value=pending_yk),
            ),
            patch.object(
                billing_payment_cancel,
                "refresh_payment_status_for_request",
                AsyncMock(return_value=pending_yk),
            ),
            patch.object(
                billing_payment_cancel.payment_dal,
                "transition_provider_payment_to_terminal",
                AsyncMock(return_value=(canceled, True)),
            ),
            patch.object(
                billing_payment_cancel,
                "_invalidate_webapp_user_caches",
                AsyncMock(),
            ),
        ):
            response = await billing_payment_cancel.cancel_payment_route(request)

        self.assertEqual(response.status, 200)
        yk_service.cancel_payment.assert_not_awaited()

        waiting_capture = _payment(
            provider="yookassa",
            provider_payment_id="yk-18",
            yookassa_payment_id="yk-18",
            status="waiting_for_capture",
            promo_code_id=None,
        )
        with (
            patch.object(billing_payment_cancel, "_require_user_id", return_value=42),
            patch.object(
                billing_payment_cancel,
                "_enforce_webapp_rate_limit",
                AsyncMock(return_value=None),
            ),
            patch.object(
                billing_payment_cancel.payment_dal,
                "get_payment_by_db_id",
                AsyncMock(return_value=waiting_capture),
            ),
            patch.object(
                billing_payment_cancel,
                "refresh_payment_status_for_request",
                AsyncMock(return_value=waiting_capture),
            ),
            patch.object(
                billing_payment_cancel.payment_dal,
                "transition_provider_payment_to_terminal",
                AsyncMock(return_value=(canceled, True)),
            ),
            patch.object(
                billing_payment_cancel,
                "_invalidate_webapp_user_caches",
                AsyncMock(),
            ),
        ):
            response = await billing_payment_cancel.cancel_payment_route(request)

        self.assertEqual(response.status, 200)
        yk_service.cancel_payment.assert_awaited_once_with("yk-18")

    async def test_stripe_cancel_pending_checkout_expires_open_session(self):
        from bot.payment_providers.stripe.service import StripeService

        service = StripeService.__new__(StripeService)
        service.config = SimpleNamespace(ENABLED=True, SECRET_KEY="sk_test_123")
        service.retrieve_checkout_session = AsyncMock(
            return_value=(True, {"id": "cs_test_1", "status": "open"})
        )
        service._post_form = AsyncMock(
            return_value=(True, {"id": "cs_test_1", "status": "expired"})
        )

        with patch(
            "bot.payment_providers.stripe.service.provider_runtime_enabled",
            return_value=True,
        ):
            ok, data = await service.cancel_pending_checkout("cs_test_1")

        self.assertTrue(ok)
        self.assertEqual(data["status"], "expired")
        service._post_form.assert_awaited_once_with(
            "/v1/checkout/sessions/cs_test_1/expire",
            [],
            idempotency_key="checkout-expire:cs_test_1",
            log_prefix="Stripe expire_checkout_session",
        )
