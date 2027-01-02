"""Let a customer give part of their devices to people with their own accounts."""

from sqlalchemy import text
from sqlalchemy.engine import Connection

from db.family_models import FamilyMember

from .engine import Migration


def _upgrade(connection: Connection) -> None:
    FamilyMember.__table__.create(connection, checkfirst=True)
    connection.execute(
        text(
            "ALTER TABLE subscriptions "
            "ADD COLUMN IF NOT EXISTS family_devices INTEGER NOT NULL DEFAULT 0"
        )
    )


CHAIN_0171_FAMILY_ACCESS = [
    Migration("0171_family_access", "Give part of a subscription's devices to others", _upgrade)
]
