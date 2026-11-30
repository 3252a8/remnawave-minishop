from aiohttp import web
from sqlalchemy.orm import sessionmaker
from sqlalchemy.sql.elements import ColumnElement

from bot.app.web.context import get_panel_service
from bot.services.user_selection import USER_FILTER_PARAMETERS as USER_FILTER_PARAMETERS
from bot.services.user_selection import user_filter_predicates


async def build_advanced_user_predicates(
    request: web.Request, sessions: sessionmaker
) -> tuple[ColumnElement[bool], ...]:
    filters = {key: request.query.get(key, "") for key in USER_FILTER_PARAMETERS}
    panel = (
        get_panel_service(request)
        if any(filters[k] for k in ("squad", "platform", "device", "client"))
        else None
    )
    return await user_filter_predicates(filters, sessions, panel)
