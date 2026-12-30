"""A theme's own fonts by role and icons of the menu travel in its ZIP.

The fonts live in the shop's media library next to the pictures, under addresses of
their own (``…/<sha256>.woff2``); the ZIP carries copies in ``fonts/`` and the icons in
``icons/``. The store of fonts takes a font only, by its own signature.
"""

from __future__ import annotations

import asyncio
import hashlib
import io
import json
import zipfile
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast

import pytest
from aiohttp import web
from sqlalchemy import select

from bot.app.web import theme_fonts
from bot.app.web.admin_api_impl import theme_files
from bot.services.appearance_assets import CheckoutAssetError, prepare_theme_font
from config.theme_packages.builder import ThemeBuilder, compiled_fields
from config.theme_packages.models import ExportRequest, InstallRequest, ThemeSource
from config.theme_packages.operations import (
    create_import,
    export_themes,
    inspect_import,
    install_import,
)
from config.theme_packages.registry import read_registry
from config.theme_packages.theme_files import referenced_files
from config.webapp_themes_style import icon_declarations, lenient_icon_files
from db.checkout_layout_models import CheckoutLayoutAsset
from tests.unit.test_theme_files import REQUEST, _library, _theme

FONT = b"wOF2" + bytes(range(200))
ICON = (
    b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 2 2"><circle cx="1" cy="1" r="1"/></svg>'
)


def _address(body: bytes, ext: str) -> str:
    return f"/api/checkout-layouts/assets/{hashlib.sha256(body).hexdigest()}.{ext}"


def test_a_font_is_read_by_its_signature() -> None:
    assert prepare_theme_font(FONT).extension == "woff2"
    assert prepare_theme_font(b"OTTO" + bytes(100)).content_type == "font/otf"
    for wrong in (b"", b"wOF2", b"<svg>" + bytes(100), b"wOF2" + bytes(400 * 1024)):
        with pytest.raises(CheckoutAssetError):
            prepare_theme_font(wrong)


def test_the_settings_name_their_fonts_and_icons() -> None:
    font, icon = _address(FONT, "woff2"), _address(ICON, "svg")
    builder = ThemeBuilder.model_validate(
        {
            "style": {
                "type": {"ui": {"file": font}, "menu": "plex"},
                "icons": {"set": {"home": icon}},
            }
        }
    )
    assert [(item.kind, item.ext) for item in referenced_files(builder)] == [
        ("fonts", "woff2"),
        ("icons", "svg"),
    ]
    fields = compiled_fields(builder)
    assert fields["font_files"] == {"ui": font}
    assert fields["icon_files"] == {"home": icon}
    assert {fields["looks"][name] for name in ("font_ui", "font_menu", "icon_set")} == {
        "file",
        "plex",
        "own",
    }
    for wrong in (
        {"type": {"ui": {"file": icon}}},
        {"type": {"ui": {"file": "https://fonts.example/a.woff2"}}},
        {"icons": {"set": {"home": font}}},
        {"icons": {"set": {"wallet": icon}}},
    ):
        with pytest.raises(ValueError):
            ThemeBuilder.model_validate({"style": wrong})


def test_a_figure_stands_for_an_icon_and_is_no_file() -> None:
    icon = _address(ICON, "svg")
    drawn = {"home": icon, "invite": "builtin:gift", "devices": "builtin:shield"}
    builder = ThemeBuilder.model_validate({"style": {"icons": {"set": drawn, "color": "own"}}})
    assert [(item.kind, item.ext) for item in referenced_files(builder)] == [("icons", "svg")]
    fields = compiled_fields(builder)
    assert fields["icon_files"] == drawn
    assert (fields["looks"]["icon_set"], fields["looks"]["icon_color"]) == ("own", "own")
    # The first frame has the file; the figure's version is the Mini App's to know.
    assert icon_declarations(drawn) == [f'--icon-home:url("{icon}")', "--icon-home-on:1"]
    # An entry of another version of the shop: what this one does not know is left out.
    assert lenient_icon_files({**drawn, "support": "builtin:unicorn"}) == drawn
    assert lenient_icon_files({"home": "builtin:wave"}) is None
    # A drawing is made for a whole screen, and a name has to be whole.
    for wrong in ("builtin:wave", "builtin:unicorn", "builtin:gift ", "x builtin:gift", "gift"):
        with pytest.raises(ValueError):
            ThemeBuilder.model_validate({"style": {"icons": {"set": {"home": wrong}}}})
    # Without the choice a theme says what it said before.
    plain = ThemeBuilder.model_validate({"style": {"icons": {"set": {"home": icon}}}})
    assert "icon_color" not in compiled_fields(plain)["looks"]
    assert "color" not in json.dumps(plain.model_dump(exclude_none=True)["style"]["icons"])


