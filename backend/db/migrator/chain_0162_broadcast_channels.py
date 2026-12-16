"""Allow two 64-character extension identifiers and their separator."""

from sqlalchemy import text
from sqlalchemy.engine import Connection

from .engine import Migration


def _upgrade(connection: Connection) -> None:
    connection.execute(
        text("ALTER TABLE admin_broadcast_deliveries ALTER COLUMN channel TYPE VARCHAR(129)")
    )


CHAIN_0162_BROADCAST_CHANNELS = [
    Migration("0162_broadcast_channels", "Store namespaced broadcast channels", _upgrade)
]
