from sqlalchemy import text
from sqlalchemy.engine import Connection

from .engine import Migration


def _upgrade(connection: Connection) -> None:
    connection.execute(text("ALTER TABLE surveys ADD COLUMN IF NOT EXISTS audience_targets JSON"))
    connection.execute(
        text(
            "ALTER TABLE survey_recipients ADD COLUMN IF NOT EXISTS invited "
            "BOOLEAN NOT NULL DEFAULT TRUE"
        )
    )


CHAIN_0148_SURVEY_AUDIENCES = [
    Migration("0148_survey_audiences", "Add configurable survey visibility", _upgrade)
]
