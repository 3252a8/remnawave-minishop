"""A ZIP of a theme carries the pictures of the media library its settings name.

«Download ZIP» puts copies in ``<theme>/media/<sha256>.<ext>``; installing the ZIP in
another shop puts them into its media library under the same sha256, so the addresses
the theme names work there. A copy the library would not take is reported and the
theme is installed all the same.
"""

from __future__ import annotations

import asyncio
import io
import zipfile
from pathlib import Path
from typing import Any, cast

import pytest
from aiohttp import web
from PIL import Image
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from bot.app.web.admin_api_impl import theme_files
from bot.services.builder_common.keys import unique_key
from config.theme_packages.builder import ThemeBuilder
from config.theme_packages.builder_revisions import (
    BuilderCreateRequest,
    BuilderPublishRequest,
    create_builder_theme,
    publish_builder_theme,
)
from config.theme_packages.models import ExportRequest, InstallRequest, ThemeSource
from config.theme_packages.operations import (
    create_import,
    export_themes,
    inspect_import,
    install_import,
)
from config.theme_packages.registry import read_registry
from config.theme_packages.theme_files import referenced_files
from config.webapp_themes_store import default_webapp_theme_descriptors
from db.checkout_layout_models import CheckoutLayoutAsset

BASES = default_webapp_theme_descriptors()
# The stores read their session factory from the request; the tests give theirs.
REQUEST = cast(web.Request, object())


def _png(colour: tuple[int, int, int]) -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (8, 8), colour).save(buffer, format="PNG")
    return buffer.getvalue()


def _url(body: bytes) -> str:
    import hashlib

    return f"/api/checkout-layouts/assets/{hashlib.sha256(body).hexdigest()}.png"


async def _library() -> Any:
    engine = create_async_engine("sqlite+aiosqlite://")
    async with engine.begin() as connection:
        await connection.run_sync(CheckoutLayoutAsset.__table__.create)
    return engine, async_sessionmaker(engine, expire_on_commit=False)


async def _store(factory: Any, body: bytes) -> None:
    async with factory() as session:
        await theme_files.MediaStore().write(
            session, theme_files.ThemeFile("media", _url(body)[-68:-4], "png"), body
        )
        await session.commit()


def _theme(root: Path, settings: dict[str, Any]) -> str:
    created = create_builder_theme(
        root,
        BuilderCreateRequest.model_validate(
            {"based_on": "dark", "name": "Glow", "expected_generation": 0}
        ),
        BASES,
        lambda used: unique_key(["glow"], used, reserved=set(), limit=64, fallback="theme"),
    )
    key = str(created.keys[0])
    publish_builder_theme(
        root,
        key,
        BuilderPublishRequest.model_validate(
            {
                "builder": {"based_on": "dark", "name": "Glow", **settings},
                "expected_generation": read_registry(root).generation,
            }
        ),
        BASES,
    )
    return key


def test_the_settings_name_their_pictures_once() -> None:
    picture = _url(_png((1, 2, 3)))
    other = _url(_png((4, 5, 6)))
    builder = ThemeBuilder.model_validate(
        {
            "style": {
                "background": {"kind": "media", "media": {"dark": picture, "light": picture}}
            },
            "screens": {
                "cabinet": {
                    "home": {
                        "blocks": [{"type": "hero", "variant": "own", "params": {"picture": other}}]
                    }
                }
            },
        }
    )
    assert [(item.kind, item.ext) for item in referenced_files(builder)] == [
        ("media", "png"),
        ("media", "png"),
    ]
    assert {item.sha256 for item in referenced_files(builder)} == {
        picture[-68:-4],
        other[-68:-4],
    }


def test_a_theme_travels_with_its_pictures(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    asyncio.run(_travels(tmp_path, monkeypatch))


async def _travels(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    good, large = _png((10, 20, 30)), _png((90, 80, 70))
    source_engine, source = await _library()
    target_engine, target = await _library()
    try:
        for body in (good, large):
            await _store(source, body)
        shop = tmp_path / "shop"
        key = _theme(
            shop,
            {
                "style": {"background": {"kind": "media", "media": {"dark": _url(good)}}},
                "screens": {
                    "cabinet": {
                        "home": {
                            "blocks": [
                                {
                                    "type": "hero",
                                    "variant": "own",
                                    "params": {"picture": _url(large)},
                                }
                            ]
                        }
                    }
                },
            },
        )
        monkeypatch.setattr(theme_files, "get_session_factory", lambda request: source)
        extra = await theme_files.files_for_export(REQUEST, shop, [key])
        names = {f"media/{_url(body)[-68:]}" for body in (good, large)}
        assert set(extra[key]) == names
        archive = export_themes(shop, ExportRequest(keys=[key]), extra)
        with zipfile.ZipFile(io.BytesIO(archive)) as zipped:
            assert {f"{key}/{name}" for name in names} <= set(zipped.namelist())

        # Another shop installs the ZIP; its library refuses the second picture.
        other = tmp_path / "other"
        record = inspect_import(
            other, create_import(other, 7, ThemeSource(label="glow.zip")), archive
        )
        installed = install_import(
            other,
            record.id,
            7,
            InstallRequest.model_validate(
                {
                    "choices": [{"key": key, "action": "install"}],
                    "expected_generation": read_registry(other).generation,
                    "idempotency_key": "glow-install-000001",
                }
            ),
        )
        real_write = theme_files.MediaStore.write

        async def write(self: Any, session: Any, item: Any, body: bytes) -> None:
            if body == large:
                raise theme_files.ThemeFileRefused("checkout_asset_too_large")
            await real_write(self, session, item, body)

        monkeypatch.setattr(theme_files.MediaStore, "write", write)
        monkeypatch.setattr(theme_files, "get_session_factory", lambda request: target)
        refused = await theme_files.install_theme_files(REQUEST, other, installed.keys)
        assert [(item.key, item.file, item.reason) for item in refused] == [
            (key, f"media/{_url(large)[-68:]}", "checkout_asset_too_large")
        ]
        async with target() as session:
            stored = (await session.scalars(select(CheckoutLayoutAsset.sha256))).all()
        assert stored == [_url(good)[-68:-4]]
    finally:
        await source_engine.dispose()
        await target_engine.dispose()


def test_a_copy_must_be_what_its_name_says() -> None:
    asyncio.run(_named())


async def _named() -> None:
    engine, factory = await _library()
    try:
        async with factory() as session:
            with pytest.raises(theme_files.ThemeFileRefused, match="theme_file_changed"):
                await theme_files.MediaStore().write(
                    session, theme_files.ThemeFile("media", "0" * 64, "png"), _png((1, 1, 1))
                )
            with pytest.raises(theme_files.ThemeFileRefused, match="checkout_asset"):
                await theme_files.MediaStore().write(
                    session, theme_files.ThemeFile("media", "0" * 64, "png"), b"not a picture"
                )
    finally:
        await engine.dispose()
