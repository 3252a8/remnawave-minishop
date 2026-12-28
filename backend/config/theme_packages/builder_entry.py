"""The entry of a theme with settings: ``builder.json`` over the built-in theme it names.

The editor's package describes a theme by what differs from a built-in one
(``based_on``), so its ``theme.json`` may be as short as the key, the names and the
style sheet: everything else is compiled here, the same for a revision of the editor,
an installed ZIP and a folder put on the server. What ``theme.json`` does set wins
over the settings; ``overridden_settings`` names the settings it hides.
"""

from __future__ import annotations

import copy
from typing import Any

from config.webapp_theme_ink import shop_accent_ink
from config.webapp_themes_models import WebappTheme

from .builder import (
    BUILDER_NAME_LIMIT,
    BUTTON_TEXT,
    COMPILED_EXTRAS,
    OWN_ACCENT,
    ThemeBuilder,
    apply_builder,
    compiled_fields,
    without_builder_values,
)

STYLE_FILE = "style.css"
# The sheet of a theme of the older format moved into the editor (migrate.py).
MIGRATED_SHEET = "migrated.css"
# The languages the admin is written in: the one name is written for each.
NAME_LANGUAGES = ("ru", "en")
# What a package of the editor always says itself.
_DESCRIPTOR_FIELDS = frozenset({"key", "names", "css_file", "base_css_file"})


def _mapping(value: Any) -> dict[str, Any]:
    return dict(value) if isinstance(value, dict) else {}


# The bases whose sheet draws the main button and the captions in a colour of its own.
_WHOLE_BASES = ("windows95", "ascii")


def _ink_over_own_accent(entry: dict[str, Any], builder: ThemeBuilder) -> None:
    """The text over an accent of the theme's own. The base's was made for its own accent:
    where it does not read on the new one, and the theme names none, the better of dark and
    white takes its place in that scheme. Windows 95 and ASCII take the accent for their main
    button and captions too (``--theme-accent``), with this text over it."""
    style = builder.style
    if not builder.based_on or builder.migrated_css:
        return
    own: dict[str, dict[str, Any]] = {
        name: dict(variant.tokens) for name, variant in style.variants.items()
    }
    tokens = _mapping(entry.get("tokens"))
    opens = style.scheme or entry.get("active_variant") or tokens.get("color_scheme") or "dark"
    variants = _mapping(entry.get("variants"))
    for name, value in variants.items():
        named = own.get(name, {})
        bag = _mapping(value)
        # An accent set for the scheme the theme opens in is the other's too, unless the base
        # gives that one its own.
        accent = named.get("accent") or style.tokens.get("accent")
        if not accent and not bag.get("accent"):
            accent = own.get(str(opens), {}).get("accent")
            if accent:
                # Said here, it stays whichever scheme the shop opens the theme in later.
                bag["accent"] = accent
        if not accent:
            if any(named.get("accent") for named in own.values()):
                # The other scheme's alone (theme_scheme_tokens): this one keeps what it had.
                bag[OWN_ACCENT] = "initial"
                variants[name] = bag
            continue
        chosen = named.get("accent_contrast") or style.tokens.get("accent_contrast")
        contrast = chosen or bag.get("accent_contrast") or tokens.get("accent_contrast")
        ink = "" if chosen else shop_accent_ink(accent, contrast)
        if ink:
            bag["accent_contrast"] = ink
        if builder.based_on in _WHOLE_BASES and OWN_ACCENT not in {**tokens, **bag}:
            bag.update({OWN_ACCENT: accent, BUTTON_TEXT: ink or contrast})
        variants[name] = bag
    if variants:
        entry["variants"] = variants


