# SQLAlchemy legacy Column declarations expose instance attributes as Column[T]
# to mypy; this DAL intentionally mutates loaded ORM instances.
# mypy: disable-error-code="assignment,arg-type,operator"

from __future__ import annotations

from collections.abc import Iterable
from datetime import UTC, datetime
from functools import cache
from typing import Any

from sqlalchemy import Select, bindparam, case, func, literal, select, union_all, update
from sqlalchemy.ext.asyncio import AsyncSession

from db.broadcast_models import AdminBroadcast, AdminBroadcastDelivery
from db.dal import user_broadcast_dal

DRAFT_STATUSES = ("draft", "draft_scheduled")
ACTIVE_BROADCAST_STATUSES = ("scheduled", "queued", "running")
FINAL_DELIVERY_STATUSES = ("sent", "failed")


def utc_now() -> datetime:
    return datetime.now(UTC)


async def create_broadcast(
    session: AsyncSession,
    *,
    actor_id: int | None,
    target: str,
    user_ids: list[int],
    channels: list[str],
    exclude_blocked_telegram: bool,
    texts: dict[str, str],
    email_subjects: dict[str, str],
    buttons: list[dict[str, Any]],
    scheduled_at: datetime,
    is_visible: bool = True,
    image_id: str | None = None,
    targets: list[str] | None = None,
    survey_id: int | None = None,
    plugin_recipients: dict[str, set[int]] | None = None,
) -> AdminBroadcast:
    recipient_ids: set[int] = set()
    total_deliveries = 0
    if "telegram" in channels:
        telegram_ids = {
            user_id
            for user_id, _ in await user_broadcast_dal.get_telegram_recipients_for_broadcast(
                session, user_ids, exclude_blocked=exclude_blocked_telegram
            )
        }
        recipient_ids.update(telegram_ids)
        total_deliveries += len(telegram_ids)
    if "email" in channels:
        email_ids = {
            user_id
            for user_id, _, _ in await user_broadcast_dal.get_email_recipients_for_broadcast(
                session, user_ids
            )
        }
        recipient_ids.update(email_ids)
        total_deliveries += len(email_ids)

    for selected in (plugin_recipients or {}).values():
        recipient_ids.update(selected)
        total_deliveries += len(selected)

    status = "scheduled" if scheduled_at > utc_now() else "queued"
    item = AdminBroadcast(
        survey_id=survey_id,
        created_by_admin_id=actor_id,
        status=status,
        is_visible=is_visible,
        target=target,
        targets=targets,
        channels=list(channels),
        exclude_blocked_telegram=bool(exclude_blocked_telegram),
        texts=dict(texts),
        email_subjects=dict(email_subjects),
        buttons=list(buttons),
        image_id=image_id,
        scheduled_at=scheduled_at,
        recipient_count=len(recipient_ids),
        total_deliveries=total_deliveries,
    )
    session.add(item)
    await session.commit()
    await session.refresh(item)
    return item


async def get_broadcast(
    session: AsyncSession,
    broadcast_id: int,
    *,
    include_deleted: bool = False,
    for_update: bool = False,
) -> AdminBroadcast | None:
    stmt = select(AdminBroadcast).where(AdminBroadcast.broadcast_id == broadcast_id)
    if not include_deleted:
        stmt = stmt.where(AdminBroadcast.deleted_at.is_(None))
    if for_update:
        stmt = stmt.with_for_update()
    return (await session.execute(stmt)).scalar_one_or_none()


async def list_broadcasts(session: AsyncSession, *, limit: int = 60) -> list[AdminBroadcast]:
    stmt = (
        select(AdminBroadcast)
        .where(AdminBroadcast.deleted_at.is_(None), AdminBroadcast.is_visible == True)
        .order_by(AdminBroadcast.created_at.desc(), AdminBroadcast.broadcast_id.desc())
        .limit(max(1, min(int(limit), 100)))
    )
    return list((await session.execute(stmt)).scalars().all())


def consume_draft(item: AdminBroadcast) -> None:
    item.deleted_at = utc_now()


