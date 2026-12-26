import json
from pathlib import Path
from types import SimpleNamespace
from typing import ClassVar
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, patch

from bot.infra.payment_events import PaymentPurchase
from bot.middlewares.i18n import JsonI18n
from bot.services.notification_service import NotificationService

LOCALES_PATH = str(Path(__file__).resolve().parents[2] / "locales")


class _I18n:
    messages: ClassVar[dict[str, str]] = {
        "log_open_profile_link": "Profile",
        "log_open_user_card_button": "User card",
        "log_user_id_line": "ID {value}",
        "log_user_username_line": "Username: {value}",
        "log_user_telegram_id_line": "Telegram ID: {value}",
        "log_user_email_line": "Email: {value}",
        "log_user_name_line": "Name: {value}",
        "log_payment_tariff_upgrade_received": (
            "Plan upgrade applied\n{user_display}\nAmount: {amount} {currency}\n"
            "{tariff_line}{purchase_summary_line}Provider: {payment_provider}\n"
            "Payment ID: {payment_id}\nTime: {timestamp}"
        ),
        "log_payment_received": (
            "{provider_emoji} Payment Received\n"
            "User: {user_display}\n"
            "Amount: {amount} {currency}\n"
            "Period: {months} mo.\n"
            "Provider: {payment_provider}\n"
            "Time: {timestamp}"
        ),
        "log_balance_topup_received": (
            "{provider_emoji} User balance topped up\n"
            "User: {user_display}\n"
            "Credited: {amount} {currency}\n"
            "Provider: {payment_provider}\n"
            "Payment ID: {payment_id}\n"
            "Time: {timestamp}"
        ),
        "log_payment_received_traffic": (
            "{provider_emoji} Payment Received (traffic top-up)\n"
            "User: {user_display}\n"
            "Amount: {amount} {currency}\n"
            "Purchase: {traffic_summary}\n"
            "{tariff_line}"
            "Provider: {payment_provider}\n"
            "Time: {timestamp}"
        ),
        "log_payment_received_with_purchases": (
            "{provider_emoji} Payment Received\n"
            "User: {user_display}\n"
            "Amount: {amount} {currency}\n"
            "{period_line}"
            "{purchase_summary_line}"
            "{tariff_line}"
            "Provider: {payment_provider}\n"
            "Time: {timestamp}"
        ),
        "log_payment_period_line": "Period: {months} mo.\n",
        "log_payment_purchase_summary_line": "Purchase: {summary}\n",
        "log_payment_traffic_purchase_line": "{gb} GB - {kind}",
        "log_payment_traffic_kind_regular": "regular traffic",
        "log_payment_traffic_kind_premium": "premium traffic",
        "log_payment_hwid_devices_purchase_line": "+{count} HWID devices",
        "log_payment_generic_purchase_line": "{amount} {unit} - {kind}",
        "log_payment_tariff_line": "Plan: {name}\n",
        "log_payment_transaction_id_line": "Transaction ID: {transaction_id}",
        "log_payment_promo_code_line": "Promo code: {promo_code}",
        "log_payment_discount_line": "Discount: {discount_amount} {currency}",
    }

    def gettext(self, _language, key, **kwargs):
        return self.messages.get(key, key).format(**kwargs)


def _service(*, mock_log_channel: bool = True) -> NotificationService:
    service = NotificationService(
        bot=SimpleNamespace(send_message=AsyncMock()),
        settings=SimpleNamespace(
            LOG_CHAT_ID=-100123,
            LOG_THREAD_ID=42,
            LOG_PAYMENTS=True,
            LOG_PAYMENTS_THREAD_ID=None,
            DEFAULT_LANGUAGE="en",
            DEFAULT_CURRENCY="RUB",
        ),
        i18n=_I18n(),
    )
    if mock_log_channel:
        service._send_to_log_channel = AsyncMock()
    return service


