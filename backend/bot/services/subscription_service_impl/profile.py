"""Local reads shared only while building one account response."""

from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from db.dal import subscription_dal, tariff_dal
from db.models import Subscription, User


@dataclass(slots=True)
class ProfileSubscription:
    user: User
    active: Subscription | None
    last: Subscription | None
    at: datetime
    _hwid: dict[str, Any] | None = field(default=None, init=False)

    @classmethod
    async def load(cls, session: AsyncSession, user: User) -> "ProfileSubscription":
        active, last = await subscription_dal.get_active_and_last_subscriptions(
            session, user.user_id, user.panel_user_uuid
        )
        return cls(user, active, last, datetime.now(UTC))

    async def hwid_summary(self, session: AsyncSession) -> dict[str, Any]:
        if self.active is None:
            return {}
        if self._hwid is None:
            self._hwid = await tariff_dal.get_hwid_device_entitlement_summary(
                session, subscription_id=self.active.subscription_id, at=self.at
            )
        return self._hwid
