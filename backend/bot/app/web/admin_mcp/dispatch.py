"""Execute admin operations for MCP tool calls through the regular HTTP stack.

A tool call is replayed as an ordinary HTTP request to the application's own
listener, authenticated with the same API token. Middleware therefore treats it
exactly like a REST request: the token's scopes, rate limits, maintenance mode
and audit all apply, and no handler is invoked outside its normal context.
"""

from __future__ import annotations

from typing import Any

import aiohttp
from aiohttp import web

from bot.app.web.admin_api_impl.api_token_auth import (
    MCP_VIA_HEADER,
    MCP_VIA_VALUE,
    token_client_ip,
)
from bot.app.web.context import get_settings
from config.settings import Settings

from .tools import Dispatcher, DispatchResult

MAX_RESPONSE_BYTES = 2_000_000
CALL_TIMEOUT_SECONDS = 120
_WILDCARD_HOSTS = frozenset({"", "0.0.0.0", "::", "[::]"})
_FORWARDED_HEADERS = ("X-Forwarded-Proto", "X-Forwarded-Host")


def loopback_base_url(settings: Settings) -> str:
    webapp = settings.webapp_settings
    host = str(webapp.server_host or "").strip()
    if host in _WILDCARD_HOSTS:
        host = "127.0.0.1"
    if ":" in host and not host.startswith("["):
        host = f"[{host}]"
    return f"http://{host}:{int(webapp.server_port)}"


def loopback_headers(request: web.Request, secret: str) -> dict[str, str]:
    settings = get_settings(request)
    headers = {
        "Authorization": f"Bearer {secret}",
        "Accept": "application/json",
        MCP_VIA_HEADER: MCP_VIA_VALUE,
    }
    client_ip = token_client_ip(request)
    if client_ip:
        headers["X-Forwarded-For"] = client_ip
    for name in _FORWARDED_HEADERS:
        value = request.headers.get(name)
        if value:
            headers[name] = value
    headers.setdefault("X-Forwarded-Proto", request.scheme)
    if request.host:
        headers.setdefault("X-Forwarded-Host", request.host)
    edge_token = settings.MINISHOP_EDGE_TOKEN.strip()
    if edge_token:
        header_name = settings.MINISHOP_EDGE_TOKEN_HEADER.strip() or "X-Minishop-Edge-Token"
        headers[header_name] = edge_token
    return headers


def make_loopback_dispatcher(request: web.Request, secret: str) -> Dispatcher:
    base_url = loopback_base_url(get_settings(request))
    headers = loopback_headers(request, secret)

    async def dispatch(
        method: str,
        path: str,
        query: list[tuple[str, str]],
        body: Any,
    ) -> DispatchResult:
        timeout = aiohttp.ClientTimeout(total=CALL_TIMEOUT_SECONDS)
        async with (
            aiohttp.ClientSession(timeout=timeout) as client,
            client.request(
                method,
                base_url + path,
                params=query or None,
                json=body,
                headers=headers,
                allow_redirects=False,
            ) as response,
        ):
            chunks: list[bytes] = []
            size = 0
            async for chunk in response.content.iter_chunked(64 * 1024):
                chunks.append(chunk)
                size += len(chunk)
                if size > MAX_RESPONSE_BYTES:
                    break
            data = b"".join(chunks)
            return DispatchResult(
                status=response.status,
                content_type=response.headers.get("Content-Type", ""),
                body=data[:MAX_RESPONSE_BYTES],
                truncated=size > MAX_RESPONSE_BYTES,
            )

    return dispatch
