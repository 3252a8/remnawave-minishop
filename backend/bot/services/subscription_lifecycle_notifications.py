import logging
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from aiogram import Bot
from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError
from aiogram.types import InlineKeyboardMarkup
from aiogram.utils.text_decorations import html_decoration as hd
from sqlalchemy.ext.asyncio import AsyncSession

from bot.keyboards.inline.user_keyboards import get_subscribe_only_markup
from bot.middlewares.i18n import JsonI18n
from bot.services.email_auth_service import EmailAuthService
from bot.services.email_templates import render_subscription_lifecycle_notification
from bot.services.message_audit import log_user_message_delivery
from bot.services.notification_channels import (
    ChannelOutcomeStatus,
    NotificationOccurrence,
    fanout_push_occurrence,
    occurrence_id_for,
    plaintext_for_push,
)
from bot.services.telegram_notifications import (
    TELEGRAM_NOTIFICATIONS_BLOCKED,
    TELEGRAM_NOTIFICATIONS_ENABLED,
    TELEGRAM_NOTIFICATIONS_NEEDS_START,
    mark_telegram_notifications_status,
    normalize_telegram_notification_status,
    telegram_notification_status_from_error,
)
from bot.services.user_notification_policy import (
    UserNotificationCategory,
    email_recipient,
    resolve_user_notification_delivery_plan,
    smtp_delivery_available,
)
from bot.services.user_notification_preferences import add_user_email_preferences_footer
from bot.utils.text_sanitizer import sanitize_display_name, sanitize_username
from config.settings import Settings
from db.dal import subscription_dal
from db.models import Subscription, User

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class SubscriptionNotificationStage:
    key: str
    message_key: str
    days_left: int | None = None
    hours_before: int | None = None
    hours_after: int | None = None


@dataclass(frozen=True)
class SubscriptionNotificationDelivery:
    telegram_sent: bool = False
    email_sent: bool = False
    push_sent: bool = False
    retry_channels: tuple[str, ...] = ()

    @property
    def any_sent(self) -> bool:
        return self.telegram_sent or self.email_sent or self.push_sent

    @property
    def needs_retry(self) -> bool:
        return bool(self.retry_channels)


class SubscriptionNotificationRetryError(RuntimeError):
    def __init__(self, channels: tuple[str, ...]) -> None:
        self.channels = channels
        super().__init__("Transient subscription notification failure: " + ", ".join(channels))


