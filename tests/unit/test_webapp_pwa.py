import asyncio
import json
from types import SimpleNamespace

from bot.app.web.webapp import pwa


def test_manifest_uses_current_shop_and_separate_mark(monkeypatch):
    settings = SimpleNamespace(
        WEBAPP_ENABLED=True,
        WEBAPP_TITLE="Sample Shop",
        WEBAPP_LOGO_URL="",
        WEBAPP_FAVICON_USE_CUSTOM=True,
        WEBAPP_FAVICON_URL="/webapp-favicon/1234567890abcdef/favicon.svg",
        WEBAPP_LOGO_FAVICON_URL="",
    )
    monkeypatch.setattr(pwa, "get_settings", lambda request: settings)
    manifest = asyncio.run(pwa.pwa_manifest_route(None))
    assert manifest.content_type == "application/manifest+json"
    data = json.loads(manifest.text)
    assert data["name"] == "Sample Shop"
    assert data["start_url"] == "/home"
    assert data["icons"][0]["src"] == settings.WEBAPP_FAVICON_URL
    settings.WEBAPP_FAVICON_USE_CUSTOM = False
    assert [
        icon["sizes"]
        for icon in json.loads(asyncio.run(pwa.pwa_manifest_route(None)).text)["icons"]
    ] == ["192x192", "512x512"]
