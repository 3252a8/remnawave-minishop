"""Keep paid entitlement dates separate from limited panel access."""

from sqlalchemy import text
from sqlalchemy.engine import Connection

from .engine import Migration


def _upgrade(connection: Connection) -> None:
    for name, kind in (
        ("grace_until", "TIMESTAMPTZ"),
        ("grace_applied_at", "TIMESTAMPTZ"),
        ("grace_finished_at", "TIMESTAMPTZ"),
        ("grace_internal_squad_uuid", "VARCHAR(36)"),
        ("grace_external_squad_uuid", "VARCHAR(36)"),
    ):
        connection.execute(
            text(f"ALTER TABLE subscriptions ADD COLUMN IF NOT EXISTS {name} {kind}")
        )
    connection.execute(
        text(
            "CREATE INDEX IF NOT EXISTS ix_subscriptions_grace_until ON subscriptions(grace_until)"
        )
    )


CHAIN_0121_SUBSCRIPTION_GRACE = [
    Migration("0121_subscription_grace", "Limited access after a paid period", _upgrade)
]
