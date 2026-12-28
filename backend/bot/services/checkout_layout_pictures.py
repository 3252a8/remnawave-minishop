"""Uploaded pictures of checkout layouts: which templates show them, and taking them out."""

from __future__ import annotations

import json
from collections.abc import Collection, Iterable, Mapping
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from bot.services.appearance_assets import CHECKOUT_ASSET_CONTENT_TYPES
from bot.services.checkout_layout_schema import (
    CheckoutLayout,
)
from config.checkout_art import (
    CHECKOUT_LAYOUT_ASSET_URL,
)
from db.checkout_layout_models import CheckoutLayoutAsset, CheckoutLayoutRecord


def templates_by_picture(
    records: Iterable[CheckoutLayoutRecord],
) -> dict[str, list[CheckoutLayoutRecord]]:
    """The stored templates that name each picture, by its SHA-256.

    Templates are searched as stored: one this version cannot read names its pictures too.
    """

    found: dict[str, list[CheckoutLayoutRecord]] = {}
    for record in records:
        named = CHECKOUT_LAYOUT_ASSET_URL.finditer(json.dumps(record.layout))
        for sha256 in {match[1] for match in named}:
            found.setdefault(sha256, []).append(record)
    return found


def without_pictures(layout: Mapping[str, Any], urls: Collection[str]) -> dict[str, Any]:
    """A template, stored or served, whose fields no longer name these pictures.

    What is left out falls back by itself: a tariff to its automatic picture, a screen
    to the template's. A tariff look with nothing else in it goes away as in the editor.
    """

    cleaned: dict[str, Any] = _cleaned(dict(layout), frozenset(urls)) if urls else dict(layout)
    looks = cleaned.get("tariffs")
    if urls and isinstance(looks, dict):
        cleaned["tariffs"] = {key: look for key, look in looks.items() if look != {}}
    return cleaned


def _cleaned(value: Any, urls: frozenset[str]) -> Any:
    def named(item: Any) -> bool:
        return isinstance(item, str) and item in urls

    if isinstance(value, dict):
        return {key: _cleaned(item, urls) for key, item in value.items() if not named(item)}
    if isinstance(value, list):
        return [_cleaned(item, urls) for item in value if not named(item)]
    return value


async def missing_pictures(session: AsyncSession, layout: CheckoutLayout) -> set[str]:
    """Addresses of uploaded pictures in a template that this store does not have."""

    urls = {
        *(look.image for look in layout.tariffs.values()),
        layout.picture,
        *(screen.picture for screen in layout.scenarios.values()),
    }
    wanted: dict[str, tuple[str, str]] = {}
    for url in urls:
        match = CHECKOUT_LAYOUT_ASSET_URL.fullmatch(url or "")
        if match:
            wanted[match[0]] = (match[1], CHECKOUT_ASSET_CONTENT_TYPES[match[2]])
    if not wanted:
        return set()
    rows = await session.execute(
        select(CheckoutLayoutAsset.sha256, CheckoutLayoutAsset.content_type).where(
            CheckoutLayoutAsset.sha256.in_({sha256 for sha256, _ in wanted.values()})
        )
    )
    stored = {(str(sha256), str(content_type)) for sha256, content_type in rows}
    return {url for url, picture in wanted.items() if picture not in stored}
