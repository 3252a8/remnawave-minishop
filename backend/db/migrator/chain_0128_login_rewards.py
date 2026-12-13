"""Remember already used login methods, including pre-upgrade registrations."""

from sqlalchemy import text
from sqlalchemy.engine import Connection

from .engine import Migration


def _upgrade(connection: Connection) -> None:
    connection.execute(
        text("""
        CREATE TABLE IF NOT EXISTS login_reward_methods (
            user_id BIGINT NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
            method VARCHAR(32) NOT NULL, PRIMARY KEY (user_id,method)
        )
    """)
    )
    connection.execute(
        text("CREATE TABLE IF NOT EXISTS login_reward_subjects (digest VARCHAR(64) PRIMARY KEY)")
    )
    identities = """
        SELECT user_id, 'email' AS method, lower(trim(email)) AS subject FROM users
          WHERE email IS NOT NULL AND email_verified_at IS NOT NULL
        UNION ALL SELECT user_id, 'telegram', telegram_id::text FROM users
          WHERE telegram_id IS NOT NULL
        UNION ALL SELECT user_id, provider, subject FROM user_external_identities
        UNION ALL SELECT user_id, 'passkey', credential_id FROM user_passkey_credentials
    """
    connection.execute(
        text(
            "INSERT INTO login_reward_methods(user_id,method) "
            "SELECT user_id,method FROM (" + identities + ") existing ON CONFLICT DO NOTHING"
        )
    )
    connection.execute(
        text(
            "INSERT INTO login_reward_subjects(digest) "
            "SELECT encode(sha256(convert_to(method || ':' || subject, 'UTF8')), 'hex') "
            "FROM (" + identities + ") existing ON CONFLICT DO NOTHING"
        )
    )


CHAIN_0128_LOGIN_REWARDS = [
    Migration("0128_login_rewards", "Record first linked login methods", _upgrade)
]
