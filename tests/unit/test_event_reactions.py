from datetime import UTC, datetime
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import ANY, AsyncMock, call, patch

from aiogram.exceptions import TelegramForbiddenError
from aiogram.methods import SendMessage

from bot.infra import events
from bot.middlewares.i18n import JsonI18n
from bot.plugins import PluginContext
from bot.services import event_reactions, payment_notification_claims
from bot.services.event_reactions import register_core_reactions
from tests.support.settings_stub import settings_stub


class _SessionFactory:
    def __init__(self):
        self.session = SimpleNamespace(commit=AsyncMock())

    def __call__(self):
        return self

    async def __aenter__(self):
        return self.session

    async def __aexit__(self, exc_type, exc, tb):
        return False


class _I18n:
    def gettext(self, _language, key, **_kwargs):
        return key


class _TemplateI18n:
    def __init__(self, templates):
        self.templates = templates

    def gettext(self, _language, key, **kwargs):
        template = self.templates.get(key, key)
        return template.format(**kwargs)


def _settings():
    return settings_stub(
        DEFAULT_LANGUAGE="en",
        DEFAULT_CURRENCY="RUB",
        SUBSCRIPTION_MINI_APP_URL="https://mini.example.test",
    )


def _context(*, notification_service=None, email_auth_service=None, bot=None):
    return _context_with_i18n(
        _I18n(),
        notification_service=notification_service,
        email_auth_service=email_auth_service,
        bot=bot,
    )


def _context_with_i18n(i18n, *, notification_service=None, email_auth_service=None, bot=None):
    return PluginContext(
        settings=_settings(),
        session_factory=_SessionFactory(),
        bot=bot or SimpleNamespace(send_message=AsyncMock()),
        i18n=i18n,
        services={
            "notification_service": notification_service
            or SimpleNamespace(
                notify_trial_activation=AsyncMock(),
                notify_new_user_registration=AsyncMock(),
                notify_new_email_user_registration=AsyncMock(),
                notify_new_external_user_registration=AsyncMock(),
                notify_promo_activation=AsyncMock(),
                notify_account_email_linked=AsyncMock(),
                notify_account_telegram_linked=AsyncMock(),
                notify_account_external_identity_linked=AsyncMock(),
                notify_payment_received=AsyncMock(),
                notify_account_merged=AsyncMock(),
            ),
            "email_auth_service": email_auth_service
            or SimpleNamespace(send_rendered_email=AsyncMock()),
        },
    )


