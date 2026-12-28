"""A theme of the older format moved into the editor (config/theme_packages/migrate.py)."""

from __future__ import annotations

import io
import json
import re
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from PIL import Image

from bot.services.builder_common.keys import unique_key
from config.theme_packages.archive import deterministic_zip, inspect_theme
from config.theme_packages.builder import BUILDER_NAME_LIMIT, ThemeBuilder
from config.theme_packages.builder_entry import compiled_theme
from config.theme_packages.builder_revisions import (
    BuilderCreateRequest,
    create_builder_theme,
    read_builder_theme,
)
from config.theme_packages.migrate import (
    migrate_theme,
    package_file,
    plan_folder,
    plan_migration,
)
from config.theme_packages.migrate_css import migrate_css, split_selectors
from config.theme_packages.migrate_scope import color_key, is_page, scope_of
from config.theme_packages.models import InstallRequest, PackageError, ThemeSource
from config.theme_packages.operations import create_import, inspect_import, install_import
from config.theme_packages.registry import library, managed_themes, read_registry, write_registry
from config.webapp_themes_config import public_theme_payload, resolved_webapp_themes_catalog
from config.webapp_themes_models import WebappTheme, resolve_webapp_theme_tokens
from config.webapp_themes_store import default_webapp_theme_descriptors, load_webapp_theme_file

BASES = default_webapp_theme_descriptors()

SHEET = """
@font-face { font-family: "Paper Sans"; src: url(fonts/paper.woff2) format("woff2"); }
.theme-key-paper { --accent: #6440d0; --bg: #efe6d2; font-family: Manrope, sans-serif; }
.theme-key-paper.theme-dark { --bg: #101010; }
.theme-key-paper .card { border-radius: 18px; color: #6440d0; }
.theme-key-paper :is(.status-card, .card) { border-radius: 18px; box-shadow: 0 2px 0 #2b2118; }
.theme-key-paper .btn { border-radius: 999px; min-height: 48px; text-transform: uppercase; }
.theme-key-paper .phone-screen { background: url(img/sky.webp) center / cover; }
.theme-key-paper .home-hero svg { background: url(img/sky.webp) center / contain; }
.theme-key-paper .bottom-nav { background: rgba(100, 64, 208, 0.2); }
.theme-key-paper.lb-js .lb-strip { display: grid; }
.theme-key-paper :is(h1, .old-title) { letter-spacing: 1px; }
html:not(.lb-js) .theme-key-paper .lb-plain { opacity: 0.9; }
.theme-key-paper .device-old { opacity: 0.8; }
.theme-key-paper .settings-row { background: linear-gradient(#fff, #eee); }
"""


def _picture() -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (4, 4), (10, 20, 30)).save(buffer, format="WEBP")
    return buffer.getvalue()


def _package(
    effects: bool = False, shop_accent: bool = False, both: bool = False
) -> dict[str, bytes]:
    theme = {
        "key": "paper",
        "names": {"ru": "Бумага", "en": "Paper"},
        "enabled": True,
        "css_file": "style.css",
        "active_variant": "light",
        "use_primary_accent": shop_accent,
        "tokens": {
            "color_scheme": "light",
            "accent": "#6440d0",
            "bg": "#efe6d2",
            "text": "#2b2118",
            "radius": "14px",
            "home_balance_visibility": "hidden",
            "referral_bonus_list": "plain",
        },
        "variants": {
            "dark": {"bg": "#101010", "text": "#f0f0f0"},
            **({"light": {"bg": "#efe6d2"}} if both else {}),
        },
    }
    metadata: dict[str, object] = {
        "schema_version": 2 if effects else 1,
        "version": "1.0.0",
        "compatibility": {"theme_api": 1},
    }
    files = {
        "paper/theme.json": json.dumps(theme).encode(),
        "paper/style.css": SHEET.encode(),
        "paper/img/sky.webp": _picture(),
        "paper/fonts/paper.woff2": b"wOF2" + b"\0" * 64,
    }
    if effects:
        metadata["effects"] = {
            "api_version": 1,
            "runtime": "trusted-dom",
            "entry": "effects/main.js",
            "styles": [],
            "assets": [],
            "targets": ["shell.background"],
            "description": {"ru": "Снег поверх разделов", "en": "Snow over the sections"},
        }
        files["paper/effects/main.js"] = (
            b"export default function mount(root) {\n"
            b"  root.classList.add('lb-js');\n"
            b"  if (root.classList.contains('device-old')) return;\n"
            b"  const strip = document.createElement('i');\n"
            b"  strip.className = 'lb-strip';\n"
            b"  root.append(strip);\n"
            b"}\n"
        )
    files["paper/theme-package.json"] = json.dumps(metadata).encode()
    return files


