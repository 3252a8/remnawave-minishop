from sqlalchemy import text
from sqlalchemy.engine import Connection

from .engine import Migration


def _upgrade(connection: Connection) -> None:
    connection.execute(
        text("""
        CREATE TABLE IF NOT EXISTS home_banners (
            id SERIAL PRIMARY KEY, revision INTEGER NOT NULL DEFAULT 1,
            enabled BOOLEAN NOT NULL DEFAULT FALSE, tone VARCHAR(12) NOT NULL,
            texts JSON NOT NULL, starts_at TIMESTAMPTZ, ends_at TIMESTAMPTZ
        )
    """)
    )


CHAIN_0123_HOME_BANNERS = [Migration("0123_home_banners", "Add scheduled home banners", _upgrade)]
