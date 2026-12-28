import os
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from PIL import Image

from bot.services.builder_common.keys import unique_key
from config.theme_packages.builder import ThemeBuilder, read_builder
from config.theme_packages.builder_revisions import (
    BuilderCreateRequest,
    BuilderDraft,
    BuilderPublishRequest,
    compiled_theme,
    create_builder_theme,
    discard_draft,
    publish_builder_theme,
    read_builder_theme,
    read_draft,
    save_draft,
)
from config.theme_packages.models import PackageError, ThemeSource
from config.theme_packages.operations import remove_theme, rollback_theme
from config.theme_packages.registry import managed_themes, read_registry, write_registry
from config.webapp_themes_config import resolved_webapp_themes_catalog
from config.webapp_themes_store import default_webapp_theme_descriptors, write_webapp_theme_dir

BASES = default_webapp_theme_descriptors()


def _key_from(name: str) -> Callable[[Callable[[str], bool]], str | None]:
    return lambda used: unique_key(
        [name], used, reserved={"dark", "light", "ascii", "windows95"}, limit=64, fallback="theme"
    )


def _create(root: Path, name: str = "Ночь", based_on: str = "windows95") -> str:
    request = BuilderCreateRequest.model_validate(
        {"based_on": based_on, "name": name, "expected_generation": read_registry(root).generation}
    )
    result = create_builder_theme(root, request, BASES, _key_from(name + " theme"))
    return str(result.keys[0])


def _publish(root: Path, key: str, builder: dict, css: str = "") -> None:
    request = BuilderPublishRequest.model_validate(
        {
            "builder": builder,
            "custom_css": css,
            "expected_generation": read_registry(root).generation,
        }
    )
    publish_builder_theme(root, key, request, BASES)


def test_a_new_theme_starts_from_its_base_and_is_served(tmp_path: Path) -> None:
    key = _create(tmp_path)
    assert key == "theme"
    opened = read_builder_theme(tmp_path, key)
    assert not opened.builtin
    assert opened.builder.based_on == "windows95" and opened.builder.name == "Ночь"
    assert [revision.version for revision in opened.revisions] == ["1.0.0"]
    (theme,) = managed_themes(tmp_path)
    assert theme.key == key and theme.names == {"ru": "Ночь", "en": "Ночь"}
    assert theme.looks is not None and theme.looks.surface == "win95"
    assert theme.tokens.bg == BASES["windows95"]["tokens"].get("bg", theme.tokens.bg)
    assert not theme.default


def test_saving_makes_a_revision_that_one_step_takes_back(tmp_path: Path) -> None:
    key = _create(tmp_path, based_on="dark")
    builder = {
        "based_on": "dark",
        "name": "Ночь",
        "description": "Тёмная, с плавающим меню",
        "style": {
            "tokens": {"bg": "#101820"},
            "shape": {"radius": 4},
            "looks": {"surface": "ascii"},
            "background": {"kind": "light"},
        },
        "screens": {"cabinet": {"nav": {"phone": {"format": "bar"}}}},
    }
    _publish(tmp_path, key, builder, css=".app-shell { --own: 1; }")
    opened = read_builder_theme(tmp_path, key)
    assert [revision.version for revision in opened.revisions] == ["2.0.0", "1.0.0"]
    assert opened.custom_css.strip() == ".app-shell { --own: 1; }"
    (theme,) = managed_themes(tmp_path)
    assert theme.tokens.bg == "#101820" and theme.tokens.radius == "4px"
    assert theme.looks is not None
    assert (theme.looks.surface, theme.looks.background, theme.looks.nav) == (
        "ascii",
        "light",
        "bar",
    )
    assert theme.css_file and theme.css_file.endswith("/style.css")
    entry = read_registry(tmp_path).entries[key]
    assert entry.metadata.description == {
        "ru": builder["description"],
        "en": builder["description"],
    }
    assert entry.metadata.compatibility.theme_api == 2
    stored = read_builder(tmp_path / "_packages" / entry.digest)
    assert stored is not None and stored.custom_css

    # The same settings again make no new revision.
    _publish(tmp_path, key, builder, css=".app-shell { --own: 1; }")
    assert len(read_builder_theme(tmp_path, key).revisions) == 2

    rollback_theme(tmp_path, key, read_registry(tmp_path).generation)
    (theme,) = managed_themes(tmp_path)
    assert theme.css_file is None and (theme.looks is None or theme.looks.surface is None)


