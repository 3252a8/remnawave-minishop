import asyncio
import socket
from collections.abc import AsyncIterator
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast
from unittest.mock import patch

import pytest
from aiohttp import TCPConnector
from aiohttp.abc import ResolveResult
from aiohttp.resolver import ThreadedResolver

from bot.app.web.admin_api_impl import themes as admin_themes
from bot.app.web.webapp import assets as webapp_assets
from bot.app.web.webapp import assets_branding, assets_theme
from bot.utils.outbound_network import GuardedResolver, UnsafeOutboundAddress

EXPECTED_SVG_CSP = "default-src 'none'; style-src 'unsafe-inline'; sandbox"
SAFE_SVG = b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 8 8"><circle r="4"/></svg>'
UNSAFE_SVG = b'<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>'
HEX16 = "0123456789abcdef"


def _dns(host: str, ip: str) -> list[ResolveResult]:
    fam = socket.AF_INET6 if ":" in ip else socket.AF_INET
    return [{"hostname": host, "host": ip, "port": 443, "family": fam, "proto": 6, "flags": 0}]


class _FakeResponse:
    status = 200

    def __init__(self, body: bytes) -> None:
        self.headers, self._body, self.content = {"Content-Type": "image/svg+xml"}, body, self

    async def iter_chunked(self, _size: int) -> AsyncIterator[bytes]:
        yield self._body

    async def __aenter__(self) -> "_FakeResponse":
        return self

    async def __aexit__(self, *_args: object) -> None:
        return None


class _MiddlewareRequest(dict[str, Any]):
    def __init__(self, app: dict[str, Any]) -> None:
        super().__init__()
        self.app = app


@pytest.mark.parametrize("ip", ["100.64.0.1", "224.0.0.1", "ff02::1", "127.0.0.1"])
def test_branding_and_theme_fetch_block_non_global_targets(ip: str) -> None:
    async def run() -> None:
        assert not hasattr(admin_themes, "_hostname_resolves_to_public_address")
        literal = f"[{ip}]" if ":" in ip else ip
        with pytest.raises(UnsafeOutboundAddress):
            await admin_themes._fetch_logo_from_url(f"https://{literal}/logo.png")
        with (
            patch.object(ThreadedResolver, "resolve", return_value=_dns("x.test", ip)),
            pytest.raises(UnsafeOutboundAddress),
        ):
            await admin_themes._fetch_logo_from_url("https://x.test/logo.png")
        try:
            assert await assets_branding._fetch_webapp_logo(f"https://{literal}/logo.png") is None
            with patch.object(ThreadedResolver, "resolve", return_value=_dns("x.test", ip)):
                assert await assets_branding._fetch_webapp_logo("https://x.test/logo.png") is None
            assert await assets_branding._hostname_resolves_to_public_address(ip) is False
        finally:
            await assets_branding._close_shared_http_session()

    asyncio.run(run())


def test_shared_logo_session_uses_guarded_resolver_and_trace() -> None:
    async def run() -> None:
        await assets_branding._close_shared_http_session()
        try:
            session = await assets_branding._get_shared_http_session()
            assert isinstance(session.connector, TCPConnector)
            assert isinstance(session.connector._resolver, GuardedResolver)
            assert len(session._trace_configs) >= 1
        finally:
            await assets_branding._close_shared_http_session()

    asyncio.run(run())


def test_fetch_and_disk_cache_reject_unsafe_svg_logos(tmp_path: Path) -> None:
    async def run() -> None:
        url = "https://cdn.example.com/logo.svg"
        unsafe = SimpleNamespace(get=lambda *_a, **_kw: _FakeResponse(UNSAFE_SVG))
        safe = SimpleNamespace(get=lambda *_a, **_kw: _FakeResponse(SAFE_SVG))
        with patch.object(assets_branding, "_get_shared_http_session", return_value=unsafe):
            assert await assets_branding._fetch_webapp_logo(url) is None
        with patch.object(assets_branding, "_get_shared_http_session", return_value=safe):
            assert await assets_branding._fetch_webapp_logo(url) == (SAFE_SVG, "image/svg+xml")
        with patch.object(assets_branding, "WEBAPP_LOGO_CACHE_DIR", tmp_path):
            assets_branding._write_webapp_logo_to_disk(url, (UNSAFE_SVG, "image/svg+xml"))
            assert assets_branding._read_webapp_logo_from_disk(url) is None

    asyncio.run(run())


def test_svg_asset_routes_set_sandboxed_csp_overriding_middleware(tmp_path: Path) -> None:
    async def run() -> None:
        url = "https://cdn.example.com/logo.svg"
        app = {
            "settings": SimpleNamespace(
                WEBAPP_ENABLED=True,
                WEBAPP_LOGO_URL=url,
                WEBAPP_THEMES_DIR=str(tmp_path / "themes"),
                QR_LOGIN_ENABLED=False,
            ),
            "webapp_logo_cache": (url, SAFE_SVG, "image/svg+xml"),
            "webapp_logo_cache_lock": asyncio.Lock(),
        }
        proxied = await assets_branding.webapp_logo_route(cast(Any, SimpleNamespace(app=app)))
        up_dir, fav_dir, th_dir = tmp_path / "up", tmp_path / "fav", tmp_path / "themes"
        up_dir.mkdir()
        (up_dir / f"logo-{HEX16}.svg").write_bytes(SAFE_SVG)
        with patch.object(assets_branding, "WEBAPP_UPLOADED_LOGO_DIR", up_dir):
            uploaded = assets_branding._uploaded_webapp_logo_response(f"logo-{HEX16}.svg")
        (fav_dir / HEX16).mkdir(parents=True)
        (fav_dir / HEX16 / "favicon.svg").write_bytes(SAFE_SVG)
        with patch.object(assets_branding, "WEBAPP_FAVICON_DIR", fav_dir):
            favicon = assets_branding._webapp_favicon_file_response(HEX16, "favicon.svg")
        (th_dir / "custom" / "icons").mkdir(parents=True)
        (th_dir / "custom" / "icons" / "mark.svg").write_bytes(SAFE_SVG)
        req = SimpleNamespace(app=app, match_info={"path": "custom/icons/mark.svg"}, headers={})
        theme = await assets_theme.theme_asset_route(cast(Any, req))
        wrapped = await webapp_assets._security_headers_middleware(
            cast(Any, _MiddlewareRequest(app)), lambda _req: asyncio.sleep(0, result=theme)
        )
        for resp in (proxied, uploaded, favicon, theme, wrapped):
            assert resp.headers["Content-Security-Policy"] == EXPECTED_SVG_CSP
            assert resp.headers["X-Content-Type-Options"] == "nosniff"

    asyncio.run(run())
