"""The compatibility check in the theme library API and before a core update."""

from __future__ import annotations

import asyncio
import json
import warnings
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

import pytest
from aiohttp import FormData, web
from aiohttp.test_utils import TestClient, TestServer
from aiohttp.web_exceptions import NotAppKeyWarning

from bot.app.web import session as web_session
from bot.app.web.admin_api_impl import core_updates, theme_library
from bot.services import core_update_themes
from bot.services.core_update_changes import UpdateChanges
from bot.services.core_updates import Release
from config.theme_packages.archive import deterministic_zip
from config.theme_packages.compat import CONTRACT_DIR, CONTRACT_FILES, LEGACY_FILE
from tests.support.settings_stub import settings_stub
from tests.unit.test_theme_package_api import client_context
from tests.unit.test_theme_packages import package

ADMIN = {"Authorization": "Bearer user7", "X-Test-Admin": "yes"}


def contract_texts(**removed: dict[str, str]) -> dict[str, str]:
    texts = {name: (CONTRACT_DIR / name).read_text(encoding="utf-8") for name in CONTRACT_FILES}
    legacy = json.loads(texts[LEGACY_FILE])
    legacy["removed"].update(removed)
    texts[LEGACY_FILE] = json.dumps(legacy)
    return texts


def place_legacy_theme(root: Path) -> None:
    """A theme of the first contract placed on the server, as before the library.

    The built-in Windows 95 and ASCII are built from settings since theme contract
    2 and have no CSS to check; this one stands for every older theme.
    """
    folder = root / "retro"
    folder.mkdir(parents=True)
    (folder / "theme.json").write_text(
        json.dumps({"key": "retro", "names": {"en": "Retro"}, "css_file": "style.css"}),
        encoding="utf-8",
    )
    (folder / "style.css").write_text(
        ".theme-key-retro .bottom-nav{color:red}"
        ".theme-key-retro .card{color:red}"
        ".theme-key-retro .theme-card-title{color:red}",
        encoding="utf-8",
    )


