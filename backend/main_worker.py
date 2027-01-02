import asyncio
import logging
import sys
import time
from collections.abc import Coroutine
from typing import Any

from aiogram import Bot
from aiogram.exceptions import TelegramNetworkError
from dotenv import load_dotenv
from startup_banner import print_startup_banner

import db.database_setup as database_setup
from app_logging import configure_logging
from bot.app.factories.runtime import build_core_runtime, build_runtime_bootstrap
from bot.handlers.admin.sync_admin import perform_sync
from bot.infra import events
from bot.infra.event_payloads import PaymentCanceledPayload
from bot.infra.observability import report_error
from bot.infra.redis import close_redis, redis_lock
from bot.infra.webhook_queue import (
    WebhookQueueUnavailableError,
    acknowledge_webhook_event,
    dead_letter_webhook_event,
    pop_webhook_event,
    recover_webhook_events,
    retry_webhook_event,
    webhook_queue_depth,
)
from bot.middlewares.i18n import JsonI18n
from bot.payment_providers.rollypay.service import RollyPayService
from bot.payment_providers.wata.service import WataService
from bot.payment_providers.yookassa import (
    YOOKASSA_EVENT_PAYMENT_CANCELED,
    YOOKASSA_EVENT_PAYMENT_SUCCEEDED,
    emit_yookassa_success_events,
    payment_processing_lock,
    process_cancelled_payment,
    process_successful_payment,
)
from bot.payment_providers.yookassa.service import YooKassaService
from bot.plugins import (
    PluginContext,
    QueueHandler,
    WorkerTaskSpec,
    collect_queue_handlers,
    collect_worker_tasks,
    run_setup,
)
from bot.services.account_cleanup_worker import AccountCleanupWorker
from bot.services.admin_broadcast_delivery import AdminBroadcastDeliveryService
from bot.services.admin_broadcast_worker import AdminBroadcastWorker
from bot.services.admin_payment_failure_log import run_admin_payment_failure_log
from bot.services.audience_snapshot_worker import run_audience_snapshots
from bot.services.auto_renew_retry_worker import AutoRenewRetryWorker
from bot.services.backup_worker import BackupWorker
from bot.services.core_update_notices import run_core_update_notices
from bot.services.device_cleanup_worker import DeviceCleanupWorker
from bot.services.event_reactions import register_core_reactions
from bot.services.hwid_device_notifications import (
    HWID_DEVICE_NOTIFICATION_RUNTIME_SETTING_KEYS,
)
from bot.services.hwid_device_webhook import HWID_DEVICE_EVENTS
from bot.services.message_log_notifier import configure_message_log_notifier
from bot.services.panel_maintenance_worker import PanelMaintenanceWorker
from bot.services.panel_webhook_service import ACTIONABLE_EVENTS
from bot.services.partner_program_worker import PartnerProgramWorker
from bot.services.payment_reconciliation_worker import PaymentReconciliationWorker
from bot.services.referral_accrual_worker import ReferralAccrualWorker
from bot.services.renewal_forecast import run_renewal_forecasts
from bot.services.reward_worker import RewardWorker
from bot.services.rollypay_reconciliation_worker import RollyPayReconciliationWorker
from bot.services.settings_override_service import (
    outbound_runtime_setting_keys,
    refresh_overrides_from_db,
)
from bot.services.subscription_notification_worker import SubscriptionNotificationWorker
from bot.services.tariff_worker import TariffTrafficWorker
from bot.services.torrent_blocker_webhook import TORRENT_BLOCKER_EVENT
from bot.services.wata_reconciliation_worker import WataReconciliationWorker
from bot.services.yookassa_reconciliation_worker import YooKassaReconciliationWorker
from bot.utils.message_queue import get_queue_manager, init_queue_manager
from bot.utils.ttl_cache import AsyncTTLCache
from config.settings import Settings, get_settings
from config.telegram_proxy import safe_telegram_network_error_detail

logger = logging.getLogger(__name__)

TORRENT_BLOCKER_RUNTIME_SETTING_KEYS = {
    "TORRENT_BLOCKER_EMAIL_NOTIFICATIONS_ENABLED",
    "TORRENT_BLOCKER_NOTIFICATIONS_ENABLED",
    "TORRENT_BLOCKER_NOTIFICATION_COOLDOWN_SECONDS",
    "TORRENT_BLOCKER_NOTIFICATION_INCLUDE_IP",
    "TORRENT_BLOCKER_TELEGRAM_NOTIFICATIONS_ENABLED",
}

