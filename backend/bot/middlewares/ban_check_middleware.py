import logging
from collections.abc import Awaitable, Callable
from typing import Any, cast

from aiogram import BaseMiddleware, Bot
from aiogram.exceptions import (
    AiogramError,
    TelegramAPIError,
    TelegramForbiddenError,
)
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, Message, TelegramObject, Update, User
from sqlalchemy.ext.asyncio import AsyncSession

from bot.keyboards.inline.user_keyboards import get_user_banned_keyboard
from bot.keyboards.inline.user_keyboards_context import sale_mode_has_token
from bot.utils.callback_answer import safe_answer_callback
from config.settings import Settings
from db.dal import user_dal

from .i18n import JsonI18n

logger = logging.getLogger(__name__)

SUSPENDED_PAYMENT_CALLBACK_PREFIXES = ("pay_", "tariff_change:pay:")


def has_suspended_subscription(user: Any | None) -> bool:
    if user is None:
        return False
    suspended_id = getattr(user, "suspended_subscription_id", None)
    return isinstance(suspended_id, int) and bool(suspended_id)


def is_suspended_payment_action(action: str | None) -> bool:
    return bool(
        action
        and action.startswith(SUSPENDED_PAYMENT_CALLBACK_PREFIXES)
        and not sale_mode_has_token(action, "gift")
    )


async def block_suspended_payment_callback(
    callback: CallbackQuery,
    action: str | None,
    data: dict[str, Any],
    *,
    db_user: Any | None = None,
    settings: Settings | None = None,
    i18n_instance: JsonI18n | None = None,
) -> bool:
    if not is_suspended_payment_action(action):
        return False
    if db_user is None:
        from_user = getattr(callback, "from_user", None)
        if from_user is None:
            return False
        lookup = data.get("telegram_account_lookup")
        if lookup and lookup[0] == from_user.id:
            db_user = lookup[1]
        else:
            session: AsyncSession | None = data.get("session")
            if session is None:
                return False
            try:
                db_user = await user_dal.get_user_by_telegram_id(
                    session, from_user.id, with_suspension=True
                )
            except Exception as exc:
                logger.exception(
                    "Suspended payment check: DB error fetching user %s: %s",
                    from_user.id,
                    exc,
                )
                return False
            data["telegram_account_lookup"] = (from_user.id, db_user)
    if not has_suspended_subscription(db_user):
        return False
    i18n_data = data.get("i18n_data") or {}
    resolved_settings = settings or data.get("settings")
    default_lang = resolved_settings.DEFAULT_LANGUAGE if resolved_settings is not None else "en"
    lang = (
        i18n_data.get("current_language")
        or getattr(db_user, "language_code", None)
        or data.get("current_language")
        or default_lang
    )
    i18n = i18n_instance or i18n_data.get("i18n_instance") or data.get("i18n_instance")
    notice = (
        i18n.gettext(lang, "wa_subscription_suspended")
        if i18n is not None
        else "wa_subscription_suspended"
    )
    await safe_answer_callback(callback, notice, show_alert=True)
    return True


