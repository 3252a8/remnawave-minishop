"""Issue, use, scope-check and revoke an administrator API token end to end."""

import asyncio
import os
import uuid
import warnings
from collections.abc import Awaitable, Callable
from typing import Any

import pytest
from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer, unused_port
from aiohttp.web_exceptions import NotAppKeyWarning
from sqlalchemy import delete, select, text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from bot.app.web.admin_api_impl.api_tokens import (
    admin_api_token_create_route,
    admin_api_token_revoke_route,
    admin_api_tokens_list_route,
)
from bot.app.web.admin_api_impl.auth import _require_admin_user_id, admin_auth_middleware
from bot.app.web.admin_api_impl.mcp import admin_mcp_route
from bot.app.web.context import SESSION_FACTORY, SETTINGS
from bot.app.web.webapp_auth import create_webapp_session_token
from db.auth_models import AccountRole
from db.models import Base, MessageLog, User
from tests.support.settings_stub import settings_stub

DATABASE_URL = os.environ.get("CORE_PERFORMANCE_TEST_DATABASE_URL", "")
pytestmark = pytest.mark.skipif(not DATABASE_URL, reason="Disposable PostgreSQL URL is required")

OWNER, ADMIN, CUSTOMER = 1, 2, 3


async def _whoami(request: web.Request) -> web.Response:
    return web.json_response({"ok": True, "user_id": _require_admin_user_id(request)})


def _app(factory: Any, settings: Any) -> web.Application:
    app = web.Application(middlewares=[admin_auth_middleware])
    app[SETTINGS] = settings
    app[SESSION_FACTORY] = factory
    app.router.add_get("/api/admin/api-tokens", admin_api_tokens_list_route)
    app.router.add_post("/api/admin/api-tokens", admin_api_token_create_route)
    app.router.add_post(
        "/api/admin/api-tokens/{token_id:\\d+}/revoke", admin_api_token_revoke_route
    )
    app.router.add_get("/api/admin/users", _whoami)
    app.router.add_post("/api/admin/users/{user_id:\\d+}/note", _whoami)
    app.router.add_get("/api/admin/roles", _whoami)
    app.router.add_post("/api/admin/mcp", admin_mcp_route)
    return app


def run_flow(scenario: Callable[[TestClient, Any, Any], Awaitable[None]]) -> None:
    async def run() -> None:
        schema = "admin_api_token_flow_" + uuid.uuid4().hex
        admin = create_async_engine(DATABASE_URL)
        async with admin.begin() as connection:
            await connection.execute(text(f'CREATE SCHEMA "{schema}"'))
        engine = create_async_engine(
            DATABASE_URL, connect_args={"server_settings": {"search_path": schema}}
        )
        try:
            async with engine.begin() as connection:
                await connection.run_sync(Base.metadata.create_all)
            factory = async_sessionmaker(engine, expire_on_commit=False, autoflush=False)
            async with factory() as session:
                session.add_all(
                    [
                        User(user_id=OWNER, email="owner@example.com"),
                        User(user_id=ADMIN, username="helper"),
                        User(user_id=CUSTOMER),
                    ]
                )
                await session.flush()
                session.add_all(
                    [
                        AccountRole(user_id=OWNER, role="owner"),
                        AccountRole(user_id=ADMIN, role="admin"),
                    ]
                )
                await session.commit()
            port = unused_port()
            settings = settings_stub(
                WEBAPP_SESSION_SECRET="flow-session-secret",
                WEBAPP_SESSION_TTL_SECONDS=3600,
                WEBAPP_SERVER_HOST="127.0.0.1",
                WEBAPP_SERVER_PORT=port,
            )
            server = TestServer(_app(factory, settings), host="127.0.0.1", port=port)
            with warnings.catch_warnings():
                # Core admin auth stores its role flags under plain string keys.
                warnings.simplefilter("ignore", NotAppKeyWarning)
                async with TestClient(server) as client:
                    await scenario(client, factory, settings)
        finally:
            await engine.dispose()
            async with admin.begin() as connection:
                await connection.execute(text(f'DROP SCHEMA "{schema}" CASCADE'))
            await admin.dispose()

    asyncio.run(run())


def _session(settings: Any, user_id: int) -> dict[str, str]:
    return {"Authorization": f"Bearer {create_webapp_session_token(settings, user_id)}"}


