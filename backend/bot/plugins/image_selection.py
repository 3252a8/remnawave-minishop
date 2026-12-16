"""Which packages in the shared store an image selected for itself.

The built-in blacklist and the package of a derivative image arrive with the
image. During an update the next image's one-shot migration selects its own
builds while the previous image still runs, so a launcher has to tell a
generation it can start from one that belongs to another image.
"""

from __future__ import annotations

import hashlib
import json
import os
import zipfile
from functools import lru_cache
from pathlib import Path
from typing import Any

from .shipped import blacklist_installation, is_bundled


@lru_cache(maxsize=4)
def _archive_identity(name: str, _mtime_ns: int, _size: int) -> tuple[str, str] | None:
    path = Path(name)
    try:
        with zipfile.ZipFile(path) as archive:
            manifest = json.loads(archive.read("plugin.json"))
        with path.open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
    except (OSError, KeyError, ValueError, zipfile.BadZipFile):
        return None
    plugin_id = manifest.get("id") if isinstance(manifest, dict) else None
    return (plugin_id, digest) if isinstance(plugin_id, str) else None


def image_archive() -> tuple[str, str] | None:
    """Plugin id and digest of the package this derivative image carries."""
    name = os.environ.get("MINISHOP_BUNDLED_PLUGIN_ARCHIVE")
    if not name:
        return None
    try:
        stat = Path(name).stat()
    except OSError:
        return None
    return _archive_identity(name, stat.st_mtime_ns, stat.st_size)


def _from_image(plugin_id: str, entry: dict[str, Any]) -> bool:
    return not is_bundled(plugin_id, entry) and (entry.get("source") or {}).get("kind") == "image"


def image_selection(state: dict[str, Any]) -> dict[str, str]:
    """Digests an image selects for itself when its migration or backend starts.

    A disabled built-in package is left out: selecting another build of it does
    not start a new generation. A derivative image package always does.
    """
    return {
        plugin_id: entry["digest"]
        for plugin_id, entry in state["installations"].items()
        if (entry["enabled"] and is_bundled(plugin_id, entry)) or _from_image(plugin_id, entry)
    }


def replaced_selection(before: dict[str, str], after: dict[str, str]) -> bool:
    """Whether a build selected before was replaced by another build."""
    return any(
        plugin_id in after and after[plugin_id] != digest for plugin_id, digest in before.items()
    )


def image_serves_selection(state: dict[str, Any]) -> bool:
    """Whether this image carries every build selected for the packages it ships.

    An image that does not ship a package keeps using the stored release.
    """
    for plugin_id, digest in image_selection(state).items():
        if is_bundled(plugin_id, state["installations"][plugin_id]):
            shipped = blacklist_installation()
            if not shipped or digest != shipped["digest"]:
                return False
            continue
        archive = image_archive()
        if archive and archive[0] == plugin_id and archive[1] != digest:
            return False
    return True
