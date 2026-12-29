import asyncio
import io
import json
from types import SimpleNamespace
from typing import Any, cast
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from aiohttp import web
from PIL import Image
from sqlalchemy import delete, event, select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.orm import Session

from bot.app.web import checkout_layouts as routes
from bot.app.web.webapp import assets as webapp_assets
from bot.services import checkout_layout_store as store
from bot.services.appearance_picture_uses import ThemeUse
from bot.services.builder_common import active_cache
from config.settings import Settings
from config.tariffs_config import TariffsConfig
from config.theme_packages.models import PackageError
from db.activity_models import MessageLog
from db.checkout_layout_models import (
    CheckoutLayoutAsset,
    CheckoutLayoutRecord,
    CheckoutLayoutState,
)

BLOCKS = [
    {"type": "header"},
    {"type": "tariffs", "view": "grid"},
    {"type": "periods"},
    {"type": "methods"},
    {"type": "summary"},
]


def _png() -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (8, 8), (10, 20, 30)).save(buffer, format="PNG")
    return buffer.getvalue()


class _RouteTestCase(IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.engine = create_async_engine("sqlite+aiosqlite://")
        async with self.engine.begin() as connection:
            for model in (
                CheckoutLayoutRecord,
                CheckoutLayoutAsset,
                CheckoutLayoutState,
                MessageLog,
            ):
                await connection.run_sync(model.__table__.create)
        self.factory = async_sessionmaker(self.engine, expire_on_commit=False)
        store.invalidate_active_layout_cache()
        patches = (
            patch.object(routes, "get_session_factory", return_value=self.factory),
            patch.object(routes, "_require_admin_user_id", return_value=1),
            patch.object(
                routes,
                "get_settings",
                return_value=SimpleNamespace(
                    PAYMENT_METHODS_DISPLAY_MODE="dropdown",
                    WEBAPP_CHECKOUT_ADDON_EDITOR_EXPANDED_BY_DEFAULT=False,
                    WEBAPP_CHECKOUT_ADDON_VALUE_ANIMATION_ENABLED=True,
                    tariffs_config=None,
                    WEBAPP_THEMES_DIR="/nonexistent-themes",
                ),
            ),
        )
        for active in patches:
            active.start()
            self.addCleanup(active.stop)

    async def asyncTearDown(self) -> None:
        store.invalidate_active_layout_cache()
        await self.engine.dispose()


def _request(body: dict[str, Any] | None = None, **match: str) -> MagicMock:
    request = MagicMock()
    request.json = AsyncMock(return_value=body or {})
    request.match_info = match
    request.headers = {}
    return request


def _json(response: web.StreamResponse) -> dict[str, Any]:
    assert isinstance(response, web.Response) and response.text is not None
    payload: dict[str, Any] = json.loads(response.text)
    return payload


async def _call(handler: Any, body: dict[str, Any] | None = None, **match: str) -> dict[str, Any]:
    try:
        return _json(await handler(_request(body, **match)))
    except web.HTTPBadRequest as exc:
        assert exc.text is not None
        error: dict[str, Any] = json.loads(exc.text)
        return error


class CheckoutLayoutRouteTests(_RouteTestCase):
    async def test_library_copy_edit_activate_and_delete(self) -> None:
        factory = self.factory
        listing = await _call(routes.admin_checkout_layouts_route)
        assert listing["active_key"] is None
        assert [item["key"] for item in listing["layouts"]] == [
            "classic",
            "steps",
            "compact",
            "showcase",
            "poster",
            "prism",
        ]
        assert all(item["builtin"] for item in listing["layouts"])
        classic = listing["layouts"][0]
        assert classic["based_on"] is None and classic["updated_at"] is None
        assert classic["layout"]["blocks"][0] == {"type": "header", "view": "bar"}
        assert classic["layout"]["based_on"] is None

        copy = await _call(
            routes.admin_checkout_layout_copy_route,
            {"based_on": "showcase", "name": {"en": "Winter"}},
        )
        item = copy["item"]
        assert (item["key"], item["based_on"], item["builtin"]) == ("winter", "showcase", False)
        assert item["layout"]["blocks"][1]["view"] == "carousel"
        again = await _call(
            routes.admin_checkout_layout_copy_route,
            {"based_on": "winter", "name": {"en": "Winter"}},
        )
        assert again["item"]["key"] == "winter-2"
        assert again["item"]["based_on"] == "showcase"

        saved = await _call(
            routes.admin_checkout_layout_save_route,
            {"layout": {"density": "compact", "blocks": BLOCKS}},
            key="winter",
        )
        layout = saved["item"]["layout"]
        assert layout["density"] == "compact" and layout["blocks"][1]["view"] == "grid"
        assert layout["window"]["phone"] == "page" and saved["item"]["name"] == {"en": "Winter"}

        invalid = await _call(
            routes.admin_checkout_layout_save_route,
            {"layout": {"blocks": [*BLOCKS, {"type": "promo", "view": "banner"}]}},
            key="winter",
        )
        assert invalid["error"] == "checkout_layout_invalid"
        assert invalid["path"] == "layout.blocks.5"
        missing = await _call(
            routes.admin_checkout_layout_save_route,
            {"layout": {"blocks": BLOCKS[1:]}},
            key="winter",
        )
        assert (missing["error"], missing["path"]) == ("checkout_layout_invalid", "blocks")
        builtin = await _call(routes.admin_checkout_layout_save_route, {"layout": {}}, key="steps")
        assert builtin["error"] == "checkout_layout_builtin"
        unknown = await _call(routes.admin_checkout_layout_save_route, {"layout": {}}, key="nope")
        assert unknown["error"] == "checkout_layout_not_found"

        active = await _call(routes.admin_checkout_layout_active_route, {"key": "winter"})
        assert active["active_key"] == "winter"
        cached = await store.load_active_layout(factory)
        assert cached is not None and cached["density"] == "compact"
        assert store.cached_active_layout() == cached

        await _call(
            routes.admin_checkout_layout_save_route,
            {"layout": {"density": "regular"}},
            key="winter",
        )
        assert store.cached_active_layout() is None, "every write drops the cached layout"
        reloaded = await store.load_active_layout(factory)
        assert reloaded is not None and reloaded["density"] == "regular"

        assert await _call(routes.admin_checkout_layout_delete_route, key="winter") == {"ok": True}
        after = await _call(routes.admin_checkout_layouts_route)
        assert after["active_key"] is None
        assert await store.load_active_layout(factory) is None
        gone = await _call(routes.admin_checkout_layout_delete_route, key="winter")
        assert gone["error"] == "checkout_layout_not_found"
        assert (await _call(routes.admin_checkout_layout_delete_route, key="classic"))[
            "error"
        ] == "checkout_layout_builtin"

    async def test_classic_and_its_copy_start_with_the_add_on_editor_setting(self) -> None:
        def expanded(item: dict[str, Any]) -> object:
            return next(b for b in item["layout"]["blocks"] if b["type"] == "addons").get(
                "expanded"
            )

        opened = SimpleNamespace(
            PAYMENT_METHODS_DISPLAY_MODE="dropdown",
            WEBAPP_CHECKOUT_ADDON_EDITOR_EXPANDED_BY_DEFAULT=True,
            WEBAPP_CHECKOUT_ADDON_VALUE_ANIMATION_ENABLED=True,
        )
        with patch.object(routes, "get_settings", return_value=opened):
            listing = await _call(routes.admin_checkout_layouts_route)
            copy = await _call(routes.admin_checkout_layout_copy_route, {"based_on": "classic"})
        # Other built-ins own the choice; the copy keeps it when the setting changes back.
        assert [expanded(item) for item in listing["layouts"]] == [
            True,
            None,
            None,
            None,
            None,
            None,
        ]
        assert expanded(copy["item"]) is True
        listing = await _call(routes.admin_checkout_layouts_route)
        assert [expanded(item) for item in listing["layouts"]] == [
            None,
            None,
            None,
            None,
            None,
            None,
            True,
        ]

    async def test_classic_and_its_copy_follow_the_payment_method_display(self) -> None:
        def methods(item: dict[str, Any]) -> str:
            return next(str(b["view"]) for b in item["layout"]["blocks"] if b["type"] == "methods")

        buttons = SimpleNamespace(
            PAYMENT_METHODS_DISPLAY_MODE="buttons",
            WEBAPP_CHECKOUT_ADDON_EDITOR_EXPANDED_BY_DEFAULT=False,
            WEBAPP_CHECKOUT_ADDON_VALUE_ANIMATION_ENABLED=True,
        )
        with patch.object(routes, "get_settings", return_value=buttons):
            listing = await _call(routes.admin_checkout_layouts_route)
            copy = await _call(routes.admin_checkout_layout_copy_route, {"based_on": "classic"})
        assert [methods(item) for item in listing["layouts"]] == [
            "grid",
            "list",
            "row",
            "tiles",
            "strip",
            "strip",
        ]
        assert methods(copy["item"]) == "grid"
        # The copy keeps its own view when the setting changes back.
        listing = await _call(routes.admin_checkout_layouts_route)
        assert [methods(item) for item in listing["layouts"]] == [
            "select",
            "list",
            "row",
            "tiles",
            "strip",
            "strip",
            "grid",
        ]

    async def test_classic_and_its_copy_follow_the_rolling_digits_setting(self) -> None:
        still = SimpleNamespace(
            PAYMENT_METHODS_DISPLAY_MODE="dropdown",
            WEBAPP_CHECKOUT_ADDON_EDITOR_EXPANDED_BY_DEFAULT=False,
            WEBAPP_CHECKOUT_ADDON_VALUE_ANIMATION_ENABLED=False,
        )
        with patch.object(routes, "get_settings", return_value=still):
            listing = await _call(routes.admin_checkout_layouts_route)
            copy = await _call(routes.admin_checkout_layout_copy_route, {"based_on": "classic"})
        rolling = [item["layout"]["animate_values"] for item in listing["layouts"]]
        assert rolling == [False, True, True, True, True, True]
        assert copy["item"]["layout"]["animate_values"] is False
        # The copy keeps its own choice when the setting changes back, and can change it.
        listing = await _call(routes.admin_checkout_layouts_route)
        rolling = [item["layout"]["animate_values"] for item in listing["layouts"]]
        assert rolling == [True, True, True, True, True, True, False]
        saved = await _call(
            routes.admin_checkout_layout_save_route,
            {
                "layout": {
                    "animate_values": True,
                    "scenarios": {"renewal": {"animate_values": False}},
                }
            },
            key=copy["item"]["key"],
        )
        assert saved["item"]["layout"]["animate_values"] is True
        assert saved["item"]["layout"]["scenarios"] == {"renewal": {"animate_values": False}}

    async def test_active_key_accepts_builtins_and_classic_means_null_config(self) -> None:
        factory = self.factory
        assert (await _call(routes.admin_checkout_layout_active_route, {"key": "showcase"}))[
            "active_key"
        ] == "showcase"
        payload = await store.load_active_layout(factory)
        assert payload is not None and payload["key"] == "showcase"
        assert payload["scenarios"]["tariff_change"]["blocks"]
        await _call(routes.admin_checkout_layout_active_route, {"key": "classic"})
        assert await store.load_active_layout(factory) is None
        missing = await _call(routes.admin_checkout_layout_active_route, {"key": "unknown"})
        assert missing["error"] == "checkout_layout_not_found"
        await _call(routes.admin_checkout_layout_active_route, {"key": None})
        listing = await _call(routes.admin_checkout_layouts_route)
        assert listing["active_key"] is None

    async def test_customized_builtin_is_created_only_after_validation(self) -> None:
        listing = await _call(routes.admin_checkout_layouts_route)
        original = next(item for item in listing["layouts"] if item["key"] == "prism")
        draft = {
            **original["layout"],
            "key": "prism-copy",
            "based_on": "prism",
            "name": {"ru": "Мой вариант"},
        }
        route = routes.admin_checkout_layout_import_route
        invalid = await _call(route, {"layout": {**draft, "flow": "invalid"}})
        assert invalid["error"] == "checkout_layout_invalid"
        saved = (await _call(route, {"layout": draft}))["item"]
        assert saved["key"] == "prism-copy"
        assert saved["based_on"] == "prism"
        assert saved["layout"]["name"] == draft["name"]
        assert (await _call(route, {"layout": draft}))["item"]["key"] == "prism-copy-2"
        after = await _call(routes.admin_checkout_layouts_route)
        assert after["active_key"] == listing["active_key"]
        assert next(item for item in after["layouts"] if item["key"] == "prism") == original

    async def test_import_keeps_a_free_key_and_renames_a_taken_one(self) -> None:
        draft = {
            "schema_version": 1,
            "key": "aurora",
            "name": {"en": "Aurora"},
            "based_on": "compact",
            "tariffs": {"standard": {"accent": "#19e68c", "label": {"en": "Popular"}}},
        }
        first = await _call(routes.admin_checkout_layout_import_route, {"layout": draft})
        assert first["item"]["key"] == "aurora"
        assert first["item"]["layout"]["tariffs"]["standard"]["accent"] == "#19e68c"
        assert first["item"]["layout"]["blocks"][1]["view"] == "tabs"
        second = await _call(routes.admin_checkout_layout_import_route, {"layout": draft})
        assert second["item"]["key"] == "aurora-2"
        reserved = await _call(
            routes.admin_checkout_layout_import_route, {"layout": {**draft, "key": "active"}}
        )
        assert reserved["item"]["key"] == "active-2"
        broken = await _call(
            routes.admin_checkout_layout_import_route, {"layout": {**draft, "flow": "wizard"}}
        )
        assert (broken["error"], broken["path"]) == ("checkout_layout_invalid", "layout.flow")

    async def test_asset_upload_and_immutable_serving(self) -> None:
        upload = _request()
        upload.content_type = "multipart/form-data"
        body = _png()
        with patch.object(routes, "_read_upload", AsyncMock(return_value=(body, "image/png", "a"))):
            stored = _json(await routes.admin_checkout_layout_asset_upload_route(upload))
            repeated = _json(await routes.admin_checkout_layout_asset_upload_route(upload))
        assert stored == repeated
        sha = stored["sha256"]
        assert stored["url"] == f"/api/checkout-layouts/assets/{sha}.png"

        response = await routes.checkout_layout_asset_route(_request(sha256=sha, ext="png"))
        assert isinstance(response, web.Response)
        assert response.body == body and response.content_type == "image/png"
        assert response.headers["Cache-Control"] == "public, max-age=31536000, immutable"
        assert response.headers["ETag"] == f'"{sha}"'

        conditional = _request(sha256=sha, ext="png")
        conditional.headers = {"If-None-Match": f'W/"x", "{sha}"'}
        assert (await routes.checkout_layout_asset_route(conditional)).status == 304
        with pytest.raises(web.HTTPNotFound):
            await routes.checkout_layout_asset_route(_request(sha256=sha, ext="svg"))
        with pytest.raises(web.HTTPNotFound):
            await routes.checkout_layout_asset_route(_request(sha256="0" * 64, ext="png"))
        conditional.match_info["ext"] = "svg"
        with pytest.raises(web.HTTPNotFound):
            await routes.checkout_layout_asset_route(conditional)
        conditional.match_info["ext"] = "png"
        async with self.factory() as session:
            await session.execute(delete(CheckoutLayoutAsset))
            await session.commit()
        with pytest.raises(web.HTTPNotFound) as gone:
            await routes.checkout_layout_asset_route(conditional)
        assert gone.value.headers["Cache-Control"] == "no-store"

        with patch.object(routes, "_read_upload", AsyncMock(return_value=(b"GIF89a", "", "a.gif"))):
            rejected = _json(await routes.admin_checkout_layout_asset_upload_route(upload))
        assert rejected["error"] == "checkout_asset_unsupported"
        plain = _request()
        plain.content_type = "application/json"
        assert (await routes.admin_checkout_layout_asset_upload_route(plain)).status == 400

    async def test_screen_settings_round_trip_through_save_and_listing(self) -> None:
        copy = await _call(
            routes.admin_checkout_layout_copy_route,
            {"based_on": "steps", "name": {"en": "Mine"}},
        )
        assert copy["item"]["layout"]["haptics"] == "light"
        renewal = {
            "blocks": [{"type": "header", "view": "hero"}, *BLOCKS[1:]],
            "hide": ["promo"],
            "window": {"phone": "page", "desktop": "sheet"},
            "flow": "single",
            "skip_single_choice": False,
            "preselect": "best_per_month",
            "motion": "none",
            "density": "relaxed",
            "haptics": "medium",
            "typography": {"title": "l", "card_align": "center"},
        }
        saved = await _call(
            routes.admin_checkout_layout_save_route,
            {"layout": {"haptics": "off", "scenarios": {"renewal": renewal}}},
            key="mine",
        )
        assert saved["item"]["layout"]["haptics"] == "off"
        assert saved["item"]["layout"]["scenarios"]["renewal"] == renewal
        listing = await _call(routes.admin_checkout_layouts_route)
        mine = next(item for item in listing["layouts"] if item["key"] == "mine")
        assert mine["layout"]["scenarios"]["renewal"] == renewal
        assert mine["layout"]["haptics"] == "off"

        bad_body = {"layout": {"scenarios": {"renewal": {"haptics": "strong"}}}}
        with pytest.raises(web.HTTPBadRequest) as bad:
            await routes.admin_checkout_layout_save_route(_request(bad_body, key="mine"))
        assert bad.value.status == 400 and bad.value.text is not None
        error = json.loads(bad.value.text)
        assert error["error"] == "checkout_layout_invalid"
        assert error["path"] == "layout.scenarios.renewal.haptics"
        loud = await _call(
            routes.admin_checkout_layout_import_route,
            {"layout": {"based_on": "steps", "haptics": "loud"}},
        )
        assert (loud["error"], loud["path"]) == ("checkout_layout_invalid", "layout.haptics")

    async def test_rows_saved_before_haptics_stay_silent(self) -> None:
        factory = self.factory
        async with factory() as session:
            session.add(
                CheckoutLayoutRecord(
                    key="old", name={"en": "Old"}, based_on="showcase", layout={"flow": "steps"}
                )
            )
            await session.commit()
            record = await store.get_record(session, "old")
        assert record is not None
        assert store.record_layout(record).haptics == "off"
        listing = await _call(routes.admin_checkout_layouts_route)
        old = next(item for item in listing["layouts"] if item["key"] == "old")
        assert (old["layout"]["haptics"], old["layout"]["flow"]) == ("off", "steps")

        # New rows write haptics down, so they keep their base's choice.
        await _call(routes.admin_checkout_layout_import_route, {"layout": {"based_on": "compact"}})
        async with factory() as session:
            imported = await store.get_record(session, "imported")
        assert imported is not None and imported.layout == {"haptics": "light"}
        assert store.record_layout(imported).haptics == "light"

    async def test_rows_saved_before_backdrops_keep_their_look(self) -> None:
        factory = self.factory
        # What the editor stores: every field written down, as it looked then.
        whole: dict[str, Any] = {
            "window": {"phone": "page", "desktop": "center"},
            "flow": "single",
            "skip_single_choice": True,
            "preselect": "last_paid",
            "motion": "smooth",
            "animate_values": True,
            "density": "relaxed",
            "haptics": "light",
            "typography": {"title": "l", "price": "l", "card_align": "center"},
            "tariffs": {"pro": {"accent": "#19e68c"}},
            "blocks": [{"type": "header", "view": "hero"}, *BLOCKS[1:]],
            "scenarios": {
                "balance_topup": {
                    "blocks": [{"type": "header"}, {"type": "methods"}, {"type": "summary"}]
                }
            },
        }
        async with factory() as session:
            session.add_all(
                CheckoutLayoutRecord(key=key, name={"en": key}, based_on="showcase", layout=layout)
                for key, layout in (("whole", whole), ("untouched", {"haptics": "light"}))
            )
            await session.commit()
        listing = await _call(routes.admin_checkout_layouts_route)
        items = {item["key"]: item["layout"] for item in listing["layouts"]}
        saved = items["whole"]
        assert saved["backdrop"] == "none"
        assert saved["typography"] == {**whole["typography"], "title_font": "theme"}
        for field in whole.keys() - {"scenarios", "typography"}:
            assert saved[field] == whole[field], field
        assert saved["scenarios"] == {
            "balance_topup": {
                "blocks": [
                    {"type": "header"},
                    {"type": "amount", "view": "field"},
                    {"type": "methods"},
                    {"type": "summary"},
                ]
            }
        }
        # A copy nobody changed follows its base, as it always did.
        for field in ("window", "backdrop", "blocks", "scenarios"):
            assert items["untouched"][field] == items["showcase"][field], field

        # Saved again, the backdrop is written down like any other field.
        await _call(
            routes.admin_checkout_layout_save_route,
            {"layout": {**saved, "backdrop": "tariff"}},
            key="whole",
        )
        async with factory() as session:
            record = await store.get_record(session, "whole")
        assert record is not None and record.layout["backdrop"] == "tariff"
        assert store.record_layout(record).backdrop == "tariff"

    async def test_a_view_of_another_screen_is_refused_with_its_place(self) -> None:
        pair = [BLOCKS[0], {"type": "tariffs", "view": "pair"}, *BLOCKS[2:]]
        imported = await _call(
            routes.admin_checkout_layout_import_route, {"layout": {"blocks": pair}}
        )
        assert (imported["error"], imported["path"]) == ("checkout_layout_invalid", "blocks.1.view")
        await _call(
            routes.admin_checkout_layout_copy_route, {"based_on": "compact", "name": {"en": "Mine"}}
        )
        refused = await _call(
            routes.admin_checkout_layout_save_route,
            {"layout": {"scenarios": {"gift": {"blocks": pair}}}},
            key="mine",
        )
        assert refused["path"] == "scenarios.gift.blocks.1.view"
        change = [*pair[:2], *pair[3:]]
        saved = await _call(
            routes.admin_checkout_layout_save_route,
            {"layout": {"scenarios": {"tariff_change": {"blocks": change}}}},
            key="mine",
        )
        assert saved["item"]["layout"]["scenarios"]["tariff_change"]["blocks"][1] == pair[1]

    async def _stored(self, key: str, **columns: Any) -> None:
        row = {"name": {"en": key}, "based_on": "showcase", "layout": {}, **columns}
        async with self.factory() as session:
            session.add(CheckoutLayoutRecord(key=key, **row))
            await session.commit()

    async def test_a_partly_read_template_is_marked_and_never_overwritten_silently(self) -> None:
        looks = {"pro": {"accent": "#ff0000"}}
        stored = {"density": "compact", "tariffs": looks, "future_field": 1}
        await self._stored("mine", layout=stored)
        listing = await _call(routes.admin_checkout_layouts_route)
        mine = listing["layouts"][-1]
        assert (mine["key"], mine["state"]) == ("mine", "partial")
        assert mine["layout"]["tariffs"] == looks and mine["layout"]["density"] == "compact"
        assert {item["state"] for item in listing["layouts"][:-1]} == {"ok"}

        # The editor changes the window's style in its block; the old fields follow it.
        special = {**mine["layout"]["special_style"], "density": "relaxed"}
        edited = {**mine["layout"], "special_style": special}
        response = await routes.admin_checkout_layout_save_route(
            _request({"layout": edited}, key="mine")
        )
        assert response.status == 409
        assert _json(response)["error"] == "checkout_layout_partly_read"
        async with self.factory() as session:
            record = await store.get_record(session, "mine")
        assert record is not None and record.layout == stored

        saved = await _call(
            routes.admin_checkout_layout_save_route,
            {"layout": edited, "replace_unread": True},
            key="mine",
        )
        assert saved["item"]["state"] == "ok"
        assert saved["item"]["layout"]["tariffs"] == looks
        assert saved["item"]["layout"]["density"] == "relaxed"

    async def test_broken_rows_never_close_the_list_and_can_be_deleted(self) -> None:
        await self._stored("good")
        await self._stored("base", based_on="aurora")
        await self._stored("list", layout=[1])
        await self._stored("name", name=["x"])
        await _call(routes.admin_checkout_layout_active_route, {"key": "list"})
        assert await store.load_active_layout(self.factory) is not None
        listing = await _call(routes.admin_checkout_layouts_route)
        states = {item["key"]: item["state"] for item in listing["layouts"] if not item["builtin"]}
        assert states == {"good": "ok", "base": "broken", "list": "broken", "name": "partial"}
        for key in ("base", "list", "name"):
            assert await _call(routes.admin_checkout_layout_delete_route, key=key) == {"ok": True}
        listing = await _call(routes.admin_checkout_layouts_route)
        assert listing["active_key"] is None
        assert listing["layouts"][-1]["key"] == "good"

    async def test_the_same_picture_uploaded_at_once_is_one_picture(self) -> None:
        upload = _request()
        upload.content_type = "multipart/form-data"
        async with self.factory() as session:
            original = type(session).scalar
        answers: list[dict[str, Any]] = []

        async def late(session: Any, *args: Any, **kwargs: Any) -> Any:
            """The other upload commits right after this one has looked."""

            found = await original(session, *args, **kwargs)
            if not answers:
                answers.append({})
                answers[0] = _json(await routes.admin_checkout_layout_asset_upload_route(upload))
            return found

        with (
            patch.object(routes, "_read_upload", AsyncMock(return_value=(_png(), "", "a"))),
            patch.object(type(session), "scalar", late),
        ):
            second = _json(await routes.admin_checkout_layout_asset_upload_route(upload))
        assert second["ok"] is True and second == answers[0]

    async def test_templates_created_at_once_get_keys_of_their_own(self) -> None:
        copy: tuple[Any, dict[str, Any]] = (
            routes.admin_checkout_layout_copy_route,
            {"based_on": "steps", "name": {"en": "Same"}},
        )
        load: tuple[Any, dict[str, Any]] = (
            routes.admin_checkout_layout_import_route,
            {"layout": {"key": "same"}},
        )
        original = routes.stored_keys
        waiting = [copy, load, copy]
        created: list[str] = []

        async def late(session: Any) -> set[str]:
            """Another template is saved right after this one has looked for a free key."""

            keys: set[str] = await original(session)
            if waiting:
                created.append((await _call(*waiting.pop()))["item"]["key"])
            return keys

        with patch.object(routes, "stored_keys", late):
            created.append((await _call(*copy))["item"]["key"])
        assert sorted(created) == ["same", "same-2", "same-3", "same-4"]
        listing = await _call(routes.admin_checkout_layouts_route)
        assert [item["key"] for item in listing["layouts"][-4:]] == created

    async def test_activating_and_deleting_take_the_same_row_lock(self) -> None:
        await self._stored("mine")
        locked: list[bool] = []

        def note(state: Any) -> None:
            if state.is_select and "checkout_layouts" in str(state.statement):
                locked.append(state.statement._for_update_arg is not None)

        event.listen(Session, "do_orm_execute", note)
        self.addCleanup(event.remove, Session, "do_orm_execute", note)
        await _call(routes.admin_checkout_layout_active_route, {"key": "mine"})
        assert locked == [True]
        await _call(routes.admin_checkout_layout_delete_route, key="mine")
        assert locked == [True, True]

    async def test_a_new_template_never_goes_live_by_an_old_active_key(self) -> None:
        for handler, body in (
            (routes.admin_checkout_layout_import_route, {"layout": {"key": "mine"}}),
            (
                routes.admin_checkout_layout_copy_route,
                {"based_on": "steps", "name": {"en": "Other"}},
            ),
        ):
            key = "mine" if "layout" in body else "other"
            async with self.factory() as session:
                await store.set_active_key(session, key)
                await session.commit()
            created = await _call(handler, body)
            assert created["item"]["key"] == key
            assert await store.load_active_layout(self.factory) is None
            assert (await _call(routes.admin_checkout_layouts_route))["active_key"] is None

    async def _picture(self, digit: str) -> str:
        async with self.factory() as session:
            session.add(
                CheckoutLayoutAsset(sha256=digit * 64, content_type="image/webp", body=b"x", size=1)
            )
            await session.commit()
        return f"/api/checkout-layouts/assets/{digit * 64}.webp"

    async def _listed(self) -> dict[str, list[str]]:
        answer = await _call(routes.admin_checkout_pictures_route)
        return {
            item["url"]: [entry["key"] for entry in item["used_in"]] for item in answer["pictures"]
        }

    async def _delete(self, url: str, confirmed: str = "") -> dict[str, Any]:
        request = _request(sha256=url.rsplit("/", 1)[1].split(".")[0])
        request.query = {"confirmed": confirmed} if confirmed else {}
        return _json(await routes.admin_checkout_picture_delete_route(request))

    async def _layouts(self) -> dict[str, dict[str, Any]]:
        async with self.factory() as session:
            return {record.key: record.layout for record in await store.list_records(session)}

    async def test_pictures_are_listed_with_the_templates_that_show_them(self) -> None:
        shown, spare = await self._picture("a"), await self._picture("b")
        await self._stored("mine", layout={"tariffs": {"a": {"image": shown}}, "picture": shown})
        # A template this version cannot read names its pictures too.
        await self._stored("later", layout={"new": [{"look": shown}]})
        await _call(routes.admin_checkout_layout_active_route, {"key": "mine"})
        assert await self._listed() == {shown: ["mine", "later"], spare: []}
        answer = await _call(routes.admin_checkout_pictures_route)
        item = next(item for item in answer["pictures"] if item["url"] == shown)
        assert (item["content_type"], item["size"], item["sha256"]) == ("image/webp", 1, "a" * 64)
        assert [entry["active"] for entry in item["used_in"]] == [True, False]
        assert "body" not in item

    async def test_a_picture_no_template_shows_stays_until_it_is_deleted(self) -> None:
        spare = await self._picture("a")
        for _ in range(3):
            await _call(routes.admin_checkout_layout_copy_route, {"based_on": "steps"})
        assert spare in await self._listed()
        assert (await self._delete(spare)) == {"ok": True}
        assert await self._listed() == {}
        # Another administrator was faster.
        assert (await self._delete(spare))["error"] == "checkout_picture_not_found"

    async def test_a_picture_in_use_is_deleted_only_with_every_template_confirmed(self) -> None:
        url, other = await self._picture("a"), await self._picture("b")
        mine = {
            "picture": url,
            "tariffs": {"a": {"image": url}, "b": {"image": url, "accent": "#112233"}},
            "scenarios": {"gift": {"picture": url, "motion": "none"}, "addon": {"picture": other}},
        }
        await self._stored("mine", layout=mine)
        await self._stored("later", layout={"new": [{"look": url}, url]})
        for confirmed in ("", "mine", "mine,somebody"):
            refusal = await self._delete(url, confirmed)
            assert refusal["error"] == "checkout_picture_in_use"
            assert [entry["key"] for entry in refusal["used_in"]] == ["mine", "later"]
        assert (await self._layouts())["mine"] == mine
        assert (await self._delete(url, "mine,later")) == {"ok": True}
        assert await self._layouts() == {
            "mine": {
                "tariffs": {"b": {"accent": "#112233"}},
                "scenarios": {"gift": {"motion": "none"}, "addon": {"picture": other}},
            },
            "later": {"new": [{}]},
        }
        async with self.factory() as session:
            logged = (await session.scalars(select(MessageLog))).one()
        assert logged.event_type == "admin_delete_checkout_picture_webapp"
        assert logged.user_id == 1 and "templates=mine,later" in (logged.content or "")

    async def test_a_picture_a_tariff_shows_is_not_deleted(self) -> None:
        url = await self._picture("a")
        sold = {"monthly_gb": 100, "prices_rub": {"1": 150}, "enabled_periods": [1]}
        tariffs = TariffsConfig.model_validate(
            {
                "default_tariff": "pro",
                "tariffs": [
                    {
                        "key": "pro",
                        "billing_model": "period",
                        **sold,
                        "appearance": {"picture": url},
                    },
                    {"key": "lite", "billing_model": "period", **sold},
                ],
            }
        )
        settings = SimpleNamespace(tariffs_config=tariffs, WEBAPP_THEMES_DIR="/nonexistent")
        with patch.object(routes, "get_settings", return_value=settings):
            refusal = await self._delete(url, "anything")
            listed = await _call(routes.admin_checkout_pictures_route)
        assert refusal["error"] == "checkout_picture_blocked"
        assert refusal["tariffs"] == [{"key": "pro", "name": {}}]
        assert refusal["themes"] == []
        assert listed["pictures"][0]["tariffs"] == [{"key": "pro", "name": {}}]
        assert url in await self._listed()

    async def test_a_picture_a_payment_button_shows_is_not_deleted(self) -> None:
        url = await self._picture("a")
        settings = SimpleNamespace(
            tariffs_config=None,
            WEBAPP_THEMES_DIR="/nonexistent",
            DEFAULT_LANGUAGE="ru",
            PAYMENT_STARS_WEBAPP_ICON=url,
            PAYMENT_STARS_WEBAPP_LABEL_RU="Звёзды",
            PAYMENT_STARS_WEBAPP_LABEL_EN="Stars",
        )
        with patch.object(routes, "get_settings", return_value=settings):
            refusal = await self._delete(url, "anything")
            listed = await _call(routes.admin_checkout_pictures_route)
        button = {"key": "stars", "name": {"ru": "Звёзды", "en": "Stars"}}
        assert refusal["error"] == "checkout_picture_blocked"
        assert refusal["payments"] == [button]
        assert refusal["themes"] == refusal["tariffs"] == []
        assert listed["pictures"][0]["payments"] == [button]
        assert url in await self._listed()

    async def test_a_picture_a_theme_or_its_draft_shows_is_not_deleted(self) -> None:
        url = await self._picture("a")
        names = {"ru": "Ночь"}
        uses = {
            "a" * 64: [
                ThemeUse("night", names, "current"),
                ThemeUse("day", {}, "draft"),
                ThemeUse("old", {}, "revision"),
            ]
        }
        with patch.object(routes, "theme_uses", return_value=uses):
            refusal = await self._delete(url, "anything")
            listed = await _call(routes.admin_checkout_pictures_route)
        assert refusal["error"] == "checkout_picture_blocked"
        assert refusal["themes"] == [
            {"key": "night", "name": names, "place": "current"},
            {"key": "day", "name": {}, "place": "draft"},
        ]
        assert [use["place"] for use in listed["pictures"][0]["themes"]] == [
            "current",
            "draft",
            "revision",
        ]
        assert url in await self._listed()

    async def test_a_picture_stays_while_the_themes_cannot_be_read(self) -> None:
        url = await self._picture("a")
        broken = PackageError("registry_invalid", status=500)
        with patch.object(routes, "theme_uses", side_effect=broken):
            refusal = await self._delete(url)
        assert refusal["error"] == "checkout_picture_themes_unknown"
        assert url in await self._listed()

    async def test_an_older_revision_does_not_keep_a_picture(self) -> None:
        url = await self._picture("a")
        uses = {"a" * 64: [ThemeUse("old", {}, "revision")]}
        with patch.object(routes, "theme_uses", return_value=uses):
            assert (await self._delete(url)) == {"ok": True}
        assert url not in await self._listed()

    async def test_the_customer_never_gets_a_picture_the_store_lost(self) -> None:
        url = await self._picture("a")
        absent = f"/api/checkout-layouts/assets/{'c' * 64}.webp"
        layout = {"key": "mine", "picture": url, "tariffs": {"a": {"image": absent}}}
        imported = await _call(routes.admin_checkout_layout_import_route, {"layout": layout})
        key = imported["item"]["key"]
        await _call(routes.admin_checkout_layout_active_route, {"key": key})
        served = await store.load_active_layout(self.factory)
        assert served is not None and served["picture"] == url and served["tariffs"] == {}
        assert (await self._delete(url, key)) == {"ok": True}
        served = await store.load_active_layout(self.factory)
        assert served is not None and "picture" not in served
        # The template still waits for the file it was imported with.
        assert (await self._layouts())[key]["tariffs"] == {"a": {"image": absent}}

    async def test_the_same_file_uploaded_again_is_back_at_its_address(self) -> None:
        upload = _request()
        upload.content_type = "multipart/form-data"

        async def send() -> str:
            with patch.object(routes, "_read_upload", AsyncMock(return_value=(_png(), "", "a"))):
                answer = _json(await routes.admin_checkout_layout_asset_upload_route(upload))
            return str(answer["url"])

        url = await send()
        sha256 = url.rsplit("/", 1)[1].split(".")[0]
        await self._stored("mine", layout={"tariffs": {"a": {"image": url}}})
        await _call(routes.admin_checkout_layout_active_route, {"key": "mine"})
        async with self.factory() as session:
            await session.execute(delete(CheckoutLayoutAsset))
            await session.commit()
        store.invalidate_active_layout_cache()
        served = await store.load_active_layout(self.factory)
        assert served is not None and served["tariffs"] == {}
        with pytest.raises(web.HTTPNotFound) as gone:
            await routes.checkout_layout_asset_route(_request(sha256=sha256, ext="png"))
        assert gone.value.headers["Cache-Control"] == "no-store"

        assert await send() == url
        assert (
            await routes.checkout_layout_asset_route(_request(sha256=sha256, ext="png"))
        ).status == 200
        served = await store.load_active_layout(self.factory)
        assert served is not None and served["tariffs"]["a"]["image"] == url

    async def test_import_counts_the_pictures_this_store_does_not_have(self) -> None:
        upload = _request()
        upload.content_type = "multipart/form-data"
        with patch.object(routes, "_read_upload", AsyncMock(return_value=(_png(), "", "a"))):
            here = _json(await routes.admin_checkout_layout_asset_upload_route(upload))["url"]
        absent, other = (f"/api/checkout-layouts/assets/{digit * 64}.webp" for digit in "ab")
        layout = {
            "picture": absent,
            "tariffs": {"a": {"image": here}, "b": {"image": absent}, "c": {"image": other}},
            "scenarios": {"gift": {"picture": "builtin:sun"}, "renewal": {"picture": "tariff"}},
        }
        answer = await _call(routes.admin_checkout_layout_import_route, {"layout": layout})
        assert answer["missing_pictures"] == 2
        assert answer["item"]["layout"]["tariffs"]["a"] == {"image": here}
        plain = await _call(routes.admin_checkout_layout_import_route, {"layout": {}})
        assert plain["missing_pictures"] == 0

    async def test_stored_layout_that_no_longer_validates_falls_back_to_its_base(self) -> None:
        factory = self.factory
        async with factory() as session:
            session.add(
                CheckoutLayoutRecord(
                    key="old", name={"en": "Old"}, based_on="steps", layout={"flow": "carousel"}
                )
            )
            await session.commit()
            record = await store.get_record(session, "old")
        assert record is not None
        layout = store.record_layout(record)
        assert (layout.key, layout.flow, layout.based_on) == ("old", "steps", "steps")

    async def test_refresh_picks_up_another_process_selection_once_per_interval(self) -> None:
        with patch.object(active_cache, "monotonic", return_value=100.0) as clock:
            assert await store.load_active_layout(self.factory) is None
            # A different process committed its selection without invalidating this cache.
            async with self.factory() as session:
                await store.set_active_key(session, "compact")
                await store.clear_active_key_if_selected(session, "old")
                await session.commit()
            clock.return_value += store._CACHE_TTL_SECONDS
            with patch.object(store, "get_active_key", wraps=store.get_active_key) as reads:
                results = await asyncio.gather(
                    *(store.load_active_layout(self.factory) for _ in range(3))
                )
            assert reads.await_count == 1
            assert all(item and item["key"] == "compact" for item in results)
            async with self.factory() as session:
                await store.clear_active_key_if_selected(session, "compact")
                await session.commit()
            clock.return_value += store._CACHE_TTL_SECONDS
            assert await store.load_active_layout(self.factory) is None

    async def test_active_layout_load_failure_is_not_fatal(self) -> None:
        store.invalidate_active_layout_cache()
        broken = MagicMock(side_effect=RuntimeError("db down"))
        assert await store.load_active_layout(broken) is None
        assert store.cached_active_layout() is None
        broken.reset_mock()
        assert await store.load_active_layout(broken) is None
        broken.assert_not_called()
        store.invalidate_active_layout_cache()

    async def test_bootstrap_config_carries_the_active_layout_without_a_query_per_load(
        self,
    ) -> None:
        settings = Settings(
            _env_file=None, BOT_TOKEN="123456:token", POSTGRES_USER="u", POSTGRES_PASSWORD="p"
        )
        request = cast(
            web.Request,
            SimpleNamespace(
                app={
                    "settings": settings,
                    "webapp_settings_cache": {"ts": 0.0, "data": {}},
                    "i18n": None,
                    "async_session_factory": self.factory,
                },
                query={},
            ),
        )
        await webapp_assets._load_checkout_layout(request)
        config = webapp_assets._build_webapp_bootstrap_payload(request)["config"]
        self.assertIsNone(config["checkoutLayout"])

        await _call(routes.admin_checkout_layout_active_route, {"key": "compact"})
        with patch.object(store, "get_active_key", wraps=store.get_active_key) as reads:
            for _ in range(3):
                await webapp_assets._load_checkout_layout(request)
        self.assertEqual(reads.await_count, 1)
        config = webapp_assets._build_webapp_bootstrap_payload(request)["config"]
        self.assertEqual(config["checkoutLayout"]["key"], "compact")
        self.assertEqual(config["checkoutLayout"]["density"], "regular")
