"""Serialize device authorization and ownership changes through HTTP send.

Lock order is canonical: registration takes the token-hash lock first and, if
the row already exists, then the device-id lock. Worker sends, reassigns and
revocations take only the device-id lock and never wait for a token lock
afterwards, preventing lock-order cycles.
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from weakref import WeakValueDictionary

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import sessionmaker

_locks: WeakValueDictionary[str, asyncio.Lock] = WeakValueDictionary()


def _lock_name(key: str) -> str:
    return f"app_push_device:{key}"


class DeviceGuard:
    """A session that acquires canonical device locks in fixed order."""

    def __init__(self, session: AsyncSession, *, postgres: bool) -> None:
        self.session = session
        self._postgres = postgres
        self._process_locks: list[asyncio.Lock] = []
        self._keys: set[str] = set()

    async def acquire(self, key: str) -> None:
        name = _lock_name(str(key))
        if name in self._keys:
            return
        self._keys.add(name)
        if self._postgres:
            await self.session.execute(
                text("SELECT pg_advisory_xact_lock(hashtext(:key), 0)"),
                {"key": name},
            )
            return
        lock = _locks.setdefault(name, asyncio.Lock())
        await lock.acquire()
        self._process_locks.append(lock)

    async def release(self) -> None:
        while self._process_locks:
            self._process_locks.pop().release()
        self._keys.clear()


@asynccontextmanager
async def device_transaction(
    factory: sessionmaker,
    first_key: str,
) -> AsyncIterator[DeviceGuard]:
    async with factory() as session:
        postgres = session.get_bind().dialect.name == "postgresql"
        guard = DeviceGuard(session, postgres=postgres)
        if postgres:
            async with session.begin():
                await guard.acquire(first_key)
                yield guard
            return
        await guard.acquire(first_key)
        try:
            async with session.begin():
                yield guard
        finally:
            await guard.release()
