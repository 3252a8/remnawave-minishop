import asyncio
import contextlib
import logging
import time
from collections import OrderedDict
from collections.abc import Awaitable, Callable
from datetime import datetime
from inspect import iscoroutine
from types import SimpleNamespace
from typing import TYPE_CHECKING, Any

from aiogram import Bot
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, WebAppInfo
from aiogram.utils.text_decorations import html_decoration as hd
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import sessionmaker

from bot.infra.performance import performance_operation
from bot.infra.redis import redis_lock
from bot.middlewares.i18n import JsonI18n
from bot.services.message_audit import log_user_message_delivery
from bot.services.notification_channels import (
    occurrence_id_for,
    plaintext_for_push,
    push_provider_available,
)
from bot.services.panel_api_service import PanelApiService
from bot.services.subscription_service_impl.core import SubscriptionService
from bot.services.tariff_worker_shared import deliver_warning_push_only, warning_period_identity
from bot.services.user_email_notifications import send_user_notification_email
from bot.services.user_notification_policy import (
    UserNotificationCategory,
    resolve_user_notification_delivery_plan,
    telegram_recipient,
)
from bot.utils.mini_app_url import subscription_mini_app_topup_url
from bot.utils.traffic_reset import (
    advance_traffic_reset,
    first_panel_datetime,
    format_traffic_reset_date,
    next_traffic_reset_after,
    panel_next_traffic_reset_at,
    parse_panel_datetime,
)
from config.settings import Settings
from config.traffic_strategy import normalize_traffic_limit_strategy
from db.advisory_locks import acquire_subscription_background_sync_lock
from db.dal import user_dal
from db.models import Subscription

from .tariff_worker_premium_batches import (
    PremiumConnectionDropPlan,
    TariffSquadMutationPlan,
)
from .tariff_worker_shared import PanelLimitPatchState

logger = logging.getLogger(__name__)

PREMIUM_WARNING_LEVEL_OFFSET = 1000
# Single warning per premium billing period when usage reached or exceeded the quota.
PREMIUM_WARNING_DEPLETED_LEVEL = PREMIUM_WARNING_LEVEL_OFFSET + 100

# Process active subscriptions in chunks and prefetch panel data concurrently
# to avoid an N+1 serial chain to the Remnawave panel each tick.
TARIFF_WORKER_BATCH_SIZE = 50
TARIFF_WORKER_PANEL_CONCURRENCY = 10
TARIFF_WORKER_BULK_PANEL_FETCH_THRESHOLD = 50
TARIFF_WORKER_SQUAD_CONFIRMATION_CACHE_TTL_SECONDS = 900
TARIFF_WORKER_DB_RETRY_ATTEMPTS = 3
TARIFF_WORKER_DB_RETRY_BASE_SLEEP_SECONDS = 0.5
POSTGRES_RETRYABLE_SQLSTATES = {"40001", "40P01"}
POSTGRES_RETRYABLE_ERROR_NAMES = {"DeadlockDetectedError", "SerializationError"}


class _TrialPremiumTariff:
    key = "trial"
    billing_model = "trial"
    premium_topup_packages = None
    hwid_device_limit = None

    def __init__(
        self,
        *,
        squad_uuids: list[str],
        premium_squad_uuids: list[str],
        premium_monthly_bytes: int,
        traffic_limit_strategy: str,
    ) -> None:
        self.squad_uuids = list(squad_uuids)
        self.premium_squad_uuids = list(premium_squad_uuids)
        self._premium_monthly_bytes = int(premium_monthly_bytes or 0)
        self.traffic_limit_strategy = normalize_traffic_limit_strategy(
            traffic_limit_strategy,
            default="NO_RESET",
        )

    @property
    def premium_monthly_bytes(self) -> int:
        return self._premium_monthly_bytes

    def has_premium_squad_limit(self) -> bool:
        return bool(self.premium_squad_uuids and self.premium_monthly_bytes > 0)

    def name(self, _lang: str, _fallback: str = "ru") -> str:
        return "Trial"

    def description(self, _lang: str, _fallback: str = "ru") -> str:
        return ""

    def premium_name(self, _lang: str, _fallback: str = "ru") -> str:
        return "Premium servers"


