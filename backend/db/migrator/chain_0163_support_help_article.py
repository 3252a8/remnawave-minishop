"""Remember the help article a support ticket was opened from."""

from sqlalchemy import inspect, text
from sqlalchemy.engine import Connection

from .engine import Migration


def _upgrade(connection: Connection) -> None:
    columns = {column["name"] for column in inspect(connection).get_columns("support_tickets")}
    if "help_article" not in columns:
        connection.execute(text("ALTER TABLE support_tickets ADD COLUMN help_article VARCHAR(256)"))


CHAIN_0163_SUPPORT_HELP_ARTICLE = [
    Migration("0163_support_help_article", "Link support tickets to help articles", _upgrade)
]
