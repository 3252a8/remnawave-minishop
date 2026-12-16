"""Read the durable results of a registered transport without exposing other channels."""

from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import select

from bot.plugins.packages import generation_is_current
from db.broadcast_models import AdminBroadcastDelivery

from .contracts import BroadcastChannel, BroadcastStatus, ExtensionError
from .registry import get_registry

if TYPE_CHECKING:
    from bot.plugins.spec import PluginContext


def registered_channels() -> dict[str, BroadcastChannel]:
    if not generation_is_current():
        return {}
    return {
        f"{owner}:{channel.id}": channel
        for owner, entry in get_registry().owners().items()
        for channel in entry.contributions.broadcast_channels
    }


async def list_deliveries(
    ctx: PluginContext,
    channel: BroadcastChannel,
    broadcast_id: int,
    *,
    after_id: int = 0,
    limit: int = 100,
) -> list[BroadcastStatus]:
    """Use the exact contribution instance, not a caller-supplied channel name."""
    key = next((name for name, spec in registered_channels().items() if spec is channel), None)
    if key is None:
        raise ExtensionError("unknown_broadcast_channel")
    if not 1 <= limit <= 500:
        raise ValueError("invalid_limit")
    row = AdminBroadcastDelivery
    query = (
        select(row.broadcast_id, row.delivery_id, row.user_id, row.status, row.error)
        .where(row.broadcast_id == broadcast_id, row.channel == key, row.delivery_id > after_id)
        .order_by(row.delivery_id)
        .limit(limit)
    )
    async with ctx.require_session_factory()() as session:
        return [BroadcastStatus(*values) for values in await session.execute(query)]
