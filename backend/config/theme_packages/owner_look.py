"""The owner's own colours, fonts and sizes over a theme the editor does not edit.

A theme of somebody else's (an installed package without ``builder.json``, a folder on the
server) stays its author's and keeps its updates. What the owner changes in it lies apart:
in ``overrides`` of an installed package, in ``preferences`` for a folder. The editor's
window «Colours and logo» reads both sides here, so it can say which value is whose and
give the author's back.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Literal

from pydantic import Field, ValidationError

from config.webapp_themes_models import ThemeTokens, WebappTheme

from .builder import BUILDER_FILENAME, is_token_name
from .css import validate_token
from .models import InstalledTheme, MutationOut, MutationRequest, PackageError, StrictModel
from .paths import registry_lock
from .placed import theme_source
from .registry import check_generation, effective_theme, read_registry, write_registry

Scheme = Literal["light", "dark"]
TokenValues = dict[str, str | int]
MAX_OWN_TOKENS = 200


class ThemeLook(StrictModel):
    """Tokens of the whole theme and of each scheme: the scheme's win over the theme's."""

    tokens: TokenValues = Field(default_factory=dict, max_length=MAX_OWN_TOKENS)
    variants: dict[Scheme, TokenValues] = Field(default_factory=dict)


class ThemeLookOut(StrictModel):
    generation: int
    # The schemes the theme has; the first is the one it opens in.
    schemes: list[Scheme]
    author: ThemeLook
    own: ThemeLook


class ThemeLookRequest(MutationRequest):
    own: ThemeLook


def _values(tokens: object) -> TokenValues:
    source = tokens if isinstance(tokens, dict) else {}
    return {
        name: value
        for name, value in source.items()
        if isinstance(value, str | int) and name != "color_scheme"
    }


def _look(tokens: object, variants: object) -> ThemeLook:
    schemes = variants if isinstance(variants, dict) else {}
    return ThemeLook(
        tokens=_values(tokens),
        variants={
            scheme: own
            for scheme in ("light", "dark")
            if (own := _values(schemes.get(scheme))) or scheme in schemes
        },
    )


def _of_the_author(theme: WebappTheme) -> ThemeLook:
    data = theme.model_dump(mode="json", exclude_none=True)
    return _look(data.get("tokens"), data.get("variants"))


def has_look(overrides: dict[str, Any]) -> bool:
    """Whether the owner's changes hold colours, fonts or sizes of their own."""
    look = _look(overrides.get("tokens"), overrides.get("variants"))
    return bool(look.tokens or any(look.variants.values()))


def _third_party(
    root: Path, key: str, *, resetting: bool = False
) -> tuple[InstalledTheme, int, bool]:
    state = read_registry(root)
    folder, entry = theme_source(root, state, key)
    if not resetting and (entry.source.kind == "builder" or (folder / BUILDER_FILENAME).is_file()):
        # «Customize» is the one place of its settings.
        raise PackageError("theme_has_settings", key, 409)
    return entry, state.generation, key in state.entries


def read_look(root: Path, key: str) -> ThemeLookOut:
    entry, generation, _managed = _third_party(root, key)
    theme = effective_theme(key, entry)
    opens: Scheme = theme.active_variant or theme.tokens.color_scheme
    order: tuple[Scheme, ...] = ("dark", "light")
    named = [scheme for scheme in order if scheme in theme.variants and scheme != opens]
    schemes: list[Scheme] = [opens, *named]
    own = _look(entry.overrides.get("tokens"), entry.overrides.get("variants"))
    # A scheme the author's newer version no longer has keeps its values, unseen.
    own.variants = {name: values for name, values in own.variants.items() if values}
    return ThemeLookOut(
        generation=generation, schemes=schemes, author=_of_the_author(entry.original), own=own
    )


def _checked(values: TokenValues, author: TokenValues) -> TokenValues:
    """The values that differ from the author's, each of them safe in the page's style."""
    out: TokenValues = {}
    for name, value in values.items():
        if not is_token_name(name):
            raise PackageError("invalid_theme_token", name)
        if isinstance(value, str):
            validate_token(value)
        if value != author.get(name):
            out[name] = value
    try:
        ThemeTokens.model_validate(out)
    except ValidationError as exc:
        field = exc.errors()[0]["loc"]
        raise PackageError("invalid_theme_token", ".".join(map(str, field))) from exc
    return out


def save_look(root: Path, key: str, request: ThemeLookRequest) -> MutationOut:
    """Keeps the owner's values; the ones left out are the author's again.

    A theme with ``builder.json`` takes only «none»: values set before the author added it.
    """
    with registry_lock(root):
        nothing = not has_look(request.own.model_dump())
        entry, _generation, managed = _third_party(root, key, resetting=nothing)
        state = read_registry(root)
        check_generation(state, request.expected_generation)
        author = _of_the_author(entry.original)
        overrides = {
            name: value
            for name, value in entry.overrides.items()
            if name not in {"tokens", "variants"}
        }
        # The author has no value of the scheme's own: the theme's stands there.
        variants = {
            scheme: checked
            for scheme, values in request.own.variants.items()
            if (checked := _checked(values, author.variants.get(scheme, {})))
        }
        if tokens := _checked(request.own.tokens, author.tokens):
            overrides["tokens"] = dict(tokens)
        if variants:
            overrides["variants"] = {scheme: dict(values) for scheme, values in variants.items()}
        changed = entry.model_copy(update={"overrides": overrides})
        shown = effective_theme(key, changed)
        if managed:
            state.entries[key] = changed
        else:
            files = entry.original.model_dump(
                include={"css_file", "base_css_file", "assets_version"}
            )
            state.preferences[key] = shown.model_copy(update=files)
            state.preference_bases[key] = entry.original
        write_registry(root, state)
        return MutationOut(generation=state.generation, keys=[key])
