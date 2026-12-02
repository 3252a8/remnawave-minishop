import json
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, patch

from bot.payment_providers.shared import webhooks
from bot.payment_providers.shared.success import PaymentSuccessRequest, finalize_successful_payment


class _PaymentWithLazyUser:
    payment_id = 12
    user_id = 42

    @property
    def user(self):
        raise RuntimeError("lazy relationship access is not allowed here")


class _I18n:
    def gettext(self, _language, key, **_kwargs):
        return key


class PaymentWebhookNotificationTests(IsolatedAsyncioTestCase):
    def setUp(self):
        gift_patcher = patch("db.dal.gift_dal.activating_for_user", AsyncMock(return_value=None))
        gift_patcher.start()
        self.addCleanup(gift_patcher.stop)
        self.locked_user = SimpleNamespace(
            user_id=42,
            language_code="en",
            referred_by_id=None,
        )
        self.lock_user = AsyncMock(return_value=self.locked_user)
        patcher = patch(
            "bot.payment_providers.shared.success.user_dal.lock_user_by_id",
            self.lock_user,
        )
        patcher.start()
        self.addCleanup(patcher.stop)
        # Finalization locks the current entitlement row before mutating it.
        # These tests drive the notification path with a mock session, so the
        # lock is stubbed to "no active subscription" unless a test says
        # otherwise.
        self.lock_active_subscription = AsyncMock(return_value=None)
        subscription_patcher = patch(
            "bot.payment_providers.shared.success.subscription_dal"
            ".get_active_subscription_by_user_id_for_update",
            self.lock_active_subscription,
        )
        subscription_patcher.start()
        self.addCleanup(subscription_patcher.stop)

    async def test_failed_payment_notification_emits_cancel_event(self):
        bot = SimpleNamespace(send_message=AsyncMock())
        settings = SimpleNamespace(
            DEFAULT_LANGUAGE="en",
            SUBSCRIPTION_MINI_APP_URL="",
            PAYMENT_FAILURE_NOTIFICATION_GRACE_SECONDS=0,
        )

        with patch.object(webhooks.events, "emit", AsyncMock()) as emit_event:
            await webhooks.notify_user_payment_failed(
                bot=bot,
                settings=settings,
                i18n=_I18n(),
                session=AsyncMock(),
                payment=_PaymentWithLazyUser(),
            )

        bot.send_message.assert_not_called()
        emit_event.assert_awaited_once_with(
            "payment.canceled",
            {
                "user_id": 42,
                "payment_db_id": 12,
                "provider": None,
                "provider_payment_id": None,
                "status": None,
                "message_key": "payment_failed",
            },
        )

    async def test_failed_payment_notification_waits_for_retry_grace(self):
        payment = SimpleNamespace(
            payment_id=13,
            user_id=42,
            updated_at=datetime.now(UTC),
            created_at=datetime.now(UTC) - timedelta(minutes=1),
        )
        settings = SimpleNamespace(PAYMENT_FAILURE_NOTIFICATION_GRACE_SECONDS=300)

        with patch.object(webhooks.events, "emit", AsyncMock()) as emit_event:
            await webhooks.notify_user_payment_failed(
                bot=SimpleNamespace(),
                settings=settings,
                i18n=_I18n(),
                session=AsyncMock(),
                payment=payment,
            )

        emit_event.assert_not_awaited()

    async def test_failed_payment_notification_emits_after_retry_grace(self):
        payment = SimpleNamespace(
            payment_id=14,
            user_id=42,
            updated_at=datetime.now(UTC) - timedelta(minutes=6),
            created_at=datetime.now(UTC) - timedelta(minutes=7),
        )
        settings = SimpleNamespace(PAYMENT_FAILURE_NOTIFICATION_GRACE_SECONDS=300)

        with patch.object(webhooks.events, "emit", AsyncMock()) as emit_event:
            await webhooks.notify_user_payment_failed(
                bot=SimpleNamespace(),
                settings=settings,
                i18n=_I18n(),
                session=AsyncMock(),
                payment=payment,
            )

        emit_event.assert_awaited_once()

    async def test_finalize_failure_marks_payment_retryable(self):
        session = AsyncMock()
        payment = SimpleNamespace(
            payment_id=12,
            user_id=42,
            status="succeeded_pending_finalization",
        )
        subscription_service = SimpleNamespace(
            activate_subscription=AsyncMock(side_effect=RuntimeError("panel failed"))
        )

        with (
            patch(
                "bot.payment_providers.shared.success.payment_dal.get_payment_by_db_id_for_update",
                AsyncMock(return_value=payment),
            ),
            patch(
                "bot.payment_providers.shared.success.payment_dal.update_payment_status_by_db_id",
                AsyncMock(return_value=payment),
            ) as update_status,
        ):
            result = await finalize_successful_payment(
                PaymentSuccessRequest(
                    bot=SimpleNamespace(),
                    settings=SimpleNamespace(DEFAULT_LANGUAGE="en"),
                    i18n=_I18n(),
                    session=session,
                    subscription_service=subscription_service,
                    referral_service=SimpleNamespace(),
                    payment=payment,
                    user_id=42,
                    amount=50,
                    currency="RUB",
                    sale_mode="hwid_devices@standard",
                    months=1,
                    traffic_amount=1,
                    provider_subscription="platega",
                    provider_notification="platega",
                )
            )

        self.assertIsNone(result)
        session.rollback.assert_awaited_once()
        update_status.assert_awaited_once_with(session, 12, "activation_failed")
        session.commit.assert_awaited_once()

    async def test_finalize_none_activation_rolls_back_and_marks_payment_failed(self):
        session = AsyncMock()
        payment = SimpleNamespace(
            payment_id=12,
            user_id=42,
            status="succeeded_pending_finalization",
        )
        subscription_service = SimpleNamespace(activate_subscription=AsyncMock(return_value=None))
        referral_service = SimpleNamespace(apply_referral_bonuses_for_payment=AsyncMock())

        with (
            patch(
                "bot.payment_providers.shared.success.payment_dal.get_payment_by_db_id_for_update",
                AsyncMock(return_value=payment),
            ),
            patch(
                "bot.payment_providers.shared.success.payment_dal.update_payment_status_by_db_id",
                AsyncMock(return_value=payment),
            ) as update_status,
            patch(
                "bot.payment_providers.shared.success.events.emit_model",
                AsyncMock(),
            ) as emit_model,
        ):
            result = await finalize_successful_payment(
                PaymentSuccessRequest(
                    bot=SimpleNamespace(),
                    settings=SimpleNamespace(DEFAULT_LANGUAGE="en"),
                    i18n=_I18n(),
                    session=session,
                    subscription_service=subscription_service,
                    referral_service=referral_service,
                    payment=payment,
                    user_id=42,
                    amount=50,
                    currency="RUB",
                    sale_mode="hwid_devices@standard",
                    months=1,
                    traffic_amount=1,
                    provider_subscription="platega",
                    provider_notification="platega",
                )
            )

        self.assertIsNone(result)
        session.rollback.assert_awaited_once()
        update_status.assert_awaited_once_with(session, 12, "activation_failed")
        session.commit.assert_awaited_once()
        referral_service.apply_referral_bonuses_for_payment.assert_not_awaited()
        emit_model.assert_not_awaited()

    async def test_finalize_failure_keeps_payment_id_across_rollback(self):
        payment = SimpleNamespace(
            payment_id=12,
            user_id=42,
            status="succeeded_pending_finalization",
        )

        async def expire_payment_on_rollback():
            del payment.payment_id

        session = AsyncMock()
        session.rollback = AsyncMock(side_effect=expire_payment_on_rollback)
        subscription_service = SimpleNamespace(activate_subscription=AsyncMock(return_value=None))

        with (
            patch(
                "bot.payment_providers.shared.success.payment_dal.get_payment_by_db_id_for_update",
                AsyncMock(return_value=payment),
            ),
            patch(
                "bot.payment_providers.shared.success.payment_dal.update_payment_status_by_db_id",
                AsyncMock(return_value=payment),
            ) as update_status,
        ):
            result = await finalize_successful_payment(
                PaymentSuccessRequest(
                    bot=SimpleNamespace(),
                    settings=SimpleNamespace(DEFAULT_LANGUAGE="en"),
                    i18n=_I18n(),
                    session=session,
                    subscription_service=subscription_service,
                    referral_service=SimpleNamespace(),
                    payment=payment,
                    user_id=42,
                    amount=50,
                    currency="RUB",
                    sale_mode="hwid_devices@standard",
                    months=1,
                    traffic_amount=1,
                    provider_subscription="qa",
                    provider_notification="qa",
                )
            )

        self.assertIsNone(result)
        update_status.assert_awaited_once_with(session, 12, "activation_failed")
        session.commit.assert_awaited_once()

    async def test_finalize_subscription_without_end_date_is_activation_failure(self):
        session = AsyncMock()
        payment = SimpleNamespace(
            payment_id=12,
            user_id=42,
            status="succeeded_pending_finalization",
        )
        subscription_service = SimpleNamespace(
            activate_subscription=AsyncMock(
                return_value={
                    "subscription_id": 55,
                    "subscription_url": "https://panel.example/sub/secret-token",
                }
            )
        )
        referral_service = SimpleNamespace(apply_referral_bonuses_for_payment=AsyncMock())

        with (
            self.assertLogs(
                "bot.payment_providers.shared.success",
                level="ERROR",
            ) as captured_logs,
            patch(
                "bot.payment_providers.shared.success.payment_dal.get_payment_by_db_id_for_update",
                AsyncMock(return_value=payment),
            ),
            patch(
                "bot.payment_providers.shared.success.payment_dal.update_payment_status_by_db_id",
                AsyncMock(return_value=payment),
            ) as update_status,
            patch(
                "bot.payment_providers.shared.success.events.emit_model",
                AsyncMock(),
            ) as emit_model,
        ):
            result = await finalize_successful_payment(
                PaymentSuccessRequest(
                    bot=SimpleNamespace(),
                    settings=SimpleNamespace(DEFAULT_LANGUAGE="en"),
                    i18n=_I18n(),
                    session=session,
                    subscription_service=subscription_service,
                    referral_service=referral_service,
                    payment=payment,
                    user_id=42,
                    amount=50,
                    currency="RUB",
                    sale_mode="subscription",
                    months=1,
                    traffic_amount=None,
                    provider_subscription="platega",
                    provider_notification="platega",
                )
            )

        self.assertIsNone(result)
        session.rollback.assert_awaited_once()
        update_status.assert_awaited_once_with(session, 12, "activation_failed")
        session.commit.assert_awaited_once()
        referral_service.apply_referral_bonuses_for_payment.assert_not_awaited()
        emit_model.assert_not_awaited()
        rendered_logs = "\n".join(captured_logs.output)
        self.assertIn(
            "activation_keys=('subscription_id', 'subscription_url')",
            rendered_logs,
        )
        self.assertNotIn("secret-token", rendered_logs)

    async def test_finalize_uses_payment_tariff_and_emits_referral_after_commit(self):
        order = []

        async def commit():
            order.append("commit")

        async def emit_model(payload, **payload_options):
            order.append(
                (
                    "emit",
                    payload.EVENT_NAME,
                    payload.to_payload(**payload_options),
                )
            )

        async def update_status(_session, _payment_id, status):
            order.append(("status", status))
            return payment

        session = AsyncMock()
        session.commit = AsyncMock(side_effect=commit)
        payment = SimpleNamespace(
            payment_id=12,
            user_id=42,
            status="pending",
            tariff_key="premium",
        )
        # Payment notification payloads preserve legacy naive DB datetimes in tests.
        activation_end = datetime(2026, 1, 1)  # noqa: DTZ001
        subscription_service = SimpleNamespace(
            activate_subscription=AsyncMock(
                return_value={
                    "subscription_id": 55,
                    "end_date": activation_end,
                    "tariff_key": "premium",
                    "was_extension": True,
                }
            )
        )
        referral_event = {
            "referee_user_id": 42,
            "inviter_bonus_applied": True,
            "inviter_user_id": 1,
            "reason": "payment",
        }
        referral_service = SimpleNamespace(
            apply_referral_bonuses_for_payment=AsyncMock(
                return_value={
                    "referee_bonus_applied_days": 3,
                    "referee_new_end_date": activation_end,
                    "event_payload": referral_event,
                }
            )
        )

        with (
            patch(
                "bot.payment_providers.shared.success.payment_dal.get_payment_by_db_id_for_update",
                AsyncMock(return_value=payment),
            ),
            patch(
                "bot.payment_providers.shared.success.events.emit_model",
                AsyncMock(side_effect=emit_model),
            ),
            patch(
                "bot.payment_providers.shared.success.payment_dal.update_payment_status_by_db_id",
                AsyncMock(side_effect=update_status),
            ) as update_status_mock,
            patch(
                "bot.payment_providers.shared.success.prepare_config_links",
                AsyncMock(return_value=("link", "https://example.test/sub")),
            ),
            patch("bot.payment_providers.shared.success.send_success_message_to_user", AsyncMock()),
        ):
            result = await finalize_successful_payment(
                PaymentSuccessRequest(
                    bot=SimpleNamespace(),
                    settings=SimpleNamespace(DEFAULT_LANGUAGE="en", SUBSCRIPTION_MINI_APP_URL=""),
                    i18n=_I18n(),
                    session=session,
                    subscription_service=subscription_service,
                    referral_service=referral_service,
                    payment=payment,
                    user_id=42,
                    amount=50,
                    currency="RUB",
                    sale_mode="subscription",
                    months=1,
                    traffic_amount=None,
                    provider_subscription="platega",
                    provider_notification="platega",
                    db_user=SimpleNamespace(user_id=42, language_code="en", referred_by_id=None),
                    skip_keyboard=True,
                )
            )

        self.assertIsNotNone(result)
        activation_kwargs = subscription_service.activate_subscription.await_args.kwargs
        self.assertEqual(activation_kwargs["tariff_key"], "premium")
        referral_kwargs = referral_service.apply_referral_bonuses_for_payment.await_args.kwargs
        self.assertEqual(referral_kwargs["tariff_key"], "premium")
        self.assertTrue(referral_kwargs["defer"])
        update_status_mock.assert_awaited_once_with(session, 12, "succeeded")
        self.assertEqual(order[0], ("status", "succeeded"))
        self.assertEqual(order[1], "commit")
        emitted_names = [item[1] for item in order[2:]]
        self.assertIn("payment.succeeded", emitted_names)
        self.assertIn("subscription.extended", emitted_names)
        self.assertIn("referral.bonus_granted", emitted_names)

    async def test_referral_failure_does_not_rollback_paid_entitlement(self):
        session = AsyncMock()
        fulfillment_before_savepoint = AsyncMock()
        referral_savepoint = AsyncMock()
        fulfillment_after_savepoint = AsyncMock()
        fulfillment_audit_savepoint = AsyncMock()
        session.begin_nested = AsyncMock(
            side_effect=[
                fulfillment_before_savepoint,
                referral_savepoint,
                fulfillment_after_savepoint,
                fulfillment_audit_savepoint,
            ]
        )
        payment = SimpleNamespace(
            payment_id=12,
            user_id=42,
            status="pending",
            tariff_key="standard",
        )
        activation_end = datetime(2026, 1, 1)  # noqa: DTZ001
        subscription_service = SimpleNamespace(
            activate_subscription=AsyncMock(
                return_value={
                    "subscription_id": 55,
                    "end_date": activation_end,
                    "tariff_key": "standard",
                    "was_extension": False,
                }
            )
        )
        referral_service = SimpleNamespace(
            apply_referral_bonuses_for_payment=AsyncMock(
                side_effect=RuntimeError("referral panel failed")
            )
        )

        async def update_status_after_audit(_session, _payment_id, _status):
            session.flush.assert_awaited_once()
            return payment

        with (
            patch(
                "bot.payment_providers.shared.success.payment_dal.get_payment_by_db_id_for_update",
                AsyncMock(return_value=payment),
            ),
            patch(
                "bot.payment_providers.shared.success.payment_dal.update_payment_status_by_db_id",
                AsyncMock(side_effect=update_status_after_audit),
            ) as update_status,
            patch("bot.payment_providers.shared.success.events.emit_model", AsyncMock()),
            patch(
                "bot.payment_providers.shared.success.prepare_config_links",
                AsyncMock(return_value=("link", "https://example.test/sub")),
            ),
            patch("bot.payment_providers.shared.success.send_success_message_to_user", AsyncMock()),
        ):
            result = await finalize_successful_payment(
                PaymentSuccessRequest(
                    bot=SimpleNamespace(),
                    settings=SimpleNamespace(DEFAULT_LANGUAGE="en", SUBSCRIPTION_MINI_APP_URL=""),
                    i18n=_I18n(),
                    session=session,
                    subscription_service=subscription_service,
                    referral_service=referral_service,
                    payment=payment,
                    user_id=42,
                    amount=50,
                    currency="RUB",
                    sale_mode="subscription",
                    months=1,
                    traffic_amount=None,
                    provider_subscription="platega",
                    provider_notification="platega",
                    db_user=self.locked_user,
                    skip_keyboard=True,
                )
            )

        self.assertIsNotNone(result)
        referral_savepoint.rollback.assert_awaited_once()
        referral_savepoint.commit.assert_not_awaited()
        fulfillment_audit_savepoint.commit.assert_awaited_once()
        fulfillment_audit_savepoint.rollback.assert_not_awaited()
        self.assertIn('"version": 1', payment.fulfillment_before_snapshot)
        self.assertIn('"version": 1', payment.fulfillment_after_snapshot)
        session.rollback.assert_not_awaited()
        session.commit.assert_awaited_once()
        update_status.assert_awaited_once_with(session, 12, "succeeded")

    async def test_tribute_finalization_survives_fulfillment_snapshot_failure(self):
        session = AsyncMock()
        payment = SimpleNamespace(
            payment_id=12,
            user_id=42,
            status="succeeded_pending_finalization",
            amount=50,
            currency="RUB",
            sale_mode="subscription@standard",
            subscription_duration_months=1,
            tariff_key="standard",
            provider="tribute",
        )
        activation_end = datetime(2026, 1, 1)  # noqa: DTZ001
        subscription_service = SimpleNamespace(
            activate_subscription=AsyncMock(
                return_value={
                    "subscription_id": 55,
                    "end_date": activation_end,
                    "tariff_key": "standard",
                    "was_extension": True,
                }
            )
        )
        referral_service = SimpleNamespace(
            apply_referral_bonuses_for_payment=AsyncMock(return_value=None)
        )

        with (
            patch(
                "bot.payment_providers.shared.success.payment_dal.get_payment_by_db_id_for_update",
                AsyncMock(return_value=payment),
            ),
            patch(
                "bot.payment_providers.shared.success.payment_dal.update_payment_status_by_db_id",
                AsyncMock(return_value=payment),
            ) as update_status,
            patch(
                "bot.payment_providers.shared.success.capture_payment_entitlement_snapshot",
                AsyncMock(side_effect=RuntimeError("snapshot unavailable")),
            ) as capture_snapshot,
            patch(
                "bot.payment_providers.shared.success.persist_payment_fulfillment"
            ) as persist_fulfillment,
            patch("bot.payment_providers.shared.success.events.emit_model", AsyncMock()),
            patch(
                "bot.payment_providers.shared.success.prepare_config_links",
                AsyncMock(return_value=("link", "https://example.test/sub")),
            ),
            patch("bot.payment_providers.shared.success.send_success_message_to_user", AsyncMock()),
        ):
            result = await finalize_successful_payment(
                PaymentSuccessRequest(
                    bot=SimpleNamespace(),
                    settings=SimpleNamespace(DEFAULT_LANGUAGE="en", SUBSCRIPTION_MINI_APP_URL=""),
                    i18n=_I18n(),
                    session=session,
                    subscription_service=subscription_service,
                    referral_service=referral_service,
                    payment=payment,
                    user_id=42,
                    amount=50,
                    currency="RUB",
                    sale_mode="subscription@standard",
                    months=1,
                    traffic_amount=None,
                    provider_subscription="tribute",
                    provider_notification="tribute",
                    db_user=self.locked_user,
                    skip_keyboard=True,
                    activation_extra_kwargs={"authoritative_end_at": activation_end},
                )
            )

        self.assertIsNotNone(result)
        capture_snapshot.assert_awaited_once_with(session, payment)
        persist_fulfillment.assert_not_called()
        subscription_service.activate_subscription.assert_awaited_once()
        session.rollback.assert_not_awaited()
        session.commit.assert_awaited_once()
        update_status.assert_awaited_once_with(session, 12, "succeeded")

    async def test_finalize_binds_entitlement_to_stored_payment(self):
        session = AsyncMock()
        payment = SimpleNamespace(
            payment_id=12,
            user_id=42,
            status="pending",
            amount=300,
            currency="RUB",
            sale_mode="subscription@standard",
            subscription_duration_months=3,
            tariff_key="standard",
            provider="platega",
        )
        activation_end = datetime(2026, 1, 1)  # noqa: DTZ001
        subscription_service = SimpleNamespace(
            activate_subscription=AsyncMock(
                return_value={
                    "subscription_id": 55,
                    "end_date": activation_end,
                    "tariff_key": "standard",
                    "was_extension": False,
                }
            )
        )
        referral_service = SimpleNamespace(
            apply_referral_bonuses_for_payment=AsyncMock(return_value=None)
        )
        request = PaymentSuccessRequest(
            bot=SimpleNamespace(),
            settings=SimpleNamespace(DEFAULT_LANGUAGE="en", SUBSCRIPTION_MINI_APP_URL=""),
            i18n=_I18n(),
            session=session,
            subscription_service=subscription_service,
            referral_service=referral_service,
            payment=payment,
            user_id=999,
            amount=1,
            currency="USD",
            sale_mode="traffic@premium",
            months=999,
            traffic_amount=999,
            provider_subscription="attacker_provider",
            provider_notification="platega",
            db_user=SimpleNamespace(
                user_id=999,
                language_code="en",
                referred_by_id=None,
            ),
            skip_keyboard=True,
            activation_extra_kwargs={"tariff_key": "premium"},
        )

        with (
            patch(
                "bot.payment_providers.shared.success.payment_dal.get_payment_by_db_id_for_update",
                AsyncMock(return_value=payment),
            ),
            patch(
                "bot.payment_providers.shared.success.payment_dal.update_payment_status_by_db_id",
                AsyncMock(return_value=payment),
            ),
            patch("bot.payment_providers.shared.success.events.emit_model", AsyncMock()),
            patch(
                "bot.payment_providers.shared.success.prepare_config_links",
                AsyncMock(return_value=("link", "https://example.test/sub")),
            ),
            patch("bot.payment_providers.shared.success.send_success_message_to_user", AsyncMock()),
        ):
            result = await finalize_successful_payment(request)

        self.assertIsNotNone(result)
        self.lock_user.assert_awaited_with(session, 42)
        activation_args = subscription_service.activate_subscription.await_args.args
        self.assertEqual(activation_args[:5], (session, 42, 3, 300.0, 12))
        activation_kwargs = subscription_service.activate_subscription.await_args.kwargs
        self.assertEqual(activation_kwargs["provider"], "platega")
        self.assertEqual(activation_kwargs["sale_mode"], "subscription@standard")
        self.assertEqual(activation_kwargs["tariff_key"], "standard")
        self.assertIsNone(activation_kwargs["traffic_gb"])
        referral_args = referral_service.apply_referral_bonuses_for_payment.await_args.args
        self.assertEqual(referral_args[:3], (session, 42, 3))
        self.assertEqual(request.user_id, 42)
        self.assertEqual(request.amount, 300.0)
        self.assertEqual(request.currency, "RUB")
        self.assertIs(request.db_user, self.locked_user)

    async def test_finalize_skips_duplicate_payment_after_locked_reload(self):
        session = AsyncMock()
        end = datetime(2026, 10, 17, tzinfo=UTC)
        self.lock_active_subscription.return_value = SimpleNamespace(
            subscription_id=55, tariff_key="standard", end_date=end
        )
        pending_payment = SimpleNamespace(
            payment_id=12,
            user_id=42,
            status="succeeded_pending_review",
            tariff_key="standard",
            sale_mode="subscription@standard",
            checkout_bundle_snapshot=json.dumps(
                {
                    "version": 2,
                    "items": [],
                    "active_context": {
                        "subscription_id": 55,
                        "end_at": (end - timedelta(days=3)).isoformat(),
                    },
                }
            ),
        )
        succeeded_payment = SimpleNamespace(
            payment_id=12,
            user_id=42,
            status="succeeded",
            tariff_key="standard",
        )
        subscription_service = SimpleNamespace(
            activate_subscription=AsyncMock(
                return_value={
                    "subscription_id": 55,
                    "end_date": datetime(2026, 1, 1),  # noqa: DTZ001
                    "tariff_key": "standard",
                    "was_extension": True,
                }
            )
        )
        referral_service = SimpleNamespace(
            apply_referral_bonuses_for_payment=AsyncMock(return_value=None)
        )

        def request(payment):
            return PaymentSuccessRequest(
                bot=SimpleNamespace(),
                settings=SimpleNamespace(DEFAULT_LANGUAGE="en"),
                i18n=_I18n(),
                session=session,
                subscription_service=subscription_service,
                referral_service=referral_service,
                payment=payment,
                user_id=42,
                amount=50,
                currency="RUB",
                sale_mode="subscription@standard",
                months=1,
                traffic_amount=None,
                provider_subscription="platega",
                provider_notification="platega",
                db_user=SimpleNamespace(user_id=42, language_code="en", referred_by_id=None),
                skip_keyboard=True,
                allow_subscription_end_change=True,
            )

        with (
            patch(
                "bot.payment_providers.shared.success.payment_dal.get_payment_by_db_id_for_update",
                AsyncMock(side_effect=[pending_payment, succeeded_payment]),
            ),
            patch(
                "bot.payment_providers.shared.success.payment_dal.update_payment_status_by_db_id",
                AsyncMock(return_value=succeeded_payment),
            ),
            patch("bot.payment_providers.shared.success.events.emit_model", AsyncMock()),
            patch(
                "bot.payment_providers.shared.success.prepare_config_links",
                AsyncMock(return_value=("link", "https://example.test/sub")),
            ),
            patch(
                "bot.payment_providers.shared.success.send_success_message_to_user",
                AsyncMock(),
            ) as send_success,
            patch(
                "bot.payment_providers.shared.success.user_dal.get_user_by_id",
                AsyncMock(return_value=SimpleNamespace(user_id=42, language_code="en")),
            ),
            patch(
                "bot.payment_providers.shared.success.resolve_user_notification_delivery_plan",
                AsyncMock(
                    return_value=SimpleNamespace(
                        push=True,
                        push_namespaces=("web",),
                    )
                ),
            ),
            patch(
                "bot.payment_providers.shared.success.fanout_push_occurrence",
                AsyncMock(return_value=[]),
            ) as fanout_push,
        ):
            first = await finalize_successful_payment(request(pending_payment))
            second = await finalize_successful_payment(request(pending_payment))

        self.assertIsNotNone(first)
        self.assertIsNone(second)
        subscription_service.activate_subscription.assert_awaited_once()
        self.assertTrue(
            subscription_service.activate_subscription.await_args.kwargs[
                "allow_subscription_end_change"
            ]
        )
        # The duplicate callback skips fulfillment but still retries the
        # customer push through the independent fanout dedup.
        fanout_push.assert_awaited_once()
        retry_occurrence = fanout_push.await_args.kwargs["occurrence"]
        self.assertEqual(retry_occurrence.occurrence_id, "payment-succeeded:12")
        self.assertEqual(retry_occurrence.user_id, 42)
        send_success.assert_awaited_once()
