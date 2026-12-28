"""A refused draft names the field it stumbles on, as a dotted path."""

from __future__ import annotations

import re

from pydantic import ValidationError

_PATH_PART = re.compile(r"[A-Za-z0-9_-]+")
_PYDANTIC_TAGS = frozenset({"int", "str", "bool", "float", "dict", "list", "none"})


class BuilderError(ValueError):
    """A draft that cannot be saved; `path` points at the offending field."""

    def __init__(self, path: str, message: str) -> None:
        super().__init__(message)
        self.path = path
        self.message = message


def validation_place(exc: ValidationError, prefix: str = "") -> tuple[str, str]:
    """The path and message of the first error, without pydantic's own tags."""

    errors = exc.errors()
    if not errors:
        return prefix, "invalid value"
    parts = [prefix] if prefix else []
    for part in errors[0]["loc"]:
        # Union branches and dict keys add pydantic tags such as "int" or "[key]".
        text = str(part)
        if not _PATH_PART.fullmatch(text) or text in _PYDANTIC_TAGS:
            break
        parts.append(text)
    return ".".join(parts), errors[0]["msg"]
