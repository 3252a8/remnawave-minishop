"""The style sheet of a theme of the older format, moved into the editor (``migrate.py``).

What lies on the editor's settings leaves the sheet: the custom properties of the core's
tokens set on the shell become the tokens of their scheme, the corners, the type and the
buttons of the core's parts become parameters. What stays keeps its look, and a colour or
corner equal to a token is written as that token (``#0b0f14`` → ``var(--bg)``), so a
change of the setting reaches it too. The sheet left is served in ``core.base``, under the
parameters (``builder_revisions.py``): a parameter the owner changes wins over it.

Every rule left is counted by the section of the editor it belongs to, in plain words for
the list «not moved» of the editor.
"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from typing import Any

import tinycss2
from tinycss2 import ast

from .migrate_report import LeftCode
from .migrate_scope import SCHEME_CLASSES, Scope, color_key, is_page, scope_of

SCHEME_CLASS_NAMES = tuple(SCHEME_CLASSES)

# The core's tokens as custom properties (bot/app/web/webapp/assets_theme.py) — given by
# the caller, so this module stays free of the web layer.
TokenNames = dict[str, str]

# The groups of properties a colour of a token is read for, the tokens tried first.
_TEXT_PROPERTIES = frozenset(
    {"color", "fill", "stroke", "caret-color", "-webkit-text-fill-color", "text-decoration-color"}
)
_BORDER_PROPERTIES = re.compile(r"^(border|outline)")
_TEXT_TOKENS = ("text", "muted", "dim", "accent_contrast", "accent")
_SURFACE_TOKENS = ("bg", "panel", "panel_2", "panel_3", "surface_muted", "nav_bg", "rail_bg")
_BORDER_TOKENS = ("border", "border_strong", "accent")

# The core's fonts by the names a style sheet writes (webapp_themes_style.THEME_FONT_IDS).
FONT_IDS = {
    "inter": "inter",
    "onest": "onest",
    "manrope": "manrope",
    "nunito": "nunito",
    "unbounded": "unbounded",
    "ibm plex sans": "plex",
}

# The section of the editor a rule left belongs to, by the classes of its selector.
SECTIONS: tuple[tuple[str, str], ...] = (
    ("home", r"\.(home|subscription|traffic|trial|hero|banner|offer|action-stack|server-status)"),
    ("nav", r"\.(bottom-nav|nav-|rail|app-header|tab-)"),
    ("devices", r"\.(device|hwid)"),
    ("bonuses", r"\.(invite|referral|bonus|gift|promo)"),
    ("support", r"\.(support|ticket)"),
    ("settings", r"\.(settings|security|notification|payment-history)"),
    ("dialogs", r"(\.dialog|\.app-toast|\.sheet|> \.dialog)"),
    ("checkout", r"\.(checkout|method-card|period-card|tariff|plan-|addon|total-card)"),
    ("install", r"\.install"),
)


@dataclass
class Left:
    """A kind of what stays in the sheet, in the editor's section, with its rules."""

    code: LeftCode
    section: str
    count: int = 0
    selectors: list[str] = field(default_factory=list)
    # A file of the package an action of the owner can move (a picture, a font).
    files: list[str] = field(default_factory=list)
    name: str = ""


@dataclass
class CssMigration:
    css: str
    # Tokens by scheme: "" — both, "light", "dark".
    tokens: dict[str, dict[str, str]]
    # Those of them written with !important: they win over the tokens of theme.json too.
    strong: dict[str, dict[str, str]]
    # Parameters of `style` the sheet gave (builder_style.py).
    style: dict[str, Any]
    moved: Counter[str]
    left: list[Left]
    declarations: int
    replaced: int
    remaining: int