async def list_drafts(session: AsyncSession, actor_id: int) -> list[AdminBroadcast]:
    stmt = (
        select(AdminBroadcast)
        .where(
            AdminBroadcast.status.in_(DRAFT_STATUSES),
            AdminBroadcast.created_by_admin_id == actor_id,
            AdminBroadcast.deleted_at.is_(None),
        )
        .order_by(AdminBroadcast.updated_at.desc(), AdminBroadcast.broadcast_id.desc())
    )
    return list((await session.execute(stmt)).scalars().all())


async def plugin_channel_stats(
    session: AsyncSession, ids: list[int]
) -> dict[int, dict[str, dict[str, int]]]:
    if not ids:
        return {}
    row = AdminBroadcastDelivery
    stmt = (
        select(row.broadcast_id, row.channel, row.status, func.count())
        .where(
            row.broadcast_id.in_(ids),
            row.channel.contains(":"),
            row.status.in_(FINAL_DELIVERY_STATUSES),
        )
        .group_by(row.broadcast_id, row.channel, row.status)
    )
    result: dict[int, dict[str, dict[str, int]]] = {}
    for broadcast_id, key, status, count in await session.execute(stmt):
        result.setdefault(broadcast_id, {}).setdefault(key, {})[status] = count
    return result


async def list_failed_deliveries(
    session: AsyncSession,
    broadcast_id: int,
    *,
    limit: int,
    offset: int,
) -> tuple[int, list[AdminBroadcastDelivery]]:
    condition = (
        AdminBroadcastDelivery.broadcast_id == broadcast_id,
        AdminBroadcastDelivery.status == "failed",
    )
    total = int(
        (
            await session.execute(
                select(func.count(AdminBroadcastDelivery.delivery_id)).where(*condition)
            )
        ).scalar_one()
        or 0
    )
    rows = (
        (
            await session.execute(
                select(AdminBroadcastDelivery)
                .where(*condition)
                .order_by(AdminBroadcastDelivery.delivery_id.asc())
                .limit(limit)
                .offset(offset)
            )
        )
        .scalars()
        .all()
    )
    return total, list(rows)


def _due_broadcasts(limit: int) -> Select:
    return (
        select(AdminBroadcast.broadcast_id, AdminBroadcast.scheduled_at.label("sort_at"))
        .where(
            AdminBroadcast.deleted_at.is_(None),
            AdminBroadcast.status.in_(("scheduled", "queued")),
            AdminBroadcast.scheduled_at <= bindparam("due_at"),
        )
        .order_by(AdminBroadcast.scheduled_at.asc(), AdminBroadcast.broadcast_id.asc())
        .limit(max(1, int(limit)))
    )


def _running_broadcasts(limit: int) -> Select:
    return (
        select(AdminBroadcast.broadcast_id, AdminBroadcast.updated_at.label("sort_at"))
        .where(
            AdminBroadcast.deleted_at.is_(None),
            AdminBroadcast.status == "running",
        )
        .order_by(AdminBroadcast.updated_at.asc(), AdminBroadcast.broadcast_id.asc())
        .limit(max(1, int(limit)))
    )


async def due_broadcast_ids(session: AsyncSession, *, limit: int = 3) -> list[int]:
    return list(await session.scalars(_due_broadcasts(limit), {"due_at": utc_now()}))


async def running_broadcast_ids(session: AsyncSession, *, limit: int = 20) -> list[int]:
    return list(await session.scalars(_running_broadcasts(limit)))


@cache
def _broadcast_poll() -> Select:
    due = _due_broadcasts(3).subquery()
    running = _running_broadcasts(20).subquery()
    queue = union_all(
        select(literal(True).label("due"), due),
        select(literal(False).label("due"), running),
    ).subquery()
    return select(queue.c.due, queue.c.broadcast_id).order_by(queue.c.sort_at, queue.c.broadcast_id)


async def poll_broadcast_ids(session: AsyncSession) -> tuple[list[int], list[int]]:
    rows = await session.execute(_broadcast_poll(), {"due_at": utc_now()})
    due_ids: list[int] = []
    running_ids: list[int] = []
    for is_due, broadcast_id in rows:
        (due_ids if is_due else running_ids).append(broadcast_id)
    return due_ids, running_ids


