"""Store checkout appearance templates, their pictures and the active template."""

from sqlalchemy import text
from sqlalchemy.engine import Connection

from .engine import Migration


def _upgrade(connection: Connection) -> None:
    connection.execute(
        text("""
        CREATE TABLE IF NOT EXISTS checkout_layouts (
            id SERIAL PRIMARY KEY,
            key VARCHAR(40) NOT NULL UNIQUE,
            name JSON NOT NULL DEFAULT '{}',
            based_on VARCHAR(40),
            layout JSON NOT NULL DEFAULT '{}',
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
        )
        """)
    )
    connection.execute(
        text("""
        CREATE TABLE IF NOT EXISTS checkout_layout_assets (
            sha256 VARCHAR(64) PRIMARY KEY,
            content_type VARCHAR(32) NOT NULL,
            body BYTEA NOT NULL,
            size INTEGER NOT NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
        )
        """)
    )
    # One row; no row or NULL keeps today's classic checkout after the upgrade.
    connection.execute(
        text("""
        CREATE TABLE IF NOT EXISTS checkout_layout_state (
            id SMALLINT PRIMARY KEY DEFAULT 1,
            active_key VARCHAR(40),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            CONSTRAINT ck_checkout_layout_state_single_row CHECK (id = 1)
        )
        """)
    )


CHAIN_0157_CHECKOUT_LAYOUTS = [
    Migration(
        "0157_checkout_layouts",
        "Store checkout appearance templates, their pictures and the active template",
        _upgrade,
    )
]
