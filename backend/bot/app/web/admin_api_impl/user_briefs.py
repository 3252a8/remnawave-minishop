"""Load the people behind admin rows (ad touches, partner codes) with user-cell fields."""

from collections.abc import Iterable

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from db.models import User

from .user_brief_schema import AdminUserBriefOut
from .users_common import _bulk_user_avatar_keys


async def load_user_briefs(
    session: AsyncSession, user_ids: Iterable[int | None]
) -> dict[int, AdminUserBriefOut]:
    """``user_id -> brief`` for existing users; unknown or deleted ids are left out."""
    ids = sorted({int(uid) for uid in user_ids if uid is not None})
    if not ids:
        return {}
    users = list(await session.scalars(select(User).where(User.user_id.in_(ids))))
    avatars = await _bulk_user_avatar_keys(session, ids)
    briefs: dict[int, AdminUserBriefOut] = {}
    for user in users:
        uid = int(user.user_id)
        briefs[uid] = AdminUserBriefOut(
            user_id=uid,
            minishop_id=str(user.minishop_id or ""),
            first_name=user.first_name,
            last_name=user.last_name,
            username=user.username,
            email=user.email,
            avatar_url=(
                f"/api/admin/users/{uid}/avatar?v={avatars[uid]}" if uid in avatars else None
            ),
            telegram_photo_url=user.telegram_photo_url,
        )
    return briefs
