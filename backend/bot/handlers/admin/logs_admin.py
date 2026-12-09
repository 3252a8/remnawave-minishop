import contextlib
import csv
import io
import logging
import math
import re
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any, cast

from aiogram import F, Router, types
from aiogram.fsm.context import FSMContext
from aiogram.utils.text_decorations import html_decoration as hd
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from bot.keyboards.inline.admin_keyboards import (
    get_admin_back_keyboard,
    get_logs_menu_keyboard,
    get_logs_pagination_keyboard,
)
from bot.middlewares.i18n import JsonI18n
from bot.services.reward_journal import (
    NBSP,
    journal_content_text,
    journal_reward,
    journal_rewards,
    reward_journal_text,
)
from bot.states.admin_states import AdminStates
from bot.utils.callback_answer import callback_data, callback_message
from bot.utils.csv_export import SpreadsheetWriter
from config.settings import Settings
from db.dal import message_log_dal, user_dal
from db.models import MessageLog, User

logger = logging.getLogger(__name__)

router = Router(name="admin_logs_router")
USERNAME_REGEX = re.compile(r"^[a-zA-Z0-9_]{5,32}$")
EMAIL_REGEX = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _user_email(user: User | None) -> str:
    return str(getattr(user, "email", None) or "").strip()


def _format_user_with_email(
    *,
    first_name: str | None = None,
    username: str | None = None,
    email: str | None = None,
    fallback: str = "",
) -> str:
    parts = []
    if first_name:
        parts.append(first_name)
    if username:
        parts.append(f"(@{username})")

    display = " ".join(parts).strip() or str(fallback or "").strip()
    clean_email = str(email or "").strip()
    if clean_email:
        display = (
            f"{display} · {clean_email}" if display and display != clean_email else clean_email
        )
    return hd.quote(display)


def _format_log_entry_user(log_entry: MessageLog, translate: Callable[..., str]) -> str:
    author = getattr(log_entry, "author_user", None)
    fallback = (
        translate("system_or_unknown_user")
        if not log_entry.user_id
        else f"ID: {getattr(author, 'minishop_id', None) or '—'}"
    )
    return _format_user_with_email(
        first_name=log_entry.telegram_first_name,
        username=log_entry.telegram_username,
        email=_user_email(author),
        fallback=fallback,
    )


async def display_logs_menu(
    callback: types.CallbackQuery, i18n_data: dict, settings: Settings, session: AsyncSession
) -> None:
    current_lang = i18n_data.get("current_language", settings.DEFAULT_LANGUAGE)
    i18n: JsonI18n | None = i18n_data.get("i18n_instance")

    if not i18n or not callback.message:
        await callback.answer("Error displaying logs menu.", show_alert=True)
        return
    _ = lambda key, **kwargs: i18n.gettext(current_lang, key, **kwargs)

    try:
        await callback_message(callback).edit_text(
            text=_(key="admin_logs_menu_title"),
            reply_markup=get_logs_menu_keyboard(i18n, current_lang),
        )
    except Exception as e:
        logger.warning("Failed to edit message for logs menu: %s. Sending new.", e)
        await callback_message(callback).answer(
            text=_(key="admin_logs_menu_title"),
            reply_markup=get_logs_menu_keyboard(i18n, current_lang),
        )
    await callback.answer()


