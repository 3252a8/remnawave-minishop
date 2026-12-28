"""A theme by its key, wherever its files are: a package of the library or a server folder.

Themes put into ``WEBAPP_THEMES_DIR`` by hand have no entry in the registry; the editor
copies and moves them as it does an installed package, and never changes the folder.
"""

from __future__ import annotations

from pathlib import Path

from config.webapp_themes_models import WebappTheme

from .compat import read_metadata
from .models import BUILTINS, InstalledTheme, PackageError, Registry
from .paths import confined
from .registry import legacy_preferences, owner_overrides

# A folder has no digest: it is not a stored package.
_NO_DIGEST = "0" * 64


def placed_folder(root: Path, key: str) -> tuple[Path, WebappTheme] | None:
    """The folder of a theme put on the server, by the key the catalogue shows it under."""
    # The store reads folders through this package.
    from config.webapp_themes_store import load_webapp_theme_file

    for path in sorted(root.glob("*/theme.json")):
        if path.parent.name.startswith("_") or path.parent.name in BUILTINS:
            continue
        theme = load_webapp_theme_file(path)
        if theme is not None and theme.key == key:
            return path.parent, theme
    return None


def theme_source(root: Path, state: Registry, key: str) -> tuple[Path, InstalledTheme]:
    """The folder of a theme's files and its entry; for a folder on the server the entry
    is made up of its ``theme.json`` and the owner's changes over it."""
    if entry := state.entries.get(key):
        return confined(root, f"_packages/{entry.digest}"), entry
    placed = None if key in BUILTINS or key in state.removed else placed_folder(root, key)
    if placed is None:
        raise PackageError("theme_not_found", key, 404)
    folder, theme = placed
    if folder.is_symlink():
        raise PackageError("unsafe_path", folder.name)
    saved = state.preferences.get(key)
    shown = legacy_preferences(theme, saved, state.preference_bases.get(key)) if saved else theme
    return folder, InstalledTheme.model_validate(
        {
            "digest": _NO_DIGEST,
            "metadata": read_metadata(folder).model_dump(),
            "installed_at": 0,
            "original": theme.model_dump(mode="json"),
            "overrides": owner_overrides(theme, shown),
        }
    )
