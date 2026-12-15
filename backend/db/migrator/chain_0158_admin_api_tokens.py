from sqlalchemy import text
from sqlalchemy.engine import Connection

from .engine import Migration


def _upgrade(connection: Connection) -> None:
    connection.execute(
        text(
            """
            CREATE TABLE IF NOT EXISTS admin_api_tokens (
                token_id SERIAL PRIMARY KEY,
                owner_user_id BIGINT NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
                name VARCHAR(64) NOT NULL,
                token_hash VARCHAR(64) NOT NULL UNIQUE,
                token_hint VARCHAR(8) NOT NULL,
                scopes JSON NOT NULL,
                created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
                expires_at TIMESTAMPTZ NULL,
                last_used_at TIMESTAMPTZ NULL,
                last_used_ip VARCHAR(64) NULL,
                revoked_at TIMESTAMPTZ NULL,
                revoked_by BIGINT NULL REFERENCES users(user_id) ON DELETE SET NULL
            )
            """
        )
    )
    connection.execute(
        text(
            "CREATE INDEX IF NOT EXISTS ix_admin_api_tokens_owner_user_id "
            "ON admin_api_tokens (owner_user_id)"
        )
    )


CHAIN_0158_ADMIN_API_TOKENS = [
    Migration(
        "0158_admin_api_tokens",
        "Add scoped API tokens for connecting agents to the admin API",
        _upgrade,
    )
]
