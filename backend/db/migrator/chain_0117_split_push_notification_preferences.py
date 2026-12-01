"""Split per-user push notification preferences into system and marketing toggles."""

from sqlalchemy import inspect, text
from sqlalchemy.engine import Connection

from .engine import Migration


def _migration_0117_split_push_notification_preferences(connection: Connection) -> None:
    inspector = inspect(connection)
    if "users" not in set(inspector.get_table_names()):
        return
    columns = {column["name"] for column in inspector.get_columns("users")}
    added: list[str] = []
    for column_name in (
        "system_notifications_push_enabled",
        "marketing_notifications_push_enabled",
    ):
        if column_name not in columns:
            connection.execute(
                text(f"ALTER TABLE users ADD COLUMN {column_name} BOOLEAN NOT NULL DEFAULT TRUE")
            )
            added.append(column_name)
    if added and "push_notifications_enabled" in columns:
        assignments = ", ".join(
            f"{column_name} = push_notifications_enabled" for column_name in added
        )
        connection.execute(text(f"UPDATE users SET {assignments}"))


CHAIN_0117_SPLIT_PUSH_NOTIFICATION_PREFERENCES: list[Migration] = [
    Migration(
        id="0117_split_push_notification_preferences",
        description="Add split system and marketing push notification preferences",
        upgrade=_migration_0117_split_push_notification_preferences,
    )
]