def test_a_theme_travels_with_its_fonts_and_icons(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    asyncio.run(_travels(tmp_path, monkeypatch))


async def _travels(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    font, icon = _address(FONT, "woff2"), _address(ICON, "svg")
    source_engine, source = await _library()
    target_engine, target = await _library()
    try:
        async with source() as session:
            await theme_files.FontStore().write(
                session, theme_files.ThemeFile("fonts", font[-70:-6], "woff2"), FONT
            )
            await theme_files.MediaStore().write(
                session, theme_files.ThemeFile("icons", icon[-68:-4], "svg"), ICON
            )
            await session.commit()
        shop = tmp_path / "shop"
        key = _theme(
            shop,
            {
                "style": {
                    "type": {"display": {"file": font}},
                    "icons": {"set": {"support": icon, "home": "builtin:home"}},
                }
            },
        )
        monkeypatch.setattr(theme_files, "get_session_factory", lambda request: source)
        extra = await theme_files.files_for_export(REQUEST, shop, [key])
        names = {f"fonts/{font.rsplit('/', 1)[1]}", f"icons/{icon.rsplit('/', 1)[1]}"}
        assert set(extra[key]) == names
        archive = export_themes(shop, ExportRequest(keys=[key]), extra)
        with zipfile.ZipFile(io.BytesIO(archive)) as zipped:
            assert {f"{key}/{name}" for name in names} <= set(zipped.namelist())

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
                    "idempotency_key": "glow-install-000002",
                }
            ),
        )
        monkeypatch.setattr(theme_files, "get_session_factory", lambda request: target)
        assert await theme_files.install_theme_files(REQUEST, other, installed.keys) == []
        async with target() as session:
            stored: Any = (
                await session.execute(
                    select(CheckoutLayoutAsset.sha256, CheckoutLayoutAsset.content_type)
                )
            ).all()
        assert sorted(stored) == sorted(
            [(font[-70:-6], "font/woff2"), (icon[-68:-4], "image/svg+xml")]
        )
    finally:
        await source_engine.dispose()
        await target_engine.dispose()


def test_a_font_must_be_a_font() -> None:
    asyncio.run(_not_a_font())


async def _not_a_font() -> None:
    engine, factory = await _library()
    try:
        async with factory() as session:
            with pytest.raises(theme_files.ThemeFileRefused, match="theme_font"):
                await theme_files.FontStore().write(
                    session, theme_files.ThemeFile("fonts", "0" * 64, "woff2"), ICON
                )
    finally:
        await engine.dispose()


def test_the_first_frame_declares_the_fonts_and_the_icons() -> None:
    from config.webapp_themes_style import font_faces, icon_declarations

    font, icon = _address(FONT, "woff2"), _address(ICON, "svg")
    faces = font_faces({"ui": font, "menu": "https://evil.example/a.woff2", "x": font})
    assert faces == (
        f'@font-face{{font-family:"Minishop Theme UI";src:url("{font}") format("woff2");'
        "font-display:swap}"
    )
    assert icon_declarations({"home": icon, "wallet": icon}) == [
        f'--icon-home:url("{icon}")',
        "--icon-home-on:1",
    ]


def test_a_font_too_large_is_refused_by_its_name(monkeypatch: pytest.MonkeyPatch) -> None:
    async def too_large(_request: object) -> tuple[bytes, str, str]:
        raise CheckoutAssetError("checkout_asset_too_large", "file is larger than 300 KB")

    monkeypatch.setattr(theme_fonts, "_require_admin_user_id", lambda _request: 1)
    monkeypatch.setattr(theme_fonts, "_read_upload", too_large)
    request = cast(web.Request, SimpleNamespace(content_type="multipart/form-data"))
    response = asyncio.run(theme_fonts.admin_appearance_font_upload_route(request))
    assert response.status == 400
    assert json.loads(cast(bytes, response.body))["error"] == "theme_font_too_large"
