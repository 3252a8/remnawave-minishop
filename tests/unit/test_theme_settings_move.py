"""The shop's look moves into themes once and the cabinet draws the same."""

import asyncio
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from bot.services.builder_common.keys import unique_key
from config.theme_packages import settings_move
from config.theme_packages.builder import ThemeBuilder, read_builder
from config.theme_packages.builder_revisions import (
    BuilderCreateRequest,
    BuilderPublishRequest,
    create_builder_theme,
    publish_builder_theme,
)
from config.theme_packages.models import Registry, ThemeSource
from config.theme_packages.operations import remove_theme
from config.theme_packages.paths import confined
from config.theme_packages.registry import effective_theme, read_registry, write_registry
from config.theme_packages.registry_files import CURRENT, settings_moved
from config.theme_packages.settings_move import ShopLook, move_shop_settings, rendered
from config.webapp_themes_config import (
    builtin_webapp_themes_config,
    ensure_webapp_core_themes,
    public_themes_catalog_payload,
    resolve_webapp_theme_selection,
    resolved_webapp_themes_catalog,
)
from config.webapp_themes_models import WebappTheme, WebappThemesConfig
from config.webapp_themes_store import default_webapp_theme_descriptors, write_webapp_theme_dir

ACCENT = "#00fe7a"
BASES = default_webapp_theme_descriptors()


def _key(used: Callable[[str], bool], name: str = "own theme") -> str | None:
    key: str | None = unique_key(
        [name], used, reserved={"dark", "light", "ascii", "windows95"}, limit=64, fallback="theme"
    )
    return key


def _name(theme: WebappTheme) -> str:
    return f"{theme.names.get('ru') or theme.key} (ваша)"


def _catalog(root: Path, default: str | None = None) -> WebappThemesConfig:
    return resolved_webapp_themes_catalog(
        theme_dir=root, primary_accent=ACCENT, env_default_theme=default
    )


def _save(root: Path, data: dict[str, Any]) -> None:
    write_webapp_theme_dir(
        root,
        WebappThemesConfig.model_validate(data),
        expected_generation=read_registry(root).generation,
    )


def _edit(
    root: Path, key: str, change: Callable[[dict[str, Any]], None], *, active: str | None = None
) -> None:
    """A change of the old gear: the catalogue saved as the admin panel saved it."""
    data = _catalog(root).model_dump(mode="json", exclude_none=True)
    theme = next(theme for theme in data["themes"] if theme["key"] == key)
    change(theme)
    if active:
        data["default_theme"] = active
    _save(root, data)


def _shown(root: Path, default: str | None = None) -> tuple[str, dict[str, Any]]:
    """The theme the cabinet shows and what it draws."""
    theme = resolve_webapp_theme_selection(_catalog(root, default))
    assert theme is not None
    return theme.key, rendered(theme, ACCENT)


def _move(
    root: Path, *, compact: bool = False, bonus_open: bool = False, default: str | None = None
):
    return move_shop_settings(
        root,
        ShopLook(
            primary_accent=ACCENT,
            compact_home=compact,
            bonus_list_open=bonus_open,
            default_theme=default,
        ),
        _name,
        lambda base, used: _key(used, f"{base} own"),
    )


def _core(key: str) -> dict[str, Any]:
    pristine, _ = ensure_webapp_core_themes(builtin_webapp_themes_config(ACCENT), ACCENT)
    theme = pristine.theme_by_key(key)
    assert theme is not None
    look: dict[str, Any] = rendered(theme, ACCENT)
    return look


def _with_view(look: dict[str, Any]) -> dict[str, Any]:
    return {**look, "looks": {**look["looks"], "home_view": "compact"}}


