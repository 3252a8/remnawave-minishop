from __future__ import annotations

import asyncio
import logging
from collections.abc import Coroutine, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from aiogram import Bot
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import sessionmaker

from bot.infra import events
from bot.infra.event_payloads import (
    SupportMessageCreatedPayload,
    SupportTicketCreatedPayload,
    SupportTicketUpdatedPayload,
)
from bot.middlewares.i18n import JsonI18n
from bot.services import support_connector_service
from bot.services.email_auth_service import EmailAuthService
from bot.services.message_composition import MessageButtonInput
from bot.services.message_image_service import (
    PreparedMessageImage,
    ensure_prepared_image_stored,
    persist_message_image,
    register_message_images,
)
from bot.services.notification_service import NotificationService
from bot.services.support_connector_contracts import SupportConnectorReply, SupportTicketContext
from bot.services.support_message_body import (
    BODY_FORMAT_TEXT,
    normalize_body_format,
    sanitize_support_body,
)
from bot.services.support_payment_body import SupportPaymentUnavailable, attach_payment_summary
from config.documents import Document
from config.settings import Settings
from config.settings_models import SupportSettings
from db.dal import message_log_dal, subscription_dal, support_dal, user_dal
from db.dal.support_payment_dal import lock_support_payment
from db.models import Subscription, SupportTicket, SupportTicketMessage, User

logger = logging.getLogger(__name__)
_SUPPORT_NOTIFICATION_TASKS: set[asyncio.Task[None]] = set()


@dataclass(frozen=True)
class AdminNotificationDecision:
    send_telegram: bool
    send_email: bool


def _as_utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def _notification_due(
    last_sent_at: datetime | None,
    *,
    now: datetime,
    cooldown_seconds: int,
) -> bool:
    last_sent_at = _as_utc(last_sent_at)
    if last_sent_at is None:
        return True
    cooldown = max(0, int(cooldown_seconds or 0))
    if cooldown <= 0:
        return True
    return (now - last_sent_at).total_seconds() >= cooldown


def _support_admin_notification_decision(
    ticket: SupportTicket,
    support_settings: SupportSettings,
    *,
    now: datetime | None = None,
    admin_email_notifications_enabled: bool | None = None,
) -> AdminNotificationDecision:
    now = _as_utc(now) or datetime.now(UTC)
    unread_count = max(0, int(getattr(ticket, "unread_admin_count", 0) or 0))
    if unread_count <= 0:
        return AdminNotificationDecision(send_telegram=False, send_email=False)

    first_unread = unread_count <= 1
    send_telegram = first_unread or _notification_due(
        getattr(ticket, "admin_last_notified_at", None),
        now=now,
        cooldown_seconds=support_settings.admin_notification_cooldown_seconds,
    )
    if admin_email_notifications_enabled is None:
        admin_email_notifications_enabled = bool(support_settings.admin_email_notifications_enabled)
    send_email = bool(admin_email_notifications_enabled) and (
        first_unread
        or _notification_due(
            getattr(ticket, "admin_last_emailed_at", None),
            now=now,
            cooldown_seconds=support_settings.admin_email_cooldown_seconds,
        )
    )
    return AdminNotificationDecision(send_telegram=send_telegram, send_email=send_email)


def _format_support_remaining(
    seconds: int,
    lang: str,
    i18n: JsonI18n | None,
) -> str:
    def render(key: str, fallback: str, **kwargs: int) -> str:
        if i18n:
            translated = i18n.gettext(lang, key, **kwargs)
            if translated and translated != key:
                return translated
        return fallback.format(**kwargs)

    if seconds <= 0:
        return render("support_remaining_inactive", "Subscription inactive")
    days, rem = divmod(seconds, 86400)
    hours, rem = divmod(rem, 3600)
    minutes = rem // 60
    if days > 0:
        return render("support_remaining_days", "{days} d. {hours} h.", days=days, hours=hours)
    if hours > 0:
        return render(
            "support_remaining_hours",
            "{hours} h. {minutes} min.",
            hours=hours,
            minutes=minutes,
        )
    return render("support_remaining_minutes", "{minutes} min.", minutes=max(1, minutes))


