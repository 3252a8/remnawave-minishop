"""A theme of the older format moved into the editor: a new theme, the original unchanged.

«Move into the editor» reads an installed theme without ``builder.json`` and makes the
settings of a new theme of the editor:

- ``theme.json``: the tokens of both schemes 1:1, the scheme it opens in, what the
  subscription block shows and how «Bonuses» lists the bonuses (as the screens' settings);
- its style sheet (``migrate_css.py``): the core's tokens it sets on the shell, the
  corners of the core's parts, the type and the buttons become settings; what stays is
  the moved sheet (``migrated.css``), served in ``core.base`` under the parameters, its
  colours and corners equal to a setting written as the setting's custom property;
- the pictures and fonts of the package go along; its script does not (it is listed,
  with what it did and the effect of «Background and effects» like it, if there is one).

Everything that stays is listed for the editor, in plain words, by its section.
"""

from __future__ import annotations

import functools
import json
import re
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

import tinycss2
from pydantic import JsonValue

from config.webapp_themes_models import WebappTheme, resolve_webapp_theme_tokens

from .builder import BUILDER_NAME_LIMIT, ThemeBuilder
from .builder_revisions import (
    BuilderDraft,
    _next_version,
    _store_revision,
    _write_folder,
    discard_draft,
)
from .builder_screens import HOME_SUBSCRIPTION_PARTS
from .compat import read_metadata
from .css import fork_css, local_reference, walk
from .migrate_css import CssMigration, Left, TokenNames, migrate_css
from .migrate_report import MigrationItem, MigrationReport
from .models import BUILTINS, MutationOut, PackageError, PackageMetadata, StrictModel
from .paths import confined, read_json, registry_lock
from .placed import theme_source
from .registry import check_generation, effective_theme, read_registry, write_registry

# Where a token of the subscription block's parts goes in the screens' settings.
_PART_OF_TOKEN = {token: part for part, token in HOME_SUBSCRIPTION_PARTS.items()}
# Tokens the screens' settings give (builder_screens.screen_tokens).
_SCREEN_TOKENS = frozenset({*_PART_OF_TOKEN, "referral_bonus_list", "referral_bonus_fold"})
# Tokens that are not colours of a theme but say what it is.
_NOT_TOKENS = frozenset({"color_scheme", "style_preset"})
# Words of a script's description, by language, that an effect of «Background and
# effects» covers.
_EFFECT_WORDS = Path(__file__).resolve().parents[1] / "defaults" / "theme_effect_words.json"


@functools.cache
def _fall_words() -> re.Pattern[str]:
    words = json.loads(_EFFECT_WORDS.read_text(encoding="utf-8"))
    return re.compile("|".join(re.escape(word) for part in words.values() for word in part), re.I)


class MigrationPlan(StrictModel):
    """The settings and the moved sheet of a new theme of the editor, and the report."""

    name: str
    builder: ThemeBuilder
    migrated_css: str
    report: MigrationReport


def _token_names() -> TokenNames:
    from bot.app.web.webapp.assets_theme import _INITIAL_THEME_TOKEN_CSS_MAP

    return dict(_INITIAL_THEME_TOKEN_CSS_MAP)


def _known_classes() -> Callable[[str], bool]:
    data = read_json(Path(__file__).parent / "contract" / "theme-core-classes.json")
    index = data if isinstance(data, dict) else {}
    classes = frozenset(str(name) for name in index.get("classes", []))
    prefixes = tuple(str(prefix) for prefix in index.get("prefixes", []))
    return lambda name: name in classes or name.startswith(prefixes)


def _scripts(folder: Path) -> str:
    """The text of the package's scripts, for the rules of the parts they make."""
    texts = [
        path.read_text(encoding="utf-8", errors="replace")
        for path in sorted(folder.rglob("*"))
        if path.suffix in {".js", ".mjs"} and path.is_file()
    ]
    return "\n".join(texts)