SUBSCRIPTION_NOTIFICATION_RUNTIME_SETTING_KEYS = {
    "SUBSCRIPTION_EMAIL_NOTIFICATIONS_ENABLED",
    "SUBSCRIPTION_MINI_APP_URL",
    "SUBSCRIPTION_NOTIFICATIONS_ENABLED",
    "SUBSCRIPTION_NOTIFY_AFTER_EXPIRE",
    "SUBSCRIPTION_NOTIFY_DAYS_BEFORE",
    "SUBSCRIPTION_NOTIFY_ON_EXPIRE",
    "USER_NOTIFICATION_SINGLE_CHANNEL_FALLBACK_ENABLED",
}


async def _build_worker_context(settings: Settings) -> PluginContext:
    runtime = await build_runtime_bootstrap(settings)
    bot_username = ""
    if runtime.bot is not None:
        configure_message_log_notifier(settings, runtime.bot)
        try:
            bot_info = await runtime.bot.get_me()
            bot_username = bot_info.username or bot_username
        except TelegramNetworkError as exc:
            logger.warning(
                "Worker failed to resolve bot username due to a Telegram network error: %s",
                safe_telegram_network_error_detail(exc),
            )
        except Exception:
            logger.exception("Worker failed to resolve bot username")
        init_queue_manager(runtime.bot)
    ctx = build_core_runtime(runtime, bot_username=bot_username).plugin_context
    run_setup(ctx)
    register_core_reactions(ctx)
    return ctx


async def _handle_yookassa_event(ctx: PluginContext, payload: dict[str, Any]) -> None:
    payment_payload = payload.get("payment") or {}
    session_factory = ctx.require_session_factory()
    bot = ctx.bot
    i18n = ctx.require_i18n()
    async with payment_processing_lock, session_factory() as session:
        if payload.get("event") == YOOKASSA_EVENT_PAYMENT_SUCCEEDED:
            event_payload = await process_successful_payment(
                session,
                bot,
                payment_payload,
                i18n,
                ctx.settings,
                ctx.require_panel_service(),
                ctx.require_subscription_service(),
                ctx.require_referral_service(),
                ctx.lknpd_service,
            )
            await session.commit()
            if event_payload:
                await emit_yookassa_success_events(event_payload)
        elif payload.get("event") == YOOKASSA_EVENT_PAYMENT_CANCELED:
            event_payload = await process_cancelled_payment(
                session,
                bot,
                payment_payload,
                i18n,
                ctx.settings,
            )
            await session.commit()
            if event_payload:
                await events.emit_model(
                    PaymentCanceledPayload.model_validate(event_payload),
                    exclude_unset=True,
                )


async def _handle_panel_event(ctx: PluginContext, payload: dict[str, Any]) -> None:
    meta = payload.get("meta")
    context = payload.get("context")
    service = ctx.require_panel_webhook_service()
    event_name = str(payload.get("event") or "")
    if event_name == TORRENT_BLOCKER_EVENT:
        await refresh_overrides_from_db(
            ctx.settings,
            ctx.require_session_factory(),
            keys=TORRENT_BLOCKER_RUNTIME_SETTING_KEYS,
        )
    elif event_name in HWID_DEVICE_EVENTS:
        await refresh_overrides_from_db(
            ctx.settings,
            ctx.require_session_factory(),
            keys=HWID_DEVICE_NOTIFICATION_RUNTIME_SETTING_KEYS,
        )
    elif event_name in ACTIONABLE_EVENTS:
        await refresh_overrides_from_db(
            ctx.settings,
            ctx.require_session_factory(),
            keys=SUBSCRIPTION_NOTIFICATION_RUNTIME_SETTING_KEYS,
        )
    if isinstance(context, dict):
        await service.handle_event(
            event_name,
            payload.get("user") or {},
            meta=meta if isinstance(meta, dict) else None,
            context=context,
        )
    else:
        await service.handle_event(
            event_name,
            payload.get("user") or {},
            meta=meta if isinstance(meta, dict) else None,
        )


async def _handle_panel_sync_event(ctx: PluginContext, payload: dict[str, Any]) -> None:
    settings = ctx.settings
    session_factory = ctx.require_session_factory()
    bot = ctx.bot
    i18n = ctx.require_i18n()
    sync_result = None
    async with redis_lock(
        settings,
        "panel-sync",
        ttl_seconds=max(60, settings.WORKER_PANEL_SYNC_INTERVAL_SECONDS - 10),
    ) as acquired:
        if acquired:
            async with session_factory() as session:
                sync_result = await perform_sync(
                    panel_service=ctx.require_panel_service(),
                    session=session,
                    settings=settings,
                    i18n_instance=i18n,
                )
        else:
            logger.info("Queued panel sync skipped because another sync holds the lock")
    if sync_result is not None:
        await _notify_queued_panel_sync_result(
            bot,
            settings,
            i18n,
            payload,
            sync_result,
        )


