"""Add customer budgets without deleting existing redemption history.

Rollback is application-first: retain additive columns and redemption records.
"""

from sqlalchemy import inspect, text
from sqlalchemy.engine import Connection

from .engine import Migration


def _upgrade(connection: Connection) -> None:
    inspector = inspect(connection)
    additions = {
        "promo_codes": {"max_uses_per_user": "INTEGER DEFAULT 1"},
        "payments": {"promo_max_uses_per_user": "INTEGER DEFAULT 1"},
        "promo_code_activations": {"is_repeat_use": "BOOLEAN NOT NULL DEFAULT FALSE"},
    }
    for table, fields in additions.items():
        columns = {column["name"] for column in inspector.get_columns(table)}
        for name, definition in fields.items():
            if name not in columns:
                connection.execute(text(f"ALTER TABLE {table} ADD COLUMN {name} {definition}"))
    connection.execute(text("DROP INDEX IF EXISTS uq_promo_user_activation_standard"))
    connection.execute(
        text(
            "CREATE UNIQUE INDEX uq_promo_user_activation_standard "
            "ON promo_code_activations (promo_code_id, user_id) "
            "WHERE is_manual_override = FALSE AND merged_from_user_id IS NULL "
            "AND is_repeat_use = FALSE"
        )
    )


CHAIN_0155_PROMO_PER_USER_LIMIT = [
    Migration(
        "0155_promo_per_user_limit",
        "Add per-customer activation budgets and preserve repeated-use history",
        _upgrade,
    )
]