def _tokens(theme: WebappTheme, scheme: str | None) -> dict[str, str]:
    """The tokens of a scheme as the theme gives them (its own tokens, then the scheme's)."""
    own = theme.tokens.model_dump(exclude_none=True)
    if scheme and scheme in theme.variants:
        own.update(theme.variants[scheme].model_dump(exclude_none=True, exclude_unset=True))
    return {name: str(value) for name, value in own.items() if name not in _NOT_TOKENS}


def _schemes(theme: WebappTheme) -> dict[str, dict[str, str]]:
    default = theme.active_variant or theme.tokens.color_scheme
    names = {default, *theme.variants}
    return {name: _tokens(theme, name) for name in names if name in {"light", "dark"}}


def _rebase(text: str, css_path: str) -> str:
    """The addresses of a sheet that lay in a folder, from the root of the package."""
    if "/" not in css_path:
        return text
    nodes = tinycss2.parse_stylesheet(text)
    walk(nodes, lambda url: local_reference(url, css_path))
    return str(tinycss2.serialize(nodes))


def _left(items: list[Left]) -> list[MigrationItem]:
    return [
        MigrationItem(
            code=item.code,
            section=item.section,
            count=item.count,
            selectors=[selector[:300] for selector in item.selectors[:12]],
            files=item.files[:12],
            name=item.name[:120],
        )
        for item in items
    ]


def plan_migration(root: Path, key: str) -> MigrationPlan:
    """What moving an installed theme of the older format into the editor gives."""
    state = read_registry(root)
    folder, entry = theme_source(root, state, key)
    if entry.source.kind == "builder" or (folder / "builder.json").is_file():
        raise PackageError("theme_already_editable", key, 409)
    # The theme as the shop has it: the owner's changes over the package's own values.
    files = entry.original.model_dump(include={"css_file", "base_css_file", "assets_version"})
    theme = effective_theme(key, entry).model_copy(update=files)
    return plan_folder(folder, theme, entry.metadata, entry.overrides)


def _drawn(
    theme: WebappTheme,
    scheme: str,
    given: dict[str, str],
    moved: CssMigration,
    owner: Mapping[str, JsonValue],
) -> dict[str, str]:
    """The tokens a scheme is drawn with, as the browser reads them: the sheet's, over them
    those of theme.json (a style of the shell itself) and what the sheet calls important."""

    def of(layers: dict[str, dict[str, str]]) -> dict[str, str]:
        return {**layers.get("", {}), **layers.get(scheme, {})}

    sheet = of(moved.tokens)
    if theme.use_primary_accent:
        # Where theme.json gives no accent, the shop's main colour is put in its place.
        sheet.pop("accent", None)
    changed = {name: given[name] for name in _owner_tokens(owner, scheme) if name in given}
    return {**sheet, **given, **of(moved.strong), **changed}


def _core_dark() -> dict[str, str]:
    """The colours of the core's own sheet (``:root`` of base.css): those of the dark scheme."""
    from config.webapp_themes_store import default_webapp_theme_descriptors

    core = WebappTheme.model_validate(default_webapp_theme_descriptors()["dark"])
    return _tokens(core, "dark")


def _owner_tokens(owner: Mapping[str, JsonValue], scheme: str) -> set[str]:
    """The names of the tokens the shop's owner changed, for a scheme."""
    variants = owner.get("variants")
    layers = [owner.get("tokens"), variants.get(scheme) if isinstance(variants, dict) else {}]
    return {
        name
        for layer in layers
        if isinstance(layer, dict)
        for name, value in layer.items()
        if value is not None and name not in _NOT_TOKENS
    }


