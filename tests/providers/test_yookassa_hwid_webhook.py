from datetime import UTC, datetime
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import ANY, AsyncMock, patch

from bot.payment_providers import yookassa
from bot.payment_providers.shared import build_entitlement_context_snapshot
from bot.payment_providers.yookassa import payments as yookassa_payments
from bot.payment_providers.yookassa import success as yookassa_success


class _I18n:
    def gettext(self, _lang, key, **kwargs):
        if key == "payment_successful_hwid_devices_full":
            return f"HWID +{kwargs['count']}"
        if key == "config_link_not_available":
            return "n/a"
        return key


class YooKassaHwidWebhookTests(IsolatedAsyncioTestCase):
    def setUp(self):
        gift_patcher = patch("db.dal.gift_dal.activating_for_user", AsyncMock(return_value=None))
        gift_patcher.start()
        self.addCleanup(gift_patcher.stop)
        patcher = patch.object(
            yookassa_success.user_dal,
            "lock_user_by_id",
            AsyncMock(return_value=None),
        )
        patcher.start()
        self.addCleanup(patcher.stop)
        subscription_patcher = patch.object(
            yookassa_success.subscription_dal,
            "get_active_subscription_by_user_id_for_update",
            AsyncMock(
                return_value=SimpleNamespace(
                    subscription_id=11,
                    user_id=42,
                    tariff_key="standard",
                    provider="yookassa",
                    auto_renew_enabled=False,
                )
            ),
        )
        subscription_patcher.start()
        self.addCleanup(subscription_patcher.stop)

    async def test_stale_addon_order_is_rejected_before_entitlement_mutation(self):
        snapshot = build_entitlement_context_snapshot(
            sale_mode="topup@standard",
            active_subscription=SimpleNamespace(
                subscription_id=11,
                tariff_key="standard",
            ),
        )
        payment = SimpleNamespace(
            payment_id=5,
            status="pending_yookassa",
            tariff_key="standard",
            user_id=42,
            provider="yookassa",
            sale_mode="topup@standard",
            subscription_duration_months=None,
            purchased_gb=10.0,
            purchased_hwid_devices=None,
            amount=120.0,
            currency="RUB",
            entitlement_context_snapshot=snapshot,
            promo_code_id=None,
        )
        payment_info = {
            "id": "yk-stale-addon",
            "status": "succeeded",
            "paid": True,
            "amount": {"value": "120.00", "currency": "RUB"},
            "metadata": {
                "user_id": "42",
                "subscription_months": "0",
                "traffic_gb": "10",
                "payment_db_id": "5",
                "sale_mode": "topup@standard",
            },
        }
        subscription_service = SimpleNamespace(activate_subscription=AsyncMock())
        update_status = AsyncMock(return_value=payment)

        with (
            patch.object(
                yookassa.payment_dal,
                "get_payment_by_db_id",
                AsyncMock(return_value=payment),
            ),
            patch.object(
                yookassa.payment_dal,
                "claim_payment_finalization",
                AsyncMock(return_value=payment),
            ),
            patch.object(
                yookassa.payment_dal,
                "update_payment_status_by_db_id",
                update_status,
            ),
            patch.object(
                yookassa.user_dal,
                "get_user_by_id",
                AsyncMock(return_value=SimpleNamespace(user_id=42)),
            ),
            patch.object(
                yookassa_success.subscription_dal,
                "get_active_subscription_by_user_id_for_update",
                AsyncMock(
                    return_value=SimpleNamespace(
                        subscription_id=12,
                        tariff_key="standard",
                        provider="yookassa",
                        auto_renew_enabled=False,
                    )
                ),
            ),
        ):
            result = await yookassa.process_successful_payment(
                AsyncMock(),
                AsyncMock(),
                payment_info,
                _I18n(),
                SimpleNamespace(traffic_sale_mode=False),
                AsyncMock(),
                subscription_service,
                AsyncMock(),
            )

        assert result is None
        subscription_service.activate_subscription.assert_not_awaited()
        update_status.assert_awaited_once_with(
            ANY,
            5,
            "succeeded_pending_review",
            "yk-stale-addon",
            failure_kind="active_subscription_changed",
        )

    async def test_paid_subscription_with_stale_checkout_requires_review_without_activation(self):
        import json

        payment = SimpleNamespace(
            payment_id=1270,
            status="pending_yookassa",
            user_id=42,
            provider="yookassa",
            sale_mode="subscription@standard",
            tariff_key="standard",
            subscription_duration_months=3,
            purchased_hwid_devices=None,
            amount=120.0,
            currency="RUB",
            promo_code_id=None,
            checkout_bundle_snapshot=json.dumps(
                {
                    "version": 2,
                    "items": [],
                    "active_context": {
                        "subscription_id": 252,
                        "end_at": "2026-09-29T08:10:39.257000+00:00",
                    },
                }
            ),
        )
        provider_payload = {
            "id": "yk-paid-stale-quote",
            "status": "succeeded",
            "paid": True,
            "amount": {"value": "120.00", "currency": "RUB"},
            "metadata": {
                "user_id": "42",
                "subscription_months": "3",
                "payment_db_id": "1270",
                "sale_mode": "subscription@standard",
            },
        }
        subscription_service = SimpleNamespace(activate_subscription=AsyncMock())
        update_status = AsyncMock(return_value=payment)
        with (
            patch.object(
                yookassa.payment_dal, "get_payment_by_db_id", AsyncMock(return_value=payment)
            ),
            patch.object(
                yookassa.payment_dal, "claim_payment_finalization", AsyncMock(return_value=payment)
            ),
            patch.object(yookassa.payment_dal, "update_payment_status_by_db_id", update_status),
            patch.object(
                yookassa.user_dal,
                "get_user_by_id",
                AsyncMock(return_value=SimpleNamespace(user_id=42)),
            ),
            patch.object(
                yookassa_success.subscription_dal,
                "get_active_subscription_by_user_id_for_update",
                AsyncMock(
                    return_value=SimpleNamespace(
                        subscription_id=252,
                        end_date=datetime(2026, 12, 28, 8, 10, 39, 257000, tzinfo=UTC),
                        tariff_key="standard",
                        provider="yookassa",
                        auto_renew_enabled=False,
                    )
                ),
            ),
        ):
            result = await yookassa.process_successful_payment(
                AsyncMock(),
                AsyncMock(),
                provider_payload,
                _I18n(),
                SimpleNamespace(traffic_sale_mode=False),
                AsyncMock(),
                subscription_service,
                AsyncMock(),
            )
        assert result is None
        subscription_service.activate_subscription.assert_not_awaited()
        update_status.assert_awaited_once_with(
            ANY,
            1270,
            "succeeded_pending_review",
            "yk-paid-stale-quote",
            failure_kind="active_subscription_end_changed",
        )

    async def test_active_tribute_recurrence_blocks_yookassa_subscription_race(self):
        payment = SimpleNamespace(
            payment_id=5,
            status="pending_yookassa",
            tariff_key="standard",
            user_id=42,
            provider="yookassa",
            sale_mode="subscription@standard",
            subscription_duration_months=1,
            purchased_gb=None,
            purchased_hwid_devices=None,
            amount=120.0,
            currency="RUB",
            entitlement_context_snapshot=None,
            promo_code_id=None,
        )
        payment_info = {
            "id": "yk-tribute-race",
            "status": "succeeded",
            "paid": True,
            "amount": {"value": "120.00", "currency": "RUB"},
            "metadata": {
                "user_id": "42",
                "subscription_months": "1",
                "payment_db_id": "5",
                "sale_mode": "subscription@standard",
            },
        }
        subscription_service = SimpleNamespace(activate_subscription=AsyncMock())
        update_status = AsyncMock(return_value=payment)

        with (
            patch.object(
                yookassa.payment_dal,
                "get_payment_by_db_id",
                AsyncMock(return_value=payment),
            ),
            patch.object(
                yookassa.payment_dal,
                "claim_payment_finalization",
                AsyncMock(return_value=payment),
            ),
            patch.object(
                yookassa.payment_dal,
                "update_payment_status_by_db_id",
                update_status,
            ),
            patch.object(
                yookassa.user_dal,
                "get_user_by_id",
                AsyncMock(return_value=SimpleNamespace(user_id=42)),
            ),
            patch.object(
                yookassa_success.subscription_dal,
                "get_active_subscription_by_user_id_for_update",
                AsyncMock(
                    return_value=SimpleNamespace(
                        subscription_id=12,
                        tariff_key="standard",
                        provider="tribute",
                        auto_renew_enabled=True,
                    )
                ),
            ),
        ):
            result = await yookassa.process_successful_payment(
                AsyncMock(),
                AsyncMock(),
                payment_info,
                _I18n(),
                SimpleNamespace(traffic_sale_mode=False),
                AsyncMock(),
                subscription_service,
                AsyncMock(),
            )

        assert result is None
        subscription_service.activate_subscription.assert_not_awaited()
        update_status.assert_awaited_once_with(
            ANY,
            5,
            "activation_failed",
            "yk-tribute-race",
            failure_kind="tribute_recurrence_active",
        )

    async def test_tribute_tariff_upgrade_does_not_ride_the_subscription_exemption(self):
        """The exemption is for a Tribute recurrence renewing itself, nothing else.

        A tariff upgrade replaces the plan the recurrence was priced for, and
        Tribute cannot reprice an existing recurrence, so the upgrade is
        blocked like any other provider's payment.
        """

        payment = SimpleNamespace(
            payment_id=5,
            status="pending_yookassa",
            tariff_key="premium",
            user_id=42,
            provider="tribute",
            sale_mode="tariff_upgrade@premium",
            subscription_duration_months=1,
            purchased_gb=None,
            purchased_hwid_devices=None,
            amount=120.0,
            currency="RUB",
            entitlement_context_snapshot=None,
            promo_code_id=None,
        )
        payment_info = {
            "id": "yk-tribute-upgrade",
            "status": "succeeded",
            "paid": True,
            "amount": {"value": "120.00", "currency": "RUB"},
            "metadata": {
                "user_id": "42",
                "subscription_months": "1",
                "payment_db_id": "5",
                "sale_mode": "tariff_upgrade@premium",
            },
        }
        subscription_service = SimpleNamespace(activate_subscription=AsyncMock())
        update_status = AsyncMock(return_value=payment)

        with (
            patch.object(
                yookassa.payment_dal,
                "get_payment_by_db_id",
                AsyncMock(return_value=payment),
            ),
            patch.object(
                yookassa.payment_dal,
                "claim_payment_finalization",
                AsyncMock(return_value=payment),
            ),
            patch.object(
                yookassa.payment_dal,
                "update_payment_status_by_db_id",
                update_status,
            ),
            patch.object(
                yookassa.user_dal,
                "get_user_by_id",
                AsyncMock(return_value=SimpleNamespace(user_id=42)),
            ),
            patch.object(
                yookassa_success.subscription_dal,
                "get_active_subscription_by_user_id_for_update",
                AsyncMock(
                    return_value=SimpleNamespace(
                        subscription_id=12,
                        tariff_key="standard",
                        provider="tribute",
                        auto_renew_enabled=True,
                    )
                ),
            ),
        ):
            result = await yookassa.process_successful_payment(
                AsyncMock(),
                AsyncMock(),
                payment_info,
                _I18n(),
                SimpleNamespace(traffic_sale_mode=False),
                AsyncMock(),
                subscription_service,
                AsyncMock(),
            )

        assert result is None
        subscription_service.activate_subscription.assert_not_awaited()
        update_status.assert_awaited_once_with(
            ANY,
            5,
            "activation_failed",
            "yk-tribute-upgrade",
            failure_kind="tribute_recurrence_active",
        )

    async def test_telegram_subscription_hwid_quote_is_stored_in_yookassa_metadata(self):
        valid_from = datetime(2099, 2, 1, tzinfo=UTC)
        valid_until = datetime(2099, 3, 1, tzinfo=UTC)
        session = AsyncMock()
        callback = SimpleNamespace(
            from_user=SimpleNamespace(id=42),
            message=SimpleNamespace(edit_text=AsyncMock()),
        )
        service = SimpleNamespace(
            config=SimpleNamespace(DEFAULT_RECEIPT_EMAIL="receipt@example.test"),
            create_payment=AsyncMock(
                return_value={
                    "id": "yk-pay-1",
                    "status": "pending",
                    "confirmation_url": "https://pay.example.test/1",
                }
            ),
        )
        hwid_quote = {
            "device_count": 2,
            "valid_from": valid_from,
            "valid_until": valid_until,
            "pricing_period_months": 1,
            "proration_ratio": 1.0,
            "full_price": 50.0,
        }
        payment = SimpleNamespace(payment_id=123)

        with (
            patch.object(
                yookassa.payment_dal,
                "create_payment_record",
                AsyncMock(return_value=payment),
            ) as create_record,
            patch.object(
                yookassa.payment_dal,
                "update_payment_status_by_db_id",
                AsyncMock(),
            ),
        ):
            result = await yookassa._initiate_yk_payment(
                callback,
                settings=SimpleNamespace(),
                session=session,
                yookassa_service=service,
                i18n=_I18n(),
                current_lang="en",
                get_text=lambda key, **kwargs: key,
                user_id=42,
                months=1,
                price_rub=150,
                currency_code_for_yk="RUB",
                save_payment_method=False,
                back_callback="tariff:period:standard:1",
                sale_mode="subscription@standard|hwid_renewal",
                hwid_quote=hwid_quote,
            )

        assert result is True
        record_payload = create_record.await_args.args[1]
        assert record_payload["sale_mode"] == "subscription@standard|hwid_renewal"
        assert record_payload["tariff_key"] == "standard"
        assert record_payload["purchased_hwid_devices"] == 2
        assert record_payload["hwid_valid_from"] == valid_from
        assert record_payload["hwid_valid_until"] == valid_until
        metadata = service.create_payment.await_args.kwargs["metadata"]
        assert metadata["sale_mode"] == "subscription@standard|hwid_renewal"
        assert metadata["hwid_devices"] == "2"
        assert metadata["hwid_valid_from"] == valid_from.isoformat()
        assert metadata["hwid_valid_until"] == valid_until.isoformat()
        assert metadata["hwid_pricing_period_months"] == "1"
        assert metadata["hwid_proration_ratio"] == "1.0"
        assert metadata["hwid_full_price"] == "50.0"
        assert service.create_payment.await_args.kwargs["amount"] == 150

    async def test_webapp_subscription_hwid_quote_is_stored_in_yookassa_metadata(self):
        valid_from = datetime(2099, 2, 1, tzinfo=UTC)
        valid_until = datetime(2099, 3, 1, tzinfo=UTC)
        payment = SimpleNamespace(payment_id=123)
        session = AsyncMock()
        service = SimpleNamespace(
            configured=True,
            config=SimpleNamespace(DEFAULT_RECEIPT_EMAIL="receipt@example.test"),
            create_payment=AsyncMock(
                return_value={
                    "id": "yk-webapp-1",
                    "status": "pending",
                    "confirmation_url": "https://pay.example.test/webapp",
                }
            ),
        )
        ctx = yookassa.WebAppPaymentContext(
            request=SimpleNamespace(app={"yookassa_service": service}),
            session=session,
            user_id=42,
            method="yookassa",
            months=1,
            price=150,
            stars_price=None,
            description="Subscription",
            sale_mode="subscription@standard",
            hwid_device_count=1,
            hwid_valid_from=valid_from,
            hwid_valid_until=valid_until,
            hwid_pricing_period_months=1,
            hwid_proration_ratio=1.0,
            hwid_full_price=50.0,
        )

        with (
            patch.object(
                yookassa_payments,
                "create_webapp_payment_record",
                AsyncMock(return_value=payment),
            ),
            patch.object(
                yookassa.payment_dal,
                "update_payment_status_by_db_id",
                AsyncMock(),
            ),
        ):
            response = await yookassa.create_webapp_payment(ctx)

        assert response.status == 200
        metadata = service.create_payment.await_args.kwargs["metadata"]
        assert metadata["subscription_months"] == "1"
        assert metadata["sale_mode"] == "subscription@standard"
        assert metadata["hwid_devices"] == "1"
        assert metadata["hwid_valid_from"] == valid_from.isoformat()
        assert metadata["hwid_valid_until"] == valid_until.isoformat()
        assert metadata["hwid_pricing_period_months"] == "1"
        assert metadata["hwid_proration_ratio"] == "1.0"
        assert metadata["hwid_full_price"] == "50.0"

    async def test_webapp_hwid_metadata_activates_device_count_without_end_date(self):
        payment = SimpleNamespace(
            payment_id=5,
            status="pending_yookassa",
            tariff_key="standard",
            user_id=42,
            amount=120.0,
            currency="RUB",
        )
        updated_payment = SimpleNamespace(payment_id=5, status="succeeded", tariff_key="standard")
        db_user = SimpleNamespace(
            user_id=42,
            username="alice",
            language_code="en",
            referred_by_id=None,
        )
        subscription_service = SimpleNamespace(
            activate_subscription=AsyncMock(
                return_value={
                    "subscription_id": 11,
                    "purchased_hwid_devices": 2,
                }
            )
        )
        settings = SimpleNamespace(
            traffic_sale_mode=False,
            yookassa_autopayments_active=False,
            DEFAULT_LANGUAGE="en",
            DEFAULT_CURRENCY_SYMBOL="RUB",
            LKNPD_RECEIPT_NAME_TRAFFIC="{gb} GB",
            LKNPD_RECEIPT_NAME_SUBSCRIPTION="{months} months",
        )
        payment_info = {
            "id": "yk-hwid-1",
            "status": "succeeded",
            "paid": True,
            "amount": {"value": "120.00", "currency": "RUB"},
            "metadata": {
                "user_id": "42",
                "subscription_months": "0",
                "payment_db_id": "5",
                "sale_mode": "hwid_devices@standard",
                "hwid_devices": "2",
                "source": "webapp",
            },
            "description": "Extra HWID devices +2",
        }

        with (
            patch.object(
                yookassa.payment_dal,
                "get_payment_by_db_id",
                AsyncMock(return_value=payment),
            ),
            patch.object(
                yookassa.payment_dal,
                "claim_payment_finalization",
                AsyncMock(return_value=payment),
            ),
            patch.object(
                yookassa.payment_dal,
                "update_payment_status_by_db_id",
                AsyncMock(return_value=updated_payment),
            ) as update_status,
            patch.object(yookassa.user_dal, "get_user_by_id", AsyncMock(return_value=db_user)),
            patch.object(
                yookassa_success,
                "prepare_config_links",
                AsyncMock(return_value=("link", "https://example.test/sub")),
            ),
            patch.object(
                yookassa_success,
                "ensure_user_install_guide_links",
                AsyncMock(return_value=SimpleNamespace(public_share_url=None)),
            ),
            patch.object(
                yookassa_success, "send_success_message_to_user", AsyncMock()
            ) as send_success,
        ):
            event_payload = await yookassa.process_successful_payment(
                AsyncMock(),
                AsyncMock(),
                payment_info,
                _I18n(),
                settings,
                AsyncMock(),
                subscription_service,
                AsyncMock(),
            )

        activation_args = subscription_service.activate_subscription.await_args.args
        activation_kwargs = subscription_service.activate_subscription.await_args.kwargs
        assert activation_args[2] == 2
        assert activation_kwargs["sale_mode"] == "hwid_devices@standard"
        assert activation_kwargs["traffic_gb"] is None
        update_status.assert_awaited_once()
        send_success.assert_not_awaited()
        assert yookassa.DEFERRED_SUCCESS_MESSAGE_KEY in event_payload
        assert event_payload["user_id"] == 42
        assert event_payload["payment_db_id"] == 5
        assert event_payload["notification_provider"] == "yookassa"
        assert event_payload["sale_mode"] == "hwid_devices@standard"
        assert event_payload["tariff_key"] == "standard"

    async def test_webhook_uses_stored_hwid_order_not_metadata_units(self):
        payment = SimpleNamespace(
            payment_id=5,
            status="pending_yookassa",
            tariff_key="standard",
            user_id=42,
            sale_mode="hwid_devices@standard",
            subscription_duration_months=None,
            purchased_hwid_devices=1,
            amount=120.0,
            currency="RUB",
            promo_code_id=None,
        )
        updated_payment = SimpleNamespace(payment_id=5, status="succeeded", tariff_key="standard")
        db_user = SimpleNamespace(
            user_id=42,
            username="alice",
            language_code="en",
            referred_by_id=None,
        )
        subscription_service = SimpleNamespace(
            activate_subscription=AsyncMock(
                return_value={"subscription_id": 11, "purchased_hwid_devices": 1}
            )
        )
        settings = SimpleNamespace(
            traffic_sale_mode=False,
            yookassa_autopayments_active=False,
            DEFAULT_LANGUAGE="en",
            DEFAULT_CURRENCY_SYMBOL="RUB",
            LKNPD_RECEIPT_NAME_TRAFFIC="{gb} GB",
            LKNPD_RECEIPT_NAME_SUBSCRIPTION="{months} months",
        )
        payment_info = {
            "id": "yk-hwid-stored-order-1",
            "status": "succeeded",
            "paid": True,
            "amount": {"value": "120.00", "currency": "RUB"},
            "metadata": {
                "user_id": "42",
                "subscription_months": "99",
                "payment_db_id": "5",
                "sale_mode": "subscription@standard",
                "source": "webapp",
            },
        }

        with (
            patch.object(
                yookassa.payment_dal,
                "get_payment_by_db_id",
                AsyncMock(return_value=payment),
            ),
            patch.object(
                yookassa.payment_dal,
                "claim_payment_finalization",
                AsyncMock(return_value=payment),
            ),
            patch.object(
                yookassa.payment_dal,
                "update_payment_status_by_db_id",
                AsyncMock(return_value=updated_payment),
            ),
            patch.object(yookassa.user_dal, "get_user_by_id", AsyncMock(return_value=db_user)),
            patch.object(
                yookassa_success,
                "prepare_config_links",
                AsyncMock(return_value=("link", "https://example.test/sub")),
            ),
            patch.object(
                yookassa_success,
                "ensure_user_install_guide_links",
                AsyncMock(return_value=SimpleNamespace(public_share_url=None)),
            ),
            patch.object(yookassa_success, "send_success_message_to_user", AsyncMock()),
        ):
            event_payload = await yookassa.process_successful_payment(
                AsyncMock(),
                AsyncMock(),
                payment_info,
                _I18n(),
                settings,
                AsyncMock(),
                subscription_service,
                AsyncMock(),
            )

        activation_args = subscription_service.activate_subscription.await_args.args
        activation_kwargs = subscription_service.activate_subscription.await_args.kwargs
        assert activation_args[2] == 1
        assert activation_kwargs["sale_mode"] == "hwid_devices@standard"
        assert activation_kwargs["traffic_gb"] is None
        assert event_payload["sale_mode"] == "hwid_devices@standard"
        assert event_payload["purchased_hwid_devices"] == 1

    async def test_subscription_hwid_webhook_uses_payment_record_metadata_fallback(self):
        valid_from = datetime(2099, 2, 1, tzinfo=UTC)
        valid_until = datetime(2099, 3, 1, tzinfo=UTC)
        payment = SimpleNamespace(
            payment_id=5,
            status="pending_yookassa",
            tariff_key="standard",
            user_id=42,
            purchased_hwid_devices=1,
            hwid_valid_from=valid_from,
            hwid_valid_until=valid_until,
            hwid_pricing_period_months=1,
            hwid_proration_ratio=1.0,
            hwid_full_price=50.0,
            amount=150.0,
            currency="RUB",
        )
        updated_payment = SimpleNamespace(payment_id=5, status="succeeded", tariff_key="standard")
        db_user = SimpleNamespace(
            user_id=42,
            username="alice",
            language_code="en",
            referred_by_id=None,
        )
        subscription_service = SimpleNamespace(
            activate_subscription=AsyncMock(
                return_value={
                    "subscription_id": 11,
                    "end_date": valid_until,
                    "tariff_key": "standard",
                    "was_extension": True,
                    "hwid_devices_renewed_count": 1,
                    "hwid_devices_valid_until": valid_until,
                }
            )
        )
        referral_service = SimpleNamespace(
            apply_referral_bonuses_for_payment=AsyncMock(return_value={})
        )
        settings = SimpleNamespace(
            traffic_sale_mode=False,
            yookassa_autopayments_active=False,
            DEFAULT_LANGUAGE="en",
            DEFAULT_CURRENCY_SYMBOL="RUB",
            LKNPD_RECEIPT_NAME_TRAFFIC="{gb} GB",
            LKNPD_RECEIPT_NAME_SUBSCRIPTION="{months} months",
            SUBSCRIPTION_MINI_APP_URL="",
        )
        payment_info = {
            "id": "yk-sub-hwid-legacy",
            "status": "succeeded",
            "paid": True,
            "amount": {"value": "150.00", "currency": "RUB"},
            "metadata": {
                "user_id": "42",
                "subscription_months": "1",
                "payment_db_id": "5",
                "sale_mode": "subscription@standard",
                "hwid_devices": "1",
                "source": "webapp",
            },
            "description": "Subscription",
        }

        with (
            patch.object(
                yookassa.payment_dal,
                "get_payment_by_db_id",
                AsyncMock(return_value=payment),
            ),
            patch.object(
                yookassa.payment_dal,
                "claim_payment_finalization",
                AsyncMock(return_value=payment),
            ),
            patch.object(
                yookassa.payment_dal,
                "update_payment_status_by_db_id",
                AsyncMock(return_value=updated_payment),
            ),
            patch.object(yookassa.user_dal, "get_user_by_id", AsyncMock(return_value=db_user)),
            patch.object(
                yookassa_success,
                "prepare_config_links",
                AsyncMock(return_value=("link", "https://example.test/sub")),
            ),
            patch.object(
                yookassa_success,
                "ensure_user_install_guide_links",
                AsyncMock(return_value=SimpleNamespace(public_share_url=None)),
            ),
            patch.object(
                yookassa_success, "send_success_message_to_user", AsyncMock()
            ) as send_success,
        ):
            event_payload = await yookassa.process_successful_payment(
                AsyncMock(),
                AsyncMock(),
                payment_info,
                _I18n(),
                settings,
                AsyncMock(),
                subscription_service,
                referral_service,
            )

        activation_args = subscription_service.activate_subscription.await_args.args
        activation_kwargs = subscription_service.activate_subscription.await_args.kwargs
        assert activation_args[2] == 1
        assert activation_kwargs["sale_mode"] == "subscription@standard"
        assert activation_kwargs["tariff_key"] == "standard"
        send_success.assert_not_awaited()
        assert yookassa.DEFERRED_SUCCESS_MESSAGE_KEY in event_payload
        assert event_payload["user_id"] == 42
        assert event_payload["payment_db_id"] == 5
        assert event_payload["notification_provider"] == "yookassa"
        assert event_payload["sale_mode"] == "subscription@standard"
        assert event_payload["tariff_key"] == "standard"

    async def test_subscription_uses_payment_tariff_for_activation_and_referral(self):
        end_date = datetime(2099, 2, 1, tzinfo=UTC)
        payment = SimpleNamespace(
            payment_id=5,
            status="pending_yookassa",
            tariff_key="premium",
            user_id=42,
            amount=120.0,
            currency="RUB",
        )
        updated_payment = SimpleNamespace(payment_id=5, status="succeeded", tariff_key="premium")
        db_user = SimpleNamespace(
            user_id=42,
            username="alice",
            language_code="en",
            referred_by_id=None,
        )
        subscription_service = SimpleNamespace(
            activate_subscription=AsyncMock(
                return_value={
                    "subscription_id": 11,
                    "end_date": end_date,
                    "tariff_key": "premium",
                    "was_extension": True,
                }
            )
        )
        referral_service = SimpleNamespace(
            apply_referral_bonuses_for_payment=AsyncMock(
                return_value={
                    "referee_bonus_applied_days": 3,
                    "referee_new_end_date": end_date,
                    "event_payload": {
                        "referee_user_id": 42,
                        "inviter_bonus_applied": True,
                        "inviter_user_id": 1,
                        "reason": "payment",
                    },
                }
            )
        )
        settings = SimpleNamespace(
            traffic_sale_mode=False,
            yookassa_autopayments_active=False,
            DEFAULT_LANGUAGE="en",
            DEFAULT_CURRENCY_SYMBOL="RUB",
            LKNPD_RECEIPT_NAME_TRAFFIC="{gb} GB",
            LKNPD_RECEIPT_NAME_SUBSCRIPTION="{months} months",
            SUBSCRIPTION_MINI_APP_URL="",
        )
        payment_info = {
            "id": "yk-sub-1",
            "status": "succeeded",
            "paid": True,
            "amount": {"value": "120.00", "currency": "RUB"},
            "metadata": {
                "user_id": "42",
                "subscription_months": "1",
                "payment_db_id": "5",
                "sale_mode": "subscription",
            },
            "description": "Subscription",
        }

        with (
            patch.object(
                yookassa.payment_dal,
                "get_payment_by_db_id",
                AsyncMock(side_effect=[payment, payment]),
            ),
            patch.object(
                yookassa.payment_dal,
                "claim_payment_finalization",
                AsyncMock(return_value=payment),
            ),
            patch.object(
                yookassa.payment_dal,
                "update_payment_status_by_db_id",
                AsyncMock(return_value=updated_payment),
            ),
            patch.object(yookassa.user_dal, "get_user_by_id", AsyncMock(return_value=db_user)),
            patch.object(
                yookassa_success,
                "prepare_config_links",
                AsyncMock(return_value=("link", "https://example.test/sub")),
            ),
            patch.object(
                yookassa_success,
                "ensure_user_install_guide_links",
                AsyncMock(return_value=SimpleNamespace(public_share_url=None)),
            ),
            patch.object(
                yookassa_success, "send_success_message_to_user", AsyncMock()
            ) as send_success,
        ):
            event_payload = await yookassa.process_successful_payment(
                AsyncMock(),
                AsyncMock(),
                payment_info,
                _I18n(),
                settings,
                AsyncMock(),
                subscription_service,
                referral_service,
            )

        activation_kwargs = subscription_service.activate_subscription.await_args.kwargs
        assert activation_kwargs["tariff_key"] == "premium"
        referral_kwargs = referral_service.apply_referral_bonuses_for_payment.await_args.kwargs
        assert referral_kwargs["tariff_key"] == "premium"
        assert event_payload["tariff_key"] == "premium"
        deferred = event_payload[yookassa.DEFERRED_EVENTS_KEY]
        assert [item["event"] for item in deferred] == [
            "subscription.extended",
            "referral.bonus_granted",
        ]
        send_success.assert_not_awaited()

        with (
            patch.object(yookassa.events, "emit", AsyncMock()) as emit_event,
            patch.object(yookassa_success, "send_success_message_to_user", send_success),
        ):
            await yookassa.emit_yookassa_success_events(event_payload)

        emitted_events = [await_args.args[0] for await_args in emit_event.await_args_list]
        assert emitted_events == [
            yookassa.events.PAYMENT_SUCCEEDED,
            yookassa.events.SUBSCRIPTION_EXTENDED,
            yookassa.events.REFERRAL_BONUS_GRANTED,
        ]
        send_success.assert_awaited_once()
        assert yookassa.DEFERRED_EVENTS_KEY not in event_payload
        assert yookassa.DEFERRED_SUCCESS_MESSAGE_KEY not in event_payload

    async def test_auto_renew_without_verifiable_hwid_quote_is_rejected(self):
        valid_from = datetime(2099, 2, 1, tzinfo=UTC)
        valid_until = datetime(2099, 3, 1, tzinfo=UTC)
        payment = SimpleNamespace(
            payment_id=5,
            status="pending_yookassa",
            tariff_key="standard",
            user_id=42,
            amount=449.0,
            currency="RUB",
        )
        updated_payment = SimpleNamespace(payment_id=5, status="succeeded", tariff_key="standard")
        db_user = SimpleNamespace(
            user_id=42,
            username="alice",
            language_code="en",
            referred_by_id=None,
        )
        subscription_service = SimpleNamespace(
            quote_subscription_renewal=AsyncMock(return_value=None),
            activate_subscription=AsyncMock(
                return_value={
                    "subscription_id": 11,
                    "end_date": valid_until,
                    "hwid_devices_renewed_count": 2,
                    "hwid_devices_valid_until": valid_until,
                }
            ),
        )
        referral_service = SimpleNamespace(
            apply_referral_bonuses_for_payment=AsyncMock(return_value={})
        )
        settings = SimpleNamespace(
            traffic_sale_mode=False,
            yookassa_autopayments_active=False,
            DEFAULT_LANGUAGE="en",
            DEFAULT_CURRENCY_SYMBOL="RUB",
            LKNPD_RECEIPT_NAME_TRAFFIC="{gb} GB",
            LKNPD_RECEIPT_NAME_SUBSCRIPTION="{months} months",
        )
        payment_info = {
            "id": "yk-auto-hwid-1",
            "status": "succeeded",
            "paid": True,
            "amount": {"value": "449.00", "currency": "RUB"},
            "metadata": {
                "user_id": "42",
                "subscription_months": "1",
                "auto_renew_for_subscription_id": "555",
                "sale_mode": "subscription@standard",
                "hwid_devices": "2",
                "hwid_valid_from": valid_from.isoformat(),
                "hwid_valid_until": valid_until.isoformat(),
                "hwid_pricing_period_months": "1",
                "hwid_proration_ratio": "1.0",
                "hwid_full_price": "50.0",
            },
            "description": "Auto-renewal for 1 months",
        }

        with (
            patch.object(
                yookassa.payment_dal,
                "get_payment_by_provider_payment_id",
                AsyncMock(return_value=None),
            ),
            patch.object(
                yookassa.payment_dal,
                "ensure_payment_with_provider_id",
                AsyncMock(return_value=payment),
            ) as ensure_payment,
            patch.object(
                yookassa.payment_dal,
                "get_payment_by_db_id",
                AsyncMock(return_value=payment),
            ),
            patch.object(
                yookassa.payment_dal,
                "claim_payment_finalization",
                AsyncMock(return_value=payment),
            ),
            patch.object(
                yookassa.payment_dal,
                "update_payment_status_by_db_id",
                AsyncMock(return_value=updated_payment),
            ),
            patch.object(yookassa.user_dal, "get_user_by_id", AsyncMock(return_value=db_user)),
            patch.object(
                yookassa_success,
                "prepare_config_links",
                AsyncMock(return_value=("link", "https://example.test/sub")),
            ),
            patch.object(
                yookassa_success, "send_success_message_to_user", AsyncMock()
            ) as send_success,
        ):
            event_payload = await yookassa.process_successful_payment(
                AsyncMock(),
                AsyncMock(),
                payment_info,
                _I18n(),
                settings,
                AsyncMock(),
                subscription_service,
                referral_service,
            )

        assert event_payload is None
        ensure_payment.assert_not_awaited()
        subscription_service.activate_subscription.assert_not_awaited()
        send_success.assert_not_awaited()

    async def test_duplicate_successful_payment_skips_activation_after_claim(self):
        payment = SimpleNamespace(
            payment_id=5,
            status="succeeded",
            tariff_key="standard",
            user_id=42,
            amount=120.0,
            currency="RUB",
        )
        settings = SimpleNamespace(
            traffic_sale_mode=False,
            yookassa_autopayments_active=False,
            DEFAULT_LANGUAGE="en",
            DEFAULT_CURRENCY_SYMBOL="RUB",
        )
        payment_info = {
            "id": "yk-duplicate-1",
            "status": "succeeded",
            "paid": True,
            "amount": {"value": "120.00", "currency": "RUB"},
            "metadata": {
                "user_id": "42",
                "subscription_months": "1",
                "payment_db_id": "5",
                "sale_mode": "subscription@standard",
            },
        }
        subscription_service = SimpleNamespace(activate_subscription=AsyncMock())

        with (
            patch.object(
                yookassa.payment_dal,
                "get_payment_by_db_id",
                AsyncMock(return_value=payment),
            ),
            patch.object(
                yookassa.payment_dal,
                "claim_payment_finalization",
                AsyncMock(return_value=None),
            ) as claim,
            patch.object(
                yookassa.payment_dal,
                "update_payment_status_by_db_id",
                AsyncMock(side_effect=AssertionError("duplicate payment must not update status")),
            ),
        ):
            result = await yookassa.process_successful_payment(
                AsyncMock(),
                AsyncMock(),
                payment_info,
                _I18n(),
                settings,
                AsyncMock(),
                subscription_service,
                AsyncMock(),
            )

        assert result is None
        claim.assert_awaited_once_with(ANY, 5, provider_method=None)
        subscription_service.activate_subscription.assert_not_awaited()

    async def test_underpaid_webhook_skips_finalization_and_entitlements(self):
        payment = SimpleNamespace(
            payment_id=5,
            status="pending_yookassa",
            tariff_key="standard",
            user_id=42,
            amount=120.0,
            currency="RUB",
        )
        payment_info = {
            "id": "yk-underpaid-1",
            "status": "succeeded",
            "paid": True,
            "amount": {"value": "1.00", "currency": "RUB"},
            "metadata": {
                "user_id": "42",
                "subscription_months": "1",
                "payment_db_id": "5",
                "sale_mode": "subscription@standard",
            },
        }
        subscription_service = SimpleNamespace(activate_subscription=AsyncMock())
        settings = SimpleNamespace(traffic_sale_mode=False)

        with (
            patch.object(
                yookassa.payment_dal,
                "get_payment_by_db_id",
                AsyncMock(return_value=payment),
            ),
            patch.object(
                yookassa.payment_dal,
                "claim_payment_finalization",
                AsyncMock(side_effect=AssertionError("amount mismatch must not claim payment")),
            ),
            patch.object(
                yookassa.payment_dal,
                "update_payment_status_by_db_id",
                AsyncMock(),
            ) as update_status,
        ):
            result = await yookassa.process_successful_payment(
                AsyncMock(),
                AsyncMock(),
                payment_info,
                _I18n(),
                settings,
                AsyncMock(),
                subscription_service,
                AsyncMock(),
            )

        assert result is None
        update_status.assert_awaited_once_with(
            ANY,
            5,
            "failed_amount_mismatch",
            "yk-underpaid-1",
        )
        subscription_service.activate_subscription.assert_not_awaited()

    async def test_webhook_rejects_payment_owned_by_another_user(self):
        payment = SimpleNamespace(
            payment_id=5,
            status="pending_yookassa",
            tariff_key="standard",
            user_id=7,
            amount=120.0,
            currency="RUB",
        )
        payment_info = {
            "id": "yk-wrong-user-1",
            "status": "succeeded",
            "paid": True,
            "amount": {"value": "120.00", "currency": "RUB"},
            "metadata": {
                "user_id": "42",
                "subscription_months": "1",
                "payment_db_id": "5",
                "sale_mode": "subscription@standard",
            },
        }
        subscription_service = SimpleNamespace(activate_subscription=AsyncMock())
        settings = SimpleNamespace(traffic_sale_mode=False)

        with (
            patch.object(
                yookassa.payment_dal,
                "get_payment_by_db_id",
                AsyncMock(return_value=payment),
            ),
            patch.object(
                yookassa.payment_dal,
                "claim_payment_finalization",
                AsyncMock(side_effect=AssertionError("wrong user must not claim payment")),
            ),
            patch.object(
                yookassa.payment_dal,
                "update_payment_status_by_db_id",
                AsyncMock(side_effect=AssertionError("wrong user must not mutate payment")),
            ),
        ):
            result = await yookassa.process_successful_payment(
                AsyncMock(),
                AsyncMock(),
                payment_info,
                _I18n(),
                settings,
                AsyncMock(),
                subscription_service,
                AsyncMock(),
            )

        assert result is None
        subscription_service.activate_subscription.assert_not_awaited()

    async def test_auto_renew_with_local_order_rejects_currency_mismatch(self):
        payment = SimpleNamespace(
            payment_id=5,
            status="pending_yookassa",
            tariff_key="standard",
            user_id=42,
            amount=449.0,
            currency="RUB",
        )
        payment_info = {
            "id": "yk-auto-currency-mismatch-1",
            "status": "succeeded",
            "paid": True,
            "amount": {"value": "449.00", "currency": "USD"},
            "metadata": {
                "user_id": "42",
                "subscription_months": "1",
                "payment_db_id": "5",
                "auto_renew_for_subscription_id": "555",
                "sale_mode": "subscription@standard",
            },
        }
        subscription_service = SimpleNamespace(activate_subscription=AsyncMock())
        settings = SimpleNamespace(traffic_sale_mode=False)

        with (
            patch.object(
                yookassa.payment_dal,
                "get_payment_by_db_id",
                AsyncMock(return_value=payment),
            ),
            patch.object(
                yookassa.payment_dal,
                "claim_payment_finalization",
                AsyncMock(side_effect=AssertionError("currency mismatch must not claim payment")),
            ),
            patch.object(
                yookassa.payment_dal,
                "update_payment_status_by_db_id",
                AsyncMock(),
            ) as update_status,
        ):
            result = await yookassa.process_successful_payment(
                AsyncMock(),
                AsyncMock(),
                payment_info,
                _I18n(),
                settings,
                AsyncMock(),
                subscription_service,
                AsyncMock(),
            )

        assert result is None
        update_status.assert_awaited_once_with(
            ANY,
            5,
            "failed_currency_mismatch",
            "yk-auto-currency-mismatch-1",
        )
        subscription_service.activate_subscription.assert_not_awaited()
