"""Persist checkout layouts and keep the active one in memory for the Mini App config."""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import sessionmaker

from bot.services.checkout_layout_builtins import BUILTIN_LAYOUTS, CLASSIC_KEY
from bot.services.checkout_layout_pictures import missing_pictures, without_pictures
from bot.services.checkout_layout_reading import StoredLayout, read_stored_layout
from bot.services.checkout_layout_schema import CheckoutLayout, CheckoutLayoutDraft
from bot.services.checkout_layouts import builtin_layout, layout_payload
from db.checkout_layout_models import CheckoutLayoutRecord, CheckoutLayoutState

logger = logging.getLogger(__name__)

_RETRY_AFTER_FAILURE_SECONDS = 30.0


def utc(value: datetime | None) -> datetime | None:
    return value.replace(tzinfo=UTC) if value and value.tzinfo is None else value


def read_record(record: CheckoutLayoutRecord) -> StoredLayout:
    """A stored copy and whether this version understood all of it."""

    read = read_stored_layout(
        key=record.key, name=record.name, based_on=record.based_on, stored=record.layout
    )
    if read.state != "ok":
        logger.warning("Checkout layout %s is %s: not everything is used", record.key, read.state)
    return read


def record_layout(record: CheckoutLayoutRecord) -> CheckoutLayout:
    return read_record(record).layout


async def list_records(session: AsyncSession, *, lock: bool = False) -> list[CheckoutLayoutRecord]:
    query = select(CheckoutLayoutRecord).order_by(CheckoutLayoutRecord.id)
    rows = await session.scalars(query.with_for_update() if lock else query)
    return list(rows.all())


async def get_record(
    session: AsyncSession, key: str, *, lock: bool = False
) -> CheckoutLayoutRecord | None:
    """`lock` holds the row till the end: a template is never activated while it is deleted."""

    query = select(CheckoutLayoutRecord).where(CheckoutLayoutRecord.key == key)
    return await session.scalar(query.with_for_update() if lock else query)


async def stored_keys(session: AsyncSession) -> set[str]:
    return set((await session.scalars(select(CheckoutLayoutRecord.key))).all())


async def get_active_key(session: AsyncSession) -> str | None:
    return await session.scalar(
        select(CheckoutLayoutState.active_key).where(CheckoutLayoutState.id == 1)
    )


async def set_active_key(session: AsyncSession, key: str | None) -> None:
    state = await session.get(CheckoutLayoutState, 1)
    now = datetime.now(UTC)
    if state is None:
        session.add(CheckoutLayoutState(id=1, active_key=key, updated_at=now))
    else:
        state.active_key = key
        state.updated_at = now


async def layout_by_key(session: AsyncSession, key: str) -> CheckoutLayout | None:
    if key in BUILTIN_LAYOUTS:
        return builtin_layout(key)
    record = await get_record(session, key)
    return record_layout(record) if record else None


async def save_record(
    session: AsyncSession,
    *,
    key: str,
    draft: CheckoutLayoutDraft,
    stored: dict[str, Any],
    record: CheckoutLayoutRecord | None = None,
) -> CheckoutLayoutRecord:
    now = datetime.now(UTC)
    if record is None:
        record = CheckoutLayoutRecord(key=key, created_at=now)
        session.add(record)
    record.name = dict(draft.name or {})
    record.based_on = draft.based_on
    record.layout = stored
    record.updated_at = now
    await session.flush()
    return record


async def delete_record(session: AsyncSession, key: str) -> bool:
    record = await get_record(session, key, lock=True)
    if record is None:
        return False
    await session.delete(record)
    await session.flush()
    return True


@dataclass
class _ActiveLayoutCache:
    loaded: bool = False
    retry_at: float = 0.0
    payload: dict[str, Any] | None = None
    generation: int = 0


_ACTIVE = _ActiveLayoutCache()


def invalidate_active_layout_cache() -> None:
    """Drop the cached active layout; every write to layouts or the active key calls this."""

    _ACTIVE.loaded = False
    _ACTIVE.retry_at = 0.0
    _ACTIVE.payload = None
    _ACTIVE.generation += 1


def cached_active_layout() -> dict[str, Any] | None:
    """The active layout for the Mini App config, or `None` (classic) until loaded."""

    return _ACTIVE.payload if _ACTIVE.loaded else None


def active_layout_payload(layout: CheckoutLayout | None) -> dict[str, Any] | None:
    if layout is None or layout.key == CLASSIC_KEY:
        return None
    return layout_payload(layout)


async def load_active_layout(session_factory: sessionmaker) -> dict[str, Any] | None:
    """Read the active layout once per process; later page loads use memory only."""

    if _ACTIVE.loaded or time.monotonic() < _ACTIVE.retry_at:
        return cached_active_layout()
    generation = _ACTIVE.generation
    try:
        async with session_factory() as session:
            key = await get_active_key(session)
            layout = await layout_by_key(session, key) if key else None
            payload = active_layout_payload(layout)
            if layout is not None and payload is not None:
                # A picture this store does not have (an imported template, a deletion while
                # it was saved) gives its place to the automatic one, not to a broken image.
                payload = without_pictures(payload, await missing_pictures(session, layout))
    except Exception as exc:
        logger.warning("Could not load the active checkout layout (%s)", type(exc).__name__)
        _ACTIVE.retry_at = time.monotonic() + _RETRY_AFTER_FAILURE_SECONDS
        return None
    if generation == _ACTIVE.generation:
        _ACTIVE.payload = payload
        _ACTIVE.loaded = True
    return payload