class CoreEventReactionsTests(IsolatedAsyncioTestCase):
    async def test_tariff_upgrade_event_passes_operation_and_payment_id_to_log(self):
        service = SimpleNamespace(notify_payment_received=AsyncMock())
        ctx = _context(notification_service=service)
        user = SimpleNamespace(username="alice", email="alice@example.test")
        with (
            patch.object(event_reactions.user_dal, "get_user_by_id", AsyncMock(return_value=user)),
            patch.object(
                event_reactions.payment_dal, "get_payment_by_db_id", AsyncMock(return_value=None)
            ),
            patch.object(event_reactions, "invalidate_webapp_user_caches", AsyncMock()),
        ):
            register_core_reactions(ctx)
            await events.emit(
                events.PAYMENT_SUCCEEDED,
                {
                    "user_id": 42,
                    "payment_db_id": 92,
                    "amount": 45,
                    "currency": "RUB",
                    "sale_mode": "tariff_upgrade@standard",
                    "tariff_key": "standard",
                    "notification_provider": "wata",
                },
            )
        service.notify_payment_received.assert_awaited_once()
        self.assertEqual(
            service.notify_payment_received.await_args.kwargs["sale_mode"],
            "tariff_upgrade@standard",
        )
        self.assertEqual(service.notify_payment_received.await_args.kwargs["payment_id"], 92)

    def setUp(self):
        events.reset_subscribers()
        payment_notification_claims._payment_notification_cache.clear()

    def tearDown(self):
        events.reset_subscribers()
        payment_notification_claims._payment_notification_cache.clear()

    async def test_activation_alert_uses_stored_order_and_deduplicates_separately_from_success(
        self,
    ):
        service = SimpleNamespace(send_custom_notification=AsyncMock())
        ctx = _context_with_i18n(JsonI18n("locales"), notification_service=service)
        ctx.settings.LOG_PAYMENT_FAILURES = False
        ctx.settings.LOG_CHAT_ID = -123
        ctx.settings.LOG_PAYMENTS_THREAD_ID = 17
        payment = SimpleNamespace(
            payment_id=42,
            user_id=7,
            user=SimpleNamespace(minishop_id="shop<&>"),
            transaction_id="ab" * 32,
            provider="bank<&>",
            amount=123.45,
            currency="RUB",
            status="activation_failed",
            failure_kind="activation_unconfirmed",
        )

        async def emit():
            await events.emit(
                events.PAYMENT_ACTIVATION_FAILED,
                {"payment_db_id": payment.payment_id, "reason": payment.failure_kind},
            )

        with (
            patch.object(event_reactions.payment_dal, "get_payment_by_db_id", return_value=payment),
            patch.object(payment_notification_claims, "get_redis", return_value=None),
        ):
            register_core_reactions(ctx)
            await emit()
            await emit()
            service.send_custom_notification.assert_awaited_once()
            sent = service.send_custom_notification.await_args
            for value in (
                "#42",
                "shop&lt;&amp;&gt;",
                "ab" * 32,
                "123.45 RUB",
                "bank&lt;&amp;&gt;",
                "did not confirm activation",
            ):
                self.assertIn(value, sent.args[0])
            self.assertTrue(sent.kwargs["to_admins"])
            self.assertFalse(sent.kwargs["to_log_channel"])
            self.assertTrue(
                await payment_notification_claims.claim_payment_log_notification(ctx, 42)
            )
            ctx.settings.LOG_PAYMENT_FAILURES = True
            payment.status = "succeeded_pending_review"
            payment.failure_kind = "active_subscription_changed"
            await emit()
            self.assertEqual(service.send_custom_notification.await_count, 2)
            sent = service.send_custom_notification.await_args
            self.assertTrue(sent.kwargs["to_log_channel"])
            self.assertEqual(sent.kwargs["thread_id"], 17)
            self.assertIn("active subscription changed", sent.args[0])
            payment.status = "succeeded"
            await emit()
            self.assertEqual(service.send_custom_notification.await_count, 2)

    async def test_trial_activation_event_notifies_and_invalidates(self):
        end_date = datetime(2026, 1, 9, 3, 4, tzinfo=UTC)
        notification_service = SimpleNamespace(notify_trial_activation=AsyncMock())
        ctx = _context(notification_service=notification_service)
        user = SimpleNamespace(username="alice", email="alice@example.test")

        with (
            patch.object(event_reactions.user_dal, "get_user_by_id", AsyncMock(return_value=user)),
            patch.object(
                event_reactions,
                "invalidate_webapp_user_caches",
                AsyncMock(),
            ) as invalidate,
        ):
            register_core_reactions(ctx)
            await events.emit(
                events.TRIAL_ACTIVATED,
                {"user_id": 42, "end_date": end_date.isoformat()},
            )

        notification_service.notify_trial_activation.assert_awaited_once_with(
            42,
            end_date,
            username="alice",
            email="alice@example.test",
        )
        invalidate.assert_awaited_once_with(ctx.settings, 42, include_devices=True)

    async def test_user_registered_event_routes_telegram_email_and_panel_sync(self):
        notification_service = SimpleNamespace(
            notify_new_user_registration=AsyncMock(),
            notify_new_email_user_registration=AsyncMock(),
            notify_new_external_user_registration=AsyncMock(),
        )
        ctx = _context(notification_service=notification_service)
        user = SimpleNamespace(
            email="db@example.test", username="dbuser", first_name="Db", telegram_id=42
        )

        with patch.object(
            event_reactions.user_dal,
            "get_user_by_id",
            AsyncMock(return_value=user),
        ):
            register_core_reactions(ctx)
            await events.emit(
                events.USER_REGISTERED,
                {
                    "user_id": 42,
                    "registered_via": "telegram",
                    "username": "alice",
                    "first_name": "Alice",
                    "email": "alice@example.test",
                    "referred_by_id": 7,
                    "partner_user_id": 8,
                },
            )
            await events.emit(
                events.USER_REGISTERED,
                {
                    "user_id": 43,
                    "registered_via": "email",
                    "email": "email@example.test",
                    "referred_by_id": None,
                },
            )
            await events.emit(
                events.USER_REGISTERED,
                {"user_id": 44, "registered_via": "panel_sync"},
            )
            await events.emit(
                events.USER_REGISTERED,
                {
                    "user_id": -45,
                    "registered_via": "google_oauth",
                    "email": "google@example.test",
                    "referred_by_id": 7,
                },
            )
            await events.emit(
                events.USER_REGISTERED,
                {
                    "user_id": -46,
                    "registered_via": "yandex_oauth",
                    "email": "yandex@example.test",
                    "referred_by_id": None,
                },
            )
            await events.emit(
                events.USER_REGISTERED,
                {
                    "user_id": -47,
                    "registered_via": "discord_oauth",
                    "email": "discord@example.test",
                    "referred_by_id": 7,
                },
            )

        notification_service.notify_new_user_registration.assert_awaited_once_with(
            user_id=42,
            telegram_id=42,
            username="alice",
            first_name="Alice",
            email="alice@example.test",
            referred_by_id=7,
            partner_user_id=8,
        )
        notification_service.notify_new_email_user_registration.assert_awaited_once_with(
            user_id=43,
            email="email@example.test",
            referred_by_id=None,
            partner_user_id=None,
        )
        assert notification_service.notify_new_external_user_registration.await_args_list == [
            call(
                user_id=-45,
                provider="google",
                email="google@example.test",
                referred_by_id=7,
                partner_user_id=None,
            ),
            call(
                user_id=-46,
                provider="yandex",
                email="yandex@example.test",
                referred_by_id=None,
                partner_user_id=None,
            ),
            call(
                user_id=-47,
                provider="discord",
                email="discord@example.test",
                referred_by_id=7,
                partner_user_id=None,
            ),
        ]

    async def test_promo_code_event_notifies_admins(self):
        notification_service = SimpleNamespace(notify_promo_activation=AsyncMock())
        ctx = _context(notification_service=notification_service)
        user = SimpleNamespace(username="alice", email="alice@example.test")

        with patch.object(
            event_reactions.user_dal,
            "get_user_by_id",
            AsyncMock(return_value=user),
        ):
            register_core_reactions(ctx)
            await events.emit(
                events.PROMO_CODE_APPLIED,
                {"user_id": 42, "code": "HELLO", "bonus_days": 7},
            )

        notification_service.notify_promo_activation.assert_awaited_once_with(
            user_id=42,
            promo_code="HELLO",
            bonus_days=7,
            regular_traffic_gb=0.0,
            premium_traffic_gb=0.0,
            username="alice",
            email="alice@example.test",
        )

    async def test_account_link_events_honor_first_link(self):
        notification_service = SimpleNamespace(
            notify_account_email_linked=AsyncMock(),
            notify_account_telegram_linked=AsyncMock(),
        )
        ctx = _context(notification_service=notification_service)
        user = SimpleNamespace(
            telegram_id=42,
            email="alice@example.test",
            username="alice",
            first_name="Alice",
        )

        with patch.object(
            event_reactions.user_dal,
            "get_user_by_id",
            AsyncMock(return_value=user),
        ):
            register_core_reactions(ctx)
            await events.emit(
                events.ACCOUNT_EMAIL_LINKED,
                {"user_id": 42, "email": "alice@example.test", "first_link": False},
            )
            await events.emit(
                events.ACCOUNT_TELEGRAM_LINKED,
                {"user_id": 42, "telegram_id": 42, "first_link": False},
            )
            await events.emit(
                events.ACCOUNT_EMAIL_LINKED,
                {"user_id": 42, "email": "alice@example.test", "first_link": True},
            )
            await events.emit(
                events.ACCOUNT_TELEGRAM_LINKED,
                {"user_id": 42, "telegram_id": 42, "first_link": True},
            )

        notification_service.notify_account_email_linked.assert_awaited_once_with(
            user_id=42,
            reward_grant_id=None,
            email="alice@example.test",
            telegram_id=42,
            username="alice",
            first_name="Alice",
        )
        notification_service.notify_account_telegram_linked.assert_awaited_once_with(
            user_id=42,
            reward_grant_id=None,
            email="alice@example.test",
            telegram_id=42,
            username="alice",
            first_name="Alice",
        )
        with patch.object(
            event_reactions.CoreEventReactions, "_load_user", AsyncMock(return_value=user)
        ):
            await events.emit(
                events.ACCOUNT_EMAIL_LINKED,
                {
                    "user_id": 42,
                    "email": "alice@example.test",
                    "first_link": False,
                    "reward_grant_id": 6,
                },
            )
            await events.emit(
                events.ACCOUNT_TELEGRAM_LINKED,
                {"user_id": 42, "telegram_id": 42, "first_link": False, "reward_grant_id": 7},
            )
        assert (
            notification_service.notify_account_email_linked.await_args.kwargs["reward_grant_id"]
            == 6
        )
        assert (
            notification_service.notify_account_telegram_linked.await_args.kwargs["reward_grant_id"]
            == 7
        )

    async def test_external_identity_link_event_includes_provider_and_source(self):
        notification_service = SimpleNamespace(
            notify_account_external_identity_linked=AsyncMock(),
        )
        ctx = _context(notification_service=notification_service)
        user = SimpleNamespace(
            telegram_id=42,
            email="primary@example.test",
            username="alice",
            first_name="Alice",
        )

        with patch.object(
            event_reactions.user_dal,
            "get_user_by_id",
            AsyncMock(return_value=user),
        ):
            register_core_reactions(ctx)
            await events.emit(
                events.ACCOUNT_EXTERNAL_IDENTITY_LINKED,
                {
                    "user_id": 42,
                    "provider": "google",
                    "link_source": "email_confirmation",
                    "email": "google@example.test",
                },
            )

        notification_service.notify_account_external_identity_linked.assert_awaited_once_with(
            user_id=42,
            reward_grant_id=None,
            provider="google",
            link_source="email_confirmation",
            email="google@example.test",
            telegram_id=42,
            username="alice",
            first_name="Alice",
        )

    async def test_payment_succeeded_event_notifies_and_invalidates(self):
        notification_service = SimpleNamespace(notify_payment_received=AsyncMock())
        ctx = _context(notification_service=notification_service)
        user = SimpleNamespace(username="alice", email="alice@example.test", telegram_id=123456)
        payment = SimpleNamespace(
            amount=120,
            currency="RUB",
            provider="yookassa",
            sale_mode="premium_topup@standard",
            tariff_key="standard",
            promo_code_id=17,
            promo_code_used=SimpleNamespace(code="AGATA", archived_code=None),
            checkout_discount_amount=28,
        )

        with (
            patch.object(event_reactions.user_dal, "get_user_by_id", AsyncMock(return_value=user)),
            patch.object(
                event_reactions.payment_dal,
                "get_payment_by_db_id",
                AsyncMock(return_value=payment),
            ),
            patch.object(
                event_reactions,
                "invalidate_webapp_user_caches",
                AsyncMock(),
            ) as invalidate,
        ):
            register_core_reactions(ctx)
            await events.emit(
                events.PAYMENT_SUCCEEDED,
                {
                    "user_id": 42,
                    "payment_db_id": 5,
                    "notification_provider": "wata",
                    "amount": 120,
                    "currency": "RUB",
                    "sale_mode": "premium_topup@standard",
                    "tariff_key": "standard",
                    "traffic_gb": 10,
                },
            )

        notification_service.notify_payment_received.assert_awaited_once_with(
            user_id=42,
            amount=120.0,
            currency="RUB",
            months=0,
            traffic_gb=10.0,
            payment_provider="wata",
            username="alice",
            email="alice@example.test",
            telegram_id=123456,
            traffic_is_premium=True,
            tariff_key="standard",
            purchased_hwid_devices=None,
            purchases=ANY,
            promo_code="AGATA",
            discount_amount=28.0,
        )
        invalidate.assert_awaited_once_with(ctx.settings, 42, include_devices=True)

    async def test_balance_topup_event_passes_log_context(self):
        notification_service = SimpleNamespace(notify_payment_received=AsyncMock())
        ctx = _context(notification_service=notification_service)
        user = SimpleNamespace(username="alice", email="alice@example.test")
        payment = SimpleNamespace(
            payment_id=91,
            amount=750,
            currency="RUB",
            provider="qa",
            sale_mode="balance_topup",
            tariff_key=None,
        )

        with (
            patch.object(event_reactions.user_dal, "get_user_by_id", AsyncMock(return_value=user)),
            patch.object(
                event_reactions.payment_dal,
                "get_payment_by_db_id",
                AsyncMock(return_value=payment),
            ),
            patch.object(event_reactions, "invalidate_webapp_user_caches", AsyncMock()),
        ):
            register_core_reactions(ctx)
            await events.emit(
                events.PAYMENT_SUCCEEDED,
                {
                    "user_id": 42,
                    "payment_db_id": 91,
                    "notification_provider": "QA",
                    "amount": 750,
                    "currency": "RUB",
                    "sale_mode": "balance_topup",
                },
            )

        notification_service.notify_payment_received.assert_awaited_once_with(
            user_id=42,
            amount=750.0,
            currency="RUB",
            months=0,
            traffic_gb=None,
            payment_provider="QA",
            username="alice",
            email="alice@example.test",
            traffic_is_premium=False,
            tariff_key=None,
            purchased_hwid_devices=None,
            purchases=ANY,
            sale_mode="balance_topup",
            payment_id=91,
        )

    async def test_subscription_event_passes_frozen_checkout_to_payment_log(self):
        notification_service = SimpleNamespace(notify_payment_received=AsyncMock())
        ctx = _context(notification_service=notification_service)
        bundle = '{"version":2,"items":[{"kind":"devices","extra_units":2}]}'
        payment = SimpleNamespace(
            amount=180,
            currency="RUB",
            provider="wata",
            sale_mode="subscription@standard",
            tariff_key="standard",
            subscription_duration_months=3,
            checkout_bundle_snapshot=bundle,
        )
        with (
            patch.object(event_reactions.user_dal, "get_user_by_id", AsyncMock(return_value=None)),
            patch.object(
                event_reactions.payment_dal, "get_payment_by_db_id", AsyncMock(return_value=payment)
            ),
            patch.object(event_reactions, "invalidate_webapp_user_caches", AsyncMock()),
        ):
            register_core_reactions(ctx)
            await events.emit(events.PAYMENT_SUCCEEDED, {"user_id": 42, "payment_db_id": 5})
        kwargs = notification_service.notify_payment_received.await_args.kwargs
        self.assertEqual(kwargs["checkout_bundle_snapshot"], bundle)
        self.assertEqual(kwargs["months"], 3)
        self.assertEqual(kwargs["tariff_key"], "standard")

    async def test_payment_success_silences_older_failure_notifications(self):
        notification_service = SimpleNamespace(notify_payment_received=AsyncMock())
        ctx = _context(notification_service=notification_service)
        succeeded_at = datetime(2026, 8, 12, 9, 30, tzinfo=UTC)
        payment = SimpleNamespace(
            amount=120,
            currency="RUB",
            provider="pally",
            sale_mode="subscription@standard",
            tariff_key="standard",
            updated_at=succeeded_at,
            created_at=succeeded_at,
        )

        with (
            patch.object(
                event_reactions.user_dal,
                "get_user_by_id",
                AsyncMock(return_value=SimpleNamespace(username="alice", email=None)),
            ),
            patch.object(
                event_reactions.payment_dal,
                "get_payment_by_db_id",
                AsyncMock(return_value=payment),
            ),
            patch.object(
                event_reactions.payment_reconciliation_dal,
                "mark_user_failures_superseded_by_success",
                AsyncMock(return_value=2),
            ) as suppress_failures,
            patch.object(event_reactions, "invalidate_webapp_user_caches", AsyncMock()),
        ):
            register_core_reactions(ctx)
            await events.emit(
                events.PAYMENT_SUCCEEDED,
                {
                    "user_id": 42,
                    "payment_db_id": 5,
                    "amount": 120,
                    "currency": "RUB",
                    "sale_mode": "subscription@standard",
                    "tariff_key": "standard",
                },
            )

        suppress_failures.assert_awaited_once_with(
            ctx.session_factory.session,
            payment=payment,
            user_id=42,
            succeeded_at=succeeded_at,
        )
        ctx.session_factory.session.commit.assert_awaited_once()

    async def test_payment_succeeded_event_dedupes_log_notification_by_payment_id(self):
        notification_service = SimpleNamespace(notify_payment_received=AsyncMock())
        ctx = _context(notification_service=notification_service)
        user = SimpleNamespace(username="alice", email="alice@example.test")
        payment = SimpleNamespace(
            amount=120,
            currency="RUB",
            provider="yookassa",
            sale_mode="subscription@standard",
            tariff_key="standard",
            subscription_duration_months=1,
        )
        payload = {
            "user_id": 42,
            "payment_db_id": 5,
            "notification_provider": "yookassa",
            "amount": 120,
            "currency": "RUB",
            "sale_mode": "subscription@standard",
            "tariff_key": "standard",
            "months": 1,
        }

        with (
            patch.object(event_reactions.user_dal, "get_user_by_id", AsyncMock(return_value=user)),
            patch.object(
                event_reactions.payment_dal,
                "get_payment_by_db_id",
                AsyncMock(return_value=payment),
            ),
            patch.object(
                event_reactions,
                "invalidate_webapp_user_caches",
                AsyncMock(),
            ) as invalidate,
        ):
            register_core_reactions(ctx)
            await events.emit(events.PAYMENT_SUCCEEDED, payload)
            await events.emit(events.PAYMENT_SUCCEEDED, payload)

        notification_service.notify_payment_received.assert_awaited_once()
        self.assertEqual(invalidate.await_count, 2)

    async def test_payment_succeeded_event_uses_redis_dedupe_for_log_notification(self):
        notification_service = SimpleNamespace(notify_payment_received=AsyncMock())
        ctx = _context(notification_service=notification_service)
        user = SimpleNamespace(username="alice", email="alice@example.test")
        payment = SimpleNamespace(
            amount=120,
            currency="RUB",
            provider="yookassa",
            sale_mode="subscription@standard",
            tariff_key="standard",
            subscription_duration_months=1,
        )
        payload = {
            "user_id": 42,
            "payment_db_id": 5,
            "notification_provider": "yookassa",
            "amount": 120,
            "currency": "RUB",
            "sale_mode": "subscription@standard",
            "tariff_key": "standard",
            "months": 1,
        }
        redis = SimpleNamespace(set=AsyncMock(side_effect=[True, False]))

        with (
            patch.object(payment_notification_claims, "get_redis", AsyncMock(return_value=redis)),
            patch.object(event_reactions.user_dal, "get_user_by_id", AsyncMock(return_value=user)),
            patch.object(
                event_reactions.payment_dal,
                "get_payment_by_db_id",
                AsyncMock(return_value=payment),
            ),
            patch.object(event_reactions, "invalidate_webapp_user_caches", AsyncMock()),
        ):
            register_core_reactions(ctx)
            await events.emit(events.PAYMENT_SUCCEEDED, payload)
            await events.emit(events.PAYMENT_SUCCEEDED, payload)

        notification_service.notify_payment_received.assert_awaited_once()
        self.assertEqual(redis.set.await_count, 2)

    async def test_payment_succeeded_event_falls_back_to_payment_purchase_units(self):
        notification_service = SimpleNamespace(notify_payment_received=AsyncMock())
        ctx = _context(notification_service=notification_service)
        user = SimpleNamespace(username="alice", email="alice@example.test")
        payment = SimpleNamespace(
            payment_id=5,
            amount=120.0,
            currency="RUB",
            subscription_duration_months=None,
            purchased_gb=12.5,
            purchased_hwid_devices=None,
            provider="wata",
            sale_mode="topup@standard",
            tariff_key="standard",
        )

        with (
            patch.object(event_reactions.user_dal, "get_user_by_id", AsyncMock(return_value=user)),
            patch.object(
                event_reactions.payment_dal,
                "get_payment_by_db_id",
                AsyncMock(return_value=payment),
            ),
            patch.object(event_reactions, "invalidate_webapp_user_caches", AsyncMock()),
        ):
            register_core_reactions(ctx)
            await events.emit(
                events.PAYMENT_SUCCEEDED,
                {
                    "user_id": 42,
                    "payment_db_id": 5,
                    "notification_provider": "wata",
                    "amount": 120,
                    "currency": "RUB",
                    "sale_mode": "topup@standard",
                    "tariff_key": "standard",
                },
            )

        notification_service.notify_payment_received.assert_awaited_once_with(
            user_id=42,
            amount=120.0,
            currency="RUB",
            months=0,
            traffic_gb=12.5,
            payment_provider="wata",
            username="alice",
            email="alice@example.test",
            traffic_is_premium=False,
            tariff_key="standard",
            purchased_hwid_devices=None,
            purchases=ANY,
        )

    async def test_payment_succeeded_event_passes_hwid_purchase_units_from_payment(self):
        notification_service = SimpleNamespace(notify_payment_received=AsyncMock())
        ctx = _context(notification_service=notification_service)
        user = SimpleNamespace(username="alice", email="alice@example.test")
        payment = SimpleNamespace(
            payment_id=5,
            amount=80.0,
            currency="RUB",
            subscription_duration_months=None,
            purchased_gb=None,
            purchased_hwid_devices=2,
            provider="yookassa",
            sale_mode="hwid_devices@standard",
            tariff_key="standard",
        )

        with (
            patch.object(event_reactions.user_dal, "get_user_by_id", AsyncMock(return_value=user)),
            patch.object(
                event_reactions.payment_dal,
                "get_payment_by_db_id",
                AsyncMock(return_value=payment),
            ),
            patch.object(event_reactions, "invalidate_webapp_user_caches", AsyncMock()),
        ):
            register_core_reactions(ctx)
            await events.emit(
                events.PAYMENT_SUCCEEDED,
                {
                    "user_id": 42,
                    "payment_db_id": 5,
                    "notification_provider": "yookassa",
                    "amount": 80,
                    "currency": "RUB",
                    "sale_mode": "hwid_devices@standard",
                    "tariff_key": "standard",
                },
            )

        notification_service.notify_payment_received.assert_awaited_once_with(
            user_id=42,
            amount=80.0,
            currency="RUB",
            months=0,
            traffic_gb=None,
            payment_provider="yookassa",
            username="alice",
            email="alice@example.test",
            traffic_is_premium=False,
            tariff_key="standard",
            purchased_hwid_devices=2,
            purchases=ANY,
        )

    async def test_subscription_payment_succeeded_event_includes_hwid_renewal_units(self):
        notification_service = SimpleNamespace(notify_payment_received=AsyncMock())
        ctx = _context(notification_service=notification_service)
        user = SimpleNamespace(username="alice", email="alice@example.test")
        payment = SimpleNamespace(
            payment_id=5,
            amount=180.0,
            currency="RUB",
            subscription_duration_months=1,
            purchased_gb=None,
            purchased_hwid_devices=1,
            provider="wata",
            sale_mode="subscription@standard",
            tariff_key="standard",
        )

        with (
            patch.object(event_reactions.user_dal, "get_user_by_id", AsyncMock(return_value=user)),
            patch.object(
                event_reactions.payment_dal,
                "get_payment_by_db_id",
                AsyncMock(return_value=payment),
            ),
            patch.object(event_reactions, "invalidate_webapp_user_caches", AsyncMock()),
        ):
            register_core_reactions(ctx)
            await events.emit(
                events.PAYMENT_SUCCEEDED,
                {
                    "user_id": 42,
                    "payment_db_id": 5,
                    "notification_provider": "wata",
                    "amount": 180,
                    "currency": "RUB",
                    "sale_mode": "subscription@standard",
                    "tariff_key": "standard",
                    "months": "1.0",
                },
            )

        notification_service.notify_payment_received.assert_awaited_once_with(
            user_id=42,
            amount=180.0,
            currency="RUB",
            months=1,
            traffic_gb=None,
            payment_provider="wata",
            username="alice",
            email="alice@example.test",
            traffic_is_premium=False,
            tariff_key="standard",
            purchased_hwid_devices=1,
            purchases=ANY,
        )

    async def test_payment_canceled_event_notifies_user_and_email(self):
        bot = SimpleNamespace(send_message=AsyncMock())
        email = AsyncMock()
        invalidate = AsyncMock()
        ctx = _context(bot=bot)
        user = SimpleNamespace(language_code="ru", email="alice@example.test", telegram_id=42)

        with (
            patch.object(event_reactions.user_dal, "get_user_by_id", AsyncMock(return_value=user)),
            patch.object(event_reactions, "send_user_notification_email", email),
            patch.object(event_reactions, "invalidate_webapp_user_caches", invalidate),
        ):
            register_core_reactions(ctx)
            await events.emit(
                events.PAYMENT_CANCELED,
                {"user_id": 42, "message_key": "payment_failed"},
            )

        bot.send_message.assert_awaited_once_with(42, "payment_failed")
        invalidate.assert_awaited_once_with(ctx.settings, 42, include_devices=False)
        email.assert_awaited_once_with(
            settings=ctx.settings,
            i18n=ctx.i18n,
            user=user,
            subject_key="email_payment_failed_subject",
            message_text="payment_failed",
            dashboard_url="https://mini.example.test",
        )

    async def test_payment_canceled_event_dedupes_notification_by_payment_id(self):
        bot = SimpleNamespace(send_message=AsyncMock())
        email = AsyncMock()
        ctx = _context(bot=bot)
        user = SimpleNamespace(language_code="en", email="alice@example.test", telegram_id=42)
        payment = SimpleNamespace(payment_id=12, user_id=42, status="failed")
        payload = {
            "user_id": 42,
            "payment_db_id": 12,
            "message_key": "payment_failed",
        }

        with (
            patch.object(event_reactions.user_dal, "get_user_by_id", AsyncMock(return_value=user)),
            patch.object(
                event_reactions.payment_dal,
                "get_payment_by_db_id",
                AsyncMock(return_value=payment),
            ),
            patch.object(event_reactions, "send_user_notification_email", email),
        ):
            register_core_reactions(ctx)
            await events.emit(events.PAYMENT_CANCELED, payload)
            await events.emit(events.PAYMENT_CANCELED, payload)

        bot.send_message.assert_awaited_once()
        email.assert_awaited_once()

    async def test_payment_canceled_event_uses_redis_dedupe_by_payment_id(self):
        bot = SimpleNamespace(send_message=AsyncMock())
        email = AsyncMock()
        ctx = _context(bot=bot)
        user = SimpleNamespace(language_code="en", email="alice@example.test", telegram_id=42)
        payment = SimpleNamespace(payment_id=12, user_id=42, status="failed")
        payload = {
            "user_id": 42,
            "payment_db_id": 12,
            "message_key": "payment_failed",
        }
        redis = SimpleNamespace(set=AsyncMock(side_effect=[True, False]))

        with (
            patch.object(payment_notification_claims, "get_redis", AsyncMock(return_value=redis)),
            patch.object(event_reactions.user_dal, "get_user_by_id", AsyncMock(return_value=user)),
            patch.object(
                event_reactions.payment_dal,
                "get_payment_by_db_id",
                AsyncMock(return_value=payment),
            ),
            patch.object(event_reactions, "send_user_notification_email", email),
        ):
            register_core_reactions(ctx)
            await events.emit(events.PAYMENT_CANCELED, payload)
            await events.emit(events.PAYMENT_CANCELED, payload)

        bot.send_message.assert_awaited_once()
        email.assert_awaited_once()
        self.assertEqual(redis.set.await_count, 2)
        self.assertIn(
            "payment-failure-notification",
            redis.set.await_args_list[0].args[0],
        )

    async def test_email_only_failure_is_retried_without_fake_delivery(self):
        ctx = _context()
        payment = SimpleNamespace(payment_id=42, user_id=42, status="failed")
        user = SimpleNamespace(telegram_id=None, language_code="en", email="alice@example.test")
        payload = {"user_id": 42, "payment_db_id": 42}
        with (
            patch.object(
                event_reactions,
                "user_notification_delivery_plan",
                return_value=SimpleNamespace(telegram=False, email=True),
            ),
            patch.object(event_reactions.user_dal, "get_user_by_id", AsyncMock(return_value=user)),
            patch.object(
                event_reactions.payment_dal, "get_payment_by_db_id", AsyncMock(return_value=payment)
            ),
            patch.object(
                event_reactions,
                "send_user_notification_email",
                AsyncMock(side_effect=[False, True]),
            ) as email,
            patch.object(
                event_reactions.payment_reconciliation_dal,
                "defer_failure_notification",
                AsyncMock(),
            ) as defer,
            patch.object(
                event_reactions, "_mark_payment_failure_notification_sent", AsyncMock()
            ) as mark,
            patch.object(payment_notification_claims, "get_redis", AsyncMock(return_value=None)),
        ):
            register_core_reactions(ctx)
            await events.emit(events.PAYMENT_CANCELED, payload)
            mark.assert_not_awaited()
            defer.assert_awaited_once()
            await events.emit(events.PAYMENT_CANCELED, payload)
            mark.assert_awaited_once_with(ctx, 42)
            self.assertEqual(email.await_count, 2)
            ctx.bot.send_message.assert_not_awaited()

    async def test_payment_canceled_event_releases_claim_when_telegram_delivery_fails(self):
        bot = SimpleNamespace(
            send_message=AsyncMock(side_effect=[RuntimeError("telegram unavailable"), None])
        )
        email = AsyncMock()
        ctx = _context(bot=bot)
        user = SimpleNamespace(language_code="en", email="alice@example.test", telegram_id=42)
        payment = SimpleNamespace(payment_id=13, user_id=42, status="failed")
        payload = {
            "user_id": 42,
            "payment_db_id": 13,
            "message_key": "payment_failed",
        }
        redis = SimpleNamespace(
            set=AsyncMock(side_effect=[True, True]),
            delete=AsyncMock(return_value=1),
        )

        with (
            patch.object(payment_notification_claims, "get_redis", AsyncMock(return_value=redis)),
            patch.object(event_reactions.user_dal, "get_user_by_id", AsyncMock(return_value=user)),
            patch.object(
                event_reactions.payment_dal,
                "get_payment_by_db_id",
                AsyncMock(return_value=payment),
            ),
            patch.object(event_reactions, "send_user_notification_email", email),
            patch.object(
                event_reactions,
                "_mark_payment_failure_notification_sent",
                AsyncMock(),
            ) as mark_sent,
        ):
            register_core_reactions(ctx)
            await events.emit(events.PAYMENT_CANCELED, payload)
            await events.emit(events.PAYMENT_CANCELED, payload)

        self.assertEqual(bot.send_message.await_count, 2)
        redis.delete.assert_awaited_once()
        self.assertEqual(email.await_count, 2)
        mark_sent.assert_awaited_once_with(ctx, 13)

    async def test_payment_canceled_event_logs_blocked_user_without_traceback(self):
        error = TelegramForbiddenError(
            method=SendMessage(chat_id=42, text="payment failed"),
            message="Forbidden: bot was blocked by the user",
        )
        bot = SimpleNamespace(send_message=AsyncMock(side_effect=error))
        ctx = _context(bot=bot)
        user = SimpleNamespace(language_code="en", email="alice@example.test", telegram_id=42)
        payment = SimpleNamespace(payment_id=13, user_id=42, status="failed")
        payload = {"user_id": 42, "payment_db_id": 13, "message_key": "payment_failed"}

        with (
            patch.object(payment_notification_claims, "get_redis", AsyncMock(return_value=None)),
            patch.object(event_reactions.user_dal, "get_user_by_id", AsyncMock(return_value=user)),
            patch.object(
                event_reactions.payment_dal,
                "get_payment_by_db_id",
                AsyncMock(return_value=payment),
            ),
            patch.object(
                event_reactions, "send_user_notification_email", AsyncMock(return_value=True)
            ),
            patch.object(
                event_reactions,
                "record_telegram_notification_failure",
                AsyncMock(return_value="blocked"),
            ) as record_failure,
            patch.object(
                event_reactions,
                "_mark_payment_failure_notification_sent",
                AsyncMock(),
            ),
            self.assertLogs("bot.services.event_reactions", level="INFO") as logs,
        ):
            register_core_reactions(ctx)
            await events.emit(events.PAYMENT_CANCELED, payload)

        record_failure.assert_awaited_once()
        assert record_failure.await_args is not None
        self.assertEqual(record_failure.await_args.args, (ctx.session_factory, 42, error))
        self.assertEqual(record_failure.await_args.kwargs["telegram_id"], 42)
        self.assertIsNotNone(record_failure.await_args.kwargs["attempted_at"])
        rendered_logs = "\n".join(logs.output)
        self.assertIn("user_id=42 notification=canceled_payment status=blocked", rendered_logs)
        self.assertNotIn("Traceback", rendered_logs)

    async def test_payment_canceled_event_includes_attempt_details(self):
        templates = {
            "payment_failed": "payment failed",
            "payment_failed_with_details": "{message}\n\nDetails:\n{details}",
            "payment_failed_detail_item": "- {item}",
            "payment_failed_detail_subscription_with_tariff": "{tariff} for {months} months",
            "payment_failed_detail_purchase_hwid_devices": "{count} extra devices",
            "payment_failed_detail_amount": "- Amount: {amount} {currency}",
            "payment_failed_detail_provider": "- Provider: {provider}",
            "payment_failed_detail_payment_id": "- Payment ID: {payment_id}",
        }
        bot = SimpleNamespace(send_message=AsyncMock())
        email = AsyncMock()
        ctx = _context_with_i18n(_TemplateI18n(templates), bot=bot)
        ctx.settings.tariffs_config = SimpleNamespace(
            require=lambda _key: SimpleNamespace(name=lambda _language: "Standard")
        )
        user = SimpleNamespace(language_code="en", email="alice@example.test", telegram_id=42)
        payment = SimpleNamespace(
            payment_id=42,
            user_id=42,
            status="failed",
            amount=1500.0,
            currency="RUB",
            provider="platega",
            sale_mode="subscription@standard",
            tariff_key="standard",
            subscription_duration_months=3,
            purchased_hwid_devices=2,
            created_at=datetime(2026, 1, 9, 12, 0, tzinfo=UTC),
        )

        with (
            patch.object(event_reactions.user_dal, "get_user_by_id", AsyncMock(return_value=user)),
            patch.object(
                event_reactions.payment_dal,
                "get_payment_by_db_id",
                AsyncMock(return_value=payment),
            ),
            patch.object(
                event_reactions.payment_dal,
                "get_user_succeeded_payments_after",
                AsyncMock(return_value=[]),
            ),
            patch.object(event_reactions, "send_user_notification_email", email),
        ):
            register_core_reactions(ctx)
            await events.emit(
                events.PAYMENT_CANCELED,
                {
                    "user_id": 42,
                    "payment_db_id": 42,
                    "provider": "platega",
                    "message_key": "payment_failed",
                },
            )

        expected = (
            "payment failed\n\n"
            "Details:\n"
            "- Standard for 3 months\n"
            "- 2 extra devices\n"
            "- Amount: 1500 RUB\n"
            "- Provider: Platega (platega)\n"
            "- Payment ID: 42"
        )
        bot.send_message.assert_awaited_once_with(42, expected)
        email.assert_awaited_once_with(
            settings=ctx.settings,
            i18n=ctx.i18n,
            user=user,
            subject_key="email_payment_failed_subject",
            message_text=expected,
            dashboard_url="https://mini.example.test",
        )

    async def test_payment_canceled_event_includes_traffic_attempt_details(self):
        templates = {
            "payment_failed": "payment failed",
            "payment_failed_with_details": "{message}\n\nDetails:\n{details}",
            "payment_failed_detail_item": "- {item}",
            "payment_failed_detail_purchase_traffic": "{gb} GB - {kind}",
            "payment_failed_traffic_kind_premium": "premium traffic",
            "payment_failed_detail_amount": "- Amount: {amount} {currency}",
            "payment_failed_detail_provider": "- Provider: {provider}",
            "payment_failed_detail_payment_id": "- Payment ID: {payment_id}",
        }
        bot = SimpleNamespace(send_message=AsyncMock())
        email = AsyncMock()
        ctx = _context_with_i18n(_TemplateI18n(templates), bot=bot)
        user = SimpleNamespace(language_code="en", email="alice@example.test", telegram_id=42)
        payment = SimpleNamespace(
            payment_id=43,
            user_id=42,
            status="failed",
            amount=250.5,
            currency="RUB",
            provider="platega",
            sale_mode="premium_topup@standard",
            tariff_key="standard",
            purchased_gb=10.0,
            created_at=datetime(2026, 1, 9, 12, 0, tzinfo=UTC),
        )

        with (
            patch.object(event_reactions.user_dal, "get_user_by_id", AsyncMock(return_value=user)),
            patch.object(
                event_reactions.payment_dal,
                "get_payment_by_db_id",
                AsyncMock(return_value=payment),
            ),
            patch.object(
                event_reactions.payment_dal,
                "get_user_succeeded_payments_after",
                AsyncMock(return_value=[]),
            ),
            patch.object(event_reactions, "send_user_notification_email", email),
        ):
            register_core_reactions(ctx)
            await events.emit(
                events.PAYMENT_CANCELED,
                {
                    "user_id": 42,
                    "payment_db_id": 43,
                    "provider": "platega",
                    "message_key": "payment_failed",
                },
            )

        expected = (
            "payment failed\n\n"
            "Details:\n"
            "- 10 GB - premium traffic\n"
            "- Amount: 250.5 RUB\n"
            "- Provider: Platega (platega)\n"
            "- Payment ID: 43"
        )
        bot.send_message.assert_awaited_once_with(42, expected)
        email.assert_awaited_once()

    async def test_payment_canceled_event_skips_stale_platega_failure_after_later_success(self):
        bot = SimpleNamespace(send_message=AsyncMock())
        email = AsyncMock()
        ctx = _context(bot=bot)
        created_at = datetime(2026, 1, 9, 9, 0, tzinfo=UTC)
        canceled_payment = SimpleNamespace(
            payment_id=10,
            user_id=42,
            status="canceled",
            provider="platega",
            created_at=created_at,
            updated_at=datetime(2026, 1, 9, 13, 0, tzinfo=UTC),
            sale_mode="subscription@standard",
            subscription_duration_months=1,
        )
        later_success = SimpleNamespace(
            payment_id=11,
            user_id=42,
            status="succeeded",
            provider="platega",
            created_at=datetime(2026, 1, 9, 9, 10, tzinfo=UTC),
            updated_at=datetime(2026, 1, 9, 9, 20, tzinfo=UTC),
            sale_mode="subscription@standard",
            subscription_duration_months=1,
        )

        with (
            patch.object(
                event_reactions.payment_dal,
                "get_payment_by_db_id",
                AsyncMock(return_value=canceled_payment),
            ),
            patch.object(
                event_reactions.payment_dal,
                "get_user_succeeded_payments_after",
                AsyncMock(return_value=[later_success]),
            ),
            patch.object(event_reactions, "send_user_notification_email", email),
        ):
            register_core_reactions(ctx)
            await events.emit(
                events.PAYMENT_CANCELED,
                {
                    "user_id": 42,
                    "payment_db_id": 10,
                    "provider": "platega",
                    "status": "canceled",
                    "message_key": "payment_failed",
                },
            )

        bot.send_message.assert_not_awaited()
        email.assert_not_awaited()

    async def test_payment_canceled_event_notifies_when_success_is_older(self):
        bot = SimpleNamespace(send_message=AsyncMock())
        email = AsyncMock()
        ctx = _context(bot=bot)
        user = SimpleNamespace(language_code="ru", email="alice@example.test", telegram_id=42)
        created_at = datetime(2026, 1, 9, 12, 0, tzinfo=UTC)
        canceled_payment = SimpleNamespace(
            payment_id=20,
            user_id=42,
            status="failed",
            provider="platega",
            created_at=created_at,
            updated_at=datetime(2026, 1, 9, 13, 0, tzinfo=UTC),
        )
        older_success = SimpleNamespace(
            payment_id=19,
            user_id=42,
            status="succeeded",
            provider="platega",
            created_at=datetime(2026, 1, 8, 10, 0, tzinfo=UTC),
            updated_at=datetime(2026, 1, 8, 10, 5, tzinfo=UTC),
        )

        with (
            patch.object(event_reactions.user_dal, "get_user_by_id", AsyncMock(return_value=user)),
            patch.object(
                event_reactions.payment_dal,
                "get_payment_by_db_id",
                AsyncMock(return_value=canceled_payment),
            ),
            patch.object(
                event_reactions.payment_dal,
                "get_user_succeeded_payments_after",
                AsyncMock(return_value=[older_success]),
            ),
            patch.object(event_reactions, "send_user_notification_email", email),
        ):
            register_core_reactions(ctx)
            await events.emit(
                events.PAYMENT_CANCELED,
                {"user_id": 42, "payment_db_id": 20, "message_key": "payment_failed"},
            )

        bot.send_message.assert_awaited_once_with(42, "payment_failed_with_details")
        email.assert_awaited_once()

    async def test_payment_canceled_event_skips_when_payment_already_succeeded(self):
        bot = SimpleNamespace(send_message=AsyncMock())
        email = AsyncMock()
        ctx = _context(bot=bot)
        payment = SimpleNamespace(
            payment_id=30,
            user_id=42,
            promo_code_id=5,
            status="succeeded",
            provider="platega",
            created_at=datetime(2026, 1, 9, 12, 0, tzinfo=UTC),
        )

        with (
            patch.object(
                event_reactions.payment_dal,
                "get_payment_by_db_id",
                AsyncMock(return_value=payment),
            ),
            patch.object(
                event_reactions.payment_dal,
                "get_user_succeeded_payments_after",
                AsyncMock(side_effect=AssertionError("already succeeded must not query history")),
            ),
            patch.object(event_reactions, "send_user_notification_email", email),
            patch(
                "db.dal.promo_code_dal.release_promo_activation",
                AsyncMock(),
            ) as release_promo,
        ):
            register_core_reactions(ctx)
            await events.emit(
                events.PAYMENT_CANCELED,
                {"user_id": 42, "payment_db_id": 30, "message_key": "payment_failed"},
            )

        bot.send_message.assert_not_awaited()
        email.assert_not_awaited()
        release_promo.assert_not_awaited()

    async def test_referral_bonus_event_notifies_inviter(self):
        bot = SimpleNamespace(send_message=AsyncMock())
        email = AsyncMock()
        ctx = _context(bot=bot)
        inviter = SimpleNamespace(language_code="en", email="inviter@example.test", telegram_id=42)
        end_date = datetime(2026, 1, 9, tzinfo=UTC)

        with (
            patch.object(
                event_reactions.user_dal,
                "get_user_by_id",
                AsyncMock(return_value=inviter),
            ),
            patch.object(event_reactions, "send_user_notification_email", email),
        ):
            register_core_reactions(ctx)
            await events.emit(
                events.REFERRAL_BONUS_GRANTED,
                {
                    "referee_user_id": 43,
                    "referee_name": "Bob",
                    "inviter_bonus_applied": True,
                    "inviter_user_id": 42,
                    "inviter_bonus_days": 7,
                    "inviter_bonus_end_date": end_date.isoformat(),
                    "inviter_bonus_kind": "new_sub",
                },
            )

        bot.send_message.assert_awaited_once_with(
            42,
            "referral_bonus_inviter_notification_new_sub",
        )
        email.assert_awaited_once_with(
            settings=ctx.settings,
            i18n=ctx.i18n,
            user=inviter,
            subject_key="email_referral_bonus_subject",
            message_text="referral_bonus_inviter_notification_new_sub",
            dashboard_url="https://mini.example.test",
        )

    async def test_account_merged_event_notifies_admin_and_optional_email(self):
        final_end_date = datetime(2026, 1, 9, 3, 4, tzinfo=UTC)
        notification_service = SimpleNamespace(notify_account_merged=AsyncMock())
        email_service = SimpleNamespace(send_rendered_email=AsyncMock())
        ctx = _context(
            notification_service=notification_service,
            email_auth_service=email_service,
        )

        with patch.object(
            event_reactions,
            "render_account_merged",
            return_value=SimpleNamespace(subject="subject", html="html", text="text"),
        ):
            register_core_reactions(ctx)
            await events.emit(
                events.ACCOUNT_MERGED,
                {
                    "source_user_id": -100,
                    "target_user_id": 42,
                    "reason": "panel_sync",
                },
            )
            await events.emit(
                events.ACCOUNT_MERGED,
                {
                    "source_user_id": -100,
                    "target_user_id": 42,
                    "reason": "telegram_link",
                    "send_user_email": True,
                    "email": "alice@example.test",
                    "telegram_id": 42,
                    "username": "alice",
                    "first_name": "Alice",
                    "source_panel_user_uuid": "source-panel",
                    "target_panel_user_uuid": "target-panel",
                    "language": "en",
                    "final_end_date": final_end_date.isoformat(),
                },
            )

        notification_service.notify_account_merged.assert_awaited_once_with(
            primary_user_id=42,
            removed_user_id=-100,
            email="alice@example.test",
            telegram_id=42,
            username="alice",
            first_name="Alice",
            final_end_date_text="2026-01-09 06:04 MSK",
            primary_panel_user_uuid="target-panel",
            source_panel_user_uuid="source-panel",
            reason="telegram_link",
            provider=None,
        )
        email_service.send_rendered_email.assert_awaited_once()

    async def test_confirmed_account_merges_notify_admin_with_source(self):
        notification_service = SimpleNamespace(notify_account_merged=AsyncMock())
        email_service = SimpleNamespace(send_rendered_email=AsyncMock())
        ctx = _context(
            notification_service=notification_service,
            email_auth_service=email_service,
        )

        with patch.object(
            event_reactions,
            "render_account_merged",
            return_value=SimpleNamespace(subject="subject", html="html", text="text"),
        ):
            register_core_reactions(ctx)
            for reason, provider in (
                ("google_verified_email_link", "google"),
                ("explicit_google_merge", "google"),
                ("explicit_yandex_merge", "yandex"),
                ("explicit_discord_merge", "discord"),
                ("explicit_telegram_merge", None),
                ("explicit_email_merge", None),
                ("admin_manual_merge:123", None),
            ):
                with self.subTest(reason=reason):
                    notification_service.notify_account_merged.reset_mock()
                    email_service.send_rendered_email.reset_mock()
                    await events.emit(
                        events.ACCOUNT_MERGED,
                        {
                            "source_user_id": -100,
                            "target_user_id": 42,
                            "reason": reason,
                            "send_user_email": True,
                            "email": "alice@example.test",
                            "telegram_id": 42,
                            "username": "alice",
                            "first_name": "Alice",
                            "language": "en",
                        },
                    )

                    notification_service.notify_account_merged.assert_awaited_once_with(
                        primary_user_id=42,
                        removed_user_id=-100,
                        email="alice@example.test",
                        telegram_id=42,
                        username="alice",
                        first_name="Alice",
                        final_end_date_text="",
                        primary_panel_user_uuid=None,
                        source_panel_user_uuid=None,
                        reason=reason.partition(":")[0],
                        provider=provider,
                    )
                    email_service.send_rendered_email.assert_awaited_once()

    async def test_partner_application_events_notify_admin_and_user(self):
        user = SimpleNamespace(user_id=42)
        notification_service = SimpleNamespace(
            notify_partner_application_submitted=AsyncMock(),
            notify_partner_application_decided=AsyncMock(),
        )
        ctx = _context(notification_service=notification_service)
        submitted_at = datetime(2026, 8, 9, 10, 0, tzinfo=UTC)
        decided_at = datetime(2026, 8, 9, 10, 5, tzinfo=UTC)

        with patch.object(
            event_reactions.user_dal,
            "get_user_by_id",
            AsyncMock(return_value=user),
        ):
            register_core_reactions(ctx)
            await events.emit(
                events.PARTNER_APPLICATION_SUBMITTED,
                {
                    "application_id": 17,
                    "user_id": 42,
                    "status": "pending",
                    "submitted_at": submitted_at.isoformat(),
                },
            )
            await events.emit(
                events.PARTNER_APPLICATION_DECIDED,
                {
                    "application_id": 17,
                    "partner_id": 8,
                    "user_id": 42,
                    "status": "approved",
                    "decided_at": decided_at.isoformat(),
                },
            )

        notification_service.notify_partner_application_submitted.assert_awaited_once_with(
            application_id=17,
            user=user,
            submitted_at=submitted_at,
        )
        notification_service.notify_partner_application_decided.assert_awaited_once_with(
            application_id=17,
            user=user,
            status="approved",
            decided_at=decided_at,
        )

    async def test_partner_profile_and_withdrawal_events_notify_user_and_log(self):
        user = SimpleNamespace(user_id=42)
        notification_service = SimpleNamespace(
            notify_partner_profile_status_changed=AsyncMock(),
            notify_partner_withdrawal_requested=AsyncMock(),
            notify_partner_withdrawal_status_changed=AsyncMock(),
        )
        ctx = _context(notification_service=notification_service)
        changed_at = datetime(2026, 8, 9, 11, 0, tzinfo=UTC)

        with patch.object(
            event_reactions.user_dal,
            "get_user_by_id",
            AsyncMock(return_value=user),
        ):
            register_core_reactions(ctx)
            await events.emit(
                events.PARTNER_STATUS_CHANGED,
                {
                    "partner_id": 8,
                    "user_id": 42,
                    "old_status": "paused",
                    "status": "active",
                    "changed_at": changed_at.isoformat(),
                },
            )
            await events.emit(
                events.PARTNER_WITHDRAWAL_REQUESTED,
                {
                    "partner_id": 8,
                    "user_id": 42,
                    "withdrawal_id": 23,
                    "status": "requested",
                    "currency": "RUB",
                    "currency_scale": 2,
                    "amount_minor": 125_050,
                    "requested_at": changed_at.isoformat(),
                },
            )
            await events.emit(
                events.PARTNER_WITHDRAWAL_STATUS_CHANGED,
                {
                    "partner_id": 8,
                    "user_id": 42,
                    "withdrawal_id": 23,
                    "old_status": "requested",
                    "status": "paid",
                    "status_version": 2,
                    "currency": "RUB",
                    "currency_scale": 2,
                    "amount_minor": 125_050,
                    "settlement_amount": "16.75 TON",
                    "external_reference": "https://tonviewer.com/transaction/abc123",
                    "changed_at": changed_at.isoformat(),
                },
            )

        notification_service.notify_partner_profile_status_changed.assert_awaited_once_with(
            partner_id=8,
            user=user,
            old_status="paused",
            status="active",
            changed_at=changed_at,
        )
        notification_service.notify_partner_withdrawal_requested.assert_awaited_once_with(
            withdrawal_id=23,
            user=user,
            amount_minor=125_050,
            currency="RUB",
            currency_scale=2,
            requested_at=changed_at,
        )
        notification_service.notify_partner_withdrawal_status_changed.assert_awaited_once_with(
            withdrawal_id=23,
            user=user,
            status="paid",
            amount_minor=125_050,
            currency="RUB",
            currency_scale=2,
            settlement_amount="16.75 TON",
            external_reference="https://tonviewer.com/transaction/abc123",
        )
