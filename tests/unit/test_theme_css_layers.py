"""Cascade layers of the theme contract on the server: what each style sheet is served in."""

from __future__ import annotations

import asyncio
import hashlib
import json
import re
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from aiohttp.test_utils import make_mocked_request

from bot.app.web.admin_api_impl import plugin_packages
from bot.app.web.webapp import extension_runtime
from bot.app.web.webapp.assets_looks import look_style_sheet
from bot.app.web.webapp.assets_theme import (
    _app_deeplink_theme_head_markup,
    _initial_theme_head_markup,
    _load_theme_css_asset,
    _theme_css_href_for_html,
)
from bot.plugins.extensions import ExtensionContributions, UserContext
from bot.plugins.extensions.registry import ExtensionRegistry, set_registry
from config.theme_packages.archive import deterministic_zip
from config.theme_packages.css import (
    CASCADE_LAYERS,
    CUSTOM_LAYER,
    LAYER_ORDER_RULE,
    LEGACY_LAYER,
    THEME_CSS_LAYERS_QUERY,
    layered_asset,
    roles_rule,
    wrap_in_layer,
)
from config.theme_packages.models import InstallRequest, PackageError, ThemeSource
from config.theme_packages.operations import create_import, inspect_import, install_import
from config.theme_packages.registry import css_layer, read_registry
from config.webapp_themes_config import builtin_webapp_themes_config
from config.webapp_themes_models import WebappTheme

ROOT = Path(__file__).resolve().parents[2]
TEMPLATES = ROOT / "backend" / "bot" / "app" / "web" / "templates"
ORDER = "@layer core.reset, core.base, core.looks, plugins, theme.style, theme.custom;"


def test_layers_match_the_theme_contract() -> None:
    contract = json.loads(
        (
            ROOT / "backend" / "config" / "theme_packages" / "contract" / "theme-contract.json"
        ).read_text(encoding="utf-8")
    )
    assert [layer["name"] for layer in contract["layers"]] == list(CASCADE_LAYERS)
    assert LAYER_ORDER_RULE == ORDER
    assert LEGACY_LAYER == "core.base" and CUSTOM_LAYER == "theme.custom"


def test_wrap_keeps_imports_on_top_and_puts_what_they_bring_into_the_layer() -> None:
    css = (
        '@import url("https://fonts.googleapis.com/css2?family=Press+Start+2P");\n'
        '@property --tilt{syntax:"*";inherits:false}\n'
        ".a{color:red}\n@layer own{.b{color:blue}}\n"
    )
    assert wrap_in_layer(css) == (
        f"{ORDER}\n"
        '@import url("https://fonts.googleapis.com/css2?family=Press+Start+2P") layer(core.base);\n'
        '@property --tilt{syntax:"*";inherits:false}\n'
        "@layer core.base {\n.a{color:red}\n@layer own{.b{color:blue}}\n}\n"
    )
    named = wrap_in_layer(
        '@import "a.css" layer(z) screen;@import url(b.css) layer;.q{}', "theme.custom"
    )
    assert '@import "a.css" layer(theme.custom.z) screen;' in named
    assert "@import url(b.css) layer(theme.custom);" in named


def test_wrap_drops_rules_a_browser_drops_instead_of_closing_the_layer_early() -> None:
    wrapped = wrap_in_layer(".a{color:red}\n}.c{color:blue}\n.d{color:green}")
    assert wrapped == f"{ORDER}\n@layer core.base {{\n.a{{color:red}}\n\n.d{{color:green}}\n}}\n"
    assert wrap_in_layer("") == ORDER + "\n"


def install_package(root: Path, key: str, theme_api: int | None) -> str:
    metadata: dict[str, object] = {"schema_version": 1, "version": "1.0.0"}
    if theme_api is not None:
        metadata["compatibility"] = {"theme_api": theme_api}
    files = {
        f"{key}/theme.json": json.dumps(
            {
                "key": key,
                "names": {"en": key.title()},
                "css_file": "theme.css",
                "tokens": {"bg": "#112233"},
                "enabled": True,
            }
        ).encode(),
        f"{key}/theme-package.json": json.dumps(metadata).encode(),
        f"{key}/theme.css": f"html.theme-key-{key}{{color:#112233}}".encode(),
    }
    record = inspect_import(
        root, create_import(root, 7, ThemeSource(label="sample.zip")), deterministic_zip(files)
    )
    if record.state != "ready":
        raise PackageError(record.candidates[0].error or "not_ready")
    body = InstallRequest.model_validate(
        {
            "choices": [{"key": key, "action": "install"}],
            "expected_generation": read_registry(root).generation,
            "idempotency_key": f"layers-{key}-install-0001",
        }
    )
    install_import(root, record.id, 7, body)
    digest: str = read_registry(root).entries[key].digest
    return digest