async def _display_formatted_logs(
    target_message: types.Message,
    logs: list[MessageLog],
    total_logs: int,
    current_page_idx: int,
    settings: Settings,
    title_key: str,
    base_pagination_callback_data: str,
    i18n: JsonI18n,
    current_lang: str,
    title_kwargs: dict[str, Any] | None = None,
    *,
    session: AsyncSession,
    pagination_suffix: str = "",
    back_to_user_logs: str | None = None,
) -> None:
    _ = lambda key, **kwargs: i18n.gettext(current_lang, key, **kwargs)
    page_size = settings.LOGS_PAGE_SIZE
    rewards = await journal_rewards(session, logs)
    actual_title_kwargs = title_kwargs or {}

    if not logs and total_logs == 0:
        text = (
            _(title_key, current_page=1, total_pages=1, **actual_title_kwargs)
            + "\n\n"
            + _("admin_no_logs_found")
        )
        reply_markup = get_logs_pagination_keyboard(
            current_page_idx,
            1,
            base_pagination_callback_data,
            i18n,
            current_lang,
            back_to_logs_menu=True,
            pagination_suffix=pagination_suffix,
            back_to_user_logs=back_to_user_logs,
        )
    else:
        total_pages = math.ceil(total_logs / page_size) if page_size > 0 else 1
        text = (
            _(
                title_key,
                current_page=current_page_idx + 1,
                total_pages=max(1, total_pages),
                **actual_title_kwargs,
            )
            + "\n"
        )

        log_entries_text = []
        for log_entry_model in logs:
            user_display = _format_log_entry_user(log_entry_model, _)

            author = getattr(log_entry_model, "author_user", None)
            user_id_display = (
                str(getattr(author, "minishop_id", None) or "—")
                if log_entry_model.user_id is not None
                else "N/A"
            )
            reward = journal_reward(log_entry_model, rewards)
            content_raw = log_entry_model.content or ""
            if reward is not None:
                # Worded like the web journal; short and bounded, so never cut.
                content_preview = hd.quote(reward_journal_text(reward, _))
            else:
                # Users write this text; quote it after cutting so no entity is split.
                content_preview = hd.quote(
                    (content_raw[:100] + "...")
                    if len(content_raw) > 100
                    else (content_raw or "N/A")
                )

            timestamp_str_display = (
                log_entry_model.timestamp.strftime("%Y-%m-%d %H:%M:%S")
                if log_entry_model.timestamp
                else "N/A"
            )

            log_entries_text.append(
                _(
                    "admin_log_entry_format",
                    timestamp_str=timestamp_str_display,
                    user_display=user_display,
                    user_id=user_id_display,
                    event_type=hd.quote(log_entry_model.event_type or "N/A"),
                    content_preview=content_preview,
                ).replace("\n", "\n  ")
            )
        text += "\n\n".join(log_entries_text)
        reply_markup = get_logs_pagination_keyboard(
            current_page_idx,
            total_pages,
            base_pagination_callback_data,
            i18n,
            current_lang,
            back_to_logs_menu=True,
            pagination_suffix=pagination_suffix,
            back_to_user_logs=back_to_user_logs,
        )

    try:
        await target_message.edit_text(
            text, reply_markup=reply_markup, parse_mode="HTML", disable_web_page_preview=True
        )
    except Exception as e:
        logger.warning(
            "Failed to edit message for logs display (len: %s): %s. Sending new message(s).",
            len(text),
            e,
        )

        max_chunk_size = 4000
        for i in range(0, len(text), max_chunk_size):
            chunk = text[i : i + max_chunk_size]
            is_last_chunk = (i + max_chunk_size) >= len(text)
            try:
                await target_message.answer(
                    chunk,
                    reply_markup=reply_markup if is_last_chunk else None,
                    parse_mode="HTML",
                    disable_web_page_preview=True,
                )
            except Exception as e_chunk:
                logger.error("Failed to send log chunk: %s", e_chunk)

                if i == 0:
                    await target_message.answer(
                        _("error_displaying_logs_too_long"),
                        reply_markup=reply_markup if is_last_chunk else None,
                    )
                break


@router.callback_query(F.data.startswith("admin_logs:view_all"))
async def view_all_logs_handler(
    callback: types.CallbackQuery, settings: Settings, i18n_data: dict, session: AsyncSession
) -> None:
    page_idx = 0
    parts = callback_data(callback).split(":")
    if len(parts) == 3:
        try:
            page_idx = int(parts[2])
        except ValueError:
            page_idx = 0

    i18n: JsonI18n | None = i18n_data.get("i18n_instance")
    current_lang = i18n_data.get("current_language", settings.DEFAULT_LANGUAGE)
    if not i18n or not callback.message:
        await callback.answer("Error processing request.", show_alert=True)
        return

    logs_models = await message_log_dal.get_all_message_logs(
        session, settings.LOGS_PAGE_SIZE, page_idx * settings.LOGS_PAGE_SIZE
    )
    total_logs_count = await message_log_dal.count_all_message_logs(session)

    await _display_formatted_logs(
        target_message=cast(types.Message, callback.message),
        logs=logs_models,
        total_logs=total_logs_count,
        current_page_idx=page_idx,
        settings=settings,
        title_key="admin_all_logs_title",
        base_pagination_callback_data="admin_logs:view_all",
        i18n=i18n,
        current_lang=current_lang,
        session=session,
    )
    await callback.answer()


@router.callback_query(F.data == "admin_logs:prompt_user")
async def prompt_user_for_logs_handler(
    callback: types.CallbackQuery,
    state: FSMContext,
    i18n_data: dict,
    settings: Settings,
    session: AsyncSession,
) -> None:
    i18n: JsonI18n | None = i18n_data.get("i18n_instance")
    current_lang = i18n_data.get("current_language", settings.DEFAULT_LANGUAGE)
    if not i18n or not callback.message:
        await callback.answer("Error preparing user log prompt.", show_alert=True)
        return
    _ = lambda key, **kwargs: i18n.gettext(current_lang, key, **kwargs)

    await callback_message(callback).edit_text(
        text=_("admin_prompt_for_user_id_or_username_logs"),
        reply_markup=get_admin_back_keyboard(
            current_lang, i18n, "admin_action:view_logs_menu", "cancel_button"
        ),
    )
    await state.set_state(AdminStates.waiting_for_user_id_for_logs)
    await callback.answer()


