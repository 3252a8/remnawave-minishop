from sqlalchemy import text
from sqlalchemy.engine import Connection

from .engine import Migration


def _upgrade(connection: Connection) -> None:
    connection.execute(
        text(
            "ALTER TABLE home_banners ADD COLUMN IF NOT EXISTS audience_targets "
            "JSON NOT NULL DEFAULT '[]'"
        )
    )


CHAIN_0149_HOME_BANNER_AUDIENCES = [
    Migration("0149_home_banner_audiences", "Add audience targeting to home banners", _upgrade)
]