def test_a_draft_is_kept_until_a_revision_is_saved(tmp_path: Path) -> None:
    key = _create(tmp_path)
    draft = BuilderDraft(
        builder=ThemeBuilder.model_validate({"based_on": "windows95", "name": "N"})
    )
    save_draft(tmp_path, key, draft)
    assert read_builder_theme(tmp_path, key).draft is not None
    _publish(tmp_path, key, {"based_on": "windows95", "name": "N"})
    assert read_draft(tmp_path, key) is None
    save_draft(tmp_path, "windows95", draft)
    assert read_builder_theme(tmp_path, "windows95").draft is not None
    discard_draft(tmp_path, "windows95")
    assert read_draft(tmp_path, "windows95") is None


def test_revisions_after_a_step_back_keep_numbers_of_their_own(tmp_path: Path) -> None:
    key = _create(tmp_path)
    for name in ("two", "three"):
        _publish(tmp_path, key, {"based_on": "windows95", "name": name})
    rollback_theme(tmp_path, key, read_registry(tmp_path).generation)
    _publish(tmp_path, key, {"based_on": "windows95", "name": "four"})
    versions = [revision.version for revision in read_builder_theme(tmp_path, key).revisions]
    assert versions == ["4.0.0", "2.0.0", "3.0.0", "1.0.0"]


def test_built_in_themes_open_but_are_not_changed(tmp_path: Path) -> None:
    opened = read_builder_theme(tmp_path, "ascii")
    assert opened.builtin and opened.builder.based_on == "ascii"
    with pytest.raises(PackageError) as refused:
        _publish(tmp_path, "ascii", {"based_on": "ascii"})
    assert refused.value.code == "protected_theme"
    with pytest.raises(PackageError) as missing:
        read_builder_theme(tmp_path, "nothing")
    assert missing.value.status == 404


def test_keys_of_new_themes_do_not_collide(tmp_path: Path) -> None:
    first = _create(tmp_path, name="Ночь")
    second = _create(tmp_path, name="Ночь")
    assert first != second
    assert second == "theme-2"


def test_the_themes_own_tokens_beat_the_bases_schemes() -> None:
    bases = {
        "dark": {
            "key": "dark",
            "tokens": {"bg": "#000000"},
            "variants": {"dark": {"bg": "#111111", "text": "#eeeeee"}, "light": {"bg": "#ffffff"}},
        }
    }
    builder = ThemeBuilder.model_validate(
        {
            "style": {
                "tokens": {"bg": "#123456"},
                "shape": {"radius": 20},
                "variants": {"light": {"tokens": {"bg": "#fafafa"}}},
            }
        }
    )
    data = compiled_theme("mine", builder, bases)
    assert data["tokens"]["bg"] == "#123456" and data["tokens"]["radius"] == "20px"
    # The theme's colour is said in the scheme that leaves it to the theme.
    dark = {"bg": "#123456", "text": "#eeeeee"}
    assert data["variants"] == {"dark": dark, "light": {"bg": "#fafafa"}}


def test_settings_win_over_the_base() -> None:
    builder = ThemeBuilder.model_validate(
        {
            "based_on": "dark",
            "name": "Mine",
            "style": {"variants": {"light": {"tokens": {"bg": "#fff"}}}},
        }
    )
    data = compiled_theme("mine", builder, BASES)
    assert data["variants"]["light"]["bg"] == "#fff"
    assert data["variants"]["dark"] == BASES["dark"]["variants"]["dark"]
    assert data["key"] == "mine" and "css_file" not in data and data["default"] is False
    assert data["use_primary_accent"] is True
    own = ThemeBuilder.model_validate({"style": {"tokens": {"accent": "#ffb020"}}})
    assert compiled_theme("mine", own, BASES)["use_primary_accent"] is False


def _as_installed_zip(root: Path, key: str) -> Path:
    """Turns a theme of the editor into what installing its ZIP gives; its package folder."""

    state = read_registry(root)
    state.entries[key].source = ThemeSource(kind="archive", label="mine.zip")
    write_registry(root, state)
    folder: Path = root / "_packages" / state.entries[key].digest
    return folder