async def begin_broadcast(session: AsyncSession, broadcast_id: int) -> AdminBroadcast | None:
    item = await get_broadcast(session, broadcast_id, for_update=True)
    # Claim a broadcast exactly once. A second worker may have read the same
    # due id before this transaction committed, but it must not enqueue the
    # already-running delivery set again after waiting on the row lock.
    if item is None or item.status not in {"scheduled", "queued"}:
        return None
    if item.scheduled_at > utc_now():
        return None
    item.status = "running"
    item.started_at = item.started_at or utc_now()
    item.updated_at = utc_now()
    await session.commit()
    await session.refresh(item)
    return item


async def recover_interrupted_broadcasts(session: AsyncSession) -> int:
    """Requeue only deliveries whose in-memory sender vanished with the process."""

    recovered = int(
        (
            await session.execute(
                select(func.count(AdminBroadcastDelivery.delivery_id)).where(
                    AdminBroadcastDelivery.status == "queued"
                )
            )
        ).scalar_one()
        or 0
    )
    await session.execute(
        update(AdminBroadcastDelivery)
        .where(AdminBroadcastDelivery.status == "queued")
        .values(status="pending", queued_at=None)
    )
    await session.execute(
        update(AdminBroadcast)
        .where(
            AdminBroadcast.deleted_at.is_(None),
            AdminBroadcast.status == "running",
        )
        .values(status="queued", updated_at=utc_now())
    )
    await session.commit()
    return recovered


async def add_deliveries(
    session: AsyncSession,
    broadcast: AdminBroadcast,
    deliveries: Iterable[dict[str, Any]],
) -> list[AdminBroadcastDelivery]:
    existing_stmt = select(
        AdminBroadcastDelivery.user_id,
        AdminBroadcastDelivery.channel,
    ).where(AdminBroadcastDelivery.broadcast_id == broadcast.broadcast_id)
    existing = {(int(uid), str(channel)) for uid, channel in (await session.execute(existing_stmt))}
    for payload in deliveries:
        key = (int(payload["user_id"]), str(payload["channel"]))
        if key in existing:
            continue
        existing.add(key)
        session.add(
            AdminBroadcastDelivery(
                broadcast_id=broadcast.broadcast_id,
                user_id=key[0],
                channel=key[1],
                destination=str(payload["destination"]),
                language_code=payload.get("language_code"),
                status="failed" if payload.get("error") else "pending",
                error=payload.get("error"),
                finished_at=utc_now() if payload.get("error") else None,
            )
        )
    await session.flush()
    await refresh_broadcast_stats(session, int(broadcast.broadcast_id), commit=False)
    await session.commit()
    return await pending_deliveries(session, int(broadcast.broadcast_id))


async def pending_deliveries(
    session: AsyncSession,
    broadcast_id: int,
) -> list[AdminBroadcastDelivery]:
    stmt = (
        select(AdminBroadcastDelivery)
        .where(
            AdminBroadcastDelivery.broadcast_id == broadcast_id,
            AdminBroadcastDelivery.status == "pending",
        )
        .order_by(AdminBroadcastDelivery.delivery_id.asc())
    )
    return list((await session.execute(stmt)).scalars().all())


async def mark_delivery_queued(session: AsyncSession, delivery_id: int | list[int]) -> None:
    ids = [delivery_id] if isinstance(delivery_id, int) else delivery_id
    await session.execute(
        update(AdminBroadcastDelivery)
        .where(
            AdminBroadcastDelivery.delivery_id.in_(ids),
            AdminBroadcastDelivery.status == "pending",
        )
        .values(
            status="queued",
            attempts=AdminBroadcastDelivery.attempts + 1,
            queued_at=utc_now(),
            error=None,
        )
    )
    await session.commit()


async def mark_delivery_result(
    session: AsyncSession,
    delivery_id: int,
    *,
    success: bool,
    error: str | None = None,
) -> None:
    # A callback can win the race with a queue batch, or be retried.
    await session.execute(
        update(AdminBroadcastDelivery)
        .where(
            AdminBroadcastDelivery.delivery_id == delivery_id,
            AdminBroadcastDelivery.status.not_in(FINAL_DELIVERY_STATUSES),
        )
        .values(
            status="sent" if success else "failed",
            error=None if success else str(error or "delivery_failed")[:1000],
            attempts=case(
                (AdminBroadcastDelivery.status == "pending", AdminBroadcastDelivery.attempts + 1),
                else_=AdminBroadcastDelivery.attempts,
            ),
            finished_at=utc_now(),
        )
    )
    await session.commit()