def plan_folder(
    folder: Path,
    theme: WebappTheme,
    metadata: PackageMetadata,
    owner: Mapping[str, JsonValue] | None = None,
) -> MigrationPlan:
    """The move of a package of the older format, read from its folder; ``owner`` has the
    changes of the shop's owner, already in ``theme``: they win over the theme's sheet."""
    # The class of the key on the shell is in lower case (themeKeyClass), the keys of older
    # folders may be not.
    key = theme.key.lower()
    schemes = _schemes(theme)
    default = theme.active_variant or theme.tokens.color_scheme
    sheet = theme.css_file or ""
    css_path = confined(folder, sheet) if sheet else None
    text = css_path.read_text(encoding="utf-8") if css_path and css_path.is_file() else ""
    effects = metadata.effects
    moved = migrate_css(
        _rebase(text, sheet),
        key,
        _token_names(),
        schemes,
        known=_known_classes(),
        script=_scripts(folder) if effects is not None else "",
    )
    style: dict[str, Any] = dict(moved.style)
    drawn = {name: _drawn(theme, name, schemes[name], moved, owner or {}) for name in schemes}
    if "light" in drawn:
        # A colour the theme leaves out is the sheet's of the core in both schemes, where the
        # light scheme of a theme of the editor has one of its own.
        drawn["light"] = {**_core_dark(), **drawn["light"]}
    # What every scheme names is the theme's, with what differs in the other scheme. A
    # token only one of them names stays its own: the other has the core's value there.
    own = drawn.get(default, {})
    others = [values for name, values in drawn.items() if name != default]
    tokens = {
        name: value
        for name, value in own.items()
        if name in _SCREEN_TOKENS or all(name in values for values in others)
    }
    screens: dict[str, Any] = {}
    if theme.looks and theme.looks.home_view:
        screens["home"] = {"subscription": {"view": theme.looks.home_view}}
    for token, part in _PART_OF_TOKEN.items():
        if token in tokens:
            screens.setdefault("home", {}).setdefault("subscription", {}).setdefault("show", {})
            screens["home"]["subscription"]["show"][part] = tokens.pop(token)
    if "referral_bonus_list" in tokens:
        mode = tokens.pop("referral_bonus_list")
        screens["bonuses"] = {"bonus_list": "collapsed" if mode == "plain" else mode}
    if fold := tokens.pop("referral_bonus_fold", None):
        screens.setdefault("bonuses", {})["folded"] = fold == "folded"
    # The shop's main colour fills the accent only where the theme gives none
    # (merge_primary_accent_into_tokens): the theme's own accent stays its accent.
    style["tokens"] = _valid_tokens(tokens)
    variants: dict[str, Any] = {}
    for name, values in drawn.items():
        differ = {
            token: value
            for token, value in values.items()
            if tokens.get(token) != value and token not in _SCREEN_TOKENS
        }
        tone = resolve_webapp_theme_tokens(theme, name).color_scheme
        if tone != name:
            # A scheme drawn over the core's other tone: the dark one of a dusky «light».
            differ["color_scheme"] = tone
        if differ:
            variants[name] = {"tokens": _valid_tokens(differ)}
    if variants:
        style["variants"] = variants
    if default in {"light", "dark"}:
        style["scheme"] = default
    if not {"light", "dark"} <= set(theme.variants):
        # The cabinet offered no choice of mode with this theme: the new one has one
        # scheme too, the one it opened in.
        named = [name for name in theme.variants if name in {"light", "dark"}]
        only = default if default in {"light", "dark"} else (named[0] if named else "dark")
        style["scheme"] = only
        style["schemes"] = [only]
    builder = ThemeBuilder.model_validate(
        {
            "based_on": "dark",
            "name": _name(theme),
            "style": style,
            "screens": {"cabinet": screens},
            "migrated_css": bool(moved.css.strip()),
        }
    )
    left = _left(moved.left)
    if effects is not None:
        description = _description(effects.description)
        left.insert(
            0,
            MigrationItem(
                code="script",
                section="backdrop",
                count=1,
                description=description[:2000],
                similar_effect=bool(_fall_words().search(description)),
            ),
        )
    taken = sum(moved.moved.values())
    report = MigrationReport(
        moved={name: count for name, count in moved.moved.items() if name != "script"},
        settings=_leaves(builder.model_dump(mode="json", exclude_none=True)["style"])
        + _leaves(builder.model_dump(mode="json", exclude_none=True).get("screens", {})),
        left=left,
        declarations=moved.declarations,
        taken=taken,
        replaced=moved.replaced,
        remaining=moved.remaining,
    )
    return MigrationPlan(name=builder.name, builder=builder, migrated_css=moved.css, report=report)


