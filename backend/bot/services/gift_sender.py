"""The name of a gift's buyer, for the recipient and only with the buyer's permission."""

from sqlalchemy.ext.asyncio import AsyncSession

from bot.utils.text_sanitizer import name_for_others
from db.dal import user_dal
from db.gift_models import SubscriptionGift
from db.models import User


def sender_display_name(user: User | None) -> str:
    """The name a recipient would see; empty when the account has none."""
    return name_for_others(user.first_name, user.username) if user is not None else ""


async def gift_sender_name(session: AsyncSession, gift: SubscriptionGift) -> str:
    """Empty for an anonymous gift, also after the buyer's account was deleted."""
    if not gift.show_sender or gift.purchaser_id is None:
        return ""
    return sender_display_name(await user_dal.get_user_by_id(session, int(gift.purchaser_id)))
