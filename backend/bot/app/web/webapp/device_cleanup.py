"""Read and change the authenticated account's cleanup preference."""

from aiohttp import web

from bot.app.web.context import get_session_factory, get_settings
from bot.app.web.http_contracts import HttpBodyModel
from bot.app.web.request_parsing import parse_body_or_400
from db.dal import user_dal

from .common import _json_error, _require_user_id
from .response_helpers import json_response


class DeviceCleanupBody(HttpBodyModel):
    enabled: bool


async def device_cleanup_route(request: web.Request) -> web.Response:
    user_id = _require_user_id(request)
    available = bool(get_settings(request).MY_DEVICES_SECTION_ENABLED)
    change = (
        await parse_body_or_400(request, DeviceCleanupBody) if request.method == "PUT" else None
    )
    if change and change.enabled and not available:
        return _json_error(404, "devices_disabled", "Devices section is disabled")
    async with get_session_factory(request)() as session, session.begin():
        fetch = user_dal.lock_user_by_id if change else user_dal.get_user_by_id
        user = await fetch(session, user_id)
        if not user or user.is_banned:
            return _json_error(403, "access_denied", "Access denied")
        if change:
            user.inactive_device_cleanup = change.enabled
        return json_response(
            {"ok": True, "enabled": bool(user.inactive_device_cleanup), "available": available}
        )


async def set_device_cleanup_route(request: web.Request) -> web.Response:
    return await device_cleanup_route(request)
