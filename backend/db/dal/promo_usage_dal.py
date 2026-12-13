"""Per-customer redemption budgets, separate from the shared code budget."""

from dataclasses import dataclass

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from db.models import PromoCodeActivation


@dataclass(frozen=True)
class PromoUserLimit:
    maximum: int | None


async def can_repeat_activation(
    session: AsyncSession, promo_code_id: int, user_id: int, maximum: int | None
) -> bool:
    """Called after an earlier redemption was found; NULL means unlimited.

    Retained merged-account history and explicit administrator grants still
    count: merging accounts must not create another redemption allowance.
    Writers must hold the user's transaction lock before relying on this result.
    """
    if maximum is None:
        return True
    if maximum <= 1:
        return False
    result = await session.execute(
        select(func.count(PromoCodeActivation.activation_id)).where(
            PromoCodeActivation.promo_code_id == promo_code_id,
            PromoCodeActivation.user_id == user_id,
        )
    )
    return int(result.scalar_one()) < maximum
