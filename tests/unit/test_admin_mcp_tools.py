import json
import unittest
from datetime import UTC, datetime
from typing import Any
from unittest.mock import AsyncMock, patch

from bot.app.web.admin_mcp.catalog import (
    AdminArea,
    AdminCatalog,
    AdminOperation,
    inline_schema,
)
from bot.app.web.admin_mcp.protocol import ToolCallError
from bot.app.web.admin_mcp.tools import TOOL_DEFINITIONS, AdminMcpServer, DispatchResult
from bot.services.admin_api_tokens import AdminApiTokenContext

SCHEMAS = {
    "ExtendBody": {
        "title": "ExtendBody",
        "type": "object",
        "properties": {
            "days": {"title": "Days", "type": "integer"},
            "title": {"type": "string", "default": {"title": "kept"}},
        },
    }
}


def _operation(
    operation_id: str,
    method: str,
    path: str,
    *,
    area: str,
    spec: dict[str, Any] | None = None,
) -> AdminOperation:
    return AdminOperation(
        operation_id=operation_id,
        method=method,
        path=path,
        area=area,
        access="read" if method == "GET" else "write",
        summary=operation_id.replace("_", " ").title(),
        spec=spec or {},
    )


CATALOG = AdminCatalog(
    operations=(
        _operation("get_admin_users_route", "GET", "/api/admin/users", area="users"),
        _operation(
            "post_admin_user_extend_route",
            "POST",
            "/api/admin/users/{user_id:\\d+}/extend",
            area="users",
            spec={
                "parameters": [
                    {
                        "name": "user_id",
                        "in": "path",
                        "required": True,
                        "schema": {"type": "integer"},
                    }
                ],
                "requestBody": {
                    "required": True,
                    "content": {
                        "application/json": {"schema": {"$ref": "#/components/schemas/ExtendBody"}}
                    },
                },
                "responses": {
                    "200": {"content": {"application/json": {"schema": {"type": "object"}}}}
                },
            },
        ),
        _operation(
            "post_admin_backups_upload_route",
            "POST",
            "/api/admin/backups/upload",
            area="backups",
            spec={"requestBody": {"content": {"multipart/form-data": {"schema": {}}}}},
        ),
        _operation("get_admin_payments_route", "GET", "/api/admin/payments", area="payments"),
    ),
    schemas=SCHEMAS,
    areas=(
        AdminArea("backups", read_operations=0, write_operations=1),
        AdminArea("payments", read_operations=1, write_operations=0),
        AdminArea("users", read_operations=1, write_operations=1),
    ),
)


def _context(*scopes: str) -> AdminApiTokenContext:
    return AdminApiTokenContext(
        token_id=7,
        name="Claude Code",
        owner_user_id=42,
        scopes=scopes,
        expires_at=datetime(2027, 1, 1, tzinfo=UTC),
    )


class _Dispatcher:
    def __init__(self, result: DispatchResult) -> None:
        self.result = result
        self.calls: list[tuple[str, str, list[tuple[str, str]], Any]] = []

    async def __call__(
        self, method: str, path: str, query: list[tuple[str, str]], body: Any
    ) -> DispatchResult:
        self.calls.append((method, path, query, body))
        return self.result


def _server(
    *scopes: str, result: DispatchResult | None = None
) -> tuple[AdminMcpServer, _Dispatcher]:
    dispatcher = _Dispatcher(
        result or DispatchResult(status=200, content_type="application/json", body=b'{"ok": true}')
    )
    server = AdminMcpServer(
        catalog=CATALOG, context=_context(*scopes), dispatcher=dispatcher, version="test"
    )
    return server, dispatcher


def _data(result: dict[str, Any]) -> Any:
    return json.loads(result["content"][0]["text"])


