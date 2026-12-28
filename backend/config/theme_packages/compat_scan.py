"""Read selectors out of theme style sheets and effect scripts.

The compatibility check (``compat.py``) needs every selector a theme package
relies on: the selectors of its CSS rules and the selector strings its effect
scripts pass to the DOM. These readers are deliberately small and tolerant: a
malformed sheet or an unusual script yields fewer selectors, never an error.

A sheet of a few hundred bytes can stand for millions of selectors (nested lists
multiply), so the reading stops at a limit far over any real theme and says so
(``SheetScan.partial``). Every step here is linear in the text.
"""

from __future__ import annotations

import bisect
import re
from collections.abc import Iterator
from dataclasses import dataclass, field

# At-rules whose block holds ordinary rules; the others (font faces, keyframes,
# properties, pages) hold no selectors of the Mini App.
_GROUPING_AT_RULES = frozenset(
    {"media", "supports", "layer", "container", "document", "scope", "starting-style"}
)
_IMPORTANT = re.compile(r"!\s*important\b", re.I)
_ATTRIBUTE = re.compile(
    r"\[\s*([A-Za-z_][\w-]*)\s*(?:([~|^$*]?=)\s*(\"[^\"]*\"|'[^']*'|[^\]\[\s\"']+))?\s*(?:[iIsS]\s*)?\]"
)
# A string without its end stops at the end of the line, as in a browser. The pattern always
# matches at a quote: were it to fail, every quote after it would read the rest again.
_STRING = re.compile(
    r"\"(?:[^\"\\\n]|\\[\s\S])*(?:\"|\\?\Z|(?=\n))|'(?:[^'\\\n]|\\[\s\S])*(?:'|\\?\Z|(?=\n))"
)
_STRING_OR_BRACE = re.compile(_STRING.pattern + "|[{}]")
_CLASS = re.compile(r"\.(-?(?:[A-Za-z_]|\\.)(?:[\w-]|\\.)*)")
_STRUCTURE = re.compile(r":(has|nth-child|nth-last-child|nth-of-type|nth-last-of-type)\(")
_ESCAPE = re.compile(r"\\(.)")
# The largest theme known has about 1 100 selectors; nesting deeper is refused on saving.
MAX_SELECTORS = 10_000
MAX_NESTED_TEXT = 1_000_000
MAX_DEPTH = 64
# Characters read in vain after a ``/`` that opens no regular expression, per script.
_MAX_REGEX_MISSES = 2_000_000


@dataclass(frozen=True)
class Selector:
    """One selector of a selector list, where it was found."""

    text: str
    file: str
    line: int
    source: str  # "css" or "js"


@dataclass
class SheetScan:
    selectors: list[Selector] = field(default_factory=list)
    important: list[tuple[int, str]] = field(default_factory=list)
    variables: set[str] = field(default_factory=set)
    defined_variables: set[str] = field(default_factory=set)
    # The sheet goes over the limits: what follows was not read.
    partial: bool = False


@dataclass
class ScriptScan:
    selectors: list[Selector] = field(default_factory=list)
    strings: set[str] = field(default_factory=set)
    queries: int = 0
    moves: list[int] = field(default_factory=list)
    observers: list[int] = field(default_factory=list)
    injections: list[tuple[int, str]] = field(default_factory=list)


@dataclass(frozen=True)
class SelectorItems:
    """What a selector relies on."""

    classes: tuple[str, ...]
    attributes: tuple[tuple[str, str, str], ...]  # name, operator, value
    structure: tuple[str, ...]


class _Lines:
    def __init__(self, text: str) -> None:
        self.breaks = [index for index, char in enumerate(text) if char == "\n"]

    def line(self, offset: int) -> int:
        return bisect.bisect_right(self.breaks, offset - 1) + 1


def _blank_comments(text: str) -> str:
    """Comments become spaces, so offsets and line numbers stay where they were."""
    result: list[str] = []
    index = 0
    quote = ""
    while index < len(text):
        char = text[index]
        if quote:
            result.append(char)
            if char == "\\" and index + 1 < len(text):
                result.append(text[index + 1])
                index += 2
                continue
            if char == quote:
                quote = ""
        elif char in "\"'":
            quote = char
            result.append(char)
        elif text.startswith("/*", index):
            end = text.find("*/", index + 2)
            end = len(text) if end < 0 else end + 2
            result.append("".join("\n" if c == "\n" else " " for c in text[index:end]))
            index = end
            continue
        else:
            result.append(char)
        index += 1
    return "".join(result)