@dataclass
class _Context:
    key: str
    names: TokenNames
    # The theme's tokens by scheme ("light", "dark"): name → value.
    values: dict[str, dict[str, str]]
    # A class of the core (theme-core-classes.json); the others are the theme's script's.
    known: Callable[[str], bool] = lambda _name: True
    # The package's script is not moved: rules only its nodes match go with it.
    # The package's scripts: rules of the parts only they make go with them.
    script: str = ""
    made: frozenset[str] = frozenset()
    stems: tuple[str, ...] = ()
    # The families the sheet brings itself (@font-face with a file of the package).
    own_fonts: frozenset[str] = frozenset()
    # Custom properties the page's background is written with (`--wall: url(img/sky.webp)`).
    page_pictures: frozenset[str] = frozenset()
    # The corners of the core's parts by role, the most common of the sheet.
    tokens: dict[str, dict[str, str]] = field(default_factory=dict)
    strong: dict[str, dict[str, str]] = field(default_factory=dict)
    style: dict[str, Any] = field(default_factory=dict)
    moved: Counter[str] = field(default_factory=Counter)
    left: dict[tuple[str, str], Left] = field(default_factory=dict)
    declarations: int = 0
    replaced: int = 0
    remaining: int = 0

    def leave(self, code: LeftCode, section: str, selector: str = "", name: str = "") -> Left:
        item = self.left.setdefault((code, section + name), Left(code, section, name=name))
        item.count += 1
        if selector and len(item.selectors) < 12 and selector not in item.selectors:
            item.selectors.append(selector)
        return item


def _serialize(nodes: list[Any]) -> str:
    return str(tinycss2.serialize(nodes)).strip()


def _declaration_text(node: ast.Declaration, value: str | None = None) -> str:
    text = value if value is not None else _serialize(node.value)
    return f"{node.name}: {text}{' !important' if node.important else ''};"


# Colours ----------------------------------------------------------------------------


def _token_colors(context: _Context, scheme: str | None) -> dict[Any, list[str]]:
    """The tokens of a scheme by colour; with no scheme, those both schemes agree on."""
    schemes = [scheme] if scheme else list(context.values)
    out: dict[Any, list[str]] = {}
    for name in context.names:
        values = {color_key(str(context.values.get(item, {}).get(name, ""))) for item in schemes}
        if len(values) == 1 and (color := values.pop()) is not None:
            out.setdefault(color, []).append(name)
    return out


def _parsed(text: str) -> Any:
    return tinycss2.parse_one_component_value(text)


def _preferred(candidates: list[str], prop: str) -> str | None:
    if len(candidates) == 1:
        return candidates[0]
    if prop in _TEXT_PROPERTIES:
        order: tuple[str, ...] = _TEXT_TOKENS
    elif _BORDER_PROPERTIES.match(prop):
        order = _BORDER_TOKENS
    elif prop.startswith("background") or prop == "box-shadow":
        order = _SURFACE_TOKENS
    else:
        return None
    return next((name for name in order if name in candidates), None)


def _rewrite_colors(
    nodes: list[Any], colors: dict[Any, list[str]], context: _Context, prop: str
) -> bool:
    """Colours equal to a token written as the token; True when one was."""
    changed = False
    for index, node in enumerate(nodes):
        text = ""
        if isinstance(node, ast.HashToken):
            text = "#" + str(node.value)
        elif isinstance(node, ast.FunctionBlock) and node.lower_name in {"rgb", "rgba"}:
            text = _serialize([node])
        elif isinstance(node, ast.FunctionBlock):
            changed = _rewrite_colors(node.arguments, colors, context, prop) or changed
            continue
        if not text:
            continue
        color = color_key(text)
        if color is None:
            continue
        name = _preferred(colors.get(color, []), prop)
        if name:
            nodes[index] = ast.FunctionBlock(
                0, 0, "var", [ast.IdentToken(0, 0, context.names[name])]
            )
            changed = True
            continue
        # The same colour less opaque: a share of the token (an accent's tint follows it).
        solid = (color[0], color[1], color[2], 1.0)
        name = _preferred(colors.get(solid, []), prop)
        if name and color[3] < 1:
            share = round(color[3] * 100)
            nodes[index] = _parsed(
                f"color-mix(in srgb, var({context.names[name]}) {share}%, transparent)"
            )
            changed = True
    return changed