def _install(root: Path, effects: bool = False) -> None:
    record = inspect_import(
        root,
        create_import(root, 7, ThemeSource(label="paper.zip")),
        deterministic_zip(_package(effects)),
    )
    assert record.state == "ready", record
    body = InstallRequest.model_validate(
        {
            "choices": [{"key": "paper", "action": "install"}],
            "expected_generation": read_registry(root).generation,
            "idempotency_key": "test-migrate-0001",
        }
    )
    install_import(root, record.id, 7, body)


def _key_from(name: str) -> Callable[[Callable[[str], bool]], str | None]:
    return lambda used: unique_key(
        [name], used, reserved={"dark", "light", "ascii", "windows95"}, limit=64, fallback="theme"
    )


def test_a_selector_of_the_older_format_is_read_into_its_scope() -> None:
    assert scope_of(".theme-key-paper .card", "paper").rest == ".card"
    assert scope_of(".theme-key-paper.theme-dark", "paper").scheme == "dark"
    portal = scope_of("body:has(.theme-key-paper.theme-light) > .dialog", "paper")
    assert portal.portal and portal.scheme == "light" and portal.rest == "> .dialog"
    scripted = scope_of(".theme-key-paper.lb-js .x", "paper")
    assert scripted.condition
    assert not scope_of(".theme-key-other .card", "paper").scoped
    assert split_selectors(".a :is(.b, .c), .d") == [".a :is(.b, .c)", ".d"]
    assert color_key("#fff") == color_key("rgb(255 255 255)") == (255, 255, 255, 1.0)
    assert color_key("rgba(100, 64, 208, .2)") == (100, 64, 208, 0.2)


def test_the_move_puts_what_lies_on_settings_and_keeps_the_rest(tmp_path: Path) -> None:
    _install(tmp_path)
    plan = plan_migration(tmp_path, "paper")
    style = plan.builder.style
    # The tokens of the scheme it opens in; the other scheme's own ones apart.
    assert style.scheme == "light"
    # Its theme.json names the dark scheme only as a variant: the cabinet offered no
    # choice of mode, and the new theme has one scheme too (its dark colours kept).
    assert style.schemes == ["light"]
    assert style.tokens["accent"] == "#6440d0" and style.tokens["bg"] == "#efe6d2"
    assert style.variants["dark"].tokens == {"bg": "#101010", "text": "#f0f0f0"}
    # The parts of the subscription and the list of bonuses are the screens' settings.
    cabinet = plan.builder.screens.cabinet
    assert cabinet.home.subscription.show == {"balance": "hidden"}
    assert cabinet.bonuses.bonus_list == "collapsed"
    assert "home_balance_visibility" not in style.tokens
    # The core's parts: the font. The corners and the buttons stay in the sheet: their
    # parameters would set every part of a role over the sheet's own.
    assert style.type.ui == "manrope"
    assert style.shape.radius is None
    # The buttons' parameters act wider than `.btn` of the sheet: they stay in it.
    assert style.buttons is None or style.buttons.height is None
    assert "min-height: 48px" in plan.migrated_css
    css = plan.migrated_css
    # What stays keeps its look and follows the settings.
    assert "border-radius: 18px" in css
    # A colour both schemes give the same token follows it; the text differs by scheme.
    assert "color: var(--accent)" in css
    assert "0 2px 0 #2b2118" in css
    assert "color-mix(in srgb, var(--accent) 20%, transparent)" in css
    assert "--accent" not in css.split("@font-face")[0] or "--accent:" not in css
    report = plan.report
    codes = {item.code for item in report.left}
    assert {"background_image", "own_font", "gradient"} <= codes
    picture = next(item for item in report.left if item.code == "background_image")
    assert picture.files == ["img/sky.webp"] and picture.section == "general"
    small = next(item for item in report.left if item.code == "element_picture")
    assert small.files == [] and small.section == "home" and small.count == 1
    font = next(item for item in report.left if item.code == "own_font")
    assert font.name == "Paper Sans" and font.files == ["fonts/paper.woff2"]
    assert report.declarations == report.taken + report.remaining
    assert report.replaced >= 2


