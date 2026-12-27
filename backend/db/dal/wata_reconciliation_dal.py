from __future__ import annotations

from datetime import UTC, datetime, timedelta

from sqlalchemy import func, or_, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from db.models import Payment

_WATA_PROVIDERS = ("wata", "wata_crypto")
_WATA_RECONCILABLE_STATUSES = (
    "pending_wata",
    "pending",
    "created",
    "succeeded_pending_finalization",
)


def is_reconcilable_status(status: object) -> bool:
    return isinstance(status, str) and status.strip().lower() in _WATA_RECONCILABLE_STATUSES


async def list_candidates(
    session: AsyncSession,
    *,
    limit: int = 100,
    grace_seconds: int = 30,
) -> list[Payment]:
    """Return old pending Wata links in least-recently-checked order."""

    cutoff = datetime.now(UTC) - timedelta(seconds=max(0, int(grace_seconds)))
    normalized_provider = func.lower(func.trim(Payment.provider))
    normalized_status = func.lower(func.trim(Payment.status))
    stmt = (
        select(Payment)
        .where(
            normalized_provider.in_(_WATA_PROVIDERS),
            normalized_status.in_(_WATA_RECONCILABLE_STATUSES),
            Payment.provider_payment_id.isnot(None),
            func.length(func.trim(Payment.provider_payment_id)) > 0,
            Payment.created_at <= cutoff,
            or_(
                Payment.checkout_expires_at.is_(None),
                Payment.checkout_expires_at <= cutoff,
            ),
            or_(
                Payment.provider_checked_at.is_(None),
                Payment.provider_checked_at <= cutoff,
            ),
        )
        .order_by(
            Payment.provider_checked_at.asc().nullsfirst(),
            Payment.created_at.asc(),
            Payment.payment_id.asc(),
        )
        .limit(max(1, int(limit)))
    )
    result = await session.execute(stmt)
    return list(result.scalars().all())


async def mark_reconciliation_checked(session: AsyncSession, payment_id: int) -> None:
    """Rotate an unresolved Wata payment behind other reconciliation candidates."""

    normalized_provider = func.lower(func.trim(Payment.provider))
    normalized_status = func.lower(func.trim(Payment.status))
    await session.execute(
        update(Payment)
        .where(
            Payment.payment_id == payment_id,
            normalized_provider.in_(_WATA_PROVIDERS),
            normalized_status.in_(_WATA_RECONCILABLE_STATUSES),
        )
        .values(
            provider_checked_at=func.now(),
            updated_at=Payment.updated_at,
        )
    )
