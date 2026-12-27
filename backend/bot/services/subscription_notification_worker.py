import asyncio
import contextlib
import logging
import time
from datetime import UTC, datetime, timedelta

from aiogram import Bot
from aiogram.types import InlineKeyboardMarkup
from aiogram.utils.text_decorations import html_decoration as hd
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload, sessionmaker

from bot.infra import events
from bot.infra.event_payloads import SubscriptionExpiredPayload, SubscriptionLapsedPayload
from bot.infra.redis import redis_lock
from bot.keyboards.inline.user_keyboards import (
    get_autorenew_cancel_keyboard,
    get_subscribe_only_markup,
)
from bot.middlewares.i18n import JsonI18n
from bot.services.message_audit import log_user_message_delivery
from bot.services.panel_activity import record_subscription_panel_activity
from bot.services.panel_api_service import PanelApiService
from bot.services.panel_user_snapshot import load_panel_users_by_reference
from bot.services.subscription_lifecycle_notifications import (
    SubscriptionLifecycleNotificationService,
    SubscriptionNotificationStage,
    autorenew_48h_stage,
    subscription_auto_renew_supported,
)
from bot.services.subscription_service_impl.core import SubscriptionService
from bot.services.telegram_notifications import (
    TELEGRAM_NOTIFICATIONS_BLOCKED,
    TELEGRAM_NOTIFICATIONS_ENABLED,
    TELEGRAM_NOTIFICATIONS_NEEDS_START,
    mark_telegram_notifications_status,
    normalize_telegram_notification_status,
    telegram_notification_status_from_error,
)
from bot.services.user_email_notifications import send_user_notification_email
from bot.services.user_notification_policy import (
    UserNotificationCategory,
    user_notification_delivery_plan,
)
from config.settings import Settings
from db.advisory_locks import (
    acquire_subscription_background_sync_lock,
)
from db.dal import subscription_dal
from db.models import Subscription

logger = logging.getLogger(__name__)

SUBSCRIPTION_NOTIFICATION_LOCK = "subscription-notification-worker"
DEFAULT_SUBSCRIPTION_NOTIFICATION_TICK_SECONDS = 300
EXPIRED_NOTIFICATION_WINDOW = timedelta(hours=24)
EXPIRED_AFTER_NOTIFICATION_WINDOW = timedelta(hours=48)