# How Luna and Avio name their pictures: the wall of the page, straight and by a variable, and
# the icons of single elements, which no button may put behind the screens.
LUNA = """
.theme-key-t { --wall-tall: url("img/day-tall.webp"); --wall: var(--wall-wide); }
.theme-key-t { --wall-wide: url("img/day-wide.webp"); --logo: url("icons/logo.webp"); }
.theme-key-t.theme-variant-dark { --wall-tall: url("img/night-tall.webp"); }
.theme-key-t.app-shell::before { background: var(--wall-tall) 50% 100% / cover no-repeat, #123; }
@media (min-width: 900px) {
  .theme-key-t.app-shell::before { background: var(--wall) 50% / cover; } }
.theme-key-t .card, .theme-key-t .status-card { --ico: url("icons/document.webp"); }
.theme-key-t .card::before { background: var(--ico) center / 18px no-repeat; }
.theme-key-t .sub-status > svg:first-child { background: url("icons/check.webp") 0 0 / contain; }
.theme-key-t .status-card-inactive .sub-status > svg { background-image: url("icons/error.webp"); }
"""
AVIO = """
.theme-key-t.app-shell:has(.bottom-nav),
.theme-key-t.app-shell:has(.auth-screen) { background-image: url("images/sky.webp"); }
.theme-key-t .install-apps .install-svg:has(path[d^="M22.3 3H12"]) {
  background: url("a/happ.webp"); }
.theme-key-t .install-apps .install-svg:has(path[d="M12 16h26M12 25h17"]) {
  background: url("a/flowvy.webp") center / contain no-repeat; }
.theme-key-t .bottom-nav svg { mask: url(data:image/svg+xml;base64,AA) center; fill: url(#g); }
"""


@pytest.mark.parametrize(
    ("sheet", "pages", "elements"),
    [
        (LUNA, ["img/day-tall.webp", "img/day-wide.webp", "img/night-tall.webp"], 4),
        (AVIO, ["images/sky.webp"], 3),
    ],
)
def test_only_what_lies_behind_the_page_is_offered_as_a_background(
    sheet: str, pages: list[str], elements: int
) -> None:
    left = migrate_css(sheet, "t", {}, {}).left
    assert [item.files for item in left if item.code == "background_image"] == [pages]
    small = [item for item in left if item.code == "element_picture"]
    assert sum(item.count for item in small) == elements
    assert not any(item.files for item in small)


@pytest.mark.parametrize(
    ("selector", "page"),
    [
        (".theme-key-t", True),
        ("html.theme-key-t body", True),
        ("body:has(.theme-key-t)", True),
        (".theme-key-t.app-shell:has(.bottom-nav)::before", True),
        (".theme-key-t :is(.phone-screen, .auth-screen)", True),
        (".theme-key-t .phone-screen > main.content", True),
        ('.theme-key-t [data-part="shell.screen"]', True),
        (".theme-key-t .content .card", False),
        (".theme-key-t :is(.phone-screen, .card)", False),
        ("body:has(.theme-key-t) > .dialog", False),
        (".other .phone-screen", False),
    ],
)
def test_the_page_is_told_from_its_parts(selector: str, page: bool) -> None:
    assert is_page(scope_of(selector, "t")) is page


