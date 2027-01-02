"""Count the traffic that people spend from the owner's allowances."""

from sqlalchemy import text
from sqlalchemy.engine import Connection

from .engine import Migration


def _upgrade(connection: Connection) -> None:
    for column in (
        "traffic_used_bytes BIGINT NOT NULL DEFAULT 0",
        "traffic_mark_bytes BIGINT",
        "traffic_profile VARCHAR(64)",
        "premium_used_bytes BIGINT NOT NULL DEFAULT 0",
        "premium_shift_bytes BIGINT NOT NULL DEFAULT 0",
        "premium_period DATE",
        "premium_profile VARCHAR(64)",
        "premium_left_bytes BIGINT",
    ):
        connection.execute(text(f"ALTER TABLE family_members ADD COLUMN IF NOT EXISTS {column}"))


CHAIN_0173_FAMILY_TRAFFIC = [
    Migration("0173_family_traffic", "Count traffic spent with shared access", _upgrade)
]
