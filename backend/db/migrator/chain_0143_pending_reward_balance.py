from sqlalchemy import text
from sqlalchemy.engine import Connection

from .engine import Migration


def _upgrade(connection: Connection) -> None:
    connection.execute(
        text(
            "ALTER TABLE reward_grants ADD COLUMN IF NOT EXISTS balance_pending "
            "BOOLEAN NOT NULL DEFAULT FALSE"
        )
    )


CHAIN_0143_PENDING_REWARD_BALANCE = [
    Migration(
        "0143_pending_reward_balance", "Track promised balance rewards awaiting delivery", _upgrade
    )
]
