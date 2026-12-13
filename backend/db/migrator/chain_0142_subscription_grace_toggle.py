from sqlalchemy import text
from sqlalchemy.engine import Connection

from .engine import Migration


def _upgrade(connection: Connection) -> None:
    # Override values are JSON-encoded scalars. Earlier admin versions saved integers.
    connection.execute(
        text("""
        INSERT INTO app_setting_overrides (key, value, updated_at, updated_by)
        SELECT 'SUBSCRIPTION_GRACE_ENABLED',
               CASE WHEN trim(value) = '0' THEN 'false' ELSE 'true' END,
               updated_at, updated_by
        FROM app_setting_overrides
        WHERE key = 'SUBSCRIPTION_GRACE_DAYS' AND trim(value) ~ '^(0|[1-9]|[12][0-9]|30)$'
        ON CONFLICT (key) DO NOTHING
    """)
    )
    connection.execute(
        text("""
        UPDATE app_setting_overrides SET value = '3'
        WHERE key = 'SUBSCRIPTION_GRACE_DAYS' AND trim(value) = '0'
    """)
    )


CHAIN_0142_SUBSCRIPTION_GRACE_TOGGLE = [
    Migration(
        "0142_subscription_grace_toggle", "Preserve the independent grace period toggle", _upgrade
    )
]