class TariffWorkerCoreMixin:
    REGULAR_RESET_NOTICE_LEVEL = -100
    PREMIUM_RESET_NOTICE_LEVEL = -200

    if TYPE_CHECKING:

        def _fmt_bytes(self, value: int) -> str: ...
        async def traffic_period_tick(self, session: AsyncSession) -> None: ...
        async def panel_tariff_tag_cleanup_tick(self, session: AsyncSession) -> None: ...
        async def legacy_throttle_recovery_tick(self, session: AsyncSession) -> None: ...
        async def premium_fast_tick(self, session: AsyncSession) -> None: ...
        def premium_fast_tick_seconds(self) -> int: ...

    def __init__(
        self,
        settings: Settings,
        session_factory: sessionmaker,
        panel_service: PanelApiService,
        subscription_service: SubscriptionService,
        bot: Bot | None = None,
        i18n: JsonI18n | None = None,
    ):
        self.settings = settings
        self.session_factory = session_factory
        self.panel_service = panel_service
        self.subscription_service = subscription_service
        self.bot = bot
        self.i18n = i18n
        self._stopped = asyncio.Event()
        self._premium_nodes_cache: dict[tuple[str, ...], dict[str, Any]] = {}
        self._premium_node_names: dict[str, str] = {}
        self._premium_leak_usage: dict[int, dict[str, int]] = {}
        self._premium_drop_connections_at: dict[int, float] = {}
        self._panel_limit_patches: dict[str, PanelLimitPatchState] = {}
        self._premium_node_usage_tick_cache: dict[
            tuple[str, str, str],
            dict[str, dict[Any, int]] | None,
        ] = {}
        self._premium_usage_batch_tick_cache: dict[Any, Any] = OrderedDict()
        self._premium_usage_snapshot_cache: dict[Any, Any] = OrderedDict()
        self._premium_usage_completion_tick: dict[tuple[tuple[str, ...], str, str], bool] = {}
        self._premium_usage_user_limit_hint = 0
        self._premium_squad_match_cache: dict[tuple[str, tuple[str, ...]], float] = {}
        self._premium_batching_active = False
        self._premium_squad_mutations: list[TariffSquadMutationPlan] = []
        self._premium_connection_drops: list[PremiumConnectionDropPlan] = []

    async def _user_lang(self, session: AsyncSession, user_id: int) -> str:
        try:
            row = await user_dal.get_user_by_id(session, user_id)
            if row and getattr(row, "language_code", None):
                code = str(row.language_code or "").strip()
                if code:
                    return code
        except Exception:
            logger.exception("TariffTrafficWorker: failed to load user language for %s", user_id)
        return str(self.settings.DEFAULT_LANGUAGE)

    def _period_tariff_traffic_strategy(self, tariff: Any | None = None) -> str:
        strategy_getter = getattr(
            self.subscription_service,
            "_period_tariff_traffic_strategy",
            None,
        )
        if callable(strategy_getter):
            return str(strategy_getter(tariff))
        configured_strategy = getattr(tariff, "traffic_limit_strategy", None)
        return normalize_traffic_limit_strategy(
            configured_strategy or getattr(self.settings, "USER_TRAFFIC_STRATEGY", "MONTH"),
            default="MONTH",
        )

    def _premium_traffic_strategy_for_subscription(
        self,
        sub: Any | None,
        *,
        panel_user_data: dict[str, Any] | None = None,
        tariff: Any | None = None,
    ) -> str:
        strategy_getter = getattr(
            self.subscription_service,
            "_premium_traffic_strategy_for_subscription",
            None,
        )
        if callable(strategy_getter):
            return str(
                strategy_getter(
                    sub,
                    panel_user_data=panel_user_data,
                    tariff=tariff,
                )
            )
        return self._period_tariff_traffic_strategy(None)

    def _usage_placeholders(self, used_bytes: int, limit_bytes: int) -> dict:
        """Formatted traffic stats for warning messages (HTML-safe quoted)."""
        used_b = max(0, int(used_bytes or 0))
        lim_b = max(0, int(limit_bytes or 0))
        remaining_b = max(0, lim_b - used_b)
        return {
            "used": hd.quote(self._fmt_bytes(used_b)),
            "remaining": hd.quote(self._fmt_bytes(remaining_b)),
            "available": hd.quote(self._fmt_bytes(remaining_b)),
            "limit_total": hd.quote(self._fmt_bytes(lim_b)),
        }

    def _traffic_next_reset_note(
        self,
        translate: Callable[..., str],
        *,
        kind: str,
        period_start_at: datetime | None,
        reset_available_bytes: int,
        user_lang: str,
        next_reset_at: datetime | None = None,
        traffic_strategy: str | None = None,
    ) -> str:
        reset_at = next_reset_at
        if reset_at is None:
            reset_at = next_traffic_reset_after(
                period_start_at,
                traffic_strategy or self._period_tariff_traffic_strategy(),
            )
        if reset_at is None:
            return ""
        key = (
            "traffic_warning_premium_next_reset_note"
            if str(kind or "").lower() == "premium"
            else "traffic_warning_regular_next_reset_note"
        )
        return str(
            translate(
                key,
                reset_date=hd.quote(self._format_traffic_reset_date(reset_at, user_lang)),
                reset_available=hd.quote(self._fmt_bytes(max(0, int(reset_available_bytes or 0)))),
            )
        )

    def _panel_next_traffic_reset_at(
        self,
        panel_user_data: dict[str, Any] | None,
        *,
        now: datetime | None = None,
        fallback_strategy: str | None = None,
    ) -> datetime | None:
        return panel_next_traffic_reset_at(
            panel_user_data,
            fallback_strategy=fallback_strategy or self._period_tariff_traffic_strategy(),
            now=now,
        )

    @staticmethod
    def _first_panel_datetime(
        payload: dict[str, Any],
        keys: tuple[str, ...],
    ) -> datetime | None:
        return first_panel_datetime(payload, keys)

    @staticmethod
    def _parse_panel_datetime(value: Any) -> datetime | None:
        return parse_panel_datetime(value)

    def _next_traffic_reset_after(
        self,
        period_start_at: datetime | None,
        strategy: str,
        *,
        now: datetime | None = None,
    ) -> datetime | None:
        normalized_strategy = normalize_traffic_limit_strategy(strategy, default="MONTH")
        reset_at = next_traffic_reset_after(period_start_at, normalized_strategy, now=now)
        if reset_at is None and period_start_at is not None and normalized_strategy != "NO_RESET":
            logger.warning(
                "TariffTrafficWorker: failed to derive next traffic reset from anchor=%s "
                "strategy=%s",
                period_start_at.isoformat(),
                normalized_strategy,
            )
        return reset_at

    @staticmethod
    def _advance_traffic_reset(value: datetime, strategy: str) -> datetime:
        return advance_traffic_reset(value, strategy)

    @staticmethod
    def _format_traffic_reset_date(value: datetime, user_lang: str) -> str:
        return format_traffic_reset_date(value, user_lang)

    def _traffic_notice_channels_available(self) -> bool:
        return (
            bool(self.bot)
            or bool(getattr(self.settings, "email_auth_configured", False))
            or push_provider_available(self.settings)
        )

    def _first_traffic_warning_threshold_ratio(self) -> float:
        levels = [100]
        for raw_level in getattr(self.settings, "tariff_traffic_warning_levels", [85, 90, 95]):
            try:
                level = int(raw_level)
            except (TypeError, ValueError):
                continue
            if level >= 0:
                levels.append(level)
        return min(levels) / 100

    def _traffic_reset_notice_is_reassuring(self, used_bytes: int, limit_bytes: int) -> bool:
        limit = int(limit_bytes or 0)
        if limit <= 0:
            return False
        ratio = max(0, int(used_bytes or 0)) / limit
        return ratio < self._first_traffic_warning_threshold_ratio()

    @staticmethod
    def _reset_push_occurrence_id(
        subscription_id: int,
        warning_key: str,
        period: str | None = None,
    ) -> str:
        """Stable push occurrence identity for one traffic reset notice."""

        return occurrence_id_for("traffic-reset", subscription_id, warning_key, period)

    async def _send_traffic_reset_notice(
        self,
        session: AsyncSession,
        *,
        sub: Subscription,
        subject_key: str,
        message_text: str,
        kind: str,
        warning_key: str,
        audit_content: str,
        period_start_at: datetime | None = None,
    ) -> None:
        user_id = int(getattr(sub, "user_id", 0) or 0)
        if user_id == 0:
            return
        if not self._traffic_notice_channels_available():
            return
        try:
            user = await user_dal.get_user_by_id(session, user_id)
        except Exception:
            logger.exception(
                "TariffTrafficWorker: failed to load user %s for reset notification",
                user_id,
            )
            return
        if iscoroutine(user):
            user.close()
            user = None
        if not user:
            user = SimpleNamespace(
                user_id=user_id,
                telegram_id=None,
                email=None,
                telegram_notifications_status="unknown",
            )
        user_lang = str(getattr(user, "language_code", "") or "").strip() or str(
            self.settings.DEFAULT_LANGUAGE or "ru"
        )
        chat_id = telegram_recipient(user, user_id)
        plan = await resolve_user_notification_delivery_plan(
            self.settings,
            UserNotificationCategory.TRAFFIC,
            user,
            telegram_available=self.bot is not None and chat_id is not None,
        )

        if plan.telegram and self.bot and chat_id is not None:
            try:
                await self.bot.send_message(
                    chat_id,
                    message_text,
                    parse_mode="HTML",
                )
                await log_user_message_delivery(
                    session,
                    target_user_id=user_id,
                    event_type="telegram_traffic_reset_notice_sent",
                    channel="telegram",
                    recipient=str(chat_id),
                    content=audit_content,
                )
            except Exception:
                logger.exception(
                    "Failed to send %s traffic reset notice to user %s",
                    kind,
                    user_id,
                )

        if plan.email:
            dashboard_url = str(
                getattr(self.settings, "SUBSCRIPTION_MINI_APP_URL", "") or ""
            ).strip()
            await send_user_notification_email(
                settings=self.settings,
                i18n=self.i18n,
                user=user,
                subject_key=subject_key,
                message_text=message_text,
                dashboard_url=dashboard_url or None,
                session=session,
                audit_event_type="email_traffic_reset_notice_sent",
                audit_content=(
                    f"{audit_content} subject_key={subject_key} warning_key={warning_key}"
                ),
            )

        if plan.push:
            push_title: str | None = None
            if self.i18n is not None:
                try:
                    push_title = str(self.i18n.gettext(user_lang, subject_key))
                except Exception:
                    logger.exception(
                        "TariffTrafficWorker: failed to translate reset notice title for user %s",
                        user_id,
                    )
                    push_title = None
            await deliver_warning_push_only(
                session,
                settings=self.settings,
                user=user,
                user_id=user_id,
                subscription_id=int(getattr(sub, "subscription_id", 0) or 0),
                text=plaintext_for_push(message_text),
                audit_content=audit_content,
                audit_logger=log_user_message_delivery,
                warning_key=warning_key,
                level=None,
                kind=kind,
                push_title=push_title,
                event_type="push_traffic_reset_notice_sent",
                occurrence_id=self._reset_push_occurrence_id(
                    int(getattr(sub, "subscription_id", 0) or 0),
                    warning_key,
                    warning_period_identity(period_start_at),
                ),
                allowed_namespaces=plan.push_namespaces,
                enforce_category_selection=False,
                logger=logger,
            )

    def _traffic_topup_markup(self, user_lang: str, kind: str) -> InlineKeyboardMarkup | None:
        if not self.bot:
            return None

        def translate(key: str, **kwargs: Any) -> str:
            if self.i18n:
                return str(self.i18n.gettext(user_lang, key, **kwargs))
            return key

        normalized = "premium" if str(kind or "").lower() == "premium" else "regular"
        url = subscription_mini_app_topup_url(self.settings, normalized)
        if normalized == "premium":
            label_key = "traffic_warn_btn_topup_webapp_premium"
            fallback_key = "traffic_warn_btn_topup_premium"
        else:
            label_key = "traffic_warn_btn_topup_webapp_regular"
            fallback_key = "traffic_warn_btn_topup_regular"
        # Mini App inside Telegram when SUBSCRIPTION_MINI_APP_URL is configured.
        if url:
            button = InlineKeyboardButton(text=translate(label_key), web_app=WebAppInfo(url=url))
        else:
            button = InlineKeyboardButton(
                text=translate(fallback_key),
                callback_data="tariff_topup:list",
            )
        return InlineKeyboardMarkup(inline_keyboard=[[button]])

    async def _send_traffic_warning_email(
        self,
        session: AsyncSession,
        *,
        user_id: int,
        subject_key: str,
        message_text: str,
        kind: str,
        warning_key: str,
        audit_content: str,
    ) -> None:
        try:
            user = await user_dal.get_user_by_id(session, user_id)
        except Exception:
            logger.exception("TariffTrafficWorker: failed to load user %s for email", user_id)
            return
        if not user:
            return
        await send_user_notification_email(
            settings=self.settings,
            i18n=self.i18n,
            user=user,
            subject_key=subject_key,
            message_text=message_text,
            dashboard_url=subscription_mini_app_topup_url(self.settings, kind),
            cta_label_key=(
                "email_traffic_warning_premium_cta"
                if kind == "premium"
                else "email_traffic_warning_regular_cta"
            ),
            session=session,
            audit_event_type="email_traffic_warning_sent",
            audit_content=f"{audit_content} subject_key={subject_key} warning_key={warning_key}",
        )

    async def run(self) -> None:
        full_tick_seconds = max(1, int(self.settings.TARIFF_WORKER_TICK_SECONDS or 0))
        fast_tick_seconds = self.premium_fast_tick_seconds()
        sleep_seconds = fast_tick_seconds or full_tick_seconds
        next_full_tick_at = 0.0
        while not self._stopped.is_set():
            try:
                async with redis_lock(
                    self.settings,
                    "tariff-traffic-worker",
                    ttl_seconds=self.settings.TARIFF_WORKER_LOCK_TTL_SECONDS,
                ) as acquired:
                    if not acquired:
                        logger.info("TariffTrafficWorker tick skipped: Redis lock is held")
                    else:
                        started = time.monotonic()
                        full_tick_due = not fast_tick_seconds or started >= next_full_tick_at
                        if full_tick_due:
                            await self._run_db_tick_with_retry(
                                "traffic_period",
                                self.traffic_period_tick,
                            )
                            await self._run_db_tick_with_retry(
                                "panel_tariff_tag_cleanup",
                                self.panel_tariff_tag_cleanup_tick,
                            )
                            await self._run_db_tick_with_retry(
                                "legacy_throttle_recovery",
                                self.legacy_throttle_recovery_tick,
                            )
                            next_full_tick_at = time.monotonic() + full_tick_seconds
                        else:
                            # Between full ticks only the subscriptions that are about to
                            # exhaust their premium quota are re-checked.
                            await self._run_db_tick_with_retry(
                                "premium_fast",
                                self.premium_fast_tick,
                            )
                        logger.info(
                            "metric worker_tick_duration_seconds=%.3f worker=tariff kind=%s",
                            time.monotonic() - started,
                            "full" if full_tick_due else "premium_fast",
                        )
            except Exception:
                logger.exception("TariffTrafficWorker tick failed")
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(
                    self._stopped.wait(),
                    timeout=sleep_seconds,
                )

    def stop(self) -> None:
        self._stopped.set()

    async def _run_db_tick_with_retry(
        self,
        tick_name: str,
        tick: Callable[[AsyncSession], Awaitable[None]],
    ) -> None:
        for attempt in range(1, TARIFF_WORKER_DB_RETRY_ATTEMPTS + 1):
            async with performance_operation(tick_name), self.session_factory() as session:
                try:
                    await acquire_subscription_background_sync_lock(session)
                    await tick(session)
                    await session.commit()
                    return
                except Exception as exc:
                    await session.rollback()
                    if (
                        attempt < TARIFF_WORKER_DB_RETRY_ATTEMPTS
                        and self._is_retryable_db_exception(exc)
                    ):
                        delay = TARIFF_WORKER_DB_RETRY_BASE_SLEEP_SECONDS * attempt
                        logger.warning(
                            "TariffTrafficWorker %s retrying after database concurrency "
                            "error, attempt %s/%s: %s",
                            tick_name,
                            attempt + 1,
                            TARIFF_WORKER_DB_RETRY_ATTEMPTS,
                            exc,
                        )
                        await asyncio.sleep(delay)
                        continue
                    raise

    @staticmethod
    def _is_retryable_db_exception(exc: BaseException) -> bool:
        pending: list[BaseException] = [exc]
        seen: set[int] = set()
        while pending:
            current = pending.pop()
            current_id = id(current)
            if current_id in seen:
                continue
            seen.add(current_id)

            sqlstate = getattr(current, "sqlstate", None) or getattr(current, "pgcode", None)
            if sqlstate in POSTGRES_RETRYABLE_SQLSTATES:
                return True

            error_name = type(current).__name__
            message = str(current).lower()
            if (
                error_name in POSTGRES_RETRYABLE_ERROR_NAMES
                or "deadlock detected" in message
                or "could not serialize access" in message
            ):
                return True

            for attr in ("orig", "__cause__", "__context__"):
                nested = getattr(current, attr, None)
                if isinstance(nested, BaseException):
                    pending.append(nested)

        return False

    @staticmethod
    def _is_trial_subscription(sub: Subscription) -> bool:
        provider = str(getattr(sub, "provider", "") or "").strip().lower()
        status = str(getattr(sub, "status_from_panel", "") or "").strip().upper()
        return provider == "trial" or status == "TRIAL"

    def _trial_premium_tariff(self) -> _TrialPremiumTariff | None:
        premium_squads = self.subscription_service._trial_premium_squad_uuids()
        premium_baseline = self.subscription_service._trial_premium_baseline_bytes()
        if not premium_squads or premium_baseline <= 0:
            return None
        all_squads = self.subscription_service._trial_panel_squad_uuids()
        premium_set = set(premium_squads)
        regular_squads = [uuid for uuid in all_squads if uuid not in premium_set]
        return _TrialPremiumTariff(
            squad_uuids=regular_squads,
            premium_squad_uuids=premium_squads,
            premium_monthly_bytes=premium_baseline,
            traffic_limit_strategy=self.settings.TRIAL_TRAFFIC_STRATEGY,
        )
