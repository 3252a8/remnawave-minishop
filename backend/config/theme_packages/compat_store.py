"""Compatibility reports kept next to the packages of the theme library.

A report depends only on the files of a package and on the contract of the
core, so it is stored per package digest in ``_compat/<digest>.json`` and
reused until the contract changes (a new ``core`` stamp). It is not written
into ``_registry/current.json``: the registry is a strict model, and an older
core reading a newer field would reject the whole catalogue after a rollback.
"""

from __future__ import annotations

import functools
import logging
import threading
from collections import OrderedDict
from pathlib import Path

from config.webapp_themes_store import DEFAULT_THEMES_SOURCE_DIR

from .archive import content_digest
from .builder import package_theme_api
from .compat import CompatReport, CoreContract, check_folder, current_core
from .css import CUSTOM_LAYER
from .models import (
    BUILTINS,
    LEGACY_THEME_API,
    THEME_API,
    Candidate,
    LibraryOut,
    PackageError,
    Registry,
)
from .paths import atomic_bytes, confined
from .registry import css_layer, read_registry

logger = logging.getLogger(__name__)
_MEMORY_LIMIT = 64
_memory: OrderedDict[tuple[str, str], CompatReport] = OrderedDict()
_lock = threading.Lock()


def _remember(key: tuple[str, str], report: CompatReport) -> None:
    with _lock:
        _memory[key] = report
        _memory.move_to_end(key)
        while len(_memory) > _MEMORY_LIMIT:
            _memory.popitem(last=False)


def _recalled(key: tuple[str, str]) -> CompatReport | None:
    with _lock:
        report = _memory.get(key)
        if report is not None:
            _memory.move_to_end(key)
        return report


def _stored(root: Path, digest: str, core: CoreContract) -> CompatReport | None:
    try:
        path = confined(root, f"_compat/{digest}.json")
        if not path.is_file() or path.stat().st_size > 4 * 1024 * 1024:
            return None
        report = CompatReport.model_validate_json(path.read_bytes())
    except (OSError, ValueError, PackageError):
        return None
    return report if report.summary.core == core.stamp else None


def _store(root: Path, digest: str, report: CompatReport) -> None:
    try:
        atomic_bytes(
            confined(root, f"_compat/{digest}.json"), report.model_dump_json().encode("utf-8")
        )
    except (OSError, PackageError):
        # A read-only library still shows the report; it is recomputed next time.
        logger.debug("Theme compatibility report for %s was not stored", digest[:12])


def folder_report(
    root: Path,
    folder: Path,
    digest: str,
    *,
    theme_api: int | None = None,
    core: CoreContract | None = None,
    core_version: str = "",
    store: bool = True,
) -> CompatReport:
    """The report of a package folder whose content digest is ``digest``."""
    core = core or current_core()
    key = (digest, core.stamp)
    report = _recalled(key)
    if report is None:
        report = _stored(root, digest, core) if store else None
        if report is None:
            report = check_folder(folder, core, theme_api=theme_api)
            if store:
                _store(root, digest, report)
        _remember(key, report)
    # The stamp decides validity; the label names the core that serves it now.
    summary = report.summary.model_copy(update={"core_version": core_version})
    return report.model_copy(update={"summary": summary})


@functools.cache
def _builtin_digest(folder: Path) -> str:
    return content_digest(folder)


def theme_folder(root: Path, key: str, state: Registry) -> tuple[Path, str, int | None] | None:
    """Folder, digest and declared theme_api of a theme of the catalogue."""
    entry = state.entries.get(key)
    if entry:
        api = THEME_API if css_layer(root, entry.digest) == CUSTOM_LAYER else LEGACY_THEME_API
        return confined(root, f"_packages/{entry.digest}"), entry.digest, api
    if key in BUILTINS:
        folder = DEFAULT_THEMES_SOURCE_DIR / key
        if folder.is_dir():
            # Built-in themes ship with the core: their CSS is of the first contract,
            # those built from settings (builder.json) are of the second.
            api = package_theme_api(folder, LEGACY_THEME_API)
            return folder, "builtin-" + _builtin_digest(folder), api
        return None
    try:
        folder = confined(root, key)
    except PackageError:
        return None
    if not (folder / "theme.json").is_file():
        return None
    return folder, content_digest(folder), None


def theme_report(
    root: Path, key: str, *, core_version: str = "", state: Registry | None = None
) -> CompatReport:
    state = state or read_registry(root)
    located = theme_folder(root, key, state)
    if located is None:
        raise PackageError("theme_not_found", key, 404)
    folder, digest, api = located
    return folder_report(
        root,
        folder,
        digest,
        theme_api=api,
        core_version=core_version,
        store=not digest.startswith("builtin-"),
    )


def annotate_library(root: Path, result: LibraryOut, *, core_version: str = "") -> LibraryOut:
    """Add the level of every theme of the library; a failed check only omits it."""
    state = read_registry(root)
    for item in result.installations:
        try:
            item.compat = theme_report(
                root, item.key, core_version=core_version, state=state
            ).summary
        except (OSError, ValueError):
            logger.warning("Theme compatibility check of %s failed", item.key, exc_info=True)
    return result


def annotate_candidates(root: Path, folder: Path, candidates: list[Candidate]) -> None:
    """Check the themes of an import; the reports are kept for their installation."""
    for candidate in candidates:
        if candidate.error or not candidate.digest:
            continue
        try:
            source = folder if candidate.path == "." else confined(folder, candidate.path)
            candidate.compat = folder_report(
                root,
                source,
                candidate.digest,
                theme_api=candidate.metadata.compatibility.theme_api,
            ).summary
        except (OSError, ValueError):
            logger.warning("Theme compatibility check of %s failed", candidate.key, exc_info=True)


def collect_reports(root: Path, referenced: set[str], *, now: float) -> None:
    """Drop stored reports of packages that left the library a week ago."""
    folder = root / "_compat"
    if not folder.is_dir():
        return
    for path in folder.glob("*.json"):
        if path.stem not in referenced and now - path.stat().st_mtime > 7 * 86400:
            path.unlink(missing_ok=True)
