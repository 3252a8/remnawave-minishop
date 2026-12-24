import asyncio
from collections.abc import Awaitable, Callable
from types import SimpleNamespace
from typing import Any, cast
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, patch

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from bot.payment_providers import yookassa
from bot.payment_providers.yookassa import lknpd_receipt
from bot.payment_providers.yookassa import success as yookassa_success
from bot.services.lknpd_client import LknpdApiError
from bot.services.lknpd_service import LknpdIncome, LknpdService
from db.dal import lknpd_receipt_dal
from db.models import Payment, User


class _I18n:
    def gettext(self, _lang, key, **_kwargs):
        return key


def _tax_service(income: LknpdIncome | None = None) -> Any:
    return SimpleNamespace(
        configured=True,
        register_income=AsyncMock(return_value=income or LknpdIncome(True, "receipt-1")),
        create_income_receipt=AsyncMock(return_value="receipt-1"),
    )


class YooKassaLknpdReceiptAfterCommitTests(IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        for patcher in (
            patch("db.dal.gift_dal.activating_for_user", AsyncMock(return_value=None)),
            patch.object(yookassa_success.user_dal, "lock_user_by_id", AsyncMock()),
            patch.object(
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
            ),
        ):
            patcher.start()
            self.addCleanup(patcher.stop)

    async def _process(self, session: Any, tax_service: Any) -> Any:
        payment = SimpleNamespace(
            payment_id=5,
            status="pending_yookassa",
            tariff_key="standard",
            user_id=42,
            amount=120.0,
            currency="RUB",
        )
        payment_info = {
            "id": "yk-hwid-receipt",
            "status": "succeeded",
            "paid": True,
            "amount": {"value": "120.00", "currency": "RUB"},
            "metadata": {
                "user_id": "42",
                "subscription_months": "0",
                "payment_db_id": "5",
                "sale_mode": "hwid_devices@standard",
                "hwid_devices": "2",
            },
            "description": "Extra HWID devices +2",
        }
        settings = SimpleNamespace(
            traffic_sale_mode=False,
            yookassa_autopayments_active=False,
            DEFAULT_LANGUAGE="en",
            DEFAULT_CURRENCY_SYMBOL="RUB",
            LKNPD_RECEIPT_NAME_TRAFFIC="{gb} GB",
            LKNPD_RECEIPT_NAME_SUBSCRIPTION="{months} months",
        )
        subscription_service = SimpleNamespace(
            activate_subscription=AsyncMock(
                return_value={"subscription_id": 11, "purchased_hwid_devices": 2}
            )
        )
        with (
            patch.object(
                yookassa.payment_dal, "get_payment_by_db_id", AsyncMock(return_value=payment)
            ),
            patch.object(
                yookassa.payment_dal,
                "claim_payment_finalization",
                AsyncMock(return_value=payment),
            ),
            patch.object(
                yookassa.payment_dal,
                "update_payment_status_by_db_id",
                AsyncMock(
                    return_value=SimpleNamespace(
                        payment_id=5, status="succeeded", lknpd_receipt_status=None
                    )
                ),
            ),
            patch.object(
                yookassa.user_dal,
                "get_user_by_id",
                AsyncMock(return_value=SimpleNamespace(language_code="en", referred_by_id=None)),
            ),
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
        ):
            return await yookassa.process_successful_payment(
                session,
                AsyncMock(),
                payment_info,
                _I18n(),
                cast(Any, settings),
                AsyncMock(),
                cast(Any, subscription_service),
                AsyncMock(),
                tax_service,
            )

    async def test_receipt_waits_for_commit_and_a_retried_webhook_registers_income_once(
        self,
    ) -> None:
        tax_service = _tax_service()

        # The first delivery is processed but its commit fails, so the caller
        # never reaches the post-commit step and YooKassa retries the webhook.
        rolled_back = AsyncMock()
        await self._process(rolled_back, tax_service)
        tax_service.register_income.assert_not_awaited()
        tax_service.create_income_receipt.assert_not_awaited()

        session = AsyncMock()
        payload = await self._process(session, tax_service)
        assert payload is not None
        tax_service.register_income.assert_not_awaited()
        tax_service.create_income_receipt.assert_not_awaited()

        claim = AsyncMock(return_value=True)
        record = AsyncMock()
        with (
            patch.object(lknpd_receipt_dal, "claim_receipt", claim),
            patch.object(lknpd_receipt_dal, "record_receipt", record),
        ):
            await yookassa_success._emit_yookassa_success_events(
                payload, send_success_message=AsyncMock()
            )

        tax_service.register_income.assert_awaited_once()
        receipt_call = tax_service.register_income.await_args
        assert receipt_call is not None
        assert receipt_call.kwargs["item_name"] == "Extra HWID devices +2"
        assert receipt_call.kwargs["amount"] == 120.0
        claim.assert_awaited_once_with(session, 5)
        record.assert_awaited_once_with(session, 5, registered=True, receipt_uuid="receipt-1")
        assert session.commit.await_count == 2

    async def test_unconfigured_tax_service_defers_nothing(self) -> None:
        tax_service = _tax_service()
        tax_service.configured = False

        payload = await self._process(AsyncMock(), tax_service)

        assert payload is not None
        assert yookassa_success.DEFERRED_LKNPD_RECEIPT_KEY not in payload


def _with_payment_db(scenario: Callable[[AsyncSession], Awaitable[None]]) -> Payment:
    async def run() -> Payment:
        engine = create_async_engine("sqlite+aiosqlite:///:memory:")
        try:
            async with engine.begin() as conn:
                await conn.run_sync(
                    lambda c: User.metadata.create_all(
                        c, tables=[User.__table__, Payment.__table__]
                    )
                )
            factory = async_sessionmaker(engine, expire_on_commit=False)
            async with factory() as session:
                session.add(User(user_id=42))
                for payment_id, status in ((5, "succeeded"), (6, "pending_yookassa")):
                    session.add(
                        Payment(
                            payment_id=payment_id,
                            user_id=42,
                            status=status,
                            amount=500,
                            currency="RUB",
                            provider="yookassa",
                            sale_mode="balance_topup",
                        )
                    )
                await session.commit()
            async with factory() as session:
                await scenario(session)
            async with factory() as session:
                return await session.get_one(Payment, 5)
        finally:
            await engine.dispose()

    return asyncio.run(run())


def _request(payment_id: int = 5) -> lknpd_receipt.LknpdReceiptRequest:
    return lknpd_receipt.LknpdReceiptRequest(
        payment_db_id=payment_id, item_name="Balance top-up", amount=500.0
    )


def test_repeated_delivery_registers_income_once_and_records_the_receipt() -> None:
    tax_service = _tax_service(LknpdIncome(True, "receipt-1"))

    async def scenario(session: AsyncSession) -> None:
        await lknpd_receipt.register_income_after_commit(session, tax_service, _request())
        await lknpd_receipt.register_income_after_commit(session, tax_service, _request())

    payment = _with_payment_db(scenario)

    tax_service.register_income.assert_awaited_once()
    assert payment.lknpd_receipt_status == "sent"
    assert payment.lknpd_receipt_uuid == "receipt-1"
    assert payment.lknpd_receipt_at is not None


def test_tax_service_failure_keeps_the_payment_and_is_not_retried() -> None:
    tax_service = _tax_service()
    tax_service.register_income = AsyncMock(side_effect=RuntimeError("lknpd timeout"))

    async def scenario(session: AsyncSession) -> None:
        await lknpd_receipt.register_income_after_commit(session, tax_service, _request())
        await lknpd_receipt.register_income_after_commit(session, tax_service, _request())

    payment = _with_payment_db(scenario)

    tax_service.register_income.assert_awaited_once()
    assert payment.status == "succeeded"
    assert payment.lknpd_receipt_status == "failed"
    assert payment.lknpd_receipt_uuid is None


def test_unfinished_payment_is_not_registered() -> None:
    tax_service = _tax_service()

    async def scenario(session: AsyncSession) -> None:
        await lknpd_receipt.register_income_after_commit(session, tax_service, _request(6))

    _with_payment_db(scenario)

    tax_service.register_income.assert_not_awaited()


def test_register_income_tells_a_failure_from_a_receipt_without_uuid() -> None:
    service = LknpdService("123456789012", "secret")
    client = cast(Any, service._client)
    client._token_data = {"token": "t"}

    async def scenario() -> tuple[LknpdIncome, LknpdIncome]:
        with patch.object(client, "create_income", AsyncMock(return_value=None)):
            without_uuid = await service.register_income(item_name="x", amount=1.0)
        with patch.object(
            client, "create_income", AsyncMock(side_effect=LknpdApiError("down", 503))
        ):
            failed = await service.register_income(item_name="x", amount=1.0)
        return without_uuid, failed

    without_uuid, failed = asyncio.run(scenario())

    assert without_uuid == LknpdIncome(registered=True, receipt_uuid=None)
    assert failed == LknpdIncome(registered=False)


def test_queue_survives_commit_and_never_resends_an_uncertain_receipt():
    from db.dal import lknpd_receipt_dal as receipts

    async def scenario(session):
        await receipts.queue_receipt(session, 6, "Test item")
        await session.commit()
        assert await receipts.pending_receipts(session, 10) == []
        payment = await session.get(Payment, 6)
        payment.status = "succeeded"
        await session.commit()
        session.expire_all()
        [queued] = await receipts.pending_receipts(session, 10)
        assert queued[:3] == (6, "Test item", 500.0)
        assert queued[3] is not None
        assert await receipts.claim_receipt(session, 6)
        await session.commit()
        assert await receipts.pending_receipts(session, 10) == []
        assert not await receipts.claim_receipt(session, 6)

    _with_payment_db(scenario)
