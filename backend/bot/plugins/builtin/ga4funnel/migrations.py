"""Idempotent schema for the built-in GA4 funnel plugin."""

from __future__ import annotations

from sqlalchemy import inspect, text
from sqlalchemy.engine import Connection

from db.ga4_models import Ga4FunnelBinding, Ga4FunnelEvent, Ga4FunnelMilestone
from db.migrator import Migration


def _upgrade(connection: Connection) -> None:
    Ga4FunnelBinding.__table__.create(connection, checkfirst=True)
    Ga4FunnelEvent.__table__.create(connection, checkfirst=True)
    Ga4FunnelMilestone.__table__.create(connection, checkfirst=True)


def _upgrade_session_attribution(connection: Connection) -> None:
    inspector = inspect(connection)
    tables = set(inspector.get_table_names())
    is_postgres = connection.dialect.name == "postgresql"
    timestamp_type = "TIMESTAMP WITH TIME ZONE" if is_postgres else "DATETIME"

    if "ext_ga4funnel_bindings" in tables:
        binding_columns = {col["name"] for col in inspector.get_columns("ext_ga4funnel_bindings")}
        if "session_id" not in binding_columns:
            connection.execute(
                text("ALTER TABLE ext_ga4funnel_bindings ADD COLUMN session_id VARCHAR(32)")
            )
        if "session_seen_at" not in binding_columns:
            connection.execute(
                text(
                    "ALTER TABLE ext_ga4funnel_bindings "
                    f"ADD COLUMN session_seen_at {timestamp_type}"
                )
            )

    if "ext_ga4funnel_events" in tables:
        event_columns = {col["name"] for col in inspector.get_columns("ext_ga4funnel_events")}
        if "session_id" not in event_columns:
            connection.execute(
                text("ALTER TABLE ext_ga4funnel_events ADD COLUMN session_id VARCHAR(32)")
            )


CHAIN_GA4FUNNEL = [
    Migration(
        id="ga4funnel.0001_initial",
        description="Persist GA4 bindings, funnel events and confirmed milestones",
        upgrade=_upgrade,
    ),
    Migration(
        id="ga4funnel.0002_session_attribution",
        description="Store GA4 browser session IDs on bindings and funnel events",
        upgrade=_upgrade_session_attribution,
    ),
]


__all__ = ["CHAIN_GA4FUNNEL"]
