"""Durable delivery for immediate and scheduled admin broadcasts."""

from __future__ import annotations

import logging
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from typing import Any

from aiogram.types import BufferedInputFile
from sqlalchemy.orm import sessionmaker

from bot.middlewares.i18n import JsonI18n
from bot.plugins.extensions import BroadcastMessage, BroadcastStatus
from bot.plugins.extensions.broadcasts import registered_channels
from bot.services import plugin_broadcasts
from bot.services.audience_segmentation import (
    AudienceSegmentationService,
    audience_target_survey_id,
)
from bot.services.broadcast_email_service import (
    BroadcastEmailRecipient,
    schedule_broadcast_emails,
)
from bot.services.broadcast_personalization import (
    BroadcastUserContext,
    known_shortcodes,
    load_broadcast_contexts,
    render_broadcast_text,
)
from bot.services.message_composition import (
    MAX_MESSAGE_BUTTONS,
    MESSAGE_CHANNELS,
    MessageButton,
    MessageButtonInput,
    MessageValidationError,
    email_links_for_buttons,
    resolve_localized_text,
    resolve_message_buttons,
    telegram_markup_for_buttons,
)
from bot.services.message_image_service import StoredMessageImage, load_message_image
from bot.services.message_image_telegram import prepare_telegram_photo
from bot.services.telegram_notifications import (
    mark_telegram_notifications_status,
    record_telegram_notification_failure,
)
from bot.utils.message_queue import MessageQueueManager, delivery_attempted_at
from config.settings import Settings
from db.broadcast_models import AdminBroadcast, AdminBroadcastDelivery
from db.dal import broadcast_dal, user_dal

logger = logging.getLogger(__name__)

TELEGRAM_MESSAGE_MAX_LENGTH = 4096
_PERSONALIZED_BUTTON_URL_ERRORS = frozenset({"button_url_required", "button_url_invalid"})


def _delivery_error(exc: Exception) -> str:
    if isinstance(exc, MessageValidationError):
        return exc.detail or exc.code
    return str(exc) or type(exc).__name__


def _resolve_recipient_buttons(
    button_inputs: list[MessageButtonInput],
    *,
    context: BroadcastUserContext | None,
    language: str,
    i18n: JsonI18n,
    settings: Settings,
    bot_username: str | None,
) -> list[MessageButton]:
    survey_count = sum(button.kind == "survey_vote" for button in button_inputs)
    if len(button_inputs) - survey_count > MAX_MESSAGE_BUTTONS or survey_count > 4:
        raise MessageValidationError("too_many_buttons", str(MAX_MESSAGE_BUTTONS))
    resolved: list[MessageButton] = []
    for button in button_inputs:
        has_shortcodes = bool(known_shortcodes(button.url))
        candidate = (
            replace(
                button,
                url=render_broadcast_text(
                    button.url,
                    context,
                    lang=language,
                    i18n=i18n,
                    settings=settings,
                    bot_username=bot_username or "",
                    escape=False,
                ),
            )
            if has_shortcodes
            else button
        )
        try:
            resolved.extend(
                resolve_message_buttons(
                    [candidate],
                    mini_app_url=settings.SUBSCRIPTION_MINI_APP_URL,
                    bot_username=bot_username,
                    language=language,
                    translate=lambda lang, key: i18n.gettext(lang, key),
                    default_language=settings.DEFAULT_LANGUAGE,
                )
            )
        except MessageValidationError as exc:
            if has_shortcodes and exc.code in _PERSONALIZED_BUTTON_URL_ERRORS:
                continue
            raise
    return resolved


@dataclass(frozen=True)
class BroadcastDispatchResult:
    queued: int
    failed: int
    email_queued: int
    channels: list[str]


