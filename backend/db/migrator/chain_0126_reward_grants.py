"""Persist reward promises, delivery progress and the balance credit kind."""

from sqlalchemy import text
from sqlalchemy.engine import Connection

from .engine import Migration


def _upgrade(connection: Connection) -> None:
    connection.execute(
        text("""
        CREATE TABLE IF NOT EXISTS reward_grants (
            id SERIAL PRIMARY KEY,
            user_id BIGINT NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
            source VARCHAR(32) NOT NULL, event_key VARCHAR(180) NOT NULL,
            days INTEGER NOT NULL, regular_bytes BIGINT NOT NULL, premium_bytes BIGINT NOT NULL,
            permanent BOOLEAN NOT NULL, amount_minor BIGINT NOT NULL, currency VARCHAR(16) NOT NULL,
            tariff_key VARCHAR(128), status VARCHAR(16) NOT NULL, attempts INTEGER NOT NULL,
            last_error VARCHAR(64), next_attempt_at TIMESTAMPTZ, target_end_date TIMESTAMPTZ,
            days_applied BOOLEAN NOT NULL, traffic_applied BOOLEAN NOT NULL,
            skip_days BOOLEAN NOT NULL, skip_traffic BOOLEAN NOT NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(), applied_at TIMESTAMPTZ,
            CONSTRAINT uq_reward_grants_event UNIQUE(user_id, source, event_key)
        )
    """)
    )
    connection.execute(
        text(
            "CREATE INDEX IF NOT EXISTS ix_reward_grants_pending "
            "ON reward_grants(status,next_attempt_at,id)"
        )
    )
    connection.execute(
        text(
            "ALTER TABLE user_balance_ledger_entries "
            "DROP CONSTRAINT IF EXISTS ck_user_balance_ledger_kind"
        )
    )
    connection.execute(
        text("""
        ALTER TABLE user_balance_ledger_entries ADD CONSTRAINT ck_user_balance_ledger_kind CHECK (
            kind IN ('payment_topup', 'payment_topup_reversal', 'admin_adjustment',
            'checkout_spend',
            'checkout_spend_release', 'gift_refund', 'partner_conversion_in',
            'partner_conversion_out',
            'extension_grant', 'extension_purchase', 'extension_refund', 'reward_grant'))
    """)
    )


CHAIN_0126_REWARD_GRANTS = [
    Migration("0126_reward_grants", "Record account reward grants", _upgrade)
]
