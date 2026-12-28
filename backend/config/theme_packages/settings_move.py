"""The shop's own look moves into themes once, so that it has one place.

Before the theme editor a shop changed its look in two more places: the gear of a
built-in theme (its colours, fonts, the size of the logo, what the home screen shows,
the default scheme, «use in the admin panel») and the switch «Compact home». Both go
away; what a shop set there must not change what its customers see. On the first
start of a core with the editor:

1. A built-in theme the shop changed becomes a theme of the editor of its own,
   «<name> (yours)», based on it and holding the changes as its settings; the
   built-in is the core's again, and the new theme is active where the built-in was.
2. With «Compact home» on, a theme without a view of the subscription of its own
   gets the compact view; with «Collapse referral bonuses» off, a theme that does not
   say otherwise shows the list of tariffs of «Bonuses» open. Both reach a
   built-in moved by step 1 (the active one and those the shop changed), a theme of the
   editor by a revision, an installed package by an override of the owner (the package
   stays as it was and its updates still reach the shop).

A theme is moved only when the result draws exactly what the shop had
(``rendered``); otherwise it is left as it was and the reason is logged. The move
is done once (``registry_files.settings_moved``) and is safe with several processes.
"""

from __future__ import annotations

import logging
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from config.webapp_themes_config import (
    builtin_webapp_themes_config,
    ensure_webapp_core_themes,
    merge_primary_accent_into_tokens,
    resolve_webapp_theme_selection,
    resolved_webapp_themes_catalog,
)
from config.webapp_themes_models import (
    ThemeTokens,
    WebappTheme,
    WebappThemesConfig,
    _theme_active_variant,
    _tokens_to_json,
    resolve_webapp_theme_tokens,
    theme_scheme_tokens,
)
from config.webapp_themes_store import (
    default_webapp_theme_descriptors,
    write_webapp_theme_dir,
)

from .builder import (
    _CUSTOM_PROPERTY,
    _TOKEN_NAMES,
    BUTTON_TEXT,
    OWN_ACCENT,
    BuilderBase,
    ThemeBuilder,
    read_builder,
)
from .builder_revisions import (
    MIGRATED_FILE,
    STYLE_FILE,
    BuilderCreateRequest,
    BuilderPublishRequest,
    compiled_theme,
    create_builder_theme,
    publish_builder_theme,
)
from .builder_screens import HOME_SUBSCRIPTION_PARTS
from .builder_style import BUILDER_RADIUS_LIMIT
from .models import PackageError
from .paths import confined, registry_lock
from .registry import effective_theme, read_registry, write_registry
from .registry_files import mark_settings_moved, settings_moved, written_by_older_core

logger = logging.getLogger(__name__)

MOVE_VERSION = 1
# The built-in themes the old gear changed (the light one is a scheme of the dark).
MOVED_BUILTINS: tuple[BuilderBase, ...] = ("dark", "windows95", "ascii")
COMPACT_VIEW = "compact"
# Fields of the entry besides the tokens that make what the cabinet draws.
_DRAWN_EXTRAS = ("background_media", "effects", "font_files", "icon_files")


@dataclass(frozen=True)
class ShopLook:
    """What the shop set outside its themes."""

    primary_accent: str
    compact_home: bool
    # «Collapse referral bonuses» turned off: the list of tariffs is open.
    bonus_list_open: bool = False
    # WEBAPP_DEFAULT_THEME: the theme the cabinet shows when it names one.
    default_theme: str | None = None


@dataclass
class MoveResult:
    # A built-in theme → the theme of the editor its changes became.
    moved: dict[str, str] = field(default_factory=dict)
    # Themes of the editor given the compact view by a revision.
    revised: list[str] = field(default_factory=list)
    # Installed packages given the compact view by an override of the owner.
    overridden: list[str] = field(default_factory=list)
    # The active theme, when the move changed it.
    active: str | None = None
    # Themes left as they were: why.
    kept: dict[str, str] = field(default_factory=dict)
    # A built-in → its theme-wide tokens a scheme other than the opening one had of its
    # own (the size of the logo, what the home screen shows): now as the opening one.
    evened: dict[str, list[str]] = field(default_factory=dict)