def test_the_rules_of_a_script_not_moved_go_with_it(tmp_path: Path) -> None:
    folder = tmp_path / "paper"
    for name, data in _package(effects=True).items():
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    candidate = inspect_theme(folder, ".")
    assert candidate.theme is not None, candidate
    plan = plan_folder(folder, candidate.theme, candidate.metadata)
    assert ".lb-strip" not in plan.migrated_css
    # A class the core no longer has is not the script's: its rule stays.
    assert ".old-title" in plan.migrated_css
    # What holds without the script, and a part it only looks for, stay too.
    assert ".lb-plain" in plan.migrated_css and ".device-old" in plan.migrated_css
    script = plan.report.left[0]
    assert script.code == "script" and script.similar_effect
    assert "Снег" in script.description
    assert any(item.code == "script_only" for item in plan.report.left)


def test_with_the_shops_accent_the_themes_own_accent_stays(tmp_path: Path) -> None:
    folder = tmp_path / "paper"
    for name, data in _package(shop_accent=True).items():
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    candidate = inspect_theme(folder, ".")
    assert candidate.theme is not None, candidate
    plan = plan_folder(folder, candidate.theme, candidate.metadata)
    # The shop's colour fills the accent only where a theme gives none: this one gives it.
    assert plan.builder.style.tokens["accent"] == "#6440d0"
    assert "color: var(--accent)" in plan.migrated_css


def test_a_theme_of_both_schemes_keeps_both(tmp_path: Path) -> None:
    folder = tmp_path / "paper"
    for name, data in _package(both=True).items():
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    candidate = inspect_theme(folder, ".")
    assert candidate.theme is not None, candidate
    plan = plan_folder(folder, candidate.theme, candidate.metadata)
    assert plan.builder.style.schemes is None and plan.builder.style.scheme == "light"


def test_a_moved_theme_opened_in_its_other_scheme_keeps_the_colours_of_both(
    tmp_path: Path,
) -> None:
    """«Open in …» of the library's menu: what both schemes name is the whole theme's."""
    compiled = compiled_theme(
        "mine",
        ThemeBuilder.model_validate(
            {
                "based_on": "dark",
                "style": {
                    "scheme": "light",
                    "tokens": {"bg": "#efe6d2"},
                    "variants": {"dark": {"tokens": {"bg": "#121019"}}},
                },
            }
        ),
        BASES,
    )
    theme = WebappTheme.model_validate({**compiled, "active_variant": "dark"})
    payload: Any = public_theme_payload(theme, "#00fe7a")
    assert {**payload["tokens"], **payload["variants"]["light"]}["bg"] == "#efe6d2"
    assert {**payload["tokens"], **payload["variants"]["dark"]}["bg"] == "#121019"


def test_moving_makes_a_new_theme_and_leaves_the_original(tmp_path: Path) -> None:
    _install(tmp_path)
    before = read_registry(tmp_path).entries["paper"].model_dump()
    generation = read_registry(tmp_path).generation
    first = migrate_theme(
        tmp_path, "paper", "Бумага (конструктор)", generation, BASES, _key_from("paper builder")
    )
    key = first.keys[0]
    state = read_registry(tmp_path)
    entry = state.entries[key]
    assert entry.source.kind == "builder" and entry.source.migrated_from == "paper"
    assert entry.source.migration is not None and entry.source.migration.left
    assert entry.overrides == {"default": False, "enabled": True, "use_in_admin": True}
    folder = tmp_path / "_packages" / entry.digest
    assert (folder / "img" / "sky.webp").is_file() and (folder / "fonts" / "paper.woff2").is_file()
    opened = read_builder_theme(tmp_path, key)
    assert opened.builder.name == "Бумага (конструктор)" and opened.builder.migrated_css
    # The sheet is the new theme's: its key, under the parameters.
    assert f".theme-key-{key}" in opened.migrated_css
    assert not re.search(r"\.theme-key-paper(?![\w-])", opened.migrated_css)
    theme = next(item for item in managed_themes(tmp_path) if item.key == key)
    assert theme.base_css_file == f"revisions/{entry.digest}/migrated.css"
    assert theme.active_variant == "light"
    # The original is the same, and a second move makes a second theme.
    assert read_registry(tmp_path).entries["paper"].model_dump() == before
    second = migrate_theme(
        tmp_path,
        "paper",
        "Бумага (конструктор 2)",
        read_registry(tmp_path).generation,
        BASES,
        _key_from("paper builder"),
    )
    assert second.keys[0] != key and key in read_registry(tmp_path).entries


