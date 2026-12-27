"""Persistence helpers for ``Payment.transaction_id``."""

from __future__ import annotations

from typing import Any

from sqlalchemy import inspect, select
from sqlalchemy.ext.asyncio import AsyncSession

from db.models import Payment, User
from db.payment_identity import compute_payment_transaction_id, payment_transaction_id


def _string_minishop_id(source: Any) -> str:
    if isinstance(source, str):
        return source.strip()
    if source is None:
        return ""
    raw = getattr(source, "minishop_id", None)
    return raw.strip() if isinstance(raw, str) else ""


async def assign_payment_transaction_id(
    session: AsyncSession,
    payment: Payment,
    *,
    user: User | None = None,
    minishop_id: str | None = None,
    flush: bool = True,
) -> str | None:
    """Populate and persist ``payment.transaction_id`` once ``payment_id`` is assigned."""
    existing = payment_transaction_id(payment)
    if existing and isinstance(getattr(payment, "transaction_id", None), str):
        return existing

    raw_payment_id = getattr(payment, "payment_id", None)
    if raw_payment_id is None:
        return None

    resolved_minishop_id = (
        _string_minishop_id(minishop_id)
        or _string_minishop_id(user)
        or _string_minishop_id(payment.__dict__.get("user"))
    )
    if not resolved_minishop_id:
        raw_user_id = getattr(payment, "user_id", None)
        scalar = getattr(session, "scalar", None)
        if raw_user_id is not None and callable(scalar):
            raw_ms = await session.scalar(
                select(User.minishop_id).where(User.user_id == int(raw_user_id))
            )
            resolved_minishop_id = _string_minishop_id(raw_ms)
    if not resolved_minishop_id:
        return None

    tx_id = compute_payment_transaction_id(int(raw_payment_id), resolved_minishop_id)
    payment.transaction_id = tx_id
    if flush and callable(getattr(session, "flush", None)):
        await session.flush()
        # The UPDATE evaluates onupdate=now() even with expire_on_commit=False.
        # Link providers snapshot all columns synchronously after committing.
        state = inspect(payment, raiseerr=False)
        if state is not None and "updated_at" in state.expired_attributes:
            await session.refresh(payment, attribute_names=["updated_at"])
    return tx_id
