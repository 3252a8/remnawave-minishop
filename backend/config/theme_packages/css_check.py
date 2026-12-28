"""«Check» of «Own CSS» in the theme editor: one sheet, with what to mend by its line.

The same reading of the contract as the check of a package (``compat.py``) and the same
rules as saving (``css.validate_css``), but every message stands at a line of the text the
owner has open: the first thing saving would refuse, braces left open, parts and classes
that do nothing, classes the core may drop, ``!important`` and names close to a role's.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Iterator
from pathlib import Path
from typing import Literal

import tinycss2
from pydantic import Field
from tinycss2 import ast

from .compat import CoreContract, _judged, _role_problems
from .compat_scan import (
    Selector,
    SheetScan,
    _blank_comments,
    scan_sheet,
    selector_items,
    split_selector_list,
)
from .css import validate_css
from .models import BUILTINS, PackageError, StrictModel
from .paths import confined
from .registry import read_registry

IssueKind = Literal[
    "refused",
    "unclosed",
    "missing",
    "absent",
    "unprotected",
    "setting",
    "important",
    "unknown_role",
]
MAX_ISSUES = 1000
# What keeps the sheet from being saved, or a rule from working.
ERRORS: frozenset[str] = frozenset({"refused", "unclosed", "missing", "absent"})
# Where a theme sets its variables: the shell and the page's root. One simple part of such a
# selector; the selector is read part by part (``_is_shell``), so its length costs no more.
_SHELL_PART = re.compile(
    r"\s+|(?:html|body|:root|\.app-shell)(?![\w-])|\.theme-[\w-]+|\[data-(?!part)[^\]]*\]"
)
_VARIABLE = re.compile(r"(?<![\w-])--[\w-]+")
# Beyond these the rest of the sheet is not read at all.
_HOPELESS = frozenset({"css_too_deep", "css_too_large"})


class CssIssue(StrictModel):
    line: int
    kind: IssueKind
    # Whether saving is refused or the rule does nothing; the others are advice.
    error: bool = False
    # The class, the part or the variable; for ``refused`` the code of the refusal.
    name: str = ""
    # What to write instead, where the contract tells.
    replacement: str = ""
    # The values the contract has, or why the core removed it.
    reason: str = ""
    since: str = ""


class CssCheckOut(StrictModel):
    rules: int = 0
    issues: list[CssIssue] = Field(default_factory=list)
    # More issues than ``MAX_ISSUES``.
    truncated: bool = False
    # A part of the sheet was not read: it is over the limits (``compat_scan``).
    partial: bool = False


def check_css(
    text: str, core: CoreContract, folder: Path, *, settings: frozenset[str] = frozenset()
) -> CssCheckOut:
    """``folder`` holds the pictures and fonts the sheet may name; ``settings`` are the
    variables the theme's settings write on the shell, over any rule of a sheet."""
    unclosed = list(_open_braces(text))
    refusals = list(_refusals(text, folder))
    hopeless = any(issue.name in _HOPELESS for issue in refusals)
    sheet = SheetScan(partial=True) if hopeless else scan_sheet(text, "style.css")
    placed = _variable_lines(text) if not hopeless else {}
    found = [
        *unclosed,
        # What follows an open rule reads as a mistake in it: the brace is what to mend.
        *(issue for issue in refusals if not unclosed or issue.name != "invalid_css"),
        *_selectors(sheet.selectors, core),
        *(() if hopeless else _set_by_settings(text, settings)),
        *(CssIssue(line=line, kind="important", name=name) for line, name in sheet.important),
        *(
            CssIssue(line=placed.get(name, 1), kind="unknown_role", name=name, replacement=role)
            for name, role in _role_problems(sheet.defined_variables, sheet.variables, core)
        ),
    ]
    unique: dict[tuple[int, str, str], CssIssue] = {}
    for issue in found:
        issue.error = issue.kind in ERRORS
        unique.setdefault((issue.line, issue.kind, issue.name), issue)
    issues = sorted(unique.values(), key=lambda issue: (not issue.error, issue.line))
    return CssCheckOut(
        rules=len({(selector.line, selector.text) for selector in sheet.selectors}),
        issues=issues[:MAX_ISSUES],
        truncated=len(issues) > MAX_ISSUES,
        partial=sheet.partial,
    )


def _refusals(text: str, folder: Path) -> Iterator[CssIssue]:
    try:
        validate_css(text, folder, "style.css")
    except PackageError as exc:
        detail = "" if exc.detail == exc.code else exc.detail
        yield CssIssue(line=exc.line or 1, kind="refused", name=exc.code, reason=detail[:200])


def _open_braces(text: str) -> Iterator[CssIssue]:
    """A rule without its ``}``: a browser puts everything after it inside."""
    opened: list[int] = []
    line = 1
    quote = ""
    escaped = False
    for char in _blank_comments(text):
        if char == "\n":
            line += 1
        if quote:
            # `"\\"` ends at its second quote: a slash escapes the next sign, another slash too.
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == quote or char == "\n":
                quote = ""
        elif char in "\"'":
            quote = char
        elif char == "{":
            opened.append(line)
        elif char == "}" and opened:
            opened.pop()
    if opened:
        yield CssIssue(line=opened[0], kind="unclosed")


def _selectors(selectors: list[Selector], core: CoreContract) -> Iterator[CssIssue]:
    for selector in selectors:
        for name, judged in _judged(selector_items(selector.text), core, frozenset()):
            if judged.verdict in {"missing", "absent", "unprotected"}:
                yield CssIssue(
                    line=selector.line,
                    kind=judged.verdict,
                    name=name,
                    replacement=judged.replacement,
                    reason=judged.reason,
                    since=judged.since,
                )


def _is_shell(selector: str) -> bool:
    index = 0
    while index < len(selector):
        match = _SHELL_PART.match(selector, index)
        if match is None:
            return False
        index = match.end()
    return bool(selector)


def _set_by_settings(text: str, settings: frozenset[str]) -> Iterator[CssIssue]:
    def rules(nodes: Iterable[ast.Node]) -> Iterator[ast.QualifiedRule]:
        for node in nodes:
            if isinstance(node, ast.QualifiedRule):
                yield node
            elif (
                isinstance(node, ast.AtRule)
                and node.content is not None
                and node.lower_at_keyword in {"media", "supports", "layer", "container"}
            ):
                yield from rules(tinycss2.parse_rule_list(node.content))

    for rule in rules(tinycss2.parse_stylesheet(text, True, True)) if settings else ():
        selectors = split_selector_list(tinycss2.serialize(rule.prelude))
        if not any(map(_is_shell, selectors)):
            continue
        for item in tinycss2.parse_declaration_list(rule.content, True, True):
            if isinstance(item, ast.Declaration) and item.name in settings and not item.important:
                yield CssIssue(line=item.source_line, kind="setting", name=item.name)


def package_folder(root: Path, key: str) -> Path:
    """The files a sheet of the theme may name; a built-in theme being tuned has none."""
    entry = read_registry(root).entries.get(key)
    if entry is None and key not in BUILTINS:
        raise PackageError("theme_not_found", key, 404)
    return confined(root, f"_packages/{entry.digest if entry else 'none'}")


def _variable_lines(text: str) -> dict[str, int]:
    """The line where each variable is named first."""
    found: dict[str, int] = {}
    for number, line in enumerate(_blank_comments(text).split("\n"), 1):
        for name in _VARIABLE.findall(line):
            found.setdefault(name, number)
    return found