# Rules ------------------------------------------------------------------------------


def _token_values(context: _Context, scheme: str | None, name: str) -> set[str]:
    """The values a token has in a scheme (either scheme without one), as given or moved."""
    out: set[str] = set()
    for item in [scheme] if scheme else list(context.values):
        given = context.values.get(item, {}).get(name)
        moved = context.tokens.get(item, {}).get(name, context.tokens.get("", {}).get(name))
        out.add(str(given or moved or ""))
    return out - {""}


def split_selectors(prelude: str) -> list[str]:
    """The selectors of a list, the commas inside `:is(...)` and the like left alone."""
    out: list[str] = []
    depth = 0
    start = 0
    for index, char in enumerate(prelude):
        if char in "([":
            depth += 1
        elif char in ")]":
            depth = max(0, depth - 1)
        elif char == "," and depth == 0:
            out.append(prelude[start:index].strip())
            start = index + 1
    out.append(prelude[start:].strip())
    return [part for part in out if part]


def _section(selector: str) -> str:
    for name, pattern in SECTIONS:
        if re.search(pattern, selector):
            return name
    return "general"


# Tokens the core loads a font from Google for, by the first family they name.
_FONT_TOKENS = frozenset({"font_sans", "font_logo", "font_mono"})


def _first_family(value: str) -> str:
    return value.split(",")[0].strip().strip("'\"").lower()


def _font_id(context: _Context, value: str) -> str | None:
    """A font of the core; one the sheet brings itself stays the sheet's: as a setting it
    would be asked from Google, though the file lies in the theme."""
    first = _first_family(value)
    return None if first in context.own_fonts else FONT_IDS.get(first)


def _set(target: dict[str, Any], path: str, value: Any) -> None:
    keys = path.split(".")
    node = target
    for key in keys[:-1]:
        node = node.setdefault(key, {})
    node[keys[-1]] = value


_NEGATED = re.compile(r":not\((?:[^()]|\([^()]*\))*\)")
_LITERAL = re.compile(r"""(["'`])((?:\\.|(?!\1)[^\\])*)\1""")
_QUERIED = re.compile(r"""\.(?:contains|matches|closest)\(\s*(["'`])([^"'`]*)\1""")
_CLASS_WORD = re.compile(r"[a-z][a-z0-9_]*(?:-[a-z0-9_]+)*-?")


def script_classes(script: str) -> tuple[frozenset[str], tuple[str, ...]]:
    """The classes a script sets: words of its strings (`el("div", "lb-title")`,
    `className = "x y"`), not the ones it only looks for (`.contains("x")`, `".x"`), and
    the stems it builds names from (`` `lb-tier-${n}` ``)."""
    queried = {word for _quote, text in _QUERIED.findall(script) for word in text.split()}
    made: set[str] = set()
    stems: set[str] = set()
    for _quote, text in _LITERAL.findall(script):
        for word in text.split():
            built = "${" in word
            word = word.split("${", 1)[0]
            if not _CLASS_WORD.fullmatch(word) or word in queried:
                continue
            if built and word.endswith("-"):
                stems.add(word)
            elif not built:
                made.add(word)
    return frozenset(made), tuple(sorted(stem for stem in stems if len(stem) >= 4))


def _in_script(context: _Context, name: str) -> bool:
    """A class the package's script makes and the core does not have."""
    if context.known(name):
        return False
    return (
        name in context.made or name.startswith(context.stems)
        if context.stems
        else (name in context.made)
    )


