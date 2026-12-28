"""Stores of the files a theme names outside its package (``config/theme_packages/theme_files.py``).

A ZIP of a theme carries copies of the pictures of the media library its settings name
(a later stage adds fonts): ``files_for_export`` reads them for «Download ZIP»,
``install_theme_files`` puts the copies of an installed ZIP into this shop's store
under the same sha256. A store refuses a file it would not take from an upload (too
large, not an image); the theme is installed all the same and the refusal is reported.

A kind of file is served by the store registered for it (``register_store``).
"""

from __future__ import annotations

import asyncio
import hashlib
import logging
from pathlib import Path
from typing import Protocol

from aiohttp import web
from pydantic import Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from bot.app.web.context import get_session_factory
from bot.services.appearance_assets import (
    CHECKOUT_ASSET_CONTENT_TYPES,
    THEME_FONT_CONTENT_TYPES,
    CheckoutAsset,
    CheckoutAssetError,
    prepare_checkout_asset,
    prepare_theme_font,
)
from bot.services.checkout_layout_store import invalidate_active_layout_cache
from config.theme_packages.builder import read_builder
from config.theme_packages.models import BUILTINS, MutationOut, StrictModel
from config.theme_packages.paths import confined
from config.theme_packages.registry import read_registry
from config.theme_packages.theme_files import (
    ThemeFile,
    kind_folder,
    packaged_files,
    referenced_files,
)
from db.checkout_layout_models import CheckoutLayoutAsset

logger = logging.getLogger(__name__)


class ThemeFileRefused(Exception):
    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


class ThemeFileStore(Protocol):
    async def read(self, session: AsyncSession, item: ThemeFile) -> bytes | None: ...

    async def write(self, session: AsyncSession, item: ThemeFile, body: bytes) -> None: ...


class RefusedThemeFile(StrictModel):
    """A file the shop did not take, by its path in the package: a copy of a picture or a
    font (the theme shows it missing) or a purchase template (``checkout/<name>.json``)."""

    key: str
    file: str
    reason: str


class InstallOut(MutationOut):
    refused_files: list[RefusedThemeFile] = Field(default_factory=list)


class MediaStore:
    """The shop's media library (``checkout_layout_assets``)."""

    content_types: dict[str, str] = CHECKOUT_ASSET_CONTENT_TYPES

    def prepare(self, item: ThemeFile, body: bytes) -> CheckoutAsset:
        return prepare_checkout_asset(body, self.content_types[item.ext])

    async def read(self, session: AsyncSession, item: ThemeFile) -> bytes | None:
        body = await session.scalar(
            select(CheckoutLayoutAsset.body).where(
                CheckoutLayoutAsset.sha256 == item.sha256,
                CheckoutLayoutAsset.content_type == self.content_types.get(item.ext),
            )
        )
        return bytes(body) if body is not None else None

    async def write(self, session: AsyncSession, item: ThemeFile, body: bytes) -> None:
        try:
            asset = self.prepare(item, body)
        except CheckoutAssetError as exc:
            raise ThemeFileRefused(exc.code) from exc
        # Its name must be what it is: the theme names it by this sha256.
        if asset.sha256 != item.sha256 or hashlib.sha256(body).hexdigest() != item.sha256:
            raise ThemeFileRefused("theme_file_changed")
        exists = await session.scalar(
            select(CheckoutLayoutAsset.sha256).where(CheckoutLayoutAsset.sha256 == asset.sha256)
        )
        if exists is None:
            session.add(
                CheckoutLayoutAsset(
                    sha256=asset.sha256,
                    content_type=asset.content_type,
                    body=asset.body,
                    size=len(asset.body),
                )
            )


class FontStore(MediaStore):
    """Fonts of themes: the same library, checked as fonts (``theme_fonts.py``)."""

    content_types = THEME_FONT_CONTENT_TYPES

    def prepare(self, item: ThemeFile, body: bytes) -> CheckoutAsset:
        asset = prepare_theme_font(body)
        if asset.extension != item.ext:
            raise CheckoutAssetError("theme_file_changed", "the font is not what its name says")
        return asset


_STORES: dict[str, ThemeFileStore] = {
    "media": MediaStore(),
    # Fonts of style.type and the own icons of style.icons.set (an SVG is a picture).
    "fonts": FontStore(),
    "icons": MediaStore(),
}


def register_store(kind: str, store: ThemeFileStore) -> None:
    """The store of a kind of file (``theme_files.register_kind`` names the kind)."""
    _STORES[kind] = store


def _package_folder(root: Path, key: str) -> Path | None:
    entry = read_registry(root).entries.get(key)
    folder = confined(root, f"_packages/{entry.digest}" if entry else key)
    return folder if folder.is_dir() and (entry or key in BUILTINS) else None


def _referenced(root: Path, keys: list[str]) -> dict[str, list[ThemeFile]]:
    out: dict[str, list[ThemeFile]] = {}
    for key in keys:
        folder = _package_folder(root, key)
        try:
            builder = read_builder(folder) if folder else None
        except ValueError:
            builder = None
        if builder is not None:
            out[key] = referenced_files(builder)
    return out


async def files_for_export(
    request: web.Request, root: Path, keys: list[str]
) -> dict[str, dict[str, bytes]]:
    """The copies a ZIP of the themes carries: ``{key: {"media/<sha>.<ext>": bytes}}``."""
    wanted = await asyncio.to_thread(_referenced, root, keys)
    if not any(wanted.values()):
        return {}
    out: dict[str, dict[str, bytes]] = {}
    async with get_session_factory(request)() as session:
        for key, items in wanted.items():
            for item in items:
                store = _STORES.get(item.kind)
                body = await store.read(session, item) if store else None
                if body is not None:
                    out.setdefault(key, {})[item.package_name(kind_folder(item.kind))] = body
    return out


def _packaged(root: Path, keys: list[str]) -> dict[str, list[tuple[ThemeFile, bytes]]]:
    state = read_registry(root)
    out: dict[str, list[tuple[ThemeFile, bytes]]] = {}
    for key in keys:
        entry = state.entries.get(key)
        if entry is None:
            continue
        folder = confined(root, f"_packages/{entry.digest}")
        out[key] = [(item, path.read_bytes()) for item, path in packaged_files(folder)]
    return out


async def install_theme_files(
    request: web.Request, root: Path, keys: list[str]
) -> list[RefusedThemeFile]:
    """Puts the copies the installed themes carry into the shop's stores."""
    packaged = await asyncio.to_thread(_packaged, root, keys)
    refused: list[RefusedThemeFile] = []
    if not any(packaged.values()):
        return refused
    async with get_session_factory(request)() as session:
        for key, items in packaged.items():
            for item, body in items:
                name = item.package_name(kind_folder(item.kind))
                store = _STORES.get(item.kind)
                try:
                    if store is None:
                        raise ThemeFileRefused("theme_file_unsupported")
                    await store.write(session, item, body)
                    await session.commit()
                except ThemeFileRefused as exc:
                    refused.append(RefusedThemeFile(key=key, file=name, reason=exc.reason))
                except IntegrityError:
                    # The same file came at once from elsewhere: that copy is as good.
                    await session.rollback()
    invalidate_active_layout_cache()
    if refused:
        logger.warning("Theme files not taken by the shop: %s", [item.file for item in refused])
    return refused
