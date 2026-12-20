import asyncio
from unittest.mock import patch

from aiogram.fsm.storage.redis import RedisStorage

from bot.infra import redis
from tests.support.settings_stub import settings_stub


def test_redis_clients_keep_compatibility_with_redis_py_8() -> None:
    # A previous test in the same worker may have a pool bound to its own loop.
    with patch.object(redis, "_redis", None):
        asyncio.run(_check_clients())


async def _check_clients() -> None:
    direct_client = await redis.get_redis(settings_stub(REDIS_URL="redis://localhost:6379/0"))
    aiogram_storage = RedisStorage.from_url(
        "redis://localhost:6379/0",
        connection_kwargs={"protocol": 2},
    )

    try:
        assert direct_client is not None
        assert direct_client.connection_pool.connection_kwargs["protocol"] == 2
        assert direct_client.connection_pool.connection_kwargs["socket_timeout"] is None
        assert aiogram_storage.redis.connection_pool.connection_kwargs["protocol"] == 2
    finally:
        await redis.close_redis()
        await aiogram_storage.close()
