"""Where a rule of a theme of the older format applies, and the colours it names.

A theme of ``theme_api`` 1 scopes its style sheet by the class of its key on the shell
(``.theme-key-<key>``, also as ``html.theme-key-<key>`` or ``body:has(.theme-key-<key>)``
for the windows drawn outside the shell) and its schemes by the classes of the scheme
(``.theme-dark``, ``.theme-variant-light``, ...). The transfer into the editor
(``migrate.py``) reads a selector into that scope and what is left of it, and compares
colours of declarations with the theme's tokens.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

# The classes of a scheme on the shell (frontend/src/lib/webapp/themeStyle.ts).
SCHEME_CLASSES = {
    "theme-dark": "dark",
    "theme-variant-dark": "dark",
    "theme-light": "light",
    "theme-variant-light": "light",
}
# Classes of the shell that say nothing about a state.
_SHELL_CLASSES = frozenset({"app-shell"})


@dataclass(frozen=True)
class Scope:
    """A selector of the theme read: the scheme it is for, whether it is a window drawn
    outside the shell, a condition of its own (a class the theme's script sets), and the
    rest of the selector after the shell ("" — the shell itself)."""

    scoped: bool
    scheme: str | None = None
    portal: bool = False
    condition: bool = False
    rest: str = ""
    # The names of the condition: classes and attributes beside the key and the scheme.
    states: tuple[str, ...] = ()

    @property
    def plain(self) -> bool:
        """Scoped to the theme with no condition of its own: what the core's parts get."""
        return self.scoped and not self.condition


_PSEUDO_ELEMENT = re.compile(r"::[\w-]+(?:\([^)]*\))?|:(?:before|after)\b")
_ATTRIBUTE = re.compile(r"\[\s*([\w-]+)")


def _classes(compound: str) -> list[str]:
    return re.findall(r"\.([\w-]+)", compound)


def scope_of(selector: str, key: str) -> Scope:
    """A selector of a theme of the older format read into its scope."""
    text = " ".join(selector.split())
    own = f"theme-key-{key}"
    portal = re.match(r"^(html(?:[.\[][^\s]*)?\s+)?body:has\(([^)]*)\)\s*(.*)$", text)
    if portal:
        inner = portal.group(2)
        if own not in _classes(inner):
            return Scope(scoped=False)
        scheme, extra = _read_classes(_classes(inner), own)
        extra += _classes(portal.group(1) or "")
        return Scope(True, scheme, True, bool(extra), portal.group(3).strip(), tuple(extra))
    match = re.match(r"^((?:html|body)?(?:[.#\[][^\s>+~]*)?)\s*(.*)$", text)
    head, tail = (match.group(1), match.group(2)) if match else ("", text)
    if own in _classes(head):
        scheme, extra = _read_classes(_classes(head), own)
        # `::before` of the shell is a part of it and no state; `:hover` and `[data-…]` are.
        drawn = _PSEUDO_ELEMENT.search(head)
        state = _PSEUDO_ELEMENT.sub("", head)
        condition = bool(extra) or bool(re.search(r"[\[:]", state))
        rest = f"{drawn.group(0) if drawn else ''} {tail}".strip()
        states = (*extra, *_ATTRIBUTE.findall(state))
        return Scope(True, scheme, False, condition, rest, states)
    # The class of the key on <html> or another ancestor of the shell: `html.x .theme-key-k`.
    second = re.match(r"^(\S+)\s+([^\s>+~]+)\s*(.*)$", text)
    if second and own in _classes(second.group(2)):
        scheme, extra = _read_classes(_classes(second.group(2)), own)
        extra += _classes(second.group(1))
        states = (*extra, *_ATTRIBUTE.findall(f"{second.group(1)}{second.group(2)}"))
        return Scope(True, scheme, False, True, second.group(3).strip(), states)
    return Scope(scoped=False)


def _read_classes(classes: list[str], own: str) -> tuple[str | None, list[str]]:
    scheme: str | None = None
    extra: list[str] = []
    for name in classes:
        if name == own or name in _SHELL_CLASSES:
            continue
        if name in SCHEME_CLASSES:
            scheme = SCHEME_CLASSES[name]
        else:
            extra.append(name)
    return scheme, extra


# The page itself: the shell, the frame of a screen and its content, not a part of them.
_PAGE_NAME = re.compile(
    r"\.(?:app-shell|content|with-nav|[\w-]+-screen)|"
    r"\[data-part=[\"']?shell(?:\.screen)?[\"']?\]|(?<![\w.#-])(?:html|body|main)(?![\w-])"
)
_CONDITIONS = re.compile(r":(?:has|not)\((?:[^()]|\((?:[^()]|\([^()]*\))*\))*\)")


def _subject(selector: str) -> str:
    """What the selector is about: its last part, the lists inside `:is(...)` left whole."""
    depth = 0
    for index in range(len(selector) - 1, -1, -1):
        char = selector[index]
        depth += (char == ")") - (char == "(")
        if depth <= 0 and (char in ">+~" or char.isspace()):
            return selector[index + 1 :]
    return selector


def is_page(scope: Scope) -> bool:
    """Whether the rule draws the page or a screen of it: what lies behind everything."""
    rest = _PSEUDO_ELEMENT.sub("", _CONDITIONS.sub("", scope.rest)).strip()
    if not rest:
        return scope.scoped
    subject = _subject(rest)
    # Of `:is(.phone-screen, .auth-screen)` every part has to be a page.
    names = re.sub(r":(?:is|where)\(|[(),\s]", " ", subject).split()
    return scope.scoped and bool(names) and all(_PAGE_NAME.match(name) for name in names)


# Colours ----------------------------------------------------------------------------

_HEX = re.compile(r"^#([0-9a-fA-F]{3,4}|[0-9a-fA-F]{6}|[0-9a-fA-F]{8})$")
_RGB = re.compile(
    r"^rgba?\(\s*([\d.]+)[\s,]+([\d.]+)[\s,]+([\d.]+)(?:\s*[,/]\s*([\d.]+%?))?\s*\)$", re.I
)

Rgba = tuple[int, int, int, float]


def color_key(value: str) -> Rgba | None:
    """A colour as red, green, blue and alpha, or None when it is not a plain colour."""
    text = value.strip().lower()
    hexed = _HEX.fullmatch(text)
    if hexed:
        digits = hexed.group(1)
        if len(digits) in (3, 4):
            digits = "".join(char * 2 for char in digits)
        red, green, blue = (int(digits[index : index + 2], 16) for index in (0, 2, 4))
        alpha = int(digits[6:8], 16) / 255 if len(digits) == 8 else 1.0
        return red, green, blue, round(alpha, 2)
    rgb = _RGB.match(text)
    if rgb:
        red, green, blue = (round(float(rgb.group(index))) for index in (1, 2, 3))
        raw = rgb.group(4)
        alpha = 1.0
        if raw:
            alpha = float(raw[:-1]) / 100 if raw.endswith("%") else float(raw)
        return red, green, blue, round(alpha, 2)
    return None


def px(value: str) -> int | None:
    """A whole number of pixels, or None."""
    match = re.fullmatch(r"\s*(-?\d+(?:\.0+)?)px\s*", value)
    if match:
        return int(float(match.group(1)))
    return 0 if value.strip() == "0" else None
