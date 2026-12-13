"""Record the LKNPD income receipt of a payment so it is registered only once."""

from sqlalchemy import text
from sqlalchemy.engine import Connection

from .engine import Migration

_COLUMNS = (
    ("lknpd_receipt_status", "VARCHAR(16)"),
    ("lknpd_receipt_uuid", "VARCHAR(64)"),
    ("lknpd_receipt_at", "TIMESTAMPTZ"),
)


def _upgrade(connection: Connection) -> None:
    for column, definition in _COLUMNS:
        connection.execute(
            text(f"ALTER TABLE payments ADD COLUMN IF NOT EXISTS {column} {definition}")
        )


CHAIN_0152_PAYMENT_LKNPD_RECEIPT = [
    Migration("0152_payment_lknpd_receipt", "Record the LKNPD receipt of a payment", _upgrade)
]