class SubscriptionNotificationWorker:
    def __init__(
        self,
        settings: Settings,
        session_factory: sessionmaker,
        bot: Bot | None,
        i18n: JsonI18n,
        panel_service: PanelApiService,
        subscription_service: SubscriptionService,
    ) -> None:
        self.settings = settings
        self.session_factory = session_factory
        self.bot = bot
        self.i18n = i18n
        self.panel_service = panel_service
        self.subscription_service = subscription_service
        self.lifecycle_notifications = SubscriptionLifecycleNotificationService(
            settings,
            bot,
            i18n,
        )
        self._stopped = asyncio.Event()

    async def run(self) -> None:
        while not self._stopped.is_set():
            try:
                async with redis_lock(
                    self.settings,
                    SUBSCRIPTION_NOTIFICATION_LOCK,
                    ttl_seconds=max(60, self._tick_seconds() - 10),
                ) as acquired:
                    if not acquired:
                        logger.info(
                            "SubscriptionNotificationWorker tick skipped: Redis lock is held"
                        )
                    else:
                        started = time.monotonic()
                        async with self.session_factory() as session:
                            await self.expiry_tick(session)
                            await self.trial_traffic_tick(session)
                            await session.commit()
                        logger.info(
                            "metric worker_tick_duration_seconds=%.3f "
                            "worker=subscription_notification",
                            time.monotonic() - started,
                        )
            except Exception:
                logger.exception("SubscriptionNotificationWorker tick failed")
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(self._stopped.wait(), timeout=self._tick_seconds())

    def stop(self) -> None:
        self._stopped.set()

    def _tick_seconds(self) -> int:
        return int(
            getattr(
                self.settings,
                "SUBSCRIPTION_NOTIFICATION_WORKER_TICK_SECONDS",
                DEFAULT_SUBSCRIPTION_NOTIFICATION_TICK_SECONDS,
            )
            or DEFAULT_SUBSCRIPTION_NOTIFICATION_TICK_SECONDS
        )

    async def expiry_tick(self, session: AsyncSession) -> None:
        delivery_enabled = bool(
            getattr(self.settings, "SUBSCRIPTION_NOTIFICATIONS_ENABLED", True)
            or getattr(self.settings, "SUBSCRIPTION_EMAIL_NOTIFICATIONS_ENABLED", True)
        )
        now = datetime.now(UTC)
        lower = now - EXPIRED_AFTER_NOTIFICATION_WINDOW
        upper = now + self._max_before_window()
        result = await session.execute(
            select(Subscription)
            .where(
                Subscription.skip_notifications == False,
                Subscription.suspended_at.is_(None),
                Subscription.end_date >= lower,
                Subscription.end_date <= upper,
            )
            .options(selectinload(Subscription.user))
            .order_by(Subscription.end_date.asc())
        )
        subs = result.scalars().all()
        latest_active = await subscription_dal.get_latest_active_end_dates(
            session,
            {getattr(sub, "user_id", None) for sub in subs},
            now=now,
        )
        if isinstance(getattr(session, "info", None), dict):
            await subscription_dal.preload_notification_history(session, subs)
            await session.commit()
        for sub in subs:
            delivery_stage = self.stage_for_subscription(sub, now)
            event_stage = self.stage_for_subscription(
                sub,
                now,
                respect_delivery_flags=False,
            )
            stage_for_log = delivery_stage or event_stage
            if stage_for_log is None:
                continue
            # A renewal can land in a separate subscription row (e.g. the panel
            # user was recreated, or the old row was deactivated). The stale,
            # expired row would otherwise keep nagging the user with
            # expired/expiring notices even though they are already covered.
            if self._superseded_by_active_subscription(sub, latest_active, now):
                logger.info(
                    "Skipping %s notification for subscription %s: user %s is already "
                    "covered by a newer active subscription.",
                    stage_for_log.key,
                    getattr(sub, "subscription_id", None),
                    getattr(sub, "user_id", None),
                )
                continue
            sent = False
            if event_stage is not None:
                sent = await self._emit_expiry_event_once(session, sub, event_stage, now)
            if delivery_enabled and delivery_stage is not None:
                delivery_stage, markup = self._delivery_for(sub, delivery_stage)
                delivery = await self.lifecycle_notifications.send_stage(
                    session,
                    sub,
                    delivery_stage,
                    telegram_markup=markup,
                    sent_at=now,
                )
                sent = sent or delivery.any_sent
            if sent:
                # Keep the marks of what already went out: a later failure or a
                # restart in this pass must not roll them back and resend it.
                await session.commit()

    def _delivery_for(
        self,
        sub: Subscription,
        stage: SubscriptionNotificationStage,
    ) -> tuple[SubscriptionNotificationStage, InlineKeyboardMarkup | None]:
        """Use the panel webhook's auto-renew notice, so a user gets one 48-hour message."""
        if stage.key != "before_2d" or not bool(getattr(sub, "auto_renew_enabled", False)):
            return stage, None
        if not subscription_auto_renew_supported(self.subscription_service, sub):
            return stage, None
        user = getattr(sub, "user", None)
        lang = getattr(user, "language_code", None) or self.settings.DEFAULT_LANGUAGE
        return autorenew_48h_stage(), get_autorenew_cancel_keyboard(lang, self.i18n)

    def _superseded_by_active_subscription(
        self,
        sub: Subscription,
        latest_active: dict,
        now: datetime,
    ) -> bool:
        covered_until = latest_active.get(getattr(sub, "user_id", None))
        if covered_until is None:
            return False
        covered_until = self._as_utc(covered_until)
        sub_end = self._as_utc(getattr(sub, "end_date", None))
        # The subscription is superseded only when another active subscription
        # extends coverage beyond this row's own end date. Comparing against the
        # row's own end date (rather than just "any active sub exists") keeps the
        # legitimate "ending soon" reminder for the user's single live row.
        threshold = sub_end if sub_end is not None else now
        return covered_until is not None and covered_until > threshold

    def _should_suppress_early_expiry_stage(
        self,
        sub: Subscription,
        end_date: datetime,
    ) -> bool:
        if not bool(getattr(sub, "suppress_early_expiry_notifications", False)):
            return False

        max_before_window = self._max_before_window()
        if max_before_window <= timedelta(0):
            return False

        start_date = self._as_utc(getattr(sub, "start_date", None))
        if start_date is not None and end_date > start_date:
            # Keep the suppression only when the whole grant is shorter than
            # the early reminder window. Once a trial/bonus row is extended
            # into a normal-length subscription, the worker becomes the safety
            # net for 3d/2d/1d reminders.
            return (end_date - start_date) <= max_before_window + timedelta(hours=1)

        duration_months = getattr(sub, "duration_months", None)
        try:
            if duration_months is not None and int(duration_months) > 0:
                return False
        except (TypeError, ValueError):
            pass

        tariff_key = str(getattr(sub, "tariff_key", "") or "").strip()
        if tariff_key:
            return False

        provider = str(getattr(sub, "provider", "") or "").strip().lower()
        status = str(getattr(sub, "status_from_panel", "") or "").strip().upper()
        if provider == "trial" or status in {"TRIAL", "ACTIVE_BONUS"}:
            return True

        try:
            return duration_months is not None and int(duration_months) == 0
        except (TypeError, ValueError):
            return False

    def stage_for_subscription(
        self,
        sub: Subscription,
        now: datetime,
        *,
        respect_delivery_flags: bool = True,
    ) -> SubscriptionNotificationStage | None:
        end_date = self._as_utc(getattr(sub, "end_date", None))
        if end_date is None:
            return None

        seconds_left = (end_date - now).total_seconds()
        if seconds_left > 0:
            hours_before = int(getattr(self.settings, "SUBSCRIPTION_NOTIFY_HOURS_BEFORE", 0) or 0)
            if 0 < hours_before <= 23 and seconds_left <= hours_before * 3600:
                return SubscriptionNotificationStage(
                    key=f"before_{hours_before}h",
                    message_key="subscription_hours_notification",
                    hours_before=hours_before,
                )

            # Trial and registration/referral-bonus subscriptions can be very
            # short, so a multi-day reminder would fire almost immediately.
            # Treat the flag as a guard for short periods only; long or later
            # extended rows must still get the local fallback reminders when
            # panel webhooks are delayed or missing.
            if self._should_suppress_early_expiry_stage(sub, end_date):
                return None

            days_before_limit = max(
                0,
                int(getattr(self.settings, "SUBSCRIPTION_NOTIFY_DAYS_BEFORE", 0) or 0),
            )
            day_stages = (
                (1, "subscription_24h_notification"),
                (2, "subscription_48h_notification"),
                (3, "subscription_72h_notification"),
            )
            for days_before, message_key in day_stages:
                if days_before > days_before_limit:
                    continue
                paid_days = getattr(sub, "duration_days", None)
                if isinstance(paid_days, int) and paid_days > 0 and days_before >= paid_days:
                    continue
                if seconds_left <= days_before * 24 * 3600:
                    return SubscriptionNotificationStage(
                        key=f"before_{days_before}d",
                        message_key=message_key,
                        days_left=days_before,
                    )
            return None

        expired_for = now - end_date
        if (
            not respect_delivery_flags
            or getattr(self.settings, "SUBSCRIPTION_NOTIFY_ON_EXPIRE", True)
        ) and expired_for <= EXPIRED_NOTIFICATION_WINDOW:
            return SubscriptionNotificationStage(
                key="expired",
                message_key="subscription_expired_notification",
                days_left=0,
            )
        if (
            not respect_delivery_flags
            or getattr(self.settings, "SUBSCRIPTION_NOTIFY_AFTER_EXPIRE", True)
        ) and EXPIRED_NOTIFICATION_WINDOW < expired_for <= EXPIRED_AFTER_NOTIFICATION_WINDOW:
            return SubscriptionNotificationStage(
                key="expired_24h_after",
                message_key="subscription_expired_yesterday_notification",
                days_left=0,
            )
        return None

    async def _emit_expiry_event_once(
        self,
        session: AsyncSession,
        sub: Subscription,
        stage: SubscriptionNotificationStage,
        sent_at: datetime,
    ) -> bool:
        if stage.key not in {"expired", "expired_24h_after"}:
            return False
        subscription_id = getattr(sub, "subscription_id", None)
        if subscription_id is None:
            return False
        notification_key = f"{stage.key}:event"
        if await subscription_dal.has_subscription_notification(
            session,
            int(subscription_id),
            notification_key,
        ):
            return False
        await subscription_dal.record_subscription_notification(
            session,
            int(subscription_id),
            notification_key,
            sent_at=sent_at,
        )
        payload_cls = (
            SubscriptionExpiredPayload if stage.key == "expired" else SubscriptionLapsedPayload
        )
        await events.emit_model(
            payload_cls(
                user_id=int(getattr(sub, "user_id", 0) or 0),
                subscription_id=subscription_id,
                tariff_key=getattr(sub, "tariff_key", None),
                end_date=self._as_utc(getattr(sub, "end_date", None)),
            )
        )
        return True

    async def trial_traffic_tick(self, session: AsyncSession) -> None:
        if not (
            getattr(self.settings, "USER_NOTIFICATION_TRAFFIC_TELEGRAM_ENABLED", True)
            or getattr(self.settings, "USER_NOTIFICATION_TRAFFIC_EMAIL_ENABLED", True)
        ):
            return
        now = datetime.now(UTC)
        result = await session.execute(
            select(Subscription)
            .where(
                Subscription.skip_notifications == False,
                Subscription.is_active == True,
                Subscription.suspended_at.is_(None),
                Subscription.end_date > now,
                Subscription.traffic_limit_bytes.is_not(None),
                Subscription.traffic_limit_bytes > 0,
                # The tariff worker warns subscriptions with a tariff about their
                # traffic; a bonus with a tariff would otherwise get both notices.
                Subscription.tariff_key.is_(None),
                or_(
                    Subscription.provider == "trial",
                    Subscription.status_from_panel == "TRIAL",
                    Subscription.duration_months == 0,
                    Subscription.duration_days.is_(None),
                ),
            )
            .options(selectinload(Subscription.user))
            .order_by(Subscription.end_date.asc())
        )
        subscriptions = list(result.scalars().all())
        references = [
            str(getattr(sub, "panel_user_uuid", "") or "").strip() for sub in subscriptions
        ]
        if isinstance(getattr(session, "info", None), dict):
            await subscription_dal.preload_notification_history(session, subscriptions)
            await session.commit()
        panel_snapshot = await load_panel_users_by_reference(
            self.panel_service,
            references,
            threshold=50,
            concurrency=10,
        )
        # Serialize only short batches of local writes after panel I/O.
        for start in range(0, len(subscriptions), 100):
            writing = False
            for sub in subscriptions[start : start + 100]:
                panel_reference = str(getattr(sub, "panel_user_uuid", "") or "").strip()
                panel_data = panel_snapshot.users_by_reference.get(panel_reference)
                if not panel_data:
                    continue
                if not writing:
                    await acquire_subscription_background_sync_lock(session)
                    writing = True
                await record_subscription_panel_activity(session, sub, panel_data)
                panel_used, panel_limit, _ = (
                    self.subscription_service._extract_panel_traffic_details(panel_data)
                )
                if panel_used is not None:
                    sub.traffic_used_bytes = int(panel_used)
                if panel_limit is not None:
                    sub.traffic_limit_bytes = int(panel_limit)
                panel_status = str(panel_data.get("status") or "").upper()
                if panel_status:
                    sub.status_from_panel = panel_status
            if writing:
                await session.commit()
        for sub in subscriptions:
            legacy_sent = await subscription_dal.has_subscription_notification(
                session,
                sub.subscription_id,
                "trial_traffic_depleted",
            )
            telegram_done = legacy_sent or await subscription_dal.has_subscription_notification(
                session,
                sub.subscription_id,
                "trial_traffic_depleted:telegram",
            )
            email_done = await subscription_dal.has_subscription_notification(
                session,
                sub.subscription_id,
                "trial_traffic_depleted:email",
            )
            if telegram_done and email_done:
                continue

            used = int(getattr(sub, "traffic_used_bytes", 0) or 0)
            limit = int(getattr(sub, "traffic_limit_bytes", 0) or 0)
            if limit <= 0 or used < limit:
                continue
            delivery = await self._send_trial_traffic_depleted(
                session,
                sub,
                used=used,
                limit=limit,
                send_telegram=not telegram_done,
                send_email=not email_done,
            )
            if not delivery["telegram"] and not delivery["email"]:
                continue
            if delivery["telegram"]:
                await subscription_dal.record_subscription_notification(
                    session,
                    sub.subscription_id,
                    "trial_traffic_depleted:telegram",
                    sent_at=now,
                )
            if delivery["email"]:
                await subscription_dal.record_subscription_notification(
                    session,
                    sub.subscription_id,
                    "trial_traffic_depleted:email",
                    sent_at=now,
                )
            await session.commit()

    async def _send_trial_traffic_depleted(
        self,
        session: AsyncSession,
        sub: Subscription,
        *,
        used: int,
        limit: int,
        send_telegram: bool = True,
        send_email: bool = True,
    ) -> dict[str, bool]:
        user_id = int(getattr(sub, "user_id", 0) or 0)
        user = getattr(sub, "user", None)
        lang = getattr(user, "language_code", None) or self.settings.DEFAULT_LANGUAGE
        translate = lambda k, **kw: self.i18n.gettext(lang, k, **kw)
        remaining = max(0, limit - used)
        message_text = translate(
            "trial_traffic_depleted_notification",
            used=hd.quote(self._fmt_bytes(used)),
            remaining=hd.quote(self._fmt_bytes(remaining)),
            limit_total=hd.quote(self._fmt_bytes(limit)),
        )
        telegram_sent = False
        email_sent = False
        telegram_chat_id = int(getattr(user, "telegram_id", 0) or 0)
        telegram_status = normalize_telegram_notification_status(
            getattr(user, "telegram_notifications_status", None)
        )
        can_try_telegram = telegram_status not in {
            TELEGRAM_NOTIFICATIONS_NEEDS_START,
            TELEGRAM_NOTIFICATIONS_BLOCKED,
        }
        plan = user_notification_delivery_plan(
            self.settings,
            UserNotificationCategory.TRAFFIC,
            user,
            telegram_available=telegram_chat_id > 0 and can_try_telegram,
        )
        delivery_observed_at = datetime.now(UTC)
        if send_telegram and plan.telegram and self.bot is not None:
            try:
                await self.bot.send_message(
                    telegram_chat_id,
                    message_text,
                    reply_markup=get_subscribe_only_markup(lang, self.i18n, self.settings),
                    parse_mode="HTML",
                )
                telegram_sent = True
                await log_user_message_delivery(
                    session,
                    target_user_id=user_id,
                    event_type="telegram_traffic_warning_sent",
                    channel="telegram",
                    recipient=str(telegram_chat_id),
                    content=(
                        "kind=trial warning_key=trial_traffic_depleted "
                        f"used_bytes={used} limit_bytes={limit}"
                    ),
                )
            except Exception as exc:
                status = telegram_notification_status_from_error(exc)
                if status and user and user_id:
                    await mark_telegram_notifications_status(
                        session,
                        user_id,
                        status,
                        checked_at=delivery_observed_at,
                        telegram_id=telegram_chat_id,
                    )
                logger.exception(
                    "Failed to send trial traffic depleted warning to user %s",
                    telegram_chat_id,
                )
            else:
                if user and telegram_status != TELEGRAM_NOTIFICATIONS_ENABLED and user_id:
                    await mark_telegram_notifications_status(
                        session,
                        user_id,
                        TELEGRAM_NOTIFICATIONS_ENABLED,
                        telegram_id=telegram_chat_id,
                        checked_at=delivery_observed_at,
                    )
        if send_email and plan.email and user:
            email_sent = await send_user_notification_email(
                settings=self.settings,
                i18n=self.i18n,
                user=user,
                subject_key="email_trial_traffic_depleted_subject",
                message_text=message_text,
                dashboard_url=(getattr(self.settings, "SUBSCRIPTION_MINI_APP_URL", "") or None),
                session=session,
                audit_event_type="email_traffic_warning_sent",
                audit_content=(
                    "kind=trial warning_key=trial_traffic_depleted "
                    f"used_bytes={used} limit_bytes={limit}"
                ),
            )
        return {"telegram": telegram_sent, "email": email_sent}

    def _max_before_window(self) -> timedelta:
        days_before = max(0, int(getattr(self.settings, "SUBSCRIPTION_NOTIFY_DAYS_BEFORE", 0) or 0))
        hours_before = max(
            0,
            int(getattr(self.settings, "SUBSCRIPTION_NOTIFY_HOURS_BEFORE", 0) or 0),
        )
        return max(timedelta(days=min(days_before, 3)), timedelta(hours=hours_before))

    @staticmethod
    def _as_utc(value: datetime | None) -> datetime | None:
        if value is None:
            return None
        if value.tzinfo is None:
            return value.replace(tzinfo=UTC)
        return value.astimezone(UTC)

    @staticmethod
    def _fmt_bytes(value: int) -> str:
        size = float(max(0, int(value or 0)))
        for unit in ("B", "KB", "MB", "GB", "TB"):
            if size < 1024 or unit == "TB":
                return f"{size:.1f} {unit}" if unit != "B" else f"{int(size)} B"
            size /= 1024
        return f"{size:.1f} TB"