class TicketForbidden(PermissionError):
    pass


class TicketRateLimited(RuntimeError):
    pass


class TicketNotFound(LookupError):
    pass


@dataclass(frozen=True, slots=True)
class AdminTicketRecipientPayload:
    user_id: int
    body: str
    body_format: str = BODY_FORMAT_TEXT
    buttons: str | None = None


@dataclass(frozen=True, slots=True)
class AdminCreatedTicket:
    ticket: SupportTicket
    message: SupportTicketMessage
    user: User


_USER_LOOKUP_CHUNK = 5000


async def _persist_support_images(
    session: AsyncSession,
    first: PreparedMessageImage | None,
    images: Sequence[PreparedMessageImage],
) -> tuple[str | None, list[str]]:
    ids = []
    for image in ([first] if first is not None else []) + list(images):
        stored = await persist_message_image(session, image)
        if stored is not None:
            ids.append(str(stored.image_id))
    return (ids[0], ids[1:]) if ids else (None, [])


class SupportService:
    async def get_ticket_context(
        self, ticket_id: int, *, expected_user_id: int, after_message_id: int | None = None
    ) -> SupportTicketContext:
        return await support_connector_service.get_ticket_context(
            self, ticket_id, expected_user_id=expected_user_id, after_message_id=after_message_id
        )

    def encode_reply_buttons(self, buttons: list[MessageButtonInput]) -> str | None:
        return support_connector_service.encode_reply_buttons(self, buttons)

    async def reply_from_connector(
        self,
        ticket_id: int,
        body: str,
        *,
        expected_user_id: int,
        expected_revision: int,
        idempotency_key: str,
        source: str,
        author_label: str,
        buttons: list[MessageButtonInput] | None = None,
        expected_account_binding: str | None = None,
        replay_only: bool = False,
    ) -> SupportConnectorReply:
        return await support_connector_service.reply_from_connector(
            self,
            ticket_id,
            body,
            expected_user_id=expected_user_id,
            expected_revision=expected_revision,
            idempotency_key=idempotency_key,
            source=source,
            author_label=author_label,
            buttons=buttons,
            expected_account_binding=expected_account_binding,
            replay_only=replay_only,
        )

    @staticmethod
    async def _emit_message_created(ticket: SupportTicket, message: SupportTicketMessage) -> None:
        await events.emit_model(
            SupportMessageCreatedPayload(
                user_id=int(ticket.user_id),
                ticket_id=int(ticket.ticket_id),
                message_id=int(message.message_id),
                author_role=str(message.author_role),
                is_internal_note=bool(message.is_internal_note),
                revision=int(ticket.revision),
                change_cursor=int(ticket.change_cursor),
                source=message.connector_source,
            )
        )

    def __init__(
        self,
        session_factory: sessionmaker,
        settings: Settings,
        bot: Bot | None,
        i18n: JsonI18n | None,
        notification_service: NotificationService | None = None,
        email_auth_service: EmailAuthService | None = None,
    ) -> None:
        self.session_factory = session_factory
        self.settings = settings
        self.bot = bot
        self.i18n = i18n
        self.email_auth_service = email_auth_service or EmailAuthService(settings, i18n)
        self.notification_service = notification_service or NotificationService(
            bot,
            settings,
            i18n,
            session_factory=session_factory,
            email_auth_service=self.email_auth_service,
        )

    @staticmethod
    def _schedule_notification(
        coro: Coroutine[Any, Any, None], error_message: str, *error_args: Any
    ) -> None:
        async def _runner() -> None:
            try:
                await coro
            except Exception:
                logger.exception(error_message, *error_args)

        task = asyncio.create_task(_runner(), name="support-notification")
        _SUPPORT_NOTIFICATION_TASKS.add(task)
        task.add_done_callback(_SUPPORT_NOTIFICATION_TASKS.discard)

    def _prepare_body(
        self,
        body: str,
        body_format: str,
        *,
        allow_empty: bool = False,
    ) -> tuple[str, str]:
        """Body as it will be stored, plus the format it is stored in.

        Trimming happens here rather than at the call sites because a marked-up
        body cannot be sliced at a character offset without splitting a tag.
        """

        if allow_empty and not str(body or "").strip():
            return "", normalize_body_format(body_format)
        return sanitize_support_body(
            body,
            body_format=body_format,
            max_length=self.settings.support_settings.ticket_max_body_length,
        )

    async def _ensure_user_allowed(self, session: AsyncSession, user_id: int) -> User:
        # Serialize support writes for one user before counting their recent
        # messages. Without the row lock, a burst of concurrent requests could
        # all observe the same count and bypass both spam limits.
        user = await user_dal.lock_user_by_id(session, user_id)
        support_settings = self.settings.support_settings
        if not user or user.is_banned or not support_settings.tickets_enabled:
            raise TicketForbidden("ticket_forbidden")
        return user

    async def _enforce_user_message_limits(
        self,
        session: AsyncSession,
        user_id: int,
        *,
        image_count: int,
    ) -> None:
        support_settings = self.settings.support_settings
        message_limit = max(0, int(support_settings.message_rate_limit_per_minute or 0))
        if message_limit:
            recent_messages = await support_dal.count_recent_messages_for_user(
                session,
                user_id,
                60,
            )
            if recent_messages >= message_limit:
                raise TicketRateLimited("support_message_rate_limited")
        image_limit = max(0, int(support_settings.image_rate_limit_per_day or 0))
        if image_count and image_limit:
            recent_images = await support_dal.count_recent_messages_for_user(
                session,
                user_id,
                24 * 60 * 60,
                images_only=True,
            )
            if recent_images + image_count > image_limit:
                raise TicketRateLimited("support_image_rate_limited")

    async def create_ticket(
        self,
        user_id: int,
        subject: str,
        category: str,
        priority: str,
        first_message_body: str,
        body_format: str = BODY_FORMAT_TEXT,
        image: PreparedMessageImage | None = None,
        payment_id: int | None = None,
        *,
        images: Sequence[PreparedMessageImage] = (),
        help_article: Document | None = None,
    ) -> SupportTicket:
        support_settings = self.settings.support_settings
        stored_body, stored_format = self._prepare_body(
            first_message_body, body_format, allow_empty=image is not None or bool(images)
        )
        async with self.session_factory() as session:
            # Payment finalization takes the payment lock before the user lock.
            # Keep that order so creating a ticket cannot deadlock a webhook.
            payment = None
            if payment_id is not None:
                if category != "billing":
                    raise SupportPaymentUnavailable("support_payment_unavailable")
                payment = await lock_support_payment(session, user_id, payment_id)
                if payment is None:
                    raise SupportPaymentUnavailable("support_payment_unavailable")
            user = await self._ensure_user_allowed(session, user_id)
            if payment is not None:
                stored_body, stored_format = attach_payment_summary(
                    stored_body,
                    stored_format,
                    payment,
                    lang=user.language_code or self.settings.DEFAULT_LANGUAGE,
                    i18n=self.i18n,
                    user=user,
                )
            limit = max(0, int(support_settings.ticket_rate_limit_per_hour or 0))
            if limit:
                recent = await support_dal.count_recent_tickets_for_user(session, user_id, 3600)
                if recent >= limit:
                    raise TicketRateLimited("ticket_rate_limited")
            await self._enforce_user_message_limits(
                session, user_id, image_count=int(image is not None) + len(images)
            )
            image_id, additional_image_ids = await _persist_support_images(session, image, images)
            ticket = await support_dal.create_ticket(
                session,
                user_id,
                subject[: support_settings.ticket_max_subject_length],
                category,
                priority,
                stored_body,
                first_message_format=stored_format,
                image_id=image_id,
                additional_image_ids=additional_image_ids,
                help_article=help_article.slug if help_article else None,
            )
            snapshot = await self.build_user_snapshot(user, session=session)
            _created_ticket, initial_messages = await support_dal.get_ticket(
                session, int(ticket.ticket_id)
            )
            await session.commit()

        await events.emit_model(
            SupportTicketCreatedPayload(
                user_id=user_id,
                ticket_id=ticket.ticket_id,
                category=category,
                priority=priority,
            )
        )

        if initial_messages:
            await self._emit_message_created(ticket, initial_messages[0])

        try:
            await self.notification_service.notify_new_support_ticket(
                ticket,
                user,
                stored_body,
                snapshot,
                body_format=stored_format,
                image_id=image_id,
                additional_image_ids=additional_image_ids,
                help_article_title=help_article.title if help_article else None,
            )
        except Exception:
            logger.exception("Failed to notify about support ticket %s", ticket.ticket_id)
        return ticket

    async def reply_as_user(
        self,
        user_id: int,
        ticket_id: int,
        body: str,
        body_format: str = BODY_FORMAT_TEXT,
        image: PreparedMessageImage | None = None,
        *,
        images: Sequence[PreparedMessageImage] = (),
    ) -> tuple[SupportTicket, SupportTicketMessage]:
        support_settings = self.settings.support_settings
        stored_body, stored_format = self._prepare_body(
            body, body_format, allow_empty=image is not None or bool(images)
        )
        async with self.session_factory() as session:
            user = await self._ensure_user_allowed(session, user_id)
            ticket, _messages = await support_dal.get_ticket(session, ticket_id)
            if not ticket or ticket.user_id != user_id:
                raise TicketNotFound("not_found")
            await self._enforce_user_message_limits(
                session, user_id, image_count=int(image is not None) + len(images)
            )
            image_id, additional_image_ids = await _persist_support_images(session, image, images)
            message = await support_dal.add_message(
                session,
                ticket_id,
                "user",
                user_id,
                stored_body,
                body_format=stored_format,
                image_id=image_id,
                additional_image_ids=additional_image_ids,
            )
            if message is None:
                raise TicketNotFound("not_found")
            await session.refresh(ticket)
            notification_at = datetime.now(UTC)
            admin_email_notifications_enabled = (
                await self.notification_service.support_admin_email_notifications_enabled()
            )
            notification_decision = _support_admin_notification_decision(
                ticket,
                support_settings,
                now=notification_at,
                admin_email_notifications_enabled=admin_email_notifications_enabled,
            )
            await support_dal.record_admin_notification(
                session,
                ticket_id,
                notified_at=notification_at if notification_decision.send_telegram else None,
                emailed_at=notification_at if notification_decision.send_email else None,
            )
            # The bulk notification update may expire the matching ticket in
            # SQLAlchemy's identity map. Rehydrate it before the session closes
            # so both the async notifier and the HTTP serializer receive a
            # complete detached snapshot instead of triggering a lazy load.
            await session.refresh(ticket)
            snapshot = await self.build_user_snapshot(user, session=session)
            await session.commit()

        await self._emit_message_created(ticket, message)
        if notification_decision.send_telegram or notification_decision.send_email:
            self._schedule_notification(
                self.notification_service.notify_support_user_reply(
                    ticket,
                    message,
                    user,
                    snapshot,
                    unread_count=int(ticket.unread_admin_count or 0),
                    send_telegram=notification_decision.send_telegram,
                    send_email=notification_decision.send_email,
                ),
                "Failed to notify about support user reply %s",
                ticket_id,
            )
        return ticket, message

    async def reply_as_admin(
        self,
        admin_id: int,
        ticket_id: int,
        body: str,
        *,
        is_internal_note: bool = False,
        body_format: str = BODY_FORMAT_TEXT,
        buttons: str | None = None,
        image: PreparedMessageImage | None = None,
        images: Sequence[PreparedMessageImage] = (),
    ) -> tuple[SupportTicket, SupportTicketMessage]:
        stored_body, stored_format = self._prepare_body(
            body, body_format, allow_empty=image is not None or bool(images)
        )
        async with self.session_factory() as session:
            ticket, _messages = await support_dal.get_ticket(
                session,
                ticket_id,
                include_internal=True,
            )
            if not ticket:
                raise TicketNotFound("not_found")
            user = await user_dal.get_user_by_id(session, ticket.user_id)
            image_id, additional_image_ids = await _persist_support_images(session, image, images)
            message = await support_dal.add_message(
                session,
                ticket_id,
                "admin",
                admin_id,
                stored_body,
                is_internal_note=is_internal_note,
                body_format=stored_format,
                buttons=buttons if not is_internal_note else None,
                image_id=image_id,
                additional_image_ids=additional_image_ids,
            )
            if message is None:
                raise TicketNotFound("not_found")
            await support_dal.mark_read(session, ticket_id, "admin")
            if not is_internal_note:
                await message_log_dal.create_message_log_no_commit(
                    session,
                    {
                        "user_id": admin_id,
                        "event_type": "support_admin_reply",
                        "content": f"Support ticket #{ticket_id} reply",
                        "is_admin_event": True,
                        "target_user_id": ticket.user_id,
                    },
                )
            await session.refresh(ticket)
            await session.commit()

        await self._emit_message_created(ticket, message)
        if user and not is_internal_note:
            self._schedule_notification(
                self.notification_service.notify_support_admin_reply(ticket, message, user),
                "Failed to notify user about support admin reply %s",
                ticket_id,
            )
        return ticket, message

    async def create_tickets_as_admin(
        self,
        admin_id: int,
        *,
        subject: str,
        category: str,
        priority: str,
        recipients: Sequence[AdminTicketRecipientPayload],
        images: Sequence[PreparedMessageImage] = (),
        assigned_admin_id: int | None = None,
        audit_target: str | None = None,
    ) -> list[AdminCreatedTicket]:
        """Start a support ticket from the admin panel for one user or a resolved group."""
        if not recipients:
            return []
        support_settings = self.settings.support_settings
        trimmed_subject = subject[: support_settings.ticket_max_subject_length]
        allow_empty = bool(images)

        unique_recipients: dict[int, tuple[str, str, str | None]] = {}
        for recipient in recipients:
            uid = int(recipient.user_id)
            if uid in unique_recipients:
                continue
            stored_body, stored_format = self._prepare_body(
                recipient.body,
                recipient.body_format,
                allow_empty=allow_empty,
            )
            unique_recipients[uid] = (stored_body, stored_format, recipient.buttons)

        for image in images:
            await ensure_prepared_image_stored(image)

        recipient_ids = list(unique_recipients)
        created_items: list[AdminCreatedTicket] = []
        async with self.session_factory() as session:
            users_by_id: dict[int, User] = {}
            for start in range(0, len(recipient_ids), _USER_LOOKUP_CHUNK):
                chunk = recipient_ids[start : start + _USER_LOOKUP_CHUNK]
                rows = await session.scalars(select(User).where(User.user_id.in_(chunk)))
                for row in rows:
                    users_by_id[int(row.user_id)] = row

            resolved_users = [users_by_id[uid] for uid in recipient_ids if uid in users_by_id]
            if not resolved_users:
                return []

            stored_images = await register_message_images(session, images)
            batch_image_ids = [str(row.image_id) for row in stored_images]
            first_image_id = batch_image_ids[0] if batch_image_ids else None
            extra_image_ids = tuple(batch_image_ids[1:])

            drafts = [
                support_dal.AdminTicketDraft(
                    user_id=int(user.user_id),
                    subject=trimmed_subject,
                    category=category,
                    priority=priority,
                    body=unique_recipients[int(user.user_id)][0],
                    body_format=unique_recipients[int(user.user_id)][1],
                    buttons=unique_recipients[int(user.user_id)][2],
                    image_id=first_image_id,
                    additional_image_ids=extra_image_ids,
                    assigned_admin_id=assigned_admin_id,
                )
                for user in resolved_users
            ]

            pairs = await support_dal.create_admin_tickets(session, admin_id, drafts)
            for (ticket, message), user in zip(pairs, resolved_users, strict=True):
                created_items.append(AdminCreatedTicket(ticket=ticket, message=message, user=user))

            if len(created_items) == 1:
                only = created_items[0]
                audit_content = (
                    f"Support ticket #{only.ticket.ticket_id} created: {trimmed_subject}"
                )
                audit_target_user_id: int | None = int(only.user.user_id)
            else:
                target_note = f" target={audit_target}" if audit_target else ""
                audit_content = (
                    f"Support tickets created ({len(created_items)}){target_note}: "
                    f"{trimmed_subject}"
                )
                audit_target_user_id = None
            await message_log_dal.create_message_log_no_commit(
                session,
                {
                    "user_id": admin_id,
                    "event_type": "support_admin_create_ticket",
                    "content": audit_content[:4000],
                    "is_admin_event": True,
                    "target_user_id": audit_target_user_id,
                },
            )
            await session.commit()

        for item in created_items:
            await events.emit_model(
                SupportTicketCreatedPayload(
                    user_id=int(item.ticket.user_id),
                    ticket_id=int(item.ticket.ticket_id),
                    category=str(item.ticket.category),
                    priority=str(item.ticket.priority),
                )
            )
            await self._emit_message_created(item.ticket, item.message)

        async def _notify_batch() -> None:
            for item in created_items:
                try:
                    await self.notification_service.notify_support_admin_new_ticket(
                        item.ticket,
                        item.message,
                        item.user,
                    )
                except Exception:
                    logger.exception(
                        "Failed to notify user %s about admin support ticket %s",
                        item.user.user_id,
                        item.ticket.ticket_id,
                    )

        self._schedule_notification(
            _notify_batch(),
            "Failed to notify recipients about admin support tickets",
        )
        return created_items

    async def change_status(self, admin_id: int, ticket_id: int, status: str) -> SupportTicket:
        return await self._update_and_audit(admin_id, ticket_id, status=status)

    async def change_priority(self, admin_id: int, ticket_id: int, priority: str) -> SupportTicket:
        return await self._update_and_audit(admin_id, ticket_id, priority=priority)

    async def change_category(self, admin_id: int, ticket_id: int, category: str) -> SupportTicket:
        return await self._update_and_audit(admin_id, ticket_id, category=category)

    async def assign_admin(
        self,
        admin_id: int,
        ticket_id: int,
        assigned_admin_id: int | None,
    ) -> SupportTicket:
        return await self._update_and_audit(
            admin_id,
            ticket_id,
            assigned_admin_id=assigned_admin_id,
        )

    async def close_ticket(self, admin_id: int, ticket_id: int) -> SupportTicket:
        ticket = await self._update_and_audit(
            admin_id,
            ticket_id,
            status="closed",
            closed_by_admin_id=admin_id,
        )
        async with self.session_factory() as session:
            user = await user_dal.get_user_by_id(session, ticket.user_id)
        if user:
            try:
                await self.notification_service.notify_support_ticket_closed(ticket, user, admin_id)
            except Exception:
                logger.exception("Failed to notify user about support close %s", ticket_id)
        return ticket

    async def _update_and_audit(
        self,
        admin_id: int,
        ticket_id: int,
        **updates: Any,
    ) -> SupportTicket:
        async with self.session_factory() as session:
            ticket = await support_dal.update_ticket(session, ticket_id, **updates)
            if not ticket:
                raise TicketNotFound("not_found")
            await message_log_dal.create_message_log_no_commit(
                session,
                {
                    "user_id": admin_id,
                    "event_type": "support_ticket_update",
                    "content": f"Support ticket #{ticket_id}: {updates}",
                    "is_admin_event": True,
                    "target_user_id": ticket.user_id,
                },
            )
            await session.commit()
        await events.emit_model(
            SupportTicketUpdatedPayload(
                user_id=int(ticket.user_id),
                ticket_id=int(ticket.ticket_id),
                status=str(ticket.status),
                revision=int(ticket.revision),
                change_cursor=int(ticket.change_cursor),
                assigned_admin_id=ticket.assigned_admin_id,
            )
        )
        return ticket

    async def mark_read_as_user(self, user_id: int, ticket_id: int) -> None:
        async with self.session_factory() as session:
            ticket, _messages = await support_dal.get_ticket(session, ticket_id)
            if not ticket or ticket.user_id != user_id:
                raise TicketNotFound("not_found")
            await support_dal.mark_read(session, ticket_id, "user")
            await session.commit()

    async def mark_read_as_admin(self, ticket_id: int) -> None:
        async with self.session_factory() as session:
            await support_dal.mark_read(session, ticket_id, "admin")
            await session.commit()

    async def build_user_snapshot(
        self, user: User, *, session: AsyncSession | None = None
    ) -> dict[str, object]:
        owns_session = session is None
        if owns_session:
            session = self.session_factory()
            await session.__aenter__()
        assert session is not None
        try:
            sub = None
            if getattr(user, "panel_user_uuid", None):
                sub = await subscription_dal.get_active_subscription_by_user_id(
                    session,
                    int(user.user_id),
                    user.panel_user_uuid,
                )
            lang = (
                getattr(user, "language_code", None) or self.settings.DEFAULT_LANGUAGE or "ru"
            ).split("-")[0]
            tariff_name = ""
            if sub and getattr(sub, "tariff_key", None) and self.settings.tariffs_config:
                try:
                    tariff = self.settings.tariffs_config.require_configured(str(sub.tariff_key))
                    tariff_name = tariff.name(lang)
                except Exception:
                    tariff_name = str(sub.tariff_key or "")
            end_date = getattr(sub, "end_date", None)
            seconds_left = (
                max(0, int((end_date - datetime.now(UTC)).total_seconds())) if end_date else 0
            )
            return {
                "user_id": int(user.user_id),
                "name": " ".join(
                    part for part in [user.first_name, getattr(user, "last_name", None)] if part
                )
                or user.username
                or str(user.user_id),
                "username": user.username,
                "email": user.email,
                "telegram_id": user.telegram_id,
                "language": lang,
                "registration_date": (
                    user.registration_date.isoformat() if user.registration_date else None
                ),
                "email_login": bool(user.email and user.email_verified_at),
                "subscription_active": bool(sub),
                "device_limit": getattr(sub, "hwid_device_limit", None) if sub else None,
                "panel_status": getattr(sub, "status_from_panel", None) if sub else None,
                "end_date": end_date.isoformat() if end_date else None,
                "remaining": _format_support_remaining(seconds_left, lang, self.i18n),
                "tariff": tariff_name or (getattr(sub, "tariff_key", None) if sub else ""),
                "traffic_regular": self._traffic_snapshot(
                    getattr(sub, "traffic_used_bytes", 0) if sub else 0,
                    self._regular_limit(sub),
                ),
                "traffic_premium": self._traffic_snapshot(
                    getattr(sub, "premium_used_bytes", 0) if sub else 0,
                    self._premium_limit(sub),
                ),
                "is_throttled": bool(getattr(sub, "is_throttled", False)) if sub else False,
                "topup_balance_bytes": int(getattr(sub, "topup_balance_bytes", 0) or 0)
                if sub
                else 0,
                "premium_topup_balance_bytes": int(
                    getattr(sub, "premium_topup_balance_bytes", 0) or 0
                )
                if sub
                else 0,
                "lifetime_used_traffic_bytes": int(user.lifetime_used_traffic_bytes or 0),
            }
        finally:
            if owns_session:
                await session.__aexit__(None, None, None)

    @staticmethod
    def _regular_limit(sub: Subscription | None) -> int:
        if not sub:
            return 0
        if getattr(sub, "regular_unlimited_override", False):
            return 0
        return int(
            (sub.traffic_limit_bytes or 0)
            + (sub.topup_balance_bytes or 0)
            + (getattr(sub, "regular_bonus_bytes", 0) or 0)
        )

    @staticmethod
    def _premium_limit(sub: Subscription | None) -> int:
        if not sub:
            return 0
        if getattr(sub, "premium_unlimited_override", False):
            return 0
        return int(
            (sub.premium_baseline_bytes or 0)
            + (sub.premium_topup_balance_bytes or 0)
            + (getattr(sub, "premium_topup_used_bytes", 0) or 0)
            + (getattr(sub, "premium_bonus_bytes", 0) or 0)
        )

    @staticmethod
    def _traffic_snapshot(used: Any, limit: Any) -> dict:
        used_value = max(0, int(used or 0))
        limit_value = max(0, int(limit or 0))
        percent = round((used_value / limit_value) * 100, 2) if limit_value else 0
        left = max(0, limit_value - used_value) if limit_value else 0
        return {
            "used_bytes": used_value,
            "limit_bytes": limit_value,
            "percent": percent,
            "left_bytes": left,
        }