NameFor = Callable[[WebappTheme], str]
# A free key for the theme made of a built-in one, given the built-in and what is used.
MakeKey = Callable[[str, Callable[[str], bool]], str | None]


def _drawn(name: str) -> bool:
    """A token the cabinet draws: one of the core's or a custom property of the theme.
    Anything else a catalogue kept is not drawn and does not move."""
    return name in _TOKEN_NAMES or bool(_CUSTOM_PROPERTY.fullmatch(name))


def _tokens(theme: WebappTheme, variant: str | None, accent: str) -> dict[str, Any]:
    """The tokens of a scheme as the cabinet draws them (``themeStyle.ts``
    ``resolveThemeEntryTokens``): its own over those of the scheme the theme opens in. An
    accent the shop set in one scheme is the other's too, not the shop's main colour."""
    opening = resolve_webapp_theme_tokens(theme)
    if theme.use_primary_accent:
        opening = merge_primary_accent_into_tokens(opening, accent)
    own = theme_scheme_tokens(theme).get(variant or "", {})
    if own.get("accent") is None:
        own.pop("accent", None)
    others = [_tokens_to_json(tokens) for name, tokens in theme.variants.items() if name != variant]
    # Only a colour of the admin panel set for the other scheme stays there.
    drawn = {
        key: value
        for key, value in _tokens_to_json(opening).items()
        if not (key.startswith("admin_") and any(other.get(key) == value for other in others))
    }
    return {
        key: value
        for key, value in {**drawn, **own}.items()
        # A custom property that is ``initial`` is as none.
        if value is not None and _drawn(key) and (value != "initial" or key[:2] != "--")
    }


def rendered(theme: WebappTheme, accent: str) -> dict[str, Any]:
    """What the cabinet draws of a theme: the tokens of every scheme, the scheme it
    opens in, its looks, layout and files. Two themes that render the same look the
    same, however their settings are laid out."""
    schemes: list[str | None] = sorted(theme.variants) or [None]
    data = theme.model_dump(mode="json", exclude_none=True)
    return {
        "scheme": _theme_active_variant(theme),
        "tokens": {scheme or "": _tokens(theme, scheme, accent) for scheme in schemes},
        "looks": theme.looks.model_dump(mode="json", exclude_none=True) if theme.looks else {},
        "layout": theme.layout.model_dump(mode="json", exclude_defaults=True)
        if theme.layout
        else {},
        "use_in_admin": bool(theme.use_in_admin),
        "own_css": bool(theme.css_file),
        **{extra: data.get(extra) for extra in _DRAWN_EXTRAS},
    }


@dataclass(frozen=True)
class _Wants:
    """What of the shop's settings a theme takes: the compact view, the open list."""

    view: bool = False
    open_list: bool = False

    def __bool__(self) -> bool:
        return self.view or self.open_list


def _wants(theme: WebappTheme, shop: ShopLook) -> _Wants:
    """The shop's settings a theme takes: those it has no value of its own for."""
    return _Wants(
        view=shop.compact_home and not (theme.looks and theme.looks.home_view),
        open_list=shop.bonus_list_open and not theme.tokens.referral_bonus_fold,
    )


def _with(look: dict[str, Any], wants: _Wants) -> dict[str, Any]:
    """What a theme draws with the shop's settings it takes."""
    out = dict(look)
    if wants.view:
        out["looks"] = {**look["looks"], "home_view": COMPACT_VIEW}
    if wants.open_list:
        out["tokens"] = {
            scheme: {**tokens, "referral_bonus_fold": "open"}
            for scheme, tokens in look["tokens"].items()
        }
    return out


@dataclass
class _Plan:
    builder: ThemeBuilder
    overrides: dict[str, Any]
    # Tokens of the whole theme a scheme other than the opening one had of its own:
    # the theme has one value of them now, the opening scheme's.
    evened: list[str]


