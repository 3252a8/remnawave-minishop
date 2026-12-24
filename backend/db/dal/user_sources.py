"""Where a user came from: a partner, an invitation, an ad campaign or on their own.

A user with several sources counts once, under the first that applies: a partner's
attribution, then an invitation, then an ad campaign.
"""

from datetime import datetime
from typing import Final

from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql.elements import ColumnElement

from db.activity_models import AdAttribution
from db.models import User
from db.partner_models import PartnerClient

from .user_subscription_segments import active_subscription_exists_for_user

USER_SOURCES: Final = ("partner", "invited", "ad", "self")


def user_source() -> ColumnElement[str]:
    """The source of ``User`` in the enclosing query."""
    partner = (
        select(PartnerClient.partner_client_id)
        .where(PartnerClient.client_user_id == User.user_id)
        .exists()
    )
    ad = select(AdAttribution.user_id).where(AdAttribution.user_id == User.user_id).exists()
    return case(
        (partner, "partner"),
        (User.referred_by_id.is_not(None), "invited"),
        (ad, "ad"),
        else_="self",
    )


async def active_source_counts(session: AsyncSession, now: datetime) -> dict[str, int]:
    """Users with an active subscription by source; sources without users are left out."""
    # Match the users list directly. Multiple active subscriptions count once.
    users = (
        select(user_source().label("source"))
        .select_from(User)
        .where(User.is_banned.is_not(True), active_subscription_exists_for_user(now))
        .subquery()
    )
    rows = await session.execute(
        select(users.c.source, func.count()).group_by(users.c.source).order_by(users.c.source)
    )
    return {str(source): int(count) for source, count in rows.all()}