def _bearer(secret: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {secret}"}


def test_token_lifecycle_through_the_admin_api() -> None:
    async def scenario(client: TestClient, factory: Any, settings: Any) -> None:
        owner = _session(settings, OWNER)
        created = await client.post(
            "/api/admin/api-tokens",
            json={"name": " Claude  Code ", "scopes": ["users:read"], "expires_in_days": 30},
            headers=owner,
        )
        assert created.status == 200
        body = await created.json()
        secret = body["secret"]
        token = body["token"]
        assert secret.startswith("msk_")
        assert token["name"] == "Claude Code"
        assert token["token_hint"] == secret[-4:]
        assert token["status"] == "active"
        assert token["scopes"] == ["users:read"]

        listing = await (await client.get("/api/admin/api-tokens", headers=owner)).json()
        assert [item["token_id"] for item in listing["tokens"]] == [token["token_id"]]
        assert {area["area"] for area in listing["areas"]} == {"users"}
        assert listing["mcp_path"] == "/api/admin/mcp"
        assert listing["is_owner"] is True

        read = await client.get("/api/admin/users", headers=_bearer(secret))
        assert read.status == 200
        assert (await read.json())["user_id"] == OWNER

        write = await client.post("/api/admin/users/5/note", headers=_bearer(secret))
        assert write.status == 403
        assert (await write.json())["required_scope"] == "users:write"

        for path in ("/api/admin/roles", "/api/admin/api-tokens"):
            denied = await client.get(path, headers=_bearer(secret))
            assert denied.status == 403

        minted = await client.post(
            "/api/admin/api-tokens",
            json={"name": "escalate", "scopes": ["*"]},
            headers=_bearer(secret),
        )
        assert minted.status == 403

        helper = _session(settings, ADMIN)
        helper_listing = await (await client.get("/api/admin/api-tokens", headers=helper)).json()
        assert helper_listing["tokens"] == []
        assert helper_listing["is_owner"] is False
        foreign = await client.post(
            f"/api/admin/api-tokens/{token['token_id']}/revoke", headers=helper
        )
        assert foreign.status == 403

        revoked = await client.post(
            f"/api/admin/api-tokens/{token['token_id']}/revoke", headers=owner
        )
        assert revoked.status == 200
        assert (await revoked.json())["token"]["status"] == "revoked"
        after = await client.get("/api/admin/users", headers=_bearer(secret))
        assert after.status == 401

        async with factory() as session:
            events = (
                await session.scalars(select(MessageLog.event_type).order_by(MessageLog.log_id))
            ).all()
        assert events == ["admin_api_token:created", "admin_api_token:revoked"]

    run_flow(scenario)


def test_invalid_requests_and_former_admins() -> None:
    async def scenario(client: TestClient, factory: Any, settings: Any) -> None:
        helper = _session(settings, ADMIN)
        for scopes, code in (
            (["roles:write"], "scope_not_grantable"),
            (["ghost:read"], "unknown_scope_area"),
            (["users"], "invalid_scope"),
        ):
            response = await client.post(
                "/api/admin/api-tokens", json={"name": "x", "scopes": scopes}, headers=helper
            )
            assert response.status == 400
            assert (await response.json())["error"] == code

        customer = await client.post(
            "/api/admin/api-tokens",
            json={"name": "x", "scopes": ["users:read"]},
            headers=_session(settings, CUSTOMER),
        )
        assert customer.status == 403

        created = await client.post(
            "/api/admin/api-tokens",
            json={"name": "helper", "scopes": ["*"], "expires_in_days": None},
            headers=helper,
        )
        assert created.status == 200
        body = await created.json()
        assert body["token"]["expires_at"] is None
        secret = body["secret"]
        assert (await client.get("/api/admin/users", headers=_bearer(secret))).status == 200

        async with factory() as session:
            await session.execute(delete(AccountRole).where(AccountRole.user_id == ADMIN))
            await session.commit()
        demoted = await client.get("/api/admin/users", headers=_bearer(secret))
        assert demoted.status == 403
        assert (await demoted.json())["error"] == "api_token_owner_not_admin"

    run_flow(scenario)


MODERN = "2026-07-28"


def _rpc(method: str, params: dict[str, Any] | None = None, *, modern: bool = True) -> Any:
    body: dict[str, Any] = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}}
    if modern:
        body["params"]["_meta"] = {
            "io.modelcontextprotocol/protocolVersion": MODERN,
            "io.modelcontextprotocol/clientCapabilities": {},
        }
    return body


def _mcp_headers(secret: str, method: str, name: str | None = None) -> dict[str, str]:
    headers = {**_bearer(secret), "MCP-Protocol-Version": MODERN, "Mcp-Method": method}
    if name is not None:
        headers["Mcp-Name"] = name
    return headers


def test_mcp_endpoint_runs_admin_operations_through_the_http_stack() -> None:
    async def scenario(client: TestClient, factory: Any, settings: Any) -> None:
        created = await client.post(
            "/api/admin/api-tokens",
            json={"name": "Agent", "scopes": ["users:write"]},
            headers=_session(settings, OWNER),
        )
        secret = (await created.json())["secret"]

        session_only = await client.post(
            "/api/admin/mcp", json=_rpc("tools/list"), headers=_session(settings, OWNER)
        )
        assert session_only.status == 401

        discover = await client.post(
            "/api/admin/mcp",
            json=_rpc("server/discover"),
            headers=_mcp_headers(secret, "server/discover"),
        )
        assert discover.status == 200
        assert MODERN in (await discover.json())["result"]["supportedVersions"]

        legacy = await client.post(
            "/api/admin/mcp",
            json=_rpc("initialize", {"protocolVersion": "2025-06-18"}, modern=False),
            headers=_bearer(secret),
        )
        assert (await legacy.json())["result"]["protocolVersion"] == "2025-06-18"

        async def call(name: str, arguments: dict[str, Any]) -> dict[str, Any]:
            response = await client.post(
                "/api/admin/mcp",
                json=_rpc("tools/call", {"name": name, "arguments": arguments}),
                headers=_mcp_headers(secret, "tools/call", name),
            )
            assert response.status == 200
            result: dict[str, Any] = (await response.json())["result"]
            return result

        overview = await call("get_access_overview", {})
        assert overview["structuredContent"]["token"]["name"] == "Agent"

        found = await call("search_admin_operations", {"query": "whoami", "access": "write"})
        operations = found["structuredContent"]["operations"]
        assert [item["path"] for item in operations] == ["/api/admin/users/{user_id}/note"]

        done = await call(
            "call_admin_operation",
            {"operation_id": operations[0]["operation_id"], "path_params": {"user_id": 5}},
        )
        assert done["isError"] is False
        assert done["structuredContent"]["response"] == {"ok": True, "user_id": OWNER}

        async with factory() as session:
            audit = (
                await session.scalars(
                    select(MessageLog.content).where(
                        MessageLog.event_type == "admin_api_token:write"
                    )
                )
            ).all()
        assert len(audit) == 1
        assert audit[0].startswith("POST /api/admin/users/{user_id}/note; status=200;")
        assert audit[0].endswith('"Agent" via MCP')

    run_flow(scenario)
