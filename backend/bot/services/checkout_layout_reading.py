"""Read stored checkout layouts field by field.

Saving is strict, reading is not: after a rollback a row may hold fields and values of
a newer version. Everything this version understands is kept, the rest is the base's,
and the row is marked so that nobody saves over it without knowing (layouts in the Mini
App are read the same way, see `normalizeCheckoutLayout` in resolve.ts).
"""

from __future__ import annotations

import copy
from collections.abc import Mapping
from typing import Any, Literal, NamedTuple

from pydantic import ValidationError

from bot.services.checkout_layout_builtins import CLASSIC_KEY
from bot.services.checkout_layout_schema import (
    CHECKOUT_BLOCK_VIEWS,
    CHECKOUT_PICTURE_PREFIX,
    CHECKOUT_SCENARIO_BLOCKS,
    REQUIRED_BASE_BLOCKS,
    SCENARIO_REQUIRED_BLOCKS,
    CheckoutLayout,
    CheckoutLayoutDraft,
    known_picture,
)
from bot.services.checkout_layouts import (
    CheckoutLayoutError,
    builtin_layout,
    is_builtin,
    legacy_stored_draft,
    resolve_layout,
)

# `partial`: something of a newer version was left out; `broken`: the row has no base
# this version knows or is not a template at all.
CheckoutLayoutState = Literal["ok", "partial", "broken"]
# Every round takes at least one value out; a template never holds this many.
_MAX_ROUNDS = 500


class StoredLayout(NamedTuple):
    layout: CheckoutLayout
    state: CheckoutLayoutState


type _Path = tuple[str | int, ...]


def _at(data: Any, path: _Path) -> Any:
    for part in path:
        data = data[part]
    return data


def _existing(data: Any, loc: tuple[int | str, ...]) -> _Path:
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


def _remove(data: dict[str, Any], path: _Path) -> bool:
    if not path:
        return False
    del _at(data, path[:-1])[path[-1]]
    return True


def _drop_invalid(data: dict[str, Any], exc: ValidationError) -> bool:
    """Take out what validation refused: the smallest piece that holds each error."""

    removed: set[_Path] = set()
    changed = False
    for error in exc.errors():
        path = _existing(data, error["loc"])
        limit = (error.get("ctx") or {}).get("max_length")
        value = _at(data, path)
        if error["type"] in {"too_long", "string_too_long"} and isinstance(limit, int):
            # As in the Mini App: the beginning of a long text or list is still good.
            kept = dict(list(value.items())[:limit]) if isinstance(value, dict) else value[:limit]
            if path and isinstance(value, str):
                kept = value.strip()[:limit]
            if path:
                _at(data, path[:-1])[path[-1]] = kept
                changed = True
            continue
        if isinstance(value, dict) and error["type"] == "value_error" and "type" in value:
            # The block itself is known, its view or its facts are not.
            known = value.get("view") in (None, *CHECKOUT_BLOCK_VIEWS.get(value["type"], ()))
            path = (*path, "show" if known else "view")
        removed.add(path)
    # From the end, so that the places of list items stay true; a piece goes with its whole.
    for path in sorted(removed, key=lambda item: [str(p).zfill(4) for p in item], reverse=True):
        if not any(path[:size] in removed for size in range(1, len(path))):
            changed = _remove(data, path) or changed
    return changed


def _mend_blocks(data: dict[str, Any], error_path: str) -> bool:
    """Make a block list usable: no second copies or foreign views, every required block."""

    parts: _Path = tuple(int(part) if part.isdigit() else part for part in error_path.split("."))
    path = _existing(data, parts)
    if "blocks" not in path:
        return False
    if path[-1] == "view":
        return _remove(data, path)
    if path[-1] != "blocks":
        return _remove(data, path[: path.index("blocks") + 2])
    blocks = _at(data, path)
    scenario = str(path[1]) if path[0] == "scenarios" else "first_purchase"
    required = SCENARIO_REQUIRED_BLOCKS[scenario] if len(path) > 1 else REQUIRED_BASE_BLOCKS
    order = CHECKOUT_SCENARIO_BLOCKS[scenario]
    missing = [name for name in required if all(block["type"] != name for block in blocks)]
    for name in missing:
        later = order[order.index(name) + 1 :]
        at = next(
            (
                index
                for index, block in enumerate(blocks)
                if block["type"] in later and block["type"] not in {"text", "divider"}
            ),
            len(blocks),
        )
        blocks.insert(0 if name == "header" else at, {"type": name})
    return bool(missing)


def _without_unknown_pictures(node: Any) -> bool:
    """Take out names of pictures this version does not draw (it shows the automatic one)."""

    if not isinstance(node, dict):
        return False
    unknown = [
        field
        for field in ("image", "picture")
        if str(node.get(field)).startswith(CHECKOUT_PICTURE_PREFIX)
        and known_picture(node[field]) is None
    ]
    for field in unknown:
        del node[field]
    below = [_without_unknown_pictures(value) for value in node.values()]
    return bool(unknown) or any(below)


def read_stored_layout(
    *, key: str, name: object, based_on: str | None, stored: Any
) -> StoredLayout:
    """A stored template with everything this version understands of it."""

    state: CheckoutLayoutState = "ok"
    base = based_on if based_on is not None else CLASSIC_KEY
    if not is_builtin(base) or not isinstance(stored, Mapping | None):
        state = "broken"
        base = base if is_builtin(base) else CLASSIC_KEY
        stored = stored if isinstance(stored, Mapping) else {}
    data: dict[str, Any] = {
        **legacy_stored_draft(copy.deepcopy(dict(stored or {}))),
        "name": dict(name) if isinstance(name, Mapping) else {},
        "based_on": base,
    }
    partial = _without_unknown_pictures(data) or not isinstance(name, Mapping | None)
    for _ in range(_MAX_ROUNDS):
        try:
            layout = resolve_layout(CheckoutLayoutDraft.model_validate(data), key=key)
        except ValidationError as exc:
            mended = _drop_invalid(data, exc)
        except CheckoutLayoutError as exc:
            mended = _mend_blocks(data, exc.path)
        else:
            if state == "ok" and partial:
                state = "partial"
            return StoredLayout(layout, state)
        partial = True
        if not mended:
            break
    layout = builtin_layout(base).model_copy(update={"key": key, "name": {}, "based_on": base})
    return StoredLayout(layout, "broken")
