"""Parse CSS, constrain resource references, and relocate portable assets."""

from __future__ import annotations

import functools
import json
import posixpath
from collections.abc import Callable, Iterable
from pathlib import Path
from urllib.parse import unquote, urlsplit

import tinycss2
from tinycss2 import ast

from .models import PackageError
from .paths import confined, relative_path

# Cascade layers of the theme contract, in order (frontend/src/lib/theme/layers.ts,
# contract/theme-contract.json of this package). Everything that existed before
# the layers is in ``core.base``: the core, themes of theme_api 1, plugin style sheets. Themes of
# theme_api 2 are served in ``theme.custom``.
CASCADE_LAYERS = (
    "core.reset",
    "core.base",
    "core.looks",
    "plugins",
    "theme.style",
    "theme.custom",
)
LEGACY_LAYER = "core.base"
CUSTOM_LAYER = "theme.custom"
LAYER_ORDER_RULE = "@layer " + ", ".join(CASCADE_LAYERS) + ";"
# Added to every address of a theme style sheet: copies a browser cached before
# the sheets were served in layers stay unused (themeStyle.ts has the same).
THEME_CSS_LAYERS_QUERY = "layers=1"
# Rules a layer block cannot hold, or that do not cascade by layer.
_HOISTED_AT_RULES = {"charset", "import", "namespace", "property"}


@functools.cache
def roles_rule() -> str:
    """What stands before the sheet of a theme of contract 2: the core's rules read its
    roles as ``--role-*`` (``ROLES_RULE`` of frontend/src/lib/theme/roles.ts). A theme of
    the older format gets none, so a variable of its own by the same name is its own."""
    path = Path(__file__).parent / "contract" / "theme-contract.json"
    return str(json.loads(path.read_text(encoding="utf-8"))["roles_rule"])


def layered_css(text: str, layer: str = LEGACY_LAYER) -> str:
    """CSS written by the core (no ``@import``) in ``layer``, after the order statement."""
    return f"{LAYER_ORDER_RULE}\n@layer {layer} {{\n{text}\n}}\n"


def _layer_import(node: ast.AtRule, layer: str) -> None:
    """What an ``@import`` brings goes into the layer of the sheet that imports it."""
    prelude = list(node.prelude)
    for index, item in enumerate(prelude):
        if isinstance(item, ast.FunctionBlock) and item.lower_name == "layer":
            inner = tinycss2.serialize(item.arguments).strip()
            name = f"{layer}.{inner}" if inner else layer
            prelude[index] = tinycss2.parse_one_component_value(f"layer({name})")
            node.prelude = prelude
            return
        if isinstance(item, ast.IdentToken) and item.lower_value == "layer":
            prelude[index] = tinycss2.parse_one_component_value(f"layer({layer})")
            node.prelude = prelude
            return
    for index, item in enumerate(prelude):
        if isinstance(item, ast.URLToken | ast.StringToken) or (
            isinstance(item, ast.FunctionBlock) and item.lower_name == "url"
        ):
            extra = tinycss2.parse_component_value_list(f" layer({layer})")
            node.prelude = [*prelude[: index + 1], *extra, *prelude[index + 1 :]]
            return


