"""Keep full theme keys and original file names when matching checkout templates."""

from sqlalchemy import text
from sqlalchemy.engine import Connection

from .engine import Migration


def _upgrade(connection: Connection) -> None:
    connection.execute(text("ALTER TABLE checkout_layouts ALTER COLUMN origin TYPE VARCHAR(512)"))


CHAIN_0169_CHECKOUT_LAYOUT_SOURCE_NAMES = [
    Migration(
        "0169_checkout_layout_source_names",
        "Store full theme keys and checkout template file names",
        _upgrade,
    )
]
