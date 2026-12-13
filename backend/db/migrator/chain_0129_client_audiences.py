from sqlalchemy.engine import Connection

from db.client_audience import ClientAudience

from .engine import Migration


def _upgrade(connection: Connection) -> None:
    ClientAudience.__table__.create(connection, checkfirst=True)


CHAIN_0129_CLIENT_AUDIENCES = [
    Migration("0129_client_audiences", "Save broadcast audiences by client version", _upgrade)
]
