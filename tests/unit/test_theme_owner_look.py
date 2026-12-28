"""«Colours and logo»: the owner's values over a theme of somebody else's."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any

import pytest

from config.theme_packages.archive import deterministic_zip
from config.theme_packages.models import InstallRequest, PackageError, ThemeSource
from config.theme_packages.operations import (
    create_import,
    inspect_import,
    install_import,
    rollback_theme,
)
from config.theme_packages.owner_look import (
    ThemeLook,
    ThemeLookOut,
    ThemeLookRequest,
    read_look,
    save_look,
)
from config.theme_packages.registry import library, read_registry, write_registry
from config.webapp_themes_config import (
    WebappThemesConfig,
    resolve_webapp_theme_tokens,
    resolved_webapp_themes_catalog,
)
from config.webapp_themes_models import ThemeTokens
from config.webapp_themes_store import write_webapp_theme_dir
from tests.unit.test_theme_package_api import client_context

ADMIN = {"Authorization": "Bearer user7", "X-Test-Admin": "yes"}
DESCRIPTOR: dict[str, Any] = {
    "key": "ocean",
    "names": {"en": "Ocean"},
    "active_variant": "light",
    "tokens": {"color_scheme": "light", "radius": "12px", "font_sans": "Inter, sans-serif"},
    "variants": {
        "light": {"bg": "#ffffff", "accent": "#112233"},
        "dark": {"bg": "#101010", "accent": "#445566"},
    },
}


def _install(root: Path, version: str, *, builder: bool = False, **changes: Any) -> None:
    files = {
        "ocean/theme.json": json.dumps({**DESCRIPTOR, **changes}).encode(),
        "ocean/theme-package.json": json.dumps({"version": version}).encode(),
    }
    if builder:
        files["ocean/builder.json"] = b'{"based_on": "dark"}'
    record = create_import(root, 7, ThemeSource(label="ocean.zip"))
    record = inspect_import(root, record, deterministic_zip(files))
    state = read_registry(root)
    choice = {"key": "ocean", "action": "update" if "ocean" in state.entries else "install"}
    request = InstallRequest.model_validate(
        {
            "choices": [choice],
            "expected_generation": state.generation,
            "idempotency_key": record.id,
        }
    )
    install_import(root, record.id, 7, request)


def _save(root: Path, tokens: dict[str, Any], **variants: dict[str, Any]) -> ThemeLookOut:
    own = ThemeLook.model_validate({"tokens": tokens, "variants": variants})
    generation = read_registry(root).generation
    save_look(root, "ocean", ThemeLookRequest(expected_generation=generation, own=own))
    return read_look(root, "ocean")


def _catalog(root: Path) -> WebappThemesConfig:
    return resolved_webapp_themes_catalog(
        theme_dir=root, primary_accent="#00fe7a", env_default_theme=None
    )


def _shown(root: Path, scheme: str, key: str = "ocean") -> ThemeTokens:
    theme = _catalog(root).theme_by_key(key)
    assert theme is not None
    return resolve_webapp_theme_tokens(theme, scheme)


def test_the_owners_values_stay_over_the_authors_updates_and_can_be_given_back(
    tmp_path: Path,
) -> None:
    _install(tmp_path, "1.0.0")
    look = read_look(tmp_path, "ocean")
    assert look.schemes == ["light", "dark"]
    assert look.author.variants["dark"] == {"bg": "#101010", "accent": "#445566"}
    assert look.author.tokens["radius"] == "12px" and look.own == ThemeLook()

    look = _save(
        tmp_path,
        {"radius": "4px", "transparency": 80, "home_logo_scale_mobile": 125},
        dark={"accent": "#ff0000", "bg": "#101010"},
    )
    # What equals the author's is not the owner's.
    assert look.own.variants == {"dark": {"accent": "#ff0000"}}
    assert look.own.tokens == {"radius": "4px", "transparency": 80, "home_logo_scale_mobile": 125}
    assert _shown(tmp_path, "dark").accent == "#ff0000"
    assert _shown(tmp_path, "light").accent == "#112233"

    # A new version of the author's: his other colours come, the owner's stay.
    updated = {
        "light": {"bg": "#fafafa", "accent": "#112233"},
        "dark": {"bg": "#000000", "accent": "#777777"},
    }
    _install(tmp_path, "2.0.0", variants=updated)
    dark = _shown(tmp_path, "dark")
    assert (dark.bg, dark.accent, dark.radius) == ("#000000", "#ff0000", "4px")
    look = read_look(tmp_path, "ocean")
    assert look.author.variants["dark"]["accent"] == "#777777"
    assert look.own.variants == {"dark": {"accent": "#ff0000"}}
    rollback_theme(tmp_path, "ocean", read_registry(tmp_path).generation)
    assert _shown(tmp_path, "dark").accent == "#ff0000"

    # One value back, then all of them; what is not a colour or a size is not touched.
    look = _save(tmp_path, {"radius": "4px"})
    assert _shown(tmp_path, "dark").accent == "#445566" and look.own.variants == {}
    entry = read_registry(tmp_path).entries["ocean"]
    _save(tmp_path, {})
    after = read_registry(tmp_path).entries["ocean"]
    assert _shown(tmp_path, "dark").radius == "12px"
    kept = {name: value for name, value in entry.overrides.items() if name != "tokens"}
    assert after.overrides == kept and kept["enabled"] is True


def test_changes_made_before_the_window_are_shown_in_it(tmp_path: Path) -> None:
    """The older core kept the owner's edits the same way: ``overrides`` of the entry."""
    _install(tmp_path, "1.0.0")
    state = read_registry(tmp_path)
    state.entries["ocean"].overrides = {
        "default": True,
        "looks": {"home_view": "compact"},
        "tokens": {"--lw-window": "#eeeeee"},
        "variants": {"light": {"accent": "#abcdef", "home_balance_visibility": "hidden"}},
    }
    write_registry(tmp_path, state)
    look = read_look(tmp_path, "ocean")
    assert look.own.tokens == {"--lw-window": "#eeeeee"}
    own = {"accent": "#abcdef", "home_balance_visibility": "hidden"}
    assert look.own.variants == {"light": own}
    _save(tmp_path, look.own.tokens, light={"home_balance_visibility": "hidden"})
    overrides = read_registry(tmp_path).entries["ocean"].overrides
    assert overrides["looks"] == {"home_view": "compact"} and overrides["default"] is True
    assert overrides["variants"] == {"light": {"home_balance_visibility": "hidden"}}


