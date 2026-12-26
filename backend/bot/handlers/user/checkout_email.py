"""Verify checkout email in the active Telegram conversation."""

import logging
from datetime import UTC, datetime, timedelta
from typing import Any

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from bot.app.web.webapp.cache_helpers import invalidate_webapp_user_caches
from bot.infra.event_payloads import AccountEmailLinkedPayload
from bot.middlewares.confirmation import answer_confirmation
from bot.services.account_checkout_merge import (
    delete_merged_source_panel_user,
    merge_confirmed_accounts,
)
from bot.services.checkout_email import checkout_email_enabled, checkout_email_missing
from bot.services.email_auth_service import (
    EmailAuthService,
    EmailCodeRequestResult,
    normalize_email,
)
from bot.services.subscription_service_impl.core import SubscriptionService
from bot.utils.callback_answer import callback_message
from config.settings import Settings
from db.dal import user_dal, user_email_dal
from db.dal.user_dal import UserMergeConflictError
from db.models import User
from db.transaction_events import defer_event_until_commit

logger = logging.getLogger(__name__)


class VerifyCheckoutEmail(StatesGroup):
    address = State()
    code = State()
    merge = State()


CANCEL_CALLBACK = "main_action:back_to_main"


def text(data: dict, key: str, **kwargs: object) -> str:
    return data["i18n_instance"].gettext(data["current_language"], key, **kwargs)


def tr(data: dict, key: str) -> str:
    return text(data, "wa_checkout_email_bot_" + key)


def button(label: str, data: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text=label, callback_data=data)]]
    )


def keyboard(strings: dict, *actions: str) -> InlineKeyboardMarkup:
    """Rows for the flow's exits: ``merge``, ``resend``, ``other`` address and ``cancel``."""
    labels = {
        "merge": (tr(strings, "merge"), "checkout_email:merge"),
        "resend": (text(strings, "wa_resend_code"), "checkout_email:resend"),
        "other": (tr(strings, "other"), "checkout_email:begin"),
        "cancel": (text(strings, "cancel_button"), CANCEL_CALLBACK),
    }
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=labels[action][0], callback_data=labels[action][1])]
            for action in actions
        ]
    )


def code_keyboard(strings: dict) -> InlineKeyboardMarkup:
    return keyboard(strings, "resend", "other", "cancel")


def conflict_keyboard(strings: dict) -> InlineKeyboardMarkup:
    return keyboard(strings, "merge", "other", "cancel")


async def prompt_if_required(callback: CallbackQuery, data: dict[str, Any]) -> bool:
    settings = data.get("settings")
    if not checkout_email_enabled(settings) or not callback.message:
        return False
    action = callback.data or ""
    from bot.payment_providers import iter_provider_specs

    prefixes = tuple(
        f"{spec.callback_prefix}:" for spec in iter_provider_specs() if spec.callback_prefix
    )
    if not action.startswith(("pay_", "tariff_change:pay:", *prefixes)):
        return False
    session = data["session"]
    user = await user_dal.get_user_by_telegram_id(session, callback.from_user.id)
    if user is None or not await checkout_email_missing(session, settings, user):
        return False
    strings = data["i18n_data"]
    await data["state"].update_data(checkout_resume=action, checkout_account=int(user.user_id))
    await callback_message(callback).answer(
        tr(strings, "start"), reply_markup=button(tr(strings, "begin"), "checkout_email:begin")
    )
    await callback.answer()
    return True


async def begin(callback: CallbackQuery, state: FSMContext, i18n_data: dict):
    if not (await state.get_data()).get("checkout_resume"):
        await callback.answer(tr(i18n_data, "error"), show_alert=True)
        return
    await state.set_state(VerifyCheckoutEmail.address)
    await callback_message(callback).answer(
        tr(i18n_data, "address"), reply_markup=keyboard(i18n_data, "cancel")
    )
    await callback.answer()


async def account(telegram_id: int | None, state: FSMContext, session: AsyncSession) -> User | None:
    user = await user_dal.get_user_by_telegram_id(session, telegram_id) if telegram_id else None
    data = await state.get_data()
    if user is None or user.is_banned or int(user.user_id) != data.get("checkout_account"):
        await state.clear()
        return None
    return user


