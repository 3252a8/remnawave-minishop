"""Warn before an update about installed themes the target version breaks.

The theme contract and the class freeze of the target revision are read like
its release history (``core_update_changes``) and every theme of the library
is checked against them as well as against the running core. A theme is
reported when rules stop working at the target (a frozen class with a removal
record, a class the target no longer renders) or its level gets worse.
"""

from __future__ import annotations

import asyncio
import logging
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from bot.utils.ttl_cache import AsyncTTLCache
from config.theme_packages.compat import CoreContract, compare_reports, current_core
from config.theme_packages.compat_models import CompatItem, Level
from config.theme_packages.compat_remote import ContractUnavailable, fetch_contract_texts
from config.theme_packages.compat_store import folder_report, theme_folder
from config.theme_packages.registry import read_registry
from config.webapp_themes_models import WebappThemesConfig

logger = logging.getLogger(__name__)
_cache = AsyncTTLCache(ttl_seconds=1800, max_entries=16, load_timeout=15)
MAX_LOST = 20


class ThemeUpdateWarning(BaseModel):
    key: str
    names: dict[str, str] = Field(default_factory=dict)
    active: bool = False
    level_before: Level
    level_after: Level
    lost: list[CompatItem] = Field(default_factory=list)
    lost_total: int = 0


async def _target_texts(revision: str) -> dict[str, Any]:
    return {"texts": await fetch_contract_texts(revision)}


async def target_contract(revision: str) -> CoreContract | None:
    """The contract of ``revision``; ``None`` when it has none or cannot be read."""
    try:
        value = await _cache.get_or_load(revision, lambda: _target_texts(revision))
    except (ContractUnavailable, TimeoutError, ValueError):
        logger.info("Theme contract of %s is unavailable", revision[:12])
        return None
    texts = value.get("texts") if isinstance(value, dict) else None
    return CoreContract.from_texts(texts).after(current_core()) if texts else None


def theme_warnings(
    root: Path, catalog: WebappThemesConfig, target: CoreContract
) -> list[ThemeUpdateWarning]:
    state = read_registry(root)
    result: list[ThemeUpdateWarning] = []
    for theme in catalog.themes:
        if theme.hidden or theme.variant_alias_for:
            continue
        located = theme_folder(root, theme.key, state)
        if located is None:
            continue
        folder, digest, api = located
        stored = not digest.startswith("builtin-")
        try:
            before = folder_report(root, folder, digest, theme_api=api, store=stored)
            after = folder_report(root, folder, digest, theme_api=api, core=target, store=False)
        except (OSError, ValueError):
            logger.warning("Theme compatibility check of %s failed", theme.key, exc_info=True)
            continue
        change = compare_reports(before, after)
        if not change.worse:
            continue
        result.append(
            ThemeUpdateWarning(
                key=theme.key,
                names=dict(theme.names),
                active=catalog.default_theme == theme.key,
                level_before=change.level_before,
                level_after=change.level_after,
                lost=change.lost[:MAX_LOST],
                lost_total=len(change.lost),
            )
        )
    result.sort(key=lambda warning: (not warning.active, warning.key))
    return result


async def update_theme_warnings(
    root: Path, catalog: WebappThemesConfig, revision: str
) -> list[ThemeUpdateWarning]:
    target = await target_contract(revision)
    if target is None:
        return []
    try:
        return await asyncio.to_thread(theme_warnings, root, catalog, target)
    except OSError:
        logger.warning("Installed themes could not be checked before the update", exc_info=True)
        return []