def wrap_in_layer(text: str, layer: str = LEGACY_LAYER) -> str:
    """A style sheet in ``@layer <layer> { … }`` after the order statement.

    ``@charset``, ``@import``, ``@namespace`` and ``@property`` stay on top, and
    what an ``@import`` brings joins the layer. Top-level rules with parse errors in
    their prelude are dropped, as browsers drop them (a stray ``}`` would close
    the block). Matches ``wrapInLayer`` of
    frontend/scripts/css-layers.mjs.
    """
    head: list[ast.AtRule] = []
    body: list[ast.Node] = []
    for node in tinycss2.parse_stylesheet(text, skip_comments=False, skip_whitespace=False):
        if isinstance(node, ast.ParseError) or (
            isinstance(node, ast.QualifiedRule | ast.AtRule)
            and any(isinstance(item, ast.ParseError) for item in node.prelude)
        ):
            # Browsers drop these; inside the block a stray ``}`` would close it.
            continue
        if isinstance(node, ast.AtRule) and node.lower_at_keyword in _HOISTED_AT_RULES:
            if node.lower_at_keyword == "import":
                _layer_import(node, layer)
            head.append(node)
        else:
            body.append(node)
    charset = [node for node in head if node.lower_at_keyword == "charset"]
    rest = [node for node in head if node.lower_at_keyword != "charset"]
    parts = [tinycss2.serialize(charset), LAYER_ORDER_RULE + "\n"]
    parts.extend(tinycss2.serialize([node]) + "\n" for node in rest)
    content = tinycss2.serialize(body).strip()
    if content:
        parts.append(f"@layer {layer} {{\n{content}\n}}\n")
    return "".join(parts)


@functools.lru_cache(maxsize=32)
def layered_asset(data: bytes, layer: str = LEGACY_LAYER) -> bytes:
    """A style sheet of a plugin or of a theme's effect as served: a plugin's is in
    ``core.base``, like the core it extends.

    Every customer asks for it on every opening and a sheet of 150 KB takes a tenth of a
    second to parse, so the answers are kept; call it in a thread.
    """
    return wrap_in_layer(data.decode("utf-8", errors="replace"), layer).encode("utf-8")


def local_reference(value: str, css_path: str) -> str:
    parsed = urlsplit(value)
    if parsed.scheme or parsed.netloc or parsed.query or parsed.fragment or value.startswith("/"):
        raise PackageError("external_css_url", value[:180])
    decoded = unquote(value)
    if "\\" in decoded or ":" in decoded or "\x00" in decoded:
        raise PackageError("unsafe_path", value[:180])
    path = posixpath.normpath(posixpath.join(posixpath.dirname(css_path), decoded))
    return relative_path(path)


def walk(nodes: Iterable[object], visit_url: Callable[[str], str], depth: int = 0) -> None:
    if depth > 64:
        raise PackageError("css_too_deep")
    for node in nodes:
        try:
            _walk_node(node, visit_url, depth)
        except PackageError as exc:
            # The innermost node that knows its place says the line.
            exc.line = exc.line or int(getattr(node, "source_line", 0) or 0)
            raise


def _walk_node(node: object, visit_url: Callable[[str], str], depth: int) -> None:
    if isinstance(node, ast.ParseError):
        raise PackageError("invalid_css", str(node.message))
    if isinstance(node, ast.AtRule) and node.lower_at_keyword in {"import", "namespace"}:
        raise PackageError("css_import_not_allowed")
    if isinstance(node, ast.Declaration) and node.lower_name in {"behavior", "-moz-binding"}:
        raise PackageError("unsafe_css_property", str(node.lower_name))
    if isinstance(node, ast.URLToken):
        value = visit_url(str(node.value))
        node.value = value
        node.representation = 'url("' + value.replace("\\", "\\\\").replace('"', '\\"') + '")'
    elif isinstance(node, ast.FunctionBlock):
        if node.lower_name in {"image-set", "-webkit-image-set", "image"}:
            for item in node.arguments:
                if isinstance(item, ast.StringToken):
                    value = visit_url(str(item.value))
                    item.value = value
                    item.representation = '"' + value.replace('"', "%22") + '"'
        if node.lower_name == "expression":
            raise PackageError("unsafe_css_function")
        if node.lower_name == "url":
            args = [
                item
                for item in node.arguments
                if getattr(item, "type", "") not in {"whitespace", "comment"}
            ]
            if len(args) != 1 or not isinstance(args[0], ast.StringToken):
                raise PackageError("invalid_css_url")
            value = visit_url(str(args[0].value))
            args[0].value = value
            args[0].representation = '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'
        else:
            walk(node.arguments, visit_url, depth + 1)
    for attribute in ("prelude", "content", "value"):
        children = getattr(node, attribute, None)
        if isinstance(children, list):
            walk(children, visit_url, depth + 1)