async def target(message: Message, state: FSMContext, session: AsyncSession) -> User | None:
    return await account(message.from_user.id if message.from_user else None, state, session)


async def send_code(
    session: AsyncSession,
    email_auth_service: EmailAuthService,
    i18n_data: dict,
    user: User,
    email: str,
) -> EmailCodeRequestResult | None:
    try:
        result = await email_auth_service.request_code(
            session,
            email=email,
            purpose="link_email",
            language_code=i18n_data["current_language"],
            target_user_id=int(user.user_id),
        )
        await session.commit()
    except Exception:
        await session.rollback()
        logger.exception("Checkout email delivery failed")
        return None
    return result


async def finish(message: Message, state: FSMContext, strings: dict):
    resumed = (await state.get_data()).get("checkout_resume")
    await state.clear()
    if resumed:
        await answer_confirmation(
            message,
            state,
            tr(strings, "verified"),
            button(tr(strings, "resume"), resumed),
        )
        return
    await message.answer(tr(strings, "verified"))


async def address(
    message: Message,
    state: FSMContext,
    i18n_data: dict,
    session: AsyncSession,
    email_auth_service: EmailAuthService,
):
    user = await target(message, state, session)
    if not user:
        return
    email = normalize_email(message.text or "")
    result = await send_code(session, email_auth_service, i18n_data, user, email)
    if result is None or not result.ok:
        await message.answer(tr(i18n_data, "error"), reply_markup=keyboard(i18n_data, "cancel"))
        return
    await state.update_data(checkout_address=email)
    await state.set_state(VerifyCheckoutEmail.code)
    await message.answer(tr(i18n_data, "code"), reply_markup=code_keyboard(i18n_data))


async def resend(
    callback: CallbackQuery,
    state: FSMContext,
    i18n_data: dict,
    session: AsyncSession,
    email_auth_service: EmailAuthService,
):
    email = (await state.get_data()).get("checkout_address")
    if await state.get_state() != VerifyCheckoutEmail.code.state or not email:
        await callback.answer(tr(i18n_data, "error"), show_alert=True)
        return
    user = await account(callback.from_user.id, state, session)
    if not user:
        await callback.answer(tr(i18n_data, "error"), show_alert=True)
        return
    result = await send_code(session, email_auth_service, i18n_data, user, str(email))
    if result is not None and result.ok:
        await callback.answer(text(i18n_data, "wa_email_sent_to", email=email))
    elif result is not None and result.error == "rate_limited" and result.retry_after:
        await callback.answer(
            text(i18n_data, "wa_auth_resend_wait", seconds=result.retry_after), show_alert=True
        )
    else:
        await callback.answer(tr(i18n_data, "error"), show_alert=True)


async def owner(session: AsyncSession, email: str) -> User | None:
    return await user_dal.get_user_by_email(
        session, email
    ) or await user_email_dal.get_user_by_verified_email_address(session, email)


async def code(
    message: Message,
    state: FSMContext,
    i18n_data: dict,
    session: AsyncSession,
    email_auth_service: EmailAuthService,
    subscription_service: SubscriptionService,
):
    user = await target(message, state, session)
    if not user:
        return
    email = (await state.get_data())["checkout_address"]
    user_id = int(user.user_id)
    result = await email_auth_service.verify_code(
        session, email=email, purpose="link_email", code=message.text or "", target_user_id=user_id
    )
    if not result.ok:
        await session.commit()
        await message.answer(tr(i18n_data, "error"), reply_markup=code_keyboard(i18n_data))
        return
    user = await user_dal.lock_user_by_id(session, user_id)
    if not user or user.is_banned:
        await session.rollback()
        await state.clear()
        return
    if user.email and user.email_verified_at:
        await session.commit()
        await finish(message, state, i18n_data)
        return
    other = await owner(session, email)
    if other is not None and int(other.user_id) != user_id:
        await session.commit()
        await state.update_data(
            checkout_source=int(other.user_id),
            checkout_until=(datetime.now(UTC) + timedelta(minutes=5)).timestamp(),
        )
        await state.set_state(VerifyCheckoutEmail.merge)
        await message.answer(tr(i18n_data, "conflict"), reply_markup=conflict_keyboard(i18n_data))
        return
    now = datetime.now(UTC)
    try:
        await user_email_dal.upsert_user_email_address(
            session,
            user_id=user_id,
            email=email,
            source="email",
            verified_at=now,
            is_primary=True,
            is_notification=True,
        )
        user.email = email
        user.notification_email = email
        user.email_verified_at = now
        defer_event_until_commit(
            session, AccountEmailLinkedPayload(user_id=user_id, email=email, first_link=True)
        )
        await session.commit()
    except (IntegrityError, user_email_dal.EmailAddressConflictError):
        await session.rollback()
        await state.set_state(VerifyCheckoutEmail.address)
        await message.answer(tr(i18n_data, "error"), reply_markup=keyboard(i18n_data, "cancel"))
        return
    if user.panel_user_uuid:
        try:
            await subscription_service.panel_service.update_user_details_on_panel(
                user.panel_user_uuid, {"email": email}, log_response=False
            )
        except Exception:
            logger.exception("Could not synchronize verified checkout email to panel")
    await finish(message, state, i18n_data)


