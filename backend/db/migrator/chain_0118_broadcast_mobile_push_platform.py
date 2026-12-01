"""Optional platform targeting for mobile_push admin broadcasts."""

from sqlalchemy import inspect, text
from sqlalchemy.engine import Connection

from .engine import Migration


def _migration_0118_broadcast_mobile_push_platform(connection: Connection) -> None:
    inspector = inspect(connection)
    if "admin_broadcasts" not in set(inspector.get_table_names()):
        return
    columns = {column["name"] for column in inspector.get_columns("admin_broadcasts")}
    if "mobile_push_platform" in columns:
        return
    connection.execute(
        text(
            "ALTER TABLE admin_broadcasts "
            "ADD COLUMN mobile_push_platform VARCHAR(16) NOT NULL DEFAULT 'all'"
        )
    )


CHAIN_0118_BROADCAST_MOBILE_PUSH_PLATFORM: list[Migration] = [
    Migration(
        id="0118_broadcast_mobile_push_platform",
        description="Add optional platform filter for mobile_push admin broadcasts",
        upgrade=_migration_0118_broadcast_mobile_push_platform,
    )
]
