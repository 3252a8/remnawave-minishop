"""The files of the registry, written so that a core without the theme editor starts too.

The older core reads ``current.json`` strictly: one field it does not know, and the whole
shop answers 500. So that file holds only what the older core can read (``older_core.py``).
The rest lives beside it in ``editor.json``, which the older core does not look at: the
themes of the editor and the versions of installed packages it would refuse (theme_api 2,
JavaScript over the parts of the contract):

- A shop that has nothing of the kind has ``current.json`` alone, as before.
- Otherwise ``editor.json`` is the whole registry and names the ``current.json`` it goes
  with by its hash: both the one it replaces and the one written right after it. Its own
  replacement is the single commit point, a stop between the two files loses nothing.
- ``current.json`` whose hash is neither was written by the older core meanwhile: its
  word stands, and what it was not shown joins it again.
"""

from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path

from .models import InstalledTheme, InstalledVersion, PackageError, Registry, StrictModel
from .older_core import older_core_reads
from .paths import atomic_bytes, confined, read_json

CURRENT = "_registry/current.json"
EDITOR = "_registry/editor.json"
# The move of the shop's settings into themes (settings_move.py) was made.
MOVED_MARK = "_registry/settings-moved.json"
MAX_REGISTRY = 8 * 1024 * 1024
# The older core deletes the packages its registry does not name. It keeps the retired
# ones until their time, so the packages it is not shown are retired for it.
_KEPT_FOR = 10 * 365 * 86400


class EditorRegistry(StrictModel):
    state: Registry
    # sha256 of the current.json this file goes with: the replaced one and the new one.
    current: list[str]


def _bytes(root: Path, name: str) -> bytes:
    path = confined(root, name)
    if not path.exists():
        return b""
    if path.stat().st_size > MAX_REGISTRY:
        raise PackageError("registry_invalid", status=500)
    return path.read_bytes()


