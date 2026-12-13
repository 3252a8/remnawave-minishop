from sqlalchemy import text
from sqlalchemy.engine import Connection

from .engine import Migration


def _upgrade(connection: Connection) -> None:
    connection.execute(
        text("""
        CREATE TABLE IF NOT EXISTS survey_promo_deliveries (
            promo_code_id INTEGER NOT NULL REFERENCES promo_codes(promo_code_id) ON DELETE CASCADE,
            channel VARCHAR(8) NOT NULL,
            attempts INTEGER NOT NULL DEFAULT 0,
            next_attempt_at TIMESTAMPTZ DEFAULT NOW(),
            sent_at TIMESTAMPTZ,
            PRIMARY KEY (promo_code_id, channel)
        )
        """)
    )
    connection.execute(
        text(
            "CREATE INDEX IF NOT EXISTS ix_survey_promo_deliveries_pending "
            "ON survey_promo_deliveries (next_attempt_at)"
        )
    )


CHAIN_0150_SURVEY_PROMO_DELIVERIES = [
    Migration("0150_survey_promo_deliveries", "Queue survey promo notifications", _upgrade)
]
