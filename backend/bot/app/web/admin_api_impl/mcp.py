"""The admin MCP endpoint: agents holding an API token connect here."""

from __future__ import annotations

from functools import cache
from typing import Any, Literal

from aiohttp import web
from pydantic import BaseModel

from bot.app.web.admin_mcp.catalog import admin_catalog_for
from bot.app.web.admin_mcp.dispatch import make_loopback_dispatcher
from bot.app.web.admin_mcp.protocol import INVALID_REQUEST, handle_mcp_post
from bot.app.web.admin_mcp.tools import AdminMcpServer
from bot.app.web.context import ADMIN_API_TOKEN, get_settings
from bot.app.web.response_helpers import json_response
from bot.app.web.route_contracts import RouteContract, register_contract, schema_ref
from bot.app.web.webapp.csrf_origin import browser_origin_allowed
from bot.services.admin_api_tokens import bearer_admin_api_token
from bot.utils.app_version import resolve_app_version


class AdminMcpMessage(BaseModel):
    """One JSON-RPC 2.0 request or notification of the Model Context Protocol."""

    jsonrpc: Literal["2.0"]
    id: int | str | None = None
    method: str
    params: dict[str, Any] | None = None


class AdminMcpReply(BaseModel):
    """A JSON-RPC 2.0 response; notifications are answered with 202 and no body."""

    jsonrpc: Literal["2.0"]
    id: int | str | None = None
    result: dict[str, Any] | None = None
    error: dict[str, Any] | None = None


register_contract(
    "admin_mcp_route",
    RouteContract(
        request_model=AdminMcpMessage,
        response_schema=schema_ref(AdminMcpReply),
        models=(AdminMcpMessage, AdminMcpReply),
        wire_protocol="json-rpc",
    ),
)


@cache
def _server_version() -> str:
    return resolve_app_version() or "dev"


async def admin_mcp_route(request: web.Request) -> web.StreamResponse:
    context = request.get(ADMIN_API_TOKEN)
    secret = bearer_admin_api_token(request.headers.get("Authorization", ""))
    if context is None or secret is None:
        return json_response(
            {"ok": False, "error": "api_token_required", "message": "api_token_required"},
            status=401,
            headers={"WWW-Authenticate": 'Bearer realm="minishop-admin"'},
        )
    if request.headers.get("Origin") is not None and not browser_origin_allowed(
        request, get_settings(request)
    ):
        return json_response(
            {
                "jsonrpc": "2.0",
                "error": {"code": INVALID_REQUEST, "message": "Origin not allowed"},
            },
            status=403,
        )

    server = AdminMcpServer(
        catalog=admin_catalog_for(request.app),
        context=context,
        dispatcher=make_loopback_dispatcher(request, secret),
        version=_server_version(),
    )
    outcome = await handle_mcp_post(server, request.headers, await request.read())
    if outcome.body is None:
        return web.Response(status=outcome.status)
    return json_response(outcome.body, status=outcome.status, headers=outcome.headers or None)
