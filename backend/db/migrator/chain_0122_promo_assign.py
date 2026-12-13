"""Record the target and both sides of a promotional tariff change."""

from sqlalchemy import text
from sqlalchemy.engine import Connection

from .engine import Migration


def _upgrade(connection: Connection) -> None:
    for table, column, kind in (
        ("promo_codes", "target_tariff_key", "VARCHAR(128)"),
        ("promo_code_activations", "from_tariff_key", "VARCHAR(128)"),
        ("promo_code_activations", "to_tariff_key", "VARCHAR(128)"),
        (
            "tariff_changes",
            "promo_code_id",
            "INTEGER REFERENCES promo_codes(promo_code_id) ON DELETE SET NULL",
        ),
    ):
        connection.execute(text(f"ALTER TABLE {table} ADD COLUMN IF NOT EXISTS {column} {kind}"))


CHAIN_0122_PROMO_ASSIGN = [
    Migration("0122_promo_assign", "Assign a subscription tariff by promo code", _upgrade)
]
