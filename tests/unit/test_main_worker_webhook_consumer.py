import asyncio
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import main_worker

from bot.infra.webhook_queue import ClaimedWebhookEvent


class WebhookConsumerTests(unittest.IsolatedAsyncioTestCase):
    async def test_acknowledges_only_after_handler_completes(self) -> None:
        claimed = ClaimedWebhookEvent(
            event={"provider": "test", "event_id": "evt-1", "payload": {"value": 42}},
            raw='{"provider":"test"}',
        )
        handler = AsyncMock()
        acknowledge = AsyncMock(return_value=True)
        pop_calls = 0

        async def pop_once(_settings):
            nonlocal pop_calls
            pop_calls += 1
            if pop_calls == 1:
                return claimed
            raise asyncio.CancelledError

        settings = SimpleNamespace(
            WEBHOOK_QUEUE_MAX_ATTEMPTS=5,
            WEBHOOK_QUEUE_RETRY_BASE_SECONDS=0,
            WEBHOOK_QUEUE_RETRY_MAX_SECONDS=0,
        )
        ctx = SimpleNamespace(settings=settings, error_reporter=None)
        with (
            patch.object(main_worker, "pop_webhook_event", pop_once),
            patch.object(main_worker, "acknowledge_webhook_event", acknowledge),
            patch.object(main_worker, "webhook_queue_depth", AsyncMock(return_value=0)),
            self.assertRaises(asyncio.CancelledError),
        ):
            await main_worker._webhook_consumer(ctx, {"test": handler})

        handler.assert_awaited_once_with(ctx, {"value": 42})
        acknowledge.assert_awaited_once_with(ctx.settings, claimed)

    async def test_requeues_failed_event_without_acknowledging(self) -> None:
        claimed = ClaimedWebhookEvent(
            event={"provider": "test", "event_id": "evt-2", "payload": {}},
            raw='{"provider":"test"}',
        )
        handler = AsyncMock(side_effect=RuntimeError("temporary"))
        retry = AsyncMock(return_value=True)
        acknowledge = AsyncMock(return_value=True)
        pop_calls = 0

        async def pop_once(_settings):
            nonlocal pop_calls
            pop_calls += 1
            if pop_calls == 1:
                return claimed
            raise asyncio.CancelledError

        settings = SimpleNamespace(
            WEBHOOK_QUEUE_MAX_ATTEMPTS=5,
            WEBHOOK_QUEUE_RETRY_BASE_SECONDS=0,
            WEBHOOK_QUEUE_RETRY_MAX_SECONDS=0,
        )
        ctx = SimpleNamespace(settings=settings, error_reporter=AsyncMock())
        with (
            patch.object(main_worker, "pop_webhook_event", pop_once),
            patch.object(main_worker, "retry_webhook_event", retry),
            patch.object(main_worker, "acknowledge_webhook_event", acknowledge),
            patch.object(main_worker, "webhook_queue_depth", AsyncMock(return_value=0)),
            self.assertRaises(asyncio.CancelledError),
        ):
            await main_worker._webhook_consumer(ctx, {"test": handler})

        acknowledge.assert_not_awaited()
        retry.assert_awaited_once_with(settings, claimed, delivery_attempts=1)

    async def test_dead_letters_event_after_last_attempt(self) -> None:
        claimed = ClaimedWebhookEvent(
            event={
                "provider": "test",
                "event_id": "evt-3",
                "payload": {},
                "delivery_attempts": 4,
            },
            raw='{"provider":"test"}',
        )
        error = RuntimeError("permanent")
        handler = AsyncMock(side_effect=error)
        dead_letter = AsyncMock(return_value=True)
        pop_calls = 0

        async def pop_once(_settings):
            nonlocal pop_calls
            pop_calls += 1
            if pop_calls == 1:
                return claimed
            raise asyncio.CancelledError

        settings = SimpleNamespace(
            WEBHOOK_QUEUE_MAX_ATTEMPTS=5,
            WEBHOOK_QUEUE_RETRY_BASE_SECONDS=0,
            WEBHOOK_QUEUE_RETRY_MAX_SECONDS=0,
        )
        ctx = SimpleNamespace(settings=settings, error_reporter=AsyncMock())
        with (
            patch.object(main_worker, "pop_webhook_event", pop_once),
            patch.object(main_worker, "dead_letter_webhook_event", dead_letter),
            patch.object(main_worker, "webhook_queue_depth", AsyncMock(return_value=0)),
            self.assertRaises(asyncio.CancelledError),
        ):
            await main_worker._webhook_consumer(ctx, {"test": handler})

        dead_letter.assert_awaited_once_with(
            settings,
            claimed,
            delivery_attempts=5,
            error=error,
        )

    async def test_consumer_backs_off_on_redis_unavailable_and_pop_errors(self) -> None:
        class _FailingRedis:
            async def blmove(self, *_args, **_kwargs):
                raise ConnectionError("redis down")

        class _IdleRedis:
            async def blmove(self, *_args, **_kwargs):
                return None

        outcomes = iter(
            [
                None,
                _FailingRedis(),
                None,
                _FailingRedis(),
                None,
                _IdleRedis(),
                _FailingRedis(),
            ]
        )

        async def fake_get_redis(_settings):
            try:
                return next(outcomes)
            except StopIteration as exc:
                raise asyncio.CancelledError from exc

        sleeps: list[float] = []

        async def fake_sleep(delay: float) -> None:
            sleeps.append(delay)

        settings = SimpleNamespace(
            REDIS_URL="redis://redis:6379/0",
            REDIS_KEY_PREFIX="remnawave-tg-shop",
            WEBHOOK_QUEUE_NAME="webhook-events",
            WEBHOOK_QUEUE_MAX_ATTEMPTS=5,
            WEBHOOK_QUEUE_RETRY_BASE_SECONDS=0,
            WEBHOOK_QUEUE_RETRY_MAX_SECONDS=0,
        )
        ctx = SimpleNamespace(settings=settings, error_reporter=None)
        with (
            patch("bot.infra.webhook_queue.get_redis", fake_get_redis),
            patch.object(main_worker.asyncio, "sleep", fake_sleep),
            self.assertRaises(asyncio.CancelledError),
        ):
            await main_worker._webhook_consumer(ctx, {})

        self.assertEqual(sleeps, [1.0, 2.0, 4.0, 5.0, 5.0, 1.0])

    async def test_main_skips_webhook_consumers_when_redis_url_unset(self) -> None:
        settings = SimpleNamespace(REDIS_URL=None, WEBHOOK_QUEUE_CONCURRENCY=4)
        ctx = SimpleNamespace(settings=settings, services={}, bot=None)
        consumer = AsyncMock()
        recover = AsyncMock(return_value=0)
        with (
            patch.object(main_worker, "get_settings", return_value=settings),
            patch.object(main_worker, "_build_worker_context", AsyncMock(return_value=ctx)),
            patch.object(main_worker, "recover_webhook_events", recover),
            patch.object(main_worker, "collect_queue_handlers", return_value={}),
            patch.object(main_worker, "_core_worker_tasks", return_value=[]),
            patch.object(main_worker, "collect_worker_tasks", return_value=[]),
            patch("bot.plugins.extensions.jobs.run_worker", AsyncMock()),
            patch.object(main_worker, "_webhook_consumer", consumer),
            patch.object(main_worker, "close_redis", AsyncMock()),
            patch.object(main_worker.database_setup, "async_engine", None),
        ):
            await main_worker.main()

        recover.assert_not_awaited()
        consumer.assert_not_awaited()
