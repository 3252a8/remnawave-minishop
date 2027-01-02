"""The picture of the customer who shares access, for the person they share it with."""

from __future__ import annotations

import asyncio
import base64
import io
import logging

from aiohttp import web
from PIL import Image
from sqlalchemy.ext.asyncio import AsyncSession

from bot.app.web.context import get_session_factory
from db.dal import family_dal, user_dal
from db.models import UserTelegramAvatar

from .common import _require_user_id, _telegram_avatar_url

logger = logging.getLogger(__name__)

# Drawn at 96 CSS pixels at most.
_EMBEDDED_SIDE = 192


async def owner_avatar_url(session: AsyncSession, owner_id: int) -> str | None:
    """The address of ``family_avatar_route``; it changes together with the picture."""
    avatar = await user_dal.get_user_telegram_avatar(session, owner_id, metadata_only=True)
    version = _telegram_avatar_url(avatar).partition("?")[2]
    return f"/api/family/avatar?{version}" if version else None


def _shrink(image_bytes: bytes) -> str | None:
    try:
        with Image.open(io.BytesIO(image_bytes)) as image:
            picture = image.convert("RGB")
        picture.thumbnail((_EMBEDDED_SIDE, _EMBEDDED_SIDE))
        output = io.BytesIO()
        picture.save(output, "JPEG", quality=85)
    except Exception:
        logger.warning("The picture of an inviting customer cannot be read", exc_info=True)
        return None
    return f"data:image/jpeg;base64,{base64.b64encode(output.getvalue()).decode()}"


async def embedded_avatar(avatar: UserTelegramAvatar | None) -> str | None:
    """A small copy inside the answer: an address would need an account or show the link."""
    if avatar is None:
        return None
    return await asyncio.to_thread(_shrink, bytes(avatar.image_bytes))


async def family_avatar_route(request: web.Request) -> web.Response:
    """Only for the person who uses the access now."""
    user_id = _require_user_id(request)
    async with get_session_factory(request)() as session:
        member = await family_dal.active_for_member(session, user_id)
        avatar = (
            await user_dal.get_user_telegram_avatar(session, int(member.owner_id))
            if member is not None
            else None
        )
    if avatar is None:
        raise web.HTTPNotFound(text="avatar_not_cached")
    return web.Response(
        body=bytes(avatar.image_bytes),
        content_type=avatar.content_type or "image/jpeg",
        headers={"Cache-Control": "private, max-age=3600"},
    )
