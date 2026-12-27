"""Share payment notification claims across retries, with an in-process fallback."""

from __future__ import annotations

import logging
import time
from collections import OrderedDict
from typing import Any

from bot.infra.redis import get_redis, redis_key
from bot.plugins import PluginContext
from bot.services.event_reactions_payment_details import _int_or_none

logger = logging.getLogger(__name__)
_PAYMENT_NOTIFICATION_TTL_SECONDS = 24 * 60 * 60
_PAYMENT_NOTIFICATION_CACHE_MAX = 4096
_payment_notification_cache: OrderedDict[str, float] = OrderedDict()


def _payment_notification_key(
    settings: Any,
    notification_kind: str,
    payment_db_id: int,
) -> str:
    return redis_key(settings, notification_kind, payment_db_id)


def _claim_local_payment_notification(cache_key: str) -> bool:
    now = time.monotonic()
    expired_keys = [
        key for key, expires_at in _payment_notification_cache.items() if expires_at <= now
    ]
    for key in expired_keys:
        _payment_notification_cache.pop(key, None)

    if cache_key in _payment_notification_cache:
        _payment_notification_cache.move_to_end(cache_key)
        return False

    _payment_notification_cache[cache_key] = now + _PAYMENT_NOTIFICATION_TTL_SECONDS
    while len(_payment_notification_cache) > _PAYMENT_NOTIFICATION_CACHE_MAX:
        _payment_notification_cache.popitem(last=False)
    return True


async def claim_payment_notification(
    ctx: PluginContext,
    payment_db_id: Any,
    *,
    notification_kind: str,
    notification_label: str,
) -> bool:
    normalized_payment_id = _int_or_none(payment_db_id)
    if normalized_payment_id is None:
        return True

    cache_key = _payment_notification_key(ctx.settings, notification_kind, normalized_payment_id)
    redis = await get_redis(ctx.settings)
    if redis is not None:
        try:
            claimed = await redis.set(
                cache_key,
                "1",
                nx=True,
                ex=_PAYMENT_NOTIFICATION_TTL_SECONDS,
            )
        except Exception as exc:
            logger.warning(
                "Redis %s notification dedupe failed for payment %s: %s",
                notification_label,
                normalized_payment_id,
                exc,
            )
        else:
            if claimed:
                return True
            logger.info(
                "Skipping duplicate %s notification for payment %s.",
                notification_label,
                normalized_payment_id,
            )
            return False

    claimed = _claim_local_payment_notification(cache_key)
    if not claimed:
        logger.info(
            "Skipping duplicate in-process %s notification for payment %s.",
            notification_label,
            normalized_payment_id,
        )
    return claimed


async def claim_payment_log_notification(ctx: PluginContext, payment_db_id: Any) -> bool:
    return await claim_payment_notification(
        ctx,
        payment_db_id,
        notification_kind="payment-log-notification",
        notification_label="payment log",
    )


async def claim_payment_failure_notification(ctx: PluginContext, payment_db_id: Any) -> bool:
    return await claim_payment_notification(
        ctx,
        payment_db_id,
        notification_kind="payment-failure-notification",
        notification_label="failed payment",
    )


async def release_payment_failure_notification(
    ctx: PluginContext,
    payment_db_id: Any,
) -> None:
    """Release a failed Telegram delivery so a webhook/worker retry can resend it."""

    normalized_payment_id = _int_or_none(payment_db_id)
    if normalized_payment_id is None:
        return
    cache_key = _payment_notification_key(
        ctx.settings,
        "payment-failure-notification",
        normalized_payment_id,
    )
    redis = await get_redis(ctx.settings)
    if redis is not None:
        try:
            await redis.delete(cache_key)
        except Exception:
            logger.exception(
                "Failed to release failed-payment notification claim for payment %s.",
                normalized_payment_id,
            )
    _payment_notification_cache.pop(cache_key, None)
