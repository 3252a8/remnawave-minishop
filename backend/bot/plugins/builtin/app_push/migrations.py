"""Append-only migrations for the built-in App Push plugin."""

from __future__ import annotations

from sqlalchemy.engine import Connection

from db.migrator import Migration


def _upgrade_0001(connection: Connection) -> None:
    from db.app_push_models import AppPushDelivery, AppPushDevice

    AppPushDevice.__table__.create(connection, checkfirst=True)
    AppPushDelivery.__table__.create(connection, checkfirst=True)


APP_PUSH_MIGRATIONS: list[Migration] = [
    Migration(
        id="app_push.0001_initial",
        description="Encrypted native App Push devices and durable delivery queue",
        upgrade=_upgrade_0001,
    ),
]

__all__ = ["APP_PUSH_MIGRATIONS"]