# Tokens that are not colours: the old gear wrote some of them into the scheme being
# edited, but they are the theme's, one for both schemes, each with its place in the
# editor (the shape, the home screen's blocks, the fonts and the logo).
_THEME_WIDE = re.compile(
    r"^(font_(sans|logo|mono)|radius|transparency|home_logo_\w+|home_\w+_visibility"
    r"|referral_bonus_(list|fold))$"
)
_VISIBILITY_PARTS = {token: part for part, token in HOME_SUBSCRIPTION_PARTS.items()}
_PIXELS = re.compile(r"^(\d{1,3})px$")
_BONUS_LISTS = frozenset({"collapsed", "expanded", "list"})


def _theme_wide(tokens: dict[str, Any], data: dict[str, Any]) -> None:
    """The settings of the editor the theme-wide tokens become; the rest stay tokens."""
    style = data.setdefault("style", {})
    cabinet = data.setdefault("screens", {}).setdefault("cabinet", {})
    for name, value in tokens.items():
        pixels = _PIXELS.fullmatch(str(value)) if name == "radius" else None
        if pixels and int(pixels.group(1)) <= BUILDER_RADIUS_LIMIT:
            style.setdefault("shape", {})["radius"] = int(pixels.group(1))
        elif name in _VISIBILITY_PARTS:
            show = cabinet.setdefault("home", {}).setdefault("subscription", {})
            show.setdefault("show", {})[_VISIBILITY_PARTS[name]] = value
        elif name == "referral_bonus_list" and value in _BONUS_LISTS:
            cabinet.setdefault("bonuses", {})["bonus_list"] = value
        elif name == "referral_bonus_fold":
            cabinet.setdefault("bonuses", {})["folded"] = value == "folded"
        else:
            style.setdefault("tokens", {})[name] = value


# The old gear also listed the variables of a built-in theme's sheet («Additional theme
# options»). Those named as a colour of the core are that colour; what ASCII drew with its
# own, its base says by the core's names now.
_COLOUR_OF = {
    f"--{name.replace('_', '-')}": name
    for name in _TOKEN_NAMES
    if not _THEME_WIDE.match(name) and name not in {"color_scheme", "style_preset", "separator"}
}
_ASCII_COLOURS = {
    "--ascii-bg": "accent_contrast bg panel danger_soft success_soft warning_soft info_soft"
    " surface_subtle nav_bg rail_bg admin_bg admin_surface",
    "--ascii-fg": "border border_strong text success success_text success_border warning"
    " warning_text warning_border info info_text info_border blue surface_subtle_border"
    " admin_border admin_border_strong admin_text",
    "--ascii-panel-2": "panel_2 admin_surface_2",
    "--ascii-panel-3": "panel_3 admin_elev",
    "--ascii-muted": "muted admin_muted",
    "--ascii-dim": "dim admin_dim",
    "--ascii-danger": "danger danger_text danger_border",
    "--ascii-surface-muted": "surface_muted",
    # The words in the phosphor have a shade of their own in the light scheme since.
    "--terminal-bright": "--terminal-word",
}
# The variables a theme built on ASCII still draws with.
_ASCII_KEPT = frozenset({"--ascii-surface-muted", "--terminal-bright"})
# What the admin panel took from the cabinet's colours where the theme had none of its own
# (ADMIN_TOKEN_FALLBACKS of themeStyle.ts): Windows 95 and ASCII name them now.
_ADMIN_OF = {
    "bg": "admin_bg",
    "panel": "admin_surface",
    "panel_2": "admin_surface_2",
    "panel_3": "admin_elev",
    "border": "admin_border",
    "border_strong": "admin_border_strong",
    "text": "admin_text",
    "muted": "admin_muted",
    "dim": "admin_dim",
}


