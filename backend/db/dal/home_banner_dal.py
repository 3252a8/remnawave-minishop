from sqlalchemy import literal, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from db.home_banner_model import HomeBannerDismissal


async def dismissed_banners(session: AsyncSession, user_id: int) -> list[str]:
    keys = await session.scalars(
        select(HomeBannerDismissal.banner_key)
        .where(HomeBannerDismissal.user_id == user_id)
        .order_by(HomeBannerDismissal.banner_key)
    )
    return list(keys)


async def dismiss_banner(session: AsyncSession, user_id: int, banner_key: str) -> None:
    await session.execute(
        insert(HomeBannerDismissal)
        .values(user_id=user_id, banner_key=banner_key)
        .on_conflict_do_nothing()
    )


async def merge_dismissals(session: AsyncSession, source_id: int, target_id: int) -> None:
    await session.execute(
        insert(HomeBannerDismissal)
        .from_select(
            ["user_id", "banner_key"],
            select(literal(target_id), HomeBannerDismissal.banner_key).where(
                HomeBannerDismissal.user_id == source_id
            ),
        )
        .on_conflict_do_nothing()
    )
