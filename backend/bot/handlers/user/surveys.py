import re
from html import escape

from aiogram import F, Router, types
from aiogram.exceptions import TelegramBadRequest
from sqlalchemy.ext.asyncio import AsyncSession

from bot.services.audience_segmentation import AudienceSegmentationService
from bot.services.partner_common import currency_scale, minor_to_decimal_string
from bot.services.surveys import available_surveys, previous_answers, survey_questions, vote
from bot.utils.callback_answer import safe_answer_callback
from config.settings import Settings
from db.dal import user_dal

router = Router(name="user_surveys")


@router.callback_query(F.data.startswith("survey:"))
async def survey_vote_callback(
    callback: types.CallbackQuery,
    settings: Settings,
    i18n_data: dict,
    session: AsyncSession,
    audience_segmentation_service: AudienceSegmentationService,
) -> None:
    i18n = i18n_data["i18n_instance"]
    lang = i18n_data.get("current_language", settings.DEFAULT_LANGUAGE)
    match = re.fullmatch(
        r"survey:([1-9][0-9]{0,9}):(start|(?:([0-9]{1,2}):)?([0-3]))", callback.data or ""
    )
    message = callback.message
    if not match or not isinstance(message, types.Message) or message.chat.type != "private":
        await safe_answer_callback(callback)
        return
    survey_id = int(match[1])
    starting = match[2] == "start"
    user = await user_dal.get_user_by_telegram_id(session, callback.from_user.id)
    try:
        if user is None or user.is_banned:
            raise ValueError("survey_unavailable")
        visible = await available_surveys(
            session, audience_segmentation_service, user.user_id, survey_id, include_closed=True
        )
        if not visible:
            raise ValueError("survey_unavailable")
        survey, recipient = visible[0]
        if survey.closed:
            raise ValueError("survey_closed")
        questions = survey_questions(survey)
        if starting and (recipient is None or recipient.choice is None):
            progress = previous_answers(recipient)
        else:
            receipt = await vote(
                session,
                settings,
                user.user_id,
                survey_id,
                previous_answers(recipient)[0] if starting else int(match[4]),
                int(match[3] or 0),
                audience_service=audience_segmentation_service,
            )
            await session.commit()
            progress = receipt.answers
            saved = i18n.gettext(
                lang, "wa_survey_thanks" if receipt.first_vote else "survey_callback_previous"
            )
            if receipt.amount_minor:
                currency = receipt.currency
                amount = minor_to_decimal_string(
                    receipt.amount_minor, scale=currency_scale(currency)
                )
                saved += " " + i18n.gettext(
                    lang, "wa_survey_balance_credited", amount=f"{amount} {currency}"
                )
            if receipt.promo_code:
                saved += " " + i18n.gettext(lang, "wa_survey_promo", code=receipt.promo_code)
            if not receipt.first_vote or len(questions) == 1:
                await safe_answer_callback(callback, saved, show_alert=True)
                return
            if receipt.completed:
                await safe_answer_callback(callback)
                await message.edit_text(escape(saved), reply_markup=None)
                return
        step = len(progress)
        question = questions[step]
        heading = i18n.gettext(lang, "wa_survey_step", step=step + 1, total=len(questions))
        text = f"{escape(heading)}\n\n<b>{escape(question['question'])}</b>"
        keyboard = types.InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    types.InlineKeyboardButton(
                        text=label, callback_data=f"survey:{survey_id}:{step}:{index}"
                    )
                ]
                for index, label in enumerate(question["options"])
            ]
        )
        await safe_answer_callback(callback)
        if starting:
            await message.answer(text, reply_markup=keyboard, parse_mode="HTML")
        else:
            await message.edit_text(text, reply_markup=keyboard, parse_mode="HTML")
    except ValueError as exc:
        await session.rollback()
        key = "wa_survey_closed" if str(exc) == "survey_closed" else "survey_callback_unavailable"
        await safe_answer_callback(callback, i18n.gettext(lang, key), show_alert=True)
    except TelegramBadRequest as exc:
        if "message is not modified" not in str(exc).lower():
            raise
