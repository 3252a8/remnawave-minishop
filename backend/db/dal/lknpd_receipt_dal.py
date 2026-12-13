"""Durable record of the LKNPD income receipt of a payment."""

from __future__ import annotations

from sqlalchemy import func, update
from sqlalchemy.ext.asyncio import AsyncSession

from db.models import Payment

LKNPD_RECEIPT_SENDING = "sending"
LKNPD_RECEIPT_SENT = "sent"
LKNPD_RECEIPT_FAILED = "failed"


async def claim_receipt(session: AsyncSession, payment_id: int) -> bool:
    """Reserve the receipt of a succeeded payment before calling LKNPD.

    Only the first claim wins: a later delivery of the same payment sees the
    stored status and does not register the income again, even when the first
    attempt stopped between the call and recording its result.
    """
    result = await session.execute(
        update(Payment)
        .where(
            Payment.payment_id == payment_id,
            Payment.lknpd_receipt_status.is_(None),
            func.lower(Payment.status) == "succeeded",
        )
        .values(lknpd_receipt_status=LKNPD_RECEIPT_SENDING, lknpd_receipt_at=func.now())
        .returning(Payment.payment_id)
    )
    return result.scalar_one_or_none() is not None


async def record_receipt(
    session: AsyncSession,
    payment_id: int,
    *,
    registered: bool,
    receipt_uuid: str | None,
) -> None:
    stored_uuid = receipt_uuid[:64] if registered and receipt_uuid else None
    await session.execute(
        update(Payment)
        .where(
            Payment.payment_id == payment_id,
            Payment.lknpd_receipt_status == LKNPD_RECEIPT_SENDING,
        )
        .values(
            lknpd_receipt_status=LKNPD_RECEIPT_SENT if registered else LKNPD_RECEIPT_FAILED,
            lknpd_receipt_uuid=stored_uuid,
            lknpd_receipt_at=func.now(),
        )
    )