def _with_colours_named(theme: WebappTheme, start: WebappTheme) -> WebappTheme:
    """The theme with every colour the cabinet drew named as the editor names it.

    The variables of its sheet the shop changed: under their own names the editor would show
    other colours, and ASCII would take half of them. And a colour of the default theme given
    back with the arrow of its field: the old gear took it out of the scheme, and the core's
    sheet drew it, as the dark scheme has it."""

    def named(own: dict[str, Any], base: dict[str, Any]) -> dict[str, Any]:
        out = dict(own)
        for name, admin in _ADMIN_OF.items():
            value = out.get(name, base.get(name))
            if (
                admin in base
                and value != base.get(name)
                and out.get(admin, base[admin]) == base[admin]
            ):
                out[admin] = value
        for variable, name in _COLOUR_OF.items():
            value = out.get(variable)
            if value is None or value == "initial":
                continue
            try:
                ThemeTokens.model_validate({name: value})
            except ValueError:
                continue
            # The variable was the cabinet's alone: the admin panel keeps the token's colour.
            surface, drawn = _ADMIN_OF.get(name), out.get(name, base.get(name))
            if surface and drawn is not None and surface not in base:
                out.setdefault(surface, drawn)
            out[name] = out.pop(variable)
        for variable, names in _ASCII_COLOURS.items() if theme.key == "ascii" else ():
            value = out.get(variable)
            if value is None or value == "initial":
                continue
            if variable not in _ASCII_KEPT:
                del out[variable]
            # A colour the shop gave its own value has it.
            out.update({n: value for n in names.split() if out.get(n, base.get(n)) == base.get(n)})
        return out

    data = theme.model_dump(mode="json", exclude_none=True)
    whole = _tokens_to_json(start.tokens)
    data["tokens"] = named(data.get("tokens", {}), whole)
    data["variants"] = {
        scheme: named(own, {**whole, **_tokens_to_json(start.variants.get(scheme))})
        for scheme, own in data.get("variants", {}).items()
    }
    if theme.key == "dark":
        opening = data["variants"].get(_theme_active_variant(theme), {})
        core = _tokens_to_json(start.variants.get("dark"))
        for own in data["variants"].values():
            drawn = {**data["tokens"], **opening, **own}
            own.update({name: value for name, value in core.items() if name not in drawn})
    return WebappTheme.model_validate(data)