class BanCheckMiddleware(BaseMiddleware):
    def __init__(self, settings: Settings, i18n_instance: JsonI18n):
        super().__init__()
        self.settings = settings
        self.i18n_main_instance = i18n_instance

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        update = cast(Update, event)

        session: AsyncSession = data["session"]
        event_user: User | None = data.get("event_from_user")
        bot_instance: Bot = data["bot"]

        if not event_user:
            return await handler(event, data)

        try:
            lookup = data.get("telegram_account_lookup")
            if lookup and lookup[0] == event_user.id:
                db_user_model = lookup[1]
            else:
                db_user_model = await user_dal.get_user_by_telegram_id(
                    session, event_user.id, with_suspension=True
                )
                data["telegram_account_lookup"] = (event_user.id, db_user_model)
        except Exception as e_db:
            logger.exception(
                "BanCheckMiddleware: DB error fetching user %s: %s", event_user.id, e_db
            )
            return await handler(event, data)

        if db_user_model and db_user_model.is_banned:
            logger.info(
                "User %s (%s) is banned. Blocking access.",
                event_user.id,
                event_user.username or "NoUsername",
            )

            i18n_data_from_event = data.get("i18n_data", {})
            current_lang = i18n_data_from_event.get(
                "current_language", self.settings.DEFAULT_LANGUAGE
            )
            i18n_to_use: JsonI18n | None = i18n_data_from_event.get(
                "i18n_instance", self.i18n_main_instance
            )

            ban_message_text = "You are banned. Please contact support."
            keyboard: InlineKeyboardMarkup | None = None
            support_link = self.settings.support_settings.link

            if i18n_to_use:
                _ = lambda k, **kw: i18n_to_use.gettext(current_lang, k, **kw)
                ban_message_text = _("user_is_banned")
                keyboard = get_user_banned_keyboard(support_link, current_lang, i18n_to_use)
            elif support_link:
                from aiogram.utils.keyboard import InlineKeyboardBuilder

                builder = InlineKeyboardBuilder()
                builder.button(text="Support", url=support_link)
                keyboard = builder.as_markup()

            pre_checkout_query = getattr(update, "pre_checkout_query", None)
            inline_query = getattr(update, "inline_query", None)
            actual_event_object: Message | CallbackQuery | None = None
            if getattr(update, "message", None):
                actual_event_object = update.message
            elif getattr(update, "callback_query", None):
                actual_event_object = update.callback_query

            try:
                if pre_checkout_query is not None:
                    await pre_checkout_query.answer(ok=False, error_message=ban_message_text)
                elif inline_query is not None:
                    await inline_query.answer(results=[], cache_time=1, is_personal=True)
                elif isinstance(actual_event_object, Message):
                    await actual_event_object.answer(ban_message_text, reply_markup=keyboard)
                elif isinstance(actual_event_object, CallbackQuery):
                    await actual_event_object.answer(ban_message_text, show_alert=True)
                    if isinstance(actual_event_object.message, Message):
                        try:
                            await actual_event_object.message.edit_text(
                                ban_message_text, reply_markup=keyboard
                            )
                        except (TelegramAPIError, AiogramError):
                            await bot_instance.send_message(
                                actual_event_object.from_user.id,
                                ban_message_text,
                                reply_markup=keyboard,
                            )
                    else:
                        await bot_instance.send_message(
                            actual_event_object.from_user.id,
                            ban_message_text,
                            reply_markup=keyboard,
                        )
                else:
                    await bot_instance.send_message(
                        event_user.id, ban_message_text, reply_markup=keyboard
                    )
                logger.info("Ban notification sent to user %s.", event_user.id)
            except TelegramForbiddenError:
                logger.warning("BanCheck: Bot is blocked by user %s.", event_user.id)
            except TelegramAPIError as e_api:
                logger.warning(
                    "BanCheck: Telegram API error notifying banned user %s: %s",
                    event_user.id,
                    e_api,
                )
            except Exception as e_send:
                logger.exception(
                    "BanCheck: Failed to notify banned user %s: %s - %s",
                    event_user.id,
                    type(e_send).__name__,
                    e_send,
                )

            return
        # Provider buttons in old Telegram messages can still open checkout.
        # Keep menu, support and payment-result handlers available during a pause.
        if db_user_model and has_suspended_subscription(db_user_model):
            callback = getattr(update, "callback_query", None)
            if callback is not None and await block_suspended_payment_callback(
                callback,
                callback.data,
                data,
                db_user=db_user_model,
                settings=self.settings,
                i18n_instance=self.i18n_main_instance,
            ):
                return
            pre_checkout = getattr(update, "pre_checkout_query", None)
            if pre_checkout is not None:
                invoice_mode = pre_checkout.invoice_payload.split(":", 2)[-1]
                if not sale_mode_has_token(invoice_mode, "gift"):
                    lang = db_user_model.language_code or self.settings.DEFAULT_LANGUAGE
                    notice = self.i18n_main_instance.gettext(lang, "wa_subscription_suspended")
                    try:
                        await pre_checkout.answer(ok=False, error_message=notice)
                    except TelegramAPIError as e_api:
                        logger.warning(
                            "BanCheck: Telegram API error answering suspended pre_checkout "
                            "for user %s: %s",
                            event_user.id,
                            e_api,
                        )
                    return
        return await handler(event, data)
