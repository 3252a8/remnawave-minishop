"""Remember the promo code that activated a subscription."""

from sqlalchemy import inspect, text
from sqlalchemy.engine import Connection

from .engine import Migration


def _upgrade(connection: Connection) -> None:
    columns = {column["name"] for column in inspect(connection).get_columns("subscriptions")}
    if "promo_code_id" not in columns:
        connection.execute(
            text(
                "ALTER TABLE subscriptions ADD COLUMN promo_code_id "
                "INTEGER REFERENCES promo_codes(promo_code_id) ON DELETE SET NULL"
            )
        )


CHAIN_0164_SUBSCRIPTION_PROMO_CODE = [
    Migration(
        "0164_subscription_promo_code",
        "Remember the promo code that activated a subscription",
        _upgrade,
    )
]
