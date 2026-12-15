"""The tools the admin MCP endpoint offers to agents.

Four tools cover the whole admin API without flooding an agent with hundreds of
definitions: an overview of what the token may do, a search over operations,
a description of one operation, and a call. Every call is executed through the
regular HTTP stack, so scope checks, rate limits and audit apply exactly as for
REST clients using the same token.
"""

from __future__ import annotations

import json
import re
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any
from urllib.parse import quote

import aiohttp

from bot.services.admin_api_tokens import (
    DENIED_AREAS,
    MCP_AREA,
    AdminApiTokenContext,
    is_high_risk,
)

from .catalog import AdminCatalog, AdminOperation, inline_schema
from .protocol import JsonObject, ToolCallError

MAX_TEXT_CHARS = 100_000
MAX_SCHEMA_CHARS = 30_000
DEFAULT_SEARCH_LIMIT = 25
MAX_SEARCH_LIMIT = 100

_PATH_PARAM_RE = re.compile(r"{(?P<name>[^}:]+)(?::(?P<pattern>[^}]+))?}")
_SEARCH_TERM_RE = re.compile(r"[a-z0-9]+")
_JSON_CONTENT_TYPE = "application/json"


@dataclass(frozen=True)
class DispatchResult:
    status: int
    content_type: str
    body: bytes
    truncated: bool = False


Dispatcher = Callable[[str, str, list[tuple[str, str]], Any], Awaitable[DispatchResult]]

_READ_ONLY = {"readOnlyHint": True, "idempotentHint": True, "openWorldHint": False}
_PRIMITIVE_VALUE = {"type": ["string", "integer", "number", "boolean"]}

TOOL_DEFINITIONS: tuple[JsonObject, ...] = (
    {
        "name": "get_access_overview",
        "title": "Access overview",
        "description": (
            "Show which administrator this token acts as, its scopes and expiry, and every "
            "admin API area with whether the token can read or change it. Call this first."
        ),
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
        "annotations": _READ_ONLY,
    },
    {
        "name": "search_admin_operations",
        "title": "Search admin operations",
        "description": (
            "Find admin API operations by keywords matched against the operation id, summary "
            "and path, optionally within one area or only reads or writes. Returns operation "
            "ids for describe_admin_operation and call_admin_operation."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "Keywords, for example 'user subscription extend'.",
                },
                "area": {
                    "type": "string",
                    "description": "Only this admin area, for example 'users' or 'promos'.",
                },
                "access": {"type": "string", "enum": ["read", "write"]},
                "only_allowed": {
                    "type": "boolean",
                    "default": True,
                    "description": "Hide operations this token cannot call.",
                },
                "limit": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": MAX_SEARCH_LIMIT,
                    "default": DEFAULT_SEARCH_LIMIT,
                },
            },
            "additionalProperties": False,
        },
        "annotations": _READ_ONLY,
    },
    {
        "name": "describe_admin_operation",
        "title": "Describe an admin operation",
        "description": (
            "Show how to call one admin API operation: method, path, path and query "
            "parameters, request body schema and response schema."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {"operation_id": {"type": "string"}},
            "required": ["operation_id"],
            "additionalProperties": False,
        },
        "annotations": _READ_ONLY,
    },
    {
        "name": "call_admin_operation",
        "title": "Call an admin operation",
        "description": (
            "Call one admin API operation as the token's administrator. Changes are real, "
            "take effect immediately and are recorded in the admin logs under the token's "
            "name. Read the operation with describe_admin_operation first."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "operation_id": {"type": "string"},
                "path_params": {
                    "type": "object",
                    "additionalProperties": _PRIMITIVE_VALUE,
                    "description": "Values for the {placeholders} in the operation's path.",
                },
                "query": {
                    "type": "object",
                    "additionalProperties": {
                        "anyOf": [_PRIMITIVE_VALUE, {"type": "array", "items": _PRIMITIVE_VALUE}]
                    },
                    "description": "Query string parameters.",
                },
                "body": {"description": "JSON request body, when the operation takes one."},
            },
            "required": ["operation_id"],
            "additionalProperties": False,
        },
        "annotations": {
            "readOnlyHint": False,
            "destructiveHint": True,
            "idempotentHint": False,
            "openWorldHint": False,
        },
    },
)

INSTRUCTIONS = (
    "This server is the admin API of a Minishop VPN shop, acting as the administrator who "
    "issued the token. Start with get_access_overview, find operations with "
    "search_admin_operations, read describe_admin_operation before call_admin_operation. "
    "Calls change the live shop and are logged under the token's name; confirm anything "
    "that affects customers or money with the person you work for before calling it."
)