def test_an_untouched_shop_keeps_its_themes(tmp_path: Path) -> None:
    before = _shown(tmp_path)
    result = _move(tmp_path)
    assert result is not None and not result.moved and not result.overridden
    assert not read_registry(tmp_path).entries
    assert _shown(tmp_path) == before
    # Once: the second start does nothing.
    assert settings_moved(tmp_path) == settings_move.MOVE_VERSION
    assert _move(tmp_path) is None


@pytest.mark.parametrize(
    "preferences",
    [
        {"active_variant": "light"},
        {"use_in_admin": False},
        {"active_variant": "light", "use_in_admin": False},
    ],
)
def test_library_switches_stay_on_the_builtin_theme(
    tmp_path: Path, preferences: dict[str, Any]
) -> None:
    _edit(tmp_path, "dark", lambda theme: theme.update(preferences))
    before = _shown(tmp_path)
    result = _move(tmp_path)
    assert result is not None and not result.moved and result.active is None
    assert not read_registry(tmp_path).entries
    assert _shown(tmp_path) == before


@pytest.mark.parametrize("custom_bg", [False, True])
def test_an_old_stock_palette_only_moves_with_real_edits(tmp_path: Path, custom_bg: bool) -> None:
    def old_theme(theme: dict[str, Any]) -> None:
        theme["assets_version"] = 3
        theme["tokens"]["dim"] = theme["variants"]["dark"]["dim"] = "#68736f"
        if custom_bg:
            theme["variants"]["dark"]["bg"] = "#101820"

    _edit(tmp_path, "dark", old_theme)
    _, before = _shown(tmp_path)
    result = _move(tmp_path)
    assert result is not None
    if custom_bg:
        assert result.active == result.moved["dark"]
        assert _shown(tmp_path, result.active) == (result.active, before)
    else:
        assert not result.moved and not read_registry(tmp_path).entries
        assert _shown(tmp_path) == ("dark", before)


def _gear_of_dark(theme: dict[str, Any]) -> None:
    """Every field of the old gear of the default theme, as it wrote them: the colours,
    the shape, the logo and the home screen into the scheme being edited (the dark one),
    the fonts into both."""
    variants = theme.setdefault("variants", {})
    variants.setdefault("dark", {}).update(
        {
            "bg": "#101820",
            "panel": "#18222c",
            "text": "#f0f4f8",
            # A custom property of the theme's own CSS and a key nothing draws.
            "--shop-glow": "#00ffaa",
            "forgotten": "x",
            # «Shape and logo»: the corners, the transparency, the size of the logo.
            "radius": "4px",
            "transparency": 40,
            "home_logo_scale_mobile": 54,
            "home_logo_width_mobile": 130,
            "home_logo_scale_desktop": 72,
            "home_logo_width_desktop": 180,
            # «Home screen elements».
            "home_subscription_end_visibility": "hidden",
            "home_balance_visibility": "visible",
        }
    )
    variants.setdefault("light", {}).update({"accent": "#ff3366", "bg": "#fbf7f0"})
    # The fonts, also fonts of Google of the shop's own.
    for scheme in ("dark", "light"):
        variants[scheme].update(
            {"font_sans": "Lobster", "font_logo": "Pacifico", "font_mono": "Space Mono"}
        )


def _builder_of(root: Path, key: str) -> ThemeBuilder:
    state = read_registry(root)
    builder = read_builder(confined(root, f"_packages/{state.entries[key].digest}"))
    assert builder is not None
    return builder