def _brace_pairs(text: str) -> dict[int, int]:
    """Where the ``}`` of every ``{`` is; one without an end is not here."""
    pairs: dict[int, int] = {}
    opened: list[int] = []
    for match in _STRING_OR_BRACE.finditer(text):
        if match.group() == "{":
            opened.append(match.start())
        elif match.group() == "}" and opened:
            pairs[opened.pop()] = match.start()
    return pairs


def split_selector_list(prelude: str) -> list[str]:
    """Split ``a, b:is(c, d)`` at the commas outside parentheses and brackets."""
    parts: list[str] = []
    depth = 0
    quote = ""
    current: list[str] = []
    for char in prelude:
        if quote:
            if char == quote:
                quote = ""
        elif char in "\"'":
            quote = char
        elif char in "([":
            depth += 1
        elif char in ")]":
            depth = max(0, depth - 1)
        elif char == "," and depth == 0:
            parts.append("".join(current))
            current = []
            continue
        current.append(char)
    parts.append("".join(current))
    return [" ".join(part.split()) for part in parts if part.strip()]


def _nest(parents: list[str], children: list[str]) -> Iterator[tuple[int, str, str]]:
    """Every pair of a nested rule with the length it comes to, before it is written."""
    for outer in parents:
        for inner in children:
            marks = inner.count("&")
            length = len(inner) + marks * (len(outer) - 1) if marks else len(outer) + len(inner) + 1
            yield length, outer, inner


def scan_sheet(text: str, file: str, room: int = MAX_SELECTORS) -> SheetScan:
    """``room``: how many selectors may still be read (a package has one limit for all)."""
    scan = SheetScan()
    clean = _blank_comments(text)
    lines = _Lines(clean)
    pairs = _brace_pairs(clean)
    nested = 0

    def selectors_of(prelude: str, parents: list[str]) -> list[str]:
        """The selectors of a rule, as many as the limits leave."""
        nonlocal nested
        own = split_selector_list(prelude)
        left = room - len(scan.selectors)
        if not parents:
            scan.partial = scan.partial or len(own) > left
            return own[:left]
        found: list[str] = []
        for length, outer, inner in _nest(parents, own):
            nested += length
            if len(found) >= left or nested > MAX_NESTED_TEXT:
                scan.partial = True
                break
            found.append(inner.replace("&", outer) if "&" in inner else f"{outer} {inner}")
        return found

    def walk(start: int, end: int, parents: list[str], depth: int = 1) -> None:
        index = start
        boundary = start
        if depth > MAX_DEPTH:
            scan.partial = True
            return
        while index < end and not scan.partial:
            char = clean[index]
            if char in "\"'":
                match = _STRING.match(clean, index)
                index = match.end() if match else index + 1
                continue
            if char in ";}":
                boundary = index + 1
            elif char == "{":
                close = min(pairs.get(index, end), end)
                before = clean[boundary:index]
                prelude = before.strip()
                line = lines.line(boundary + len(before) - len(before.lstrip()))
                if prelude.startswith("@"):
                    name = prelude[1:].split(None, 1)[0].lower() if len(prelude) > 1 else ""
                    if name in _GROUPING_AT_RULES:
                        walk(index + 1, close, parents, depth + 1)
                elif prelude:
                    selectors = selectors_of(prelude, parents)
                    for selector in selectors:
                        scan.selectors.append(Selector(selector, file, line, "css"))
                    if selectors:
                        scan.important.extend(
                            (lines.line(offset), selectors[0])
                            for offset in _important(clean, index + 1, close, pairs)
                        )
                        walk(index + 1, close, selectors, depth + 1)
                index = close + 1
                boundary = index
                continue
            index += 1

    walk(0, len(clean), [])
    scan.variables = set(re.findall(r"var\(\s*(--[\w-]+)", clean))
    scan.defined_variables = set(re.findall(r"(?:^|[;{\s])(--[\w-]+)\s*:", clean))
    return scan