def _plan_builtin(
    key: BuilderBase,
    current: WebappTheme,
    bases: dict[str, dict[str, Any]],
    shop: ShopLook,
    wants: _Wants,
) -> _Plan | None:
    """The settings of a theme of the editor that draws ``current`` with the shop's
    settings it ``wants``, or ``None`` when they cannot."""
    accent = shop.primary_accent
    start = WebappTheme.model_validate(compiled_theme(key, ThemeBuilder(based_on=key), bases))
    current = _with_colours_named(current, start)
    schemes: list[str | None] = sorted(current.variants) or [None]
    opening = _theme_active_variant(current)
    first = opening if opening in schemes else schemes[0]
    changes: dict[str, dict[str, Any]] = {}
    for scheme in schemes:
        want = _tokens(current, scheme, accent)
        have = _tokens(start, scheme, accent)
        changes[scheme or ""] = {
            name: value for name, value in want.items() if have.get(name) != value
        }
    # An accent of the theme's own stops the shop's main colour for every scheme:
    # each keeps the accent it had, or none (Windows 95 and ASCII have theirs in the sheet).
    accented = any("accent" in changed for changed in changes.values())
    if accented:
        for scheme in schemes:
            if had := _tokens(current, scheme, accent).get("accent"):
                changes[scheme or ""]["accent"] = had
    # The editor gives an accent a text that reads on it and paints more with it: here both
    # stay as the shop had them, until the owner chooses another accent.
    for scheme in schemes:
        changed = changes[scheme or ""]
        if accented or "accent_contrast" in changed:
            contrast = _tokens(current, scheme, accent).get("accent_contrast")
            if contrast:
                changed["accent_contrast"] = contrast
            changed.update({OWN_ACCENT: "initial", BUTTON_TEXT: "initial"})
    # The theme-wide tokens as the opening scheme has them.
    shown = _tokens(current, first, accent)
    wide = {
        name: shown[name]
        for changed in changes.values()
        for name in changed
        if _THEME_WIDE.match(name) and name in shown
    }
    # Those another scheme drew otherwise: it draws the opening scheme's now.
    touched = set(wide) | {
        name for changed in changes.values() for name in changed if _THEME_WIDE.match(name)
    }
    evened = sorted(
        name
        for name in touched
        if any(_tokens(current, scheme, accent).get(name) != shown.get(name) for scheme in schemes)
    )
    data: dict[str, Any] = {"based_on": key}
    _theme_wide(wide, data)
    colours = {
        scheme: {name: value for name, value in changed.items() if not _THEME_WIDE.match(name)}
        for scheme, changed in changes.items()
    }
    if schemes == [None]:
        data.setdefault("style", {}).setdefault("tokens", {}).update(colours[""])
    else:
        variants = {name: {"tokens": tokens} for name, tokens in colours.items() if tokens}
        if variants:
            data.setdefault("style", {})["variants"] = variants
    overrides: dict[str, Any] = {}
    if opening != _theme_active_variant(start):
        # The settings say it for the colours of the two schemes, the owner's choice in the
        # library's menu for the cabinet.
        data.setdefault("style", {})["scheme"] = opening
        overrides["active_variant"] = opening
    _take(data, wants)
    try:
        builder = ThemeBuilder.model_validate(data)
    except ValueError as exc:
        logger.warning("Theme %s keeps the shop's changes: %r", key, str(exc)[:2000])
        return None
    compiled = WebappTheme.model_validate(compiled_theme(key, builder, bases))
    if bool(compiled.use_in_admin) != bool(current.use_in_admin):
        overrides["use_in_admin"] = bool(current.use_in_admin)
    made = WebappTheme.model_validate(
        {**compiled.model_dump(mode="json", exclude_none=True), **overrides}
    )
    expected = rendered(current, accent)
    # Every scheme draws the theme-wide tokens of the opening one.
    for scheme_tokens in expected["tokens"].values():
        for name in list(scheme_tokens):
            if _THEME_WIDE.match(name) and name not in shown:
                del scheme_tokens[name]
        scheme_tokens.update(
            {name: value for name, value in shown.items() if _THEME_WIDE.match(name)}
        )
    if rendered(made, accent) != _with(expected, wants):
        return None
    return _Plan(builder=builder, overrides=overrides, evened=evened)


def _drawn_by_editor(
    root: Path, key: BuilderBase, plan: _Plan, bases: dict[str, dict[str, Any]], accent: str
) -> str | None:
    """A theme of the editor that already draws what the plan would: from the move before."""
    entry = {**compiled_theme(key, plan.builder, bases), **plan.overrides}
    look = rendered(WebappTheme.model_validate(entry), accent)
    for name, kept in read_registry(root).entries.items():
        if kept.source.kind == "builder" and rendered(effective_theme(name, kept), accent) == look:
            return name
    return None


def _key_of(make_key: MakeKey, base: str) -> Callable[[Callable[[str], bool]], str | None]:
    """The key rule of ``create_builder_theme`` for the theme made of ``base``."""

    def pick(used: Callable[[str], bool]) -> str | None:
        return make_key(base, used)

    return pick


def _set_overrides(root: Path, key: str, overrides: dict[str, Any]) -> None:
    with registry_lock(root):
        state = read_registry(root)
        entry = state.entries[key]
        entry.overrides = {**entry.overrides, **overrides}
        write_registry(root, state)


def _take(data: dict[str, Any], wants: _Wants) -> None:
    """The settings of the editor the shop's settings become in ``builder.json`` data."""
    cabinet = data.setdefault("screens", {}).setdefault("cabinet", {})
    if wants.view:
        cabinet.setdefault("home", {}).setdefault("subscription", {})["view"] = COMPACT_VIEW
    if wants.open_list:
        cabinet.setdefault("bonuses", {})["folded"] = False