@router.message(AdminStates.waiting_for_user_id_for_logs, F.text)
async def process_user_id_for_logs_handler(
    message: types.Message,
    state: FSMContext,
    settings: Settings,
    i18n_data: dict,
    session: AsyncSession,
) -> None:
    await state.clear()

    i18n: JsonI18n | None = i18n_data.get("i18n_instance")
    current_lang = i18n_data.get("current_language", settings.DEFAULT_LANGUAGE)
    if not i18n:
        await message.reply("Language service error.")
        return
    _ = lambda key, **kwargs: i18n.gettext(current_lang, key, **kwargs)

    input_text = (message.text or "").strip() if message.text else ""
    user_model_for_logs: User | None = None

    if input_text.lower().startswith("ms_"):
        user_model_for_logs = await session.scalar(
            select(User).where(User.minishop_id == input_text.lower())
        )
    elif input_text.isdigit() or (input_text.startswith("-") and input_text[1:].isdigit()):
        with contextlib.suppress(ValueError):
            user_model_for_logs = await user_dal.get_user_by_id(session, int(input_text))
    elif EMAIL_REGEX.match(input_text):
        user_model_for_logs = await user_dal.get_user_by_email(session, input_text)
    elif input_text.startswith("@") and USERNAME_REGEX.match(input_text[1:]):
        user_model_for_logs = await user_dal.get_user_by_username(session, input_text[1:])
    elif USERNAME_REGEX.match(input_text):
        user_model_for_logs = await user_dal.get_user_by_username(session, input_text)

    if not user_model_for_logs:
        await message.answer(_("admin_log_user_not_found", input=input_text))
        return

    target_user_id = user_model_for_logs.user_id
    user_display_name = _format_user_with_email(
        first_name=user_model_for_logs.first_name,
        username=user_model_for_logs.username,
        email=user_model_for_logs.email,
        fallback=f"ID {user_model_for_logs.minishop_id}",
    )

    logs_models = await message_log_dal.get_user_message_logs(
        session, target_user_id, settings.LOGS_PAGE_SIZE, 0
    )
    total_user_logs_count = await message_log_dal.count_user_message_logs(session, target_user_id)

    await _display_formatted_logs(
        target_message=message,
        logs=logs_models,
        total_logs=total_user_logs_count,
        current_page_idx=0,
        settings=settings,
        title_key="admin_user_logs_title",
        base_pagination_callback_data=f"admin_logs:view_user:{target_user_id}",
        i18n=i18n,
        current_lang=current_lang,
        title_kwargs={"user_display": user_display_name},
        session=session,
        pagination_suffix=":s",
        back_to_user_logs="admin_logs:prompt_user",
    )


@router.callback_query(F.data.startswith("ul:"))
@router.callback_query(F.data.startswith("admin_logs:view_user:"))
async def view_user_logs_paginated_handler(
    callback: types.CallbackQuery, settings: Settings, i18n_data: dict, session: AsyncSession
) -> None:
    try:
        parts = callback_data(callback).split(":")
        from_card = parts[0] == "ul"
        offset = 1 if from_card else 2
        target_user_id = int(parts[offset])
        page_idx = int(parts[offset + 1])
        origin = parts[offset + 2] if len(parts) > offset + 2 else ""
    except (IndexError, ValueError):
        await callback.answer("Invalid log request format.", show_alert=True)
        return

    i18n: JsonI18n | None = i18n_data.get("i18n_instance")
    current_lang = i18n_data.get("current_language", settings.DEFAULT_LANGUAGE)
    if not i18n or not callback.message:
        await callback.answer("Error processing request.", show_alert=True)
        return

    user_model_for_logs = await user_dal.get_user_by_id(session, target_user_id)
    if not user_model_for_logs:
        await callback_message(callback).edit_text("User not found for logs.")
        await callback.answer()
        return

    user_display_name = _format_user_with_email(
        first_name=user_model_for_logs.first_name,
        username=user_model_for_logs.username,
        email=user_model_for_logs.email,
        fallback=f"ID {user_model_for_logs.minishop_id}",
    )

    logs_models = await message_log_dal.get_user_message_logs(
        session, target_user_id, settings.LOGS_PAGE_SIZE, page_idx * settings.LOGS_PAGE_SIZE
    )
    total_user_logs_count = await message_log_dal.count_user_message_logs(session, target_user_id)

    await _display_formatted_logs(
        target_message=cast(types.Message, callback.message),
        logs=logs_models,
        total_logs=total_user_logs_count,
        current_page_idx=page_idx,
        settings=settings,
        title_key="admin_user_logs_title",
        base_pagination_callback_data=(
            f"ul:{target_user_id}" if from_card else f"admin_logs:view_user:{target_user_id}"
        ),
        i18n=i18n,
        current_lang=current_lang,
        title_kwargs={"user_display": user_display_name},
        session=session,
        pagination_suffix=f":{origin}" if origin else "",
        back_to_user_logs=(
            f"ur:{target_user_id}:{origin}"
            if from_card
            else ("admin_logs:prompt_user" if origin == "s" else None)
        ),
    )
    await callback.answer()