def validate_css(text: str, theme_root: Path, css_path: str) -> None:
    if len(text.encode("utf-8")) > 1024 * 1024:
        raise PackageError("css_too_large", css_path)

    def check(value: str) -> str:
        local = local_reference(value, css_path)
        resource = confined(theme_root, local)
        if not resource.is_file() or resource.suffix.lower() not in {
            ".png",
            ".jpg",
            ".jpeg",
            ".webp",
            ".gif",
            ".ico",
            ".svg",
            ".woff",
            ".woff2",
            ".ttf",
            ".otf",
        }:
            raise PackageError("missing_css_asset", local)
        return value

    walk(tinycss2.parse_stylesheet(text, skip_comments=False, skip_whitespace=False), check)

    # Parse declaration blocks as well: malformed declarations must not be
    # accepted just because the tokenizer can produce a qualified rule.
    def declarations(nodes: Iterable[object]) -> None:
        for node in nodes:
            if isinstance(node, ast.QualifiedRule):
                walk(tinycss2.parse_declaration_list(node.content), check)
            elif isinstance(node, ast.AtRule) and node.content is not None:
                if node.lower_at_keyword == "font-face":
                    walk(tinycss2.parse_declaration_list(node.content), check)
                else:
                    declarations(tinycss2.parse_rule_list(node.content))

    declarations(tinycss2.parse_stylesheet(text))


def validate_token(value: str) -> None:
    if len(value) > 1000 or "<" in value or ">" in value:
        raise PackageError("invalid_theme_token")

    def no_url(_value: str) -> str:
        raise PackageError("url_in_theme_token")

    nodes = tinycss2.parse_declaration_list(
        "theme-value:" + value, skip_comments=True, skip_whitespace=True
    )
    if len(nodes) != 1 or not isinstance(nodes[0], ast.Declaration):
        raise PackageError("invalid_theme_token")
    walk(nodes, no_url)


def relocate_css(text: str, key: str, digest: str, css_path: str) -> str:
    nodes = tinycss2.parse_stylesheet(text)
    walk(
        nodes,
        lambda url: (
            f"/webapp-theme-assets/{key}/revisions/{digest}/{local_reference(url, css_path)}"
        ),
    )
    return str(tinycss2.serialize(nodes))


def fork_css(text: str, old_key: str, new_key: str, css_path: str, *, target: str = "") -> str:
    """Rewrite selector identifiers, not substrings in comments or filenames.

    ``target`` is where the sheet goes in the new package when that is another folder:
    the addresses of its pictures and fonts follow.
    """
    nodes = tinycss2.parse_stylesheet(text)
    nodes = [
        node
        for node in nodes
        if not (isinstance(node, ast.AtRule) and node.lower_at_keyword == "import")
    ]

    def rewrite_url(value: str) -> str:
        prefix = f"/webapp-theme-assets/{old_key}/"
        if value.startswith(prefix):
            value = urlsplit(value[len(prefix) :]).path
            value = posixpath.relpath(value, posixpath.dirname(css_path) or ".")
        if moved and not value.startswith("#"):
            file = local_reference(value, css_path)
            return posixpath.relpath(file, posixpath.dirname(target) or ".")
        return value

    moved = bool(target) and posixpath.dirname(target) != posixpath.dirname(css_path)
    walk(nodes, rewrite_url)

    def selectors(items: Iterable[object]) -> None:
        for node in items:
            if isinstance(node, ast.IdentToken) and node.value == f"theme-key-{old_key}":
                node.value = f"theme-key-{new_key}"
            for attribute in ("prelude", "content", "arguments"):
                children = getattr(node, attribute, None)
                if isinstance(children, list):
                    selectors(children)

    selectors(nodes)
    return str(tinycss2.serialize(nodes))
