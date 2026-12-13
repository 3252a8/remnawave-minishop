from sqlalchemy import text
from sqlalchemy.engine import Connection

from .engine import Migration


def _upgrade(connection: Connection) -> None:
    for table in ("promo_codes", "promo_code_activations"):
        connection.execute(
            text(
                f"ALTER TABLE {table} ADD COLUMN IF NOT EXISTS balance_amount_minor BIGINT, "
                "ADD COLUMN IF NOT EXISTS balance_currency VARCHAR(16)"
            )
        )


CHAIN_0145_PROMO_BALANCE = [
    Migration("0145_promo_balance", "Store balance terms for codes and activations", _upgrade)
]
