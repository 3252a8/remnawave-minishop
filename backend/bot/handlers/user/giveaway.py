"""Feature-flagged Telegram bot giveaway participation handler."""

from __future__ import annotations

import logging
from typing import Any

from aiogram import Bot, F, Router, types
from aiogram.exceptions import TelegramAPIError
from aiogram.utils.keyboard import InlineKeyboardBuilder
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from bot.middlewares.i18n import JsonI18n
from bot.services.subscription_service_impl.core import SubscriptionService
from bot.utils.callback_answer import callback_message_or_none, safe_answer_callback
from bot.utils.channel_subscription import chat_member_is_present, normalize_required_channel_link
from config.settings import Settings
from db.dal import message_log_dal, user_dal
from db.models import MessageLog

logger = logging.getLogger(__name__)
router = Router(name="user_giveaway_router")


def _parse_channel_target(raw_chat_id: str | None) -> int | str | None:
    text = (raw_chat_id or "").strip()
    if not text:
        return None
    if text.lstrip("-").isdigit():
        return int(text)
    return text if text.startswith("@") else f"@{text}"


def _resolve_channel_url(settings: Settings) -> str | None:
    url = normalize_required_channel_link(settings.GIVEAWAY_CHANNEL_URL)
    if url:
        return url
    chat_id = (settings.GIVEAWAY_CHANNEL_CHAT_ID or "").strip()
    if chat_id and not chat_id.lstrip("-").isdigit():
        return normalize_required_channel_link(chat_id)
    return None


async def _check_channel_membership(
    bot: Bot | None,
    raw_chat_id: str | None,
    telegram_id: int,
) -> bool | None:
    target = _parse_channel_target(raw_chat_id)
    if target is None or bot is None:
        return None
    try:
        member = await bot.get_chat_member(target, telegram_id)
    except TelegramAPIError as exc:
        logger.warning(
            "Giveaway channel check failed for telegram_id=%s target=%s: %s",
            telegram_id,
            target,
            exc,
        )
        return None
    return chat_member_is_present(member)


@router.callback_query(F.data == "giveaway:join")
async def giveaway_join_callback(
    callback: types.CallbackQuery,
    settings: Settings,
    i18n_data: dict[str, Any],
    subscription_service: SubscriptionService,
    session: AsyncSession,
) -> None:
    current_lang = str(i18n_data.get("current_language") or settings.DEFAULT_LANGUAGE)
    i18n: JsonI18n | None = i18n_data.get("i18n_instance")

    def translate(key: str, **kwargs: Any) -> str:
        return i18n.gettext(current_lang, key, **kwargs) if i18n else key

    if not settings.GIVEAWAY_ENABLED:
        await safe_answer_callback(callback, translate("giveaway_inactive"), show_alert=True)
        return

    tg_user = callback.from_user
    db_user = await user_dal.get_user_by_telegram_id(session, tg_user.id)
    if db_user is None:
        await safe_answer_callback(
            callback,
            translate("error_occurred_try_again"),
            show_alert=True,
        )
        return

    slug = (settings.GIVEAWAY_SLUG or "").strip() or "giveaway-ym"
    channel_target = _parse_channel_target(settings.GIVEAWAY_CHANNEL_CHAT_ID)
    channel_verified_str = "not_configured"
    if channel_target is not None:
        bot: Bot | None = getattr(callback, "bot", None)
        is_member = await _check_channel_membership(
            bot,
            settings.GIVEAWAY_CHANNEL_CHAT_ID,
            tg_user.id,
        )
        if is_member is None:
            await safe_answer_callback(
                callback,
                translate("giveaway_channel_check_failed"),
                show_alert=True,
            )
            return
        if not is_member:
            kb = InlineKeyboardBuilder()
            channel_url = _resolve_channel_url(settings)
            if channel_url:
                kb.button(text=translate("giveaway_subscribe_channel_button"), url=channel_url)
            kb.button(text=translate("giveaway_recheck_button"), callback_data="giveaway:join")
            kb.adjust(1)
            msg = callback_message_or_none(callback)
            if msg is not None:
                await msg.answer(
                    translate("giveaway_channel_required"),
                    reply_markup=kb.as_markup(),
                )
            await safe_answer_callback(
                callback,
                translate("giveaway_channel_required_alert"),
                show_alert=True,
            )
            return
        channel_verified_str = "true"

    existing_log_id = (
        await session.execute(
            select(MessageLog.log_id)
            .where(
                MessageLog.user_id == db_user.user_id,
                MessageLog.event_type == "giveaway_join",
                MessageLog.content.contains(f"slug={slug}"),
            )
            .limit(1)
        )
    ).scalar_one_or_none()

    if existing_log_id is not None:
        await safe_answer_callback(
            callback,
            translate("giveaway_already_joined"),
            show_alert=True,
        )
        return

    await message_log_dal.create_message_log(
        session,
        {
            "user_id": int(db_user.user_id),
            "telegram_username": tg_user.username,
            "telegram_first_name": tg_user.first_name,
            "event_type": "giveaway_join",
            "content": (
                f"slug={slug} telegram_id={tg_user.id} channel_verified={channel_verified_str}"
            ),
            "is_admin_event": False,
        },
    )
    has_access = await subscription_service.has_active_subscription(session, int(db_user.user_id))
    message_key = "giveaway_joined_active" if has_access else "giveaway_joined_need_access"
    await safe_answer_callback(callback, translate(message_key), show_alert=True)