def compiled_theme(
    key: str, builder: ThemeBuilder, bases: dict[str, dict[str, Any]]
) -> dict[str, Any]:
    """``theme.json`` of a revision: the base entry with the settings over it.

    The settings win over the base (the reverse of a package's own ``theme.json``
    over its ``builder.json``), so the result is what the editor showed.
    """
    base_key = builder.based_on or "dark"
    base = copy.deepcopy(bases.get(base_key) or {})
    for field in (
        "css_file",
        "base_css_file",
        "assets_version",
        "hidden",
        "variant_alias_for",
        "css_variables",
    ):
        base.pop(field, None)
    base.pop("css_variables_by_variant", None)
    fields = compiled_fields(builder)
    base["tokens"] = {**_mapping(base.get("tokens")), **fields["tokens"]}
    # The layers, weakest first: the base, its scheme, the theme, the theme's scheme. A
    # token the theme sets for both schemes is no longer the base scheme's.
    variants = {
        name: {
            token: value
            for token, value in _mapping(variant).items()
            if token not in fields["tokens"]
        }
        for name, variant in _mapping(base.get("variants")).items()
    }
    for name, changed in fields.get("variants", {}).items():
        variants[name] = {**_mapping(variants.get(name)), **changed}
    # A colour one scheme changes and the other leaves to the theme is said in the other: the
    # cabinet lays a scheme over the one the shop opens the theme in («Open in …»).
    named = {token for tokens in variants.values() for token in tokens}
    for tokens in variants.values():
        for token, value in fields["tokens"].items():
            if token in named:
                tokens.setdefault(token, value)
    if variants:
        base["variants"] = variants
    _ink_over_own_accent(base, builder)
    base["looks"] = {**_mapping(base.get("looks")), **fields["looks"]}
    if "layout" in fields:
        base["layout"] = fields["layout"]
    else:
        base.pop("layout", None)
    for extra in COMPILED_EXTRAS:
        base.pop(extra, None)
        if extra in fields:
            base[extra] = fields[extra]
    name = builder.name or key
    base["names"] = dict.fromkeys(NAME_LANGUAGES, name)
    base.update({"key": key, "enabled": True, "default": False})
    # An accent of the theme's own: the shop's main colour no longer replaces it.
    variants_set = (variant.tokens for variant in builder.style.variants.values())
    if any("accent" in tokens for tokens in (builder.style.tokens, *variants_set)):
        base["use_primary_accent"] = False
    if builder.custom_css:
        base["css_file"] = STYLE_FILE
    if builder.migrated_css:
        base["base_css_file"] = MIGRATED_SHEET
    if builder.style.scheme:
        base["active_variant"] = builder.style.scheme
    if only := builder.style.only_scheme:
        # One scheme: the other one of the base goes, so the cabinet offers no choice.
        base["variants"] = {only: _mapping(_mapping(base.get("variants")).get(only))}
        base["active_variant"] = only
    return base


def _bases() -> dict[str, dict[str, Any]]:
    # The store reads folders through this module.
    from config.webapp_themes_store import default_webapp_theme_descriptors

    return default_webapp_theme_descriptors()


def theme_entry(descriptor: dict[str, Any], builder: ThemeBuilder) -> dict[str, Any]:
    """``theme.json`` with the settings, and the built-in theme they start from, under it."""
    if builder.based_on is None:
        return apply_builder(descriptor, builder)
    compiled = compiled_theme(str(descriptor.get("key") or ""), builder, _bases())
    given = {name: value for name, value in descriptor.items() if value is not None}
    data = {**compiled, **given}
    own_tokens = _mapping(given.get("tokens"))
    data["tokens"] = {**compiled["tokens"], **own_tokens}
    data["looks"] = {**compiled["looks"], **_mapping(given.get("looks"))}
    own_variants = _mapping(given.get("variants"))
    settings: dict[str, dict[str, Any]] = {
        name: dict(variant.tokens) for name, variant in builder.style.variants.items()
    }
    schemes = _mapping(compiled.get("variants"))
    # A theme.json that names its schemes keeps them: a scheme of the base is not added.
    names = dict.fromkeys([*own_variants, *settings]) if own_variants else schemes
    data["variants"] = {
        name: {
            **{
                token: value
                for token, value in _mapping(schemes.get(name)).items()
                # As in compiled_theme: a token set for both schemes is not the base's.
                if token not in own_tokens or token in settings.get(name, {})
            },
            **_mapping(own_variants.get(name)),
        }
        for name in names
    }
    if only := builder.style.only_scheme:
        data["variants"] = {only: _mapping(data["variants"].get(only))}
        data["active_variant"] = only
    return data