def test_every_field_of_the_gear_moves_and_the_cabinet_draws_the_same(tmp_path: Path) -> None:
    _edit(tmp_path, "dark", _gear_of_dark)
    key, before = _shown(tmp_path)
    assert key == "dark" and before != _core("dark")

    result = _move(tmp_path)

    assert result is not None and set(result.moved) == {"dark"}
    own = result.moved["dark"]
    assert result.active == own
    # The opening scheme is drawn the same, and so is the light one, which had the logo and
    # the home screen of the opening scheme already; only its own radius gives way.
    key_after, after = _shown(tmp_path, own)
    assert key_after == own and after["tokens"]["dark"] == before["tokens"]["dark"]
    assert {name: value for name, value in after.items() if name != "tokens"} == {
        name: value for name, value in before.items() if name != "tokens"
    }
    assert after["tokens"]["light"]["home_logo_width_mobile"] == 130
    assert result.evened["dark"] == ["radius"]
    light = {**before["tokens"]["light"], "radius": "4px"}
    assert after["tokens"]["light"] == light
    # The new theme holds the changes as settings of the editor, each in its place.
    builder = _builder_of(tmp_path, own)
    assert builder.based_on == "dark" and builder.name == "По умолчанию (ваша)"
    assert builder.style.shape.radius == 4
    home = builder.screens.cabinet.home.subscription.show
    assert home == {"end": "hidden", "balance": "visible"}
    tokens = builder.style.tokens
    assert tokens["font_sans"] == "Lobster" and tokens["font_logo"] == "Pacifico"
    assert tokens["font_mono"] == "Space Mono" and tokens["transparency"] == 40
    assert tokens["home_logo_width_mobile"] == 130
    dark = builder.style.variants["dark"].tokens
    assert dark["bg"] == "#101820" and dark["--shop-glow"] == "#00ffaa"
    assert "forgotten" not in dark and "font_sans" not in dark
    # An accent of its own: each scheme keeps the colour it had.
    assert builder.style.variants["light"].tokens["accent"] == "#ff3366"
    assert dark["accent"] == ACCENT
    # The built-in is the core's again, and the catalogue's choice is the new theme.
    catalog = _catalog(tmp_path)
    assert catalog.default_theme == own
    dark_theme = catalog.theme_by_key("dark")
    assert dark_theme is not None and rendered(dark_theme, ACCENT) == _core("dark")


def test_the_scheme_the_theme_opens_in_moves_and_its_values_lead(tmp_path: Path) -> None:
    def change(theme: dict[str, Any]) -> None:
        _gear_of_dark(theme)
        theme["active_variant"] = "light"

    _edit(tmp_path, "dark", change)
    _, before = _shown(tmp_path)
    assert before["scheme"] == "light"

    result = _move(tmp_path)

    assert result is not None and result.active is not None
    own = result.active
    _, after = _shown(tmp_path, own)
    assert after["scheme"] == "light"
    assert after["tokens"]["light"] == before["tokens"]["light"]
    assert read_registry(tmp_path).entries[own].overrides["active_variant"] == "light"
    # The light scheme set no logo of its own: the dark one's goes, the colours stay.
    assert "home_logo_width_mobile" not in after["tokens"]["dark"]
    assert after["tokens"]["dark"]["bg"] == "#101820"


def test_windows95_moves_with_its_place_in_the_admin_panel(tmp_path: Path) -> None:
    def change(theme: dict[str, Any]) -> None:
        theme["use_in_admin"] = False
        theme.setdefault("tokens", {})["accent"] = "#0000aa"

    _edit(tmp_path, "windows95", change, active="windows95")
    key, before = _shown(tmp_path)
    assert key == "windows95"

    result = _move(tmp_path)

    assert result is not None and result.active == result.moved["windows95"]
    own = result.active
    assert _shown(tmp_path, own) == (own, before)
    assert before["looks"]["surface"] == "win95"
    assert read_registry(tmp_path).entries[own].overrides["use_in_admin"] is False


def test_an_accent_the_text_does_not_read_on_moves_as_it_was(tmp_path: Path) -> None:
    """The editor would give it another text; the shop's look does not change by itself."""

    def change(theme: dict[str, Any]) -> None:
        theme.setdefault("variants", {}).setdefault("dark", {})["accent"] = "#1d3a8a"

    _edit(tmp_path, "dark", change)
    _key, before = _shown(tmp_path)
    result = _move(tmp_path)
    assert result is not None and result.active == result.moved["dark"]
    assert _shown(tmp_path, result.active) == (result.active, before)
    dark = _builder_of(tmp_path, result.active).style.variants["dark"].tokens
    assert dark["accent_contrast"] == before["tokens"]["dark"]["accent_contrast"]