def _script_only(context: _Context, selectors: list[str], scopes: list[Scope]) -> bool:
    """Every selector needs a class only the theme's script sets: it goes with the script."""
    if not context.script:
        return False
    own = {f"theme-key-{context.key}", *SCHEME_CLASS_NAMES}
    for selector, _scope in zip(selectors, scopes, strict=True):
        # `html:not(.lb-js) …` is what holds without the script: it stays.
        present = _NEGATED.sub("", selector)
        classes = [name for name in re.findall(r"\.([\w-]+)", present) if name not in own]
        if not any(_in_script(context, name) for name in classes):
            return False
    return True


def _token_of(context: _Context, prop: str, value: str) -> str | None:
    """The token of the core a custom property of the shell is, when a setting can hold it.

    A value built from the theme's own properties can: they stay in the sheet, on the same
    element. The logo's sizes are numbers of another measure in the settings.
    """
    name = next((key for key, css in context.names.items() if css == prop), None)
    if name is None or name.startswith("home_logo") or "url(" in value or "<" in value:
        return None
    if name in _FONT_TOKENS and _first_family(value) in context.own_fonts:
        return None
    return name


def _move(context: _Context, scopes: list[Scope], node: ast.Declaration) -> bool:
    """A declaration of a core's part that lies on a parameter: moved, or False."""
    scope = scopes[0]
    if any(item.portal or not item.plain or item.rest != scope.rest for item in scopes):
        return False
    prop = node.lower_name
    value = _serialize(node.value)
    rest = scope.rest
    shell = rest in {"", ".app-shell"}
    # The core's tokens set on the shell: the tokens of the theme, in the scheme the rule
    # is for. Left in the sheet, they would lie under the settings of both schemes.
    if shell and prop.startswith("--"):
        name = _token_of(context, prop, value)
        if name is None:
            return False
        for scheme in {item.scheme or "" for item in scopes}:
            layer = context.strong if node.important else context.tokens
            layer.setdefault(scheme, {})[name] = (
                value.strip("\"'") if name == "separator" else value
            )
        context.moved["tokens"] += 1
        return True
    if any(item.scheme for item in scopes):
        return False
    if shell and prop == "font-family" and (font := _font_id(context, value)):
        _set(context.style, "type.ui", font)
        context.moved["type"] += 1
        return True
    if (
        rest in {"h1", "h1, h2", "h2"}
        and prop == "font-family"
        and (font := _font_id(context, value))
    ):
        _set(context.style, "type.display", font)
        context.moved["type"] += 1
        return True
    # The corners stay: «Corners» set every part of a role from theme.style, over the
    # corners of its own the sheet gives a part; they stay the core's until the owner
    # sets them.
    # The buttons of `.btn` stay: «Button height» and «Capitals» set every button of the
    # core (the purchase's own taller ones too, where the sheet's rule gave way to them)
    # and the capitals come with their own letter spacing.
    return False


def _named_in(script: str, state: str) -> bool:
    """A class or an attribute of the shell the package's script names, so may set."""
    if state in script:
        return True
    head, *words = state.removeprefix("data-").split("-")
    return state.startswith("data-") and f"dataset.{head}{''.join(map(str.title, words))}" in script


# A file of the package in `url()`: no address with a scheme, no `#id` of an SVG.
_FILE = re.compile(r"url\(\s*['\"]?(?!#|/|[a-z][a-z0-9+.-]*:)([^'\")]+)", re.I)
_PICTURE = re.compile(r"url\(\s*['\"]?(?!#)", re.I)
_BACKGROUND = frozenset({"background", "background-image"})


