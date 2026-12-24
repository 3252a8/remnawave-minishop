"""Reclaim superseded signed releases while holding the shared package registry lock."""

from __future__ import annotations

import logging
import shutil
from pathlib import Path
from typing import Any

from .packages import IDENTIFIER, SHA256
from .shipped import is_bundled

logger = logging.getLogger(__name__)


def _directory(path: Path) -> bool:
    return not path.is_symlink() and not path.is_junction() and path.is_dir()


def _prune_plugin(directory: Path, current: str, history: list[str]) -> None:
    if not _directory(directory) or not _directory(directory / current):
        return
    if not (directory / current / "plugin.json").is_file():
        return
    # Older stores already record completed installs. A rollback can select a
    # much older directory, so neither its mtime nor its version is the order.
    present = {path.name for path in directory.iterdir()}
    previous = None
    for digest in dict.fromkeys(reversed(history)):
        release = directory / digest
        retired = directory / f".retired-{digest}"
        try:
            if retired.name in present:
                if not _directory(retired):
                    continue
                shutil.rmtree(retired)
            if digest == current or digest not in present or not _directory(release):
                continue
            if previous is None:
                if not (release / "plugin.json").is_file():
                    continue
                previous = digest
                continue
            # Installers reuse an existing digest directory. Detach it atomically
            # so a crash during removal cannot leave a partial release to reuse.
            release.rename(retired)
            shutil.rmtree(retired)
        except OSError:
            logger.warning("Cannot retire plugin release %s", release, exc_info=True)


def prune_releases(root: Path, state: dict[str, Any]) -> None:
    """Keep the selected and preceding distinct release of each installed plugin."""
    operations = state.get("operations")
    if not isinstance(operations, list):
        return
    history: dict[str, list[str]] = {}
    for operation in operations:
        if not isinstance(operation, dict):
            continue
        plugin_id, digest = operation.get("plugin"), operation.get("digest")
        if (
            operation.get("action") == "install"
            and operation.get("status") == "completed"
            and isinstance(plugin_id, str)
            and IDENTIFIER.fullmatch(plugin_id)
            and isinstance(digest, str)
            and SHA256.fullmatch(digest)
        ):
            history.setdefault(plugin_id, []).append(digest)
    for plugin_id, digests in history.items():
        entry = state["installations"].get(plugin_id)
        if not isinstance(entry, dict) or is_bundled(plugin_id, entry):
            continue
        current = entry.get("digest")
        if current not in digests:
            continue
        try:
            releases = root / "releases"
            if not _directory(releases):
                return
            _prune_plugin(releases / plugin_id, current, digests)
        except OSError:
            logger.warning("Cannot inspect plugin releases for %s", plugin_id, exc_info=True)
