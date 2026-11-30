from aiohttp import web
from pydantic import ValidationError

from bot.app.web.context import get_server_status_service, get_settings
from bot.services.banner_appearance import MaintenanceAppearance

from .common import _require_user_id
from .response_helpers import json_response


async def server_status_route(request: web.Request) -> web.Response:
    _require_user_id(request)
    status = await get_server_status_service(request).get_status()
    try:
        style = MaintenanceAppearance.model_validate_json(
            get_settings(request).SERVER_STATUS_MAINTENANCE_APPEARANCE_JSON
        )
    except ValidationError:
        style = MaintenanceAppearance()
    return json_response(
        {
            "ok": True,
            **status.model_dump(mode="json", by_alias=True),
            "maintenance_appearance": style.model_dump(mode="json"),
        }
    )