def test_library_shows_levels_and_reports(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    place_legacy_theme(tmp_path)

    async def scenario() -> None:
        async with client_context(tmp_path, monkeypatch) as client:
            response = await client.get("/api/admin/themes/library", headers=ADMIN)
            assert response.status == 200
            levels = {
                item["key"]: item["compat"]["level"]
                for item in (await response.json())["installations"]
            }
            assert levels == {
                "dark": "contract2",
                "windows95": "contract2",
                "ascii": "contract2",
                "retro": "broken",
            }

            response = await client.get("/api/admin/themes/library/retro/compat", headers=ADMIN)
            assert response.status == 200
            report = await response.json()
            assert report["ok"] is True
            assert report["summary"]["theme_api"] == 1
            missing = {item["name"] for item in report["items"] if item["verdict"] == "missing"}
            assert ".theme-card-title" in missing

            response = await client.get("/api/admin/themes/library/windows95/compat", headers=ADMIN)
            assert (await response.json())["summary"]["theme_api"] == 2

            response = await client.get("/api/admin/themes/library/nope/compat", headers=ADMIN)
            assert response.status == 404
            for headers, status in (({}, 401), ({"Authorization": "Bearer user7"}, 403)):
                response = await client.get(
                    "/api/admin/themes/library/windows95/compat", headers=headers
                )
                assert response.status == status

    asyncio.run(scenario())


def test_import_checks_the_package_and_installation_reuses_the_report(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        async with client_context(tmp_path, monkeypatch) as client:
            files = package()
            files["ocean/theme.css"] += b"\n.card .addon-expanded{color:red}"
            form = FormData()
            form.add_field("file", deterministic_zip(files), filename="ocean.zip")
            response = await client.post("/api/admin/themes/imports", data=form, headers=ADMIN)
            operation = (await response.json())["operation"]
            [candidate] = operation["candidates"]
            assert candidate["compat"]["level"] == "broken"
            assert candidate["compat"]["counts"]["missing"] == 1
            stored = tmp_path / "_compat" / f"{candidate['digest']}.json"
            assert stored.is_file()

            library = await (await client.get("/api/admin/themes/library", headers=ADMIN)).json()
            body = {
                "choices": [{"key": "ocean"}],
                "expected_generation": library["generation"],
                "idempotency_key": "browser-click-0001",
            }
            base = "/api/admin/themes/imports/" + operation["id"]
            response = await client.post(base + "/install", json=body, headers=ADMIN)
            assert response.status == 200, await response.text()
            stored.write_text(
                stored.read_text(encoding="utf-8").replace('"broken"', '"legacy-ok"'),
                encoding="utf-8",
            )
            from config.theme_packages import compat_store

            compat_store._memory.clear()
            library = await (await client.get("/api/admin/themes/library", headers=ADMIN)).json()
            ocean = next(item for item in library["installations"] if item["key"] == "ocean")
            # The stored report of the import serves the installed package.
            assert ocean["compat"]["level"] == "legacy-ok"
            assert ocean["compat"]["core_version"]

    asyncio.run(scenario())


def fake_target(monkeypatch: pytest.MonkeyPatch, texts: dict[str, str] | None) -> None:
    async def fetch(_revision: str) -> dict[str, str] | None:
        return texts

    monkeypatch.setattr(core_update_themes, "fetch_contract_texts", fetch)
    core_update_themes._cache._data.clear()


def test_update_warns_about_themes_the_target_breaks(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    place_legacy_theme(tmp_path)
    catalog = theme_library.resolved_webapp_themes_catalog(
        primary_accent="#00fe7a", env_default_theme=None, theme_dir=str(tmp_path)
    )
    revision = "b" * 40
    fake_target(monkeypatch, contract_texts())
    assert asyncio.run(core_update_themes.update_theme_warnings(tmp_path, catalog, revision)) == []

    fake_target(monkeypatch, contract_texts(**{"bottom-nav": {"since": "4.0.0", "reason": "nav"}}))
    warnings = asyncio.run(core_update_themes.update_theme_warnings(tmp_path, catalog, revision))
    # The built-in looks change with the core: only the older theme is at stake.
    assert {warning.key for warning in warnings} == {"retro"}
    [retro] = warnings
    assert [item.name for item in retro.lost] == [".bottom-nav"]
    assert retro.lost[0].since == "4.0.0"
    assert retro.lost_total == 1
    assert retro.names["en"] == "Retro"
    assert (retro.level_before, retro.level_after) == ("broken", "broken")

    fake_target(monkeypatch, None)
    assert asyncio.run(core_update_themes.update_theme_warnings(tmp_path, catalog, revision)) == []


def test_changes_route_adds_the_theme_warnings(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    revision = "c" * 40
    place_legacy_theme(tmp_path)
    changes = UpdateChanges(
        base="a" * 40, target=revision, status="ahead", entries=[], commits=[], total=1
    )

    async def fake_release(tag: str, _registry: str) -> Release:
        return Release(tag=tag, revision=revision, version="v4.0.0")

    async def fake_changes(_base: str, _target: str) -> UpdateChanges:
        return changes

    async def no_redis(_settings: Any) -> None:
        return None

    monkeypatch.setattr(core_updates, "resolve_build_provenance", lambda: "official")
    monkeypatch.setattr(core_updates, "check_image", fake_release)
    monkeypatch.setattr(core_updates, "update_changes", fake_changes)
    monkeypatch.setattr(core_updates, "get_redis", no_redis)
    fake_target(monkeypatch, contract_texts(card={"since": "4.0.0", "reason": "card"}))

    settings = settings_stub(
        ADMIN_IDS=[99],
        WEBAPP_THEMES_DIR=str(tmp_path),
        WEBAPP_PRIMARY_COLOR="#00fe7a",
        WEBAPP_DEFAULT_THEME=None,
    )
    monkeypatch.setattr(web_session, "get_settings", lambda _request: settings)
    monkeypatch.setattr(theme_library, "get_settings", lambda _request: settings)
    monkeypatch.setattr(core_updates, "get_settings", lambda _request: settings)
    monkeypatch.setattr(web_session, "verify_webapp_session_token", lambda _settings, _token: 7)

    @web.middleware
    async def admin(
        request: web.Request, handler: Callable[[web.Request], Awaitable[web.StreamResponse]]
    ) -> web.StreamResponse:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", NotAppKeyWarning)
            request["admin_authorized"] = True
        return await handler(request)

    async def scenario() -> None:
        app = web.Application(middlewares=[admin])
        app.router.add_post("/changes", core_updates.admin_core_changes_route)
        async with TestClient(TestServer(app)) as client:
            response = await client.post(
                "/changes",
                json={"tag": "latest", "revision": revision},
                headers={"Authorization": "Bearer user7"},
            )
            assert response.status == 200, await response.text()
            themes = (await response.json())["changes"]["themes"]
            assert {theme["key"] for theme in themes} == {"retro"}
            assert themes[0]["lost"][0]["name"] == ".card"

    asyncio.run(scenario())
    assert changes.themes == []  # The cached history is not changed per shop.
