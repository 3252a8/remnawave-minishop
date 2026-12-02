from sqlalchemy import text
from sqlalchemy.engine import Connection

from .engine import Migration


def _upgrade(connection: Connection) -> None:
    connection.execute(text("ALTER TABLE support_tickets ALTER COLUMN category TYPE VARCHAR(129)"))


CHAIN_0147_SUPPORT_CATEGORIES = [
    Migration("0147_support_categories", "Allow plugin identities in support categories", _upgrade)
]
