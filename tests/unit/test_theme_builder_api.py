from __future__ import annotations

import asyncio
import warnings
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

import pytest
from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer
from aiohttp.web_exceptions import NotAppKeyWarning

from bot.app.web import session as web_session
from bot.app.web.admin_api_impl import theme_builder, theme_library, themes
from config.theme_packages.registry import read_registry
from tests.support.settings_stub import settings_stub

ADMIN = {"Authorization": "Bearer user7", "X-Test-Admin": "yes"}


@asynccontextmanager
async def client_context(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> AsyncIterator[tuple[TestClient, list[str]]]:
    settings = settings_stub(
        ADMIN_IDS=[99],
        WEBAPP_THEMES_DIR=str(tmp_path),
        WEBAPP_PRIMARY_COLOR="#00fe7a",
        WEBAPP_DEFAULT_THEME=None,
    )
    monkeypatch.setattr(web_session, "get_settings", lambda _request: settings)
    monkeypatch.setattr(theme_library, "get_settings", lambda _request: settings)
    monkeypatch.setattr(themes, "get_settings", lambda _request: settings)
    monkeypatch.setattr(
        web_session,
        "verify_webapp_session_token",
        lambda _settings, token: {"user7": 7}.get(token),
    )
    refreshes: list[str] = []

    async def refresh(request: web.Request, **_kwargs: object) -> None:
        refreshes.append(request.path)

    monkeypatch.setattr(theme_library, "refresh_webapp_runtime_after_settings_change", refresh)

    @web.middleware
    async def identity(
        request: web.Request, handler: Callable[[web.Request], Awaitable[web.StreamResponse]]
    ) -> web.StreamResponse:
        if request.headers.get("X-Test-Admin") == "yes":
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", NotAppKeyWarning)
                request["admin_authorized"] = True
        return await handler(request)

    app = web.Application(middlewares=[identity])
    theme_library.setup_theme_jobs(app)
    theme_library.setup_theme_library(app.router)
    theme_builder.setup_theme_migration(app.router)
    theme_builder.setup_theme_builder(app.router)
    app.router.add_get("/api/admin/themes", themes.admin_themes_get_route)
    app.router.add_put("/api/admin/themes", themes.admin_themes_save_route)
    async with TestClient(TestServer(app)) as test_client:
        yield test_client, refreshes


async def _json(response: Any) -> dict[str, Any]:
    body: dict[str, Any] = await response.json()
    return body


def test_the_editor_creates_saves_and_rolls_back_a_theme(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        async with client_context(tmp_path, monkeypatch) as (client, refreshes):
            denied = await client.get("/api/admin/themes/builder/dark")
            assert denied.status in {401, 403}

            base = await _json(await client.get("/api/admin/themes/builder/ascii", headers=ADMIN))
            assert base["builtin"] is True and base["builder"]["based_on"] == "ascii"

            created = await client.post(
                "/api/admin/themes/builder",
                json={"based_on": "dark", "name": "Ночь", "expected_generation": 0},
                headers=ADMIN,
            )
            assert created.status == 200, await created.text()
            body = await _json(created)
            key = body["keys"][0]

            opened = await _json(
                await client.get(f"/api/admin/themes/builder/{key}", headers=ADMIN)
            )
            assert opened["builder"]["name"] == "Ночь" and len(opened["revisions"]) == 1

            draft = await client.put(
                f"/api/admin/themes/builder/{key}/draft",
                json={"builder": {"based_on": "dark", "style": {"spacing": {"inner": 3}}}},
                headers=ADMIN,
            )
            assert draft.status == 200
            reopened = await _json(
                await client.get(f"/api/admin/themes/builder/{key}", headers=ADMIN)
            )
            assert reopened["draft"]["builder"]["style"]["spacing"]["inner"] == 3

            wrong = await client.put(
                f"/api/admin/themes/builder/{key}",
                json={
                    "builder": {"style": {"shape": {"radius": 99}}},
                    "custom_css": "",
                    "expected_generation": opened["generation"],
                },
                headers=ADMIN,
            )
            assert wrong.status == 400
            refusal = await _json(wrong)
            assert refusal["error"] == "theme_builder_invalid"
            assert refusal["errors"]["path"] == "builder.style.shape.radius"

            saved = await client.put(
                f"/api/admin/themes/builder/{key}",
                json={
                    "builder": {
                        "based_on": "dark",
                        "name": "Ночь",
                        "style": {"spacing": {"inner": 3}},
                    },
                    "custom_css": "",
                    "expected_generation": opened["generation"],
                },
                headers=ADMIN,
            )
            assert saved.status == 200, await saved.text()
            after = await _json(await client.get(f"/api/admin/themes/builder/{key}", headers=ADMIN))
            assert len(after["revisions"]) == 2 and after["draft"] is None

            stale = await client.put(
                f"/api/admin/themes/builder/{key}",
                json={
                    "builder": {"based_on": "dark"},
                    "custom_css": "",
                    "expected_generation": opened["generation"],
                },
                headers=ADMIN,
            )
            assert stale.status == 409

            back = await client.post(
                f"/api/admin/themes/library/{key}/rollback",
                json={"expected_generation": after["generation"]},
                headers=ADMIN,
            )
            assert back.status == 200
            rolled = await _json(
                await client.get(f"/api/admin/themes/builder/{key}", headers=ADMIN)
            )
            assert (rolled["builder"].get("style", {}).get("spacing") or {}).get("inner") is None

            builtin = await client.put(
                "/api/admin/themes/builder/windows95",
                json={"builder": {}, "custom_css": "", "expected_generation": 0},
                headers=ADMIN,
            )
            assert builtin.status == 400
            assert len(refreshes) == 3

    asyncio.run(scenario())


def test_the_key_of_a_new_theme_is_its_name_in_latin(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        async with client_context(tmp_path, monkeypatch) as (client, _refreshes):

            async def create(**body: object) -> str:
                generation = read_registry(tmp_path).generation
                answer = await _json(
                    await client.post(
                        "/api/admin/themes/builder",
                        json={**body, "expected_generation": generation},
                        headers=ADMIN,
                    )
                )
                assert answer["ok"] is True, answer
                return str(answer["keys"][0])

            assert await create(based_on="dark", name="Вечерний тариф") == "vecherniy-tarif"
            # A name with no letter of a key: the copy is named after its original.
            assert await create(copy_of="vecherniy-tarif", name="夜") == "vecherniy-tarif-copy"

    asyncio.run(scenario())


def test_a_theme_of_the_older_format_is_moved_into_the_editor(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from tests.unit.test_theme_migration import _install

    stored: list[str] = []

    async def store(_request: web.Request, asset: Any) -> None:
        stored.append(asset.url)

    monkeypatch.setattr(theme_builder, "store_asset", store)

    async def scenario() -> None:
        async with client_context(tmp_path, monkeypatch) as (client, refreshes):
            _install(tmp_path)
            plan = await _json(
                await client.get("/api/admin/themes/builder/migration/paper", headers=ADMIN)
            )
            assert plan["ok"] and plan["name"] == "Бумага"
            assert any(item["code"] == "background_image" for item in plan["report"]["left"])
            generation = (
                await _json(await client.get("/api/admin/themes/library", headers=ADMIN))
            )["generation"]
            made = await _json(
                await client.post(
                    "/api/admin/themes/builder/migrate",
                    headers=ADMIN,
                    json={
                        "source": "paper",
                        "name": "Бумага (конструктор)",
                        "expected_generation": generation,
                    },
                )
            )
            assert made["ok"], made
            key = made["keys"][0]
            opened = await _json(
                await client.get(f"/api/admin/themes/builder/{key}", headers=ADMIN)
            )
            assert opened["migrated_from"] == "paper" and opened["migration"]["left"]
            assert opened["builder"]["migrated_css"] and opened["migrated_css"]
            # The picture of the package into the media library, by the owner's action.
            adopted = await _json(
                await client.post(
                    f"/api/admin/themes/builder/{key}/adopt",
                    headers=ADMIN,
                    json={"path": "img/sky.webp", "kind": "picture"},
                )
            )
            assert adopted["ok"] and adopted["url"].endswith(".webp") and stored
            missing = await client.post(
                f"/api/admin/themes/builder/{key}/adopt",
                headers=ADMIN,
                json={"path": "img/none.webp", "kind": "picture"},
            )
            assert missing.status == 404
            assert refreshes

    asyncio.run(scenario())


def test_a_refused_change_of_a_built_in_theme_makes_no_theme(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Saving a tuned built-in theme is one step: a mistake in the CSS leaves nothing behind."""

    async def scenario() -> None:
        async with client_context(tmp_path, monkeypatch) as (client, _refreshes):
            path = "/api/admin/themes/builder"
            settings = {"based_on": "windows95", "style": {"motion": "none"}}
            draft = {"builder": settings, "custom_css": "a { background: url(x.png) }"}
            await client.put(f"{path}/windows95/draft", json=draft, headers=ADMIN)
            body = {"based_on": "windows95", "name": "Mine", "expected_generation": 0}
            body["draft"] = draft
            response = await client.post(path, json=body, headers=ADMIN)
            assert (response.status, (await _json(response))["error"]) == (400, "missing_css_asset")
            library = await _json(await client.get("/api/admin/themes/library", headers=ADMIN))
            assert "mine" not in {item["key"] for item in library["installations"]}
            # The generation is the same: the mended text is saved at once.
            draft["custom_css"] = "a { color: red }"
            response = await client.post(path, json=body, headers=ADMIN)
            assert (response.status, (await _json(response))["keys"]) == (200, ["mine"])
            opened = await _json(await client.get(f"{path}/mine", headers=ADMIN))
            assert opened["custom_css"].strip() == "a { color: red }"
            assert opened["builder"]["style"] == {"motion": "none"}
            assert opened["builder"]["name"] == "Mine" and len(opened["revisions"]) == 1
            # The built-in theme opens as it is again.
            built_in = await _json(await client.get(f"{path}/windows95", headers=ADMIN))
            assert built_in["draft"] is None

    asyncio.run(scenario())


def test_a_catalogue_that_cannot_be_written_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        async with client_context(tmp_path, monkeypatch) as (client, _refreshes):
            catalog = (await _json(await client.get("/api/admin/themes", headers=ADMIN)))["catalog"]
            nested: object = "x"
            for _ in range(300):
                nested = [nested]
            catalog["themes"][0]["tokens"]["own"] = nested
            response = await client.put(
                "/api/admin/themes", json={"catalog": catalog}, headers=ADMIN
            )
            assert response.status == 400
            assert (await _json(response))["error"] == "invalid_webapp_themes_config"

    asyncio.run(scenario())
