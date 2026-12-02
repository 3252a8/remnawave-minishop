from __future__ import annotations

import logging
from collections.abc import Callable
from typing import TYPE_CHECKING, Any

from aiogram import Bot
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, WebAppInfo
from aiogram.utils.text_decorations import html_decoration as hd

from bot.services.email_templates import (
    render_support_admin_reply_user,
    render_support_new_ticket_admin,
    render_support_ticket_closed_user,
    render_support_user_reply_admin,
)
from bot.services.email_templates_common import EmailContent
from bot.services.message_composition import telegram_markup_for_buttons
from bot.services.message_image_service import StoredMessageImage, load_message_image
from bot.services.message_image_telegram import prepare_telegram_photo
from bot.services.notification_channels import (
    NotificationOccurrence,
    fanout_push_occurrence,
    occurrence_id_for,
    plaintext_for_push,
)
from bot.services.notification_user_context import NotificationUserContextMixin
from bot.services.support_message_body import (
    BODY_FORMAT_TEXT,
    support_body_plain_text,
    support_body_telegram_html,
)
from bot.services.support_message_buttons import decode_support_buttons
from bot.services.user_notification_policy import (
    UserNotificationCategory,
    email_recipient,
    resolve_user_notification_delivery_plan,
    telegram_recipient,
)
from bot.utils import MessageContent, send_message_via_queue
from bot.utils.message_queue import get_queue_manager
from bot.utils.mini_app_url import subscription_main_mini_app_deep_link
from db.activity_models import support_message_image_ids
from db.dal import app_settings_dal, user_dal
from db.models import SupportTicket, SupportTicketMessage, User

logger = logging.getLogger(__name__)

if TYPE_CHECKING:
    from bot.middlewares.i18n import JsonI18n
    from bot.services.email_auth_service import EmailAuthService
    from config.settings import Settings

SUPPORT_ADMIN_EMAIL_NOTIFICATIONS_KEY = "SUPPORT_ADMIN_EMAIL_NOTIFICATIONS_ENABLED"
SUPPORT_ADMIN_TELEGRAM_NOTIFICATIONS_KEY = "SUPPORT_ADMIN_TELEGRAM_NOTIFICATIONS_ENABLED"


