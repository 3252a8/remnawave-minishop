"""Plugin transport boundary for draft validation, audience selection and delivery."""

from __future__ import annotations

import asyncio
import logging

from sqlalchemy.ext.asyncio import AsyncSession

from bot.plugins.extensions import (
    BroadcastChannel,
    BroadcastMessage,
    BroadcastRejected,
    BroadcastStatus,
)
from bot.plugins.extensions.broadcasts import registered_channels
from bot.plugins.packages import generation_is_current
from bot.services.message_composition import (
    MESSAGE_CHANNELS,
    MessageValidationError,
    normalize_message_channels,
)
from db.dal import user_broadcast_dal

logger = logging.getLogger(__name__)


def prepare(channel: BroadcastChannel, text: str, language: str) -> str:
    if channel.prepare is None:
        return text
    try:
        prepared = channel.prepare(text, language)
        if isinstance(prepared, str):
            return prepared
    except BroadcastRejected as exc:
        raise MessageValidationError(
            "broadcast_channel_rejected", f"{channel.label} · {language} · {str(exc)[:300]}"
        ) from exc
    except Exception:
        logger.warning("Broadcast preparation failed for channel %s", channel.id)
    raise MessageValidationError("broadcast_channel_unavailable", channel.label)


def validate_channels(raw: list[str], texts: dict[str, str]) -> list[str]:
    catalog = registered_channels()
    channels = normalize_message_channels(raw, additional=tuple(catalog))
    for key in channels:
        if channel := catalog.get(key):
            for language, text in (texts or {"": ""}).items():
                prepare(channel, text, language)
    return channels


async def plugin_recipients(
    session: AsyncSession,
    channels: list[str],
    user_ids: list[int],
) -> dict[str, set[int]]:
    keys = [key for key in channels if key not in MESSAGE_CHANNELS]
    if not keys:
        return {}
    catalog = registered_channels()
    candidates = await user_broadcast_dal.eligible_plugin_recipients(session, user_ids)
    selected: dict[str, set[int]] = {}
    for key in keys:
        channel = catalog.get(key)
        if channel is None:
            raise MessageValidationError("broadcast_channel_unavailable", key)
        try:
            async with asyncio.timeout(10):
                users = await channel.recipients(tuple(sorted(candidates))) if candidates else set()
            selected[key] = candidates.intersection(users)
        except Exception as exc:
            raise MessageValidationError("broadcast_channel_unavailable", channel.label) from exc
    return selected


async def send(channel: BroadcastChannel, message: BroadcastMessage) -> str | None:
    """Only an explicit acknowledgement counts as success. Never persist raw exceptions."""
    if not generation_is_current():
        return "broadcast_channel_unavailable"
    try:
        async with asyncio.timeout(30):
            if await channel.send(message) is True:
                return None
    except BroadcastRejected as exc:
        return str(exc)[:300] or "broadcast_channel_rejected"
    except Exception:
        logger.warning(
            "Broadcast channel %s failed for delivery %s", channel.id, message.delivery_id
        )
    return "broadcast_delivery_failed"


async def notify(channel: BroadcastChannel, status: BroadcastStatus) -> None:
    if channel.on_result is None or not generation_is_current():
        return
    try:
        async with asyncio.timeout(5):
            await channel.on_result(status)
    except Exception:
        logger.warning("Broadcast result callback failed for delivery %s", status.delivery_id)