def test_a_stale_window_does_not_overwrite(tmp_path: Path) -> None:
    _install(tmp_path, "1.0.0")
    stale = read_look(tmp_path, "ocean").generation
    _save(tmp_path, {"radius": "4px"})
    request = ThemeLookRequest(expected_generation=stale, own=ThemeLook())
    with pytest.raises(PackageError) as caught:
        save_look(tmp_path, "ocean", request)
    assert (caught.value.code, caught.value.status) == ("catalog_changed", 409)


@pytest.mark.parametrize(
    "tokens",
    [
        {"accent": "red"},
        {"bg": "url(https://example.com/x)"},
        {"--own": "#fff;} body{display:none"},
        {"nope": "#ffffff"},
        {"transparency": 400},
    ],
)
def test_a_value_the_theme_cannot_take_is_refused(tmp_path: Path, tokens: dict[str, Any]) -> None:
    _install(tmp_path, "1.0.0")
    with pytest.raises(PackageError):
        _save(tmp_path, tokens)
    assert read_look(tmp_path, "ocean").own == ThemeLook()


def test_a_theme_with_settings_has_them_in_the_editor(tmp_path: Path) -> None:
    _install(tmp_path, "1.0.0", builder=True)
    for key, code in (("ocean", "theme_has_settings"), ("dark", "theme_not_found")):
        with pytest.raises(PackageError) as caught:
            read_look(tmp_path, key)
        assert caught.value.code == code