class AdminBroadcastDeliveryService:
    def __init__(
        self,
        *,
        settings: Settings,
        session_factory: sessionmaker,
        i18n: JsonI18n,
        audience_service: AudienceSegmentationService,
        queue_manager: MessageQueueManager | None,
        bot_username: str | None,
    ) -> None:
        self.settings = settings
        self.session_factory = session_factory
        self.i18n = i18n
        self.audience_service = audience_service
        self.queue_manager = queue_manager
        self.bot_username = bot_username

    async def dispatch(
        self,
        broadcast_id: int,
        *,
        user_ids: list[int] | None = None,
    ) -> BroadcastDispatchResult:
        async with self.session_factory() as session:
            broadcast = await broadcast_dal.begin_broadcast(session, broadcast_id)
        if broadcast is None:
            return BroadcastDispatchResult(queued=0, failed=0, email_queued=0, channels=[])

        channels = [str(value) for value in list(broadcast.channels or [])]
        if "telegram" in channels and self.queue_manager is None:
            await self._fail_broadcast(broadcast_id, "queue_unavailable")
            raise RuntimeError("queue_unavailable")

        try:
            resolved_user_ids = user_ids
            if resolved_user_ids is None:
                targets = getattr(broadcast, "targets", None)
                resolved_user_ids = (
                    await self.audience_service.resolve_targets(targets)
                    if targets
                    else await self.audience_service.resolve_user_ids(str(broadcast.target))
                )
            deliveries = await self._prepare_deliveries(broadcast, resolved_user_ids, channels)
            if not deliveries:
                async with self.session_factory() as session:
                    await broadcast_dal.finish_empty_broadcast(session, broadcast_id)
                return BroadcastDispatchResult(0, 0, 0, channels)
            return await self._queue_deliveries(broadcast, deliveries, resolved_user_ids, channels)
        except Exception as exc:
            await self._fail_broadcast(broadcast_id, str(exc))
            raise

    async def _prepare_deliveries(
        self,
        broadcast: AdminBroadcast,
        user_ids: list[int],
        channels: list[str],
    ) -> list[AdminBroadcastDelivery]:
        payloads: list[dict[str, Any]] = []
        async with self.session_factory() as session:
            attached_id = getattr(broadcast, "survey_id", None)
            survey_id = attached_id or audience_target_survey_id(str(broadcast.target))
            if survey_id:
                from db.survey_models import Survey

                survey = await session.get(Survey, survey_id, with_for_update={"read": True})
                if survey is None or survey.closed:
                    raise ValueError("survey_unavailable")
            languages = await user_dal.get_language_codes_for_broadcast(session, user_ids)
            if "telegram" in channels:
                for user_id, chat_id in await user_dal.get_telegram_recipients_for_broadcast(
                    session,
                    user_ids,
                    exclude_blocked=bool(getattr(broadcast, "exclude_blocked_telegram", False)),
                ):
                    payloads.append(
                        {
                            "user_id": user_id,
                            "channel": "telegram",
                            "destination": str(chat_id),
                            "language_code": languages.get(user_id),
                        }
                    )
            if "email" in channels:
                for user_id, email, language in await user_dal.get_email_recipients_for_broadcast(
                    session, user_ids
                ):
                    payloads.append(
                        {
                            "user_id": user_id,
                            "channel": "email",
                            "destination": email,
                            "language_code": language or languages.get(user_id),
                        }
                    )
            eligible: dict[str, set[int]] = {}
            for key in channels:
                if key in MESSAGE_CHANNELS:
                    continue
                try:
                    selected = await plugin_broadcasts.plugin_recipients(session, [key], user_ids)
                    eligible[key] = selected[key]
                    payloads.extend(
                        {
                            "user_id": user_id,
                            "channel": key,
                            "destination": str(user_id),
                            "language_code": languages.get(user_id),
                        }
                        for user_id in sorted(selected[key])
                    )
                except MessageValidationError:
                    # An uninstalled or broken channel must not divert messages to email
                    # or stop other transports in the same scheduled broadcast.
                    eligible[key] = set()
                    payloads.extend(
                        {
                            "user_id": user_id,
                            "channel": key,
                            "destination": str(user_id),
                            "error": "broadcast_channel_unavailable",
                        }
                        for user_id in sorted(set(user_ids).intersection(languages))
                    )
            if attached_id:
                from bot.services.surveys import enroll_recipients

                await enroll_recipients(
                    session,
                    attached_id,
                    sorted({row["user_id"] for row in payloads if not row.get("error")}),
                )
            pending = await broadcast_dal.add_deliveries(session, broadcast, payloads)
        if not eligible:
            return pending
        # A recovered row must still be opted in after a restart.
        ready = []
        for delivery in pending:
            if delivery.channel not in MESSAGE_CHANNELS and int(
                delivery.user_id
            ) not in eligible.get(str(delivery.channel), set()):
                await self._mark_result(
                    int(delivery.delivery_id),
                    success=False,
                    error="broadcast_recipient_unavailable",
                )
            else:
                ready.append(delivery)
        return ready

    async def _queue_deliveries(
        self,
        broadcast: AdminBroadcast,
        deliveries: list[AdminBroadcastDelivery],
        user_ids: list[int],
        channels: list[str],
    ) -> BroadcastDispatchResult:
        texts = {str(key): str(value) for key, value in dict(broadcast.texts or {}).items()}
        subjects = {
            str(key): str(value) for key, value in dict(broadcast.email_subjects or {}).items()
        }
        button_inputs = [
            MessageButtonInput(
                kind=str(item.get("kind") or "url"),
                label=str(item.get("label") or ""),
                url=str(item.get("url") or ""),
                promo_code=str(item.get("promo_code") or ""),
                section=str(item.get("section") or ""),
                platform=str(item.get("platform") or ""),
                app=str(item.get("app") or ""),
                labels={
                    str(key): str(value) for key, value in dict(item.get("labels") or {}).items()
                },
                icon_custom_emoji_id=str(item["icon_custom_emoji_id"])
                if item.get("icon_custom_emoji_id")
                else None,
                icon_emoji=str(item.get("icon_emoji") or ""),
            )
            for item in list(broadcast.buttons or [])
            if isinstance(item, dict)
        ]
        button_shortcodes = set().union(*(known_shortcodes(button.url) for button in button_inputs))
        authored_variants = [
            *texts.values(),
            *subjects.values(),
            *(button.url for button in button_inputs),
        ]
        needed = set().union(*(known_shortcodes(value) for value in authored_variants))
        contexts: dict[int, BroadcastUserContext] = {}
        stored_image: StoredMessageImage | None = None
        telegram_photo: BufferedInputFile | None = None
        email_image = None
        image_id = getattr(broadcast, "image_id", None)
        if image_id:
            async with self.session_factory() as session:
                stored_image = await load_message_image(session, str(image_id))
            if stored_image is None or not stored_image.path.is_file():
                raise RuntimeError("image_missing")
            if "telegram" in channels:
                telegram_photo = await prepare_telegram_photo(stored_image)
            if "email" in channels:
                email_image = await stored_image.email_inline()
        if needed:
            async with self.session_factory() as session:
                contexts = await load_broadcast_contexts(
                    session,
                    self.settings,
                    user_ids,
                    needed,
                    self.audience_service.panel_service,
                )
                await session.commit()

        button_cache: dict[tuple[str, int | None], list[MessageButton]] = {}

        def language_for(delivery: AdminBroadcastDelivery) -> str:
            context = contexts.get(int(delivery.user_id))
            return str(
                (context.language_code if context else None)
                or delivery.language_code
                or self.settings.DEFAULT_LANGUAGE
            )

        def buttons_for(language: str, user_id: int) -> list[MessageButton]:
            cache_key = (language, user_id if button_shortcodes else None)
            if cache_key not in button_cache:
                button_cache[cache_key] = _resolve_recipient_buttons(
                    button_inputs,
                    context=contexts.get(user_id),
                    language=language,
                    i18n=self.i18n,
                    settings=self.settings,
                    bot_username=self.bot_username,
                )
            return button_cache[cache_key]

        queue_batch: list[int] = []

        async def queued_delivery(delivery_id: int) -> None:
            queue_batch.append(delivery_id)
            if len(queue_batch) >= 500:
                await self._mark_queued(queue_batch.copy())
                queue_batch.clear()

        queued = 0
        failed = 0
        catalog = registered_channels()
        email_recipients: list[BroadcastEmailRecipient] = []

        async def fail_delivery(delivery_id: int, user_id: int, exc: Exception) -> str:
            nonlocal failed
            error = _delivery_error(exc)
            if not isinstance(exc, MessageValidationError):
                logger.warning(
                    "Broadcast render failed for delivery %s user %s: %s",
                    delivery_id,
                    user_id,
                    error,
                )
            failed += 1
            await self._mark_result(delivery_id, success=False, error=error)
            return error

        for delivery in deliveries:
            delivery_id = int(delivery.delivery_id)
            user_id = int(delivery.user_id)
            language = language_for(delivery)
            template = resolve_localized_text(
                texts, language=language, default_language=self.settings.DEFAULT_LANGUAGE
            )
            try:
                rendered = (
                    render_broadcast_text(
                        template,
                        contexts.get(user_id),
                        lang=language,
                        i18n=self.i18n,
                        settings=self.settings,
                        bot_username=self.bot_username or "",
                        escape=True,
                    )
                    if needed
                    else template
                )
            except Exception as exc:
                render_error = await fail_delivery(delivery_id, user_id, exc)
                if delivery.channel not in MESSAGE_CHANNELS:
                    channel = catalog.get(str(delivery.channel))
                    if channel is not None:
                        bid = int(broadcast.broadcast_id)
                        status = BroadcastStatus(bid, delivery_id, user_id, "failed", render_error)
                        await plugin_broadcasts.notify(channel, status)
                continue
            if delivery.channel == "telegram":
                if len(rendered) > TELEGRAM_MESSAGE_MAX_LENGTH:
                    failed += 1
                    await self._mark_result(delivery_id, success=False, error="message_too_long")
                    continue
                try:
                    resolved_buttons = buttons_for(language, user_id)
                except Exception as exc:
                    await fail_delivery(delivery_id, user_id, exc)
                    continue
                await self._queue_telegram(
                    delivery,
                    rendered,
                    resolved_buttons,
                    image=telegram_photo,
                    defer_queue_status=True,
                )
                await queued_delivery(delivery_id)
                queued += 1
                continue

            if delivery.channel != "email":
                channel = catalog.get(str(delivery.channel))
                error: str | None = "broadcast_channel_unavailable"
                if channel is not None:
                    try:
                        message = BroadcastMessage(
                            broadcast_id=int(broadcast.broadcast_id),
                            delivery_id=delivery_id,
                            user_id=user_id,
                            language=language,
                            text=plugin_broadcasts.prepare(channel, rendered, language),
                            links=tuple(
                                (button.label, button.url)
                                for button in buttons_for(language, user_id)
                            ),
                            image_id=str(image_id) if image_id else None,
                        )
                    except Exception as exc:
                        error = _delivery_error(exc)
                    else:
                        error = await plugin_broadcasts.send(channel, message)
                await self._mark_result(delivery_id, success=error is None, error=error)
                if error is not None:
                    failed += 1
                else:
                    queued += 1
                if channel is not None:
                    await plugin_broadcasts.notify(
                        channel,
                        BroadcastStatus(
                            int(broadcast.broadcast_id),
                            delivery_id,
                            user_id,
                            "failed" if error else "sent",
                            error,
                        ),
                    )
                continue

            try:
                subject_template = resolve_localized_text(
                    subjects, language=language, default_language=self.settings.DEFAULT_LANGUAGE
                )
                rendered_subject = (
                    render_broadcast_text(
                        subject_template,
                        contexts.get(user_id),
                        lang=language,
                        i18n=self.i18n,
                        settings=self.settings,
                        bot_username=self.bot_username or "",
                        escape=False,
                    )
                    if needed and subject_template
                    else subject_template
                )
                email_buttons = email_links_for_buttons(buttons_for(language, user_id))
            except Exception as exc:
                await fail_delivery(delivery_id, user_id, exc)
                continue
            email_recipients.append(
                BroadcastEmailRecipient(
                    user_id=user_id,
                    email=str(delivery.destination),
                    language_code=language,
                    message_text=rendered,
                    subject=rendered_subject or None,
                    buttons=email_buttons,
                    delivery_id=delivery_id,
                )
            )

        for recipient in email_recipients:
            if recipient.delivery_id is not None:
                await queued_delivery(recipient.delivery_id)
        if queue_batch:
            await self._mark_queued(queue_batch)
        email_queued = schedule_broadcast_emails(
            settings=self.settings,
            i18n=self.i18n,
            recipients=email_recipients,
            subject="",
            message_text="",
            session_factory=self.session_factory,
            actor_id=int(broadcast.created_by_admin_id) if broadcast.created_by_admin_id else None,
            target=str(broadcast.target),
            on_result=self._on_email_result,
            image=email_image,
        )
        async with self.session_factory() as session:
            await broadcast_dal.refresh_broadcast_stats(session, int(broadcast.broadcast_id))
        return BroadcastDispatchResult(queued, failed, email_queued, channels)

    async def _queue_telegram(
        self,
        delivery: AdminBroadcastDelivery,
        text: str,
        buttons: list[MessageButton],
        *,
        image: BufferedInputFile | None = None,
        defer_queue_status: bool = False,
    ) -> None:
        if self.queue_manager is None:
            raise RuntimeError("queue_unavailable")
        delivery_id = int(delivery.delivery_id)

        remaining = 1
        failure: str | None = None
        telegram_status_recorded = False
        queued_at = datetime.now(UTC)

        async def finish_part(error: Exception | None = None) -> None:
            nonlocal remaining, failure
            if error is not None and failure is None:
                failure = str(error)
            remaining -= 1
            if remaining == 0:
                await self._mark_result(
                    delivery_id,
                    success=failure is None,
                    error=failure,
                )

        async def on_success(_result: Any) -> None:
            await self._mark_result(
                delivery_id,
                success=True,
                error=None,
                telegram=(
                    int(delivery.user_id),
                    int(delivery.destination),
                    delivery_attempted_at.get() or queued_at,
                ),
            )

        async def on_failure(exc: Exception) -> None:
            nonlocal telegram_status_recorded
            if not telegram_status_recorded:
                telegram_status = await record_telegram_notification_failure(
                    self.session_factory,
                    int(delivery.user_id),
                    exc,
                    attempted_at=delivery_attempted_at.get() or queued_at,
                    telegram_id=int(delivery.destination),
                )
                telegram_status_recorded = telegram_status is not None
            await finish_part(exc)

        chat_id = int(delivery.destination)
        markup = telegram_markup_for_buttons(buttons)
        if image is not None:
            photo_kwargs: dict[str, Any] = {
                "photo": image,
                "reply_markup": markup,
                "callback": on_success,
                "error_callback": on_failure,
            }
            if text:
                photo_kwargs["caption"] = text
                photo_kwargs["parse_mode"] = "HTML"
            await self.queue_manager.send_photo(chat_id, **photo_kwargs)
        elif text:
            await self.queue_manager.send_message(
                chat_id,
                text=text,
                parse_mode="HTML",
                disable_web_page_preview=True,
                reply_markup=markup,
                callback=on_success,
                error_callback=on_failure,
            )
        if not defer_queue_status:
            await self._mark_queued(delivery_id)

    async def _on_email_result(
        self,
        recipient: BroadcastEmailRecipient,
        success: bool,
        error: str | None,
    ) -> None:
        if recipient.delivery_id is not None:
            await self._mark_result(recipient.delivery_id, success=success, error=error)

    async def _mark_queued(self, delivery_id: int | list[int]) -> None:
        async with self.session_factory() as session:
            await broadcast_dal.mark_delivery_queued(session, delivery_id)

    async def _mark_result(
        self,
        delivery_id: int,
        *,
        success: bool,
        error: str | None = None,
        telegram: tuple[int, int, datetime] | None = None,
    ) -> None:
        async with self.session_factory() as session:
            if telegram:
                try:
                    await mark_telegram_notifications_status(
                        session,
                        telegram[0],
                        "enabled",
                        telegram_id=telegram[1],
                        checked_at=telegram[2],
                    )
                except Exception:
                    await session.rollback()
                    logger.exception("metric telegram_delivery_state_write_errors_total=1")
            await broadcast_dal.mark_delivery_result(
                session, delivery_id, success=success, error=error
            )

    async def _fail_broadcast(self, broadcast_id: int, error: str) -> None:
        async with self.session_factory() as session:
            await broadcast_dal.fail_broadcast(session, broadcast_id, error)
