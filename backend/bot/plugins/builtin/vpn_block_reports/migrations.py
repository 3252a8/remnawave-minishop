"""Append-only migrations for the built-in VPN Block Reports plugin."""

from __future__ import annotations

from sqlalchemy.engine import Connection

from db.migrator import Migration


def _upgrade_0001(connection: Connection) -> None:
    from db.vpn_block_report_models import VpnBlockReport

    VpnBlockReport.__table__.create(connection, checkfirst=True)


VPN_BLOCK_REPORTS_MIGRATIONS: list[Migration] = [
    Migration(
        id="vpn_block_reports.0001_initial",
        description="Automatic VPN block diagnostic reports table",
        upgrade=_upgrade_0001,
    ),
]

__all__ = ["VPN_BLOCK_REPORTS_MIGRATIONS"]
