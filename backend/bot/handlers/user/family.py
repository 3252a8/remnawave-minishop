"""Accept access shared by another customer from a private chat."""

import logging
import re
from collections.abc import Callable

from aiogram import F, Router, types
from aiogram.fsm.context import FSMContext
from aiogram.utils.text_decorations import html_decoration as hd
from sqlalchemy.ext.asyncio import AsyncSession

from bot.app.web.webapp.cache_helpers import invalidate_webapp_user_caches
from bot.middlewares.i18n import JsonI18n
from bot.services import family_access
from bot.services.family_access import FamilyAccessError
from bot.services.family_links import FAMILY_TOKEN_PATTERN
from bot.services.subscription_service_impl.core import SubscriptionService
from bot.utils.callback_answer import callback_message, safe_answer_callback
from bot.utils.plurals import integer_plural_form
from bot.utils.text_sanitizer import name_for_others
from config.settings import Settings
from db.dal import user_dal
from db.models import User

from .start_channel import ensure_required_channel_subscription

router = Router(name="user_family")
logger = logging.getLogger(__name__)

ACCEPT_PREFIX = "family:accept:"
# In the cabinet these two refusals are the second line under a heading.
_HEADINGS = {
    "family_own_link": "wa_arrival_own_link",
    "family_already_open": "wa_arrival_already_open",
}


def _refusal(translate: Callable[..., str], code: str) -> str:
    text = translate(f"wa_{code}")
    heading = _HEADINGS.get(code)
    return f"{translate(heading)}. {text}" if heading else text


async def show_family_invitation(
    message: types.Message,
    *,
    token: str,
    user: User,
    settings: Settings,
    i18n_data: dict,
    subscription_service: SubscriptionService,
    session: AsyncSession,
) -> None:
    i18n: JsonI18n | None = i18n_data.get("i18n_instance")
    language = i18n_data.get("current_language", settings.DEFAULT_LANGUAGE)
    _ = lambda key, **kw: i18n.gettext(language, key, **kw) if i18n else key
    if user.is_banned:
        await message.answer(_("user_is_banned"))
        return
    try:
        member = await family_access.invitation(session, settings, token, int(user.user_id))
    except FamilyAccessError as exc:
        await message.answer(_refusal(_, exc.code))
        return
    conflict, _ends_at = await family_access.acceptance_conflict(session, int(user.user_id))
    owner_id = int(member.owner_id)
    conflict = conflict or await family_access.owner_conflict(
        session, subscription_service, owner_id
    )
    if conflict:
        await message.answer(_(f"wa_{conflict}"))
        return
    owner = await user_dal.get_user_by_id(session, owner_id)
    name = name_for_others(owner.first_name, owner.username) if owner else ""
    plan = await family_access.owner_plan(session, subscription_service, owner_id)
    devices = plan.devices_of(member)
    form = integer_plural_form(devices, language) if devices else "unlimited"
    terms = _(f"family_invitation_devices_{form}", count=devices)
    if plan.tariff is not None and plan.tariff.monthly_gb:
        terms += " " + _("family_invitation_traffic")
    text = "\n\n".join(
        [
            _("family_invitation_title", name=hd.quote(name))
            if name
            else _("family_invitation_title_unnamed"),
            terms,
        ]
    )
    await message.answer(
        text,
        parse_mode="HTML",
        reply_markup=types.InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    types.InlineKeyboardButton(
                        text=_("wa_family_accept"), callback_data=f"{ACCEPT_PREFIX}{token}"
                    )
                ]
            ]
        ),
    )


@router.callback_query(F.data.startswith(ACCEPT_PREFIX))
async def accept_family_callback(
    callback: types.CallbackQuery,
    state: FSMContext,
    settings: Settings,
    i18n_data: dict,
    subscription_service: SubscriptionService,
    session: AsyncSession,
) -> None:
    token = str(callback.data or "").removeprefix(ACCEPT_PREFIX)
    if not callback.message or callback.message.chat.type != "private":
        await safe_answer_callback(callback)
        return
    message = callback_message(callback)
    i18n: JsonI18n | None = i18n_data.get("i18n_instance")
    language = i18n_data.get("current_language", settings.DEFAULT_LANGUAGE)
    _ = lambda key: i18n.gettext(language, key) if i18n else key
    user = await user_dal.get_user_by_telegram_id(session, callback.from_user.id)
    if user is None or user.is_banned or not re.fullmatch(FAMILY_TOKEN_PATTERN, token):
        await safe_answer_callback(callback, _("wa_family_link_used"), show_alert=True)
        return
    user_id = int(user.user_id)
    await state.update_data(pending_family_token=token)
    if not await ensure_required_channel_subscription(
        callback, settings, i18n, language, session, user
    ):
        return
    await safe_answer_callback(callback)
    try:
        member = await family_access.accept(
            session, subscription_service, token=token, user_id=user_id
        )
        owner_id = int(member.owner_id)
        await session.commit()
    except FamilyAccessError as exc:
        await session.rollback()
        known = exc.code.startswith("family_")
        await message.answer(_refusal(_, exc.code) if known else _("user_is_banned"))
        return
    except Exception:
        await session.rollback()
        # Exception text and callback payload may contain the bearer token.
        logger.error("Shared access was not accepted in Telegram for user %s", user_id)
        await message.answer(_("wa_family_panel_unavailable"))
        return
    await state.update_data(pending_family_token=None)
    await invalidate_webapp_user_caches(settings, user_id, owner_id, include_devices=True)
    await message.answer(_("family_accepted"))
    from .start_menus import send_main_menu

    await send_main_menu(
        callback, settings, i18n_data, subscription_service, session, is_edit=False
    )
