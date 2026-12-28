"""What the shop shows, cached for the Mini App config.

Local writes invalidate at once; other processes refresh on the next miss after the TTL.
A write while a refresh runs wins: the refresh started before it does not store its answer.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable
from time import monotonic
from typing import Any

logger = logging.getLogger(__name__)

type Payload = dict[str, Any] | None


class ActiveCache:
    def __init__(self, what: str, *, ttl: float, retry_after_failure: float) -> None:
        self.what = what
        self.ttl = ttl
        self.retry_after_failure = retry_after_failure
        self.refresh_at = 0.0
        self.payload: Payload = None
        self.generation = 0
        self._lock = asyncio.Lock()

    def invalidate(self) -> None:
        self.refresh_at = 0.0
        self.payload = None
        self.generation += 1

    async def load(self, fetch: Callable[[], Awaitable[Payload]]) -> Payload:
        if monotonic() >= self.refresh_at:
            async with self._lock:
                if monotonic() >= self.refresh_at:
                    await self._refresh(fetch)
        return self.payload

    async def _refresh(self, fetch: Callable[[], Awaitable[Payload]]) -> None:
        generation = self.generation
        try:
            payload = await fetch()
        except Exception as exc:
            logger.warning("Could not load the active %s (%s)", self.what, type(exc).__name__)
            if generation == self.generation:
                self.payload = None
                self.refresh_at = monotonic() + self.retry_after_failure
            return
        if generation == self.generation:
            self.payload = payload
            self.refresh_at = monotonic() + self.ttl
