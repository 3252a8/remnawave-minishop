import logging
from datetime import UTC, datetime

from aiogram import Bot, F, types
from aiogram.fsm.context import FSMContext
from aiogram.utils.keyboard import InlineKeyboardBuilder
from aiogram.utils.markdown import hcode
from aiogram.utils.text_decorations import html_decoration as hd
from sqlalchemy.ext.asyncio import AsyncSession

from bot.keyboards.inline.admin_keyboards import get_admin_back_keyboard
from bot.middlewares.i18n import JsonI18n
from bot.services.account_roles import can_ban_account
from bot.services.account_roles import is_admin as account_is_admin
from bot.services.panel_api_service import PanelApiService
from bot.services.referral_service import ReferralService
from bot.services.reward_journal import journal_reward, journal_rewards, reward_journal_text
from bot.services.subscription_service_impl.core import SubscriptionService
from bot.states.admin_states import AdminStates
from bot.utils.callback_answer import (
    callback_message,
)
from config.settings import Settings
from db.dal import message_log_dal, user_dal
from db.models import User

from .user_management_cards import (
    _send_with_profile_link_fallback,
    format_user_card,
    get_user_card_keyboard,
    user_card_back_callback,
    user_card_origin_target,
    user_card_return_origin,
)
from .user_management_common import (
    _admin_user_button_label,
    _admin_user_reference_label,
    _resolve_bot_username,
    router,
)

logger = logging.getLogger(__name__)


async def handle_view_user_logs(
    callback: types.CallbackQuery,
    user: User,
    session: AsyncSession,
    settings: Settings,
    i18n_instance: JsonI18n,
    lang: str,
    *,
    origin: str | None = None,
) -> None:
    """Show recent user logs"""
    _ = lambda key, **kwargs: i18n_instance.gettext(lang, key, **kwargs)

    try:
        # Get recent logs for user
        logs = await message_log_dal.get_user_message_logs(
            session, user.user_id, limit=10, offset=0
        )

        if not logs:
            await callback.answer(_("admin_user_no_logs"), show_alert=True)
            return

        public_id = getattr(user, "minishop_id", None) or "—"
        logs_text_parts = [f"{_('admin_user_recent_actions_title', user_id=public_id)}\n"]
        rewards = await journal_rewards(session, logs)

        for log in logs:
            timestamp = log.timestamp.strftime("%Y-%m-%d %H:%M") if log.timestamp else "N/A"
            event_type = log.event_type or "N/A"
            reward = journal_reward(log, rewards)
            if reward is not None:
                # Worded like the web journal; short and bounded, so never cut.
                content_preview = hd.quote(reward_journal_text(reward, _))
            else:
                # Users write this text; quote it after cutting so no entity is split.
                content_preview = hd.quote(
                    (log.content or "")[:50] + ("..." if len(log.content or "") > 50 else "")
                )

            logs_text_parts.append(
                f"🕐 {hcode(timestamp)} - {hcode(event_type)}\n   {content_preview}"
            )

        logs_text = "\n\n".join(logs_text_parts)

        # Keep the card origin through both log views and their pagination.
        origin = origin if origin is not None else user_card_return_origin(callback, user.user_id)
        card_target = f"uc:{user.user_id}"
        if origin:
            card_target += f":{origin}"
        builder = InlineKeyboardBuilder()
        builder.button(
            text=_(key="admin_user_view_all_logs_button"),
            callback_data=f"ul:{user.user_id}:0:{origin}",
        )
        builder.button(
            text=_(key="admin_user_back_to_card_button"),
            callback_data=card_target,
        )
        builder.adjust(1)

        try:
            await callback_message(callback).edit_text(
                logs_text, reply_markup=builder.as_markup(), parse_mode="HTML"
            )
        except Exception:
            await callback_message(callback).answer(
                logs_text, reply_markup=builder.as_markup(), parse_mode="HTML"
            )

        await callback.answer()

    except Exception as e:
        logger.error("Error viewing logs for user %s: %s", user.user_id, e)
        await callback.answer(_("admin_user_logs_error"), show_alert=True)