@pytest.mark.parametrize(
    ("theme_api", "layer"), [(None, "core.base"), (1, "core.base"), (2, "theme.custom")]
)
def test_package_css_is_served_in_the_layer_of_its_contract(
    tmp_path: Path, theme_api: int | None, layer: str
) -> None:
    digest = install_package(tmp_path, "ocean", theme_api)
    assert css_layer(tmp_path, digest) == layer
    for path in ("ocean/theme.css", f"ocean/revisions/{digest}/theme.css"):
        text, _etag = _load_theme_css_asset(str(tmp_path), Path(path))
        assert text.startswith(ORDER), path
        # The roles reach the core's rules for a theme of contract 2 alone.
        roles = f"{roles_rule()}\n" if layer == CUSTOM_LAYER else ""
        assert f"@layer {layer} {{\n{roles}html.theme-key-ocean{{color:#112233}}\n}}" in text, path
        assert ("--role-radius-card: var(--radius-card);" in text) == (theme_api == 2)


def test_archive_accepts_both_contracts_and_refuses_a_newer_one(tmp_path: Path) -> None:
    install_package(tmp_path, "one", 1)
    install_package(tmp_path, "two", 2)
    assert set(read_registry(tmp_path).entries) == {"one", "two"}
    files = {
        "three/theme.json": json.dumps(
            {"key": "three", "names": {"en": "Three"}, "css_file": "theme.css"}
        ).encode(),
        "three/theme-package.json": json.dumps({"compatibility": {"theme_api": 3}}).encode(),
        "three/theme.css": b"html.theme-key-three{color:red}",
    }
    record = inspect_import(
        tmp_path, create_import(tmp_path, 7, ThemeSource(label="x.zip")), deterministic_zip(files)
    )
    assert record.candidates[0].error == "incompatible_theme_api"


def test_themes_without_a_package_are_in_the_core_layer(tmp_path: Path) -> None:
    (tmp_path / "custom").mkdir()
    (tmp_path / "custom" / "theme.css").write_text(".theme-key-custom{--bg:red}", "utf-8")
    text, _etag = _load_theme_css_asset(str(tmp_path), Path("custom/theme.css"))
    assert text == f"{ORDER}\n@layer core.base {{\n.theme-key-custom{{--bg:red}}\n}}\n"
    assert css_layer(tmp_path, "") == "core.base"


def test_look_sheets_of_the_built_in_themes_keep_their_cascade() -> None:
    # Windows 95 and ASCII were themes of theme_api 1 in core.base; their looks are
    # served in the same layer, so the core and they cascade as before.
    served = look_style_sheet("win95")
    assert served is not None
    windows95, version = served
    assert len(version) == 12
    # The font is the theme's own file: nothing is imported from elsewhere.
    assert windows95.startswith(ORDER + "\n@layer core.base {\n@font-face {")
    assert "/webapp-theme-assets/windows95/fonts/latin.woff2" in windows95
    assert '[data-look-surface="win95"]' in windows95
    assert ".theme-key-windows95" not in windows95
    assert look_style_sheet("ascii") is not None
    assert look_style_sheet("glass") is None


def test_theme_css_address_differs_from_the_copy_cached_before_the_layers() -> None:
    theme = WebappTheme(key="neon", css_file="style.css", assets_version=7)
    assert _theme_css_href_for_html(theme) == (
        f"/webapp-theme-css/neon/style.css?v=7&{THEME_CSS_LAYERS_QUERY}"
    )
    theme.assets_version = 0
    assert _theme_css_href_for_html(theme) == (
        f"/webapp-theme-css/neon/style.css?{THEME_CSS_LAYERS_QUERY}"
    )


def test_first_frame_style_is_in_the_core_layer() -> None:
    catalog = builtin_webapp_themes_config("#abcdef")
    theme = catalog.themes[0]
    request = SimpleNamespace(get=lambda key, default="": "nonce")
    for markup in (
        _initial_theme_head_markup(request, theme, "#abcdef"),
        _app_deeplink_theme_head_markup(request, theme, catalog, "#abcdef"),
    ):
        style = markup[markup.index('<style id="webapp-initial-theme"') :]
        body = style[style.index(">") + 1 : style.index("</style>")]
        assert body.startswith(f"{ORDER}\n@layer core.base {{\n"), body
        assert body.endswith("\n}\n")