def _core_queue_handlers() -> dict[str, QueueHandler]:
    return {
        "yookassa": _handle_yookassa_event,
        "panel": _handle_panel_event,
        "panel_sync": _handle_panel_sync_event,
    }


def _webhook_delivery_attempts(event: dict[str, Any]) -> int:
    try:
        return max(0, int(event.get("delivery_attempts") or 0))
    except (TypeError, ValueError):
        return 0


_WEBHOOK_POP_BACKOFF_MIN_SECONDS = 1.0
_WEBHOOK_POP_BACKOFF_MAX_SECONDS = 5.0


def _webhook_retry_delay(settings: Settings, delivery_attempts: int) -> float:
    delay = settings.WEBHOOK_QUEUE_RETRY_BASE_SECONDS * (2 ** max(0, delivery_attempts - 1))
    return min(delay, settings.WEBHOOK_QUEUE_RETRY_MAX_SECONDS)


async def _webhook_consumer(ctx: PluginContext, handlers: dict[str, QueueHandler]) -> None:
    settings = ctx.settings
    backoff_seconds = 0.0
    while True:
        try:
            claimed = await pop_webhook_event(settings)
        except WebhookQueueUnavailableError as exc:
            backoff_seconds = (
                _WEBHOOK_POP_BACKOFF_MIN_SECONDS
                if backoff_seconds <= 0
                else min(backoff_seconds * 2, _WEBHOOK_POP_BACKOFF_MAX_SECONDS)
            )
            logger.warning("Webhook consumer backing off %.1fs: %s", backoff_seconds, exc)
            await asyncio.sleep(backoff_seconds)
            continue
        backoff_seconds = 0.0
        if not claimed:
            continue
        event = claimed.event
        provider = event.get("provider")
        payload = event.get("payload") or {}
        started = time.monotonic()
        try:
            handler = handlers.get(str(provider))
            if handler is None:
                raise LookupError(f"Unknown webhook event provider: {provider}")
            await handler(ctx, payload)
            if not await acknowledge_webhook_event(settings, claimed):
                logger.warning(
                    "Webhook queue event %s completed but could not be acknowledged",
                    event.get("event_id"),
                )
        except Exception as exc:
            logger.exception("Webhook queue event failed: %s", event.get("event_id"))
            await report_error(
                ctx.error_reporter,
                exc,
                source="worker.webhook_consumer",
                attributes={
                    "event_id": event.get("event_id"),
                    "provider": str(provider),
                },
            )
            delivery_attempts = _webhook_delivery_attempts(event) + 1
            if delivery_attempts >= settings.WEBHOOK_QUEUE_MAX_ATTEMPTS:
                moved = await dead_letter_webhook_event(
                    settings,
                    claimed,
                    delivery_attempts=delivery_attempts,
                    error=exc,
                )
                if moved:
                    logger.error(
                        "Webhook queue event %s moved to dead-letter after %s attempt(s)",
                        event.get("event_id"),
                        delivery_attempts,
                    )
                else:
                    logger.error(
                        "Webhook queue event %s exhausted retries but could not be dead-lettered",
                        event.get("event_id"),
                    )
            else:
                delay = _webhook_retry_delay(settings, delivery_attempts)
                if delay:
                    await asyncio.sleep(delay)
                moved = await retry_webhook_event(
                    settings,
                    claimed,
                    delivery_attempts=delivery_attempts,
                )
                if moved:
                    logger.warning(
                        "Webhook queue event %s scheduled for retry %s/%s",
                        event.get("event_id"),
                        delivery_attempts + 1,
                        settings.WEBHOOK_QUEUE_MAX_ATTEMPTS,
                    )
                else:
                    logger.error(
                        "Webhook queue event %s could not be requeued",
                        event.get("event_id"),
                    )
        finally:
            depth = await webhook_queue_depth(settings)
            logger.info(
                "metric webhook_event_duration_seconds=%.3f provider=%s queue_depth=%s",
                time.monotonic() - started,
                provider,
                depth,
            )


