"""Resolve, check and name checkout layout templates.

Stored copies keep only what the administrator wrote plus `based_on`, which is
always a built-in key: unspecified fields keep following that built-in, and a
deleted copy can never leave another one without its base.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Callable, Iterable, Mapping
from typing import Any

from pydantic import ValidationError

from bot.services.checkout_layout_builtins import (
    BUILTIN_LAYOUT_DATA,
    BUILTIN_LAYOUTS,
    CLASSIC_KEY,
)
from bot.services.checkout_layout_schema import (
    ADDED_CHECKOUT_BLOCKS,
    CHECKOUT_BLOCK_VIEWS,
    CHECKOUT_SCENARIO_BLOCKS,
    CHECKOUT_SCREEN_ONLY_VIEWS,
    CHECKOUT_SCREEN_OWN_BLOCKS,
    REPEATABLE_BLOCKS,
    REQUIRED_BASE_BLOCKS,
    SCENARIO_REQUIRED_BLOCKS,
    CheckoutBlock,
    CheckoutLayout,
    CheckoutLayoutDraft,
    CheckoutScenarioOverride,
)
from config.tariffs_config import TariffsConfig

# Path segments of the admin API that can never be layout keys.
RESERVED_LAYOUT_KEYS = frozenset({*BUILTIN_LAYOUTS, "active", "import", "assets", "new"})
# Objects merged field by field. A draft's `tariffs` and `scenarios` replace the base's
# whole: a copy keeps exactly the screens and tariff looks its owner left, so a screen set
# back to "as in purchase" never returns from the template it was copied from. What a
# screen's entry leaves out follows the template itself (typography is partial over it).
_MERGED_FIELDS = ("window", "typography", "surface")
_DRAFT_IDENTITY = ("key", "name", "based_on")
_KEY_LIMIT = 40
_PATH_PART = re.compile(r"[A-Za-z0-9_-]+")
# Haptics of templates saved before it existed: they never vibrated.
LEGACY_HAPTICS = "off"
# A template that writes down every one of these fields but no `backdrop` was saved or
# exported before backdrops existed: it had no light, whatever its base has now.
LEGACY_BACKDROP = "none"
_WHOLE_FIELDS = frozenset(
    name for name, field in CheckoutLayout.model_fields.items() if field.is_required()
) - set(_DRAFT_IDENTITY)
_PYDANTIC_TAGS = frozenset({"int", "str", "bool", "float", "dict", "list", "none"})


class CheckoutLayoutError(ValueError):
    """A template that cannot be saved; `path` points at the offending field."""

    def __init__(self, path: str, message: str) -> None:
        super().__init__(message)
        self.path = path
        self.message = message


def error_from_validation(exc: ValidationError, prefix: str = "") -> CheckoutLayoutError:
    errors = exc.errors()
    if not errors:
        return CheckoutLayoutError(prefix, "invalid value")
    parts = [prefix] if prefix else []
    for part in errors[0]["loc"]:
        # Union branches and dict keys add pydantic tags such as "int" or "[key]".
        text = str(part)
        if not _PATH_PART.fullmatch(text) or text in _PYDANTIC_TAGS:
            break
        parts.append(text)
    return CheckoutLayoutError(".".join(parts), errors[0]["msg"])


def is_builtin(key: str | None) -> bool:
    return key in BUILTIN_LAYOUTS


def builtin_layout(key: str) -> CheckoutLayout:
    """A built-in exactly as served: normalized like any stored copy."""

    return RESOLVED_BUILTINS[key]


def merge_layout(base: Mapping[str, Any], draft: Mapping[str, Any]) -> dict[str, Any]:
    """Overlay a draft on a full layout: objects merge by field, block lists replace."""

    merged = dict(base)
    for field, value in draft.items():
        if value is None:
            continue
        if field in _MERGED_FIELDS and isinstance(value, Mapping):
            merged[field] = {**dict(base.get(field) or {}), **value}
        else:
            merged[field] = value
    return merged


def _check_blocks(
    blocks: Iterable[tuple[int, CheckoutBlock]], path: str, scenario: str, required: Iterable[str]
) -> None:
    """Check a screen's blocks; each comes with its index in the list the client sent."""

    seen: set[str] = set()
    for index, block in blocks:
        if block.type in seen and block.type not in REPEATABLE_BLOCKS:
            raise CheckoutLayoutError(f"{path}.{index}.type", f"duplicate block {block.type!r}")
        seen.add(block.type)
        screens = CHECKOUT_SCREEN_ONLY_VIEWS.get(block.type, {}).get(block.view or "")
        if screens is not None and scenario not in screens:
            raise CheckoutLayoutError(
                f"{path}.{index}.view",
                f"view {block.view!r} of block {block.type!r} works only on {', '.join(screens)}",
            )
    for block_type in required:
        if block_type not in seen:
            raise CheckoutLayoutError(path, f"required block {block_type!r} is missing")


