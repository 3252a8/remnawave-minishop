"""Remember the external squad previously managed by the tariff."""

from sqlalchemy import text
from sqlalchemy.engine import Connection

from .engine import Migration


def _upgrade(connection: Connection) -> None:
    connection.execute(
        text(
            "ALTER TABLE subscriptions ADD COLUMN IF NOT EXISTS "
            "tariff_managed_external_uuid VARCHAR(36)"
        )
    )


CHAIN_0119_TARIFF_EXTERNAL_SQUAD = [
    Migration(
        "0119_tariff_external_squad", "Remember the external squad managed by the tariff", _upgrade
    )
]
