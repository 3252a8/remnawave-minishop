"""Daily observed subscription audience. Earlier days cannot be reconstructed."""

from sqlalchemy.engine import Connection

from db.audience_snapshot import AudienceSnapshot

from .engine import Migration


def _upgrade(connection: Connection) -> None:
    AudienceSnapshot.__table__.create(connection, checkfirst=True)


CHAIN_0134_AUDIENCE_SNAPSHOTS = [
    Migration("0134_audience_snapshots", "Daily active users", _upgrade)
]