async def handle_view_user_invitees(
    callback: types.CallbackQuery,
    user: User,
    session: AsyncSession,
    i18n_instance: JsonI18n,
    lang: str,
    *,
    page: int = 0,
    origin: str | None = None,
) -> None:
    """Show users invited by the selected account."""
    _ = lambda key, **kwargs: i18n_instance.gettext(lang, key, **kwargs)
    page_size = 10
    origin = origin if origin is not None else user_card_return_origin(callback, user.user_id)
    suffix = f":{origin}" if origin else ""
    card_target = f"uc:{user.user_id}{suffix}"
    safe_page = max(0, int(page or 0))

    try:
        total = await user_dal.count_users_referred_by(session, user.user_id)
        total_pages = max(1, (total + page_size - 1) // page_size)
        if safe_page >= total_pages:
            safe_page = total_pages - 1
        invitees = await user_dal.get_users_referred_by(
            session,
            user.user_id,
            limit=page_size,
            offset=safe_page * page_size,
        )

        header = _(
            "admin_user_invitees_message_title",
            user=hcode(_admin_user_reference_label(user)),
            total=total,
            current=safe_page + 1,
            total_pages=total_pages,
        )
        if total <= 0:
            invitees_text = f"{header}\n\n{_('admin_user_invitees_empty')}"
        else:
            lines = []
            for index, invitee in enumerate(invitees, start=safe_page * page_size + 1):
                registered = (
                    invitee.registration_date.strftime("%Y-%m-%d")
                    if invitee.registration_date
                    else ""
                )
                suffix = (
                    _("admin_user_invitee_registered_suffix", date=registered) if registered else ""
                )
                lines.append(
                    _(
                        "admin_user_invitee_item",
                        index=index,
                        user=hcode(_admin_user_reference_label(invitee)),
                        suffix=suffix,
                    )
                )
            invitees_text = "\n".join([header, "", *lines])

        builder = InlineKeyboardBuilder()
        for invitee in invitees:
            return_origin = f"i{user.user_id}.{safe_page}"
            if origin and len(f"uc:{invitee.user_id}:{return_origin}.{origin}") <= 62:
                return_origin += f".{origin}"
            builder.row(
                types.InlineKeyboardButton(
                    text=_admin_user_button_label(invitee),
                    callback_data=f"uc:{invitee.user_id}:{return_origin}",
                )
            )

        pagination_buttons = []
        if safe_page > 0:
            pagination_buttons.append(
                types.InlineKeyboardButton(
                    text=_("prev_page_button"),
                    callback_data=f"ui:{user.user_id}:{safe_page - 1}{suffix}",
                )
            )
        if safe_page < total_pages - 1:
            pagination_buttons.append(
                types.InlineKeyboardButton(
                    text=_("next_page_button"),
                    callback_data=f"ui:{user.user_id}:{safe_page + 1}{suffix}",
                )
            )
        if pagination_buttons:
            builder.row(*pagination_buttons)
        builder.row(
            types.InlineKeyboardButton(
                text=_("admin_user_back_to_card_button"),
                callback_data=card_target,
            )
        )
        builder.row(
            types.InlineKeyboardButton(
                text=_("back_to_admin_panel_button"), callback_data="admin_action:main"
            )
        )

        try:
            await callback_message(callback).edit_text(
                invitees_text, reply_markup=builder.as_markup(), parse_mode="HTML"
            )
        except Exception:
            await callback_message(callback).answer(
                invitees_text, reply_markup=builder.as_markup(), parse_mode="HTML"
            )

        await callback.answer()
    except Exception as exc:
        logger.exception("Error viewing invitees for user %s: %s", user.user_id, exc)
        await callback.answer(_("admin_user_invitees_error"), show_alert=True)


async def _user_card_content(
    user: User,
    bot: Bot | None,
    subscription_service: SubscriptionService,
    session: AsyncSession,
    settings: Settings,
    i18n: JsonI18n,
    lang: str,
    origin: str,
) -> tuple[str, types.InlineKeyboardMarkup]:
    referral_service = ReferralService(settings, subscription_service, bot, i18n)
    text = await format_user_card(
        user,
        session,
        subscription_service,
        i18n,
        lang,
        referral_service,
        settings=settings,
        bot_username=await _resolve_bot_username(bot),
    )
    markup = get_user_card_keyboard(
        user.user_id,
        i18n,
        lang,
        user.referred_by_id,
        telegram_id=user.telegram_id,
        origin=origin,
    ).as_markup()
    return text, markup


async def handle_refresh_user_card(
    callback: types.CallbackQuery,
    user: User,
    subscription_service: SubscriptionService,
    session: AsyncSession,
    settings: Settings,
    i18n_instance: JsonI18n,
    lang: str,
    *,
    origin: str | None = None,
) -> None:
    """Refresh user card with latest information"""
    try:
        # Reload user from database
        fresh_user = await user_dal.get_user_by_id(session, user.user_id)
        if not fresh_user:
            await callback.answer("User not found", show_alert=True)
            return

        user_card_text, markup = await _user_card_content(
            fresh_user,
            callback_message(callback).bot,
            subscription_service,
            session,
            settings,
            i18n_instance,
            lang,
            origin if origin is not None else user_card_return_origin(callback, user.user_id),
        )

        try:
            await _send_with_profile_link_fallback(
                callback_message(callback).edit_text,
                text=user_card_text,
                markup=markup,
                user_id=fresh_user.user_id,
                parse_mode="HTML",
            )
        except Exception:
            await _send_with_profile_link_fallback(
                callback_message(callback).answer,
                text=user_card_text,
                markup=markup,
                user_id=fresh_user.user_id,
                parse_mode="HTML",
            )

        await callback.answer()

    except Exception as e:
        logger.error("Error refreshing user card for %s: %s", user.user_id, e)
        await callback.answer("Error refreshing user card", show_alert=True)


# Destructive deletion flow
async def handle_delete_user_prompt(
    callback: types.CallbackQuery,
    state: FSMContext,
    user: User,
    settings: Settings,
    i18n_instance: JsonI18n,
    lang: str,
    session: AsyncSession,
) -> None:
    """Trigger confirmation workflow for destructive deletion."""
    _ = lambda key, **kwargs: i18n_instance.gettext(lang, key, **kwargs)

    admin = callback.from_user
    admin_id = admin.id if admin else None
    admin_account = await user_dal.get_user_by_telegram_id(session, admin_id) if admin_id else None
    if not admin_account or not await account_is_admin(session, int(admin_account.user_id)):
        logger.warning(
            "Unauthorized delete attempt by user %s targeting %s.", admin_id, user.user_id
        )
        await callback.answer(
            _(
                "admin_user_delete_not_allowed",
            ),
            show_alert=True,
        )
        return

    await state.update_data(
        target_user_id=user.user_id,
        target_minishop_id=getattr(user, "minishop_id", None),
        delete_initiator_id=int(admin_account.user_id),
        delete_return_origin=user_card_return_origin(callback, user.user_id),
    )
    await state.set_state(AdminStates.waiting_for_user_delete_confirmation)

    prompt_text = _(
        "admin_user_delete_confirmation_prompt",
        user_id=hcode(str(getattr(user, "minishop_id", None) or "—")),
    )

    markup = get_admin_back_keyboard(
        lang, i18n_instance, user_card_back_callback(callback, user.user_id), "cancel_button"
    )
    try:
        await callback_message(callback).answer(prompt_text, parse_mode="HTML", reply_markup=markup)
    except Exception as e:
        logger.error("Failed to send delete confirmation prompt for user %s: %s", user.user_id, e)
        await callback_message(callback).reply(prompt_text, parse_mode="HTML", reply_markup=markup)

    await callback.answer()


async def _log_admin_user_deletion(
    session: AsyncSession,
    admin_id: int,
    admin_user: types.User | None,
    target_user_id: int,
    target_minishop_id: str | None = None,
) -> None:
    """Store audit log for successful deletion."""
    try:
        await message_log_dal.create_message_log_no_commit(
            session,
            {
                "user_id": admin_id,
                "telegram_username": admin_user.username if admin_user else None,
                "telegram_first_name": admin_user.first_name if admin_user else None,
                "event_type": "admin:user_deleted",
                "content": f"Admin deleted user {target_minishop_id or '—'}",
                "raw_update_preview": None,
                "is_admin_event": True,
                "target_user_id": target_user_id,
                "timestamp": datetime.now(UTC),
            },
        )
    except Exception as e:
        logger.exception(
            "Failed to log deletion audit for admin %s -> user %s: %s", admin_id, target_user_id, e
        )


# Message handlers for state-based inputs


@router.message(AdminStates.waiting_for_user_delete_confirmation, F.text)
async def process_delete_user_confirmation_handler(
    message: types.Message,
    state: FSMContext,
    settings: Settings,
    i18n_data: dict,
    panel_service: PanelApiService,
    session: AsyncSession,
    subscription_service: SubscriptionService | None = None,
) -> None:
    """Confirm and execute destructive user deletion."""
    current_lang = i18n_data.get("current_language", settings.DEFAULT_LANGUAGE)
    i18n: JsonI18n | None = i18n_data.get("i18n_instance")
    if not i18n:
        await message.reply("Language service error.")
        await state.clear()
        return
    _ = lambda key, **kwargs: i18n.gettext(current_lang, key, **kwargs)

    admin = message.from_user
    admin_id = admin.id if admin else None
    admin_account = await user_dal.get_user_by_telegram_id(session, admin_id) if admin_id else None
    if not admin_account or not await account_is_admin(session, int(admin_account.user_id)):
        logger.warning("Unauthorized delete confirmation attempt by user %s.", admin_id)
        await message.answer(
            _(
                "admin_user_delete_not_allowed",
            )
        )
        await state.clear()
        return

    data = await state.get_data()
    target_user_id = data.get("target_user_id")
    if not target_user_id:
        await message.answer(
            _(
                "admin_user_delete_state_missing",
            )
        )
        await state.clear()
        return

    confirmation_input = (message.text or "").strip() if message.text else ""
    if confirmation_input.lower() in {"/cancel", "cancel"}:
        await state.clear()
        await message.answer(_("admin_user_delete_cancelled"))
        if subscription_service is not None and message.bot is not None:
            user = await user_dal.get_user_by_id(session, int(target_user_id))
            if user is not None:
                text, markup = await _user_card_content(
                    user,
                    message.bot,
                    subscription_service,
                    session,
                    settings,
                    i18n,
                    current_lang,
                    data.get("delete_return_origin", ""),
                )
                await _send_with_profile_link_fallback(
                    message.answer, text=text, markup=markup, user_id=user.user_id
                )
        return

    target_minishop_id = str(data.get("target_minishop_id") or "").strip()
    accepted_confirmations = {str(target_user_id)}
    if target_minishop_id:
        accepted_confirmations.add(target_minishop_id)
    if confirmation_input.lower() not in accepted_confirmations:
        await message.answer(
            _(
                "admin_user_delete_mismatch",
            )
        )
        await state.clear()
        return

    await state.clear()
    user_model = await user_dal.get_user_by_id(session, target_user_id)
    if not user_model:
        await message.answer(
            _(
                "admin_user_delete_already_removed",
            )
        )
        await state.clear()
        return

    try:
        if not await can_ban_account(session, int(admin_account.user_id), target_user_id):
            await session.rollback()
            await state.clear()
            await message.answer(_("admin_user_delete_not_allowed"))
            return

        panel_user_uuids = await user_dal.get_panel_user_uuids_for_user(
            session,
            target_user_id,
            user=user_model,
        )
        for panel_uuid in panel_user_uuids:
            panel_deleted = await panel_service.delete_user_from_panel(panel_uuid)
            if not panel_deleted:
                await message.answer(
                    _(
                        "admin_user_delete_panel_error",
                    )
                )
                await session.rollback()
                await state.clear()
                return

        deleted = await user_dal.delete_user_and_relations(session, target_user_id)
        if not deleted:
            await message.answer(
                _(
                    "admin_user_delete_already_removed",
                )
            )
            await state.clear()
            return

        await _log_admin_user_deletion(
            session,
            int(admin_account.user_id),
            admin,
            target_user_id,
            target_minishop_id or getattr(user_model, "minishop_id", None),
        )
        await session.commit()

        label, target = user_card_origin_target(data.get("delete_return_origin", ""))
        await message.answer(
            _(
                "admin_user_delete_success",
                user_id=hcode(
                    str(target_minishop_id or getattr(user_model, "minishop_id", None) or "—")
                ),
            ),
            reply_markup=get_admin_back_keyboard(current_lang, i18n, target, label),
            parse_mode="HTML",
        )
    except Exception as e:
        logger.exception("Error deleting user %s: %s", target_user_id, e)
        await session.rollback()
        await message.answer(
            _(
                "admin_user_delete_error",
            )
        )
    finally:
        await state.clear()
