from sqlalchemy.engine import Connection

from db.renewal_forecast import RenewalForecast

from .engine import Migration


def _upgrade(connection: Connection) -> None:
    RenewalForecast.__table__.create(connection, checkfirst=True)


CHAIN_0135_RENEWAL_FORECAST = [
    Migration("0135_renewal_forecast", "Renewal forecast by reporting currency", _upgrade)
]
