"""Tell both sides when shared access starts, ends or needs a decision."""

from __future__ import annotations

import logging
from datetime import UTC, datetime
from typing import Any

from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, WebAppInfo
from aiogram.utils.text_decorations import html_decoration as hd
from sqlalchemy.ext.asyncio import AsyncSession

from bot.infra import events
from bot.plugins import PluginContext
from bot.services.family_access import owner_plan
from bot.services.message_audit import log_user_message_delivery
from bot.services.telegram_notifications import (
    mark_telegram_notifications_status,
    telegram_notification_status_from_error,
)
from bot.services.user_email_notifications import send_user_notification_email
from bot.services.user_notification_policy import (
    UserNotificationCategory,
    telegram_recipient,
    user_notification_delivery_plan,
)
from bot.utils.display_datetime import display_expiry
from bot.utils.mini_app_url import subscription_mini_app_path_url
from bot.utils.text_sanitizer import name_for_others
from db.dal import user_dal
from db.family_models import FamilyMember

logger = logging.getLogger(__name__)

# A person who left or bought their own plan already knows why the access ended.
_ENDED_TEXTS = {
    "owner_inactive": "family_ended_owner_inactive",
    "closed_by_owner": "family_ended_closed",
    "no_room": "family_ended_closed",
    # Not the owner's decision, so their name is left out.
    "closed_by_admin": "family_ended_closed_unnamed",
}
_OWNER_TEXTS = {
    "left": "family_member_left",
    "own_subscription": "family_member_left",
    "closed_by_admin": "family_closed_by_admin",
}


class FamilyNotifications:
    def __init__(self, ctx: PluginContext) -> None:
        self.ctx = ctx

    async def on_member_joined(self, _event: str, payload: dict[str, Any]) -> None:
        await self._notify(
            int(payload["owner_id"]),
            "family_member_joined",
            "family",
            membership_id=int(payload["membership_id"]),
        )

    async def on_access_ended(self, _event: str, payload: dict[str, Any]) -> None:
        reason = str(payload.get("reason") or "")
        if key := _ENDED_TEXTS.get(reason):
            owner = None if key.endswith("_unnamed") else int(payload["owner_id"])
            await self._notify(int(payload["member_id"]), key, "home", owner_id=owner)
        if key := _OWNER_TEXTS.get(reason):
            await self._notify(
                int(payload["owner_id"]),
                key,
                "family",
                membership_id=int(payload["membership_id"]),
            )

    async def on_choice_required(self, _event: str, payload: dict[str, Any]) -> None:
        await self._notify(
            int(payload["owner_id"]),
            "family_choice_required",
            "family",
            until=datetime.fromisoformat(str(payload["choose_until"])),
        )

    async def _notify(
        self,
        user_id: int,
        key: str,
        path: str,
        *,
        membership_id: int | None = None,
        owner_id: int | None = None,
        until: datetime | None = None,
    ) -> None:
        if self.ctx.session_factory is None or self.ctx.i18n is None:
            return
        try:
            async with self.ctx.session_factory() as session:
                user = await user_dal.get_user_by_id(session, user_id)
                if user is None or user.is_banned:
                    return
                language = user.language_code or self.ctx.settings.DEFAULT_LANGUAGE
                values: dict[str, str] = {}
                if membership_id is not None:
                    member = await session.get(FamilyMember, membership_id)
                    values["name"] = hd.quote(member.name) if member else ""
                if owner_id is not None:
                    owner = await user_dal.get_user_by_id(session, owner_id)
                    name = name_for_others(owner.first_name, owner.username) if owner else ""
                    values["name"] = hd.quote(name)
                    if not name:
                        key = f"{key}_unnamed"
                if until is not None:
                    values["date"] = display_expiry(until, self.ctx.settings, language)
                text = self.ctx.i18n.gettext(language, key, **values)
                if key in _OWNER_TEXTS.values() and await self._returns_devices(session, user_id):
                    text += "\n" + self.ctx.i18n.gettext(language, "family_devices_returned")
                url = subscription_mini_app_path_url(self.ctx.settings, path)
                await self._deliver(session, user, language, key, text, url)
                await session.commit()
        except Exception:
            logger.exception("Shared access notice %s was not sent to user %s", key, user_id)

    async def _returns_devices(self, session: AsyncSession, owner_id: int) -> bool:
        """Without a device limit nothing was taken from the owner, so nothing comes back."""
        service = self.ctx.subscription_service
        return service is not None and bool((await owner_plan(session, service, owner_id)).capacity)

    async def _deliver(
        self,
        session: AsyncSession,
        user: Any,
        language: str,
        key: str,
        text: str,
        url: str | None,
    ) -> None:
        plan = user_notification_delivery_plan(
            self.ctx.settings, UserNotificationCategory.SUBSCRIPTIONS, user
        )
        assert self.ctx.i18n is not None
        if plan.telegram and self.ctx.bot is not None:
            chat_id = telegram_recipient(user, user.user_id)
            if chat_id is not None:
                markup = (
                    InlineKeyboardMarkup(
                        inline_keyboard=[
                            [
                                InlineKeyboardButton(
                                    text=self.ctx.i18n.gettext(language, "family_open_button"),
                                    web_app=WebAppInfo(url=url),
                                )
                            ]
                        ]
                    )
                    if url
                    else None
                )
                try:
                    await self.ctx.bot.send_message(
                        chat_id, text, parse_mode="HTML", reply_markup=markup
                    )
                except (TelegramBadRequest, TelegramForbiddenError) as exc:
                    status = telegram_notification_status_from_error(exc)
                    if not status:
                        raise
                    await mark_telegram_notifications_status(
                        session,
                        int(user.user_id),
                        status,
                        checked_at=datetime.now(UTC),
                        telegram_id=chat_id,
                    )
                else:
                    await log_user_message_delivery(
                        session,
                        target_user_id=int(user.user_id),
                        event_type="telegram_family_notification_sent",
                        channel="telegram",
                        recipient=str(chat_id),
                        content=f"kind={key}",
                    )
        if plan.email:
            await send_user_notification_email(
                settings=self.ctx.settings,
                i18n=self.ctx.i18n,
                user=user,
                subject_key="email_family_subject",
                message_text=text,
                dashboard_url=url,
                session=session,
                audit_event_type="email_family_notification_sent",
                audit_content=f"kind={key}",
            )


def family_reactions(ctx: PluginContext) -> list[tuple[str, events.EventHandler]]:
    notices = FamilyNotifications(ctx)
    return [
        (events.FAMILY_MEMBER_JOINED, notices.on_member_joined),
        (events.FAMILY_ACCESS_ENDED, notices.on_access_ended),
        (events.FAMILY_CHOICE_REQUIRED, notices.on_choice_required),
    ]