async def refresh_broadcast_stats(
    session: AsyncSession,
    broadcast_id: int,
    *,
    commit: bool = True,
) -> AdminBroadcast | None:
    item = await get_broadcast(session, broadcast_id, include_deleted=True, for_update=True)
    if item is None:
        return None
    stmt = select(
        func.count(AdminBroadcastDelivery.delivery_id),
        func.count(func.distinct(AdminBroadcastDelivery.user_id)),
        func.coalesce(func.sum(case((AdminBroadcastDelivery.status == "sent", 1), else_=0)), 0),
        func.coalesce(func.sum(case((AdminBroadcastDelivery.status == "failed", 1), else_=0)), 0),
        func.coalesce(
            func.sum(
                case(
                    (
                        (AdminBroadcastDelivery.channel == "telegram")
                        & (AdminBroadcastDelivery.status == "sent"),
                        1,
                    ),
                    else_=0,
                )
            ),
            0,
        ),
        func.coalesce(
            func.sum(
                case(
                    (
                        (AdminBroadcastDelivery.channel == "telegram")
                        & (AdminBroadcastDelivery.status == "failed"),
                        1,
                    ),
                    else_=0,
                )
            ),
            0,
        ),
        func.coalesce(
            func.sum(
                case(
                    (
                        (AdminBroadcastDelivery.channel == "email")
                        & (AdminBroadcastDelivery.status == "sent"),
                        1,
                    ),
                    else_=0,
                )
            ),
            0,
        ),
        func.coalesce(
            func.sum(
                case(
                    (
                        (AdminBroadcastDelivery.channel == "email")
                        & (AdminBroadcastDelivery.status == "failed"),
                        1,
                    ),
                    else_=0,
                )
            ),
            0,
        ),
    ).where(AdminBroadcastDelivery.broadcast_id == broadcast_id)
    values = (await session.execute(stmt)).one()
    (
        item.total_deliveries,
        item.recipient_count,
        item.successful_deliveries,
        item.failed_deliveries,
        item.telegram_sent,
        item.telegram_failed,
        item.email_sent,
        item.email_failed,
    ) = (int(value or 0) for value in values)
    processed = int(item.successful_deliveries) + int(item.failed_deliveries)
    if item.status == "running" and processed >= int(item.total_deliveries):
        item.status = "completed" if int(item.failed_deliveries) == 0 else "completed_with_errors"
        item.finished_at = item.finished_at or utc_now()
    item.updated_at = utc_now()
    if commit:
        await session.commit()
        await session.refresh(item)
    return item


async def finish_empty_broadcast(session: AsyncSession, broadcast_id: int) -> None:
    item = await get_broadcast(session, broadcast_id, include_deleted=True, for_update=True)
    if item is None or item.status != "running":
        return
    item.status = "completed"
    item.finished_at = utc_now()
    item.updated_at = utc_now()
    await session.commit()


async def fail_broadcast(session: AsyncSession, broadcast_id: int, error: str) -> None:
    item = await get_broadcast(session, broadcast_id, include_deleted=True, for_update=True)
    if item is None:
        return
    item.status = "failed"
    item.last_error = str(error or "broadcast_failed")[:2000]
    item.finished_at = utc_now()
    item.updated_at = utc_now()
    await session.commit()


async def reschedule_broadcast(
    session: AsyncSession,
    broadcast_id: int,
    scheduled_at: datetime,
) -> AdminBroadcast | None:
    item = await get_broadcast(session, broadcast_id, for_update=True)
    if item is None or item.status not in {"scheduled", "queued"} or item.started_at is not None:
        return None
    item.scheduled_at = scheduled_at
    item.status = "scheduled" if scheduled_at > utc_now() else "queued"
    item.updated_at = utc_now()
    await session.commit()
    await session.refresh(item)
    return item


async def delete_broadcast(
    session: AsyncSession, broadcast_id: int, *, actor_id: int | None = None
) -> AdminBroadcast | None:
    item = await get_broadcast(session, broadcast_id, for_update=True)
    if item is None or (item.status in DRAFT_STATUSES and item.created_by_admin_id != actor_id):
        return None
    now = utc_now()
    item.deleted_at = now
    item.updated_at = now
    if item.status in ACTIVE_BROADCAST_STATUSES:
        item.status = "cancelled"
        item.finished_at = now
    await session.commit()
    return item
