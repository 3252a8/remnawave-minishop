import contextlib
import logging
import re
from html import escape

from aiogram import Bot, F, Router, types
from aiogram.exceptions import TelegramAPIError
from aiogram.filters import StateFilter
from aiogram.fsm.context import FSMContext
from sqlalchemy.ext.asyncio import AsyncSession

from bot.keyboards.inline.admin_keyboards import get_ad_card_keyboard, get_admin_back_keyboard
from bot.middlewares.confirmation import edit_confirmation
from bot.middlewares.i18n import JsonI18n
from bot.services.advertising.audit import audit
from bot.services.telegram_account import require_telegram_account_id
from bot.states.admin_states import AdminStates
from bot.utils.callback_answer import callback_data, callback_message
from config.settings import Settings
from db.dal import ad_dal
from db.models import AdCampaign

logger = logging.getLogger(__name__)

router = Router(name="admin_ads_router")


PAGE_SIZE = 5


@router.callback_query(F.data == "admin_action:ads")
async def show_ads_menu(
    callback: types.CallbackQuery, settings: Settings, i18n_data: dict, session: AsyncSession
) -> None:
    current_lang = i18n_data.get("current_language", settings.DEFAULT_LANGUAGE)
    i18n: JsonI18n | None = i18n_data.get("i18n_instance")
    _ = lambda key, **kwargs: i18n.gettext(current_lang, key, **kwargs) if i18n else key

    if not i18n or not callback.message:
        await callback.answer("Language error.", show_alert=True)
        return

    totals = await ad_dal.get_totals(session)
    total_cost = totals.get("cost", 0.0)
    total_revenue = totals.get("revenue", 0.0)
    overview = _("admin_ads_overview", revenue=f"{total_revenue:.2f}", cost=f"{total_cost:.2f}")

    total_count = await ad_dal.count_campaigns(session)
    if total_count == 0:
        text = overview + "\n\n" + _("admin_ads_empty")
        from bot.keyboards.inline.admin_keyboards import get_ads_menu_keyboard

        reply_markup = get_ads_menu_keyboard(i18n, current_lang)
    else:
        current_page = 0
        total_pages = max(1, (total_count + PAGE_SIZE - 1) // PAGE_SIZE)
        campaigns = await ad_dal.list_campaigns_paged(
            session, page=current_page, page_size=PAGE_SIZE
        )
        text = overview + "\n\n" + _("admin_ads_header")
        from bot.keyboards.inline.admin_keyboards import get_ads_list_keyboard

        reply_markup = get_ads_list_keyboard(
            i18n, current_lang, campaigns, current_page, total_pages
        )
    await callback_message(callback).edit_text(text, reply_markup=reply_markup)
    with contextlib.suppress(Exception):
        await callback.answer()


@router.callback_query(F.data.startswith("admin_ads:page:"))
async def ads_list_pagination(
    callback: types.CallbackQuery,
    settings: Settings,
    i18n_data: dict,
    session: AsyncSession,
    state: FSMContext,
) -> None:
    await state.clear()
    current_lang = i18n_data.get("current_language", settings.DEFAULT_LANGUAGE)
    i18n: JsonI18n | None = i18n_data.get("i18n_instance")
    _ = lambda key, **kwargs: i18n.gettext(current_lang, key, **kwargs) if i18n else key
    if not i18n or not callback.message:
        await callback.answer("Language error.", show_alert=True)
        return

    try:
        page = int(callback_data(callback).split(":")[2])
    except Exception:
        page = 0

    totals = await ad_dal.get_totals(session)
    overview = _(
        "admin_ads_overview",
        revenue=f"{totals.get('revenue', 0.0):.2f}",
        cost=f"{totals.get('cost', 0.0):.2f}",
    )
    total_count = await ad_dal.count_campaigns(session)
    total_pages = max(1, (total_count + PAGE_SIZE - 1) // PAGE_SIZE)
    page = max(0, min(page, total_pages - 1))

    campaigns = await ad_dal.list_campaigns_paged(session, page=page, page_size=PAGE_SIZE)
    text = overview + "\n\n" + _("admin_ads_header")
    from bot.keyboards.inline.admin_keyboards import get_ads_list_keyboard

    reply_markup = get_ads_list_keyboard(i18n, current_lang, campaigns, page, total_pages)
    try:
        await callback_message(callback).edit_text(text, reply_markup=reply_markup)
        await callback.answer()
    except Exception as e:
        logger.error("Failed to paginate ads list: %s", e)
        await callback.answer()


async def _ad_card(
    session: AsyncSession,
    camp: AdCampaign,
    back_page: int,
    current_lang: str,
    i18n: JsonI18n,
    settings: Settings,
) -> tuple[str, types.InlineKeyboardMarkup]:
    _ = lambda key, **kw: i18n.gettext(current_lang, key, **kw)
    try:
        stats = await ad_dal.get_campaign_stats(session, int(camp.ad_campaign_id))
    except Exception:
        stats = {"starts": 0, "trials": 0, "payers": 0, "revenue": 0.0}

    text = _(
        "admin_ads_card",
        id=camp.ad_campaign_id,
        source=escape(str(camp.source)),
        start_param=escape(str(camp.start_param)),
        cost=f"{camp.cost:.2f}",
        active=_("csv_yes") if camp.is_active else _("csv_no"),
        starts=stats["starts"],
        trials=stats["trials"],
        payers=stats["payers"],
        revenue=f"{stats['revenue']:.2f}",
    )

    keyboard = get_ad_card_keyboard(
        i18n,
        current_lang,
        int(camp.ad_campaign_id),
        back_page,
        edit_cost=settings.ADVERTISING_ENABLED
        and camp.spend_source == "legacy"
        and camp.archived_at is None,
    )
    return text, keyboard


@router.callback_query(F.data.startswith("admin_ads:card:"))
async def show_ad_card(
    callback: types.CallbackQuery,
    settings: Settings,
    i18n_data: dict,
    session: AsyncSession,
    state: FSMContext | None = None,
) -> None:
    current_lang = i18n_data.get("current_language", settings.DEFAULT_LANGUAGE)
    i18n: JsonI18n | None = i18n_data.get("i18n_instance")
    _ = lambda key, **kwargs: i18n.gettext(current_lang, key, **kwargs) if i18n else key
    if not i18n or not callback.message:
        await callback.answer("Language error.", show_alert=True)
        return

    if state is not None and await state.get_state() == AdminStates.editing_ad_cost.state:
        await state.clear()
    parts = callback_data(callback).split(":")
    try:
        camp_id = int(parts[2])
        back_page = int(parts[3]) if len(parts) > 3 else 0
    except (IndexError, ValueError):
        await callback.answer(_("error_try_again"), show_alert=True)
        return

    camp = await ad_dal.get_campaign_by_id(session, camp_id)
    if not camp:
        await callback.answer(_("admin_ads_not_found"), show_alert=True)
        return
    text, reply_markup = await _ad_card(session, camp, back_page, current_lang, i18n, settings)
    try:
        await callback_message(callback).edit_text(
            text, reply_markup=reply_markup, parse_mode="HTML"
        )
        await callback.answer()
    except Exception as e:
        logger.error("Failed to show ad card: %s", e)
        await callback.answer()


@router.callback_query(F.data.startswith("admin_ads:cost:"))
async def ads_cost_prompt(
    callback: types.CallbackQuery,
    settings: Settings,
    i18n_data: dict,
    session: AsyncSession,
    state: FSMContext,
) -> None:
    lang = i18n_data.get("current_language", settings.DEFAULT_LANGUAGE)
    i18n: JsonI18n = i18n_data["i18n_instance"]
    match = re.fullmatch(r"admin_ads:cost:(\d+):(\d+)", callback_data(callback))
    if not match or not callback.message or not settings.ADVERTISING_ENABLED:
        await callback.answer(i18n.gettext(lang, "error_try_again"), show_alert=True)
        return
    campaign_id, page = map(int, match.groups())
    camp = await ad_dal.get_campaign_by_id(session, campaign_id)
    if camp is None or camp.spend_source != "legacy" or camp.archived_at is not None:
        await callback.answer(i18n.gettext(lang, "admin_ads_cost_unavailable"), show_alert=True)
        return
    cancel = get_admin_back_keyboard(
        lang, i18n, f"admin_ads:card:{campaign_id}:{page}", "cancel_button"
    )
    prompt = callback_message(callback)
    await prompt.edit_text(i18n.gettext(lang, "admin_ads_edit_cost_prompt"), reply_markup=cancel)
    await state.set_state(AdminStates.editing_ad_cost)
    await state.set_data(
        {
            "campaign_id": campaign_id,
            "page": page,
            "previous_cost": float(camp.cost),
            "prompt_message_id": prompt.message_id,
        }
    )
    await callback.answer()


@router.message(StateFilter(AdminStates.editing_ad_cost), F.text)
async def ads_cost_save(
    message: types.Message,
    settings: Settings,
    i18n_data: dict,
    session: AsyncSession,
    state: FSMContext,
    bot: Bot | None = None,
) -> None:
    lang = i18n_data.get("current_language", settings.DEFAULT_LANGUAGE)
    i18n: JsonI18n = i18n_data["i18n_instance"]
    value = (message.text or "").strip().replace(",", ".")
    if not re.fullmatch(r"[0-9]{1,9}(?:\.[0-9]{1,2})?", value) or float(value) > 100_000_000:
        await message.answer(i18n.gettext(lang, "admin_ads_edit_cost_invalid"))
        return
    data = await state.get_data()
    campaign_id = data.get("campaign_id")
    if (
        not settings.ADVERTISING_ENABLED
        or not isinstance(campaign_id, int)
        or not message.from_user
    ):
        await state.clear()
        await message.answer(i18n.gettext(lang, "admin_ads_cost_unavailable"))
        return
    actor = await require_telegram_account_id(session, message.from_user.id)
    camp = await session.get(AdCampaign, campaign_id, with_for_update=True)
    if (
        camp is None
        or camp.spend_source != "legacy"
        or camp.archived_at is not None
        or camp.cost != data.get("previous_cost")
    ):
        await state.clear()
        await message.answer(i18n.gettext(lang, "admin_ads_cost_unavailable"))
        return
    cost = float(value)
    if cost != camp.cost:
        audit(
            session,
            campaign_id,
            actor,
            "campaign.updated",
            {"before": {"cost": camp.cost}, "after": {"cost": cost}},
        )
        camp.cost = cost
    card, keyboard = await _ad_card(session, camp, data["page"], lang, i18n, settings)
    await session.commit()
    await state.clear()
    await message.answer(card, reply_markup=keyboard, parse_mode="HTML")
    prompt_id = data.get("prompt_message_id")
    if bot is not None and isinstance(prompt_id, int):
        # The edit is over: the prompt's Cancel button has nothing left to cancel.
        with contextlib.suppress(TelegramAPIError):
            await bot.edit_message_reply_markup(
                chat_id=message.chat.id, message_id=prompt_id, reply_markup=None
            )


@router.callback_query(F.data.startswith("admin_ads:delete:"))
async def ads_delete_prompt(
    callback: types.CallbackQuery, settings: Settings, i18n_data: dict, state: FSMContext
) -> None:
    current_lang = i18n_data.get("current_language", settings.DEFAULT_LANGUAGE)
    i18n: JsonI18n | None = i18n_data.get("i18n_instance")
    if not i18n or not callback.message:
        await callback.answer("Language error.", show_alert=True)
        return

    try:
        _, _, camp_id_str, back_page_str = callback_data(callback).split(":", 3)
        camp_id = int(camp_id_str)
        back_page = int(back_page_str)
    except Exception:
        await callback.answer(i18n.gettext(current_lang, "error_try_again"), show_alert=True)
        return

    from bot.keyboards.inline.admin_keyboards import get_confirmation_keyboard

    confirm_text = i18n.gettext(current_lang, "admin_ads_delete_confirm", id=camp_id)
    kb = get_confirmation_keyboard(
        yes_callback_data=f"admin_ads:delete_confirm:{camp_id}:{back_page}",
        no_callback_data=f"admin_ads:delete_cancel:{camp_id}:{back_page}",
        i18n_instance=i18n,
        lang=current_lang,
    )
    try:
        await state.clear()
        prompt = await edit_confirmation(callback_message(callback), state, confirm_text, kb)
        await state.update_data(
            record_id=camp_id,
            list_page=back_page,
            confirmation_message_id=prompt.message_id,
        )
        await state.set_state(AdminStates.confirming_ad_delete)
        await callback.answer()
    except Exception:
        await callback.answer()


@router.callback_query(F.data.startswith("admin_ads:delete_cancel:"))
async def ads_delete_cancel(
    callback: types.CallbackQuery,
    settings: Settings,
    i18n_data: dict,
    session: AsyncSession,
    state: FSMContext,
) -> None:
    await state.clear()
    await show_ad_card(callback, settings, i18n_data, session)


@router.callback_query(F.data.startswith("admin_ads:delete_confirm:"))
async def ads_delete_confirm(
    callback: types.CallbackQuery,
    settings: Settings,
    i18n_data: dict,
    session: AsyncSession,
    state: FSMContext,
) -> None:
    current_lang = i18n_data.get("current_language", settings.DEFAULT_LANGUAGE)
    i18n: JsonI18n | None = i18n_data.get("i18n_instance")
    _ = lambda key, **kwargs: i18n.gettext(current_lang, key, **kwargs) if i18n else key
    if not i18n or not callback.message:
        await callback.answer("Language error.", show_alert=True)
        return

    try:
        parts = callback_data(callback).split(":", 3)
        camp_id = int(parts[2])
        back_page = int(parts[3])
    except Exception:
        await callback.answer(_("error_try_again"), show_alert=True)
        return

    data = await state.get_data()
    if (
        await state.get_state() != AdminStates.confirming_ad_delete.state
        or data.get("confirmation_message_id") != callback.message.message_id
        or data.get("record_id") != camp_id
        or data.get("list_page") != back_page
    ):
        await callback.answer(_("error_try_again"), show_alert=True)
        return
    await state.clear()
    existed = await ad_dal.delete_campaign(session, camp_id)
    if not existed:
        await callback.answer(_("admin_ads_not_found"), show_alert=True)
        return
    await session.commit()

    # After delete, show list page (may shift due to fewer items)
    totals = await ad_dal.get_totals(session)
    overview = _(
        "admin_ads_overview",
        revenue=f"{totals.get('revenue', 0.0):.2f}",
        cost=f"{totals.get('cost', 0.0):.2f}",
    )
    total_count = await ad_dal.count_campaigns(session)
    total_pages = max(1, (total_count + PAGE_SIZE - 1) // PAGE_SIZE)
    page = max(0, min(back_page, total_pages - 1))
    campaigns = await ad_dal.list_campaigns_paged(session, page=page, page_size=PAGE_SIZE)
    text = overview + "\n\n" + _("admin_ads_header")
    from bot.keyboards.inline.admin_keyboards import get_ads_list_keyboard

    reply_markup = get_ads_list_keyboard(i18n, current_lang, campaigns, page, total_pages)
    try:
        await callback_message(callback).edit_text(text, reply_markup=reply_markup)
        await callback.answer(_("admin_ads_deleted_success"), show_alert=True)
    except Exception:
        await callback.answer(_("admin_ads_deleted_success"), show_alert=True)


@router.callback_query(F.data.startswith("admin_action:ads_create"))
async def ads_create_start(
    callback: types.CallbackQuery, state: FSMContext, settings: Settings, i18n_data: dict
) -> None:
    from bot.states.admin_states import AdminStates

    current_lang = i18n_data.get("current_language", settings.DEFAULT_LANGUAGE)
    i18n: JsonI18n | None = i18n_data.get("i18n_instance")
    _ = lambda key, **kwargs: i18n.gettext(current_lang, key, **kwargs) if i18n else key

    if not i18n or not callback.message:
        await callback.answer("Language error.", show_alert=True)
        return

    parts = callback_data(callback).split(":")
    token = parts[2] if len(parts) > 2 else ""
    page = int(token) if token.isascii() and token.isdecimal() else 0
    await state.update_data(ad_list_page=page)
    await state.set_state(AdminStates.waiting_for_ad_source)
    await callback_message(callback).edit_text(
        _("admin_ads_create_source_prompt"),
        reply_markup=get_admin_back_keyboard(
            current_lang, i18n, f"admin_ads:page:{page}", "cancel_button"
        ),
    )
    with contextlib.suppress(Exception):
        await callback.answer()


@router.message(
    StateFilter(
        AdminStates.waiting_for_ad_source,
        AdminStates.waiting_for_ad_start_param,
        AdminStates.waiting_for_ad_cost,
    ),
    F.text,
)
async def ads_create_flow(
    message: types.Message,
    state: FSMContext,
    settings: Settings,
    i18n_data: dict,
    session: AsyncSession,
) -> None:
    current_state = await state.get_state()
    if current_state not in (
        AdminStates.waiting_for_ad_source.state,
        AdminStates.waiting_for_ad_start_param.state,
        AdminStates.waiting_for_ad_cost.state,
    ):
        return

    current_lang = i18n_data.get("current_language", settings.DEFAULT_LANGUAGE)
    i18n: JsonI18n | None = i18n_data.get("i18n_instance")
    _ = lambda key, **kwargs: i18n.gettext(current_lang, key, **kwargs) if i18n else key

    data = await state.get_data()
    page = data.get("ad_list_page", 0)
    cancel = (
        get_admin_back_keyboard(current_lang, i18n, f"admin_ads:page:{page}", "cancel_button")
        if i18n
        else None
    )

    if current_state == AdminStates.waiting_for_ad_source.state:
        source = (message.text or "").strip()
        if not source or len(source) > 64:
            await message.answer(_("admin_ads_invalid_source"))
            return
        await state.update_data(ad_source=source)
        await state.set_state(AdminStates.waiting_for_ad_start_param)
        await message.answer(_("admin_ads_create_start_param_prompt"), reply_markup=cancel)
        return

    if current_state == AdminStates.waiting_for_ad_start_param.state:
        start_param = (message.text or "").strip()
        # Allow alnum underscore dash only
        import re as _re

        if not _re.match(r"^[A-Za-z0-9_\-]{2,64}$", start_param):
            await message.answer(_("admin_ads_invalid_start_param"))
            return
        await state.update_data(ad_start_param=start_param)
        await state.set_state(AdminStates.waiting_for_ad_cost)
        await message.answer(_("admin_ads_create_cost_prompt"), reply_markup=cancel)
        return

    if current_state == AdminStates.waiting_for_ad_cost.state:
        text = (message.text or "").replace(",", ".").strip()
        try:
            cost = float(text)
            if cost < 0 or cost > 1e8:
                raise ValueError()
        except Exception:
            await message.answer(_("admin_ads_invalid_cost"))
            return

        try:
            campaign = await ad_dal.create_campaign(
                session,
                source=data.get("ad_source", "unknown"),
                start_param=data.get("ad_start_param", "NA"),
                cost=cost,
            )
            await session.commit()
        except ValueError as ve:
            await session.rollback()
            if str(ve) == "ad_campaign_start_param_exists":
                await message.answer(_("admin_ads_start_param_exists"))
            else:
                await message.answer(_("error_occurred_try_again"))
            return
        except Exception as e:
            await session.rollback()
            logger.exception("Failed to create ad campaign: %s", e)
            await message.answer(_("error_occurred_try_again"))
            return

        await state.clear()
        _ = lambda key, **kwargs: i18n.gettext(current_lang, key, **kwargs) if i18n else key
        await message.answer(
            _(
                "admin_ads_created_success",
                id=campaign.ad_campaign_id,
                source=campaign.source,
                start_param=campaign.start_param,
                cost=f"{campaign.cost:.2f}",
            )
        )
        # Offer back to ads menu
        await message.answer(
            _("admin_ads_back_to_menu_hint"),
            reply_markup=(
                get_admin_back_keyboard(
                    current_lang, i18n, f"admin_ads:page:{data.get('ad_list_page', 0)}"
                )
                if i18n
                else None
            ),
        )