def _left_kind(
    context: _Context, scope: Scope, selector: str, node: ast.Declaration, page: bool
) -> None:
    prop = node.lower_name
    value = _serialize(node.value)
    section = "general" if scope.rest in {"", ".app-shell", "body"} else _section(selector)
    if not scope.scoped:
        context.leave("unscoped", "general", selector)
    elif any(_named_in(context.script, name) for name in scope.states):
        context.leave("script_state", section, selector)
    elif (
        page
        and _PICTURE.search(value)
        and (prop in _BACKGROUND or node.name in context.page_pictures)
    ):
        # Only what lies behind the screens can become the editor's background.
        item = context.leave("background_image", "general", selector)
        item.files.extend(path for path in _FILE.findall(value) if path not in item.files)
    elif _PICTURE.search(value):
        context.leave("element_picture", "general" if page else _section(selector), selector)
    elif "gradient(" in value and prop.startswith("background"):
        context.leave("gradient", section, selector)
    elif prop in {"animation", "animation-name", "transition"}:
        context.leave("motion", section, selector)
    else:
        context.leave("rules", section, selector)


def _rule(context: _Context, node: ast.QualifiedRule, top: bool) -> str:
    prelude = _serialize(node.prelude)
    selectors = split_selectors(prelude)
    scopes = [scope_of(part, context.key) for part in selectors]
    # A rule of one selector is read as one scope; of a list, only the shell in several
    # schemes and the headings move.
    scope = scopes[0] if len(scopes) == 1 else Scope(scoped=all(s.scoped for s in scopes))
    movable = scopes
    if len(scopes) > 1 and all(s.plain and not s.portal and not s.scheme for s in scopes):
        rests = ", ".join(s.rest for s in scopes)
        if rests in {"h1, h2"}:
            scope = Scope(True, rest=rests)
            movable = [scope]
    if _script_only(context, selectors, scopes):
        count = len(tinycss2.parse_declaration_list(node.content, True, True))
        context.declarations += count
        context.leave("script_only", _section(prelude), prelude).count += count - 1
        context.moved["script"] += count
        return ""
    schemes = {s.scheme for s in scopes}
    colors = _token_colors(context, schemes.pop() if len(schemes) == 1 else None)
    kept: list[str] = []
    for declaration in tinycss2.parse_declaration_list(node.content, True, True):
        if not isinstance(declaration, ast.Declaration):
            continue
        context.declarations += 1
        if top and _move(context, movable, declaration):
            continue
        # A copy of a token for the windows outside the shell: the core gives them the
        # theme's tokens itself, so a copy of the same value goes.
        if scope.portal and declaration.lower_name.startswith("--") and not scope.condition:
            name = next(
                (key for key, css in context.names.items() if css == declaration.lower_name), None
            )
            if name and _serialize(declaration.value) in _token_values(context, scope.scheme, name):
                context.moved["tokens"] += 1
                continue
        value_nodes = list(declaration.value)
        if not declaration.lower_name.startswith("--") and _rewrite_colors(
            value_nodes, colors, context, declaration.lower_name
        ):
            context.replaced += 1
        context.remaining += 1
        _left_kind(context, scope, prelude, declaration, all(map(is_page, scopes)))
        kept.append(_declaration_text(declaration, _serialize(value_nodes)))
    if not kept:
        return ""
    return prelude + " {\n  " + "\n  ".join(kept) + "\n}"


# At-rules that hold rules.
GROUPS = frozenset({"media", "supports", "container", "layer"})


def _rules(context: _Context, nodes: list[Any], top: bool) -> list[str]:
    out: list[str] = []
    for node in nodes:
        if isinstance(node, ast.QualifiedRule):
            text = _rule(context, node, top)
            if text:
                out.append(text)
        elif isinstance(node, ast.AtRule):
            keyword = node.lower_at_keyword
            if keyword in GROUPS and node.content:
                inner = _rules(
                    context, tinycss2.parse_rule_list(node.content, True, True), top=False
                )
                if inner:
                    out.append(
                        f"@{node.at_keyword} {_serialize(node.prelude)} {{\n"
                        + "\n".join(inner)
                        + "\n}"
                    )
            else:
                if keyword == "font-face":
                    _font_face(context, node)
                elif keyword == "keyframes" or keyword.endswith("-keyframes"):
                    context.leave("motion", "general", f"@keyframes {_serialize(node.prelude)}")
                out.append(_serialize([node]))
    return out