async def _notify_queued_panel_sync_result(
    bot: Bot | None,
    settings: Settings,
    i18n: JsonI18n,
    payload: dict[str, Any],
    sync_result: dict[str, Any],
) -> None:
    status = sync_result.get("status")
    errors = sync_result.get("errors", [])
    lang = payload.get("language") or settings.DEFAULT_LANGUAGE
    _ = lambda key, **kwargs: i18n.gettext(lang, key, **kwargs)

    target_chat_id = payload.get("target_chat_id")
    if target_chat_id and bot is not None:
        try:
            if status == "failed":
                await bot.send_message(target_chat_id, _("sync_failed_simple"))
            elif status == "completed_with_errors":
                await bot.send_message(
                    target_chat_id,
                    _("sync_errors_simple", errors_count=len(errors)),
                )
            else:
                await bot.send_message(target_chat_id, _("sync_success_simple"))
        except Exception:
            logger.exception("Failed to send queued panel sync result to admin")


async def _panel_sync_loop(ctx: PluginContext) -> None:
    settings = ctx.settings
    session_factory = ctx.require_session_factory()
    i18n = ctx.require_i18n()
    verified_identities = AsyncTTLCache(ttl_seconds=3600, max_entries=4096)
    while True:
        try:
            async with redis_lock(
                settings,
                "panel-sync",
                ttl_seconds=max(60, settings.WORKER_PANEL_SYNC_INTERVAL_SECONDS - 10),
            ) as acquired:
                if acquired:
                    started = time.monotonic()
                    async with session_factory() as session:
                        await perform_sync(
                            panel_service=ctx.require_panel_service(),
                            session=session,
                            settings=settings,
                            i18n_instance=i18n,
                            verified_identities=verified_identities,
                        )
                    logger.info(
                        "metric worker_tick_duration_seconds=%.3f worker=panel_sync",
                        time.monotonic() - started,
                    )
        except Exception as exc:
            logger.exception("Panel sync worker tick failed")
            await report_error(
                ctx.error_reporter,
                exc,
                source="worker.panel_sync",
                attributes={"worker": "panel_sync"},
            )
        await asyncio.sleep(settings.WORKER_PANEL_SYNC_INTERVAL_SECONDS)


def _tariff_worker_task(ctx: PluginContext) -> Coroutine[Any, Any, None]:
    return TariffTrafficWorker(
        ctx.settings,
        ctx.require_session_factory(),
        ctx.require_panel_service(),
        ctx.require_subscription_service(),
        ctx.bot,
        ctx.require_i18n(),
    ).run()


def _subscription_notification_task(ctx: PluginContext) -> Coroutine[Any, Any, None]:
    return SubscriptionNotificationWorker(
        ctx.settings,
        ctx.require_session_factory(),
        ctx.bot,
        ctx.require_i18n(),
        ctx.require_panel_service(),
        ctx.require_subscription_service(),
    ).run()


async def _yookassa_reconciliation_task(ctx: PluginContext) -> None:
    yookassa_service = ctx.get_service("yookassa_service", YooKassaService)
    if yookassa_service is None:
        logger.info("YooKassa reconciliation worker disabled: service is unavailable")
        return
    await YooKassaReconciliationWorker(
        ctx.settings,
        ctx.require_session_factory(),
        yookassa_service,
        ctx.bot,
        ctx.require_i18n(),
        ctx.require_panel_service(),
        ctx.require_subscription_service(),
        ctx.require_referral_service(),
        ctx.lknpd_service,
    ).run()


async def _auto_renew_retry_task(ctx: PluginContext) -> None:
    await AutoRenewRetryWorker(
        ctx.settings,
        ctx.require_session_factory(),
        ctx.require_subscription_service(),
    ).run()


async def _referral_accrual_task(ctx: PluginContext) -> None:
    await ReferralAccrualWorker(
        ctx.require_session_factory(),
        ctx.require_referral_service(),
        ctx.require_subscription_service(),
    ).run()


async def _reward_task(ctx: PluginContext) -> None:
    await RewardWorker(ctx.require_session_factory(), ctx.require_subscription_service()).run()


async def _wata_reconciliation_task(ctx: PluginContext) -> None:
    wata_service = ctx.get_service("wata_service", WataService)
    if wata_service is None:
        logger.info("Wata reconciliation worker disabled: service is unavailable")
        return
    await WataReconciliationWorker(
        ctx.settings,
        ctx.require_session_factory(),
        wata_service,
    ).run()