@router.callback_query(
    F.data == "admin_action:view_logs_menu", AdminStates.waiting_for_user_id_for_logs
)
async def cancel_log_user_input_state_to_menu(
    callback: types.CallbackQuery,
    state: FSMContext,
    settings: Settings,
    i18n_data: dict,
    session: AsyncSession,
) -> None:
    await state.clear()

    await display_logs_menu(callback, i18n_data, settings, session)


@router.callback_query(F.data == "admin_logs:export_csv")
async def export_logs_csv_handler(
    callback: types.CallbackQuery, settings: Settings, i18n_data: dict, session: AsyncSession
) -> None:
    i18n: JsonI18n | None = i18n_data.get("i18n_instance")
    current_lang = i18n_data.get("current_language", settings.DEFAULT_LANGUAGE)
    if not i18n or not callback.message:
        await callback.answer("Error processing CSV export.", show_alert=True)
        return
    _ = lambda key, **kwargs: i18n.gettext(current_lang, key, **kwargs)

    await callback.answer(_("admin_logs_csv_export_started"))

    try:
        # Get all logs (limit to 10000 for performance)
        logs_models = await message_log_dal.get_all_message_logs(session, limit=10000, offset=0)

        if not logs_models:
            await callback_message(callback).answer(_("admin_logs_csv_no_data"))
            return
        rewards = await journal_rewards(session, logs_models)

        # Create CSV content
        csv_buffer = io.StringIO()
        csv_writer = SpreadsheetWriter(
            csv_buffer, delimiter=",", quotechar='"', quoting=csv.QUOTE_MINIMAL
        )

        # Write header
        headers = [
            _("admin_csv_header_log_id"),
            _("admin_csv_header_timestamp"),
            _("admin_csv_header_user_id"),
            _("admin_csv_header_telegram_username"),
            _("admin_csv_header_telegram_first_name"),
            _("admin_csv_header_email"),
            _("admin_csv_header_event_type"),
            _("admin_csv_header_content"),
            _("admin_csv_header_is_admin_event"),
            _("admin_csv_header_target_user_id"),
            _("admin_csv_header_raw_update_preview"),
        ]
        csv_writer.writerow(headers)

        # Write data rows
        for log in logs_models:
            # Format timestamp
            timestamp_str = log.timestamp.strftime("%Y-%m-%d %H:%M:%S UTC") if log.timestamp else ""

            # Clean content and raw_update_preview (remove newlines and quotes for CSV).
            # Reward lines are worded in the exporting admin's language, as in the bot view,
            # with plain spaces so a search for "5 GB" typed with an ordinary space finds them.
            content_clean = (
                journal_content_text(log, rewards, _)
                .replace(NBSP, " ")
                .replace("\n", " ")
                .replace("\r", " ")
                .strip()
            )
            raw_update_clean = (
                (log.raw_update_preview or "").replace("\n", " ").replace("\r", " ").strip()
            )

            row = [
                log.log_id or "",
                timestamp_str,
                log.user_id or "",
                log.telegram_username or "",
                log.telegram_first_name or "",
                _user_email(getattr(log, "author_user", None)),
                log.event_type or "",
                content_clean,
                "Yes" if log.is_admin_event else "No",
                log.target_user_id or "",
                raw_update_clean,
            ]
            csv_writer.writerow(row)

        # Create file
        csv_content = csv_buffer.getvalue()
        csv_buffer.close()

        # Generate filename with current timestamp
        now = datetime.now(UTC)
        filename = f"message_logs_{now.strftime('%Y%m%d_%H%M%S')}.csv"

        # Send as document
        csv_file = types.BufferedInputFile(
            csv_content.encode("utf-8-sig"),  # BOM for Excel compatibility
            filename=filename,
        )

        await callback_message(callback).answer_document(
            csv_file,
            caption=_(
                "admin_logs_csv_export_success",
                count=len(logs_models),
                date=now.strftime("%Y-%m-%d %H:%M:%S"),
            ),
        )

    except Exception as e:
        logger.exception("Error exporting logs to CSV: %s", e)
        await callback_message(callback).answer(_("admin_logs_csv_export_failed", error=str(e)))
