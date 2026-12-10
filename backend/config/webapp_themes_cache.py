"""Reuse the resolved theme catalog while the theme directory is unchanged.

Resolving re-reads every theme descriptor and parses the variables of every
theme stylesheet: about 54 ms of CPU on a store with a few installed themes
(495 files). The storefront resolves it several times per visit — the HTML
page, the profile, every theme JavaScript check — so read paths reuse the last
result while a stat walk of the directory (about 6 ms for the same 495 files)
finds no change. Admin write paths keep calling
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

type _Fingerprint = tuple[tuple[str, str, int, int, int, int], ...]
_cache: dict[tuple[str, str, str | None], tuple[_Fingerprint, WebappThemesConfig]] = {}
_lock = threading.Lock()


def _theme_dir_fingerprint(root: Path) -> tuple[_Fingerprint, int]:
    files = []
    newest = 0
    for directory, dirs, names in os.walk(root):
        dirs.sort()
        for name in sorted(names):
            try:
                stat = os.stat(os.path.join(directory, name))
            except OSError:
                continue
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
    return tuple(files), newest


def cached_webapp_themes_catalog(
    *,
    theme_dir: str | Path,
    primary_accent: str,
    env_default_theme: str | None,
) -> WebappThemesConfig:
    """``resolved_webapp_themes_catalog`` for read paths; each caller gets its own copy."""
    root = Path(theme_dir).expanduser()
    key = (str(root), primary_accent, env_default_theme)
    fingerprint, newest = _theme_dir_fingerprint(root)
    with _lock:
        cached = _cache.get(key)
    if cached is not None and cached[0] == fingerprint:
        return cached[1].model_copy(deep=True)
    catalog = resolved_webapp_themes_catalog(
        theme_dir=theme_dir,
        primary_accent=primary_accent,
        env_default_theme=env_default_theme,
    )
    # The fingerprint taken before resolving: if resolving seeded descriptors,
    # the next call sees a change and resolves once more.
    with _lock:
        if time.time_ns() - newest > _SETTLE_NS:
            _cache[key] = (fingerprint, catalog.model_copy(deep=True))
        else:
            _cache.pop(key, None)
    return catalog
