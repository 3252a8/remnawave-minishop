import base64
import json
import unittest
from typing import Any

from bot.app.web.admin_mcp.protocol import (
    HEADER_MISMATCH,
    INVALID_PARAMS,
    INVALID_REQUEST,
    METHOD_NOT_FOUND,
    PARSE_ERROR,
    SUPPORTED_VERSIONS,
    UNSUPPORTED_PROTOCOL_VERSION,
    ToolCallError,
    decode_header_value,
    handle_mcp_post,
)

MODERN = "2026-07-28"


class _FakeServer:
    def __init__(self) -> None:
        self.calls: list[tuple[str, dict[str, Any]]] = []

    @property
    def server_info(self) -> dict[str, Any]:
        return {"name": "minishop-admin", "version": "test"}

    @property
    def instructions(self) -> str:
        return "Use the tools."

    def list_tools(self) -> list[dict[str, Any]]:
        return [{"name": "echo", "inputSchema": {"type": "object"}}]

    async def call_tool(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        if name != "echo":
            raise ToolCallError(f"Unknown tool: {name}")
        self.calls.append((name, arguments))
        return {"content": [{"type": "text", "text": "hi"}], "isError": False}


def _body(method: str, params: dict[str, Any] | None = None, **extra: Any) -> bytes:
    message: dict[str, Any] = {"jsonrpc": "2.0", "method": method, **extra}
    if params is not None:
        message["params"] = params
    return json.dumps(message).encode()


def _modern_params(**params: Any) -> dict[str, Any]:
    return {
        **params,
        "_meta": {
            "io.modelcontextprotocol/protocolVersion": MODERN,
            "io.modelcontextprotocol/clientCapabilities": {},
        },
    }


def _modern_headers(method: str, name: str | None = None) -> dict[str, str]:
    headers = {"MCP-Protocol-Version": MODERN, "Mcp-Method": method}
    if name is not None:
        headers["Mcp-Name"] = name
    return headers


class LegacyEraTests(unittest.IsolatedAsyncioTestCase):
    async def test_initialize_echoes_a_supported_legacy_version(self):
        outcome = await handle_mcp_post(
            _FakeServer(),
            {},
            _body("initialize", {"protocolVersion": "2025-06-18", "capabilities": {}}, id=1),
        )
        self.assertEqual(outcome.status, 200)
        assert outcome.body is not None
        result = outcome.body["result"]
        self.assertEqual(result["protocolVersion"], "2025-06-18")
        self.assertEqual(result["capabilities"], {"tools": {"listChanged": False}})
        self.assertEqual(result["serverInfo"]["name"], "minishop-admin")
        self.assertNotIn("Mcp-Session-Id", outcome.headers)

    async def test_initialize_with_an_unknown_version_offers_the_latest_legacy_one(self):
        outcome = await handle_mcp_post(
            _FakeServer(), {}, _body("initialize", {"protocolVersion": "2030-01-01"}, id="a")
        )
        assert outcome.body is not None
        self.assertEqual(outcome.body["result"]["protocolVersion"], "2025-11-25")

    async def test_notifications_are_accepted_without_a_body(self):
        outcome = await handle_mcp_post(_FakeServer(), {}, _body("notifications/initialized"))
        self.assertEqual(outcome.status, 202)
        self.assertIsNone(outcome.body)

    async def test_legacy_requests_work_with_or_without_the_version_header(self):
        server = _FakeServer()
        for headers in ({}, {"MCP-Protocol-Version": "2025-11-25"}):
            with self.subTest(headers=headers):
                listed = await handle_mcp_post(server, headers, _body("tools/list", id=2))
                assert listed.body is not None
                self.assertEqual(listed.body["result"], {"tools": server.list_tools()})
                pinged = await handle_mcp_post(server, headers, _body("ping", id=3))
                assert pinged.body is not None
                self.assertEqual(pinged.body["result"], {})

    async def test_legacy_tool_call_has_no_modern_fields(self):
        server = _FakeServer()
        outcome = await handle_mcp_post(
            server, {}, _body("tools/call", {"name": "echo", "arguments": {"x": 1}}, id=4)
        )
        assert outcome.body is not None
        self.assertEqual(
            outcome.body["result"],
            {"content": [{"type": "text", "text": "hi"}], "isError": False},
        )
        self.assertEqual(server.calls, [("echo", {"x": 1})])

    async def test_unsupported_legacy_header_lists_supported_versions(self):
        outcome = await handle_mcp_post(
            _FakeServer(), {"mcp-protocol-version": "2024-11-05"}, _body("tools/list", id=5)
        )
        self.assertEqual(outcome.status, 400)
        assert outcome.body is not None
        self.assertEqual(outcome.body["error"]["code"], UNSUPPORTED_PROTOCOL_VERSION)
        self.assertEqual(
            outcome.body["error"]["data"],
            {"supported": list(SUPPORTED_VERSIONS), "requested": "2024-11-05"},
        )

    async def test_unknown_method_and_unknown_tool_are_json_rpc_errors(self):
        unknown = await handle_mcp_post(_FakeServer(), {}, _body("resources/list", id=6))
        self.assertEqual(unknown.status, 200)
        assert unknown.body is not None
        self.assertEqual(unknown.body["error"]["code"], METHOD_NOT_FOUND)

        bad_tool = await handle_mcp_post(
            _FakeServer(), {}, _body("tools/call", {"name": "nope", "arguments": {}}, id=7)
        )
        assert bad_tool.body is not None
        self.assertEqual(bad_tool.body["error"]["code"], INVALID_PARAMS)


class ModernEraTests(unittest.IsolatedAsyncioTestCase):
    async def test_discover_advertises_versions_capabilities_and_identity(self):
        outcome = await handle_mcp_post(
            _FakeServer(),
            _modern_headers("server/discover"),
            _body("server/discover", _modern_params(), id="discover-1"),
        )
        self.assertEqual(outcome.status, 200)
        assert outcome.body is not None
        result = outcome.body["result"]
        self.assertEqual(result["resultType"], "complete")
        self.assertEqual(result["supportedVersions"], list(SUPPORTED_VERSIONS))
        self.assertEqual(result["capabilities"], {"tools": {}})
        self.assertEqual(result["cacheScope"], "private")
        self.assertGreater(result["ttlMs"], 0)
        self.assertEqual(
            result["_meta"]["io.modelcontextprotocol/serverInfo"]["name"], "minishop-admin"
        )

    async def test_tools_list_and_call_carry_result_type(self):
        server = _FakeServer()
        listed = await handle_mcp_post(
            server, _modern_headers("tools/list"), _body("tools/list", _modern_params(), id=1)
        )
        assert listed.body is not None
        self.assertEqual(listed.body["result"]["resultType"], "complete")
        self.assertEqual(listed.body["result"]["tools"], server.list_tools())
        self.assertIn("ttlMs", listed.body["result"])

        called = await handle_mcp_post(
            server,
            _modern_headers("tools/call", "echo"),
            _body("tools/call", _modern_params(name="echo", arguments={}), id=2),
        )
        self.assertEqual(called.status, 200)
        assert called.body is not None
        self.assertEqual(called.body["result"]["resultType"], "complete")
        self.assertFalse(called.body["result"]["isError"])

    async def test_base64_encoded_tool_name_header_is_decoded(self):
        encoded = "=?base64?" + base64.b64encode(b"echo").decode() + "?="
        outcome = await handle_mcp_post(
            _FakeServer(),
            _modern_headers("tools/call", encoded),
            _body("tools/call", _modern_params(name="echo", arguments={}), id=3),
        )
        self.assertEqual(outcome.status, 200)

    async def test_header_validation_failures_are_400_header_mismatch(self):
        params = _modern_params(name="echo", arguments={})
        cases = {
            "missing version": {"Mcp-Method": "tools/call", "Mcp-Name": "echo"},
            "version mismatch": {
                "MCP-Protocol-Version": "2025-11-25",
                "Mcp-Method": "tools/call",
                "Mcp-Name": "echo",
            },
            "method mismatch": _modern_headers("tools/list", "echo"),
            "missing name": _modern_headers("tools/call"),
            "name mismatch": _modern_headers("tools/call", "other"),
            "bad base64": _modern_headers("tools/call", "=?base64?###?="),
        }
        for label, headers in cases.items():
            with self.subTest(label):
                outcome = await handle_mcp_post(
                    _FakeServer(), headers, _body("tools/call", params, id=4)
                )
                self.assertEqual(outcome.status, 400)
                assert outcome.body is not None
                self.assertEqual(outcome.body["error"]["code"], HEADER_MISMATCH)
                self.assertEqual(outcome.body["id"], 4)

    async def test_unsupported_modern_version_is_rejected_with_supported_list(self):
        params = {
            "_meta": {
                "io.modelcontextprotocol/protocolVersion": "1900-01-01",
                "io.modelcontextprotocol/clientCapabilities": {},
            }
        }
        outcome = await handle_mcp_post(
            _FakeServer(),
            {"MCP-Protocol-Version": "1900-01-01", "Mcp-Method": "tools/list"},
            _body("tools/list", params, id=5),
        )
        self.assertEqual(outcome.status, 400)
        assert outcome.body is not None
        self.assertEqual(outcome.body["error"]["code"], UNSUPPORTED_PROTOCOL_VERSION)
        self.assertEqual(outcome.body["error"]["data"]["requested"], "1900-01-01")

    async def test_modern_header_without_body_metadata_is_a_mismatch(self):
        outcome = await handle_mcp_post(
            _FakeServer(), _modern_headers("tools/list"), _body("tools/list", id=6)
        )
        self.assertEqual(outcome.status, 400)
        assert outcome.body is not None
        self.assertEqual(outcome.body["error"]["code"], HEADER_MISMATCH)

    async def test_removed_and_unknown_methods_are_404_method_not_found(self):
        for method in ("ping", "resources/list"):
            with self.subTest(method):
                outcome = await handle_mcp_post(
                    _FakeServer(), _modern_headers(method), _body(method, _modern_params(), id=7)
                )
                self.assertEqual(outcome.status, 404)
                assert outcome.body is not None
                self.assertEqual(outcome.body["error"]["code"], METHOD_NOT_FOUND)


class MalformedMessageTests(unittest.IsolatedAsyncioTestCase):
    async def test_parse_errors_batches_and_bad_ids_are_rejected(self):
        cases = [
            (b"{not json", PARSE_ERROR),
            (b'[{"jsonrpc": "2.0", "id": 1, "method": "ping"}]', INVALID_REQUEST),
            (b'{"jsonrpc": "1.0", "id": 1, "method": "ping"}', INVALID_REQUEST),
            (b'{"jsonrpc": "2.0", "id": 1}', INVALID_REQUEST),
            (b'{"jsonrpc": "2.0", "id": true, "method": "ping"}', INVALID_REQUEST),
            (b'{"jsonrpc": "2.0", "id": 1, "method": "ping", "params": []}', INVALID_PARAMS),
        ]
        for body, code in cases:
            with self.subTest(body=body):
                outcome = await handle_mcp_post(_FakeServer(), {}, body)
                self.assertEqual(outcome.status, 400)
                assert outcome.body is not None
                self.assertEqual(outcome.body["error"]["code"], code)

    def test_decode_header_value(self):
        self.assertEqual(decode_header_value("plain"), "plain")
        encoded = base64.b64encode("Hello, 世界".encode()).decode()
        self.assertEqual(decode_header_value(f"=?base64?{encoded}?="), "Hello, 世界")
        self.assertIsNone(decode_header_value("=?base64?***?="))


if __name__ == "__main__":
    unittest.main()
