"""Read the literal dictionaries of a TypeScript module, to compare them with Python.

The editors keep one vocabulary on both sides (checkout templates in
`lib/checkout/layout.ts`, themes in `lib/theme/*.ts`); contract tests read the
TypeScript constants here instead of each parsing them its own way.
"""

from __future__ import annotations

import re
from functools import cached_property
from pathlib import Path

_ENTRY = re.compile(r"(\w+):\s*\[([^\]]*)\]")
_NESTED_ENTRY = re.compile(r"(\w+):\s*\{([^{}]*)\}")
_STRING = re.compile(r'"([a-z_0-9]+)"')


def _lists(body: str) -> dict[str, tuple[str, ...]]:
    return {key: tuple(_STRING.findall(values)) for key, values in _ENTRY.findall(body)}


class TsLiterals:
    def __init__(self, path: Path) -> None:
        self.path = path

    @cached_property
    def source(self) -> str:
        return self.path.read_text(encoding="utf-8")

    def _body(self, name: str) -> str:
        """The literal after `const NAME... =`: the type before it may hold braces too."""

        start = self.source.index("= {\n", self.source.index(f"export const {name}"))
        return self.source[start : self.source.index("\n}", start)]

    def object(self, name: str) -> dict[str, tuple[str, ...]]:
        """A `const NAME... = { key: ["a", "b"], ... }` literal of string lists."""

        return _lists(self._body(name))

    def nested(self, name: str) -> dict[str, dict[str, tuple[str, ...]]]:
        """A `const NAME... = { key: { name: ["a"], ... }, ... }` literal."""

        return {key: _lists(values) for key, values in _NESTED_ENTRY.findall(self._body(name))}

    def array(self, name: str) -> tuple[str, ...]:
        """A `const NAME... = ["a", "b"]` literal; comments are left out."""

        start = self.source.index("= [", self.source.index(f"export const {name}"))
        values = self.source[start : self.source.index("]", start)]
        return tuple(_STRING.findall(re.sub(r"//.*", "", values)))

    def type_fields(self, name: str) -> set[str]:
        """The field names of an `export type NAME = { ... };` object type."""

        start = self.source.index(f"export type {name} = {{")
        body = self.source[start : self.source.index("\n};", start)]
        return set(re.findall(r"^\s+(\w+)\??:", body, re.M))