def _important(text: str, start: int, end: int, pairs: dict[int, int]) -> Iterator[int]:
    """Where a declaration of the rule has ``!important``, its nested rules apart. A variable
    of the shell lies in its style, and only ``!important`` gets over that: those are left
    out."""
    while start < end:
        brace = text.find("{", start, end)
        while brace >= 0 and brace not in pairs:  # In a string, or never closed.
            brace = text.find("{", brace + 1, end)
        stop = end if brace < 0 else brace
        for declaration in text[start:stop].split(";"):
            if not declaration.lstrip().startswith("--") and (
                match := _IMPORTANT.search(declaration)
            ):
                yield start + match.start()
            start += len(declaration) + 1
        start = end if brace < 0 else pairs[brace] + 1


def selector_items(selector: str) -> SelectorItems:
    attributes = []
    for name, operator, value in _ATTRIBUTE.findall(selector):
        if value[:1] in "\"'":
            value = value[1:-1]
        attributes.append((name.lower(), operator, value))
    rest = _STRING.sub(" ", _ATTRIBUTE.sub(" ", selector))
    classes = tuple(dict.fromkeys(_ESCAPE.sub(r"\1", name) for name in _CLASS.findall(rest)))
    return SelectorItems(
        classes=classes,
        attributes=tuple(attributes),
        structure=tuple(_STRUCTURE.findall(rest)),
    )


# Scripts ---------------------------------------------------------------------

_QUERY_CALL = re.compile(
    r"\.(querySelector|querySelectorAll|closest|matches|getElementsByClassName|contains)\s*\(\s*$"
)
_QUERY_NAME = re.compile(
    r"\.(querySelector|querySelectorAll|closest|matches|getElementsByClassName)\s*\(\s*"
    r"([A-Za-z_$][\w$]*)\s*[,)]"
)
_CONSTANT = re.compile(r"\b(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*=\s*$")
_MOVES = re.compile(
    r"\.(?:append|prepend|before|after|appendChild|insertBefore|replaceWith|replaceChildren|"
    r"insertAdjacentElement)\s*\("
)
_OBSERVER = re.compile(r"\bnew\s+MutationObserver\b")
_INJECTIONS = (
    (re.compile(r"createElement\(\s*$"), "style_element"),
    (re.compile(r"\.insertRule\s*\("), "insert_rule"),
    (re.compile(r"\badoptedStyleSheets\b"), "adopted_style_sheets"),
    (re.compile(r"\bnew\s+CSSStyleSheet\b"), "css_style_sheet"),
)
_STYLE_TAG = re.compile(r"<style[\s>]", re.I)
_REGEX_PRECEDES = set("(,=:[!&|?{};+-*%<>~^")
_SELECTOR_LIKE = re.compile(r"^\s*(?:\.-?[A-Za-z_]|:scope\b)")


@dataclass(frozen=True)
class _Token:
    kind: str  # "code" or "string"
    text: str
    offset: int


def _script_tokens(text: str) -> Iterator[_Token]:
    """Code and string literals of a script; comments and regular expressions dropped."""
    index = 0
    start = 0
    length = len(text)
    misses = 0

    def last_significant(position: int) -> str:
        position -= 1
        while position >= 0 and text[position] in " \t\r\n":
            position -= 1
        return text[position] if position >= 0 else ""

    while index < length:
        char = text[index]
        if char in "\"'`":
            if index > start:
                yield _Token("code", text[start:index], start)
            end = _string_end(text, index)
            yield _Token("string", text[index:end], index)
            index = start = end
            continue
        if char == "/" and index + 1 < length:
            following = text[index + 1]
            if following in "/*":
                if index > start:
                    yield _Token("code", text[start:index], start)
                if following == "/":
                    end = text.find("\n", index)
                    end = length if end < 0 else end
                else:
                    end = text.find("*/", index + 2)
                    end = length if end < 0 else end + 2
                yield _Token(
                    "code", "".join("\n" if c == "\n" else " " for c in text[index:end]), index
                )
                index = start = end
                continue
            previous = last_significant(index)
            word = re.search(r"[\w$]+$", text[max(0, index - 12) : index].rstrip())
            if misses < _MAX_REGEX_MISSES and (
                previous in _REGEX_PRECEDES
                or previous == ""
                or (word and word.group() in {"return", "typeof", "case", "in", "of", "void"})
            ):
                end = _regex_end(text, index)
                if not end:
                    line_end = text.find("\n", index)
                    misses += (length if line_end < 0 else line_end) - index
                if end:
                    if index > start:
                        yield _Token("code", text[start:index], start)
                    yield _Token("code", " " * (end - index), index)
                    index = start = end
                    continue
        index += 1
    if start < length:
        yield _Token("code", text[start:], start)