class AdminMcpToolTests(unittest.IsolatedAsyncioTestCase):
    def test_tool_list_is_stable_and_annotated(self):
        server, _ = _server("*")
        names = [tool["name"] for tool in server.list_tools()]
        self.assertEqual(
            names,
            [
                "get_access_overview",
                "search_admin_operations",
                "describe_admin_operation",
                "call_admin_operation",
            ],
        )
        self.assertEqual(server.list_tools(), [dict(tool) for tool in TOOL_DEFINITIONS])
        call_tool = server.list_tools()[3]
        self.assertTrue(call_tool["annotations"]["destructiveHint"])

    async def test_overview_reports_scopes_per_area(self):
        server, _ = _server("*:read", "users:write")
        result = await server.call_tool("get_access_overview", {})
        data = result["structuredContent"]
        self.assertEqual(data["token"]["name"], "Claude Code")
        self.assertEqual(data["acts_as_user_id"], 42)
        by_area = {area["area"]: area for area in data["areas"]}
        self.assertTrue(by_area["users"]["can_write"])
        self.assertTrue(by_area["payments"]["can_read"])
        self.assertFalse(by_area["payments"]["can_write"])
        self.assertEqual(by_area["backups"]["high_risk"], ["write"])
        self.assertIn("roles", data["never_available_to_tokens"])

    async def test_search_ranks_by_matched_terms_and_hides_disallowed(self):
        server, _ = _server("users:read")
        result = await server.call_tool("search_admin_operations", {"query": "users extend"})
        ids = [item["operation_id"] for item in result["structuredContent"]["operations"]]
        self.assertEqual(ids, ["get_admin_users_route"])

        everything = await server.call_tool(
            "search_admin_operations", {"query": "users extend", "only_allowed": False}
        )
        ranked = everything["structuredContent"]["operations"]
        self.assertEqual(ranked[0]["operation_id"], "post_admin_user_extend_route")
        self.assertFalse(ranked[0]["allowed"])

        by_area = await server.call_tool(
            "search_admin_operations", {"area": "payments", "only_allowed": False}
        )
        self.assertEqual(by_area["structuredContent"]["total"], 1)

    async def test_describe_inlines_request_schema(self):
        server, _ = _server("*")
        result = await server.call_tool(
            "describe_admin_operation", {"operation_id": "post_admin_user_extend_route"}
        )
        data = result["structuredContent"]
        self.assertEqual(data["required_scope"], "users:write")
        self.assertEqual(data["path_parameters"][0]["name"], "user_id")
        schema = data["request_body"]["schema"]
        self.assertEqual(schema["properties"]["days"], {"type": "integer"})
        self.assertEqual(schema["properties"]["title"]["default"], {"title": "kept"})
        self.assertNotIn("title", {key for key in schema if key != "properties"})

    async def test_describe_marks_file_uploads_as_not_callable(self):
        server, _ = _server("*", "backups:write")
        result = await server.call_tool(
            "describe_admin_operation", {"operation_id": "post_admin_backups_upload_route"}
        )
        self.assertFalse(result["structuredContent"]["request_body"]["callable_over_mcp"])

    async def test_unknown_operation_is_a_tool_error_the_agent_can_read(self):
        server, _ = _server("*")
        result = await server.call_tool("describe_admin_operation", {"operation_id": "nope"})
        self.assertTrue(result["isError"])
        self.assertEqual(_data(result)["error"], "unknown_operation")

    async def test_call_refuses_operations_outside_the_token_scopes(self):
        server, dispatcher = _server("*:read")
        result = await server.call_tool(
            "call_admin_operation",
            {"operation_id": "post_admin_user_extend_route", "path_params": {"user_id": 5}},
        )
        self.assertTrue(result["isError"])
        self.assertEqual(_data(result)["error"], "insufficient_scope")
        self.assertEqual(dispatcher.calls, [])

    async def test_call_expands_path_and_forwards_query_and_body(self):
        server, dispatcher = _server("users:write")
        result = await server.call_tool(
            "call_admin_operation",
            {
                "operation_id": "post_admin_user_extend_route",
                "path_params": {"user_id": 5},
                "query": {"notify": True, "tag": ["a", "b"], "skip": None},
                "body": {"days": 30},
            },
        )
        self.assertEqual(
            dispatcher.calls,
            [
                (
                    "POST",
                    "/api/admin/users/5/extend",
                    [("notify", "true"), ("tag", "a"), ("tag", "b")],
                    {"days": 30},
                )
            ],
        )
        self.assertFalse(result["isError"])
        self.assertEqual(result["structuredContent"]["response"], {"ok": True})

    async def test_call_validates_path_parameters(self):
        server, dispatcher = _server("users:write")
        for path_params in ({}, {"user_id": "abc"}, {"user_id": "5/../roles"}):
            with self.subTest(path_params=path_params):
                result = await server.call_tool(
                    "call_admin_operation",
                    {"operation_id": "post_admin_user_extend_route", "path_params": path_params},
                )
                self.assertTrue(result["isError"])
                self.assertEqual(_data(result)["error"], "invalid_path_params")
        self.assertEqual(dispatcher.calls, [])

    async def test_call_rejects_non_segment_values_before_dispatch(self):
        server, dispatcher = _server("users:write")
        for value in (".", "..", "a/b", "a\\b"):
            result = await server.call_tool(
                "call_admin_operation",
                {"operation_id": "post_admin_user_extend_route", "path_params": {"user_id": value}},
            )
            self.assertEqual(_data(result)["error"], "invalid_path_params")
        self.assertEqual(dispatcher.calls, [])

    async def test_timeout_returns_a_tool_error_without_replaying_the_request(self):
        server, _ = _server("users:read")
        with patch.object(server, "_dispatcher", AsyncMock(side_effect=TimeoutError)) as dispatch:
            result = await server.call_tool(
                "call_admin_operation", {"operation_id": "get_admin_users_route"}
            )
        self.assertEqual(_data(result)["error"], "dispatch_failed")
        dispatch.assert_awaited_once()

    async def test_call_refuses_file_uploads(self):
        server, dispatcher = _server("backups:write")
        result = await server.call_tool(
            "call_admin_operation", {"operation_id": "post_admin_backups_upload_route"}
        )
        self.assertEqual(_data(result)["error"], "upload_not_supported")
        self.assertEqual(dispatcher.calls, [])

    async def test_http_errors_and_binary_responses_are_reported(self):
        denied = DispatchResult(
            status=403,
            content_type="application/json; charset=utf-8",
            body=b'{"ok": false, "error": "insufficient_scope"}',
        )
        server, _ = _server("*", result=denied)
        result = await server.call_tool(
            "call_admin_operation", {"operation_id": "get_admin_payments_route"}
        )
        self.assertTrue(result["isError"])
        self.assertEqual(result["structuredContent"]["status"], 403)

        binary = DispatchResult(status=200, content_type="application/gzip", body=b"\x1f\x8b" * 10)
        server, _ = _server("*", result=binary)
        result = await server.call_tool(
            "call_admin_operation", {"operation_id": "get_admin_payments_route"}
        )
        self.assertEqual(result["structuredContent"]["response"]["bytes"], 20)

    async def test_unknown_tool_is_a_protocol_error(self):
        server, _ = _server("*")
        with self.assertRaises(ToolCallError):
            await server.call_tool("drop_database", {})


class InlineSchemaTests(unittest.TestCase):
    def test_recursive_references_stop_instead_of_looping(self):
        schemas = {
            "Node": {
                "type": "object",
                "properties": {"child": {"$ref": "#/components/schemas/Node"}},
            }
        }
        inlined = inline_schema({"$ref": "#/components/schemas/Node"}, schemas)
        self.assertEqual(inlined["properties"]["child"]["description"], "See schema Node.")


if __name__ == "__main__":
    unittest.main()
