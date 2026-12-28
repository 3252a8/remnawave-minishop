"""The author's way: a package written by hand, installed, copied, saved and exported."""

import io
import json
import shutil
import zipfile
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from config.theme_packages.__main__ import opened
from config.theme_packages.archive import deterministic_zip, inspect_theme
from config.theme_packages.builder import read_builder
from config.theme_packages.builder_revisions import (
    BuilderCreateRequest,
    BuilderPublishRequest,
    create_builder_theme,
    publish_builder_theme,
    read_builder_theme,
)
from config.theme_packages.compat import check_folder
from config.theme_packages.effects import effects_allowed
from config.theme_packages.effects_runtime import change_effects
from config.theme_packages.models import (
    EffectsRequest,
    ExportRequest,
    InstallRequest,
    ThemeSource,
)
from config.theme_packages.operations import (
    create_import,
    export_themes,
    inspect_import,
    install_import,
)
from config.theme_packages.registry import managed_themes, read_registry, write_registry
from config.webapp_themes_models import resolve_webapp_theme_tokens
from config.webapp_themes_store import (
    DEFAULT_THEMES_SOURCE_DIR,
    _write_webapp_theme_file,
    default_webapp_theme_descriptors,
    load_webapp_theme_dir,
    load_webapp_theme_file,
)

ROOT = Path(__file__).resolve().parents[2]
STARTER = ROOT / "examples" / "themes" / "starter"
BASES = default_webapp_theme_descriptors()

CSS = """/* mine */
@font-face { font-family: "Mine"; src: url("../fonts/mine.woff2"); }
html.theme-key-night [data-part="home.subscription"] { background: url(../img/moon.svg); }
html.theme-key-nightly .app-shell { color: red; }
"""


def package(**changes: bytes | None) -> dict[str, bytes]:
    """An author's package of the second contract with every kind of file in it."""
    files: dict[str, bytes | None] = {
        "theme.json": json.dumps(
            {"key": "night", "names": {"ru": "Ночь", "en": "Night"}, "css_file": "css/theme.css"}
        ).encode(),
        "builder.json": json.dumps(
            {
                "based_on": "windows95",
                "name": "Ночь",
                "custom_css": True,
                "style": {"variants": {"dark": {"tokens": {"accent": "#112233"}}}},
                "screens": {"cabinet": {"nav": {"phone": {"format": "seg"}}}},
            }
        ).encode(),
        "theme-package.json": json.dumps(
            {
                "schema_version": 2,
                "version": "2.3.0",
                "description": {"ru": "Тёмная", "en": "Dark"},
                "author": {"name": "Author"},
                "license": "OFL-1.1",
                "homepage": "https://example.com/night",
                "compatibility": {"theme_api": 2},
                "effects": {
                    "api_version": 1,
                    "runtime": "trusted-dom",
                    "entry": "effects/main.js",
                    "styles": ["effects/main.css"],
                    "targets": ["shell.background"],
                },
            }
        ).encode(),
        "css/theme.css": CSS.encode(),
        "effects/main.js": b"export const mount = () => () => {};",
        "effects/main.css": b".theme-effect-surface { opacity: 1; }",
        "fonts/mine.woff2": b"wOF2",
        "fonts/LICENSE.md": b"OFL",
        "img/moon.svg": b'<svg xmlns="http://www.w3.org/2000/svg"/>',
        "checkout/night.json": b"{}",
        "README.md": b"# Night",
        "LICENSE": b"MIT",
        **changes,
    }
    return {f"night/{name}": body for name, body in files.items() if body is not None}


def install(root: Path, body: bytes, key: str = "night") -> str:
    record = inspect_import(root, create_import(root, 7, ThemeSource(label="a.zip")), body)
    [candidate] = record.candidates
    assert not candidate.error, (candidate.error, candidate.detail)
    install_import(
        root,
        record.id,
        7,
        InstallRequest.model_validate(
            {
                "choices": [{"key": key, "action": "install"}],
                "expected_generation": read_registry(root).generation,
                "idempotency_key": f"install-of-{key:0<20}",
            }
        ),
    )
    return str(candidate.digest)


