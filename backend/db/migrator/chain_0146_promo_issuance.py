from sqlalchemy import text
from sqlalchemy.engine import Connection

from .engine import Migration


def _upgrade(connection: Connection) -> None:
    connection.execute(
        text(
            "ALTER TABLE promo_codes ADD COLUMN IF NOT EXISTS issuer_plugin_id VARCHAR(64), "
            "ADD COLUMN IF NOT EXISTS issuance_reason VARCHAR(128)"
        )
    )


CHAIN_0146_PROMO_ISSUANCE = [
    Migration("0146_promo_issuance", "Store the issuing plugin and reason for codes", _upgrade)
]