@pytest.mark.parametrize("key", ["windows95", "ascii"])
@pytest.mark.parametrize("scheme", ["dark", "light"])
def test_an_accent_of_one_scheme_moves_with_windows95_and_ascii(
    tmp_path: Path, key: str, scheme: str
) -> None:
    """The old gear wrote the accent into the scheme shown; the accent of the other is in
    the theme's sheet, not in its tokens."""

    def change(theme: dict[str, Any]) -> None:
        theme.setdefault("variants", {}).setdefault(scheme, {})["accent"] = "#8b0000"

    _edit(tmp_path, key, change, active=key)
    _key_before, before = _shown(tmp_path)
    result = _move(tmp_path)
    assert result is not None and result.active == result.moved[key]
    assert _shown(tmp_path, result.active) == (result.active, before)
    assert before["tokens"][scheme]["accent"] == "#8b0000"
    # The cabinet takes what a scheme does not name from the one the theme opens in.
    other = before["tokens"]["light" if scheme == "dark" else "dark"].get("accent")
    assert other == ("#8b0000" if before["scheme"] == scheme else None)


def test_an_accent_set_in_the_opening_scheme_stays_in_the_other(tmp_path: Path) -> None:
    """The gear wrote the accent into the scheme shown, and customers saw it in both."""

    def change(theme: dict[str, Any]) -> None:
        theme["variants"]["dark"]["accent"] = "#fb7185"

    _edit(tmp_path, "dark", change)
    result = _move(tmp_path)
    assert result is not None and result.active is not None
    variants = _builder_of(tmp_path, result.active).style.variants
    assert variants["dark"].tokens["accent"] == "#fb7185"
    assert variants["light"].tokens["accent"] == "#fb7185"


@pytest.mark.parametrize("key, opens", [("windows95", "dark"), ("ascii", "light")])
def test_an_accent_of_the_scheme_a_theme_does_not_open_in_stays_there(
    tmp_path: Path, key: str, opens: str
) -> None:
    other = "light" if opens == "dark" else "dark"

    def change(theme: dict[str, Any]) -> None:
        theme["active_variant"] = opens
        theme.setdefault("variants", {}).setdefault(other, {})["accent"] = "#8b0000"

    _edit(tmp_path, key, change, active=key)
    _key_before, before = _shown(tmp_path)
    result = _move(tmp_path)
    assert result is not None and result.moved.get(key) == result.active
    assert _shown(tmp_path, result.active) == (result.active, before)
    assert "accent" not in before["tokens"][opens]


def test_the_variables_of_a_sheet_move_as_the_colours_they_were(tmp_path: Path) -> None:
    """«Additional theme options» listed them: ASCII drew the words, the borders and the rest
    with --ascii-fg, and its base names each of them now."""

    def change(theme: dict[str, Any]) -> None:
        dark = theme.setdefault("variants", {}).setdefault("dark", {})
        dark.update({"--ascii-fg": "#40ff80", "--panel": "#101820", "border": "#405957"})
        dark["--terminal-bright"] = "#ff40c0"

    _edit(tmp_path, "ascii", change, active="ascii")
    result = _move(tmp_path)
    assert result is not None and result.active is not None
    variants = _builder_of(tmp_path, result.active).style.variants
    dark = variants["dark"].tokens
    assert {dark[name] for name in ("text", "border_strong", "success")} == {"#40ff80"}
    # Its own colour of the border stays, and the variable no longer hides «Text».
    assert (dark["border"], dark["panel"]) == ("#405957", "#101820")
    assert dark["--terminal-bright"] == dark["--terminal-word"] == "#ff40c0"
    assert not [name for name in dark if name.startswith(("--ascii", "--panel"))]
    assert "light" not in variants


