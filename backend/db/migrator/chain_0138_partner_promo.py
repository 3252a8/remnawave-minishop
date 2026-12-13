"""At most one active first-purchase code per partner."""

from sqlalchemy import text
from sqlalchemy.engine import Connection

from .engine import Migration


def _upgrade(connection: Connection) -> None:
    connection.execute(
        text(
            "ALTER TABLE promo_codes ADD COLUMN IF NOT EXISTS partner_id "
            "BIGINT REFERENCES partner_profiles(partner_id) ON DELETE RESTRICT"
        )
    )
    connection.execute(
        text(
            "ALTER TABLE promo_codes ADD COLUMN IF NOT EXISTS partner_enabled "
            "BOOLEAN NOT NULL DEFAULT FALSE"
        )
    )
    connection.execute(
        text(
            "ALTER TABLE payments ADD COLUMN IF NOT EXISTS partner_first_purchase_promo "
            "BOOLEAN NOT NULL DEFAULT FALSE"
        )
    )
    connection.execute(
        text(
            "CREATE UNIQUE INDEX IF NOT EXISTS uq_promo_active_partner "
            "ON promo_codes(partner_id) WHERE partner_enabled AND is_active "
            "AND archived_at IS NULL"
        )
    )


CHAIN_0138_PARTNER_PROMO = [
    Migration("0138_partner_promo", "Partner first-purchase discounts", _upgrade)
]