async def _payment_reconciliation_task(ctx: PluginContext) -> None:
    await PaymentReconciliationWorker(
        ctx.settings,
        ctx.require_session_factory(),
        ctx.services,
        ctx.bot,
        ctx.require_i18n(),
    ).run()


async def _rollypay_reconciliation_task(ctx: PluginContext) -> None:
    service = ctx.get_service("rollypay_service", RollyPayService)
    if service is None:
        logger.info("RollyPay reconciliation worker disabled: service is unavailable")
        return
    await RollyPayReconciliationWorker(ctx.require_session_factory(), service).run()


async def _partner_program_task(ctx: PluginContext) -> None:
    await PartnerProgramWorker(
        ctx.settings,
        ctx.require_session_factory(),
    ).run()


async def _admin_broadcast_task(ctx: PluginContext) -> None:
    bot_username: str | None = None
    if ctx.bot is not None:
        try:
            bot_info = await ctx.bot.get_me()
            bot_username = bot_info.username
        except Exception:
            logger.exception("Broadcast worker failed to resolve bot username")
    delivery_service = AdminBroadcastDeliveryService(
        settings=ctx.settings,
        session_factory=ctx.require_session_factory(),
        i18n=ctx.require_i18n(),
        audience_service=ctx.require_audience_segmentation_service(),
        queue_manager=get_queue_manager(),
        bot_username=bot_username,
    )
    await AdminBroadcastWorker(ctx.require_session_factory(), delivery_service).run()


def _backup_worker_task(ctx: PluginContext) -> Coroutine[Any, Any, None]:
    return BackupWorker(
        ctx.settings,
        ctx.bot,
        session_factory=ctx.require_session_factory(),
    ).run()


async def _gift_delivery_task(ctx: PluginContext) -> None:
    from bot.services.gift_delivery import run_gift_delivery_worker

    await run_gift_delivery_worker(ctx.settings, ctx.require_session_factory(), ctx.require_i18n())


async def _survey_promo_delivery_task(ctx: PluginContext) -> None:
    from bot.services.survey_promo_delivery import run_survey_promo_delivery_worker

    await run_survey_promo_delivery_worker(
        ctx.settings, ctx.require_session_factory(), ctx.require_i18n(), ctx.bot
    )


async def _birthday_activation_task(ctx: PluginContext) -> None:
    from bot.services.birthday_activation_worker import BirthdayActivationWorker

    if ctx.bot is None:
        return
    await BirthdayActivationWorker(
        ctx.settings, ctx.require_session_factory(), ctx.bot, ctx.require_i18n()
    ).run()


async def _gift_activation_task(ctx: PluginContext) -> None:
    from bot.services.gift_activation_worker import run_gift_activation_worker

    await run_gift_activation_worker(
        ctx.require_session_factory(), ctx.require_subscription_service()
    )


async def _family_access_task(ctx: PluginContext) -> None:
    from bot.services.family_access_worker import run_family_access_worker

    await run_family_access_worker(
        ctx.require_session_factory(), ctx.require_subscription_service()
    )


async def _outbound_settings_refresh_task(ctx: PluginContext) -> None:
    previous: dict[str, Any] = {}
    keys = outbound_runtime_setting_keys()
    while True:
        await refresh_overrides_from_db(
            ctx.settings, ctx.require_session_factory(), keys=keys, previous=previous
        )
        keys = set()
        await asyncio.sleep(5)


def _panel_maintenance_task(ctx: PluginContext) -> Coroutine[Any, Any, None]:
    return PanelMaintenanceWorker(
        ctx.settings,
        ctx.require_session_factory(),
        ctx.require_panel_service(),
        ctx.notification_service,
    ).run()


def _device_cleanup_task(ctx: PluginContext) -> Coroutine[Any, Any, None]:
    return DeviceCleanupWorker(
        ctx.settings, ctx.require_session_factory(), ctx.require_panel_service()
    ).run()


def _account_cleanup_task(ctx: PluginContext) -> Coroutine[Any, Any, None]:
    return AccountCleanupWorker(
        ctx.settings, ctx.require_session_factory(), ctx.require_panel_service()
    ).run()