def short_descriptor(data: dict[str, Any], builder: ThemeBuilder) -> dict[str, Any]:
    """The ``theme.json`` to write beside ``builder.json``: only what the settings and
    their built-in theme do not already say, so an edit of ``builder.json`` shows."""
    if builder.based_on is None:
        return without_builder_values(data, builder)
    compiled = WebappTheme.model_validate(
        compiled_theme(str(data.get("key") or ""), builder, _bases())
    ).model_dump(mode="json", exclude_none=True)
    kept = without_builder_values(data, builder)
    out: dict[str, Any] = {}
    over = _over_schemes(data, compiled, builder)
    for name, value in kept.items():
        base = compiled.get(name)
        if name in _DESCRIPTOR_FIELDS:
            if value is not None:
                out[name] = value
        elif name == "variants":
            schemes = {
                scheme: {
                    **_differing(tokens, _mapping(base).get(scheme)),
                    **over.get(scheme, {}),
                }
                for scheme, tokens in _mapping(value).items()
            }
            if any(schemes.values()) or set(schemes) != set(_mapping(base)):
                out[name] = schemes
        elif name in {"tokens", "looks"}:
            differing = _differing(value, base)
            if name == "tokens":
                differing.update(over.get("", {}))
            if differing:
                out[name] = differing
        elif value is not None and value != base:
            out[name] = value
    return out


def _over_schemes(
    data: dict[str, Any], compiled: dict[str, Any], builder: ThemeBuilder
) -> dict[str, dict[str, Any]]:
    """What ``theme.json`` must say though the settings give the same value: a token it sets
    for the whole theme ("") puts the schemes of the base out (``theme_entry``), so the one
    that did stays, and so does the value a scheme has beside such a token."""
    own, base = _mapping(data.get("tokens")), _mapping(compiled.get("tokens"))
    schemes = _mapping(data.get("variants"))
    given = _mapping(compiled.get("variants"))
    whole = {
        name: value
        for name, value in own.items()
        if value != base.get(name)
        or any(
            name in _mapping(given.get(scheme)) and name not in _mapping(tokens)
            for scheme, tokens in schemes.items()
        )
    }
    out = {"": whole}
    settings_of = {str(scheme): item.tokens for scheme, item in builder.style.variants.items()}
    for scheme, tokens in schemes.items():
        settings = settings_of.get(scheme, {})
        out[scheme] = {
            name: value
            for name, value in _mapping(tokens).items()
            if name in whole and name not in settings and value is not None
        }
    return out


def starting_builder(data: dict[str, Any]) -> ThemeBuilder:
    """``builder.json`` for a copy of the default theme, the built-in one that has none.

    Its settings are those of a new theme of the editor; the colours a shop changed in it
    become the copy's own, so the editor shows them instead of theme.json hiding them.
    """
    names = _mapping(data.get("names"))
    name = str(names.get("ru") or names.get("en") or data.get("key") or "")[:BUILDER_NAME_LIMIT]
    plain = ThemeBuilder.model_validate({"based_on": "dark", "name": name})
    changed = short_descriptor(data, plain)
    schemes = {
        scheme: {"tokens": own}
        for scheme, tokens in _mapping(changed.get("variants")).items()
        if (own := {name: value for name, value in tokens.items() if name != "color_scheme"})
    }
    style = {"tokens": _mapping(changed.get("tokens")), "variants": schemes}
    style["tokens"].pop("color_scheme", None)
    try:
        return ThemeBuilder.model_validate({"based_on": "dark", "name": name, "style": style})
    except ValueError:
        # A value the settings do not take stays where it was, in theme.json.
        return plain


def _differing(value: Any, base: Any) -> dict[str, Any]:
    known = _mapping(base)
    return {name: item for name, item in _mapping(value).items() if known.get(name) != item}


def overridden_settings(descriptor: dict[str, Any], builder: ThemeBuilder) -> list[str]:
    """The settings of ``builder.json`` that a value of ``theme.json`` hides."""
    fields = compiled_fields(builder)
    out: list[str] = []

    def compare(own: Any, settings: Any, prefix: str) -> None:
        values = _mapping(own)
        out.extend(
            prefix + name
            for name, value in _mapping(settings).items()
            if values.get(name) is not None and values[name] != value
        )

    compare(descriptor.get("tokens"), fields["tokens"], "")
    compare(descriptor.get("looks"), fields["looks"], "looks.")
    for scheme, tokens in fields.get("variants", {}).items():
        compare(_mapping(descriptor.get("variants")).get(scheme), tokens, f"{scheme}.")
    for name in ("layout", *COMPILED_EXTRAS):
        given: dict[str, Any] = {"tokens": {}, name: descriptor.get(name)}
        if given[name] and name in fields and name in without_builder_values(given, builder):
            out.append(name)
    return out