class NotificationSupportMixin(NotificationUserContextMixin):
    if TYPE_CHECKING:
        settings: Settings
        i18n: JsonI18n | None
        session_factory: Any
        email_auth_service: EmailAuthService | None
        bot_username: str
        bot: Bot | None

        async def _admin_telegram_ids(self) -> list[int]: ...

        async def _send_to_admins(
            self,
            message: str,
            reply_markup: InlineKeyboardMarkup | None = None,
        ) -> None: ...

        async def _send_to_log_channel(
            self,
            message: str,
            thread_id: int | None = None,
            reply_markup: InlineKeyboardMarkup | None = None,
        ) -> None: ...

    def _support_webapp_url(self, path: str) -> str | None:
        base_url = str(getattr(self.settings, "SUBSCRIPTION_MINI_APP_URL", "") or "").strip()
        if not base_url:
            return None
        normalized_path = f"/{str(path or '').lstrip('/')}"
        return f"{base_url.rstrip('/')}{normalized_path}"

    def _support_ticket_url(self, ticket_id: int, *, admin: bool = True) -> str:
        path = f"/admin/support/{ticket_id}" if admin else f"/support/{ticket_id}"
        webapp_url = self._support_webapp_url(path)
        if webapp_url:
            return webapp_url
        bot_username = self.bot_username.strip().lstrip("@")
        if bot_username:
            return f"https://t.me/{bot_username}?startapp=ticket_{ticket_id}"
        return "https://t.me/"

    def _support_mini_app_button(
        self,
        *,
        text: str,
        path: str,
        start_param: str,
        fallback_url: str,
        web_app_button: bool = True,
    ) -> InlineKeyboardButton:
        webapp_url = self._support_webapp_url(path)
        if webapp_url and web_app_button:
            return InlineKeyboardButton(text=text, web_app=WebAppInfo(url=webapp_url))
        if webapp_url:
            mini_app_link = subscription_main_mini_app_deep_link(
                self.settings,
                self.bot_username,
                start_param,
            )
            if mini_app_link:
                return InlineKeyboardButton(text=text, url=mini_app_link)
        return InlineKeyboardButton(text=text, url=webapp_url or fallback_url)

    def _support_text(
        self,
        language: str | None,
        key: str,
        fallback: str,
        **kwargs: object,
    ) -> str:
        if self.i18n:
            translated = self.i18n.gettext(
                language or self.settings.DEFAULT_LANGUAGE,
                key,
                **kwargs,
            )
            if translated and translated != key:
                return translated
        return fallback.format(**kwargs)

    @staticmethod
    def _support_preview(body: str, body_format: str = BODY_FORMAT_TEXT, limit: int = 700) -> str:
        """Markup-free excerpt for e-mail bodies, which escape what they get."""

        return support_body_plain_text(body, body_format, limit=limit)

    @staticmethod
    def _support_preview_html(
        body: str, body_format: str = BODY_FORMAT_TEXT, limit: int = 700
    ) -> str:
        """Excerpt ready to embed in a ``parse_mode=HTML`` message.

        Already escaped (plain text) or already sanitized and closed on a tag
        boundary (markup), so callers must not quote it a second time.
        """

        return support_body_telegram_html(body, body_format, limit=limit)

    @staticmethod
    def _support_user_display(user: User) -> str:
        name = " ".join(
            part for part in [user.first_name, getattr(user, "last_name", None)] if part
        )
        if user.username:
            display = f"{name or user.username} (@{user.username})"
        else:
            display = name or f"ID {getattr(user, 'minishop_id', None) or '—'}"
        email = str(getattr(user, "email", None) or "").strip()
        if email:
            return f"{display} · {email}" if display and display != email else email
        return display

    @staticmethod
    def _support_snapshot_rows(snapshot: dict[str, object] | None) -> list[tuple[str, str]]:
        if not snapshot:
            return []
        rows = []
        for key, label in (
            ("tariff", "email_support_row_tariff"),
            ("end_date", "email_support_row_end_date"),
            ("remaining", "email_support_row_remaining"),
            ("panel_status", "email_support_row_panel_status"),
        ):
            value = snapshot.get(key)
            if value:
                rows.append((label, str(value)))
        return rows

    @staticmethod
    def _coerce_bool_setting(value: Any, default: bool) -> bool:
        if value is None:
            return default
        if isinstance(value, bool):
            return value
        if isinstance(value, (int, float)):
            return bool(value)
        if isinstance(value, str):
            normalized = value.strip().lower()
            if normalized in {"1", "true", "yes", "on"}:
                return True
            if normalized in {"0", "false", "no", "off"}:
                return False
        return bool(value)

    async def support_admin_email_notifications_enabled(self) -> bool:
        enabled = bool(
            getattr(self.settings, SUPPORT_ADMIN_EMAIL_NOTIFICATIONS_KEY, False)
            or (not self.settings.TELEGRAM_ENABLED and self.settings.smtp_delivery_configured)
        )
        if not self.session_factory:
            return enabled
        try:
            async with self.session_factory() as session:
                found, raw_value = await app_settings_dal.get_override_value(
                    session,
                    SUPPORT_ADMIN_EMAIL_NOTIFICATIONS_KEY,
                )
        except Exception:
            logger.exception("Failed to read support admin email notification override.")
            return enabled
        if not found:
            return enabled
        return self._coerce_bool_setting(raw_value, enabled)

    async def support_admin_telegram_notifications_enabled(self) -> bool:
        if not self.settings.TELEGRAM_ENABLED or self.bot is None:
            return False
        enabled = bool(getattr(self.settings, SUPPORT_ADMIN_TELEGRAM_NOTIFICATIONS_KEY, True))
        if not self.session_factory:
            return enabled
        try:
            async with self.session_factory() as session:
                found, raw_value = await app_settings_dal.get_override_value(
                    session,
                    SUPPORT_ADMIN_TELEGRAM_NOTIFICATIONS_KEY,
                )
        except Exception:
            logger.exception("Failed to read support admin Telegram notification override.")
            return enabled
        if not found:
            return enabled
        return self._coerce_bool_setting(raw_value, enabled)

    def _support_keyboard(
        self,
        ticket: SupportTicket,
        user: User,
        *,
        admin: bool = True,
        web_app_buttons: bool = True,
    ) -> InlineKeyboardMarkup:
        ticket_path = (
            f"/admin/support/{ticket.ticket_id}" if admin else f"/support/{ticket.ticket_id}"
        )
        rows = [
            [
                self._support_mini_app_button(
                    text=self._support_text(
                        self.settings.DEFAULT_LANGUAGE,
                        "wa_support_open_ticket",
                        "Open ticket",
                    ),
                    path=ticket_path,
                    start_param=(
                        f"admin_ticket_{ticket.ticket_id}"
                        if admin
                        else f"ticket_{ticket.ticket_id}"
                    ),
                    fallback_url=self._support_ticket_url(ticket.ticket_id, admin=admin),
                    web_app_button=web_app_buttons,
                )
            ]
        ]
        if admin and web_app_buttons:
            profile_row = []
            if getattr(user, "telegram_id", None) and int(user.telegram_id) > 0:
                profile_row.append(
                    InlineKeyboardButton(
                        text=self._support_text(
                            self.settings.DEFAULT_LANGUAGE,
                            "support_profile_button",
                            "Profile",
                        ),
                        url=f"tg://user?id={user.telegram_id}",
                    )
                )
            user_card_id = getattr(user, "minishop_id", None) or user.user_id
            user_card_path = f"/admin/users/{user_card_id}"
            if self._support_webapp_url(user_card_path):
                profile_row.append(
                    self._support_mini_app_button(
                        text=self._support_text(
                            self.settings.DEFAULT_LANGUAGE,
                            "support_user_card_button",
                            "User card",
                        ),
                        path=user_card_path,
                        start_param=f"admin_user_{user_card_id}",
                        fallback_url=self._support_ticket_url(ticket.ticket_id, admin=True),
                        web_app_button=web_app_buttons,
                    )
                )
            if profile_row:
                rows.append(profile_row)
        elif admin:
            translate = lambda key, **kwargs: self._support_text(
                self.settings.DEFAULT_LANGUAGE, key, key, **kwargs
            )
            navigation = self._build_profile_keyboard(
                translate,
                getattr(user, "telegram_id", None),
                user_id=user.user_id,
                minishop_id=getattr(user, "minishop_id", None),
            )
            if navigation is not None:
                rows.extend(navigation.inline_keyboard)
        return InlineKeyboardMarkup(inline_keyboard=rows)

    def _support_log_thread_id(self) -> int | None:
        return getattr(self.settings, "LOG_SUPPORT_THREAD_ID", None)

    def _support_thread_is_configured(self) -> bool:
        return bool(getattr(self.settings, "LOG_CHAT_ID", None) and self._support_log_thread_id())

    async def _send_admin_support_telegram(
        self,
        message: str,
        *,
        admin_markup: InlineKeyboardMarkup,
        log_markup: InlineKeyboardMarkup,
        images: tuple[StoredMessageImage, ...] = (),
    ) -> None:
        if not await self.support_admin_telegram_notifications_enabled():
            return
        thread_id = self._support_log_thread_id()
        if not self._support_thread_is_configured():
            if images:
                for admin_id in await self._admin_telegram_ids():
                    for image in images:
                        await self._send_support_photo(int(admin_id), image)
            await self._send_to_admins(message, reply_markup=admin_markup)
        if self.settings.LOG_CHAT_ID:
            for image in images:
                await self._send_support_photo(
                    int(self.settings.LOG_CHAT_ID), image, thread_id=thread_id
                )
        await self._send_to_log_channel(
            message,
            thread_id=thread_id,
            reply_markup=log_markup,
        )

    async def _send_support_photo(
        self,
        chat_id: int,
        image: StoredMessageImage,
        *,
        thread_id: int | None = None,
    ) -> None:
        if self.bot is None:
            return
        queue_manager = get_queue_manager()
        try:
            photo = await prepare_telegram_photo(image)
            if queue_manager is not None:
                await queue_manager.send_photo(
                    chat_id=chat_id,
                    photo=photo,
                    message_thread_id=thread_id,
                )
            else:
                await self.bot.send_photo(
                    chat_id=chat_id,
                    photo=photo,
                    message_thread_id=thread_id,
                )
        except Exception:
            logger.exception("Failed to send support image to chat %s.", chat_id)

    async def _stored_support_images(self, image_ids: list[str]) -> tuple[StoredMessageImage, ...]:
        if not image_ids or not self.session_factory:
            return ()
        async with self.session_factory() as session:
            images = [await load_message_image(session, image_id) for image_id in image_ids]
        return tuple(image for image in images if image is not None)

    def _support_user_keyboard(
        self,
        ticket: SupportTicket,
        user: User,
        *,
        message: SupportTicketMessage | None = None,
    ) -> InlineKeyboardMarkup:
        button_text = self._support_text(
            getattr(user, "language_code", None),
            "wa_support_open_ticket",
            "Open ticket",
        )
        webapp_url = self._support_webapp_url(f"/support/{ticket.ticket_id}")
        if webapp_url:
            button = InlineKeyboardButton(text=button_text, web_app=WebAppInfo(url=webapp_url))
        else:
            button = InlineKeyboardButton(
                text=button_text,
                url=self._support_ticket_url(ticket.ticket_id, admin=False),
            )
        # Buttons the admin attached come first: they are the reason the reply
        # was sent, while "open ticket" is always available.
        attached = telegram_markup_for_buttons(
            decode_support_buttons(getattr(message, "buttons", None))
        )
        rows = [*(attached.inline_keyboard if attached else []), [button]]
        return InlineKeyboardMarkup(inline_keyboard=rows)

    async def _admin_email_users(self) -> list[User]:
        if not self.session_factory:
            return []
        async with self.session_factory() as session:
            from bot.services.account_roles import active_admin_user_ids

            users = []
            for admin_id in await active_admin_user_ids(session):
                user = await user_dal.get_user_by_id(session, int(admin_id))
                if user and user.email:
                    users.append(user)
            return users

    async def _send_admin_support_email(
        self, renderer: Callable[..., EmailContent], **kwargs: object
    ) -> None:
        if not await self.support_admin_email_notifications_enabled():
            return
        if not self.email_auth_service:
            return
        for admin in await self._admin_email_users():
            try:
                content = renderer(
                    self.settings,
                    self.i18n,
                    getattr(admin, "language_code", None) or self.settings.DEFAULT_LANGUAGE,
                    **kwargs,
                )
                await self.email_auth_service.send_rendered_email(
                    email=admin.email,
                    content=content,
                )
            except Exception:
                logger.exception("Failed to send support email to admin %s.", admin.user_id)

    async def notify_new_support_ticket(
        self,
        ticket: SupportTicket,
        user: User,
        first_message: str,
        snapshot: dict[str, object],
        *,
        body_format: str = BODY_FORMAT_TEXT,
        image_id: str | None = None,
        additional_image_ids: list[str] | None = None,
    ) -> None:
        if not getattr(self.settings, "LOG_SUPPORT", True):
            return
        priority_emoji = {"low": "🟢", "normal": "🟡", "high": "🟠", "urgent": "🔴"}.get(
            ticket.priority,
            "🟡",
        )
        preview = self._support_preview(first_message, body_format)
        preview_html = self._support_preview_html(first_message, body_format)
        user_display = self._support_user_display(user)
        message = self._support_text(
            self.settings.DEFAULT_LANGUAGE,
            "support_admin_new_ticket_message",
            (
                "🆘 <b>New ticket #{ticket_id}</b>\n"
                "{priority_emoji} <b>{priority}</b> · {category}\n"
                "<b>Subject:</b> {subject}\n\n"
                "<b>User</b>\n{user}\nID: <code>{user_id}</code>\n\n"
                "<b>Subscription</b>\n{tariff}, until {end_date}, remaining {remaining}\n"
                "status: {status}\n\n<b>Message</b>\n{message}"
            ),
            ticket_id=ticket.ticket_id,
            subject=hd.quote(ticket.subject),
            priority_emoji=priority_emoji,
            priority=hd.quote(ticket.priority),
            category=hd.quote(ticket.category),
            user=self._format_user_display(
                str(getattr(user, "minishop_id", None) or "—"),
                username=getattr(user, "username", None),
                email=getattr(user, "email", None),
                telegram_id=getattr(user, "telegram_id", None),
            ),
            user_id=hd.quote(str(getattr(user, "minishop_id", None) or "—")),
            tariff=hd.quote(str(snapshot.get("tariff") or "—")),
            end_date=hd.quote(str(snapshot.get("end_date") or "—")),
            remaining=hd.quote(str(snapshot.get("remaining") or "—")),
            status=hd.quote(str(snapshot.get("panel_status") or "—")),
            message=preview_html,
        )
        admin_keyboard = self._support_keyboard(ticket, user, admin=True)
        log_keyboard = self._support_keyboard(ticket, user, admin=True, web_app_buttons=False)
        images = await self._stored_support_images(
            ([image_id] if image_id else []) + (additional_image_ids or [])
        )
        await self._send_admin_support_telegram(
            message,
            admin_markup=admin_keyboard,
            log_markup=log_keyboard,
            images=images,
        )
        email_images = [
            await image.email_inline(f"message-image-{index}") for index, image in enumerate(images)
        ]
        await self._send_admin_support_email(
            render_support_new_ticket_admin,
            ticket_id=ticket.ticket_id,
            user_display=user_display,
            subject=ticket.subject,
            body_preview=preview,
            body_preview_html=preview_html,
            snapshot_rows=self._support_snapshot_rows(snapshot),
            ticket_url=self._support_ticket_url(ticket.ticket_id, admin=True),
            images=email_images,
        )

    async def notify_support_user_reply(
        self,
        ticket: SupportTicket,
        message: SupportTicketMessage,
        user: User,
        snapshot: dict[str, object],
        *,
        unread_count: int | None = None,
        send_telegram: bool = True,
        send_email: bool = True,
    ) -> None:
        if not getattr(self.settings, "LOG_SUPPORT", True):
            return
        body_format = str(getattr(message, "body_format", BODY_FORMAT_TEXT) or BODY_FORMAT_TEXT)
        preview = self._support_preview(message.body, body_format)
        preview_html = self._support_preview_html(message.body, body_format)
        images = await self._stored_support_images(support_message_image_ids(message))
        user_display = self._support_user_display(user)
        unread_line = (
            "\n"
            + self._support_text(
                self.settings.DEFAULT_LANGUAGE,
                "support_admin_unread_count",
                "<b>Unread:</b> {count}",
                count=int(unread_count),
            )
            if unread_count is not None and int(unread_count or 0) > 1
            else ""
        )
        text = self._support_text(
            self.settings.DEFAULT_LANGUAGE,
            "support_admin_user_reply_message",
            "💬 <b>User reply in ticket #{ticket_id}</b>\n"
            "<b>Subject:</b> {subject}\n{user}{unread}\n\n{message}",
            ticket_id=ticket.ticket_id,
            subject=hd.quote(ticket.subject),
            user=self._format_user_display(
                str(getattr(user, "minishop_id", None) or "—"),
                username=getattr(user, "username", None),
                email=getattr(user, "email", None),
                telegram_id=getattr(user, "telegram_id", None),
            ),
            unread=unread_line,
            message=preview_html,
        )
        if send_telegram and getattr(self.settings, "LOG_SUPPORT", True):
            admin_keyboard = self._support_keyboard(ticket, user, admin=True)
            log_keyboard = self._support_keyboard(ticket, user, admin=True, web_app_buttons=False)
            await self._send_admin_support_telegram(
                text,
                admin_markup=admin_keyboard,
                log_markup=log_keyboard,
                images=images,
            )
        if send_email:
            email_images = [
                await image.email_inline(f"message-image-{index}")
                for index, image in enumerate(images)
            ]
            await self._send_admin_support_email(
                render_support_user_reply_admin,
                ticket_id=ticket.ticket_id,
                user_display=user_display,
                subject=ticket.subject,
                body_preview=preview,
                body_preview_html=preview_html,
                snapshot_rows=self._support_snapshot_rows(snapshot),
                ticket_url=self._support_ticket_url(ticket.ticket_id, admin=True),
                images=email_images,
            )

    async def notify_support_admin_reply(
        self, ticket: SupportTicket, message: SupportTicketMessage, user: User
    ) -> None:
        body_format = str(getattr(message, "body_format", BODY_FORMAT_TEXT) or BODY_FORMAT_TEXT)
        preview = self._support_preview(message.body, body_format, limit=500)
        url = self._support_ticket_url(ticket.ticket_id, admin=False)
        text = self._support_text(
            getattr(user, "language_code", None),
            "support_user_admin_reply_message",
            "💬 <b>New reply in ticket #{ticket_id}</b>\n\n{message}",
            ticket_id=ticket.ticket_id,
            message=self._support_preview_html(message.body, body_format, limit=500),
        )
        keyboard = self._support_user_keyboard(ticket, user, message=message)
        images = await self._stored_support_images(support_message_image_ids(message))
        chat_id = telegram_recipient(user, user.user_id)
        recipient_email = email_recipient(self.settings, user)
        plan = await resolve_user_notification_delivery_plan(
            self.settings,
            UserNotificationCategory.SUPPORT,
            user,
            telegram_available=chat_id is not None and self.bot is not None,
            email_available=bool(self.email_auth_service and recipient_email),
        )
        if plan.telegram and chat_id is not None and self.bot is not None:
            try:
                queue_manager = get_queue_manager()
                for image in images:
                    await self._send_support_photo(chat_id, image)
                if queue_manager:
                    await send_message_via_queue(
                        queue_manager,
                        chat_id,
                        MessageContent(content_type="text", text=text),
                        parse_mode="HTML",
                        disable_web_page_preview=True,
                        reply_markup=keyboard,
                    )
                else:
                    await self.bot.send_message(
                        chat_id=chat_id,
                        text=text,
                        parse_mode="HTML",
                        disable_web_page_preview=True,
                        reply_markup=keyboard,
                    )
            except Exception:
                logger.exception("Failed to send support admin reply to Telegram user %s.", chat_id)
        if plan.email and self.email_auth_service and recipient_email:
            try:
                email_images = [
                    await image.email_inline(f"message-image-{index}")
                    for index, image in enumerate(images)
                ]
                content = render_support_admin_reply_user(
                    self.settings,
                    self.i18n,
                    getattr(user, "language_code", None),
                    ticket_id=ticket.ticket_id,
                    subject=ticket.subject,
                    body_preview=preview,
                    body_preview_html=self._support_preview_html(
                        message.body, body_format, limit=500
                    ),
                    ticket_url=url,
                    images=email_images,
                )
                await self.email_auth_service.send_rendered_email(
                    email=recipient_email, content=content
                )
            except Exception:
                logger.exception("Failed to send support admin reply email to %s.", recipient_email)
        if plan.push:
            try:
                await self._fanout_support_reply_push(
                    ticket=ticket,
                    message=message,
                    user=user,
                    preview=preview,
                    url=url,
                    allowed_namespaces=plan.push_namespaces,
                )
            except Exception:
                logger.exception(
                    "Failed to fan out support admin reply push for ticket %s.", ticket.ticket_id
                )

    async def notify_support_ticket_closed(
        self, ticket: SupportTicket, user: User, closing_admin: User | None
    ) -> None:
        url = self._support_ticket_url(ticket.ticket_id, admin=False)
        text = self._support_text(
            getattr(user, "language_code", None),
            "support_user_ticket_closed_message",
            "✅ <b>Ticket #{ticket_id} closed</b>\n\n{subject}",
            ticket_id=ticket.ticket_id,
            subject=hd.quote(ticket.subject),
        )
        keyboard = self._support_user_keyboard(ticket, user)
        chat_id = telegram_recipient(user, user.user_id)
        recipient_email = email_recipient(self.settings, user)
        plan = await resolve_user_notification_delivery_plan(
            self.settings,
            UserNotificationCategory.SUPPORT,
            user,
            telegram_available=chat_id is not None and self.bot is not None,
            email_available=bool(self.email_auth_service and recipient_email),
        )
        if plan.telegram and chat_id is not None and self.bot is not None:
            try:
                queue_manager = get_queue_manager()
                if queue_manager:
                    await send_message_via_queue(
                        queue_manager,
                        chat_id,
                        MessageContent(content_type="text", text=text),
                        parse_mode="HTML",
                        disable_web_page_preview=True,
                        reply_markup=keyboard,
                    )
                else:
                    await self.bot.send_message(
                        chat_id=chat_id,
                        text=text,
                        parse_mode="HTML",
                        disable_web_page_preview=True,
                        reply_markup=keyboard,
                    )
            except Exception:
                logger.exception(
                    "Failed to send support ticket closed notice to Telegram user %s.", chat_id
                )
        if plan.email and self.email_auth_service and recipient_email:
            try:
                content = render_support_ticket_closed_user(
                    self.settings,
                    self.i18n,
                    getattr(user, "language_code", None),
                    ticket_id=ticket.ticket_id,
                    subject=ticket.subject,
                    ticket_url=url,
                )
                await self.email_auth_service.send_rendered_email(
                    email=recipient_email, content=content
                )
            except Exception:
                logger.exception(
                    "Failed to send support ticket closed email to %s.", recipient_email
                )
        if plan.push:
            try:
                await self._fanout_support_reply_push(
                    ticket=ticket,
                    message=None,
                    user=user,
                    preview=plaintext_for_push(text),
                    url=url,
                    closed=True,
                    allowed_namespaces=plan.push_namespaces,
                )
            except Exception:
                logger.exception(
                    "Failed to fan out support ticket closed push for ticket %s.", ticket.ticket_id
                )

    async def _fanout_support_reply_push(
        self,
        *,
        ticket: SupportTicket,
        message: SupportTicketMessage | None,
        user: User,
        preview: str,
        url: str,
        closed: bool = False,
        allowed_namespaces: tuple[str, ...] | None = None,
    ) -> None:
        """Deliver a user-facing support notice to the selected push namespace(s)."""

        language = getattr(user, "language_code", None)
        if closed:
            closed_at = getattr(ticket, "closed_at", None)
            closed_at_part: str | None = None
            if closed_at is not None:
                try:
                    closed_at_part = (
                        closed_at.isoformat()
                        if hasattr(closed_at, "isoformat")
                        else (str(closed_at).strip() or None)
                    )
                except Exception:
                    closed_at_part = None
            occurrence_id = occurrence_id_for(
                "support-ticket-closed",
                ticket.ticket_id,
                getattr(ticket, "change_cursor", None),
                getattr(ticket, "revision", None),
                closed_at_part,
            )
            title = self._support_text(
                language,
                "email_support_ticket_closed_user_subject",
                "Ticket #{ticket_id} was closed",
                ticket_id=ticket.ticket_id,
            )
        else:
            occurrence_id = occurrence_id_for(
                "support-admin-reply",
                getattr(message, "message_id", None) or ticket.ticket_id,
            )
            title = self._support_text(
                language,
                "email_support_admin_reply_user_subject",
                "New reply for ticket #{ticket_id}",
                ticket_id=ticket.ticket_id,
            )
        occurrence = NotificationOccurrence(
            occurrence_id=occurrence_id,
            category=UserNotificationCategory.SUPPORT,
            user_id=int(getattr(user, "user_id", 0) or 0),
            push_title=title,
            push_body=plaintext_for_push(preview),
            push_url=url or None,
        )
        await fanout_push_occurrence(
            settings=self.settings,
            user=user,
            occurrence=occurrence,
            allowed_namespaces=allowed_namespaces,
            enforce_category_selection=allowed_namespaces is None,
        )