def copy(root: Path, original: str = "night", key: str = "mine") -> Path:
    """The folder of a copy «Customize» makes."""

    def make_key(_used: Callable[[str], bool]) -> str:
        return key

    create_builder_theme(
        root,
        BuilderCreateRequest.model_validate(
            {
                "copy_of": original,
                "name": "Моя",
                "expected_generation": read_registry(root).generation,
            }
        ),
        BASES,
        make_key,
    )
    return folder_of(root, key)


def folder_of(root: Path, key: str) -> Path:
    return Path(root / "_packages" / str(read_registry(root).entries[key].digest))


def files_of(folder: Path) -> set[str]:
    return {path.relative_to(folder).as_posix() for path in folder.rglob("*") if path.is_file()}


def export(root: Path, key: str) -> dict[str, bytes]:
    body = export_themes(root, ExportRequest(keys=[key], include_overrides=True))
    with zipfile.ZipFile(io.BytesIO(body)) as archive:
        return {
            name.removeprefix(f"{key}/"): archive.read(name)
            for name in archive.namelist()
            if name.startswith(f"{key}/")
        }


def test_the_css_of_a_copy_follows_its_key_and_folder(tmp_path: Path) -> None:
    install(tmp_path, deterministic_zip(package()))
    copy(tmp_path)
    css = read_builder_theme(tmp_path, "mine").custom_css
    # The sheet had a name and a folder of its own: it is not lost, its files are found.
    assert "html.theme-key-mine [data-part=" in css
    assert "theme-key-night " not in css
    assert "theme-key-nightly" in css  # Another key that starts the same.
    assert 'url("fonts/mine.woff2")' in css and 'url("img/moon.svg")' in css
    assert "/* mine */" in css


def test_a_copy_keeps_the_files_and_the_author(tmp_path: Path) -> None:
    install(tmp_path, deterministic_zip(package()))
    original = read_registry(tmp_path).entries["night"]
    copied = files_of(copy(tmp_path))
    assert copied == {
        *("theme.json", "builder.json", "theme-package.json", "style.css"),
        *("effects/main.js", "effects/main.css", "checkout/night.json", "README.md", "LICENSE"),
        *("fonts/mine.woff2", "fonts/LICENSE.md", "img/moon.svg"),
    }
    entry = read_registry(tmp_path).entries["mine"]
    assert entry.metadata == original.metadata
    assert entry.metadata.version == "2.3.0"

    # So does a saved revision; its version and description are its own.
    builder = read_builder_theme(tmp_path, "mine").builder.model_dump(mode="json")
    save(tmp_path, {**builder, "description": "Моя ночь"})
    saved = read_registry(tmp_path).entries["mine"].metadata
    assert (saved.version, saved.license) == ("3.0.0", "OFL-1.1")
    assert saved.author == original.metadata.author and saved.effects == original.metadata.effects
    assert saved.description == {"ru": "Моя ночь", "en": "Моя ночь"}
    assert files_of(folder_of(tmp_path, "mine")) == copied
    save(tmp_path, builder)
    assert read_registry(tmp_path).entries["mine"].metadata.description == {}


def test_the_editors_description_keeps_the_translations_until_it_is_changed(tmp_path: Path) -> None:
    install(tmp_path, deterministic_zip(package()))
    copy(tmp_path)
    opened = read_builder_theme(tmp_path, "mine")
    builder = opened.builder.model_dump(mode="json")
    assert not builder["description"]
    assert opened.package_description == {"ru": "Тёмная", "en": "Dark"}

    def described(text: str) -> dict[str, str]:
        save(tmp_path, {**builder, "description": text})
        said: dict[str, str] = read_registry(tmp_path).entries["mine"].metadata.description
        return said

    # The field is filled with the package's text in the owner's language.
    assert described("Тёмная") == {"ru": "Тёмная", "en": "Dark"}
    assert described("Dark") == {"ru": "Тёмная", "en": "Dark"}
    # Emptied, it is empty in a copy too, whose settings never had one of their own.
    assert described("") == {}


