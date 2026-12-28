"""Checkout templates that come in a theme's package (`checkout/<key>.json`).

Installing the theme puts them into the shop's checkout library, marked as coming from it
(`origin` = `theme:<key>/<file>`); none is activated. A picture next to them (`checkout/<file>`)
named by a template goes to the shop's media and the template names its address. A newer
version of the theme updates the templates it brought, by their file names. A file that cannot
be read is left out and named with the reason (`checkout_theme_files.py`).
"""

from __future__ import annotations

import asyncio
import logging
from pathlib import Path
from typing import NamedTuple

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from bot.services.appearance_assets import CheckoutAsset
from bot.services.checkout_layout_store import (
    clear_active_key_if_selected,
    list_records,
    save_record,
)
from bot.services.checkout_layouts import resolve_layout, stored_draft, unique_layout_key
from bot.services.checkout_theme_files import RefusedTemplateFile, read_theme_templates
from db.checkout_layout_models import CheckoutLayoutAsset

logger = logging.getLogger(__name__)

THEME_ORIGIN_PREFIX = "theme:"
_ORIGIN_KEY = 33


class InstalledThemeLayouts(NamedTuple):
    # Keys of the templates in the library, in the order of their files.
    keys: list[str]
    refused: list[RefusedTemplateFile]


def theme_origin(theme_key: str, file: str) -> str:
    """Which theme brought a template, and from which of its files.

    The column holds 80 characters and a file's name takes up to 40 of them."""

    return f"{THEME_ORIGIN_PREFIX}{theme_key[:_ORIGIN_KEY]}/{file}"


async def install_theme_layouts(
    session: AsyncSession, theme_key: str, folder: Path
) -> InstalledThemeLayouts:
    """Put the templates of a theme's package into the library."""

    brought, refused = await asyncio.to_thread(read_theme_templates, folder)
    for file, reason in refused:
        logger.warning("Skipped %s of theme %s: %s", file, theme_key, reason)
    out = InstalledThemeLayouts([], refused)
    if not brought:
        return out
    records = await list_records(session, lock=True)
    taken = {record.key for record in records}
    known = {record.__dict__.get("origin"): record for record in records}
    for template in brought:
        origin = theme_origin(theme_key, template.stem)
        draft = template.draft
        record = known.get(origin)
        names = dict(draft.name or {})
        key = (
            record.key
            if record
            else unique_layout_key(
                [template.stem, *(names.get(lang, "") for lang in ("en", *sorted(names))), "theme"],
                taken.__contains__,
            )
        )
        for asset in template.pictures:
            await _store_picture(session, asset)
        saved = await save_record(
            session,
            key=key,
            draft=draft,
            stored=stored_draft(draft, resolve_layout(draft, key=key)),
            record=record,
        )
        saved.origin = origin
        if record is None:
            # A reused key must not activate the theme's template.
            await clear_active_key_if_selected(session, key)
        taken.add(key)
        out.keys.append(key)
    return out


async def _store_picture(session: AsyncSession, asset: CheckoutAsset) -> None:
    known = await session.scalar(
        select(CheckoutLayoutAsset.sha256).where(CheckoutLayoutAsset.sha256 == asset.sha256)
    )
    if known is None:
        session.add(
            CheckoutLayoutAsset(
                sha256=asset.sha256,
                content_type=asset.content_type,
                body=asset.body,
                size=len(asset.body),
            )
        )
        await session.flush()