def test_a_colour_given_back_with_its_arrow_does_not_stop_the_move(tmp_path: Path) -> None:
    """The arrow took the token out of the scheme: the core's sheet drew the colour."""

    def change(theme: dict[str, Any]) -> None:
        theme["variants"]["dark"]["accent"] = "#fb7185"
        del theme["variants"]["dark"]["success"]

    _edit(tmp_path, "dark", change)
    result = _move(tmp_path, compact=True)
    assert result is not None and not result.kept and result.active == result.moved["dark"]
    _key_after, after = _shown(tmp_path, result.active)
    assert after["looks"]["home_view"] == "compact"
    assert after["tokens"]["dark"]["success"] == BASES["dark"]["variants"]["dark"]["success"]


def test_the_admin_panel_keeps_the_colours_of_the_default_theme(tmp_path: Path) -> None:
    """The active theme is not for the admin panel: it is in «Default», as the shop had it."""

    def change(theme: dict[str, Any]) -> None:
        theme["variants"]["dark"]["bg"] = "#101820"

    def not_in_admin(theme: dict[str, Any]) -> None:
        theme["use_in_admin"] = False

    _edit(tmp_path, "dark", change)
    _edit(tmp_path, "ascii", not_in_admin, active="ascii")
    assert "admin_theme" not in public_themes_catalog_payload(_catalog(tmp_path), ACCENT)
    result = _move(tmp_path)
    assert result is not None
    payload = public_themes_catalog_payload(_catalog(tmp_path, result.active), ACCENT)
    assert payload["admin_theme"] == result.moved["dark"]
    # Deleted, it leaves the core's colours.
    remove_theme(tmp_path, result.moved["dark"], read_registry(tmp_path).generation, "ascii")
    assert "admin_theme" not in public_themes_catalog_payload(_catalog(tmp_path), ACCENT)


@pytest.mark.parametrize("key", ["windows95", "ascii"])
def test_the_admin_panel_takes_the_colours_of_the_cabinet_as_before(
    tmp_path: Path, key: str
) -> None:
    def change(theme: dict[str, Any]) -> None:
        light = theme.setdefault("variants", {}).setdefault("light", {})
        light.update({"bg": "#55aaaa", "text": "#301060", "admin_text": "#102030"})
        # A variable of the sheet was the cabinet's alone.
        light["--panel"] = "#fff4c0"

    _edit(tmp_path, key, change, active=key)
    result = _move(tmp_path)
    assert result is not None and result.active is not None
    light = _builder_of(tmp_path, result.active).style.variants["light"].tokens
    assert (light["admin_bg"], light["admin_text"]) == ("#55aaaa", "#102030")
    assert light["panel"] == "#fff4c0" and "admin_surface" not in light


def test_a_variable_of_the_cabinet_leaves_the_admin_panel_of_the_default_theme(
    tmp_path: Path,
) -> None:
    def change(theme: dict[str, Any]) -> None:
        theme["variants"]["dark"].update({"--panel": "#102040", "bg": "#101820"})

    _edit(tmp_path, "dark", change)
    result = _move(tmp_path)
    assert result is not None and result.active is not None
    dark = _builder_of(tmp_path, result.active).style.variants["dark"].tokens
    assert dark["panel"] == "#102040"
    assert dark["admin_surface"] == BASES["dark"]["variants"]["dark"]["panel"]
    # A token of the cabinet is the admin panel's too, as before.
    assert dark["bg"] == "#101820" and "admin_bg" not in dark


