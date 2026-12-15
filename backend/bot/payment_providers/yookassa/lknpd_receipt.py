"""Register YooKassa income in LKNPD once, after the payment is committed."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from bot.services.lknpd_service import LknpdIncome, LknpdService
from db.dal import lknpd_receipt_dal
from db.models import Payment

from ..shared import build_payment_description, make_translator, sale_mode_base

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class LknpdReceiptRequest:
    payment_db_id: int
    item_name: str
    amount: float
    operation_time: datetime | None = None


def prepare_receipt(payment: Payment, item: str, amount: float) -> LknpdReceiptRequest:
    """Save the intent before commit so the worker can recover an interrupted dispatch."""
    queued_at = datetime.now(UTC)
    if payment.lknpd_receipt_status is None:
        payment.lknpd_receipt_status = lknpd_receipt_dal.LKNPD_RECEIPT_PENDING
        payment.lknpd_receipt_item = item
        payment.lknpd_receipt_at = queued_at
    return LknpdReceiptRequest(int(payment.payment_id), item, amount, queued_at)


def lknpd_receipt_enabled(
    lknpd_service: LknpdService | None,
    payment_info: dict[str, Any],
) -> bool:
    return bool(
        lknpd_service is not None
        and lknpd_service.configured
        and payment_info.get("paid") is True
        and payment_info.get("status") == "succeeded"
    )


def purchase_item_name(
    payment_info: dict[str, Any],
    payment: Any,
    *,
    i18n: Any,
    language: str,
    units: Any,
) -> str:
    # Checkout stores a description on the payment and sends it to YooKassa, so
    # the generated name is only a fallback for records without one.
    for candidate in (payment_info.get("description"), getattr(payment, "description", None)):
        name = str(candidate or "").strip()
        if name:
            return name
    translator = make_translator(i18n, language)
    sale_mode = str(getattr(payment, "sale_mode", "") or "")
    if sale_mode_base(sale_mode) == "balance_topup":
        return translator("wa_payment_history_desc_balance_topup")
    return build_payment_description(translator, months=units, sale_mode=sale_mode)


async def _rollback(session: AsyncSession) -> None:
    try:
        await session.rollback()
    except Exception:
        logger.exception("Failed to roll back the LKNPD receipt transaction.")


async def register_income_after_commit(
    session: AsyncSession,
    lknpd_service: LknpdService,
    request: LknpdReceiptRequest,
) -> None:
    """Send the receipt of a committed payment and record the result on it.

    The payment is claimed first, so a repeated webhook, a status refresh or a
    reconciliation run cannot register the same income again. Never raises: a
    failure of the tax service or of the record keeps the paid purchase and is
    logged for a manual receipt.
    """
    payment_id = request.payment_db_id
    try:
        claimed = await lknpd_receipt_dal.claim_receipt(session, payment_id)
        await session.commit()
    except Exception:
        await _rollback(session)
        logger.exception("Failed to reserve the LKNPD receipt of payment %s.", payment_id)
        return
    if not claimed:
        logger.info("LKNPD receipt of payment %s was already handled; skipping.", payment_id)
        return

    try:
        income = await lknpd_service.register_income(
            item_name=request.item_name,
            amount=request.amount,
            quantity=1.0,
            operation_time=request.operation_time or datetime.now(UTC),
        )
    except Exception:
        logger.exception("Failed to send LKNPD receipt for payment %s.", payment_id)
        income = LknpdIncome(registered=False)
    if not income.registered:
        logger.error(
            "LKNPD did not confirm the receipt of payment %s; check it and register it manually.",
            payment_id,
        )

    try:
        await lknpd_receipt_dal.record_receipt(
            session,
            payment_id,
            registered=income.registered,
            receipt_uuid=income.receipt_uuid,
        )
        await session.commit()
    except Exception:
        await _rollback(session)
        logger.exception(
            "Failed to record LKNPD receipt %s of payment %s.",
            income.receipt_uuid,
            payment_id,
        )


async def register_purchase_income(
    session: AsyncSession,
    lknpd_service: LknpdService,
    payment_info: dict[str, Any],
    payment: Any,
    *,
    amount: float,
    i18n: Any,
    language: str,
    units: Any,
) -> None:
    """Register a top-up, gift, paid trial or extension order the finalizer committed."""
    if not lknpd_receipt_enabled(lknpd_service, payment_info):
        return
    request = LknpdReceiptRequest(
        payment_db_id=int(payment.payment_id),
        item_name=purchase_item_name(
            payment_info, payment, i18n=i18n, language=language, units=units
        ),
        amount=amount,
    )
    await register_income_after_commit(session, lknpd_service, request)
