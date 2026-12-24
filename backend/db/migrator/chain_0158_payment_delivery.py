"""Persist failed notification retries and pending income receipts."""

from sqlalchemy import text
from sqlalchemy.engine import Connection

from .engine import Migration


def _upgrade(connection: Connection) -> None:
    for name, definition in (
        ("failure_notify_attempts", "INTEGER NOT NULL DEFAULT 0"),
        ("failure_notify_after", "TIMESTAMPTZ"),
        ("lknpd_receipt_item", "TEXT"),
    ):
        connection.execute(
            text(f"ALTER TABLE payments ADD COLUMN IF NOT EXISTS {name} {definition}")
        )
    connection.execute(
        text(
            "CREATE INDEX IF NOT EXISTS ix_payments_pending_receipt ON payments (payment_id) "
            "WHERE lknpd_receipt_status = 'pending'"
        )
    )


CHAIN_0158_PAYMENT_DELIVERY = [
    Migration("0158_payment_delivery", "Track notification retries and pending receipts", _upgrade)
]
