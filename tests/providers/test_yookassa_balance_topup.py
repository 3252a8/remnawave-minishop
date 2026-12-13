from types import SimpleNamespace
from typing import Any, cast
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, patch

from bot.payment_providers.yookassa import lknpd_receipt
from bot.payment_providers.yookassa import success as yookassa_success
from bot.services.lknpd_service import LknpdIncome
from db.dal import lknpd_receipt_dal


class YooKassaBalanceTopupTests(IsolatedAsyncioTestCase):
    async def test_balance_topup_uses_balance_finalizer_without_extending_subscription(
        self,
    ) -> None:
        await self._assert_independent_sale("balance_topup")

    async def test_extension_order_uses_frozen_identity_without_extending_subscription(
        self,
    ) -> None:
        await self._assert_independent_sale("extension|" + "a" * 32)

    async def _assert_independent_sale(self, sale_mode: str) -> None:
        payment = SimpleNamespace(
            payment_id=91,
            status="pending_yookassa",
            user_id=42,
            amount=55.0,
            currency="RUB",
            provider="yookassa",
            sale_mode=sale_mode,
            subscription_duration_months=1,
            purchased_gb=None,
            purchased_hwid_devices=None,
            entitlement_context_snapshot=None,
            promo_code_id=None,
            tariff_key=None,
        )
        payment_info = {
            "id": "yk-balance-topup",
            "status": "succeeded",
            "paid": True,
            "amount": {"value": "55.00", "currency": "RUB"},
            "metadata": {
                "user_id": "42",
                "subscription_months": "1",
                "payment_db_id": "91",
                "sale_mode": "balance_topup",
            },
        }
        subscription_service = SimpleNamespace(activate_subscription=AsyncMock())
        finalizer = AsyncMock(return_value=SimpleNamespace())
        claim = AsyncMock()

        with (
            patch.object(
                yookassa_success.payment_dal,
                "get_payment_by_db_id",
                AsyncMock(return_value=payment),
            ),
            patch.object(yookassa_success.payment_dal, "claim_payment_finalization", claim),
            patch.object(yookassa_success, "finalize_successful_payment", finalizer),
        ):
            result = await yookassa_success.process_successful_payment(
                AsyncMock(),
                AsyncMock(),
                payment_info,
                AsyncMock(),
                SimpleNamespace(traffic_sale_mode=False),
                AsyncMock(),
                subscription_service,
                AsyncMock(),
            )

        self.assertIsNone(result)
        finalizer.assert_awaited_once()
        finalizer_call = finalizer.await_args
        self.assertIsNotNone(finalizer_call)
        assert finalizer_call is not None
        request = finalizer_call.args[0]
        self.assertIs(request.payment, payment)
        self.assertEqual(request.sale_mode, sale_mode)
        self.assertEqual(request.amount, 55.0)
        self.assertEqual(request.currency, "RUB")
        self.assertEqual(request.provider_subscription, "yookassa")
        claim.assert_not_awaited()
        subscription_service.activate_subscription.assert_not_awaited()


