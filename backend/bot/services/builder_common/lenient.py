"""Reading leniently: take out of stored data only what validation refuses.

Saving is strict, reading is not: after a rollback a row may hold fields and values of
a newer version. Everything this version understands is kept.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from pydantic import ValidationError
from pydantic_core import ErrorDetails

type Path = tuple[str | int, ...]
# Gets the refused value, its error and its place; returns the place to take out.
type Refine = Callable[[Any, ErrorDetails, Path], Path]


def value_at(data: Any, path: Path) -> Any:
    for part in path:
        data = data[part]
    return data


def existing_path(data: Any, loc: tuple[int | str, ...]) -> Path:
    """The part of an error's place that is in the data; the rest are pydantic's own tags."""

    path: list[str | int] = []
    for part in loc:
        inside = part in data if isinstance(data, dict) else False
        if isinstance(data, list):
            inside = isinstance(part, int) and 0 <= part < len(data)
        if not inside:
            break
        path.append(part)
        data = data[part]
    return tuple(path)


def remove_at(data: dict[str, Any], path: Path) -> bool:
    if not path:
        return False
    del value_at(data, path[:-1])[path[-1]]
    return True


def drop_invalid(data: dict[str, Any], exc: ValidationError, refine: Refine | None = None) -> bool:
    """Take out what validation refused: the smallest piece that holds each error."""

    removed: set[Path] = set()
    changed = False
    for error in exc.errors():
        path = existing_path(data, error["loc"])
        limit = (error.get("ctx") or {}).get("max_length")
        value = value_at(data, path)
        if error["type"] in {"too_long", "string_too_long"} and isinstance(limit, int):
            # As in the Mini App: the beginning of a long text or list is still good.
            kept = dict(list(value.items())[:limit]) if isinstance(value, dict) else value[:limit]
            if path and isinstance(value, str):
                kept = value.strip()[:limit]
            if path:
                value_at(data, path[:-1])[path[-1]] = kept
                changed = True
            continue
        removed.add(refine(value, error, path) if refine else path)
    # From the end, so that the places of list items stay true; a piece goes with its whole.
    for path in sorted(removed, key=lambda item: [str(p).zfill(4) for p in item], reverse=True):
        if not any(path[:size] in removed for size in range(1, len(path))):
            changed = remove_at(data, path) or changed
    return changed
