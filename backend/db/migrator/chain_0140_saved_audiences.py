from sqlalchemy.engine import Connection

from db.client_audience import SavedAudience

from .engine import Migration


def _upgrade(connection: Connection) -> None:
    SavedAudience.__table__.create(connection, checkfirst=True)


CHAIN_0140_SAVED_AUDIENCES = [
    Migration("0140_saved_audiences", "Save named marketing audience filters", _upgrade)
]
