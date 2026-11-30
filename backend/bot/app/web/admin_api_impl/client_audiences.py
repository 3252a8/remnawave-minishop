from typing import Literal

from aiohttp import web
from pydantic import Field
from sqlalchemy import delete
from sqlalchemy.dialects.postgresql import insert

from bot.app.web.context import get_session_factory
from bot.app.web.http_contracts import HttpBodyModel, HttpResponseModel
from bot.app.web.request_parsing import parse_body_or_400
from bot.app.web.route_contracts import RouteContract, ok_envelope_for, register_contract
from bot.services.client_version_audiences import parse_client_rule
from db.client_audience import ClientAudience

from .auth import _require_admin_user_id
from .common import _error, _ok


class AdminClientAudienceBody(HttpBodyModel):
    target: str = Field(min_length=1, max_length=64)
    action: Literal["save", "remove"]


class AdminClientAudienceOut(HttpResponseModel):
    target: str


register_contract(
    "admin_client_audience_route",
    RouteContract(
        request_model=AdminClientAudienceBody,
        response_schema=ok_envelope_for(AdminClientAudienceOut),
        models=(AdminClientAudienceOut,),
    ),
)


async def admin_client_audience_route(request: web.Request) -> web.Response:
    _require_admin_user_id(request)
    body = await parse_body_or_400(request, AdminClientAudienceBody)
    rule = parse_client_rule(body.target.strip().lower())
    if rule is None:
        return _error(400, "invalid_client_audience")
    async with get_session_factory(request)() as session, session.begin():
        if body.action == "save":
            await session.execute(
                insert(ClientAudience).values(target=rule.target).on_conflict_do_nothing()
            )
        else:
            await session.execute(
                delete(ClientAudience).where(ClientAudience.target == rule.target)
            )
    return _ok({"target": rule.target})
