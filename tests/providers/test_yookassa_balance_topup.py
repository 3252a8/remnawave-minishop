from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from typing import Any, cast
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, patch

from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from bot.payment_providers.yookassa import lknpd_receipt
from bot.payment_providers.yookassa import success as yookassa_success
from bot.plugins.extensions.contracts import ExtensionError
from bot.services.lknpd_service import LknpdIncome
from bot.services.user_balance_service import UserBalanceService
from bot.services.yookassa_reconciliation_worker import YooKassaReconciliationWorker
from db.dal import lknpd_receipt_dal, payment_dal
from db.gift_models import SubscriptionGift
from db.models import MessageLog, Payment, PromoCode, User, UserBalanceLedgerEntry
from db.partner_models import PartnerLedgerEntry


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
            yookassa_payment_id=None,
        )
        payment_info = {
            "id": "yk-balance-topup",
            "status": "succeeded",
            "paid": True,
            "payment_method": {"type": "sbp"},
            "amount": {"value": "55.00", "currency": "RUB"},
            "metadata": {
                "user_id": "42",
                "subscription_months": "1",
                "payment_db_id": "91",
                "sale_mode": "balance_topup",
            },
        }
        session = AsyncMock()
        subscription_service = SimpleNamespace(activate_subscription=AsyncMock())
        finalizer = AsyncMock(return_value=SimpleNamespace())
        claim = AsyncMock(return_value=payment)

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
                session,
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
        claim.assert_awaited_once_with(session, 91, provider_method="sbp")
        self.assertEqual(payment.yookassa_payment_id, "yk-balance-topup")
        session.flush.assert_awaited_once()
        subscription_service.activate_subscription.assert_not_awaited()


