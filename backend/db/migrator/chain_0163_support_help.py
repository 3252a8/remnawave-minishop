"""Link support tickets to help articles and remember whom an article helped."""

from sqlalchemy import inspect, text
from sqlalchemy.engine import Connection

from .engine import Migration


def _upgrade(connection: Connection) -> None:
    columns = {column["name"] for column in inspect(connection).get_columns("support_tickets")}
    if "help_article" not in columns:
        connection.execute(text("ALTER TABLE support_tickets ADD COLUMN help_article VARCHAR(256)"))
    # The votes leave with their customer by the database's own rule, so an older release,
    # which knows nothing about this table, can still delete and merge accounts.
    connection.execute(
        text("""
        CREATE TABLE IF NOT EXISTS support_help_votes (
            slug VARCHAR(256) NOT NULL,
            user_id BIGINT NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
            created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
            PRIMARY KEY (slug, user_id)
        )
        """)
    )
    connection.execute(
        text(
            "CREATE INDEX IF NOT EXISTS ix_support_help_votes_user_id "
            "ON support_help_votes (user_id)"
        )
    )


CHAIN_0163_SUPPORT_HELP = [
    Migration(
        "0163_support_help",
        "Link support tickets to help articles and remember whom an article helped",
        _upgrade,
    )
]
