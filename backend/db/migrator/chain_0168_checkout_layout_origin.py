"""Mark the checkout templates that came with a theme."""

from sqlalchemy import text
from sqlalchemy.engine import Connection

from .engine import Migration


def _upgrade(connection: Connection) -> None:
    # NULL: made in this shop. `theme:<key>/<file>`: installed from that file of a theme.
    connection.execute(
        text("ALTER TABLE checkout_layouts ADD COLUMN IF NOT EXISTS origin VARCHAR(80)")
    )


CHAIN_0168_CHECKOUT_LAYOUT_ORIGIN = [
    Migration(
        "0168_checkout_layout_origin",
        "Mark the checkout templates that came with a theme",
        _upgrade,
    )
]