def _hash(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def _older(content: bytes) -> Registry:
    return Registry.model_validate_json(content) if content else Registry()


def registry_bytes(state: Registry) -> bytes:
    """The registry as a file: a field that says nothing (its default) is left out."""
    data = state.model_dump(mode="json", exclude_defaults=True)
    whole = {"schema_version": state.schema_version, "generation": state.generation, **data}
    return (json.dumps(whole, ensure_ascii=False, indent=2) + "\n").encode("utf-8")


def _hidden(state: Registry) -> dict[str, dict[str, InstalledVersion]]:
    """The versions the older core cannot read: theme → package digest → version."""
    found = {
        key: {
            version.digest: version
            for version in [entry, *entry.history]
            if not older_core_reads(version)
        }
        for key, entry in state.entries.items()
    }
    return {key: versions for key, versions in found.items() if versions}


def _is_default(entry: InstalledTheme | None) -> bool:
    return bool(entry and entry.overrides.get("default"))


def _as_version(entry: InstalledVersion) -> InstalledVersion:
    return InstalledVersion.model_validate(
        entry.model_dump(exclude={"overrides", "history", "adopted_digest", "preview_override"})
    )


def _shown(entry: InstalledTheme) -> InstalledTheme | None:
    """The theme as the older core is to have it: the newest version it can read is the
    installed one; nothing when there is none."""
    readable = [version for version in [entry, *entry.history] if older_core_reads(version)]
    if not readable:
        return None
    if readable[0] is entry:
        return entry.model_copy(update={"history": readable[1:]}, deep=True)
    own = {
        "overrides": entry.overrides,
        "adopted_digest": entry.adopted_digest,
        "preview_override": entry.preview_override,
    }
    return InstalledTheme.model_validate(
        {**readable[0].model_dump(), **own, "history": [v.model_dump() for v in readable[1:]]}
    )


def older_view(state: Registry, before: Registry) -> Registry:
    """What the older core is to read; ``before`` is what it would have read until now.

    The built-in themes stay as the shop had them before their changes moved into themes
    of the editor. While a theme it cannot read is active, the theme active before it is.
    """
    view = state.model_copy(deep=True)
    until = time.time() + _KEPT_FOR
    for key, versions in _hidden(state).items():
        view.retired.setdefault(key, {}).update(dict.fromkeys(versions, until))
    shown = {key: _shown(entry) for key, entry in state.entries.items()}
    view.entries = {key: entry for key, entry in shown.items() if entry is not None}
    active_hidden = any(
        _is_default(entry) and key not in view.entries for key, entry in state.entries.items()
    )
    if active_hidden:
        for key, entry in view.entries.items():
            entry.overrides["default"] = _is_default(before.entries.get(key))
    view.preferences = {
        key: theme.model_copy(
            update={}
            if active_hidden or key not in state.preferences
            else {"default": state.preferences[key].default}
        )
        for key, theme in before.preferences.items()
        if key not in view.entries
    }
    view.preference_bases = {
        key: base for key, base in before.preference_bases.items() if key in view.preferences
    }
    return view


def _with_kept(theirs: InstalledTheme, kept: InstalledTheme) -> InstalledTheme:
    """A theme after the older core, with the versions it was not shown and with what it
    dropped from the descriptors of those it was (it does not know their newer fields)."""
    versions = {version.digest: version for version in [kept, *kept.history]}
    shown = _shown(kept)
    if shown and theirs.digest == shown.digest and theirs.digest != kept.digest:
        # The older core went on with the version it was given: the newer one returns.
        return kept.model_copy(
            update={
                "overrides": theirs.overrides,
                "adopted_digest": theirs.adopted_digest,
                "preview_override": theirs.preview_override,
            }
        )
    entry = theirs.model_copy(deep=True)
    for version in [entry, *entry.history]:
        if known := versions.get(version.digest):
            version.original = known.original
    # Each hidden version goes after the one it followed; a theme installed there over a
    # hidden one keeps it as an earlier version.
    order = list(versions)
    for index, digest in enumerate(order):
        if older_core_reads(versions[digest]):
            continue
        present = [entry.digest, *(version.digest for version in entry.history)]
        earlier = [present.index(item) for item in order[:index] if item in present]
        place = earlier[-1] if earlier else len(entry.history)
        entry.history.insert(place, _as_version(versions[digest]))
    entry.history = entry.history[:5]
    return entry


def _after_older_core(older: Registry, kept: Registry) -> Registry:
    """The older core ran and wrote its registry: what it was not shown joins it again."""
    state = older.model_copy(deep=True)
    hidden = _hidden(kept)
    for key, entry in kept.entries.items():
        theirs = state.entries.get(key)
        if theirs is not None:
            state.entries[key] = _with_kept(theirs, entry)
        elif _shown(entry) is None:
            state.entries[key] = entry.model_copy(
                update={"overrides": {**entry.overrides, "default": False}}
            )
            state.preferences.pop(key, None)
            state.preference_bases.pop(key, None)
        # Else the owner deleted the theme there.
        if key in state.retired:
            state.retired[key] = {
                digest: until
                for digest, until in state.retired[key].items()
                if digest not in hidden.get(key, {})
            }
    state.generation = max(older.generation, kept.generation)
    return state


def read_state(root: Path) -> Registry:
    while True:
        current, editor = _bytes(root, CURRENT), _bytes(root, EDITOR)
        if not editor:
            return _older(current)
        kept = EditorRegistry.model_validate_json(editor)
        if _hash(current) in kept.current:
            return kept.state
        if (current, editor) == (_bytes(root, CURRENT), _bytes(root, EDITOR)):
            return _after_older_core(_older(current), kept.state)
        # Pages read without the lock: this core wrote twice between the two files.


def write_state(root: Path, state: Registry, *, older_from: Path | None = None) -> None:
    """``older_from``: the folder whose ``current.json`` says what the older core had, when
    the state comes from there (a backup) and not from ``root``."""
    replaced, new = _bytes(root, CURRENT), registry_bytes(state)
    editor = b""
    if _hidden(state) or confined(root, EDITOR).exists():
        before = _older(_bytes(older_from, CURRENT) if older_from else replaced)
        new = registry_bytes(older_view(state, before))
        pair = EditorRegistry(state=state, current=[_hash(replaced), _hash(new)])
        data = pair.model_dump(mode="json", exclude_defaults=True)
        editor = json.dumps(data, ensure_ascii=False).encode("utf-8")
    if max(len(new), len(editor)) > MAX_REGISTRY:
        # Written, it could not be read again and the whole shop would answer 500.
        raise PackageError("theme_storage_full", status=507)
    if editor:
        atomic_bytes(confined(root, EDITOR), editor)
    atomic_bytes(confined(root, CURRENT), new)


def written_by_older_core(root: Path) -> bool:
    """Whether ``current.json`` is the older core's: it writes every field, this one never
    writes a default."""
    content = _bytes(root, CURRENT)
    return bool(content) and registry_bytes(_older(content)) != content


def _moved_mark(root: Path) -> dict[str, object]:
    path = confined(root, MOVED_MARK)
    try:
        mark = read_json(path) if path.is_file() else None
    except (OSError, ValueError):
        return {}
    return mark if isinstance(mark, dict) else {}


def settings_moved(root: Path) -> int:
    """The version of the move of the shop's settings into themes; 0 when it was not made."""
    version = _moved_mark(root).get("version")
    return version if isinstance(version, int) else 0


def moved_themes(root: Path) -> dict[str, str]:
    """A built-in theme → the theme of the editor its changes became in the move."""
    moved = _moved_mark(root).get("moved")
    return {str(key): str(value) for key, value in moved.items()} if isinstance(moved, dict) else {}


def mark_settings_moved(
    root: Path, version: int, moved: dict[str, str] | None = None, *, replace: bool = False
) -> None:
    previous = {} if replace else moved_themes(root)
    mark = {"version": version, "moved": {**previous, **(moved or {})}}
    atomic_bytes(confined(root, MOVED_MARK), json.dumps(mark).encode())