def _leaves(value: object) -> int:
    """The values a part of the settings sets."""
    if isinstance(value, dict):
        return sum(_leaves(item) for item in value.values())
    return 0 if value in ({}, [], None) else 1


def _valid_tokens(tokens: dict[str, str]) -> dict[str, str]:
    """The tokens the editor's settings accept, each checked on its own."""
    out: dict[str, str] = {}
    for name, value in tokens.items():
        try:
            ThemeBuilder.model_validate({"style": {"tokens": {name: value}}})
        except ValueError:
            continue
        out[name] = value
    return out


def _name(theme: WebappTheme) -> str:
    names = theme.names
    return (names.get("ru") or names.get("en") or theme.key)[:BUILDER_NAME_LIMIT]


def _description(value: dict[str, str] | str | None) -> str:
    if isinstance(value, dict):
        return value.get("ru") or value.get("en") or ""
    return value or ""


def _origin(metadata: PackageMetadata) -> PackageMetadata:
    """The author and the licence of the original; its script is not moved."""
    return metadata.model_copy(update={"effects": None}, deep=True)


def migrate_theme(
    root: Path,
    key: str,
    name: str,
    expected_generation: int,
    bases: dict[str, dict[str, Any]],
    make_key: Callable[[Callable[[str], bool]], str | None],
) -> MutationOut:
    """A new theme of the editor from an installed theme of the older format.

    The original is not changed and stays where it is, active or not; the new theme is
    not activated. Its pictures and fonts go along from revision to revision.
    """
    plan = plan_migration(root, key)
    with registry_lock(root):
        state = read_registry(root)
        check_generation(state, expected_generation)

        def used(candidate: str) -> bool:
            return candidate in state.entries or (root / candidate).exists()

        new_key = make_key(used)
        if new_key is None or new_key in BUILTINS or new_key.startswith("_"):
            raise PackageError("theme_key_unavailable", status=409)
        css = (
            fork_css(plan.migrated_css, key.lower(), new_key, "migrated.css")
            if plan.migrated_css
            else ""
        )
        builder = plan.builder.model_copy(update={"name": name.strip() or plan.name})
        draft = BuilderDraft(builder=builder, migrated_css=css)
        source, original = theme_source(root, state, key)
        origin = _origin(original.metadata)
        entry = _store_revision(root, new_key, draft, bases, _next_version(None), source, origin)
        entry.source.migrated_from = key
        entry.source.migration = plan.report
        moved = effective_theme(key, original)
        entry.overrides = {"default": False, "enabled": True, "use_in_admin": moved.use_in_admin}
        state.removed = [item for item in state.removed if item != new_key]
        state.entries[new_key] = entry
        write_registry(root, state)
        discard_draft(root, new_key)
        return MutationOut(generation=state.generation, keys=[new_key])


def write_folder(
    plan: MigrationPlan,
    source: Path,
    target: Path,
    keys: tuple[str, str],
    bases: dict[str, dict[str, Any]],
) -> None:
    """The package of the moved theme, as the editor's first revision writes it (the CLI):
    the sheet renamed from the original's key to the new one (``keys``)."""
    old, new = keys
    css = fork_css(plan.migrated_css, old, new, "migrated.css") if plan.migrated_css else ""
    draft = BuilderDraft(builder=plan.builder, migrated_css=css)
    _write_folder(target, new, draft, bases, "1.0.0", source, _origin(read_metadata(source)))


__all__ = [
    "MigrationPlan",
    "migrate_theme",
    "package_file",
    "plan_folder",
    "plan_migration",
    "write_folder",
]


def package_file(root: Path, key: str, path: str) -> bytes:
    """A picture or a font of an installed theme's package, by its path in the package."""
    state = read_registry(root)
    folder, _entry = theme_source(root, state, key)
    file = confined(folder, local_reference(path, "migrated.css"))
    if not file.is_file():
        raise PackageError("theme_file_not_found", path, 404)
    return file.read_bytes()