def test_the_owners_changes_move_with_the_theme(tmp_path: Path) -> None:
    _install(tmp_path)
    state = read_registry(tmp_path)
    state.entries["paper"].overrides = {
        "default": True,
        "enabled": True,
        "use_in_admin": False,
        "looks": {"home_view": "compact"},
        "tokens": {"bg": "#fafafa", "referral_bonus_fold": "open"},
    }
    write_registry(tmp_path, state)
    generation = read_registry(tmp_path).generation
    key = migrate_theme(
        tmp_path, "paper", "Бумага", generation, BASES, _key_from("paper builder")
    ).keys[0]
    theme = next(item for item in managed_themes(tmp_path) if item.key == key)
    assert not theme.default and not theme.use_in_admin
    assert theme.looks is not None and theme.looks.home_view == "compact"
    # The owner's colour wins over the one the theme's sheet sets for the shell.
    light = resolve_webapp_theme_tokens(theme, "light")
    assert light.bg == "#fafafa" and light.referral_bonus_fold == "open"


def test_a_font_the_theme_brings_is_not_asked_from_google() -> None:
    names = {"font_sans": "--font-sans", "font_mono": "--font-mono", "accent": "--accent"}
    face = '@font-face { font-family: "%s"; src: url(fonts/a.woff2); }\n'
    shell = """.theme-key-x { --accent: #fff; --font-sans: "Manrope", sans-serif;
        --font-mono: "Own Mono", monospace; font-family: Manrope, sans-serif; }"""
    own = migrate_css(face % "Manrope" + face % "Own Mono" + shell, "x", names, {})
    # The sheet names its own families, as it did: a setting would load them by name.
    assert own.tokens == {"": {"accent": "#fff"}} and own.style == {}
    assert '--font-sans: "Manrope"' in own.css and "font-family: Manrope" in own.css
    assert {item.name for item in own.left if item.code == "own_font"} == {"Manrope", "Own Mono"}
    # Without the file the family is the core's font, and the core brings it.
    core = migrate_css(shell, "x", names, {})
    assert core.style == {"type": {"ui": "manrope"}} and "font_sans" in core.tokens[""]


def test_a_theme_of_the_editor_is_not_moved_again(tmp_path: Path) -> None:
    _install(tmp_path)
    key = migrate_theme(
        tmp_path, "paper", "Копия", read_registry(tmp_path).generation, BASES, _key_from("copy")
    ).keys[0]
    with pytest.raises(PackageError) as caught:
        plan_migration(tmp_path, key)
    assert caught.value.code == "theme_already_editable"
    with pytest.raises(PackageError):
        plan_migration(tmp_path, "nope")


def _luna(root: Path, sheet: str, dark: dict[str, str], **theme: object) -> WebappTheme:
    """The new theme of one that opens in the light scheme and names little in its dark one."""
    folder = root / "luna"
    folder.mkdir()
    descriptor = {
        "key": "luna",
        "css_file": "s.css",
        "active_variant": "light",
        "use_primary_accent": False,
        "tokens": {"color_scheme": "light", "radius": "4px"},
        "variants": {
            "light": {
                "color_scheme": "light",
                "bg": "#2a62d4",
                "text": "#141414",
                "dim": "#5f5f5f",
            },
            "dark": {"color_scheme": "dark", **dark},
        },
        **theme,
    }
    (folder / "theme.json").write_text(json.dumps(descriptor), encoding="utf-8")
    (folder / "s.css").write_text(sheet, encoding="utf-8")
    candidate = inspect_theme(folder, ".")
    assert candidate.theme is not None, candidate.detail
    plan = plan_folder(folder, candidate.theme, candidate.metadata)
    return WebappTheme.model_validate(compiled_theme("moved", plan.builder, BASES))