class AdminMcpServer:
    """MCP tool server bound to one authenticated token."""

    def __init__(
        self,
        *,
        catalog: AdminCatalog,
        context: AdminApiTokenContext,
        dispatcher: Dispatcher,
        version: str,
    ) -> None:
        self._catalog = catalog
        self._context = context
        self._dispatcher = dispatcher
        self._version = version

    @property
    def server_info(self) -> JsonObject:
        return {"name": "minishop-admin", "title": "Minishop admin API", "version": self._version}

    @property
    def instructions(self) -> str:
        return INSTRUCTIONS

    def list_tools(self) -> list[JsonObject]:
        return [dict(tool) for tool in TOOL_DEFINITIONS]

    async def call_tool(self, name: str, arguments: JsonObject) -> JsonObject:
        if name == "get_access_overview":
            return _tool_result(self._overview())
        if name == "search_admin_operations":
            return _tool_result(self._search(arguments))
        if name == "describe_admin_operation":
            return self._describe(arguments)
        if name == "call_admin_operation":
            return await self._call(arguments)
        raise ToolCallError(f"Unknown tool: {name}")

    def _overview(self) -> JsonObject:
        context = self._context
        areas = []
        for area in self._catalog.areas:
            high_risk = [access for access in ("read", "write") if is_high_risk(area.area, access)]
            areas.append(
                {
                    "area": area.area,
                    "can_read": context.allows(area.area, "read"),
                    "can_write": context.allows(area.area, "write"),
                    "read_operations": area.read_operations,
                    "write_operations": area.write_operations,
                    **({"high_risk": high_risk} if high_risk else {}),
                }
            )
        return {
            "token": {
                "id": context.token_id,
                "name": context.name,
                "scopes": list(context.scopes),
                "expires_at": context.expires_at.isoformat() if context.expires_at else None,
            },
            "acts_as_user_id": context.owner_user_id,
            "areas": areas,
            "never_available_to_tokens": sorted(DENIED_AREAS - {MCP_AREA}),
        }

    def _search(self, arguments: JsonObject) -> JsonObject:
        query = str(arguments.get("query") or "").lower()
        area = str(arguments.get("area") or "").strip().lower()
        access = arguments.get("access")
        only_allowed = arguments.get("only_allowed", True) is not False
        limit = _bounded_int(arguments.get("limit"), DEFAULT_SEARCH_LIMIT, 1, MAX_SEARCH_LIMIT)
        terms = _SEARCH_TERM_RE.findall(query)

        ranked: list[tuple[int, str, AdminOperation, bool]] = []
        for operation in self._catalog.operations:
            if area and operation.area != area:
                continue
            if access in {"read", "write"} and operation.access != access:
                continue
            allowed = self._context.allows(operation.area, operation.access)
            if only_allowed and not allowed:
                continue
            score = sum(1 for term in terms if term in operation.search_text)
            if terms and score == 0:
                continue
            ranked.append((-score, operation.operation_id, operation, allowed))
        ranked.sort(key=lambda item: (item[0], item[1]))
        return {
            "total": len(ranked),
            "operations": [
                {
                    "operation_id": operation.operation_id,
                    "method": operation.method,
                    "path": operation.path,
                    "summary": operation.summary,
                    "area": operation.area,
                    "access": operation.access,
                    "allowed": allowed,
                }
                for _, _, operation, allowed in ranked[:limit]
            ],
        }

    def _operation(self, arguments: JsonObject) -> AdminOperation | JsonObject:
        operation_id = str(arguments.get("operation_id") or "").strip()
        operation = self._catalog.get(operation_id)
        if operation is None:
            return _tool_error(
                "unknown_operation",
                f"No admin operation {operation_id!r}. Use search_admin_operations to find one.",
            )
        return operation

    def _describe(self, arguments: JsonObject) -> JsonObject:
        operation = self._operation(arguments)
        if not isinstance(operation, AdminOperation):
            return operation
        schemas = self._catalog.schemas
        parameters = operation.spec.get("parameters") or []
        description: JsonObject = {
            "operation_id": operation.operation_id,
            "method": operation.method,
            "path": operation.path,
            "summary": operation.summary,
            "area": operation.area,
            "access": operation.access,
            "required_scope": f"{operation.area}:{operation.access}",
            "allowed": self._context.allows(operation.area, operation.access),
            "path_parameters": [
                {"name": item.get("name"), "schema": item.get("schema")}
                for item in parameters
                if item.get("in") == "path"
            ],
            "query_parameters": [
                {
                    key: item[key]
                    for key in ("name", "required", "description", "schema")
                    if key in item
                }
                for item in parameters
                if item.get("in") == "query"
            ],
        }
        request_body = operation.spec.get("requestBody")
        if isinstance(request_body, dict):
            content = request_body.get("content") or {}
            if _JSON_CONTENT_TYPE in content:
                description["request_body"] = {
                    "required": bool(request_body.get("required", False)),
                    "schema": _bounded_schema(content[_JSON_CONTENT_TYPE].get("schema"), schemas),
                }
            else:
                description["request_body"] = {
                    "content_types": sorted(content),
                    "callable_over_mcp": False,
                    "note": "This operation takes a file upload; use the admin panel for it.",
                }
        response = ((operation.spec.get("responses") or {}).get("200") or {}).get("content") or {}
        for content_type, media in sorted(response.items()):
            description["response"] = {
                "content_type": content_type,
                "schema": _bounded_schema(media.get("schema"), schemas),
            }
            break
        return _tool_result(description)

    async def _call(self, arguments: JsonObject) -> JsonObject:
        operation = self._operation(arguments)
        if not isinstance(operation, AdminOperation):
            return operation
        required_scope = f"{operation.area}:{operation.access}"
        if not self._context.allows(operation.area, operation.access):
            return _tool_error(
                "insufficient_scope",
                f"This token lacks the {required_scope} scope needed for {operation.operation_id}.",
            )
        request_body = operation.spec.get("requestBody")
        if isinstance(request_body, dict):
            content = request_body.get("content") or {}
            if content and _JSON_CONTENT_TYPE not in content:
                return _tool_error(
                    "upload_not_supported",
                    f"{operation.operation_id} takes a file upload, which MCP cannot send.",
                )

        path_params = arguments.get("path_params") or {}
        if not isinstance(path_params, dict):
            return _tool_error("invalid_arguments", "path_params must be an object.")
        try:
            path = _expand_path(operation.path, path_params)
        except ValueError as exc:
            return _tool_error("invalid_path_params", str(exc))
        query_arg = arguments.get("query") or {}
        if not isinstance(query_arg, dict):
            return _tool_error("invalid_arguments", "query must be an object.")
        body = arguments.get("body")

        try:
            result = await self._dispatcher(operation.method, path, _query_items(query_arg), body)
        except (aiohttp.ClientError, TimeoutError):
            return _tool_error(
                "dispatch_failed",
                "No response from the admin API. Check the outcome before retrying a write.",
            )
        response = _decode_response(result)
        payload: JsonObject = {
            "operation_id": operation.operation_id,
            "status": result.status,
            "response": response,
        }
        if result.truncated:
            payload["truncated"] = True
        return _tool_result(payload, is_error=result.status >= 400)


