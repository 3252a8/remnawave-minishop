from sqlalchemy import text
from sqlalchemy.engine import Connection

from .engine import Migration


def _upgrade(connection: Connection) -> None:
    connection.execute(text("ALTER TABLE home_banners ADD COLUMN IF NOT EXISTS color VARCHAR(7)"))
    connection.execute(text("ALTER TABLE home_banners ADD COLUMN IF NOT EXISTS icon VARCHAR(64)"))
    connection.execute(
        text("ALTER TABLE home_banners ADD COLUMN IF NOT EXISTS icon_custom_emoji_id VARCHAR(20)")
    )


CHAIN_0139_HOME_BANNER_APPEARANCE = [
    Migration("0139_home_banner_appearance", "Set announcement color and emoji", _upgrade)
]
