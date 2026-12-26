"""Add hashed public transaction identifiers to payments and backfill existing rows."""

from sqlalchemy import inspect, text
from sqlalchemy.engine import Connection

from db.payment_identity import compute_payment_transaction_id

from .engine import Migration

_BATCH_SIZE = 1000


def _upgrade(connection: Connection) -> None:
    columns = {column["name"] for column in inspect(connection).get_columns("payments")}
    if "transaction_id" not in columns:
        connection.execute(text("ALTER TABLE payments ADD COLUMN transaction_id VARCHAR(64)"))

    # Backfill existing rows in deterministic keyset batches so large tables
    # never load everything into memory or keep a server-side cursor open.
    last_payment_id: int | None = None
    while True:
        rows = connection.execute(
            text(
                """
                SELECT p.payment_id, u.minishop_id
                FROM payments AS p
                JOIN users AS u ON u.user_id = p.user_id
                WHERE p.transaction_id IS NULL
                  AND (:first_batch OR p.payment_id > :last_payment_id)
                  AND u.minishop_id IS NOT NULL
                  AND trim(u.minishop_id) <> ''
                ORDER BY p.payment_id ASC
                LIMIT :limit
                """
            ),
            {
                "first_batch": last_payment_id is None,
                "last_payment_id": last_payment_id,
                "limit": _BATCH_SIZE,
            },
        ).all()
        if not rows:
            break
        updates = [
            {
                "payment_id": int(payment_id),
                "transaction_id": compute_payment_transaction_id(int(payment_id), str(minishop_id)),
            }
            for payment_id, minishop_id in rows
        ]
        connection.execute(
            text(
                "UPDATE payments SET transaction_id = :transaction_id "
                "WHERE payment_id = :payment_id AND transaction_id IS NULL"
            ),
            updates,
        )
        last_payment_id = int(rows[-1][0])

    connection.execute(
        text(
            "CREATE UNIQUE INDEX IF NOT EXISTS uq_payments_transaction_id "
            "ON payments (transaction_id)"
        )
    )


CHAIN_0166_PAYMENT_TRANSACTION_ID = [
    Migration(
        "0166_payment_transaction_id",
        "Add HMAC-SHA-256 transaction_id to payments and backfill existing rows",
        _upgrade,
    )
]
