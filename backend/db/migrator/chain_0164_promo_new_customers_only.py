"""Add new-customers-only restriction flag to activation codes and payment snapshots."""

from sqlalchemy import inspect, text
from sqlalchemy.engine import Connection

from .engine import Migration


def _upgrade(connection: Connection) -> None:
    inspector = inspect(connection)
    additions = {
        "promo_codes": {"new_customers_only": "BOOLEAN NOT NULL DEFAULT FALSE"},
        "payments": {"promo_new_customers_only": "BOOLEAN NOT NULL DEFAULT FALSE"},
    }
    for table, fields in additions.items():
        columns = {column["name"] for column in inspector.get_columns(table)}
        for name, definition in fields.items():
            if name not in columns:
                connection.execute(text(f"ALTER TABLE {table} ADD COLUMN {name} {definition}"))


CHAIN_0164_PROMO_NEW_CUSTOMERS_ONLY = [
    Migration(
        "0164_promo_new_customers_only",
        "Add new-customers-only restriction flag to activation codes and payment snapshots",
        _upgrade,
    )
]