def save(root: Path, builder: dict[str, Any], key: str = "mine") -> None:
    publish_builder_theme(
        root,
        key,
        BuilderPublishRequest.model_validate(
            {
                "builder": builder,
                "custom_css": read_builder_theme(root, key).custom_css,
                "expected_generation": read_registry(root).generation,
            }
        ),
        BASES,
    )


def test_the_script_of_a_copy_waits_for_a_consent_of_its_own(tmp_path: Path) -> None:
    install(tmp_path, deterministic_zip(package()))

    def allow(key: str) -> None:
        state = read_registry(tmp_path)
        change_effects(
            tmp_path,
            key,
            7,
            EffectsRequest(
                enabled=True,
                expected_generation=state.generation,
                effects_digest=state.entries[key].effects_digest,
                effects_policy=1,
            ),
        )

    def allowed(key: str) -> bool:
        state = read_registry(tmp_path)
        return bool(effects_allowed(state, key, state.entries[key]))

    allow("night")
    copy(tmp_path)
    assert allowed("night") and not allowed("mine")
    allow("mine")
    assert allowed("mine")
    # Saving other settings runs the same code: the consent stays.
    builder = read_builder_theme(tmp_path, "mine").builder.model_dump(mode="json")
    save(tmp_path, {**builder, "description": "x"})
    assert allowed("mine")


def test_the_zip_carries_a_short_theme_json_that_gives_the_same_theme(tmp_path: Path) -> None:
    install(tmp_path, deterministic_zip(package()))
    copy(tmp_path)
    files = export(tmp_path, "mine")
    assert json.loads(files["theme.json"]) == {
        "key": "mine",
        "names": {"ru": "Моя", "en": "Моя"},
        "css_file": "style.css",
    }
    fresh = tmp_path / "fresh"
    fresh.mkdir()
    install(fresh, deterministic_zip({f"mine/{k}": v for k, v in files.items()}), "mine")
    before = read_registry(tmp_path).entries["mine"].original
    after = read_registry(fresh).entries["mine"].original
    assert after == before
    assert after.looks is not None and after.looks.surface == "win95"


def test_an_edit_of_builder_json_shows(tmp_path: Path) -> None:
    install(tmp_path, deterministic_zip(package()))
    copy(tmp_path)
    files = export(tmp_path, "mine")
    builder = json.loads(files["builder.json"])
    # A value that was there, and one only the built-in theme had.
    builder["style"]["variants"]["dark"]["tokens"] = {"accent": "#ff00aa", "bg": "#010203"}
    builder["screens"]["cabinet"]["nav"]["phone"]["format"] = "fab"
    folder = tmp_path / "edited" / "mine"
    for name, body in {**files, "builder.json": json.dumps(builder).encode()}.items():
        (folder / name).parent.mkdir(parents=True, exist_ok=True)
        (folder / name).write_bytes(body)
    candidate = inspect_theme(folder, ".")
    assert candidate.error == "" and candidate.warnings == []
    theme = candidate.theme
    assert theme is not None and theme.looks is not None
    dark = theme.variants["dark"]
    assert (dark.accent, dark.bg, theme.looks.nav) == ("#ff00aa", "#010203", "fab")
    # The same folder put on the server by hand.
    [loaded] = load_webapp_theme_dir(tmp_path / "edited")
    assert loaded.variants["dark"].bg == "#010203" and loaded.looks == theme.looks