def test_an_installed_zip_with_settings_is_copied_into_the_editor(tmp_path: Path) -> None:
    original = _create(tmp_path, name="Neon", based_on="dark")
    _publish(
        tmp_path, original, {"based_on": "dark", "name": "Neon", "style": {"spacing": {"inner": 3}}}
    )
    folder = _as_installed_zip(tmp_path, original)
    # The package of a ZIP: its own style sheet with a picture of its own.
    (folder / "img").mkdir()
    Image.new("RGB", (4, 4), (10, 20, 30)).save(folder / "img" / "sky.webp", format="WEBP")
    (folder / "style.css").write_text(
        ".app-shell { background-image: url(img/sky.webp); }", encoding="utf-8"
    )
    settings = (folder / "builder.json").read_text(encoding="utf-8")
    (folder / "builder.json").write_text(
        settings.replace("{", '{"custom_css": true,', 1), encoding="utf-8"
    )
    before = read_registry(tmp_path).entries[original].model_dump()

    request = BuilderCreateRequest.model_validate(
        {
            "copy_of": original,
            "name": "Моя версия «Neon»",
            "expected_generation": read_registry(tmp_path).generation,
        }
    )
    copy = str(create_builder_theme(tmp_path, request, BASES, _key_from("my neon")).keys[0])
    opened = read_builder_theme(tmp_path, copy)
    assert opened.builder.name == "Моя версия «Neon»"
    assert opened.builder.style.spacing.inner == 3
    assert "sky.webp" in opened.custom_css
    entry = read_registry(tmp_path).entries[copy]
    assert entry.source.kind == "builder" and entry.source.copied_from == original
    assert (tmp_path / "_packages" / entry.digest / "img" / "sky.webp").is_file()
    # The original stays the ZIP it was.
    assert read_registry(tmp_path).entries[original].model_dump() == before

    # A saved revision of the copy keeps the pictures and where it came from.
    _publish(
        tmp_path, copy, {"based_on": "dark", "name": "Моя версия «Neon»"}, css=opened.custom_css
    )
    saved = read_registry(tmp_path).entries[copy]
    assert saved.digest != entry.digest and saved.source.copied_from == original
    assert (tmp_path / "_packages" / saved.digest / "img" / "sky.webp").is_file()


def _library_saved(root: Path, key: str, **changes: Any) -> None:
    """A save of the library: it writes what every theme shows as the owner's."""
    config = _catalogue(root)
    themes = [
        theme.model_copy(update=changes) if theme.key == key else theme for theme in config.themes
    ]
    write_webapp_theme_dir(
        str(root),
        config.model_copy(update={"themes": themes}),
        delete_missing=True,
        expected_generation=read_registry(root).generation,
    )


def _catalogue(root: Path) -> Any:
    return resolved_webapp_themes_catalog(
        theme_dir=str(root), primary_accent="#ffe45c", env_default_theme=None
    )


def test_a_copy_opens_in_the_scheme_the_owner_chose_for_the_original(tmp_path: Path) -> None:
    original = _create(tmp_path, name="Neon", based_on="dark")
    _library_saved(tmp_path, original, active_variant="light", use_in_admin=False)
    request = BuilderCreateRequest.model_validate(
        {
            "copy_of": original,
            "name": "Neon 2",
            "expected_generation": read_registry(tmp_path).generation,
        }
    )
    copy = str(create_builder_theme(tmp_path, request, BASES, _key_from("neon two")).keys[0])
    theme = _catalogue(tmp_path).theme_by_key(copy)
    assert (theme.active_variant, theme.use_in_admin) == ("light", False)
    assert not theme.default


def test_whose_the_accent_is_follows_the_settings_after_the_library_was_saved(
    tmp_path: Path,
) -> None:
    key = _create(tmp_path, name="Neon", based_on="dark")
    tokens = {"accent": "#4cb8ff", "accent_contrast": "#ffffff"}
    own = {"variants": {scheme: {"tokens": tokens} for scheme in ("dark", "light")}}
    for style, shop in ((own, False), ({}, True), (own, False)):
        # Making a theme active saves the library.
        _library_saved(tmp_path, key)
        _publish(tmp_path, key, {"based_on": "dark", "name": "Neon", "style": style})
        assert _catalogue(tmp_path).theme_by_key(key).use_primary_accent is shop


def test_a_theme_without_settings_is_not_copied(tmp_path: Path) -> None:
    original = _create(tmp_path, name="Plain", based_on="dark")
    folder = _as_installed_zip(tmp_path, original)
    (folder / "builder.json").unlink()
    request = BuilderCreateRequest.model_validate(
        {
            "copy_of": original,
            "name": "x",
            "expected_generation": read_registry(tmp_path).generation,
        }
    )
    with pytest.raises(PackageError) as caught:
        create_builder_theme(tmp_path, request, BASES, _key_from("x"))
    assert caught.value.code == "theme_not_editable"


