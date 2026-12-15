"""Streamable HTTP binding of the Model Context Protocol for the admin MCP endpoint.

The endpoint is dual-era:

* modern clients (protocol ``2026-07-28``) send every request on its own, with
  the protocol version in ``params._meta`` mirrored into ``MCP-Protocol-Version``
  plus the ``Mcp-Method``/``Mcp-Name`` headers; there is no handshake and no
  session, and ``server/discover`` advertises what the server supports;
* legacy clients (``2025-03-26`` through ``2025-11-25``) open with ``initialize``.
  The server never mints a session id, which those revisions allow, so every
  request is still served on its own.

Responses are always single JSON objects; the server never opens SSE streams.
"""

from __future__ import annotations

import base64
import binascii
import json
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any, Protocol

MODERN_VERSIONS: tuple[str, ...] = ("2026-07-28",)
LEGACY_VERSIONS: tuple[str, ...] = ("2025-11-25", "2025-06-18", "2025-03-26")
SUPPORTED_VERSIONS: tuple[str, ...] = MODERN_VERSIONS + LEGACY_VERSIONS
LATEST_LEGACY_VERSION = LEGACY_VERSIONS[0]
# A legacy client that predates the MCP-Protocol-Version header.
HEADERLESS_LEGACY_VERSION = "2025-03-26"

META_PROTOCOL_VERSION = "io.modelcontextprotocol/protocolVersion"
META_SERVER_INFO = "io.modelcontextprotocol/serverInfo"

PARSE_ERROR = -32700
INVALID_REQUEST = -32600
METHOD_NOT_FOUND = -32601
INVALID_PARAMS = -32602
HEADER_MISMATCH = -32020
UNSUPPORTED_PROTOCOL_VERSION = -32022

LIST_TTL_MS = 300_000
_NAMED_METHODS = {"tools/call": "name", "prompts/get": "name", "resources/read": "uri"}
_BASE64_PREFIX = "=?base64?"
_BASE64_SUFFIX = "?="

JsonObject = dict[str, Any]


class ToolCallError(Exception):
    """A tools/call request the server rejects as invalid (unknown tool, bad arguments)."""


class McpToolServer(Protocol):
    @property
    def server_info(self) -> JsonObject: ...

    @property
    def instructions(self) -> str: ...

    def list_tools(self) -> list[JsonObject]: ...

    async def call_tool(self, name: str, arguments: JsonObject) -> JsonObject:
        """Return a CallToolResult body (``content``, ``structuredContent``, ``isError``)."""
        ...


@dataclass(frozen=True)
class HttpOutcome:
    status: int
    body: JsonObject | None
    headers: dict[str, str] = field(default_factory=dict)


def _error(
    request_id: Any,
    code: int,
    message: str,
    *,
    status: int,
    data: JsonObject | None = None,
) -> HttpOutcome:
    error: JsonObject = {"code": code, "message": message}
    if data is not None:
        error["data"] = data
    body: JsonObject = {"jsonrpc": "2.0", "error": error}
    if request_id is not None:
        body["id"] = request_id
    return HttpOutcome(status=status, body=body)


def _result(request_id: Any, result: JsonObject) -> HttpOutcome:
    return HttpOutcome(status=200, body={"jsonrpc": "2.0", "id": request_id, "result": result})


def decode_header_value(value: str) -> str | None:
    """Decode the ``=?base64?…?=`` sentinel form; ``None`` if it is malformed."""

    if value.startswith(_BASE64_PREFIX) and value.endswith(_BASE64_SUFFIX):
        encoded = value[len(_BASE64_PREFIX) : -len(_BASE64_SUFFIX)]
        try:
            return base64.b64decode(encoded, validate=True).decode("utf-8")
        except (binascii.Error, UnicodeDecodeError):
            return None
    return value


def _unsupported_version(request_id: Any, requested: str) -> HttpOutcome:
    return _error(
        request_id,
        UNSUPPORTED_PROTOCOL_VERSION,
        "Unsupported protocol version",
        status=400,
        data={"supported": list(SUPPORTED_VERSIONS), "requested": requested},
    )


def _validate_modern_headers(
    request_id: Any,
    headers: Mapping[str, str],
    *,
    method: str,
    params: JsonObject,
    version: str,
) -> HttpOutcome | None:
    header_version = headers.get("mcp-protocol-version")
    if header_version is None:
        return _error(
            request_id, HEADER_MISMATCH, "Missing MCP-Protocol-Version header", status=400
        )
    if header_version != version:
        return _error(
            request_id,
            HEADER_MISMATCH,
            f"Header mismatch: MCP-Protocol-Version {header_version!r} "
            f"does not match body value {version!r}",
            status=400,
        )
    header_method = headers.get("mcp-method")
    if header_method != method:
        return _error(
            request_id,
            HEADER_MISMATCH,
            f"Header mismatch: Mcp-Method {header_method!r} does not match body value {method!r}",
            status=400,
        )
    name_field = _NAMED_METHODS.get(method)
    if name_field is not None:
        raw_name = headers.get("mcp-name")
        decoded = decode_header_value(raw_name) if raw_name is not None else None
        if decoded is None or decoded != params.get(name_field):
            return _error(
                request_id,
                HEADER_MISMATCH,
                f"Header mismatch: Mcp-Name does not match body value {params.get(name_field)!r}",
                status=400,
            )
    return None