class SubscriptionLifecycleNotificationService:
    def __init__(
        self,
        settings: Settings,
        bot: Bot | None,
        i18n: JsonI18n,
        *,
        email_service: EmailAuthService | None = None,
    ) -> None:
        self.settings = settings
        self.bot = bot
        self.i18n = i18n
        self.email_service = email_service

    async def send_stage(
        self,
        session: AsyncSession,
        sub: Subscription,
        stage: SubscriptionNotificationStage,
        *,
        user: User | None = None,
        telegram_markup: InlineKeyboardMarkup | None = None,
        extra_text: str = "",
        end_date_text: str | None = None,
        sent_at: datetime | None = None,
    ) -> SubscriptionNotificationDelivery:
        if sent_at is None:
            sent_at = datetime.now(UTC)

        resolved_user = user or getattr(sub, "user", None)
        lang = getattr(resolved_user, "language_code", None) or self.settings.DEFAULT_LANGUAGE
        final_end_date_text = end_date_text
        if final_end_date_text is None:
            end_date = self._as_utc(getattr(sub, "end_date", None))
            final_end_date_text = end_date.strftime("%Y-%m-%d") if end_date else ""

        recipient_email = self._email_recipient(resolved_user)
        user_name_fallback = self.i18n.gettext(lang, "user_name_fallback")
        telegram_user_name = self._user_display_name(
            resolved_user,
            fallback=user_name_fallback,
        )
        email_user_name = self._email_display_name(
            resolved_user,
            fallback=user_name_fallback,
        )

        kwargs: dict[str, Any] = {
            "user_name": telegram_user_name,
            "end_date": final_end_date_text,
        }
        if stage.hours_before is not None:
            kwargs["hours"] = stage.hours_before
        elif stage.hours_after is not None:
            kwargs["hours"] = stage.hours_after

        message_text = self.i18n.gettext(lang, stage.message_key, **kwargs)
        email_kwargs = {**kwargs, "user_name": email_user_name}
        email_message_text = self.i18n.gettext(lang, stage.message_key, **email_kwargs)
        final_extra_text = str(extra_text or "").strip()
        if final_extra_text:
            message_text = f"{message_text}\n\n{final_extra_text}"
            email_message_text = f"{email_message_text}\n\n{final_extra_text}"

        plan = await resolve_user_notification_delivery_plan(
            self.settings,
            UserNotificationCategory.SUBSCRIPTIONS,
            resolved_user,
            telegram_available=(
                self.bot is not None
                and self._telegram_recipient_available(
                    resolved_user,
                    getattr(sub, "user_id", None),
                )
            ),
            email_available=bool(recipient_email) and smtp_delivery_available(self.settings),
        )
        if not plan.any_enabled:
            return SubscriptionNotificationDelivery()
        if await self._already_sent_any(session, sub.subscription_id, stage.key):
            return SubscriptionNotificationDelivery()

        telegram_sent, telegram_retry = await self._send_telegram(
            session,
            sub,
            stage,
            resolved_user,
            lang=lang,
            message_text=message_text,
            markup=telegram_markup
            or get_subscribe_only_markup(
                lang,
                self.i18n,
                self.settings,
                tariff_key=self._renewal_tariff_key(sub),
            ),
            sent_at=sent_at,
            enabled=plan.telegram,
        )
        email_sent = await self._send_email(
            session,
            sub,
            stage,
            resolved_user,
            lang=lang,
            message_text=email_message_text,
            end_date_text=final_end_date_text,
            recipient=recipient_email,
            telegram_sent=telegram_sent,
            sent_at=sent_at,
            enabled=plan.email,
        )
        push_sent = await self._send_push(
            session,
            sub,
            stage,
            resolved_user,
            lang=lang,
            email_message_text=email_message_text,
            recipient=recipient_email,
            sent_at=sent_at,
            enabled=plan.push,
            allowed_namespaces=plan.push_namespaces,
        )
        return SubscriptionNotificationDelivery(
            telegram_sent=telegram_sent,
            email_sent=email_sent,
            push_sent=push_sent,
            retry_channels=("telegram",) if telegram_retry else (),
        )

    async def _send_telegram(
        self,
        session: AsyncSession,
        sub: Subscription,
        stage: SubscriptionNotificationStage,
        user: User | None,
        *,
        lang: str,
        message_text: str,
        markup: InlineKeyboardMarkup | None,
        sent_at: datetime,
        enabled: bool,
    ) -> tuple[bool, bool]:
        if not enabled or self.bot is None:
            return False, False
        chat_id = self._telegram_chat_id(user, getattr(sub, "user_id", None))
        if chat_id is None:
            return False, False
        if user:
            status = normalize_telegram_notification_status(
                getattr(user, "telegram_notifications_status", None)
            )
            if status in {TELEGRAM_NOTIFICATIONS_NEEDS_START, TELEGRAM_NOTIFICATIONS_BLOCKED}:
                return False, False
        if await self._already_sent(session, sub.subscription_id, stage.key, "telegram"):
            return False, False
        delivery_observed_at = datetime.now(UTC)
        try:
            await self.bot.send_message(chat_id, message_text, reply_markup=markup)
        except (TelegramBadRequest, TelegramForbiddenError) as exc:
            delivery_status = telegram_notification_status_from_error(exc)
            if user and delivery_status:
                await mark_telegram_notifications_status(
                    session,
                    int(user.user_id),
                    delivery_status,
                    checked_at=delivery_observed_at,
                    telegram_id=chat_id,
                )
            if delivery_status:
                logger.warning(
                    "Skipping subscription notification %s for unreachable Telegram user %s: %s",
                    stage.key,
                    chat_id,
                    exc,
                )
                return False, False
            logger.exception(
                "Failed to send subscription notification %s to Telegram user %s",
                stage.key,
                chat_id,
            )
            return False, False
        except Exception:
            logger.exception(
                "Failed to send subscription notification %s to Telegram user %s",
                stage.key,
                chat_id,
            )
            return False, True
        await subscription_dal.record_subscription_notification(
            session,
            sub.subscription_id,
            self._channel_key(stage.key, "telegram"),
            sent_at=sent_at,
        )
        await log_user_message_delivery(
            session,
            target_user_id=getattr(sub, "user_id", None),
            event_type="telegram_subscription_notification_sent",
            channel="telegram",
            recipient=str(chat_id),
            content=(
                f"stage={stage.key} message_key={stage.message_key} "
                f"subscription_id={getattr(sub, 'subscription_id', '')}"
            ),
            timestamp=sent_at,
        )
        if user:
            status = normalize_telegram_notification_status(
                getattr(user, "telegram_notifications_status", None)
            )
            if status != TELEGRAM_NOTIFICATIONS_ENABLED:
                await mark_telegram_notifications_status(
                    session,
                    int(user.user_id),
                    TELEGRAM_NOTIFICATIONS_ENABLED,
                    telegram_id=chat_id,
                    checked_at=delivery_observed_at,
                )
        return True, False

    async def _send_email(
        self,
        session: AsyncSession,
        sub: Subscription,
        stage: SubscriptionNotificationStage,
        user: User | None,
        *,
        lang: str,
        message_text: str,
        end_date_text: str,
        recipient: str,
        telegram_sent: bool,
        sent_at: datetime,
        enabled: bool,
    ) -> bool:
        if not enabled:
            return False
        if not smtp_delivery_available(self.settings):
            return False
        if not recipient:
            return False
        if await self._already_sent(session, sub.subscription_id, stage.key, "email"):
            return False

        try:
            content = render_subscription_lifecycle_notification(
                self.settings,
                language_code=lang,
                notification_key=stage.key,
                message_text=message_text,
                end_date_text=end_date_text,
                dashboard_url=self._renewal_dashboard_url(recipient, sub),
                mirrored_from_telegram=telegram_sent,
                days_left=stage.days_left,
                hours_before=stage.hours_before,
                hours_after=stage.hours_after,
                i18n=self.i18n,
            )
            if user is not None:
                content = add_user_email_preferences_footer(
                    content,
                    settings=self.settings,
                    i18n=self.i18n,
                    user=user,
                    email=recipient,
                    language_code=lang,
                )
            email_service = self.email_service or EmailAuthService(self.settings, self.i18n)
            await email_service.send_rendered_email(email=recipient, content=content)
        except Exception:
            logger.exception(
                "Failed to send subscription notification %s to email %s",
                stage.key,
                recipient,
            )
            return False
        await subscription_dal.record_subscription_notification(
            session,
            sub.subscription_id,
            self._channel_key(stage.key, "email"),
            sent_at=sent_at,
        )
        await log_user_message_delivery(
            session,
            target_user_id=getattr(sub, "user_id", None),
            event_type="email_subscription_notification_sent",
            channel="email",
            recipient=recipient,
            content=(
                f"stage={stage.key} message_key={stage.message_key} "
                f"subscription_id={getattr(sub, 'subscription_id', '')}"
            ),
            timestamp=sent_at,
        )
        return True

    def _push_title(self, stage: SubscriptionNotificationStage, lang: str) -> str:
        """Channel-appropriate push title reusing the email subject strings."""

        if stage.key == "before_2d_autorenew":
            return self.i18n.gettext(lang, "email_subscription_lifecycle_subject_autorenew")
        if stage.key == "expired":
            return self.i18n.gettext(lang, "email_subscription_lifecycle_subject_expired")
        if stage.key == "expired_24h_after":
            return self.i18n.gettext(lang, "email_subscription_lifecycle_subject_expired_after")
        if stage.hours_before is not None:
            return self.i18n.gettext(
                lang,
                "email_subscription_lifecycle_subject_before_hours",
                hours=stage.hours_before,
            )
        if stage.hours_after is not None:
            return self.i18n.gettext(
                lang,
                "email_subscription_lifecycle_subject_expired_after_hours",
                hours=stage.hours_after,
            )
        return self.i18n.gettext(
            lang,
            "email_subscription_lifecycle_subject_before_days",
            days=max(0, int(stage.days_left or 0)),
        )

    @staticmethod
    def _period_part(sub: Subscription) -> str | None:
        end_date = SubscriptionLifecycleNotificationService._as_utc(getattr(sub, "end_date", None))
        if end_date is None:
            return None
        try:
            return str(int(end_date.timestamp()))
        except (OverflowError, OSError, ValueError):
            return end_date.isoformat()

    async def _send_push(
        self,
        session: AsyncSession,
        sub: Subscription,
        stage: SubscriptionNotificationStage,
        user: User | None,
        *,
        lang: str,
        email_message_text: str,
        recipient: str,
        sent_at: datetime,
        enabled: bool,
        allowed_namespaces: tuple[str, ...] | None = None,
    ) -> bool:
        if not enabled or user is None:
            return False
        if await self._already_sent(session, sub.subscription_id, stage.key, "push"):
            return False
        occurrence = NotificationOccurrence(
            occurrence_id=occurrence_id_for(
                "subscription-notice",
                sub.subscription_id,
                stage.key,
                self._period_part(sub),
            ),
            category=UserNotificationCategory.SUBSCRIPTIONS,
            user_id=int(getattr(sub, "user_id", 0) or 0),
            push_title=self._push_title(stage, lang),
            push_body=plaintext_for_push(email_message_text),
            push_url=self._renewal_dashboard_url(recipient, sub),
        )
        outcomes = await fanout_push_occurrence(
            settings=self.settings,
            user=user,
            occurrence=occurrence,
            allowed_namespaces=allowed_namespaces,
            enforce_category_selection=False,
        )
        sent_destinations = [outcome.destination for outcome in outcomes if outcome.delivered]
        if not sent_destinations:
            return False
        has_failed = any(outcome.status == ChannelOutcomeStatus.FAILED for outcome in outcomes)
        # Partial device success must not record the coarse stage:push marker:
        # delivered destinations are suppressed by per-destination fanout dedup
        # while failed ones stay retryable. Only a fully delivered fan-out
        # marks the channel complete.
        if has_failed:
            for destination in sent_destinations:
                await log_user_message_delivery(
                    session,
                    target_user_id=getattr(sub, "user_id", None),
                    event_type="push_subscription_notification_sent",
                    channel="push",
                    recipient=destination,
                    content=(
                        f"stage={stage.key} message_key={stage.message_key} "
                        f"subscription_id={getattr(sub, 'subscription_id', '')}"
                    ),
                    timestamp=sent_at,
                )
            return True
        await subscription_dal.record_subscription_notification(
            session,
            sub.subscription_id,
            self._channel_key(stage.key, "push"),
            sent_at=sent_at,
        )
        for destination in sent_destinations:
            await log_user_message_delivery(
                session,
                target_user_id=getattr(sub, "user_id", None),
                event_type="push_subscription_notification_sent",
                channel="push",
                recipient=destination,
                content=(
                    f"stage={stage.key} message_key={stage.message_key} "
                    f"subscription_id={getattr(sub, 'subscription_id', '')}"
                ),
                timestamp=sent_at,
            )
        return True

    async def _already_sent_any(
        self,
        session: AsyncSession,
        subscription_id: int,
        stage_key: str,
    ) -> bool:
        for key in (
            stage_key,
            self._channel_key(stage_key, "telegram"),
            self._channel_key(stage_key, "email"),
            self._channel_key(stage_key, "push"),
        ):
            if await subscription_dal.has_subscription_notification(session, subscription_id, key):
                return True
        return False

    async def _already_sent(
        self,
        session: AsyncSession,
        subscription_id: int,
        stage_key: str,
        channel: str,
    ) -> bool:
        channel_key = self._channel_key(stage_key, channel)
        if await subscription_dal.has_subscription_notification(
            session,
            subscription_id,
            channel_key,
        ):
            return True

        # Legacy rows were stored without a channel. Treat them as Telegram-only
        # history so existing installs do not re-send old bot messages, while
        # still allowing the newly introduced email channel to catch up.
        return channel == "telegram" and await subscription_dal.has_subscription_notification(
            session,
            subscription_id,
            stage_key,
        )

    @staticmethod
    def _channel_key(stage_key: str, channel: str) -> str:
        return f"{stage_key}:{channel}"

    def _email_recipient(self, user: User | None) -> str:
        return email_recipient(self.settings, user) if user else ""

    @staticmethod
    def _user_display_name(user: User | None, *, fallback: str) -> str:
        name_parts = [
            clean
            for value in (
                getattr(user, "first_name", None),
                getattr(user, "last_name", None),
            )
            if (clean := sanitize_display_name(value))
        ]
        if name_parts:
            return hd.quote(" ".join(name_parts))
        username = sanitize_username(getattr(user, "username", None))
        if username:
            return hd.quote(f"@{username}")
        return hd.quote(fallback)

    @classmethod
    def _email_display_name(
        cls,
        user: User | None,
        *,
        fallback: str,
    ) -> str:
        if not getattr(user, "telegram_id", None):
            return hd.quote(fallback)
        return cls._user_display_name(user, fallback=fallback)

    def _renewal_dashboard_url(self, recipient_email: str, sub: Subscription) -> str | None:
        base_url = (self.settings.SUBSCRIPTION_MINI_APP_URL or "").strip()
        if not base_url:
            return None
        parsed = urlsplit(base_url)
        if parsed.scheme not in ("http", "https") or not parsed.netloc:
            return None

        query = dict(parse_qsl(parsed.query, keep_blank_values=True))
        query.update(
            {
                "login": "email_code",
                "login_email": recipient_email,
                "after_login": "renew",
                "renew": "1",
            }
        )
        tariff_key = self._renewal_tariff_key(sub)
        if tariff_key:
            query["renew_tariff"] = tariff_key
        else:
            query.pop("renew_tariff", None)

        return urlunsplit(
            (
                parsed.scheme,
                parsed.netloc,
                parsed.path or "/",
                urlencode(query),
                parsed.fragment,
            )
        )

    @staticmethod
    def _renewal_tariff_key(sub: Subscription) -> str:
        provider = str(getattr(sub, "provider", "") or "").strip().lower()
        status = str(getattr(sub, "status_from_panel", "") or "").strip().upper()
        if provider == "trial" or status == "TRIAL":
            return ""
        return str(getattr(sub, "tariff_key", "") or "").strip()

    @staticmethod
    def _telegram_chat_id(user: User | None, fallback_user_id: int | None) -> int | None:
        del fallback_user_id
        try:
            chat_id = int(getattr(user, "telegram_id", None) or 0)
        except (TypeError, ValueError):
            return None
        return chat_id if chat_id > 0 else None

    @classmethod
    def _telegram_recipient_available(
        cls,
        user: User | None,
        fallback_user_id: int | None,
    ) -> bool:
        if cls._telegram_chat_id(user, fallback_user_id) is None:
            return False
        if user is None:
            return False
        status = normalize_telegram_notification_status(
            getattr(user, "telegram_notifications_status", None)
        )
        return status not in {
            TELEGRAM_NOTIFICATIONS_NEEDS_START,
            TELEGRAM_NOTIFICATIONS_BLOCKED,
        }

    @staticmethod
    def _as_utc(value: datetime | None) -> datetime | None:
        if value is None:
            return None
        if value.tzinfo is None:
            return value.replace(tzinfo=UTC)
        return value.astimezone(UTC)