def test_a_changed_theme_that_is_not_active_moves_and_stays_inactive(tmp_path: Path) -> None:
    def change(theme: dict[str, Any]) -> None:
        theme.setdefault("tokens", {})["font_mono"] = "Fira Code"

    _edit(tmp_path, "ascii", change)
    stored = _catalog(tmp_path).theme_by_key("ascii")
    assert stored is not None
    ascii_before = rendered(stored, ACCENT)
    shown = _shown(tmp_path)

    result = _move(tmp_path)

    assert result is not None and result.active is None and set(result.moved) == {"ascii"}
    assert _shown(tmp_path) == shown
    own = _catalog(tmp_path).theme_by_key(result.moved["ascii"])
    assert own is not None and rendered(own, ACCENT) == ascii_before


def test_a_changed_theme_that_is_not_active_keeps_the_compact_home(tmp_path: Path) -> None:
    def change(theme: dict[str, Any]) -> None:
        theme.setdefault("tokens", {})["font_mono"] = "Fira Code"

    _edit(tmp_path, "ascii", change)
    stored = _catalog(tmp_path).theme_by_key("ascii")
    assert stored is not None
    ascii_before = rendered(stored, ACCENT)

    result = _move(tmp_path, compact=True)

    # The setting was the shop's: activated later, the theme shows what it showed before.
    assert result is not None and set(result.moved) == {"dark", "ascii"}
    own = _catalog(tmp_path).theme_by_key(result.moved["ascii"])
    assert own is not None and rendered(own, ACCENT) == _with_view(ascii_before)


def test_compact_home_over_the_untouched_default_theme_keeps_the_compact_view(
    tmp_path: Path,
) -> None:
    key, before = _shown(tmp_path)
    assert key == "dark" and before == _core("dark")

    result = _move(tmp_path, compact=True)

    assert result is not None and result.active == result.moved["dark"]
    own = result.active
    # What the setting drew is now the theme's own view.
    assert _shown(tmp_path, own) == (own, _with_view(before))
    builder = read_builder(
        confined(tmp_path, f"_packages/{read_registry(tmp_path).entries[own].digest}")
    )
    assert builder is not None
    assert builder.screens.cabinet.home.subscription.view == "compact"


def _open_list(look: dict[str, Any]) -> dict[str, Any]:
    tokens = {
        name: {**scheme, "referral_bonus_fold": "open"} for name, scheme in look["tokens"].items()
    }
    return {**look, "tokens": tokens}


def test_an_open_list_of_bonuses_over_the_untouched_default_theme_stays_open(
    tmp_path: Path,
) -> None:
    _, before = _shown(tmp_path)

    result = _move(tmp_path, bonus_open=True)

    assert result is not None and result.active == result.moved["dark"]
    own = result.active
    assert _shown(tmp_path, own) == (own, _open_list(before))
    assert _builder_of(tmp_path, own).screens.cabinet.bonuses.folded is False


def test_compact_home_reaches_the_themes_of_the_editor_and_the_packages(tmp_path: Path) -> None:
    def create(name: str, based_on: str) -> str:
        request = BuilderCreateRequest.model_validate(
            {
                "based_on": based_on,
                "name": name,
                "expected_generation": read_registry(tmp_path).generation,
            }
        )
        made = create_builder_theme(
            tmp_path, request, BASES, lambda used: _key(used, name), frozenset({"dark"})
        )
        return str(made.keys[0])

    edited = create("Ночь", "dark")
    package = create("Пакет", "windows95")
    with_view = create("Полоса", "dark")
    publish_builder_theme(
        tmp_path,
        with_view,
        BuilderPublishRequest.model_validate(
            {
                "builder": {
                    "based_on": "dark",
                    "name": "Полоса",
                    "screens": {"cabinet": {"home": {"subscription": {"view": "ring"}}}},
                },
                "expected_generation": read_registry(tmp_path).generation,
            }
        ),
        BASES,
    )
    state = read_registry(tmp_path)
    state.entries[package].source = ThemeSource(kind="archive", label="package.zip")
    write_registry(tmp_path, state)
    data = _catalog(tmp_path).model_dump(mode="json", exclude_none=True)
    data["default_theme"] = edited
    _save(tmp_path, data)
    key, before = _shown(tmp_path)
    assert key == edited

    result = _move(tmp_path, compact=True, bonus_open=True)

    assert result is not None
    assert result.revised == [edited, with_view]
    assert result.overridden == [package]
    assert not result.moved and result.active is None
    assert _shown(tmp_path) == (edited, _open_list(_with_view(before)))
    assert _builder_of(tmp_path, edited).screens.cabinet.bonuses.folded is False
    state = read_registry(tmp_path)
    packaged = effective_theme(package, state.entries[package])
    assert packaged.looks is not None
    assert packaged.looks.home_view == "compact" and packaged.looks.surface == "win95"
    assert packaged.tokens.referral_bonus_fold == "open"
    # A view of its own stays; the list it did not set takes the shop's.
    own_view = effective_theme(with_view, state.entries[with_view])
    assert own_view.looks is not None and own_view.looks.home_view == "ring"
    assert own_view.tokens.referral_bonus_fold == "open"


