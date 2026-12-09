"""Register YooKassa income in LKNPD once, after the payment is committed."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from bot.services.lknpd_service import LknpdIncome, LknpdService
from db.dal import lknpd_receipt_dal

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class LknpdReceiptRequest:
    payment_db_id: int
    item_name: str
    amount: float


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
            operation_time=datetime.now(UTC),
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
