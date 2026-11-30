"""Advertising changes recorded in the same transaction as the campaign update."""

import json

from sqlalchemy.ext.asyncio import AsyncSession

from db.advertising_models import AdAudit


def audit(
    session: AsyncSession,
    campaign_id: int | None,
    actor_id: int,
    action: str,
    details: dict[str, object] | None = None,
) -> None:
    session.add(
        AdAudit(
            campaign_id=campaign_id,
            actor_id=actor_id,
            action=action,
            details_json=json.dumps(details or {}, default=str),
        )
    )