class YooKassaIndependentSaleReceiptTests(IsolatedAsyncioTestCase):
    async def _process(self, sale_mode: str, *, outcome: object | None) -> SimpleNamespace:
        payment = SimpleNamespace(
            payment_id=91,
            status="pending_yookassa",
            user_id=42,
            amount=500.0,
            currency="RUB",
            provider="yookassa",
            sale_mode=sale_mode,
            subscription_duration_months=1,
            purchased_gb=None,
            purchased_hwid_devices=None,
            entitlement_context_snapshot=None,
            promo_code_id=None,
            tariff_key=None,
            description="Balance top-up",
        )
        payment_info = {
            "id": "yk-independent-sale",
            "status": "succeeded",
            "paid": True,
            "amount": {"value": "500.00", "currency": "RUB"},
            "metadata": {
                "user_id": "42",
                "subscription_months": "1",
                "payment_db_id": "91",
                "sale_mode": sale_mode,
            },
            "description": f"YooKassa {sale_mode}",
        }
        calls: list[str] = []

        async def register_income(**_kwargs: object) -> LknpdIncome:
            calls.append("receipt")
            return LknpdIncome(True, "receipt-91")

        async def finalize(_request: object) -> object | None:
            calls.append("finalized")
            return outcome

        tax_service = SimpleNamespace(
            configured=True, register_income=AsyncMock(side_effect=register_income)
        )
        finalizer = AsyncMock(side_effect=finalize)
        claim = AsyncMock(return_value=True)
        record = AsyncMock()
        session = AsyncMock()

        with (
            patch.object(
                yookassa_success.payment_dal,
                "get_payment_by_db_id",
                AsyncMock(return_value=payment),
            ),
            patch.object(yookassa_success, "finalize_successful_payment", finalizer),
            patch.object(lknpd_receipt_dal, "claim_receipt", claim),
            patch.object(lknpd_receipt_dal, "record_receipt", record),
        ):
            result = await yookassa_success.process_successful_payment(
                session,
                AsyncMock(),
                payment_info,
                AsyncMock(),
                SimpleNamespace(traffic_sale_mode=False, DEFAULT_LANGUAGE="ru"),
                AsyncMock(),
                SimpleNamespace(activate_subscription=AsyncMock()),
                AsyncMock(),
                tax_service,
            )

        self.assertIsNone(result)
        return SimpleNamespace(
            calls=calls, tax_service=tax_service, claim=claim, record=record, session=session
        )

    async def test_topup_gift_and_paid_trial_register_income_after_finalization(self) -> None:
        for sale_mode in ("balance_topup", "subscription@standard|gift", "trial"):
            with self.subTest(sale_mode=sale_mode):
                run = await self._process(sale_mode, outcome=SimpleNamespace(language="ru"))

                self.assertEqual(run.calls, ["finalized", "receipt"])
                run.tax_service.register_income.assert_awaited_once()
                receipt_call = run.tax_service.register_income.await_args
                assert receipt_call is not None
                self.assertEqual(receipt_call.kwargs["item_name"], f"YooKassa {sale_mode}")
                self.assertEqual(receipt_call.kwargs["amount"], 500.0)
                run.claim.assert_awaited_once_with(run.session, 91)
                run.record.assert_awaited_once_with(
                    run.session, 91, registered=True, receipt_uuid="receipt-91"
                )

    async def test_duplicate_or_failed_finalization_registers_no_income(self) -> None:
        run = await self._process("balance_topup", outcome=None)

        self.assertEqual(run.calls, ["finalized"])
        run.tax_service.register_income.assert_not_awaited()
        run.claim.assert_not_awaited()

    async def test_topup_without_description_uses_the_localized_purchase_name(self) -> None:
        tax_service = SimpleNamespace(
            configured=True,
            register_income=AsyncMock(return_value=LknpdIncome(True, None)),
        )
        i18n = SimpleNamespace(gettext=lambda lang, key, **_kwargs: f"{lang}:{key}")
        payment = SimpleNamespace(payment_id=91, sale_mode="balance_topup", description=None)

        with (
            patch.object(lknpd_receipt_dal, "claim_receipt", AsyncMock(return_value=True)),
            patch.object(lknpd_receipt_dal, "record_receipt", AsyncMock()),
        ):
            await lknpd_receipt.register_purchase_income(
                AsyncMock(),
                cast(Any, tax_service),
                {"status": "succeeded", "paid": True},
                payment,
                amount=500.0,
                i18n=i18n,
                language="ru",
                units=1,
            )

        receipt_call = tax_service.register_income.await_args
        assert receipt_call is not None
        self.assertEqual(
            receipt_call.kwargs["item_name"], "ru:wa_payment_history_desc_balance_topup"
        )