def _with_screen_blocks(scenario: str, blocks: list[CheckoutBlock]) -> list[CheckoutBlock]:
    """Add the blocks only this screen draws to a list without its required one."""

    own = CHECKOUT_SCREEN_OWN_BLOCKS.get(scenario)
    types = {block.type for block in blocks}
    if own is None or own.blocks[-1] in types:
        return blocks
    missing = [
        CheckoutBlock.model_validate({"type": name, "view": CHECKOUT_BLOCK_VIEWS[name][0]})
        for name in own.blocks
        if name not in types
    ]
    anchor = next(
        (index for index, block in enumerate(blocks) if block.type in own.before), len(blocks)
    )
    return [*blocks[:anchor], *missing, *blocks[anchor:]]


def _dumped_on(scenario: str, blocks: Iterable[CheckoutBlock]) -> list[dict[str, Any]]:
    """The blocks a screen shows, as plain data: default views named, empty words left out."""

    shown: list[dict[str, Any]] = []
    for block in blocks:
        if not _shown_on(scenario, block.type):
            continue
        data = block.model_dump(exclude_none=True)
        data.setdefault("view", CHECKOUT_BLOCK_VIEWS[block.type][0])
        for field in ("text", "label"):
            words = {lang: text for lang, text in (data.pop(field, None) or {}).items() if text}
            if words:
                data[field] = words
        shown.append(data)
    return shown


def _inherited_blocks(scenario: str, blocks: Iterable[CheckoutBlock]) -> list[CheckoutBlock]:
    """What a screen without a list of its own shows (`inheritedScreenBlocks` in resolve.ts).

    Free texts and captions belong to the screen they were written for: they stay on purchase.
    """

    own = [block.model_copy(update={"label": None}) for block in blocks if block.type != "text"]
    return _with_screen_blocks(scenario, own)


def _shown_on(scenario: str, block_type: str) -> bool:
    """A block the screen can show."""

    return block_type in CHECKOUT_SCENARIO_BLOCKS[scenario]


def _screen_required(scenario: str) -> tuple[str, ...]:
    """Blocks a screen's own list must keep; the ones of that screen alone are added instead."""

    return tuple(
        block for block in SCENARIO_REQUIRED_BLOCKS[scenario] if block not in ADDED_CHECKOUT_BLOCKS
    )


def _fitted_to_screen(scenario: str, override: CheckoutScenarioOverride) -> dict[str, Any]:
    """What changes so that a screen's entry holds its blocks and no others.

    Blocks and hide entries the screen cannot show are dropped and the blocks of that
    screen alone are added, so templates of earlier versions keep loading.
    """

    update: dict[str, Any] = {}
    if override.blocks is not None:
        shown = [block for block in override.blocks if _shown_on(scenario, block.type)]
        blocks = _with_screen_blocks(scenario, shown)
        if blocks != override.blocks:
            update["blocks"] = blocks
    if override.hide:
        hide = [block for block in override.hide if block in CHECKOUT_SCENARIO_BLOCKS[scenario]]
        if len(hide) != len(override.hide):
            update["hide"] = hide or None
    return update


