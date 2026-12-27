"""Indexes for account reads, payment history and activation tracking."""

from sqlalchemy import text
from sqlalchemy.engine import Connection

from .engine import Migration


def _upgrade(connection: Connection) -> None:
    connection.execute(
        text(
            "CREATE INDEX IF NOT EXISTS ix_payments_chronological "
            "ON payments (created_at, payment_id)"
        )
    )
    connection.execute(
        text(
            "CREATE INDEX IF NOT EXISTS ix_payments_code_id "
            "ON payments (promo_code_id) WHERE promo_code_id IS NOT NULL"
        )
    )
    connection.execute(
        text(
            "CREATE INDEX IF NOT EXISTS ix_users_referrer "
            "ON users (referred_by_id) WHERE referred_by_id IS NOT NULL"
        )
    )
    connection.execute(
        text("CREATE INDEX IF NOT EXISTS ix_users_lower_email ON users (lower(email))")
    )
    connection.execute(
        text("CREATE INDEX IF NOT EXISTS ix_users_lower_username ON users (lower(username))")
    )
    connection.execute(
        text(
            "CREATE INDEX IF NOT EXISTS ix_activations_code_user "
            "ON promo_code_activations (promo_code_id, user_id)"
        )
    )


CHAIN_0167_LOOKUP_INDEXES = [
    Migration("0167_lookup_indexes", "Index account, payment and activation lookups", _upgrade)
]
