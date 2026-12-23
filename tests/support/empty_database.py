"""A session for handlers whose test is not about the database: every query is empty."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from types import SimpleNamespace
from unittest.mock import AsyncMock


@asynccontextmanager
async def empty_database() -> AsyncIterator[SimpleNamespace]:
    yield SimpleNamespace(
        execute=AsyncMock(return_value=SimpleNamespace(all=list)), commit=AsyncMock()
    )