async def merge(
    callback: CallbackQuery,
    state: FSMContext,
    i18n_data: dict,
    session: AsyncSession,
    settings: Settings,
    subscription_service: SubscriptionService,
):
    data = await state.get_data()
    user = await user_dal.get_user_by_telegram_id(session, callback.from_user.id)
    other = await owner(session, data["checkout_address"])
    message = callback_message(callback)
    if not (
        user
        and other
        and not user.is_banned
        and not other.is_banned
        and int(user.user_id) == data["checkout_account"]
        and int(other.user_id) == data["checkout_source"]
        and float(data["checkout_until"]) > datetime.now(UTC).timestamp()
    ):
        await state.set_state(VerifyCheckoutEmail.address)
        await callback.answer(tr(i18n_data, "error"), show_alert=True)
        return
    source_uuid = other.panel_user_uuid
    source_user_id, target_user_id = int(other.user_id), int(user.user_id)
    try:
        merged = await merge_confirmed_accounts(
            subscription_service,
            session,
            source_user_id=source_user_id,
            target_user_id=target_user_id,
            reason="explicit_email_merge",
            send_user_email=True,
        )
        await session.commit()
    except UserMergeConflictError:
        await session.rollback()
        await state.set_state(VerifyCheckoutEmail.address)
        await message.answer(tr(i18n_data, "blocked"), reply_markup=keyboard(i18n_data, "cancel"))
        await callback.answer()
        return
    try:
        await delete_merged_source_panel_user(
            subscription_service.panel_service,
            source_panel_uuid=source_uuid,
            final_panel_uuid=merged.panel_user_uuid,
        )
        await subscription_service.sync_main_traffic_limit_to_panel(session, int(merged.user_id))
        await session.commit()
    except Exception:
        await session.rollback()
        logger.exception("Panel reconciliation pending after bot checkout account merge")
    # The cabinet must not show either account's pre-merge profile from its cache.
    await invalidate_webapp_user_caches(
        settings, target_user_id, source_user_id, include_devices=True
    )
    await finish(message, state, i18n_data)
    await callback.answer()


async def merge_pending(
    message: Message, state: FSMContext, i18n_data: dict, session: AsyncSession
):
    """Text sent while the merge question is open repeats it with its exits."""
    if await target(message, state, session):
        await message.answer(tr(i18n_data, "conflict"), reply_markup=conflict_keyboard(i18n_data))


def build_checkout_email_router() -> Router:
    router = Router(name="checkout_email")
    router.callback_query.register(begin, F.data == "checkout_email:begin")
    router.callback_query.register(resend, F.data == "checkout_email:resend")
    router.message.register(address, VerifyCheckoutEmail.address, F.text, ~F.text.startswith("/"))
    router.message.register(code, VerifyCheckoutEmail.code, F.text, ~F.text.startswith("/"))
    router.message.register(
        merge_pending, VerifyCheckoutEmail.merge, F.text, ~F.text.startswith("/")
    )
    router.callback_query.register(
        merge, VerifyCheckoutEmail.merge, F.data == "checkout_email:merge"
    )
    return router