def normalize_layout(layout: CheckoutLayout) -> CheckoutLayout:
    """Enforce required blocks and the views each screen can draw.

    A screen's own block list and hidden blocks keep only what that screen can
    show (`CHECKOUT_SCENARIO_BLOCKS`) and must hold the blocks that screen
    cannot be paid without; the blocks only that screen draws are added when
    missing (`CHECKOUT_SCREEN_OWN_BLOCKS`).
    """

    _check_blocks(enumerate(layout.blocks), "blocks", "first_purchase", REQUIRED_BASE_BLOCKS)
    scenarios = dict(layout.scenarios)
    for name, override in scenarios.items():
        if override.blocks is not None:
            shown = [
                (index, block)
                for index, block in enumerate(override.blocks)
                if _shown_on(name, block.type)
            ]
            _check_blocks(shown, f"scenarios.{name}.blocks", name, _screen_required(name))
    change = scenarios.get("tariff_change")
    if change and change.blocks is not None:
        followed = _inherited_blocks("tariff_change", layout.blocks)
        # Compared by the blocks a tariff change shows: later versions dropped the rest.
        if _dumped_on("tariff_change", change.blocks) == _dumped_on("tariff_change", followed):
            # Written by earlier versions for every template: purchase blocks plus the
            # transition choice. Only a list that the screen draws the same way without is
            # dropped, so words its owner put there are never lost.
            rest = change.model_dump(exclude_none=True, exclude={"blocks"})
            if rest:
                scenarios["tariff_change"] = CheckoutScenarioOverride.model_validate(rest)
            else:
                del scenarios["tariff_change"]
    for name, override in list(scenarios.items()):
        update = _fitted_to_screen(name, override)
        hide = update.get("hide", override.hide)
        if hide:
            kept = [block for block in hide if block not in SCENARIO_REQUIRED_BLOCKS[name]]
            update["hide"] = kept or None
        if update:
            scenarios[name] = override.model_copy(update=update)
    return layout.model_copy(update={"scenarios": scenarios})


def resolve_layout(
    draft: CheckoutLayoutDraft | Mapping[str, Any],
    *,
    key: str,
    name: Mapping[str, str] | None = None,
) -> CheckoutLayout:
    """Merge a draft over its built-in base, validate and normalize the result."""

    if not isinstance(draft, CheckoutLayoutDraft):
        try:
            draft = CheckoutLayoutDraft.model_validate(draft)
        except ValidationError as exc:
            raise error_from_validation(exc) from exc
    based_on = draft.based_on or CLASSIC_KEY
    if not is_builtin(based_on):
        raise CheckoutLayoutError("based_on", f"unknown base layout {based_on!r}")
    values = draft.model_dump(exclude_none=True, exclude=set(_DRAFT_IDENTITY))
    if values.keys() >= _WHOLE_FIELDS:
        values.setdefault("backdrop", LEGACY_BACKDROP)
    merged = merge_layout(BUILTIN_LAYOUT_DATA[based_on], values)
    merged.update(
        {
            "key": key,
            "name": dict(name if name is not None else (draft.name or {})),
            "based_on": draft.based_on,
            "schema_version": 1,
        }
    )
    try:
        layout = CheckoutLayout.model_validate(merged)
    except ValidationError as exc:
        raise error_from_validation(exc) from exc
    return normalize_layout(layout)


def layout_payload(layout: CheckoutLayout) -> dict[str, Any]:
    """JSON for clients: optional fields are omitted rather than null, as in layout.ts."""

    return layout.model_dump(mode="json", exclude_none=True) | {"based_on": layout.based_on}


