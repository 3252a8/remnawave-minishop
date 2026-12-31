from typing import get_args

from aiohttp import web
from sqlalchemy import and_
from sqlalchemy.orm import sessionmaker

from bot.app.web.context import (
    get_session_factory,
)
from bot.app.web.route_contracts import RouteContract, ok_envelope_for, register_contract
from bot.services.reward_journal import journal_reward, journal_rewards
from db.dal import message_log_dal
from db.dal.message_log_filters import (
    LogEventGroup,
    log_group_condition,
    log_person_condition,
)

from .auth import _require_admin_user_id
from .common import _error, _ok, _serialize_log
from .schemas import AdminLogsListOut, LogOut, LogRewardOut
from .user_briefs import load_user_briefs

_LOG_GROUPS: tuple[LogEventGroup, ...] = get_args(LogEventGroup)

register_contract(
    "admin_logs_route",
    RouteContract(
        response_schema=ok_envelope_for(AdminLogsListOut),
        models=(AdminLogsListOut, LogOut, LogRewardOut),
        query_parameters=(
            {
                "name": "search",
                "in": "query",
                "required": False,
                "description": "Name, username, email or ID of a person on either side.",
                "schema": {"type": "string"},
            },
            {
                "name": "group",
                "in": "query",
                "required": False,
                "description": "Only events of this topic.",
                "schema": {"type": "string", "enum": list(_LOG_GROUPS)},
            },
            {
                "name": "user_id",
                "in": "query",
                "required": False,
                "description": "Only events of this internal user ID.",
                "schema": {"type": "integer"},
            },
        ),
    ),
)


async def admin_logs_route(request: web.Request) -> web.Response:
    _require_admin_user_id(request)
    async_session_factory: sessionmaker = get_session_factory(request)

    page = max(0, int(request.query.get("page", 0) or 0))
    page_size = min(200, max(1, int(request.query.get("page_size", 50) or 50)))
    user_filter = request.query.get("user_id")
    sort = str(request.query.get("sort") or "date_desc").lower()
    search = str(request.query.get("search") or "").strip()[:160]
    group_name = str(request.query.get("group") or "")
    group = next((name for name in _LOG_GROUPS if name == group_name), None)
    if group_name and group is None:
        return _error(400, "invalid_log_group")

    async with async_session_factory() as session:
        conditions = []
        if user_filter:
            try:
                conditions.append(message_log_dal.user_logs_condition(int(user_filter)))
            except (TypeError, ValueError):
                return _error(400, "invalid_user_id")
        if group:
            conditions.append(log_group_condition(group))
        person = await log_person_condition(session, search) if search else None
        if person is not None:
            conditions.append(person)
        condition = and_(*conditions) if conditions else None
        entries = await message_log_dal.get_all_message_logs(
            session, page_size, page * page_size, sort=sort, condition=condition
        )
        total = await message_log_dal.count_all_message_logs(session, condition)
        # Reward lines carry their terms, so the panel can word them in the admin's language.
        rewards = await journal_rewards(session, entries)
        people = await load_user_briefs(
            session, (uid for entry in entries for uid in (entry.user_id, entry.target_user_id))
        )

    return _ok(
        {
            "logs": [
                _serialize_log(entry, journal_reward(entry, rewards), people) for entry in entries
            ],
            "page": page,
            "page_size": page_size,
            "total": int(total or 0),
        }
    )