def test_compact_home_reaches_a_theme_of_the_old_folder_format(tmp_path: Path) -> None:
    data = _catalog(tmp_path).model_dump(mode="json", exclude_none=True)
    data["themes"].append(
        {"key": "mine", "names": {"ru": "Моя", "en": "Mine"}, "tokens": {"bg": "#202020"}}
    )
    data["default_theme"] = "mine"
    _save(tmp_path, data)
    key, before = _shown(tmp_path)
    assert key == "mine"

    result = _move(tmp_path, compact=True, bonus_open=True)

    assert result is not None and result.overridden == ["mine"] and not result.moved
    assert _shown(tmp_path) == ("mine", _open_list(_with_view(before)))
    assert not read_registry(tmp_path).entries


def test_the_old_light_theme_moves_in_its_light_scheme(tmp_path: Path) -> None:
    _edit(tmp_path, "dark", lambda theme: None, active="light")
    key, before = _shown(tmp_path)
    assert key == "dark" and before["scheme"] == "light"

    result = _move(tmp_path, compact=True)

    assert result is not None and result.active == result.moved["dark"]
    assert _shown(tmp_path, result.active) == (result.active, _with_view(before))


def test_a_volume_that_cannot_be_written_is_tried_again(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _edit(tmp_path, "dark", _gear_of_dark)

    def refuse(*args: object, **kwargs: object) -> None:
        raise OSError("read-only")

    monkeypatch.setattr(settings_move, "create_builder_theme", refuse)
    with pytest.raises(OSError):
        _move(tmp_path)
    assert settings_moved(tmp_path) == 0
    monkeypatch.undo()
    result = _move(tmp_path)
    assert result is not None and set(result.moved) == {"dark"}


def test_a_move_that_breaks_does_not_stop_the_shop(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from types import SimpleNamespace
    from typing import cast

    from bot.app.web.webapp import theme_settings_move
    from config.settings import Settings

    def broken(*args: object) -> None:
        raise KeyError("accent")

    monkeypatch.setattr(theme_settings_move, "run_settings_move", broken)
    moved = asyncio.run(
        theme_settings_move.move_settings_into_themes(
            cast(Settings, SimpleNamespace()), cast(Any, None), lambda name: name
        )
    )
    assert moved is None


def test_the_start_names_the_new_theme_and_saves_it_as_the_active_one(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from types import SimpleNamespace
    from typing import cast

    from bot.app.web.webapp import theme_settings_move
    from config.settings import Settings

    saved: list[dict[str, Any]] = []

    async def update(settings: object, factory: object, **changes: Any) -> dict[str, Any]:
        saved.append(changes)
        return {"ok": True}

    monkeypatch.setattr(theme_settings_move, "update_overrides", update)
    settings = cast(
        Settings,
        SimpleNamespace(
            WEBAPP_THEMES_DIR=str(tmp_path),
            DEFAULT_LANGUAGE="ru",
            WEBAPP_PRIMARY_COLOR=ACCENT,
            WEBAPP_COMPACT_HOME_ENABLED=True,
            WEBAPP_REFERRAL_BONUS_LIST_COLLAPSIBLE=True,
            WEBAPP_DEFAULT_THEME=None,
        ),
    )

    async def scenario() -> None:
        result = await theme_settings_move.move_settings_into_themes(
            settings, cast(Any, None), lambda name: f"{name} (ваша)"
        )
        assert result is not None and result.active == "dark-own"
        theme = _catalog(tmp_path).theme_by_key("dark-own")
        assert theme is not None and theme.names["ru"] == "По умолчанию (ваша)"
        assert saved == [{"updates": {"WEBAPP_DEFAULT_THEME": "dark-own"}, "deletes": []}]
        # The next start does nothing.
        assert (
            await theme_settings_move.move_settings_into_themes(
                settings, cast(Any, None), lambda name: name
            )
            is None
        )

    asyncio.run(scenario())


def _in_the_older_core(root: Path, change: Callable[[Registry], None]) -> None:
    """The older core reads its file, the owner changes something, it writes every field."""
    path = root / CURRENT
    state = Registry.model_validate_json(path.read_bytes())
    change(state)
    path.write_text(state.model_dump_json(indent=2), encoding="utf-8")


def test_the_look_changed_in_the_older_core_moves_again(tmp_path: Path) -> None:
    _edit(tmp_path, "dark", _gear_of_dark, active="dark")
    first = _move(tmp_path, compact=True, default="dark")
    assert first is not None and first.moved == {"dark": "dark-own"}
    assert _move(tmp_path, compact=True, default="dark-own") is None

    def recolour(state: Registry) -> None:
        dark = next(theme for theme in _catalog(tmp_path, "dark").themes if theme.key == "dark")
        data = dark.model_dump(mode="json", exclude_none=True)
        data["variants"]["dark"]["bg"] = "#203040"
        state.preferences["dark"] = WebappTheme.model_validate(data)

    kept = read_registry(tmp_path).entries["dark-own"].digest
    _in_the_older_core(tmp_path, recolour)
    _key, before = _shown(tmp_path, "dark")
    again = _move(tmp_path, compact=True, default="dark")
    # What the owner sees after the second update is what the older core showed.
    assert again is not None and again.active == again.moved["dark"] != "dark-own"
    assert _shown(tmp_path, again.active) == (again.active, _with_view(before))
    # The first theme is as the owner left it, and nothing moves a third time.
    assert read_registry(tmp_path).entries["dark-own"].digest == kept
    assert _move(tmp_path, compact=True, default=again.active) is None


def test_an_unchanged_look_gets_its_theme_back(tmp_path: Path) -> None:
    _edit(tmp_path, "dark", _gear_of_dark, active="dark")
    assert _move(tmp_path, compact=True, default="dark") is not None
    # The older core wrote its file, the look is the same: no second theme of it.
    _in_the_older_core(tmp_path, lambda _state: None)
    again = _move(tmp_path, compact=True, default="dark")
    assert again is not None and again.active == "dark-own"
    assert set(read_registry(tmp_path).entries) == {"dark-own"}


def test_a_move_cut_short_makes_no_second_theme(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def change(theme: dict[str, Any]) -> None:
        _gear_of_dark(theme)
        theme["use_in_admin"] = False

    _edit(tmp_path, "dark", change)

    def stop(*_args: object) -> None:
        raise OSError("the power went off")

    with monkeypatch.context() as patched:
        patched.setattr(settings_move, "_write_catalog", stop)
        with pytest.raises(OSError):
            _move(tmp_path)
    made = set(read_registry(tmp_path).entries)
    assert len(made) == 1 and not settings_moved(tmp_path)
    _move(tmp_path)
    assert set(read_registry(tmp_path).entries) == made == {_shown(tmp_path)[0]}
