"""Keep initial channel verification independent of the latest observed membership."""

from sqlalchemy import text
from sqlalchemy.engine import Connection

from .engine import Migration


def _upgrade(connection: Connection) -> None:
    connection.execute(
        text(
            "ALTER TABLE users ADD COLUMN IF NOT EXISTS channel_first_verified_for BIGINT, "
            "ADD COLUMN IF NOT EXISTS channel_first_verified_telegram_id BIGINT"
        )
    )
    connection.execute(
        text(
            "UPDATE users SET channel_first_verified_for = channel_subscription_verified_for, "
            "channel_first_verified_telegram_id = telegram_id WHERE channel_subscription_verified "
            "AND channel_subscription_verified_for IS NOT NULL AND telegram_id IS NOT NULL"
        )
    )


CHAIN_0132_INITIAL_CHANNEL_MEMBERSHIP = [
    Migration("0132_initial_channel_membership", "Remember initial channel verification", _upgrade)
]
