"""Deliver a survey promo after its issuance commits, with independent channel retries."""

import asyncio
import logging
from datetime import UTC, datetime, timedelta
from html import escape

from aiogram import Bot, types
from aiogram.exceptions import TelegramRetryAfter
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from bot.middlewares.i18n import JsonI18n
from bot.payment_providers.shared.common import make_translator
from bot.services.message_composition import promo_webapp_link
from bot.services.promo_effects import PromoEffects
from bot.services.reward_notifications import reward_lines, survey_promo_message, survey_promo_title
from bot.services.telegram_notifications import telegram_notification_status_from_error
from bot.services.user_email_notifications import send_user_notification_email
from bot.services.user_notification_policy import (
    UserNotificationCategory,
    telegram_recipient,
    user_notification_delivery_plan,
)
from config.settings import Settings
from db.models import PromoCode, User
from db.survey_models import SurveyPromoDelivery

logger = logging.getLogger(__name__)
MAX_ATTEMPTS = 5


async def deliver_next_survey_promo(
    session: AsyncSession, settings: Settings, i18n: JsonI18n, bot: Bot | None
) -> bool:
    now = datetime.now(UTC)
    delivery = await session.scalar(
        select(SurveyPromoDelivery)
        .where(SurveyPromoDelivery.next_attempt_at <= now)
        .order_by(
            SurveyPromoDelivery.next_attempt_at,
            SurveyPromoDelivery.promo_code_id,
            SurveyPromoDelivery.channel,
        )
        .limit(1)
        .with_for_update(skip_locked=True)
    )
    if delivery is None:
        return False
    delivery.next_attempt_at = None
    promo = await session.get(PromoCode, delivery.promo_code_id)
    if promo is None or promo.user_id is None or not promo.is_active or promo.archived_at:
        return True
    user = await session.get(User, promo.user_id)
    if user is None:
        return True
    chat_id = telegram_recipient(user)
    plan = user_notification_delivery_plan(
        settings,
        UserNotificationCategory.MARKETING,
        user,
        telegram_available=bot is not None and chat_id is not None,
    )
    lang = user.language_code or settings.DEFAULT_LANGUAGE
    tr = make_translator(i18n, lang)
    code = str(promo.code)
    effects = PromoEffects.from_model(promo)
    parts = reward_lines(
        tr,
        lang,
        days=effects.bonus_days,
        regular_gb=effects.regular_traffic_gb,
        premium_gb=effects.premium_traffic_gb,
        amount_minor=effects.balance_amount_minor,
        currency=effects.balance_currency or "",
    )
    survey = await survey_promo_title(session, str(promo.origin or ""))
    message = survey_promo_message(tr, code, parts, survey)
    url = promo_webapp_link(settings.SUBSCRIPTION_MINI_APP_URL, code)
    try:
        if delivery.channel == "telegram" and plan.telegram and bot and chat_id:
            keyboard = (
                types.InlineKeyboardMarkup(
                    inline_keyboard=[
                        [
                            types.InlineKeyboardButton(
                                text=i18n.gettext(lang, "wa_activate_promo_title"), url=url
                            )
                        ]
                    ]
                )
                if url
                else None
            )
            delivery.attempts += 1
            await bot.send_message(chat_id, message, reply_markup=keyboard, parse_mode=None)
            delivery.sent_at = now
        elif delivery.channel == "email" and plan.email:
            delivery.attempts += 1
            if await send_user_notification_email(
                settings=settings,
                i18n=i18n,
                user=user,
                subject_key="wa_survey_promo_issued",
                message_text=escape(message),
                dashboard_url=url,
                cta_label_key="wa_activate_promo_title",
                session=session,
                audit_event_type="survey_promo_delivery",
                audit_content=f"survey promo id={delivery.promo_code_id}",
                raise_on_error=True,
            ):
                delivery.sent_at = now
    except Exception as exc:
        if delivery.attempts < MAX_ATTEMPTS and not telegram_notification_status_from_error(exc):
            delay = 60 * 2 ** (delivery.attempts - 1)
            if isinstance(exc, TelegramRetryAfter):
                delay = max(delay, exc.retry_after)
            delivery.next_attempt_at = datetime.now(UTC) + timedelta(seconds=delay)
        logger.warning(
            "Survey promo delivery failed: promo_id=%s channel=%s attempt=%s",
            delivery.promo_code_id,
            delivery.channel,
            delivery.attempts,
        )
    return True


async def run_survey_promo_delivery_worker(
    settings: Settings,
    sessions: async_sessionmaker[AsyncSession],
    i18n: JsonI18n,
    bot: Bot | None,
) -> None:
    while True:
        try:
            for _ in range(50):
                async with sessions.begin() as session:
                    if not await deliver_next_survey_promo(session, settings, i18n, bot):
                        break
        except Exception:
            logger.exception("Survey promo delivery worker tick failed")
        await asyncio.sleep(10)
