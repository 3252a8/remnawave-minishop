import asyncio
import json
import time
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from bot.services import panel_api_service
from bot.utils import config_link
from bot.utils.config_link import prepare_config_links
from bot.utils.ttl_cache import AsyncTTLCache
from tests.support.settings_stub import settings_stub


class AsyncTTLCacheSingleflightTests(unittest.IsolatedAsyncioTestCase):
    async def test_redis_backed_cache_uses_local_singleflight_on_cold_miss(self):
        settings = SimpleNamespace(REDIS_URL="redis://example", REDIS_KEY_PREFIX="test")
        data = [{"id": 2**65, "name": "Москва", "active": True, "extra": None}]
        redis = AsyncMock()
        redis.get.return_value = None
        loader = AsyncMock(return_value=data)
        cache = AsyncTTLCache(ttl_seconds=60, settings=settings, namespace="bench", bulk_json=True)

        with patch("bot.infra.redis.get_redis", return_value=redis):
            values = await asyncio.gather(*(cache.get_or_load("same", loader) for _ in range(100)))
            self.assertEqual(values, [data] * 100)
            redis.set.assert_awaited_once()
            key, raw = redis.set.await_args.args
            self.assertEqual(key, "test:cache:bench:same")
            self.assertEqual(redis.set.await_args.kwargs["ex"], 60)
            self.assertEqual(json.loads(raw), data)
            for encoded in (raw.decode(), json.dumps(data)):
                cache.invalidate("same")
                redis.get.return_value = encoded
                self.assertEqual(await cache.get_or_load("same", loader), data)
            loader.assert_awaited_once()


class AsyncTTLCacheInvalidationTests(unittest.IsolatedAsyncioTestCase):
    def test_get_stale_returns_expired_cacheable_value(self):
        cache = AsyncTTLCache(ttl_seconds=60)
        value = {"ok": True}
        cache._data["same"] = (time.monotonic() - 1, value)

        self.assertIsNone(cache.get_fresh("same"))
        self.assertEqual(cache.get_stale("same"), value)

    async def test_invalidate_remote_deletes_single_redis_key(self):
        settings = SimpleNamespace(REDIS_URL="redis://example", REDIS_KEY_PREFIX="test")
        cache = AsyncTTLCache(ttl_seconds=60, settings=settings, namespace="bench")
        cache._data["same"] = (time.monotonic() + 60, {"ok": True})
        deleted = []

        async def fake_delete(_settings, *keys):
            deleted.extend(keys)

        with patch("bot.infra.redis.cache_delete", new=fake_delete):
            await cache.invalidate_remote("same")

        self.assertIsNone(cache.get_fresh("same"))
        self.assertEqual(deleted, ["test:cache:bench:same"])

    async def test_invalidate_remote_deletes_namespace_pattern(self):
        settings = SimpleNamespace(REDIS_URL="redis://example", REDIS_KEY_PREFIX="test")
        cache = AsyncTTLCache(ttl_seconds=60, settings=settings, namespace="bench")
        cache._data["same"] = (time.monotonic() + 60, {"ok": True})
        patterns = []

        async def fake_delete_pattern(_settings, pattern):
            patterns.append(pattern)
            return 1

        with patch("bot.infra.redis.cache_delete_pattern", new=fake_delete_pattern):
            await cache.invalidate_remote()

        self.assertIsNone(cache.get_fresh("same"))
        self.assertEqual(patterns, ["test:cache:bench:*"])


class Crypt4LinkCacheTests(unittest.IsolatedAsyncioTestCase):
    async def asyncTearDown(self):
        config_link._CRYPT4_LINK_CACHES.clear()

    async def test_prepare_config_links_singleflights_same_crypt4_link(self):
        config_link._CRYPT4_LINK_CACHES.clear()
        settings = settings_stub(
            CRYPT4_ENABLED=True,
            CRYPT4_REDIRECT_URL="",
            CRYPT4_LINK_CACHE_TTL_SECONDS=3600,
            PANEL_API_URL="https://panel.example.test/api",
            PANEL_API_KEY="key",
            USER_HWID_DEVICE_LIMIT=None,
        )
        encrypt_calls = 0

        async def fake_encrypt(self, raw_link):
            nonlocal encrypt_calls
            encrypt_calls += 1
            await asyncio.sleep(0.001)
            return "happ://crypt4/encrypted"

        async def fake_close(self):
            return None

        with (
            patch.object(panel_api_service.PanelApiService, "encrypt_happ_link", fake_encrypt),
            patch.object(panel_api_service.PanelApiService, "close_session", fake_close),
        ):
            values = await asyncio.gather(
                *(
                    prepare_config_links(settings, "https://panel.example.test/sub/user")
                    for _ in range(100)
                )
            )

        self.assertEqual(values, [("happ://crypt4/encrypted", "happ://crypt4/encrypted")] * 100)
        self.assertEqual(encrypt_calls, 1)


if __name__ == "__main__":
    unittest.main()
