"""``builder.json``: a theme described by its settings (theme contract 2).

A theme built from settings names its colours (tokens, as ``theme.json`` does),
the looks the core draws for it and the density and motion of the
shell. The server compiles it into the theme entry the Mini App reads: the
tokens and variants are merged into the entry, the rest goes to ``looks``,
which the Mini App and the first frame turn into attributes of the shell
(``data-look-surface``, ``data-density``, ...). The core draws the looks in the
cascade layer ``core.looks``; a theme with ``builder.json`` is of ``theme_api``
2, so its own style sheet, if any, is served in ``theme.custom``.

Besides the style (colours of both schemes, type, corners, looks, density,
motion, background) it holds the theme's name and description (one string each,
in the admin's language: the editor has one field for each), the built-in theme it
started from (``based_on``) and the settings of the cabinet's screens
(``builder_screens.py``). Every field has a visible effect; the format grows by
additions.
The values mirror ``frontend/src/lib/theme/looks.ts``; ``contract/theme-contract.json``
carries them and ``tests/contracts/test_theme_builder_schema.py`` compares.
The TypeScript type is ``frontend/src/lib/theme/builder.ts``.

The server is strict (unknown fields are an error); the Mini App is lenient
(unknown values fall back to the core's own look).
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from config.webapp_theme_ink import reads_on_main_button
from config.webapp_themes_models import (
    SHELL_FIELDS,
    AnimateValues,
    Haptics,
    LookSurface,
    Motion,
    ThemeLayout,
    ThemeTokens,
)
from config.webapp_themes_style import STYLE_FIELDS

from .builder_background import BuilderBackground, background_fields, merge_compiled
from .builder_composition import INNER_DENSITY, BuilderStyleSpacing
from .builder_effects import EFFECTS_LIMIT, BuilderEffect, effects_entries
from .builder_screens import BuilderScreens, screen_layout, screen_looks, screen_tokens
from .builder_style import (
    BuilderButtons,
    BuilderIcons,
    BuilderMaterial,
    BuilderProgress,
    BuilderShape,
    BuilderType,
    style_files,
    style_looks,
    style_tokens,
)

BUILDER_FILENAME = "builder.json"
BUILDER_SCHEMA_VERSION = 1
BUILDER_THEME_API = 2
MAX_BUILDER_BYTES = 256 * 1024

VariantName = Literal["light", "dark"]
# The built-in themes a theme of the editor starts from.
BuilderBase = Literal["dark", "windows95", "ascii"]
BUILDER_NAME_LIMIT = 60
# As a package's description in one language (PackageMetadata): a copy opens with it.
BUILDER_DESCRIPTION_LIMIT = 500

_CUSTOM_PROPERTY = re.compile(r"^--[a-z][a-z0-9-]{0,63}$")
_TOKEN_NAMES = frozenset(ThemeTokens.model_fields)
# The accent is #rrggbb there, the sizes of the logo go by five.
_ENTRY_FORM = frozenset(
    {"accent", *(name for name in _TOKEN_NAMES if name.startswith("home_logo_"))}
)
TokenValue = str | int


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


def is_token_name(name: str) -> bool:
    """A token of the core or a custom property a theme names itself."""
    return name in _TOKEN_NAMES or bool(_CUSTOM_PROPERTY.fullmatch(name))


def _checked_tokens(value: dict[str, TokenValue]) -> dict[str, TokenValue]:
    unknown = [name for name in value if not is_token_name(name)]
    if unknown:
        raise ValueError(f"unknown tokens: {', '.join(sorted(unknown))}")
    # Each value must be one ThemeTokens accepts (colour of the accent, ranges); these are
    # kept as the theme entry has them, so the editor draws what the cabinet does.
    read = ThemeTokens.model_validate(value)
    return {
        name: (name in _ENTRY_FORM and getattr(read, name)) or given
        for name, given in value.items()
    }


class BuilderLooks(_Strict):
    """A whole look: the parameters lie over it."""

    surface: LookSurface | None = None


class BuilderVariant(_Strict):
    """What differs in one colour scheme."""

    tokens: dict[str, TokenValue] = Field(default_factory=dict, max_length=200)

    _tokens = field_validator("tokens")(_checked_tokens)


class BuilderStyle(_Strict):
    """The style of the theme: everywhere, the cabinet and the windows of plugins."""

    tokens: dict[str, TokenValue] = Field(default_factory=dict, max_length=200)
    type: BuilderType = Field(default_factory=BuilderType)
    shape: BuilderShape = Field(default_factory=BuilderShape)
    looks: BuilderLooks = Field(default_factory=BuilderLooks)
    # The style by parameters (builder_style.py).
    material: BuilderMaterial = Field(default_factory=BuilderMaterial)
    buttons: BuilderButtons = Field(default_factory=BuilderButtons)
    progress: BuilderProgress = Field(default_factory=BuilderProgress)
    icons: BuilderIcons = Field(default_factory=BuilderIcons)
    spacing: BuilderStyleSpacing = Field(default_factory=BuilderStyleSpacing)
    motion: Motion | None = None
    # The purchase windows' haptics and rolling numbers; unset, each template's own.
    haptics: Haptics | None = None
    animate_values: AnimateValues | None = None
    background: BuilderBackground = Field(default_factory=BuilderBackground)
    variants: dict[VariantName, BuilderVariant] = Field(default_factory=dict)
    # The scheme the theme opens in; the customer's own choice stays above it.
    scheme: Literal["light", "dark"] | None = None
    # The schemes the theme has; unset, both. With one, the theme opens in it and the
    # cabinet offers no choice of mode, like a theme of the older format with one scheme.
    schemes: list[Literal["light", "dark"]] | None = Field(default=None, min_length=1, max_length=2)

    _tokens = field_validator("tokens")(_checked_tokens)

    @field_validator("schemes")
    @classmethod
    def _each_once(
        cls, value: list[Literal["light", "dark"]] | None
    ) -> list[Literal["light", "dark"]] | None:
        if value is not None and len(set(value)) != len(value):
            raise ValueError("a scheme is named twice")
        return value

    @property
    def only_scheme(self) -> Literal["light", "dark"] | None:
        """The one scheme of a theme that has one, else None."""
        return self.schemes[0] if self.schemes and len(self.schemes) == 1 else None


class ThemeBuilder(_Strict):
    schema_version: Literal[1] = 1
    theme_api: Literal[2] = 2
    based_on: BuilderBase | None = None
    name: str = Field(default="", max_length=BUILDER_NAME_LIMIT)
    description: str = Field(default="", max_length=BUILDER_DESCRIPTION_LIMIT)
    style: BuilderStyle = Field(default_factory=BuilderStyle)
    screens: BuilderScreens = Field(default_factory=BuilderScreens)
    effects: list[BuilderEffect] = Field(default_factory=list, max_length=EFFECTS_LIMIT)
    # The theme has its own style sheet (style.css of the package, layer theme.custom).
    custom_css: bool = False
    # The sheet of a theme of the older format it was moved from (``migrated.css``),
    # served under the parameters: a changed parameter wins over it.
    migrated_css: bool = False

    @field_validator("name", "description")
    @classmethod
    def _clean_text(cls, value: str) -> str:
        return value.strip()


def package_theme_api(folder: Path, declared: int) -> int:
    """The contract of a package folder: a description of settings makes it ``theme_api`` 2."""
    if (folder / BUILDER_FILENAME).is_file():
        return max(declared, BUILDER_THEME_API)
    return declared


def read_builder(folder: Path) -> ThemeBuilder | None:
    """The ``builder.json`` of a theme folder, or ``None`` when it has none.

    Raises ``ValueError`` for a file that is there but not a valid description.
    """
    path = folder / BUILDER_FILENAME
    if not path.is_file():
        return None
    if path.stat().st_size > MAX_BUILDER_BYTES:
        raise ValueError("builder_too_large")
    return ThemeBuilder.model_validate(json.loads(path.read_text(encoding="utf-8")))


def settings_problem(exc: ValueError) -> str:
    """What is wrong in ``builder.json``, by the place in the file."""
    if not isinstance(exc, ValidationError):
        return f"{BUILDER_FILENAME}: {exc}"[:300]
    problems = [
        f"{'.'.join(str(part) for part in error['loc']) or '(root)'}: {error['msg']}"
        for error in exc.errors(include_url=False, include_input=False)
    ]
    more = f"; and {len(problems) - 3} more" if len(problems) > 3 else ""
    return f"{BUILDER_FILENAME}: {'; '.join(problems[:3])}{more}"[:300]


# Fields of the entry the settings give besides tokens, variants, looks and layout.
COMPILED_EXTRAS = ("background_media", "effects", "font_files", "icon_files")


# What the colours give the sheets besides the tokens: the text of the main button, and the
# accent for the captions of Windows 95 and ASCII. A theme that names one keeps its own:
# ``initial``, as the move of a shop's settings writes it, leaves the look as it was.
BUTTON_TEXT = "--theme-button-text"
OWN_ACCENT = "--theme-accent"


def _ink(bag: dict[str, Any], builder: ThemeBuilder) -> None:
    """The text of the main button: the core writes on it in white in the light scheme, Windows
    95 in both. The text over the accent the theme names takes its place, on the button as it
    is, where it reads. A theme moved from the older format, or that is a base itself, has the
    button of its own sheet."""
    ink = bag.get("accent_contrast")
    if not ink or not builder.based_on or builder.migrated_css or BUTTON_TEXT in bag:
        return
    accent = bag.get("accent") or builder.style.tokens.get("accent")
    if reads_on_main_button(ink, accent, builder.based_on):
        bag[BUTTON_TEXT] = ink


def compiled_fields(builder: ThemeBuilder) -> dict[str, Any]:
    """The fields of the theme entry the description gives: tokens, variants and looks."""
    style = builder.style
    # The style's own fields named as a shell setting (density, motion, …); the style by
    # parameters is compiled by style_looks() below.
    shell = style.model_dump(include=set(SHELL_FIELDS) - set(STYLE_FIELDS), exclude_none=True)
    looks = {
        **style.looks.model_dump(exclude_none=True),
        **shell,
        **style_looks(
            style.shape, style.material, style.buttons, style.progress, style.icons, style.type
        ),
        **screen_looks(builder.screens),
    }
    if style.spacing.inner is not None:
        looks["density"] = INNER_DENSITY[style.spacing.inner]
    tokens: dict[str, Any] = dict(style.tokens)
    tokens.update(
        style_tokens(style.shape, style.material, style.buttons, style.progress, style.icons)
    )
    _ink(tokens, builder)
    tokens.update(screen_tokens(builder.screens))
    out: dict[str, Any] = {"tokens": tokens, "looks": looks}
    if layout := screen_layout(builder.screens, style.spacing):
        out["layout"] = layout
    if style.variants:
        out["variants"] = {name: dict(variant.tokens) for name, variant in style.variants.items()}
        for bag in out["variants"].values():
            _ink(bag, builder)
    merge_compiled(out, background_fields(style.background, style.material.kind))
    merge_compiled(out, {"effects": effects_entries(builder.effects)})
    merge_compiled(out, style_files(style.icons, style.type))
    return out


def apply_builder(descriptor: dict[str, Any], builder: ThemeBuilder) -> dict[str, Any]:
    """``theme.json`` with the description compiled in.

    The description is the base; what the descriptor sets on top of it wins (the
    owner's edits written into ``theme.json``). Variants named by either are kept.
    """
    fields = compiled_fields(builder)
    data = dict(descriptor)
    own_tokens = data.get("tokens") if isinstance(data.get("tokens"), dict) else {}
    data["tokens"] = {**fields["tokens"], **(own_tokens or {})}
    own_variants = data.get("variants") if isinstance(data.get("variants"), dict) else {}
    variants: dict[str, Any] = {}
    # The descriptor's order first, then the variants only the settings name.
    for name in dict.fromkeys([*(own_variants or {}), *fields.get("variants", {})]):
        own = (own_variants or {}).get(name)
        variants[name] = {
            **fields.get("variants", {}).get(name, {}),
            **(own if isinstance(own, dict) else {}),
        }
    if variants:
        data["variants"] = variants
    own_looks = data.get("looks") if isinstance(data.get("looks"), dict) else {}
    data["looks"] = {**fields["looks"], **(own_looks or {})}
    if "layout" in fields and not isinstance(data.get("layout"), dict):
        data["layout"] = fields["layout"]
    for extra in COMPILED_EXTRAS:
        if extra in fields and extra not in data:
            data[extra] = fields[extra]
    if only := builder.style.only_scheme:
        # One scheme: the cabinet offers no choice of mode, and the theme opens in it.
        data["variants"] = {only: dict(variants.get(only, {}))}
        data["active_variant"] = only
    # The look is drawn by the core; a style sheet of the theme is its own CSS.
    return data


def without_builder_values(descriptor: dict[str, Any], builder: ThemeBuilder) -> dict[str, Any]:
    """``theme.json`` to write next to ``builder.json``: only what differs from it.

    The catalogue is written back whole when the owner saves it; values that came
    from the description stay out, so a newer description of the core still
    reaches the shop.
    """
    fields = compiled_fields(builder)
    data = dict(descriptor)

    def strip(own: Any, base: dict[str, Any]) -> dict[str, Any]:
        if not isinstance(own, dict):
            return {}
        return {key: value for key, value in own.items() if base.get(key) != value}

    tokens = strip(data.get("tokens"), fields["tokens"])
    data["tokens"] = tokens
    if isinstance(data.get("variants"), dict):
        variants = {
            name: strip(value, fields.get("variants", {}).get(name, {}))
            for name, value in data["variants"].items()
        }
        data["variants"] = variants
    for extra in COMPILED_EXTRAS:
        if data.get(extra) == fields.get(extra):
            data.pop(extra, None)
    # The same layout, written with or without its defaults, came from the settings.
    if ThemeLayout.lenient(data.get("layout")) == ThemeLayout.lenient(fields.get("layout")):
        data.pop("layout", None)
    looks = strip(data.get("looks"), fields["looks"])
    if looks:
        data["looks"] = looks
    else:
        data.pop("looks", None)
    return data