def test_a_server_folder_keeps_its_file(tmp_path: Path) -> None:
    folder = tmp_path / "ocean"
    folder.mkdir()
    file = folder / "theme.json"
    file.write_text(json.dumps(DESCRIPTOR), encoding="utf-8")
    before = file.read_bytes()
    _catalog(tmp_path)
    look = _save(tmp_path, {"radius": "4px"}, light={"accent": "#ff0000"})
    assert look.own.tokens == {"radius": "4px"}
    assert look.own.variants == {"light": {"accent": "#ff0000"}}
    assert _shown(tmp_path, "light").accent == "#ff0000"

    # Another save of the catalogue (a theme made active) keeps the author's file too.
    catalog = _catalog(tmp_path)
    data = catalog.model_dump(mode="json", exclude_none=True)
    data["default_theme"] = "ocean"
    changed = WebappThemesConfig.model_validate(data)
    write_webapp_theme_dir(
        tmp_path, changed, expected_generation=read_registry(tmp_path).generation
    )
    generation = read_registry(tmp_path).generation
    assert _catalog(tmp_path).default_theme == "ocean"
    # Reading does not write: the window's generation stays good.
    assert read_registry(tmp_path).generation == generation
    assert file.read_bytes() == before
    # An edit of the file by its author comes through beside the owner's colour.
    descriptor = {**DESCRIPTOR, "tokens": {**DESCRIPTOR["tokens"], "radius": "20px"}}
    descriptor["variants"] = {**DESCRIPTOR["variants"], "dark": {"bg": "#000000"}}
    file.write_text(json.dumps(descriptor), encoding="utf-8")
    assert _shown(tmp_path, "dark").bg == "#000000"
    assert _shown(tmp_path, "light").accent == "#ff0000"
    look = _save(tmp_path, {})
    assert look.own == ThemeLook() and _shown(tmp_path, "light").accent == "#112233"


def test_the_window_reads_and_saves_through_the_api(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _install(tmp_path, "1.0.0")
    path = "/api/admin/themes/library/ocean/look"

    async def scenario() -> None:
        async with client_context(tmp_path, monkeypatch) as client:
            assert (await client.get(path)).status == 401
            response = await client.get(path, headers=ADMIN)
            look = await response.json()
            assert response.status == 200 and look["schemes"] == ["light", "dark"]
            body = {
                "own": {"tokens": {}, "variants": {"dark": {"accent": "#ff0000"}}},
                "expected_generation": look["generation"],
            }
            response = await client.put(path, json=body, headers=ADMIN)
            assert response.status == 200 and (await response.json())["keys"] == ["ocean"]
            response = await client.get(path, headers=ADMIN)
            assert (await response.json())["own"]["variants"] == {"dark": {"accent": "#ff0000"}}
            # The generation the window was opened with is a stale one now.
            response = await client.put(path, json=body, headers=ADMIN)
            answer = await response.json()
            assert (response.status, answer["error"]) == (409, "catalog_changed")
            response = await client.get(path.replace("ocean", "dark"), headers=ADMIN)
            assert response.status == 404

    asyncio.run(scenario())


def _hidden(root: Path, key: str = "ocean") -> bool:
    items = {item.key: item for item in library(root, _catalog(root)).installations}
    return bool(items[key].has_hidden_look)


def test_colours_set_before_the_theme_got_settings_can_be_dropped(tmp_path: Path) -> None:
    """The author's update brought builder.json: the window is gone, the values act on."""
    _install(tmp_path, "1.0.0")
    _save(tmp_path, {"radius": "4px"}, dark={"accent": "#ff0000"})
    assert not _hidden(tmp_path)
    _install(tmp_path, "2.0.0", builder=True)
    assert _hidden(tmp_path) and _shown(tmp_path, "dark").accent == "#ff0000"
    generation = read_registry(tmp_path).generation
    # New values are not taken: the editor is the one place of its settings.
    own = ThemeLook.model_validate({"tokens": {"radius": "9px"}})
    with pytest.raises(PackageError) as caught:
        save_look(tmp_path, "ocean", ThemeLookRequest(expected_generation=generation, own=own))
    assert caught.value.code == "theme_has_settings"
    empty = ThemeLookRequest(expected_generation=generation, own=ThemeLook())
    save_look(tmp_path, "ocean", empty)
    assert not _hidden(tmp_path) and _shown(tmp_path, "dark").accent == "#445566"
    # The choices that are not a look stay.
    assert read_registry(tmp_path).entries["ocean"].overrides["enabled"] is True


def test_the_same_for_a_server_folder_named_otherwise(tmp_path: Path) -> None:
    folder = tmp_path / "ocean-folder"
    folder.mkdir()
    (folder / "theme.json").write_text(json.dumps(DESCRIPTOR), encoding="utf-8")
    _save(tmp_path, {"radius": "4px"})
    assert not _hidden(tmp_path)
    (folder / "builder.json").write_text('{"based_on": "dark"}', encoding="utf-8")
    assert _hidden(tmp_path)
    generation = read_registry(tmp_path).generation
    save_look(tmp_path, "ocean", ThemeLookRequest(expected_generation=generation, own=ThemeLook()))
    assert not _hidden(tmp_path)