def test_the_owners_edits_stay_in_the_exported_theme_json(tmp_path: Path) -> None:
    install(tmp_path, deterministic_zip(package()))
    state = read_registry(tmp_path)
    state.entries["night"].overrides["tokens"] = {"danger": "#ff0000"}
    write_registry(tmp_path, state)
    data = json.loads(export(tmp_path, "night")["theme.json"])
    assert data["tokens"] == {"danger": "#ff0000"}
    assert data["css_file"] == "css/theme.css"


def test_a_theme_json_that_hides_settings_is_named(tmp_path: Path) -> None:
    body = json.dumps(
        {
            "key": "night",
            "css_file": "css/theme.css",
            "variants": {"dark": {"accent": "#38bdf8"}, "light": {}},
            "looks": {"nav": "bar"},
        }
    ).encode()
    write(tmp_path, package(**{"theme.json": body}))
    candidate = inspect_theme(tmp_path / "night", ".")
    assert candidate.error == ""
    assert candidate.warnings == ["settings_overridden"]
    assert candidate.detail == "looks.nav, dark.accent"


def write(root: Path, files: dict[str, bytes]) -> None:
    for name, body in files.items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_bytes(body)


def test_custom_css_without_a_file_is_an_error(tmp_path: Path) -> None:
    unnamed = json.dumps({"key": "night"}).encode()
    write(tmp_path, package(**{"theme.json": unnamed}))
    candidate = inspect_theme(tmp_path / "night", ".")
    assert candidate.error == "custom_css_without_file"
    # style.css is the name the editor writes: it needs no css_file.
    write(tmp_path, {"night/style.css": b".app-shell { color: red; }"})
    candidate = inspect_theme(tmp_path / "night", ".")
    assert candidate.error == "" and candidate.theme is not None
    assert candidate.theme.css_file == "style.css"


def test_the_starter_is_a_theme_of_the_second_contract(tmp_path: Path) -> None:
    candidate = inspect_theme(STARTER, ".")
    assert (candidate.error, candidate.detail, candidate.warnings) == ("", "", [])
    assert candidate.theme is not None and candidate.theme.layout is not None
    report = check_folder(STARTER)
    assert report.summary.level == "contract2" and report.summary.counts.contract >= 4
    assert not report.summary.counts.missing and not report.summary.counts.unprotected
    files = {
        f"starter/{path.relative_to(STARTER).as_posix()}": path.read_bytes()
        for path in STARTER.rglob("*")
        if path.is_file()
    }
    install(tmp_path, deterministic_zip(files), "starter")
    copy(tmp_path, "starter")
    themes = {theme.key: theme for theme in managed_themes(tmp_path)}
    assert themes["mine"].variants == themes["starter"].variants
    assert themes["mine"].layout == themes["starter"].layout
    assert "fonts/LICENSE.md" in files_of(folder_of(tmp_path, "mine"))


def test_a_repository_folder_is_checked_without_the_files_of_git(tmp_path: Path) -> None:
    """The theme at the root of a repository: the command sees what a shop would unpack."""
    folder = tmp_path / "repository"
    for path, content in package().items():
        name = path.removeprefix("night/")
        (folder / name).parent.mkdir(parents=True, exist_ok=True)
        (folder / name).write_bytes(content)
    (folder / ".gitattributes").write_text("* text=auto", encoding="utf-8")
    (folder / ".github" / "workflows").mkdir(parents=True)
    (folder / ".github" / "workflows" / "check.yml").write_text("on: push", encoding="utf-8")
    assert inspect_theme(folder, ".").error == "unsupported_theme_file"
    (tmp_path / "work").mkdir()
    checked = inspect_theme(opened(folder, tmp_path / "work"), ".")
    assert not checked.error, checked.detail
    files = {f"night/{path.relative_to(folder).as_posix()}": path for path in folder.rglob("*")}
    archive = deterministic_zip({name: p.read_bytes() for name, p in files.items() if p.is_file()})
    record = inspect_import(tmp_path, create_import(tmp_path, 7, ThemeSource()), archive)
    assert [candidate.error for candidate in record.candidates] == [""]