def test_a_token_of_one_scheme_does_not_reach_the_other(tmp_path: Path) -> None:
    """What the dark scheme does not name is the core's dark value, not the light one."""
    sheet = """
    .theme-key-luna { --radius: 4px; }
    .theme-key-luna.theme-light { --nav-bg: #ffffff; --success: #2e8b22; }
    .theme-key-luna.theme-variant-dark, .theme-key-luna.theme-dark { --panel: #26282d; }
    """
    theme = _luna(tmp_path, sheet, {"bg": "#0b1020"})
    core = WebappTheme.model_validate(BASES["dark"])
    light, dark = (resolve_webapp_theme_tokens(theme, name) for name in ("light", "dark"))
    assert (light.nav_bg, light.success, light.dim) == ("#ffffff", "#2e8b22", "#5f5f5f")
    assert (dark.bg, dark.panel, dark.radius) == ("#0b1020", "#26282d", "4px")
    core_dark = resolve_webapp_theme_tokens(core, "dark")
    for name in ("nav_bg", "success", "success_soft", "text", "dim", "rail_bg"):
        assert getattr(dark, name) == getattr(core_dark, name), name
    # Nor does the light scheme: the sheet of the core has one set of colours, the dark ones,
    # and that is what a theme of the older format is drawn over in both.
    assert light.panel == core_dark.panel and light.rail_bg == core_dark.rail_bg


def test_a_light_scheme_drawn_over_the_dark_tone_of_the_core_stays_so(tmp_path: Path) -> None:
    """Cyberpunk: its «light» is a dusky scheme and says so by ``color_scheme``."""
    light = {"color_scheme": "dark", "bg": "#6d827f"}
    for opens in ("light", "dark"):
        root = tmp_path / opens
        root.mkdir()
        variants = {"light": light, "dark": {"color_scheme": "dark", "bg": "#0a0a0f"}}
        theme = _luna(root, "", {}, active_variant=opens, variants=variants)
        for name, bg in (("light", "#6d827f"), ("dark", "#0a0a0f")):
            drawn = resolve_webapp_theme_tokens(theme, name)
            assert (drawn.color_scheme, drawn.bg) == ("dark", bg), (opens, name)


def test_the_colours_the_sheet_gives_each_scheme_stay_with_it(tmp_path: Path) -> None:
    """Luna: the sheet names its colours for the shell, then again for the dark scheme."""
    sheet = """
    .theme-key-luna { --own: #1d6915; --success: #2e8b22; --success-text: var(--own);
      --nav-bg: transparent; --bg: #ffffff; --dim: #777777 !important; }
    .theme-key-luna.theme-variant-dark { --own: #8fe082; --success: #5cc24c; }
    .theme-key-luna .card, .theme-key-luna .btn { --success: #000000; font-family: Manrope; }
    """
    theme = _luna(tmp_path, sheet, {"bg": "#0b1020"})
    light, dark = (resolve_webapp_theme_tokens(theme, name) for name in ("light", "dark"))
    assert (light.success, dark.success) == ("#2e8b22", "#5cc24c")
    # Built from the theme's own property, which the moved sheet keeps for both schemes.
    assert light.success_text == dark.success_text == "var(--own)"
    # The theme gives it for every scheme, so it is every scheme's.
    assert light.nav_bg == dark.nav_bg == "transparent"
    # theme.json is a style of the shell itself: over the sheet, but not over !important.
    assert light.bg == "#2a62d4" and light.dim == dark.dim == "#777777"
    # A list of parts is not the shell.
    assert theme.looks is None or theme.looks.font_ui is None


def test_the_shops_accent_is_not_replaced_by_the_sheets(tmp_path: Path) -> None:
    theme = _luna(tmp_path, ".theme-key-luna { --accent: #ff0000; }", {}, use_primary_accent=True)
    assert theme.use_primary_accent and not theme.tokens.accent


def test_a_part_drawn_before_the_shell_is_no_state_of_a_script() -> None:
    sheet = """
    .theme-key-x::before { background: #000; }
    .theme-key-x:hover::after, .theme-key-x[data-tg] { color: #fff; }
    .theme-key-x.lb-on { color: #111; }
    .theme-key-x[data-lb-state="on"] { color: #222; }
    """
    assert not scope_of(".theme-key-x::before", "x").condition
    assert scope_of(".theme-key-x::before", "x").rest == "::before"
    codes = [item.code for item in migrate_css(sheet, "x", {}, {}).left]
    assert "script_state" not in codes and "rules" in codes
    script = "root.classList.add('lb-on'); root.dataset.lbState = 'on';"
    with_script = migrate_css(sheet, "x", {}, {}, script=script).left
    [state] = [item for item in with_script if item.code == "script_state"]
    assert state.selectors == [".theme-key-x.lb-on", '.theme-key-x[data-lb-state="on"]']


