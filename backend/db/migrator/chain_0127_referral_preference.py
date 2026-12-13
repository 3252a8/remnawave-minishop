"""Keep each inviter's preference for future qualifying purchases."""

from sqlalchemy import text
from sqlalchemy.engine import Connection

from .engine import Migration


def _upgrade(connection: Connection) -> None:
    connection.execute(
        text(
            "ALTER TABLE users ADD COLUMN IF NOT EXISTS "
            "referral_reward_balance BOOLEAN NOT NULL DEFAULT FALSE"
        )
    )


CHAIN_0127_REFERRAL_PREFERENCE = [
    Migration("0127_referral_preference", "Remember referral reward preference", _upgrade)
]
