import asyncio
import json
import logging
import secrets
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

from pydantic_core import from_json, to_json

from config.settings import Settings

redis_asyncio: Any
try:
    import redis.asyncio as redis_asyncio
except ModuleNotFoundError:  # pragma: no cover - local dev environments may not be installed yet
    redis_asyncio = None

logger = logging.getLogger(__name__)

_redis: Any | None = None


def redis_key(settings: Settings, *parts: object) -> str:
    prefix = (settings.REDIS_KEY_PREFIX or "remnawave-tg-shop").strip(":")
    clean = [str(part).strip(":") for part in parts if str(part).strip(":")]
    return ":".join([prefix, *clean])


async def get_redis(settings: Settings) -> Any | None:
    global _redis
    redis_url = settings.REDIS_URL
    if not redis_url:
        return None
    if redis_asyncio is None:
        logger.warning("REDIS_URL is set but redis package is not installed")
        return None
    if _redis is None:
        _redis = redis_asyncio.Redis.from_url(
            redis_url,
            encoding="utf-8",
            decode_responses=True,
            health_check_interval=30,
            protocol=2,
            # redis-py 8 defaults socket reads to 5 seconds. That races the
            # webhook queue's five-second BLMOVE and turns an empty queue into
            # a TimeoutError instead of the expected None response.
            socket_timeout=None,
        )
    return _redis


async def close_redis() -> None:
    global _redis
    if _redis is not None:
        await _redis.aclose()
        _redis = None


async def cache_get_json(settings: Settings, key: str, *, bulk_json: bool = False) -> Any:
    redis = await get_redis(settings)
    if redis is None:
        return None
    try:
        raw = await redis.get(key)
    except Exception as exc:
        logger.warning("Redis cache get failed for key %s: %s", key, exc)
        return None
    if raw is None:
        return None
    if bulk_json:
        try:
            return from_json(raw, cache_strings="keys", allow_inf_nan=False)
        except ValueError:
            # Preserve the stdlib behavior for nonstandard or corrupt cache entries.
            pass
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        logger.warning("Invalid JSON in Redis cache key %s", key)
        return None


async def cache_set_json(
    settings: Settings, key: str, value: Any, ttl_seconds: int, *, bulk_json: bool = False
) -> None:
    redis = await get_redis(settings)
    if redis is None:
        return
    try:
        # Only opt in for plain JSON data. Other caches rely on default=str.
        encoded = (
            to_json(value) if bulk_json else json.dumps(value, ensure_ascii=False, default=str)
        )
        await redis.set(key, encoded, ex=ttl_seconds)
    except Exception as exc:
        logger.warning("Redis cache set failed for key %s: %s", key, exc)


async def cache_delete(settings: Settings, *keys: str) -> None:
    redis = await get_redis(settings)
    if redis is None or not keys:
        return
    try:
        await redis.delete(*keys)
    except Exception as exc:
        logger.warning("Redis cache delete failed for %s key(s): %s", len(keys), exc)


async def cache_delete_pattern(settings: Settings, pattern: str) -> int:
    redis = await get_redis(settings)
    if redis is None or not pattern:
        return 0
    deleted = 0
    batch = []
    try:
        async for key in redis.scan_iter(match=pattern, count=100):
            batch.append(key)
            if len(batch) >= 100:
                deleted += int(await redis.delete(*batch))
                batch.clear()
        if batch:
            deleted += int(await redis.delete(*batch))
    except Exception as exc:
        logger.warning("Redis cache pattern delete failed for %s: %s", pattern, exc)
    return deleted


@asynccontextmanager
async def redis_lock(
    settings: Settings,
    name: str,
    *,
    ttl_seconds: int,
) -> AsyncIterator[bool]:
    redis = await get_redis(settings)
    if redis is None:
        yield True
        return

    key = redis_key(settings, "lock", name)
    token = secrets.token_urlsafe(16)
    acquired = bool(await redis.set(key, token, nx=True, ex=ttl_seconds))
    owner = asyncio.current_task()
    lease_lost = False

    async def renew() -> None:
        nonlocal lease_lost
        interval = max(0.05, ttl_seconds / 3)
        while True:
            await asyncio.sleep(interval)
            try:
                async with asyncio.timeout(interval):
                    renewed = await redis.eval(
                        "if redis.call('get', KEYS[1]) == ARGV[1] then "
                        "return redis.call('expire', KEYS[1], ARGV[2]) end; return 0",
                        1,
                        key,
                        token,
                        ttl_seconds,
                    )
                if renewed:
                    continue
            except Exception:
                logger.warning("Redis lock renewal failed for %s", name)
            lease_lost = True
            if owner is not None:
                owner.cancel()
            return

    renewal = asyncio.create_task(renew()) if acquired else None
    try:
        yield acquired
    except asyncio.CancelledError:
        if lease_lost:
            raise RuntimeError(f"Redis lease lost for {name}") from None
        raise
    finally:
        if renewal is not None:
            renewal.cancel()
            await asyncio.gather(renewal, return_exceptions=True)
        if acquired:
            script = """
            if redis.call("get", KEYS[1]) == ARGV[1] then
                return redis.call("del", KEYS[1])
            end
            return 0
            """
            try:
                async with asyncio.timeout(min(5.0, max(0.1, ttl_seconds / 3))):
                    await redis.eval(script, 1, key, token)
            except Exception:
                logger.exception("Failed to release Redis lock %s", key)


async def sleep_or_stop(stop_event: asyncio.Event, seconds: float) -> None:
    try:
        await asyncio.wait_for(stop_event.wait(), timeout=seconds)
    except TimeoutError:
        return