class YooKassaIndependentSaleReceiptTests(IsolatedAsyncioTestCase):
    async def _process(
        self,
        sale_mode: str,
        *,
        outcome: object | None,
        claimed: bool = True,
        after_status: str = "pending_yookassa",
        failure_kind: str | None = None,
        finalize_exc: Exception | None = None,
        clear_yk_on_fail: bool = False,
    ) -> SimpleNamespace:
        payment = SimpleNamespace(
            payment_id=91,
            status="pending_yookassa",
            failure_kind=None,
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
            yookassa_payment_id=None,
            description="Balance top-up",
        )
        payment_info = {
            "id": "yk-independent-sale",
            "status": "succeeded",
            "paid": True,
            "payment_method": {"type": "bank_card"},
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
            if finalize_exc is not None:
                raise finalize_exc
            payment.status = after_status
            payment.failure_kind = failure_kind
            if clear_yk_on_fail:
                payment.yookassa_payment_id = None
            return outcome

        tax_service = SimpleNamespace(
            configured=True, register_income=AsyncMock(side_effect=register_income)
        )
        finalizer = AsyncMock(side_effect=finalize)
        claim_payment = AsyncMock(return_value=payment if claimed else None)
        update_status = AsyncMock()
        claim = AsyncMock(return_value=True)
        record = AsyncMock()
        session = AsyncMock()

        with (
            patch.object(
                yookassa_success.payment_dal,
                "get_payment_by_db_id",
                AsyncMock(return_value=payment),
            ),
            patch.object(yookassa_success.payment_dal, "claim_payment_finalization", claim_payment),
            patch.object(
                yookassa_success.payment_dal, "update_payment_status_by_db_id", update_status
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
            calls=calls,
            tax_service=tax_service,
            claim=claim,
            claim_payment=claim_payment,
            update_status=update_status,
            payment=payment,
            record=record,
            session=session,
        )

    async def test_topup_gift_and_paid_trial_register_income_after_finalization(self) -> None:
        for sale_mode in ("balance_topup", "subscription@standard|gift", "trial"):
            with self.subTest(sale_mode=sale_mode):
                run = await self._process(sale_mode, outcome=SimpleNamespace(language="ru"))

                self.assertEqual(run.calls, ["finalized", "receipt"])
                run.claim_payment.assert_awaited_once_with(
                    run.session, 91, provider_method="bank_card"
                )
                self.assertEqual(run.payment.yookassa_payment_id, "yk-independent-sale")
                run.tax_service.register_income.assert_awaited_once()
                receipt_call = run.tax_service.register_income.await_args
                assert receipt_call is not None
                self.assertEqual(receipt_call.kwargs["item_name"], f"YooKassa {sale_mode}")
                self.assertEqual(receipt_call.kwargs["amount"], 500.0)
                run.claim.assert_awaited_once_with(run.session, 91)
                run.record.assert_awaited_once_with(
                    run.session, 91, registered=True, receipt_uuid="receipt-91"
                )

    async def test_duplicate_claim_skips_finalization_and_registers_no_income(self) -> None:
        run = await self._process("balance_topup", outcome=SimpleNamespace(), claimed=False)

        self.assertEqual(run.calls, [])
        run.tax_service.register_income.assert_not_awaited()
        run.claim.assert_not_awaited()

    async def test_deterministic_rejection_or_settled_race_returns_none(self) -> None:
        for sale_mode, after_status, failure_kind in (
            ("trial", "activation_failed", "gift_activation_in_progress"),
            ("balance_topup", "succeeded", None),
        ):
            with self.subTest(sale_mode=sale_mode, status=after_status, failure_kind=failure_kind):
                run = await self._process(
                    sale_mode,
                    outcome=None,
                    after_status=after_status,
                    failure_kind=failure_kind,
                    clear_yk_on_fail=(after_status == "activation_failed"),
                )
                self.assertEqual(run.calls, ["finalized"])
                run.tax_service.register_income.assert_not_awaited()
                run.claim.assert_not_awaited()
                if after_status == "activation_failed":
                    run.update_status.assert_awaited_once_with(
                        run.session, 91, "activation_failed", yk_payment_id="yk-independent-sale"
                    )

    async def test_extension_error_propagates_without_marking_failed_metadata(self) -> None:
        with self.assertRaises(ExtensionError):
            await self._process(
                "extension|" + "a" * 32, outcome=None, finalize_exc=ExtensionError("order_busy")
            )

    async def test_transient_finalization_failure_raises_instead_of_swallowing(self) -> None:
        for sale_mode, after_status, failure_kind in (
            ("balance_topup", "activation_failed", "balance_credit_failed"),
            ("subscription@standard|gift", "activation_failed", "gift_issuance_failed"),
            ("trial", "activation_failed", "activation_error"),
            ("trial", "activation_failed", "activation_unconfirmed"),
            ("balance_topup", "succeeded_pending_finalization", None),
        ):
            with (
                self.subTest(sale_mode=sale_mode, status=after_status, failure_kind=failure_kind),
                self.assertRaises(RuntimeError),
            ):
                await self._process(
                    sale_mode, outcome=None, after_status=after_status, failure_kind=failure_kind
                )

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


class YooKassaIndependentSaleRealDbTests(IsolatedAsyncioTestCase):
    async def _setup(
        self, payment_id: int, sale_mode: str, amount: float
    ) -> tuple[Any, dict[str, Any], YooKassaReconciliationWorker]:
        engine = create_async_engine("sqlite+aiosqlite:///:memory:")
        self.addAsyncCleanup(engine.dispose)
        tables = [
            m.__table__
            for m in (
                User,
                PromoCode,
                Payment,
                MessageLog,
                UserBalanceLedgerEntry,
                PartnerLedgerEntry,
                SubscriptionGift,
            )
        ]
        async with engine.begin() as conn:
            await conn.run_sync(lambda c: User.metadata.create_all(c, tables=tables))
        factory = async_sessionmaker(engine, expire_on_commit=False)
        async with factory() as session:
            session.add(User(user_id=42, language_code="ru"))
            session.add(
                Payment(
                    payment_id=payment_id,
                    user_id=42,
                    status="pending_yookassa",
                    amount=amount,
                    currency="RUB",
                    provider="yookassa",
                    sale_mode=sale_mode,
                    funding_source="external",
                )
            )
            await session.commit()
        cfg: Any = SimpleNamespace(
            traffic_sale_mode=False,
            DEFAULT_LANGUAGE="ru",
            smtp_delivery_configured=False,
            USER_NOTIFICATION_SINGLE_CHANNEL_FALLBACK_ENABLED=False,
        )
        args: list[Any] = [
            cfg,
            factory,
            SimpleNamespace(configured=True),
            None,
            SimpleNamespace(gettext=lambda _l, k, **_kw: k),
            AsyncMock(),
            SimpleNamespace(activate_subscription=AsyncMock()),
            AsyncMock(),
            None,
        ]
        worker = YooKassaReconciliationWorker(*args)
        meta = {
            "user_id": "42",
            "subscription_months": "1",
            "payment_db_id": str(payment_id),
            "sale_mode": sale_mode,
        }
        payload = {
            "id": f"yk-real-{payment_id}",
            "status": "succeeded",
            "paid": True,
            "payment_method": {"type": "sbp"},
            "amount": {"value": f"{amount:.2f}", "currency": "RUB"},
            "metadata": meta,
        }
        return factory, payload, worker

    async def _state(
        self, factory: Any, payment_id: int, *, age: int = 0
    ) -> tuple[Payment, list[tuple[int, str]]]:
        async with factory() as session:
            row = await session.get_one(Payment, payment_id)
            if age:
                row.updated_at = datetime.now(UTC) - timedelta(minutes=age)
                await session.commit()
            cands = await payment_dal.list_yookassa_reconciliation_candidates(
                session, grace_seconds=0
            )
            return row, [(c.payment_id, c.provider_payment_id) for c in cands]

    async def test_real_db_transient_reconciliation_and_deterministic_rejection(self) -> None:
        rates = AsyncMock(return_value={"yookassa": {"sbp": 2.5}})
        fail = AsyncMock(side_effect=RuntimeError("db down"))
        with (
            patch("db.dal.payment_reporting_dal.load_reporting_fee_rates", rates),
            patch("bot.services.advertising.capture.record_payment_state", AsyncMock()),
            patch("bot.infra.events.emit_model", AsyncMock()),
        ):
            factory, payload, worker = await self._setup(91, "balance_topup", 500.0)
            with (
                patch.object(UserBalanceService, "credit_payment_topup", fail),
                self.assertRaises(RuntimeError),
            ):
                await worker._finalize_success(payload)
            row, cands = await self._state(factory, 91, age=10)
            self.assertEqual(
                (row.status, row.failure_kind, row.yookassa_payment_id, cands),
                (
                    "succeeded_pending_finalization",
                    "fulfillment_retryable",
                    "yk-real-91",
                    [(91, "yk-real-91")],
                ),
            )
            await worker._finalize_success(payload)
            row, cands = await self._state(factory, 91)
            self.assertEqual(
                (row.status, row.provider_method, row.provider_fee_amount, row.yookassa_payment_id),
                ("succeeded", "sbp", 12.5, "yk-real-91"),
            )
            self.assertEqual(cands, [])

            factory2, payload2, worker2 = await self._setup(92, "trial", 10.0)
            with patch(
                "db.dal.gift_dal.activating_for_user", AsyncMock(return_value=SimpleNamespace())
            ):
                self.assertFalse(await worker2._finalize_success(payload2))
            row2, cands2 = await self._state(factory2, 92)
            self.assertEqual(
                (row2.status, row2.failure_kind, row2.yookassa_payment_id, cands2),
                ("activation_failed", "gift_activation_in_progress", "yk-real-92", []),
            )
