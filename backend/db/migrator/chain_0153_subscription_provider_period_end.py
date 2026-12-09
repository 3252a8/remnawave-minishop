"""Remember the provider's own end of a provider-measured subscription term."""

from sqlalchemy import text
from sqlalchemy.engine import Connection

from .engine import Migration


def _upgrade(connection: Connection) -> None:
    # Nullable without a backfill: existing terms carry nothing until they renew.
    connection.execute(
        text(
            "ALTER TABLE subscriptions ADD COLUMN IF NOT EXISTS provider_period_end_at "
            "TIMESTAMP WITH TIME ZONE"
        )
    )


CHAIN_0153_SUBSCRIPTION_PROVIDER_PERIOD_END = [
    Migration(
        "0153_subscription_provider_period_end",
        "Remember the provider's own end of a provider-measured subscription term",
        _upgrade,
    )
]
