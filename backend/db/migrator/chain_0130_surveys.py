from sqlalchemy import text
from sqlalchemy.engine import Connection

from .engine import Migration


def _upgrade(connection: Connection) -> None:
    connection.execute(
        text("""
        CREATE TABLE IF NOT EXISTS surveys (
          id SERIAL PRIMARY KEY, request_key VARCHAR(36) NOT NULL UNIQUE,
          question VARCHAR(400) NOT NULL, options JSON NOT NULL, targets JSON NOT NULL,
          mode VARCHAR(8) NOT NULL, benefit JSON NOT NULL, closed BOOLEAN NOT NULL DEFAULT FALSE,
          created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
        )
    """)
    )
    connection.execute(
        text("""
        CREATE TABLE IF NOT EXISTS survey_recipients (
          survey_id INTEGER NOT NULL REFERENCES surveys(id) ON DELETE CASCADE,
          user_id BIGINT NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
          choice INTEGER, voted_at TIMESTAMPTZ, promo_code VARCHAR(64),
          PRIMARY KEY (survey_id,user_id)
        )
    """)
    )
    connection.execute(
        text(
            "CREATE INDEX IF NOT EXISTS ix_survey_recipients_user "
            "ON survey_recipients(user_id,survey_id)"
        )
    )


CHAIN_0130_SURVEYS = [Migration("0130_surveys", "Create surveys and recipient votes", _upgrade)]
