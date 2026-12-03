"""Hide the blacklist section from the admin menu while its display is turned off."""

import json
import logging
from collections.abc import Awaitable, Callable

from aiohttp import web
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from bot.app.web.context import get_session_factory

from .alerts import PLUGIN_ID
from .storage_models import Configuration

_RUNTIME_PATH = "/api/admin/plugins/runtime"
_SECTION_ID = "minishop-blacklist"
logger = logging.getLogger(__name__)


def hide_section(payload: dict[str, object]) -> None:
    """Keep the section route but drop it from the sidebar (`hideInNavigation`)."""
    plugins = payload.get("plugins")
    if not isinstance(plugins, list):
        return
    for plugin in plugins:
        if not isinstance(plugin, dict) or plugin.get("id") != PLUGIN_ID:
            continue
        sections = plugin.get("sections")
        if not isinstance(sections, list):
            continue
        for section in sections:
            if isinstance(section, dict) and section.get("id") == _SECTION_ID:
                section["hideInNavigation"] = True


def setup_runtime_menu(app: web.Application) -> None:
    @web.middleware
    async def runtime_menu(
        request: web.Request, handler: Callable[[web.Request], Awaitable[web.StreamResponse]]
    ) -> web.StreamResponse:
        if (
            request.method not in ("GET", "HEAD")
            or request.path != _RUNTIME_PATH
            or not request.get("admin_authorized")
        ):
            return await handler(request)
        response = await handler(request)
        if not (
            isinstance(response, web.Response)
            and response.status == 200
            and response.content_type == "application/json"
            and response.text
        ):
            return response
        try:
            async with get_session_factory(request)() as session:
                visible = await session.scalar(
                    select(Configuration.users_visible).where(Configuration.id == 1)
                )
        except SQLAlchemyError:
            logger.warning("Could not load the blacklist menu setting")
            return response
        if visible is not False:
            return response
        payload: object = json.loads(response.text)
        if isinstance(payload, dict) and payload.get("ok") is True:
            hide_section(payload)
            response.text = json.dumps(payload)
        return response

    app.middlewares.append(runtime_menu)
