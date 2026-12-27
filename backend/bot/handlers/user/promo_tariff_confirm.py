"""Two-step confirmation for a tariff upgrade in Telegram."""

import secrets

from aiogram import types
from aiogram.fsm.context import FSMContext
from sqlalchemy.ext.asyncio import AsyncSession

from bot.services.promo_code_service import (
    PromoCodeService,
    PromoTariffAssigned,
    PromoTariffPreview,
)
from bot.services.telegram_account import require_telegram_account_id
from bot.utils.callback_answer import callback_message, safe_answer_callback
from config.settings import Settings


async def show_tariff_preview(
    message, state: FSMContext, preview: PromoTariffPreview, translate, *, edit=False
):
    nonce = secrets.token_hex(6)
    await state.update_data(
        promo_tariff_pending={"nonce": nonce, "code": preview.code, "target": preview.target}
    )
    keyboard = types.InlineKeyboardMarkup(
        inline_keyboard=[
            [
                types.InlineKeyboardButton(
                    text=translate("wa_promo_tariff_confirm"),
                    callback_data=f"promo_tariff_ok:{nonce}",
                )
            ],
            [
                types.InlineKeyboardButton(
                    text=translate("cancel_button"), callback_data="main_action:back_to_main"
                )
            ],
        ]
    )
    send = message.edit_text if edit else message.answer
    await send(preview.message, reply_markup=keyboard, parse_mode="HTML")


async def confirm_tariff_preview(
    callback: types.CallbackQuery,
    state: FSMContext,
    settings: Settings,
    i18n_data: dict,
    promo_code_service: PromoCodeService,
    session: AsyncSession,
):
    lang = i18n_data.get("current_language", settings.DEFAULT_LANGUAGE)
    translate = lambda key, **values: i18n_data["i18n_instance"].gettext(lang, key, **values)
    pending = (await state.get_data()).get("promo_tariff_pending") or {}
    if not callback.message or pending.get("nonce") != str(callback.data).removeprefix(
        "promo_tariff_ok:"
    ):
        await safe_answer_callback(callback, translate("promo_tariff_unavailable"), show_alert=True)
        return
    await safe_answer_callback(callback)
    user_id = await require_telegram_account_id(session, callback.from_user.id)
    success, result = await promo_code_service.apply_promo_code(
        session, user_id, pending["code"], lang, confirmed_target=pending["target"]
    )
    await session.commit()
    message = callback_message(callback)
    if success and isinstance(result, PromoTariffPreview):
        await show_tariff_preview(message, state, result, translate, edit=True)
        return
    await state.clear()
    if success and isinstance(result, PromoTariffAssigned):
        text = result.bot_message(translate, settings=settings, lang=lang)
    else:
        text = result if isinstance(result, str) else translate("promo_tariff_unavailable")
    await message.edit_text(text, parse_mode="HTML")
