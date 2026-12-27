"""Audit successful orders and notify subscribers of confirmed but unfulfilled purchases."""

from sqlalchemy.ext.asyncio import AsyncSession

from bot.infra.event_payloads import PaymentActivationFailedPayload
from db.models import Payment
from db.transaction_events import defer_event_until_commit


def defer_activation_failure(session: AsyncSession, payment: Payment, reason: str) -> None:
    # A released internal reservation or a zero-price checkout is not a cash receipt.
    if payment.amount <= 0 or payment.funding_source.startswith("internal_"):
        return
    defer_event_until_commit(
        session,
        PaymentActivationFailedPayload(payment_db_id=payment.payment_id, reason=reason),
    )


async def add_payment_success_log(session: AsyncSession, payment: Payment) -> None:
    """Add the user-visible audit row for a newly successful payment."""

    from . import message_log_dal
    from .extension_dal import record_payment_succeeded

    await record_payment_succeeded(session, payment)

    user_id = int(payment.user_id)
    payment_id = int(payment.payment_id)
    amount = str(payment.amount).strip()
    currency = str(getattr(payment, "currency", "") or "").strip().upper()
    provider = str(getattr(payment, "provider", "") or "").strip()
    sale_mode = str(getattr(payment, "sale_mode", "") or "").strip()
    await message_log_dal.create_message_log_no_commit(
        session,
        {
            "user_id": user_id,
            "event_type": "payment_succeeded",
            "content": (
                f"amount={amount} currency={currency} payment_id={payment_id} "
                f"provider={provider} sale_mode={sale_mode}"
            ),
            "is_admin_event": False,
            "target_user_id": user_id,
        },
    )
