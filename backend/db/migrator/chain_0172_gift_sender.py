"""Let the buyer of a gift show their name to its recipient."""

from sqlalchemy import text
from sqlalchemy.engine import Connection

from .engine import Migration


def _upgrade(connection: Connection) -> None:
    # Only the permission: the name is read from the buyer's account when it is shown.
    connection.execute(
        text(
            "ALTER TABLE subscription_gifts "
            "ADD COLUMN IF NOT EXISTS show_sender BOOLEAN NOT NULL DEFAULT false"
        )
    )


CHAIN_0172_GIFT_SENDER = [
    Migration("0172_gift_sender", "Let the buyer of a gift show their name", _upgrade)
]