def _tool_result(data: JsonObject, *, is_error: bool = False) -> JsonObject:
    text = json.dumps(data, ensure_ascii=False, default=str)
    result: JsonObject = {"content": [{"type": "text", "text": text}], "isError": is_error}
    if len(text) > MAX_TEXT_CHARS:
        result["content"] = [
            {"type": "text", "text": text[:MAX_TEXT_CHARS] + "\n[truncated: response too large]"}
        ]
    else:
        result["structuredContent"] = data
    return result


def _tool_error(code: str, message: str) -> JsonObject:
    return _tool_result({"error": code, "message": message}, is_error=True)


def _bounded_int(value: Any, default: int, minimum: int, maximum: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        return default
    return max(minimum, min(maximum, value))


def _bounded_schema(schema: Any, schemas: dict[str, Any]) -> Any:
    if schema is None:
        return None
    inlined = inline_schema(schema, schemas)
    if len(json.dumps(inlined, default=str)) <= MAX_SCHEMA_CHARS:
        return inlined
    return schema  # Too large to inline; the component names still guide the agent.


def _expand_path(path: str, values: JsonObject) -> str:
    def substitute(match: re.Match[str]) -> str:
        name = match.group("name")
        if name not in values or values[name] is None or isinstance(values[name], (dict, list)):
            raise ValueError(f"Missing path parameter {name!r}.")
        value = str(values[name]).lower() if isinstance(values[name], bool) else str(values[name])
        pattern = match.group("pattern")
        if pattern and re.fullmatch(pattern, value) is None:
            raise ValueError(f"Path parameter {name!r} must match {pattern}.")
        if not value:
            raise ValueError(f"Path parameter {name!r} must not be empty.")
        if value in {".", ".."} or "/" in value or "\\" in value:
            raise ValueError(f"Path parameter {name!r} must be a single path segment.")
        return quote(value, safe="")

    return _PATH_PARAM_RE.sub(substitute, path)


def _query_value(value: Any) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    return str(value)


def _query_items(query: JsonObject) -> list[tuple[str, str]]:
    items: list[tuple[str, str]] = []
    for key, value in query.items():
        if value is None:
            continue
        if isinstance(value, list):
            items.extend((str(key), _query_value(item)) for item in value if item is not None)
        elif not isinstance(value, dict):
            items.append((str(key), _query_value(value)))
    return items


def _decode_response(result: DispatchResult) -> Any:
    content_type = result.content_type.split(";", 1)[0].strip().lower()
    if content_type == _JSON_CONTENT_TYPE or content_type.endswith("+json"):
        try:
            return json.loads(result.body.decode("utf-8"))
        except (UnicodeDecodeError, ValueError):
            return result.body.decode("utf-8", errors="replace")
    if content_type.startswith("text/") or not result.body:
        return result.body.decode("utf-8", errors="replace")
    return {
        "content_type": content_type,
        "bytes": len(result.body),
        "note": "Binary response not shown; download it with the REST API and this token.",
    }