def _core_worker_tasks() -> list[WorkerTaskSpec]:
    return [
        WorkerTaskSpec(name="AudienceSnapshots", factory=run_audience_snapshots),
        WorkerTaskSpec(name="RenewalForecast", factory=run_renewal_forecasts),
        WorkerTaskSpec(name="AdminPaymentFailureLog", factory=run_admin_payment_failure_log),
        WorkerTaskSpec(name="DeviceCleanupWorker", factory=_device_cleanup_task),
        WorkerTaskSpec(name="AccountCleanupWorker", factory=_account_cleanup_task),
        WorkerTaskSpec(name="CoreUpdateNotices", factory=run_core_update_notices),
        WorkerTaskSpec(name="PanelMaintenanceWorker", factory=_panel_maintenance_task),
        WorkerTaskSpec(name="OutboundSettingsRefresh", factory=_outbound_settings_refresh_task),
        WorkerTaskSpec(name="GiftActivationWorker", factory=_gift_activation_task),
        WorkerTaskSpec(name="FamilyAccessWorker", factory=_family_access_task),
        WorkerTaskSpec(name="BirthdayActivationWorker", factory=_birthday_activation_task),
        WorkerTaskSpec(name="SurveyPromoDeliveryWorker", factory=_survey_promo_delivery_task),
        WorkerTaskSpec(name="RewardWorker", factory=_reward_task),
        WorkerTaskSpec(name="ReferralAccrualWorker", factory=_referral_accrual_task),
        WorkerTaskSpec(
            name="GiftDeliveryWorker",
            factory=_gift_delivery_task,
        ),
        WorkerTaskSpec(
            name="TariffTrafficWorker",
            factory=_tariff_worker_task,
            enabled=lambda settings: True,
        ),
        WorkerTaskSpec(
            name="SubscriptionNotificationWorker",
            factory=_subscription_notification_task,
        ),
        WorkerTaskSpec(
            name="YooKassaReconciliationWorker",
            factory=_yookassa_reconciliation_task,
        ),
        WorkerTaskSpec(
            name="AutoRenewRetryWorker",
            factory=_auto_renew_retry_task,
        ),
        WorkerTaskSpec(
            name="WataReconciliationWorker",
            factory=_wata_reconciliation_task,
        ),
        WorkerTaskSpec(
            name="PaymentReconciliationWorker",
            factory=_payment_reconciliation_task,
        ),
        WorkerTaskSpec(
            name="RollyPayReconciliationWorker",
            factory=_rollypay_reconciliation_task,
        ),
        WorkerTaskSpec(
            name="PartnerProgramWorker",
            factory=_partner_program_task,
        ),
        WorkerTaskSpec(name="AdminBroadcastWorker", factory=_admin_broadcast_task),
        WorkerTaskSpec(name="BackupWorker", factory=_backup_worker_task),
        WorkerTaskSpec(name="PanelSyncLoop", factory=_panel_sync_loop),
    ]


async def main() -> None:
    settings = get_settings()
    ctx = await _build_worker_context(settings)

    if settings.REDIS_URL:
        recovered = await recover_webhook_events(settings)
        if recovered:
            logger.warning("Recovered %s unacknowledged webhook queue event(s)", recovered)

    handlers = _core_queue_handlers()
    handlers.update(collect_queue_handlers(ctx, reserved=set(handlers)))

    task_specs = [*_core_worker_tasks(), *collect_worker_tasks(ctx)]
    from bot.plugins.extensions.jobs import run_worker as run_extension_worker

    task_specs.append(WorkerTaskSpec(name="ExtensionWorker", factory=run_extension_worker))
    tasks = []
    for spec in task_specs:
        if spec.enabled is not None and not spec.enabled(settings):
            continue
        tasks.append(asyncio.create_task(spec.factory(ctx), name=spec.name))
    if settings.REDIS_URL:
        tasks.extend(
            asyncio.create_task(
                _webhook_consumer(ctx, handlers),
                name=f"WebhookConsumer{idx + 1}",
            )
            for idx in range(max(1, settings.WEBHOOK_QUEUE_CONCURRENCY))
        )
    else:
        logger.info("Webhook queue consumers disabled: REDIS_URL is not configured")
    try:
        await asyncio.gather(*tasks)
    finally:
        for service in ctx.services.values():
            close = getattr(service, "close", None) or getattr(service, "close_session", None)
            if callable(close):
                await close()
        if ctx.bot is not None:
            await ctx.bot.session.close()
        await close_redis()
        if database_setup.async_engine:
            await database_setup.async_engine.dispose()


if __name__ == "__main__":
    load_dotenv()
    print_startup_banner("worker")
    configure_logging()
    try:
        asyncio.run(main())
    except (KeyboardInterrupt, SystemExit):
        logger.info("Worker stopped")
    except Exception as exc:
        logger.critical("Worker failed: %s", exc, exc_info=True)
        sys.exit(1)