def _revise_editor_theme(
    root: Path, key: str, bases: dict[str, dict[str, Any]], wants: _Wants
) -> bool:
    state = read_registry(root)
    entry = state.entries[key]
    folder = confined(root, f"_packages/{entry.digest}")
    builder = read_builder(folder)
    if builder is None:
        return False
    data = builder.model_dump(mode="json", exclude_defaults=True)
    _take(data, wants)
    css = (folder / STYLE_FILE).read_text(encoding="utf-8") if builder.custom_css else ""
    migrated = (folder / MIGRATED_FILE).read_text(encoding="utf-8") if builder.migrated_css else ""
    publish_builder_theme(
        root,
        key,
        BuilderPublishRequest(
            builder=ThemeBuilder.model_validate(data),
            custom_css=css,
            migrated_css=migrated,
            expected_generation=state.generation,
        ),
        bases,
    )
    return True


def _catalog(root: Path, shop: ShopLook, default_theme: str | None) -> WebappThemesConfig:
    return resolved_webapp_themes_catalog(
        theme_dir=root,
        primary_accent=shop.primary_accent,
        env_default_theme=default_theme,
    )


def move_shop_settings(
    root: Path, shop: ShopLook, name_for: NameFor, make_key: MakeKey
) -> MoveResult | None:
    """Moves the shop's look into themes once; ``None`` when it was moved before.

    An owner who went back to the older core and changed the themes there has the look
    in the old places again. The next start moves it once more: the active built-in theme
    and the installed packages. The themes of the editor, which the older core never
    showed, stay as they are.

    Raises ``OSError`` or ``PackageError`` when the themes cannot be written (a
    read-only volume): nothing is marked and the next start tries again.
    """
    with registry_lock(root, "settings-move.lock"):
        again = settings_moved(root) >= MOVE_VERSION
        if again and not written_by_older_core(root):
            return None
        result = _move(root, shop, name_for, make_key, again)
        if written_by_older_core(root):
            with registry_lock(root):
                write_registry(root, read_registry(root))
        mark_settings_moved(root, MOVE_VERSION, result.moved)
        return result


def _has_custom_design(stored: WebappTheme, core: WebappTheme, accent: str) -> bool:
    # Both switches still live on the built-in card. Compare the designs with
    # the same opening scheme, since it also supplies the other scheme's defaults.
    baseline = core.model_copy(
        update={"active_variant": stored.active_variant, "use_in_admin": stored.use_in_admin}
    )
    actual = rendered(stored, accent)
    expected = rendered(baseline, accent)
    # Up through v3.8.5 the stock dark palette used a different secondary text
    # colour. Asset refreshes kept that palette even as assets_version advanced.
    # Only adjust the comparison, never the saved colours or a real edit.
    if stored.key == "dark" and actual["tokens"].get("dark", {}).get("dim") == "#68736f":
        expected["tokens"]["dark"]["dim"] = "#68736f"
    return actual != expected