@pytest.mark.parametrize("name", ["subscription_webapp.html", "open_app_gateway.html"])
def test_inline_styles_of_the_pages_are_in_the_core_layer(name: str) -> None:
    page = (TEMPLATES / name).read_text(encoding="utf-8")
    styles = re.findall(r"<style[^>]*>(.*?)</style>", page, re.S)
    assert styles
    for style in styles:
        statements = [
            line.strip()
            for line in style.splitlines()
            if line.strip() and not line.strip().startswith("/*")
        ]
        assert statements[:2] == [ORDER, "@layer core.base {"], name
        assert statements[-1] == "}", name


def plugin_release(tmp_path: Path, digest: str, data: bytes) -> None:
    release = tmp_path / "releases/devices" / digest
    (release / "frontend").mkdir(parents=True)
    (release / "frontend/style.css").write_bytes(data)
    (release / "plugin.json").write_text(
        json.dumps(
            {
                "frontend": {
                    "entry": "admin.js",
                    "styles": ["style.css"],
                    "user": {"entry": "customer.js", "styles": ["style.css"]},
                },
                "files": {"frontend/style.css": hashlib.sha256(data).hexdigest()},
            }
        ),
        encoding="utf-8",
    )


def test_customer_plugin_style_sheet_is_served_in_the_core_layer(tmp_path: Path) -> None:
    registry = ExtensionRegistry()
    registry.register("devices", "1", ExtensionContributions())
    set_registry(registry)
    digest = "b" * 64
    data = b".devices-card{color:red}"
    plugin_release(tmp_path, digest, data)
    state = {"installations": {"devices": {"enabled": True, "digest": digest}}}

    class Context:
        async def __aenter__(self) -> UserContext:
            return UserContext(SimpleNamespace(), 42, "ru")

        async def __aexit__(self, *_args: object) -> None:
            return None

    request = SimpleNamespace(
        match_info={"owner": "devices", "digest": digest, "path": "style.css"}
    )
    try:
        with (
            patch.object(extension_runtime, "user_context", lambda _request: Context()),
            patch.object(extension_runtime, "package_root", return_value=tmp_path),
            patch.object(extension_runtime, "read_state", return_value=state),
        ):
            response = asyncio.run(extension_runtime.extension_asset_route(request))
    finally:
        set_registry(ExtensionRegistry())
    assert (
        response.body == f"{ORDER}\n@layer core.base {{\n.devices-card{{color:red}}\n}}\n".encode()
    )
    assert response.headers["ETag"] == f'"{hashlib.sha256(data).hexdigest()}-layered"'


def test_admin_plugin_style_sheet_is_served_in_the_core_layer(tmp_path: Path) -> None:
    digest = "c" * 64
    data = b".devices-admin{color:red}"
    plugin_release(tmp_path, digest, data)
    state = {"installations": {"devices": {"enabled": True, "digest": digest}}}
    request = make_mocked_request(
        "GET",
        f"/api/admin/plugins/assets/devices/{digest}/style.css",
        match_info={"plugin_id": "devices", "digest": digest, "path": "style.css"},
    )
    with (
        patch.object(plugin_packages, "_require_admin_user_id", lambda _request: 1),
        patch.object(plugin_packages, "package_root", return_value=tmp_path),
        patch.object(plugin_packages, "read_state", return_value=state),
    ):
        response = asyncio.run(plugin_packages.admin_plugin_asset_route(request))
    assert (
        response.body == f"{ORDER}\n@layer core.base {{\n.devices-admin{{color:red}}\n}}\n".encode()
    )
    assert response.headers["ETag"] == f'"{hashlib.sha256(data).hexdigest()}-layered"'


def test_served_sheet_follows_a_changed_file(tmp_path: Path) -> None:
    sheet = tmp_path / "custom" / "theme.css"
    sheet.parent.mkdir()
    sheet.write_text(".theme-key-custom{--bg:red}", "utf-8")
    first, first_tag = _load_theme_css_asset(str(tmp_path), Path("custom/theme.css"))
    assert _load_theme_css_asset(str(tmp_path), Path("custom/theme.css")) == (first, first_tag)
    sheet.write_text(".theme-key-custom{--bg:#123456}", "utf-8")
    second, second_tag = _load_theme_css_asset(str(tmp_path), Path("custom/theme.css"))
    assert "--bg:#123456" in second and second_tag != first_tag


def test_a_plugins_sheet_is_not_parsed_for_every_customer(monkeypatch: pytest.MonkeyPatch) -> None:
    parsed: list[str] = []

    def parse(text: str, layer: str) -> str:
        parsed.append(text)
        return f"{layer}{{{text}}}"

    monkeypatch.setattr("config.theme_packages.css.wrap_in_layer", parse)
    sheet = b".only-in-this-test{color:red}"
    assert layered_asset(sheet) == layered_asset(bytes(bytearray(sheet)))
    assert layered_asset(sheet, CUSTOM_LAYER) != layered_asset(sheet)
    assert len(parsed) == 2
