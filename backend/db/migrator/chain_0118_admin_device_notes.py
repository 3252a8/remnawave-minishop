"""Store device notes separately from customer-visible names."""

from sqlalchemy import text
from sqlalchemy.engine import Connection

from .engine import Migration


def _upgrade(connection: Connection) -> None:
    connection.execute(
        text("""
        CREATE TABLE IF NOT EXISTS admin_device_notes (
            user_id BIGINT NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
            device_token VARCHAR(32) NOT NULL,
            note VARCHAR(500) NOT NULL,
            PRIMARY KEY (user_id, device_token)
        )
    """)
    )


CHAIN_0118_ADMIN_DEVICE_NOTES = [
    Migration("0118_admin_device_notes", "Store private notes on registered devices", _upgrade)
]