def _string_end(text: str, start: int, level: int = 0) -> int:
    quote = text[start]
    index = start + 1
    depth = 0
    while index < len(text):
        char = text[index]
        if char == "\\":
            index += 2
            continue
        if quote == "`":
            if text.startswith("${", index):
                depth += 1
                index += 2
                continue
            if depth and char == "}":
                depth -= 1
            elif depth and char in "\"'`":
                if level >= MAX_DEPTH:
                    return len(text)
                index = _string_end(text, index, level + 1)
                continue
            elif not depth and char == "`":
                return index + 1
        elif char == quote or char == "\n":
            return index + 1
        index += 1
    return len(text)


def _regex_end(text: str, start: int) -> int:
    index = start + 1
    in_class = False
    while index < len(text):
        char = text[index]
        if char == "\n":
            return 0
        if char == "\\":
            index += 2
            continue
        if char == "[":
            in_class = True
        elif char == "]":
            in_class = False
        elif char == "/" and not in_class:
            index += 1
            while index < len(text) and text[index].isalpha():
                index += 1
            return index
        index += 1
    return 0


def _literal(token: _Token) -> str:
    body = token.text[1:-1] if len(token.text) >= 2 else ""
    if token.text.startswith("`"):
        body = re.sub(r"\$\{(?:[^{}]|\{[^{}]*\})*\}", " ", body)
    return body


def scan_script(text: str, file: str) -> ScriptScan:
    scan = ScriptScan()
    lines = _Lines(text)
    tokens = list(_script_tokens(text))
    constants: dict[str, str] = {}
    found: set[tuple[str, int]] = set()

    def add(selector: str, offset: int) -> None:
        line = lines.line(offset)
        for part in split_selector_list(selector):
            if (part, line) not in found:
                found.add((part, line))
                scan.selectors.append(Selector(part, file, line, "js"))

    for position, token in enumerate(tokens):
        if token.kind == "code":
            code = token.text
            scan.queries += len(
                re.findall(r"\.(?:querySelector(?:All)?|closest|matches)\s*\(", code)
            )
            scan.moves.extend(lines.line(token.offset + m.start()) for m in _MOVES.finditer(code))
            scan.observers.extend(
                lines.line(token.offset + m.start()) for m in _OBSERVER.finditer(code)
            )
            for pattern, kind in _INJECTIONS:
                for match in pattern.finditer(code):
                    if kind == "style_element":
                        following = tokens[position + 1] if position + 1 < len(tokens) else None
                        tag = _literal(following).strip().lower() if following else ""
                        if (
                            following is None
                            or following.kind != "string"
                            or tag
                            not in {
                                "style",
                                "link",
                            }
                        ):
                            continue
                        kind = "style_element" if tag == "style" else "link_element"
                    scan.injections.append((lines.line(token.offset + match.start()), kind))
            for match in _QUERY_NAME.finditer(code):
                if (value := constants.get(match.group(2))) is not None:
                    add(_query_selector(match.group(1), value), token.offset + match.start())
            continue
        value = _literal(token)
        previous = tokens[position - 1] if position else None
        if previous and previous.kind == "code":
            if constant := _CONSTANT.search(previous.text):
                constants[constant.group(1)] = value
            # ``contains`` with a string is a class test: Node.contains takes nodes.
            if call := _QUERY_CALL.search(previous.text):
                add(_query_selector(call.group(1), value), token.offset)
                continue
        if _STYLE_TAG.search(value):
            scan.injections.append((lines.line(token.offset), "style_markup"))
        # A string with a block is a rule (insertRule), not a query.
        if _SELECTOR_LIKE.match(value) and not any(char in value for char in "\n{};"):
            add(value, token.offset)
        else:
            scan.strings.update(re.findall(r"(?<![\w$.-])-?[A-Za-z_][\w-]*", value))
    return scan


def _query_selector(method: str, value: str) -> str:
    if method in {"getElementsByClassName", "contains"}:
        return "".join("." + name for name in value.split())
    return value
