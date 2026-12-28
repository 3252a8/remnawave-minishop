"""Reuse the resolved theme catalog while the theme directory is unchanged.

Resolving re-reads every theme descriptor and parses theme stylesheets.
The HTML page, profile and JavaScript checks reuse the resolved catalog
while a metadata scan finds no change. Admin write paths keep calling
``resolved_webapp_themes_catalog`` directly.
"""

from __future__ import annotations

import os
import threading
import time
from pathlib import Path

from .webapp_themes_config import WebappThemesConfig, resolved_webapp_themes_catalog

# A file written this recently may still change without moving its timestamps
# (coarse file system clocks), so a directory that has one is not cached yet.
_SETTLE_NS = 2_000_000_000

# What the catalogue does not read. The theme editor writes its draft while the owner
# moves a slider: read as a change, every page of the cabinet would resolve it again.
_NOT_READ = frozenset({"_drafts", "_imports", "_compat", "_restore"})

type _Fingerprint = tuple[tuple[str, str, int, int, int, int], ...]
_cache: dict[tuple[str, str, str | None], tuple[_Fingerprint, WebappThemesConfig]] = {}
_lock = threading.Lock()


def _theme_dir_fingerprint(root: Path) -> tuple[_Fingerprint, int] | None:
    unreadable = False

    def mark_unreadable(_error: OSError) -> None:
        nonlocal unreadable
        unreadable = True

    files = []
    newest = 0
    for directory, dirs, names in os.walk(root, onerror=mark_unreadable):
        if directory == str(root):
            dirs[:] = [name for name in dirs if name not in _NOT_READ]
        dirs.sort()
        # The catalog can read through mounted links, which os.walk does not
        # reliably traverse. Keep those installations on the uncached path.
        for name in dirs:
            child = Path(directory) / name
            if child.is_symlink() or child.is_junction():
                return None
        for name in sorted(names):
            try:
                stat = os.stat(os.path.join(directory, name))
            except OSError:
                return None
            files.append(
                (
                    directory,
                    name,
                    stat.st_size,
                    stat.st_ino,
                    stat.st_mtime_ns,
                    stat.st_ctime_ns,
                )
            )
            newest = max(newest, stat.st_mtime_ns, stat.st_ctime_ns)
    return None if unreadable else (tuple(files), newest)


def cached_webapp_themes_catalog(
    *,
    theme_dir: str | Path,
    primary_accent: str,
    env_default_theme: str | None,
) -> WebappThemesConfig:
    """``resolved_webapp_themes_catalog`` for read paths; each caller gets its own copy."""
    root = Path(theme_dir).expanduser()
    key = (str(root), primary_accent, env_default_theme)
    snapshot = _theme_dir_fingerprint(root)
    with _lock:
        cached = _cache.get(key)
    if snapshot is not None and cached is not None and cached[0] == snapshot[0]:
        return cached[1].model_copy(deep=True)
    catalog = resolved_webapp_themes_catalog(
        theme_dir=theme_dir,
        primary_accent=primary_accent,
        env_default_theme=env_default_theme,
    )
    with _lock:
        if cached is not _cache.get(key):
            return catalog
        if snapshot is not None and time.time_ns() - snapshot[1] > _SETTLE_NS:
            _cache[key] = (snapshot[0], catalog.model_copy(deep=True))
        else:
            _cache.pop(key, None)
    return catalog