class PaymentLogNotificationTests(IsolatedAsyncioTestCase):
    async def test_checkout_logs_preserve_all_addons_prices_and_period_in_base_locales(self):
        for language in ("en", "ru"):
            for version in (1, 2, 3):
                for currency in ("RUB", "XTR"):
                    with self.subTest(language=language, version=version, currency=currency):
                        service = _service()
                        service.settings.DEFAULT_LANGUAGE = language
                        service.i18n = JsonI18n(LOCALES_PATH)
                        snapshot = {
                            "version": version,
                            "currency": currency,
                            "base_subscription_amount": 100,
                            "base_subscription_stars": 50,
                            "items": [
                                {
                                    "kind": "devices",
                                    "extra_units": 2,
                                    "total_units": 4,
                                    "amount": 40,
                                    "stars_amount": 20,
                                    "traffic_bonus_gb": 15,
                                },
                                {
                                    "kind": "traffic",
                                    "extra_units": 50,
                                    "total_units": 150,
                                    "amount": 30,
                                    "stars_amount": 15,
                                },
                                {
                                    "kind": "premium_traffic",
                                    "extra_units": 10,
                                    "total_units": 30,
                                    "amount": 20,
                                    "stars_amount": 10,
                                },
                            ],
                        }
                        await service.notify_payment_received(
                            user_id=42,
                            amount=95 if currency == "XTR" else 190,
                            currency=currency,
                            months=3 if version < 3 else 0,
                            duration_days=45 if version == 3 else None,
                            payment_provider="wata",
                            tariff_key="standard<&",
                            purchased_hwid_devices=2,
                            checkout_bundle_snapshot=json.dumps(snapshot),
                            purchases=(
                                PaymentPurchase(kind="hwid_devices", amount=2, unit="device"),
                                PaymentPurchase(kind="extra_seats", amount=3, unit="seat"),
                            ),
                        )
                        message = service._send_to_log_channel.await_args.args[0]
                        self.assertIn("standard&lt;&amp;", message)
                        self.assertIn("3 seat", message)
                        self.assertEqual(message.count("+2 HWID"), 1)
                        self.assertIn("4", message)
                        self.assertIn("15", message)
                        self.assertIn("45" if version == 3 else "3", message)
                        self.assertIn("150" if version >= 2 else "50", message)
                        self.assertIn("30" if version >= 2 else "10", message)
                        for price in (50, 20, 15, 10) if currency == "XTR" else (100, 40, 30, 20):
                            self.assertIn(f"{price} {currency}", message)
                        for required in (
                            ("Period:", "regular traffic", "premium traffic")
                            if language == "en"
                            else ("Период:", "основной", "премиум")
                        ):
                            self.assertIn(required, message)
                        self.assertNotIn("traffic top-up", message)
                        self.assertNotIn("докупка трафика", message)

    async def test_invalid_checkout_does_not_hide_legacy_purchases(self):
        service = _service()
        for snapshot in (
            "{",
            "[]",
            '{"version":99,"items":[]}',
            '{"version":2,"items":[null,{"kind":"devices","extra_units":"nan"}]}',
        ):
            with self.subTest(snapshot=snapshot):
                await service.notify_payment_received(
                    user_id=42,
                    amount=80,
                    currency="RUB",
                    months=0,
                    payment_provider="wata",
                    purchased_hwid_devices=2,
                    checkout_bundle_snapshot=snapshot,
                )
                self.assertIn("+2 HWID", service._send_to_log_channel.await_args.args[0])

    async def test_subscription_with_legacy_traffic_keeps_the_period(self):
        service = _service()
        await service.notify_payment_received(
            user_id=42,
            amount=120,
            currency="RUB",
            months=2,
            payment_provider="wata",
            traffic_gb=25,
            tariff_key="standard",
        )
        message = service._send_to_log_channel.await_args.args[0]
        self.assertIn("Period: 2 mo.", message)
        self.assertIn("25 GB - regular traffic", message)
        self.assertNotIn("traffic top-up", message)

    async def test_payment_topic_overrides_the_default_log_topic(self):
        for topic, expected in ((101, 101), (None, 42)):
            for queued in (True, False):
                with self.subTest(topic=topic, queued=queued):
                    service = _service(mock_log_channel=False)
                    service.settings.LOG_PAYMENTS_THREAD_ID = topic
                    queue = SimpleNamespace(send_message=AsyncMock()) if queued else None
                    with patch(
                        "bot.services.notification_service.get_queue_manager", return_value=queue
                    ):
                        await service.notify_payment_received(
                            user_id=42, amount=45, currency="RUB", months=1, payment_provider="wata"
                        )
                    sender = queue.send_message if queue else service.bot.send_message
                    sender.assert_awaited_once()
                    self.assertEqual(sender.await_args.kwargs["message_thread_id"], expected)

    async def test_tariff_upgrade_log_reports_operation_and_addons_without_period(self):
        service = _service()
        await service.notify_payment_received(
            user_id=42,
            amount=45,
            currency="RUB",
            months=0,
            payment_provider="wata",
            sale_mode="tariff_upgrade@standard",
            tariff_key="standard",
            payment_id=92,
            purchased_hwid_devices=2,
        )
        message = service._send_to_log_channel.await_args.args[0]
        self.assertIn("Plan upgrade applied", message)
        self.assertIn("Plan: standard", message)
        self.assertIn("+2 HWID devices", message)
        self.assertIn("Payment ID: 92", message)
        self.assertNotIn("Period:", message)

    async def test_wata_payment_log_uses_public_account_id(self):
        service = _service()
        public_id = "ms_" + "a" * 32

        await service.notify_payment_received(
            user_id=1000000000000,
            minishop_id=public_id,
            amount=190,
            currency="RUB",
            months=1,
            payment_provider="wata",
            email="user@example.test",
        )

        message = service._send_to_log_channel.await_args.args[0]
        self.assertIn(f"ID {public_id}", message)
        self.assertNotIn("1000000000000", message)
        self.assertIn("190 RUB", message)

    async def test_payment_log_includes_promo_code_and_actual_discount(self):
        service = _service()

        await service.notify_payment_received(
            user_id=42,
            amount=72,
            currency="RUB",
            months=1,
            payment_provider="yookassa",
            username="alice",
            promo_code="AGATA<&",
            discount_amount=28,
        )

        message = service._send_to_log_channel.await_args.args[0]
        self.assertIn("Promo code: AGATA&lt;&amp;", message)
        self.assertIn("Discount: 28 RUB", message)

    async def test_balance_topup_log_names_the_flow_and_payment(self):
        service = _service()

        await service.notify_payment_received(
            user_id=42,
            amount=750,
            currency="RUB",
            months=0,
            payment_provider="yookassa",
            username="alice",
            sale_mode="balance_topup",
            payment_id=91,
        )

        message = service._send_to_log_channel.await_args.args[0]
        self.assertIn("User balance topped up", message)
        self.assertIn("alice", message)
        self.assertIn("750 RUB", message)
        self.assertIn("yookassa", message)
        self.assertIn("Payment ID: 91", message)
        self.assertNotIn("Period: 0 mo.", message)

    async def test_hwid_only_log_uses_devices_instead_of_zero_month_period(self):
        service = _service()

        await service.notify_payment_received(
            user_id=42,
            amount=80,
            currency="RUB",
            months=0,
            payment_provider="yookassa",
            username="alice",
            purchased_hwid_devices=2,
            tariff_key="standard",
        )

        message = service._send_to_log_channel.await_args.args[0]
        self.assertIn("+2 HWID devices", message)
        self.assertIn("Plan: standard", message)
        self.assertNotIn("Period: 0 mo.", message)

    async def test_subscription_hwid_log_includes_period_and_devices(self):
        service = _service()

        await service.notify_payment_received(
            user_id=42,
            amount=180,
            currency="RUB",
            months=1,
            payment_provider="wata",
            username="alice",
            purchased_hwid_devices=1,
            tariff_key="standard",
        )

        message = service._send_to_log_channel.await_args.args[0]
        self.assertIn("Period: 1 mo.", message)
        self.assertIn("+1 HWID devices", message)

    async def test_traffic_log_can_include_hwid_devices(self):
        service = _service()

        await service.notify_payment_received(
            user_id=42,
            amount=220,
            currency="RUB",
            months=0,
            payment_provider="wata",
            username="alice",
            traffic_gb=10,
            purchased_hwid_devices=2,
            tariff_key="standard",
        )

        message = service._send_to_log_channel.await_args.args[0]
        self.assertIn("10 GB - regular traffic", message)
        self.assertIn("+2 HWID devices", message)

    async def test_generic_purchase_log_supports_plugin_units(self):
        service = _service()

        await service.notify_payment_received(
            user_id=42,
            amount=50,
            currency="RUB",
            months=1,
            payment_provider="plugin",
            username="alice",
            tariff_key="standard",
            purchases=(PaymentPurchase(kind="extra_seats", amount=3, unit="seat"),),
        )

        message = service._send_to_log_channel.await_args.args[0]
        self.assertIn("3 seat - extra_seats", message)
        self.assertIn("Period: 1 mo.", message)

    async def test_payment_log_renders_hashed_transaction_id(self):
        service = _service()
        tx_id = "dff9989138c117398e042b3938a6ce94c632e0eec12f042a8d67f947c8b49071"

        await service.notify_payment_received(
            user_id=42,
            amount=190,
            currency="RUB",
            months=1,
            payment_provider="stripe",
            transaction_id=tx_id,
        )
        message = service._send_to_log_channel.await_args.args[0]
        self.assertIn(f"Transaction ID: {tx_id}", message)

        await service.notify_payment_received(
            user_id=42,
            amount=500,
            currency="RUB",
            months=0,
            payment_provider="stripe",
            sale_mode="balance_topup",
            payment_id=42,
            transaction_id=tx_id,
        )
        topup_message = service._send_to_log_channel.await_args.args[0]
        self.assertIn(f"Payment ID: {tx_id}", topup_message)