def test_the_sheet_a_moved_theme_brought_is_served_under_the_parameters(tmp_path: Path) -> None:
    from config.theme_packages.css import CUSTOM_LAYER, LEGACY_LAYER
    from config.theme_packages.registry import css_layer

    key = _create(tmp_path, based_on="dark")
    request = BuilderPublishRequest.model_validate(
        {
            "builder": {"name": "Ночь", "style": {"scheme": "light"}},
            "custom_css": ".card { outline: 1px solid red; }",
            "migrated_css": ".card { border-radius: 3px; }",
            "expected_generation": read_registry(tmp_path).generation,
        }
    )
    publish_builder_theme(tmp_path, key, request, BASES)
    opened = read_builder_theme(tmp_path, key)
    assert opened.builder.migrated_css and opened.builder.custom_css
    assert opened.migrated_css.strip() == ".card { border-radius: 3px; }"
    (theme,) = managed_themes(tmp_path)
    digest = opened.digest
    assert theme.base_css_file == f"revisions/{digest}/migrated.css"
    assert theme.css_file == f"revisions/{digest}/style.css"
    # The scheme the theme opens in.
    assert theme.active_variant == "light"
    # The owner's CSS above everything, the moved theme's under the parameters.
    assert css_layer(tmp_path, digest, "style.css") == CUSTOM_LAYER
    assert css_layer(tmp_path, digest, "migrated.css") == LEGACY_LAYER


def test_a_theme_of_one_scheme_offers_the_cabinet_no_choice_of_mode() -> None:
    from config.theme_packages.builder import apply_builder
    from config.theme_packages.builder_revisions import compiled_theme

    builder = ThemeBuilder.model_validate(
        {"based_on": "dark", "style": {"schemes": ["dark"], "scheme": "light"}}
    )
    theme = compiled_theme("night", builder, BASES)
    # The base's light scheme goes: the cabinet shows the choice only with both.
    assert set(theme["variants"]) == {"dark"} and theme["active_variant"] == "dark"
    both = compiled_theme("night", ThemeBuilder.model_validate({"based_on": "dark"}), BASES)
    assert {"light", "dark"} <= set(both["variants"])
    # A package's own theme.json with both schemes and settings of one.
    package = apply_builder(
        {"key": "x", "variants": {"light": {"bg": "#fff"}, "dark": {"bg": "#000"}}},
        ThemeBuilder.model_validate({"style": {"schemes": ["light"]}}),
    )
    assert package["variants"] == {"light": {"bg": "#fff"}} and package["active_variant"] == "light"
    with pytest.raises(ValueError, match="twice"):
        ThemeBuilder.model_validate({"style": {"schemes": ["dark", "dark"]}})


def test_unsaved_changes_go_with_their_theme(tmp_path: Path) -> None:
    key = _create(tmp_path, "Ночь")
    draft = BuilderDraft(builder=ThemeBuilder(name="Черновик"), custom_css="a { color: red }")
    save_draft(tmp_path, key, draft)
    remove_theme(tmp_path, key, read_registry(tmp_path).generation, "dark")
    assert not list((tmp_path / "_drafts").glob("*.json"))
    # An autosave that came late leaves nothing behind either.
    with pytest.raises(PackageError) as caught:
        save_draft(tmp_path, key, draft)
    assert caught.value.code == "theme_not_found"
    assert _create(tmp_path, "Ночь") == key
    assert read_builder_theme(tmp_path, key).draft is None


def test_a_draft_with_large_sheets_opens_again(tmp_path: Path) -> None:
    key = _create(tmp_path)
    sheet = "/* " + "я" * 500_000 + " */"
    save_draft(
        tmp_path, key, BuilderDraft(builder=ThemeBuilder(), custom_css=sheet, migrated_css=sheet)
    )
    kept = read_draft(tmp_path, key)
    assert kept is not None and kept.custom_css == kept.migrated_css == sheet


def test_saving_again_and_again_does_not_fill_the_disk(tmp_path: Path) -> None:
    key = _create(tmp_path)
    packages = tmp_path / "_packages"
    for number in range(9):
        _publish(tmp_path, key, {"based_on": "windows95", "name": f"N{number}"})
    # One folder for a save, not two, and no traces of the comparison.
    assert len(list(packages.iterdir())) == 10
    old = time.time() - 8 * 86400
    for folder in packages.iterdir():
        os.utime(folder, (old, old))
    _publish(tmp_path, key, {"based_on": "windows95", "name": "last"})
    entry = read_registry(tmp_path).entries[key]
    named = {entry.digest, *(version.digest for version in entry.history)}
    assert {folder.name for folder in packages.iterdir()} == named