def _placed(root: Path, name: str = "Paper", **theme: object) -> Path:
    """The older theme as a folder put on the server, its key in another case."""
    folder = root / name
    for path, data in _package().items():
        file = folder / path.removeprefix("paper/")
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(data)
    descriptor = json.loads((folder / "theme.json").read_text(encoding="utf-8"))
    descriptor.update({"key": "Paper", **theme})
    (folder / "theme.json").write_text(json.dumps(descriptor), encoding="utf-8")
    return folder


def _files(folder: Path) -> dict[str, bytes]:
    return {
        path.relative_to(folder).as_posix(): path.read_bytes()
        for path in folder.rglob("*")
        if path.is_file()
    }


def test_a_theme_of_a_server_folder_moves_too(tmp_path: Path) -> None:
    # The name of the folder is not the key, as older themes may have it.
    folder = _placed(tmp_path, "paper-folder")
    before = _files(folder)
    state = read_registry(tmp_path)
    changed = load_webapp_theme_file(folder / "theme.json")
    assert changed is not None
    changed.tokens.bg = "#fafafa"
    state.preferences["Paper"] = changed
    write_registry(tmp_path, state)
    generation = read_registry(tmp_path).generation
    [key] = migrate_theme(tmp_path, "Paper", "Бумага", generation, BASES, _key_from("mine")).keys
    entry = read_registry(tmp_path).entries[key]
    assert entry.source.kind == "builder" and entry.source.migrated_from == "Paper"
    opened = read_builder_theme(tmp_path, key)
    # With the owner's colour, under the new key, and with its pictures.
    assert opened.builder.style.tokens["bg"] == "#fafafa"
    assert ".theme-key-mine .card" in opened.migrated_css
    assert ".theme-key-paper" not in opened.migrated_css
    assert (tmp_path / "_packages" / entry.digest / "img" / "sky.webp").is_file()
    assert package_file(tmp_path, "Paper", "img/sky.webp") == before["img/sky.webp"]
    assert _files(folder) == before
    with pytest.raises(PackageError) as caught:
        plan_migration(tmp_path, "../paper-folder")
    assert caught.value.code == "theme_not_found"


def test_a_theme_of_a_server_folder_with_settings_is_copied(tmp_path: Path) -> None:
    folder = _placed(tmp_path)
    settings = {"based_on": "ascii", "name": "Paper", "custom_css": True}
    (folder / "builder.json").write_text(json.dumps(settings), encoding="utf-8")
    catalog = resolved_webapp_themes_catalog(
        theme_dir=tmp_path, primary_accent="#00fe7a", env_default_theme=None
    )
    items = {item.key: item for item in library(tmp_path, catalog).installations}
    assert items["Paper"].has_builder and not items["Paper"].managed
    assert not items["ascii"].has_builder
    with pytest.raises(PackageError) as caught:
        plan_migration(tmp_path, "Paper")
    assert caught.value.code == "theme_already_editable"
    request = BuilderCreateRequest(
        copy_of="Paper", name="Mine", expected_generation=read_registry(tmp_path).generation
    )
    [key] = create_builder_theme(tmp_path, request, BASES, _key_from("mine")).keys
    opened = read_builder_theme(tmp_path, key)
    assert opened.builder.based_on == "ascii" and ".theme-key-mine .card" in opened.custom_css


def test_a_theme_with_a_long_name_moves(tmp_path: Path) -> None:
    folder = _placed(tmp_path)
    data = json.loads((folder / "theme.json").read_text(encoding="utf-8"))
    data["names"] = {"ru": "Очень длинное имя темы " * 5}
    (folder / "theme.json").write_text(json.dumps(data), encoding="utf-8")
    plan = plan_migration(tmp_path, data["key"])
    assert plan.name and len(plan.name) <= BUILDER_NAME_LIMIT
