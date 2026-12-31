"""Narrow the activity journal to a group of events or to one person."""

from typing import Literal

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql.elements import ColumnElement

from db.models import MessageLog, User

from .admin_user_queries import _user_search_condition

# Topics, not exclusive classes: a payment made in the cabinet belongs to two of them.
LogEventGroup = Literal["bot", "cabinet", "payments", "messages", "support", "admin", "plugins"]

_PREFIXES: dict[LogEventGroup, tuple[str, ...]] = {
    "bot": ("command:", "message:", "callback:"),
    "cabinet": ("webapp:",),
    "payments": ("callback:pay_", "webapp:payment_"),
    "messages": ("telegram_", "email_"),
    "support": ("support_", "webapp:support_"),
    "admin": ("admin",),
    "plugins": ("plugin:",),
}
_EVENTS: dict[LogEventGroup, tuple[str, ...]] = {
    # Telegram updates without a command or a button keep the update's own name.
    "bot": (
        "message",
        "edited_message",
        "callback_query",
        "inline_query",
        "chosen_inline_result",
        "my_chat_member",
        "chat_member",
        "shipping_query",
        "pre_checkout_query",
    ),
    "cabinet": ("webapp_trial_activate",),
    "payments": (
        "payment_succeeded",
        "balance_topup_succeeded",
        "admin_offline_payment",
        "gift_activated",
        "gift_created_by_admin",
        "pre_checkout_query",
        "webapp:balance_topup",
        "webapp:gift_claim",
        "webapp:tariff_change_payment",
    ),
    "messages": (
        "outbound_message_sent",
        "gift_email_delivery",
        "survey_promo_delivery",
        "subscription_reissue_email",
        "subscription_reissue_telegram",
        "admin_direct_message_webapp",
    ),
}
# A longer list of ids costs more than letting the database join the search itself.
_MAX_PEOPLE_IDS = 500


def log_group_condition(group: LogEventGroup) -> ColumnElement[bool]:
    conditions = [
        MessageLog.event_type.startswith(prefix, autoescape=True) for prefix in _PREFIXES[group]
    ]
    events = _EVENTS.get(group)
    if events:
        conditions.append(MessageLog.event_type.in_(events))
    if group == "admin":
        conditions.append(MessageLog.is_admin_event.is_(True))
    return or_(*conditions)


async def log_person_condition(session: AsyncSession, search: str) -> ColumnElement[bool] | None:
    """Find a person the way the users list does and match both sides of an event."""
    matches = _user_search_condition(search)
    if matches is None:
        return None
    people = select(User.user_id).where(matches)
    ids = list((await session.execute(people.limit(_MAX_PEOPLE_IDS + 1))).scalars().all())
    if len(ids) > _MAX_PEOPLE_IDS:
        return or_(MessageLog.user_id.in_(people), MessageLog.target_user_id.in_(people))
    return or_(MessageLog.user_id.in_(ids), MessageLog.target_user_id.in_(ids))