def layout_for_tariffs(
    payload: dict[str, Any] | None, tariffs_config: TariffsConfig | None
) -> dict[str, Any] | None:
    """A served layout whose tariff looks follow renamed tariffs.

    A look is stored under the key its tariff had then; the Mini App looks it up by
    the current key. A look set under the current key wins, then the latest old one
    (a rename appends its old key to `legacy_keys`).
    """

    looks = payload.get("tariffs") if payload else None
    if payload is None or not looks or tariffs_config is None:
        return payload
    moved: dict[str, Any] = {}
    old_keys: set[str] = set()
    for tariff in tariffs_config.tariffs:
        used = [key for key in (*tariff.legacy_keys, tariff.key) if key in looks]
        old_keys.update(key for key in used if key != tariff.key)
        if used:
            moved[tariff.key] = looks[used[-1]]
    if not old_keys:
        return payload
    kept = {key: look for key, look in looks.items() if key not in old_keys}
    return {**payload, "tariffs": {**kept, **moved}}


def classic_layout_for(
    display_mode: str, *, addons_expanded: bool = False, animate_values: bool = True
) -> CheckoutLayout:
    """Classic as this store draws it, with the store settings its editor changes.

    `buttons` shows payment methods as a grid, the add-on editor may start open
    and prices may change without rolling. Other templates hold all three
    themselves; a copy of classic must not change how the store's checkout looks.
    """

    classic = builtin_layout(CLASSIC_KEY)
    updates: dict[str, dict[str, Any]] = {}
    if display_mode == "buttons":
        updates["methods"] = {"view": "grid"}
    if addons_expanded:
        updates["addons"] = {"expanded": True}
    if not updates and animate_values == classic.animate_values:
        return classic
    blocks = [
        block.model_copy(update=updates[block.type]) if block.type in updates else block
        for block in classic.blocks
    ]
    return classic.model_copy(update={"blocks": blocks, "animate_values": animate_values})


def stored_draft(
    draft: CheckoutLayoutDraft, layout: CheckoutLayout | None = None
) -> dict[str, Any]:
    """The part of a draft kept in the `layout` column (identity lives in columns).

    With the resolved `layout`, haptics is always written down: a stored row
    without it was saved before haptics existed and loads silent
    (`legacy_stored_draft`), whatever its base does now.
    """

    stored = draft.model_dump(mode="json", exclude_none=True, exclude=set(_DRAFT_IDENTITY))
    if layout is not None:
        stored.setdefault("haptics", layout.haptics)
    return stored


def legacy_stored_draft(stored: Mapping[str, Any]) -> dict[str, Any]:
    """A stored row as a draft; rows saved before haptics existed stay silent."""

    return {"haptics": LEGACY_HAPTICS, **stored}


def flatten_draft(
    draft: CheckoutLayoutDraft,
    base: CheckoutLayout | None,
) -> CheckoutLayoutDraft:
    """Re-base a draft on a stored layout onto that layout's own built-in root."""

    if base is None:
        return draft
    inherited = base.model_dump(mode="json", exclude_none=True, exclude=set(_DRAFT_IDENTITY))
    merged = merge_layout(inherited, stored_draft(draft))
    merged.update({"key": draft.key, "name": draft.name, "based_on": base.based_on or CLASSIC_KEY})
    return CheckoutLayoutDraft.model_validate(merged)


def slugify_key(text: str) -> str:
    ascii_text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    slug = re.sub(r"[^a-z0-9]+", "-", ascii_text.lower()).strip("-_")
    return slug[:_KEY_LIMIT].rstrip("-_")


def unique_layout_key(candidates: Iterable[str], taken: Callable[[str], bool]) -> str:
    """The first candidate that gives a key, numbered when that key is already used."""

    stem = next((slug for slug in map(slugify_key, candidates) if slug), "layout")
    if stem not in RESERVED_LAYOUT_KEYS and not taken(stem):
        return stem
    for number in range(2, 10_000):
        suffix = f"-{number}"
        key = f"{stem[: _KEY_LIMIT - len(suffix)].rstrip('-_')}{suffix}"
        if key not in RESERVED_LAYOUT_KEYS and not taken(key):
            return key
    raise CheckoutLayoutError("key", "no free layout key")


RESOLVED_BUILTINS: dict[str, CheckoutLayout] = {
    key: normalize_layout(layout) for key, layout in BUILTIN_LAYOUTS.items()
}