def _move(
    root: Path, shop: ShopLook, name_for: NameFor, make_key: MakeKey, again: bool
) -> MoveResult:
    result = MoveResult()
    bases = default_webapp_theme_descriptors()
    config = _catalog(root, shop, shop.default_theme)
    active = resolve_webapp_theme_selection(config)
    pristine, _changed = ensure_webapp_core_themes(
        builtin_webapp_themes_config(shop.primary_accent), shop.primary_accent
    )
    taken = frozenset(theme.key for theme in config.themes)

    for key in MOVED_BUILTINS:
        stored = config.theme_by_key(key)
        core = pristine.theme_by_key(key)
        if stored is None or core is None:
            continue
        is_active = active is not None and active.key == key
        if again and not is_active:
            continue
        # The active built-in as the cabinet shows it (the old light theme is the dark
        # one in its light scheme).
        current = active if is_active and active is not None else stored
        edited = _has_custom_design(stored, core, shop.primary_accent)
        # A theme the shop tuned and left for another keeps its view for its return too.
        wants = _wants(current, shop) if is_active or edited else _Wants()
        if not edited and not wants:
            continue
        plan = _plan_builtin(key, current, bases, shop, wants)
        if plan is None:
            result.kept[key] = "not_drawn_the_same"
            logger.warning("Theme %s keeps the shop's changes: its settings cannot draw them", key)
            continue
        # The older core changed nothing of it since, or the first move was cut short after it.
        if same := _drawn_by_editor(root, key, plan, bases, shop.primary_accent):
            result.moved[key] = same
            if is_active:
                result.active = same
            continue
        generation = read_registry(root).generation
        created = create_builder_theme(
            root,
            BuilderCreateRequest(
                based_on=key,
                name=name_for(stored),
                expected_generation=generation,
            ),
            bases,
            _key_of(make_key, key),
            taken | frozenset(result.moved.values()),
            builder=plan.builder,
            overrides=plan.overrides,
        )
        new_key = created.keys[0]
        result.moved[key] = new_key
        if plan.evened:
            result.evened[key] = plan.evened
        if is_active:
            result.active = new_key

    if shop.compact_home or shop.bonus_list_open:
        state = read_registry(root)
        for theme_key, entry in state.entries.items():
            if theme_key in result.moved.values():
                continue
            wants = _wants(effective_theme(theme_key, entry), shop)
            if not wants:
                continue
            if entry.source.kind == "builder":
                if again:
                    continue
                if _revise_editor_theme(root, theme_key, bases, wants):
                    result.revised.append(theme_key)
                continue
            _set_overrides(root, theme_key, _owner_overrides(entry.overrides, wants))
            result.overridden.append(theme_key)

    _write_catalog(root, shop, bases, result)
    return result


def _owner_overrides(owned: dict[str, Any], wants: _Wants) -> dict[str, Any]:
    """An installed package takes the shop's settings as overrides of its owner."""
    out: dict[str, Any] = {}
    if wants.view:
        looks = owned.get("looks")
        out["looks"] = {**(looks if isinstance(looks, dict) else {}), "home_view": COMPACT_VIEW}
    if wants.open_list:
        tokens = owned.get("tokens")
        out["tokens"] = {
            **(tokens if isinstance(tokens, dict) else {}),
            "referral_bonus_fold": "open",
        }
    return out


def _write_catalog(
    root: Path, shop: ShopLook, bases: dict[str, dict[str, Any]], result: MoveResult
) -> None:
    """The moved built-ins are the core's again and the active theme is their own; a
    theme of the old folder format (no package) gets the compact view in its folder."""
    config = _catalog(root, shop, None)
    managed = read_registry(root).entries
    themes: list[WebappTheme] = []
    for theme in config.themes:
        if theme.key in result.moved:
            themes.append(WebappTheme.model_validate({**bases[theme.key], "default": False}))
        elif (
            theme.key not in managed
            and theme.key not in MOVED_BUILTINS
            and not theme.variant_alias_for
            and _wants(theme, shop)
        ):
            wants = _wants(theme, shop)
            data = theme.model_dump(mode="json", exclude_none=True)
            if wants.view:
                data["looks"] = {**data.get("looks", {}), "home_view": COMPACT_VIEW}
            if wants.open_list:
                data["tokens"] = {**data.get("tokens", {}), "referral_bonus_fold": "open"}
            themes.append(WebappTheme.model_validate(data))
            result.overridden.append(theme.key)
        else:
            themes.append(theme)
    if not result.moved and themes == list(config.themes):
        return
    data = config.model_dump(mode="json", exclude_none=True)
    data["themes"] = [theme.model_dump(mode="json", exclude_none=True) for theme in themes]
    data["default_theme"] = result.active or config.default_theme
    write_webapp_theme_dir(
        root,
        WebappThemesConfig.model_validate(data),
        expected_generation=read_registry(root).generation,
    )


__all__ = [
    "MOVE_VERSION",
    "MoveResult",
    "PackageError",
    "ShopLook",
    "move_shop_settings",
    "rendered",
]
