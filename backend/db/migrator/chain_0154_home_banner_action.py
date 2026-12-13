from sqlalchemy import text
from sqlalchemy.engine import Connection

from .engine import Migration


def _upgrade(connection: Connection) -> None:
    connection.execute(text("ALTER TABLE home_banners ADD COLUMN IF NOT EXISTS action JSON"))


CHAIN_0154_HOME_BANNER_ACTION = [
    Migration("0154_home_banner_action", "Add an optional action button to home banners", _upgrade)
]
