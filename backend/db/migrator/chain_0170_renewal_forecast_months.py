"""Keep the renewal forecast made before each month."""

from sqlalchemy.engine import Connection

from db.renewal_forecast import RenewalForecastMonth

from .engine import Migration


def _upgrade(connection: Connection) -> None:
    RenewalForecastMonth.__table__.create(connection, checkfirst=True)


CHAIN_0170_RENEWAL_FORECAST_MONTHS = [
    Migration(
        "0170_renewal_forecast_months", "Keep the renewal forecast made before each month", _upgrade
    )
]