def _initialize_result(server: McpToolServer, params: JsonObject) -> JsonObject:
    requested = params.get("protocolVersion")
    version = requested if requested in LEGACY_VERSIONS else LATEST_LEGACY_VERSION
    return {
        "protocolVersion": version,
        "capabilities": {"tools": {"listChanged": False}},
        "serverInfo": server.server_info,
        "instructions": server.instructions,
    }


async def handle_mcp_post(
    server: McpToolServer,
    headers: Mapping[str, str],
    body: bytes,
) -> HttpOutcome:
    """Serve one POSTed JSON-RPC message."""

    lowered = {str(key).lower(): str(value) for key, value in headers.items()}
    try:
        message = json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        return _error(None, PARSE_ERROR, "Parse error", status=400)
    if not isinstance(message, dict) or message.get("jsonrpc") != "2.0":
        return _error(
            None, INVALID_REQUEST, "Invalid Request: expected one JSON-RPC message", status=400
        )

    method = message.get("method")
    if not isinstance(method, str):
        return _error(
            message.get("id"), INVALID_REQUEST, "Invalid Request: method is required", status=400
        )
    if "id" not in message:
        return HttpOutcome(status=202, body=None)
    request_id = message["id"]
    if not isinstance(request_id, (str, int)) or isinstance(request_id, bool):
        return _error(
            None, INVALID_REQUEST, "Invalid Request: id must be a string or number", status=400
        )

    raw_params = message.get("params")
    if raw_params is None:
        raw_params = {}
    if not isinstance(raw_params, dict):
        return _error(
            request_id, INVALID_PARAMS, "Invalid params: params must be an object", status=400
        )
    params: JsonObject = raw_params
    meta = params.get("_meta")
    meta_version = meta.get(META_PROTOCOL_VERSION) if isinstance(meta, dict) else None

    if method == "initialize":
        return _result(request_id, _initialize_result(server, params))

    if meta_version is not None:
        if not isinstance(meta_version, str) or meta_version not in MODERN_VERSIONS:
            return _unsupported_version(request_id, str(meta_version))
        invalid = _validate_modern_headers(
            request_id, lowered, method=method, params=params, version=meta_version
        )
        if invalid is not None:
            return invalid
        return await _serve(server, request_id, method, params, modern=True)

    header_version = lowered.get("mcp-protocol-version", HEADERLESS_LEGACY_VERSION)
    if header_version in MODERN_VERSIONS:
        return _error(
            request_id,
            HEADER_MISMATCH,
            "Header mismatch: MCP-Protocol-Version is set but params._meta carries no "
            f"{META_PROTOCOL_VERSION}",
            status=400,
        )
    if header_version not in LEGACY_VERSIONS:
        return _unsupported_version(request_id, header_version)
    return await _serve(server, request_id, method, params, modern=False)


async def _serve(
    server: McpToolServer,
    request_id: Any,
    method: str,
    params: JsonObject,
    *,
    modern: bool,
) -> HttpOutcome:
    meta = {"_meta": {META_SERVER_INFO: server.server_info}} if modern else {}
    complete = {"resultType": "complete"} if modern else {}

    if method == "server/discover":
        return _result(
            request_id,
            {
                **complete,
                "supportedVersions": list(SUPPORTED_VERSIONS),
                "capabilities": {"tools": {}},
                "instructions": server.instructions,
                "ttlMs": LIST_TTL_MS,
                "cacheScope": "private",
                **meta,
            },
        )
    if method == "ping" and not modern:
        return _result(request_id, {})
    if method == "tools/list":
        result: JsonObject = {**complete, "tools": server.list_tools(), **meta}
        if modern:
            result.update({"ttlMs": LIST_TTL_MS, "cacheScope": "private"})
        return _result(request_id, result)
    if method == "tools/call":
        name = params.get("name")
        arguments = params.get("arguments")
        if arguments is None:
            arguments = {}
        if not isinstance(name, str) or not isinstance(arguments, dict):
            return _error(
                request_id,
                INVALID_PARAMS,
                "Invalid params: name must be a string and arguments an object",
                status=200,
            )
        try:
            call_result = await server.call_tool(name, arguments)
        except ToolCallError as exc:
            return _error(request_id, INVALID_PARAMS, str(exc), status=200)
        return _result(request_id, {**complete, **call_result, **meta})

    return _error(
        request_id,
        METHOD_NOT_FOUND,
        f"Method not found: {method}",
        status=404 if modern else 200,
    )
