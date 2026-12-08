from sqlalchemy import text
from sqlalchemy.engine import Connection

from .engine import Migration


def _upgrade(connection: Connection) -> None:
    # Keep the existing behavior for surveys already created.
    connection.execute(
        text(
            "ALTER TABLE surveys ADD COLUMN IF NOT EXISTS hide_answered_banner "
            "BOOLEAN NOT NULL DEFAULT FALSE"
        )
    )
    connection.execute(
        text("ALTER TABLE surveys ALTER COLUMN hide_answered_banner SET DEFAULT TRUE")
    )
    connection.execute(
        text("""
        CREATE TABLE IF NOT EXISTS home_banner_dismissals (
            user_id BIGINT NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
            banner_key VARCHAR(120) NOT NULL,
            PRIMARY KEY (user_id, banner_key)
        )
        """)
    )


CHAIN_0151_SURVEY_BANNERS = [
    Migration("0151_survey_banners", "Configure survey banners and dismiss home banners", _upgrade)
]
