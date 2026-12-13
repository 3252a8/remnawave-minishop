"""User consent for inactive device cleanup."""

from sqlalchemy import text
from sqlalchemy.engine import Connection

from .engine import Migration


def _upgrade(connection: Connection) -> None:
    connection.execute(
        text(
            "ALTER TABLE users ADD COLUMN IF NOT EXISTS inactive_device_cleanup "
            "BOOLEAN NOT NULL DEFAULT FALSE"
        )
    )


CHAIN_0120_DEVICE_CLEANUP = [
    Migration("0120_device_cleanup", "Store device cleanup consent", _upgrade)
]