@pytest.mark.parametrize("key", ["dark", "windows95", "ascii"])
def test_a_copy_of_a_built_in_theme_opens_in_the_editor(tmp_path: Path, key: str) -> None:
    """«How to make a theme» offers them as a start: each is a package of the editor's."""
    shutil.copytree(DEFAULT_THEMES_SOURCE_DIR / key, tmp_path / key)
    body = export_themes(tmp_path, ExportRequest(keys=[key], new_key="mine"))
    (tmp_path / "out").mkdir()
    folder = opened(_file(tmp_path / "mine.zip", body), tmp_path / "out") / "mine"
    candidate = inspect_theme(folder, ".")
    assert not candidate.error and not candidate.warnings, candidate
    settings = read_builder(folder)
    # Windows 95 and ASCII are settings themselves; «По умолчанию» is the base of a new theme.
    assert settings is not None and settings.based_on == ("dark" if key == "dark" else None)
    assert candidate.metadata.compatibility.theme_api == 2
    # It looks as the built-in theme does.
    source = load_webapp_theme_file(DEFAULT_THEMES_SOURCE_DIR / key / "theme.json")
    assert source is not None and candidate.theme is not None
    for scheme in ("dark", "light"):
        mine = resolve_webapp_theme_tokens(candidate.theme, scheme)
        assert mine == resolve_webapp_theme_tokens(source, scheme), scheme
    install(tmp_path, body, "mine")
    assert copy(tmp_path, "mine", "own").is_dir()


def test_the_shops_colours_of_the_default_theme_become_settings_of_its_copy(
    tmp_path: Path,
) -> None:
    folder = tmp_path / "dark"
    shutil.copytree(DEFAULT_THEMES_SOURCE_DIR / "dark", folder)
    descriptor = json.loads((folder / "theme.json").read_text(encoding="utf-8"))
    descriptor["variants"]["light"]["bg"] = "#fafafa"
    (folder / "theme.json").write_text(json.dumps(descriptor), encoding="utf-8")
    body = export_themes(tmp_path, ExportRequest(keys=["dark"], new_key="mine"))
    with zipfile.ZipFile(io.BytesIO(body)) as archive:
        settings = json.loads(archive.read("mine/builder.json"))
        short = json.loads(archive.read("mine/theme.json"))
    assert settings["style"] == {"variants": {"light": {"tokens": {"bg": "#fafafa"}}}}
    assert not short.get("variants") and not short.get("tokens")


def _file(path: Path, body: bytes) -> Path:
    path.write_bytes(body)
    return path


@pytest.mark.parametrize(
    "written",
    [
        # The colour of the dark scheme for both: the light one of the base is put out.
        {"tokens": {"bg": BASES["dark"]["tokens"]["bg"]}},
        # The light scheme says the base's own value beside a colour of the whole theme.
        {
            "tokens": {"bg": "#101010"},
            "variants": {"dark": {}, "light": {"bg": BASES["dark"]["variants"]["light"]["bg"]}},
        },
    ],
)
def test_a_theme_json_written_back_draws_the_same(tmp_path: Path, written: dict[str, Any]) -> None:
    folder = tmp_path / "mine"
    folder.mkdir()
    (folder / "builder.json").write_text(json.dumps({"based_on": "dark", "name": "Mine"}))
    (folder / "theme.json").write_text(json.dumps({"key": "mine", **written}))
    before = load_webapp_theme_file(folder / "theme.json")
    assert before is not None
    # Any change of the catalogue writes the descriptors of the server's folders again.
    _write_webapp_theme_file(folder / "theme.json", before)
    after = load_webapp_theme_file(folder / "theme.json")
    assert after is not None
    for scheme in ("dark", "light"):
        drawn = [resolve_webapp_theme_tokens(theme, scheme) for theme in (before, after)]
        assert drawn[0] == drawn[1]
