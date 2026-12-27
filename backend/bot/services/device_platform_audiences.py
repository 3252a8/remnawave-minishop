"""Match broadcast recipients to the platforms of their registered devices."""

import asyncio
import hashlib
import re
from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import sessionmaker

from bot.services.client_version_audiences import ClientRule, device_client
from db.dal.user_reads_dal import panel_user_reference
from db.models import Subscription, User

PLATFORM_PREFIX = "platform:"
_PLATFORM_TARGET = re.compile(r"platform:[a-z0-9_.-]{1,55}")
_PLATFORM_NAMES = {
    "ios": "iOS",
    "ipados": "iPadOS",
    "macos": "macOS",
    "android": "Android",
    "windows": "Windows",
    "linux": "Linux",
    "tvos": "tvOS",
}


class DeviceInventoryUnavailable(Exception):
    """Raised when the panel cannot provide a complete inventory."""


def is_platform_target(target: str) -> bool:
    return _PLATFORM_TARGET.fullmatch(target) is not None


def device_platform_target(label: str) -> str:
    key = label.strip().casefold()
    target = PLATFORM_PREFIX + key
    if not is_platform_target(target) or key.startswith("id-"):
        return PLATFORM_PREFIX + "id-" + hashlib.sha256(key.encode()).hexdigest()[:24]
    return target


@dataclass
class PlatformGroup:
    label: str
    user_ids: set[int] = field(default_factory=set)


def _add_device(
    groups: dict[str, PlatformGroup], device: dict[str, Any], user_ids: set[int]
) -> None:
    label = str(device.get("platform") or "").strip()
    if not label or not device.get("hwid"):
        return
    target = device_platform_target(label)
    if target not in groups:
        groups[target] = PlatformGroup(_PLATFORM_NAMES.get(label.casefold(), label))
    groups[target].user_ids.update(user_ids)


async def load_platform_groups(
    session_factory: sessionmaker,
    panel: Any,
    *,
    user_id: int | None = None,
    client_rules: tuple[ClientRule, ...] = (),
) -> dict[str, PlatformGroup]:
    latest_ref = (
        select(Subscription.panel_user_uuid)
        .where(
            Subscription.user_id == User.user_id,
            Subscription.is_active.is_(True),
            Subscription.panel_user_uuid != "",
        )
        .order_by(Subscription.end_date.desc(), Subscription.subscription_id.desc())
        .limit(1)
        .scalar_subquery()
    )
    stmt = select(
        User.user_id, func.coalesce(func.nullif(User.panel_user_uuid, ""), latest_ref)
    ).where(User.is_banned.is_(False))
    if user_id is not None:
        stmt = stmt.where(User.user_id == user_id)
    owners: dict[str, set[int]] = defaultdict(set)
    async with session_factory() as session:
        for uid, ref in await session.execute(stmt):
            if reference := panel_user_reference(ref):
                owners[reference].add(int(uid))
    groups = {rule.target: PlatformGroup(rule.label) for rule in client_rules}
    by_app: dict[str, list[ClientRule]] = defaultdict(list)
    for rule in client_rules:
        by_app[rule.app].append(rule)

    def collect(device: dict[str, Any], ids: set[int]) -> None:
        _add_device(groups, device, ids)
        if not by_app or not device.get("hwid"):
            return
        app, version = device_client(device.get("userAgent") or device.get("user_agent"))
        platform = str(device.get("platform") or "").strip().casefold()
        if version is not None:
            for rule in by_app.get(app, ()):
                if rule.matches(version, platform):
                    groups[rule.target].user_ids.update(ids)

    await visit_device_inventory(panel, owners, collect, force_refresh=user_id is None)
    return groups


async def visit_device_inventory(
    panel: Any,
    owners: dict[str, set[int]],
    visit: Callable[[dict[str, Any], set[int]], None],
    *,
    force_refresh: bool = True,
    allow_bulk: bool = True,
) -> None:
    # Bulk rows carry a numeric userId on panels that still use UUID account links.
    # Resolve those links using the generation-aware, user-scoped endpoint.
    # A 2.x → 3.x sync may leave unmatched UUIDs beside successfully relinked owners.
    # Intersect large mixed/legacy inventories with the panel's actual identities.
    # A missing or partial panel response must still fail the whole audience request.
    if allow_bulk and len(owners) >= 32 and any(not ref.isdecimal() for ref in owners):
        users = await panel.get_all_panel_users(use_cache=not force_refresh)
        if users is None:
            raise DeviceInventoryUnavailable()
        current_refs = {
            ref
            for user in users
            for field in ("uuid", "id")
            if (ref := panel_user_reference(user.get(field)))
        }
        owners = {ref: ids for ref, ids in owners.items() if ref in current_refs}
    point_refs = list(owners)
    if allow_bulk and sum(ref.isdecimal() for ref in owners) >= 32:
        start = 0
        while True:
            page = await panel.get_hwid_devices_page(start=start, size=500)
            if page is None:
                raise DeviceInventoryUnavailable()
            total, rows = page
            for device in rows:
                ref = str(device.get("userId") or device.get("userUuid") or "")
                if ref in owners:
                    visit(device, owners[ref])
            start += len(rows)
            if start >= total:
                break
            if not rows:
                raise DeviceInventoryUnavailable()
        point_refs = [ref for ref in owners if not ref.isdecimal()]
    for offset in range(0, len(point_refs), 10):
        refs = point_refs[offset : offset + 10]
        results = await asyncio.gather(
            *(panel.get_user_devices(ref, force_refresh=force_refresh) for ref in refs)
        )
        for ref, devices in zip(refs, results, strict=True):
            if devices is None:
                lookup = await panel.get_user_by_uuid_lookup(ref)
                if lookup.get("not_found") or lookup.get("reference_incompatible"):
                    continue
                raise DeviceInventoryUnavailable()
            for device in devices:
                visit(device, owners[ref])
