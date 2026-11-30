"""Compact PostgreSQL versions fence a full panel snapshot against new purchases."""

from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import String, cast, literal_column, or_, select, tuple_, update
from sqlalchemy.ext.asyncio import AsyncSession

from db.models import Subscription


@dataclass
class SubscriptionSnapshot:
    versions: dict[int, str] = field(default_factory=dict)
    active_by_panel: dict[str, list[int]] = field(default_factory=dict)

    def siblings_filter(self, panel_uuid: str) -> Any:
        candidates = self.active_by_panel.get(panel_uuid, [])
        return tuple_(Subscription.subscription_id, cast(literal_column("xmin"), String)).in_(
            [(sub_id, self.versions[sub_id]) for sub_id in candidates]
        )


async def capture_subscription_snapshot(session: AsyncSession) -> SubscriptionSnapshot | None:
    if not isinstance(session, AsyncSession):
        return None
    rows = await session.execute(
        select(
            Subscription.subscription_id,
            Subscription.panel_user_uuid,
            Subscription.is_active,
            cast(literal_column("xmin"), String),
        )
    )
    snapshot = SubscriptionSnapshot()
    for sub_id, panel_id, active, version in rows:
        snapshot.versions[sub_id] = version
        if active:
            snapshot.active_by_panel.setdefault(panel_id, []).append(sub_id)
    # No open DB transaction while streaming the remote panel.
    await session.commit()
    return snapshot


async def deactivate_replaced_panel_rows(
    session: AsyncSession,
    panel_uuid: str,
    subscription_uuid_from_panel: str,
    existing_sub_by_uuid: Subscription | None,
    subscription_snapshot: SubscriptionSnapshot | None,
) -> None:
    deactivate_stmt = update(Subscription).where(
        Subscription.panel_user_uuid == panel_uuid,
        Subscription.is_active.is_(True),
    )
    if existing_sub_by_uuid is not None:
        deactivate_stmt = deactivate_stmt.where(
            Subscription.subscription_id != existing_sub_by_uuid.subscription_id
        )
    else:
        deactivate_stmt = deactivate_stmt.where(
            or_(
                Subscription.panel_subscription_uuid != subscription_uuid_from_panel,
                Subscription.panel_subscription_uuid.is_(None),
            )
        )
    candidates = (
        subscription_snapshot.active_by_panel.get(panel_uuid, [])
        if subscription_snapshot is not None
        else None
    )
    if candidates is None or any(
        sub_id != getattr(existing_sub_by_uuid, "subscription_id", None) for sub_id in candidates
    ):
        if subscription_snapshot is not None:
            deactivate_stmt = deactivate_stmt.where(
                subscription_snapshot.siblings_filter(panel_uuid)
            )
        await session.execute(
            deactivate_stmt.values(
                is_active=False,
                status_from_panel="INACTIVE",
            )
        )
