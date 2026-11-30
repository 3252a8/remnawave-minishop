from sqlalchemy import text
from sqlalchemy.engine import Connection

from .engine import Migration


def _upgrade(connection: Connection) -> None:
    for statement in (
        "ALTER TABLE surveys ADD COLUMN IF NOT EXISTS questions JSON",
        "ALTER TABLE surveys ADD COLUMN IF NOT EXISTS appearance JSON",
        "ALTER TABLE survey_recipients ADD COLUMN IF NOT EXISTS answers JSON",
        "ALTER TABLE admin_broadcasts ADD COLUMN IF NOT EXISTS survey_id INTEGER "
        "REFERENCES surveys(id) ON DELETE SET NULL",
    ):
        connection.execute(text(statement))


CHAIN_0141_SURVEY_QUESTIONS = [
    Migration(
        "0141_survey_questions",
        "Attach surveys to broadcasts and record multiple answers",
        _upgrade,
    )
]