def _face(node: ast.AtRule) -> tuple[str, list[str]]:
    """The family of a ``@font-face`` and the files it names."""
    family = ""
    files: list[str] = []
    for declaration in tinycss2.parse_declaration_list(node.content or [], True, True):
        if isinstance(declaration, ast.Declaration):
            value = _serialize(declaration.value)
            if declaration.lower_name == "font-family":
                family = value.strip("'\"")
            elif declaration.lower_name == "src":
                files.extend(re.findall(r"url\(\s*['\"]?([^'\")]+)", value))
    return family, files


def _own_fonts(nodes: list[Any]) -> frozenset[str]:
    faces = [
        _face(node)
        for node in nodes
        if isinstance(node, ast.AtRule) and node.lower_at_keyword == "font-face"
    ]
    return frozenset(family.lower() for family, files in faces if family and files)


def _font_face(context: _Context, node: ast.AtRule) -> None:
    family, files = _face(node)
    if family.lower() in FONT_IDS and not files:
        return
    item = context.leave("own_font", "type", f"@font-face {family}", name=family)
    item.files.extend(path for path in files if path not in item.files)


def _declarations(nodes: list[Any], key: str) -> Iterator[tuple[list[Scope], ast.Declaration]]:
    for node in nodes:
        if isinstance(node, ast.QualifiedRule):
            scopes = [scope_of(part, key) for part in split_selectors(_serialize(node.prelude))]
            for item in tinycss2.parse_declaration_list(node.content, True, True):
                if isinstance(item, ast.Declaration):
                    yield scopes, item
        elif isinstance(node, ast.AtRule) and node.content and node.lower_at_keyword in GROUPS:
            yield from _declarations(tinycss2.parse_rule_list(node.content, True, True), key)


def _page_pictures(nodes: list[Any], key: str) -> frozenset[str]:
    """The custom properties the background of the page is written with, through others too."""
    names: set[str] = set()
    uses: dict[str, set[str]] = {}
    for scopes, item in _declarations(nodes, key):
        found = set(re.findall(r"var\(\s*(--[\w-]+)", _serialize(item.value)))
        if item.lower_name in _BACKGROUND and all(map(is_page, scopes)):
            names |= found
        elif item.lower_name.startswith("--"):
            uses.setdefault(item.name, set()).update(found)
    while more := {used for name in names for used in uses.get(name, ())} - names:
        names |= more
    return frozenset(names)


def migrate_css(
    text: str,
    key: str,
    names: TokenNames,
    values: dict[str, dict[str, str]],
    known: Callable[[str], bool] | None = None,
    script: str = "",
) -> CssMigration:
    """The sheet of a theme of the older format: what lies on settings, and what stays."""
    context = _Context(key=key, names=names, values=values, script=script)
    context.made, context.stems = script_classes(script)
    if known is not None:
        context.known = known
    nodes = tinycss2.parse_stylesheet(text, skip_comments=True, skip_whitespace=True)
    context.own_fonts = _own_fonts(nodes)
    context.page_pictures = _page_pictures(nodes, key)
    css = "\n\n".join(_rules(context, nodes, top=True)) + "\n"
    order = {code: index for index, code in enumerate(LEFT_ORDER)}
    left = sorted(context.left.values(), key=lambda item: (order.get(item.code, 99), -item.count))
    return CssMigration(
        css=css,
        tokens=context.tokens,
        strong=context.strong,
        style=context.style,
        moved=context.moved,
        left=left,
        declarations=context.declarations,
        replaced=context.replaced,
        remaining=context.remaining,
    )


# The kinds of what stays, in the order the editor lists them.
LEFT_ORDER: tuple[LeftCode, ...] = (
    "script_only",
    "background_image",
    "element_picture",
    "own_font",
    "gradient",
    "motion",
    "script_state",
    "rules",
    "unscoped",
)
