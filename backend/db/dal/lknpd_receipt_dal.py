"""Durable record of the LKNPD income receipt of a payment."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from db.models import Payment

LKNPD_RECEIPT_PENDING = "pending"
LKNPD_RECEIPT_SENDING = "sending"
LKNPD_RECEIPT_SENT = "sent"
LKNPD_RECEIPT_FAILED = "failed"


async def queue_receipt(session: AsyncSession, payment_id: int, item_name: str) -> None:
    """Save intent in the payment transaction without reopening an earlier claim."""
    await session.execute(
        update(Payment)
        .where(
            Payment.payment_id == payment_id,
            Payment.lknpd_receipt_status.is_(None),
            Payment.status.not_in(("succeeded", "refunded", "reversed")),
        )
        .values(
            lknpd_receipt_status=LKNPD_RECEIPT_PENDING,
            lknpd_receipt_item=item_name,
            lknpd_receipt_at=func.now(),
            updated_at=Payment.updated_at,
        )
    )


async def pending_receipts(
    session: AsyncSession, limit: int
) -> list[tuple[int, str, float, datetime | None]]:
    rows = await session.execute(
        select(
            Payment.payment_id, Payment.lknpd_receipt_item, Payment.amount, Payment.lknpd_receipt_at
        )
        .where(
            Payment.status == "succeeded",
            Payment.provider == "yookassa",
            Payment.lknpd_receipt_status == LKNPD_RECEIPT_PENDING,
            Payment.lknpd_receipt_item.is_not(None),
        )
        .order_by(Payment.payment_id)
        .limit(limit)
    )
    return [
        (int(key), str(name), float(amount), queued_at) for key, name, amount, queued_at in rows
    ]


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
            or_(
                Payment.lknpd_receipt_status.is_(None),
                Payment.lknpd_receipt_status == LKNPD_RECEIPT_PENDING,
            ),
            func.lower(Payment.status) == "succeeded",
        )
        .values(
            lknpd_receipt_status=LKNPD_RECEIPT_SENDING,
            lknpd_receipt_at=func.now(),
            updated_at=Payment.updated_at,
        )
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
            updated_at=Payment.updated_at,
            lknpd_receipt_at=func.now(),
        )
    )
