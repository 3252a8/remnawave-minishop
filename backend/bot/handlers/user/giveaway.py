"""Feature-flagged Telegram bot giveaway participation handler."""

from __future__ import annotations

import logging
from typing import Any

from aiogram import Bot, F, Router, types
from aiogram.utils.keyboard import InlineKeyboardBuilder
from sqlalchemy.ext.asyncio import AsyncSession

from bot.middlewares.i18n import JsonI18n
from bot.services.giveaway_service import (
    ChannelVerifiedState,
    check_giveaway_channel_membership,
    get_user_giveaway_status,
    giveaway_slug,
    parse_channel_target,
    record_giveaway_join,
    resolve_giveaway_channel_url,
)
from bot.services.subscription_service_impl.core import SubscriptionService
from bot.utils.callback_answer import callback_message_or_none, safe_answer_callback
from config.settings import Settings
from db.dal import user_dal

logger = logging.getLogger(__name__)
router = Router(name="user_giveaway_router")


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

    slug = giveaway_slug(settings)
    channel_verified_str: ChannelVerifiedState = "not_configured"
    if parse_channel_target(settings.GIVEAWAY_CHANNEL_CHAT_ID) is not None:
        bot: Bot | None = getattr(callback, "bot", None)
        is_member = await check_giveaway_channel_membership(bot, settings, tg_user.id)
        if is_member is None:
            await safe_answer_callback(
                callback,
                translate("giveaway_channel_check_failed"),
                show_alert=True,
            )
            return
        if not is_member:
            kb = InlineKeyboardBuilder()
            channel_url = resolve_giveaway_channel_url(settings)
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

    _, already_joined = await record_giveaway_join(
        session,
        db_user,
        slug=slug,
        channel_verified=channel_verified_str,
        telegram_username=tg_user.username,
        telegram_first_name=tg_user.first_name,
    )
    status = await get_user_giveaway_status(session, settings, db_user)
    if already_joined:
        if status.total_tickets > 0:
            await safe_answer_callback(
                callback,
                translate(
                    "giveaway_already_joined_tickets",
                    total=status.total_tickets,
                    base=status.base_tickets,
                    payment=status.payment_tickets,
                    referrals=status.referral_tickets,
                ),
                show_alert=True,
            )
            return
        await safe_answer_callback(
            callback,
            translate("giveaway_already_joined"),
            show_alert=True,
        )
        return

    has_access = status.has_active_access or await subscription_service.has_active_subscription(
        session, int(db_user.user_id)
    )
    if has_access:
        tickets_total = max(1, status.total_tickets)
        await safe_answer_callback(
            callback,
            translate(
                "giveaway_joined_active_tickets",
                total=tickets_total,
                base=max(1, status.base_tickets),
                payment=status.payment_tickets,
                referrals=status.referral_tickets,
            ),
            show_alert=True,
        )
        return
    await safe_answer_callback(
        callback,
        translate("giveaway_joined_need_access"),
        show_alert=True,
    )
