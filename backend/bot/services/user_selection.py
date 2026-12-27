"""Optional admin user-list filters shared by pagination and bulk selection."""

from collections.abc import Mapping
from datetime import UTC, date, datetime, time, timedelta
from typing import Any

from sqlalchemy import BigInteger, any_, bindparam, func, select
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import sessionmaker
from sqlalchemy.sql.elements import ColumnElement

from bot.services.client_version_audiences import device_client, version_key
from bot.services.device_platform_audiences import (
    DeviceInventoryUnavailable,
    visit_device_inventory,
)
from bot.services.subscription_service_impl.squad_overrides import (
    normalize_panel_internal_squad_uuids,
)
from db.dal.user_reads_dal import panel_user_reference
from db.dal.user_sources import USER_SOURCES, user_source
from db.models import Payment, Subscription, User

USER_FILTER_PARAMETERS = (
    "registered_from",
    "registered_to",
    "expires_from",
    "expires_to",
    "payments",
    "source",
    "squad",
    "platform",
    "device",
    "client",
)


def _date_range(start: str | None, end: str | None) -> tuple[datetime | None, datetime | None]:
    first = date.fromisoformat(start) if start else None
    last = date.fromisoformat(end) if end else None
    if first and last and first > last:
        raise ValueError("reversed range")
    return (
        datetime.combine(first, time.min, UTC) if first else None,
        datetime.combine(last + timedelta(days=1), time.min, UTC) if last else None,
    )


async def user_filter_predicates(
    filters: Mapping[str, str],
    sessions: sessionmaker,
    panel: Any,
    *,
    viewer_id: int | None = None,
) -> tuple[ColumnElement[bool], ...]:
    values = {key: str(filters.get(key, "")).strip() for key in USER_FILTER_PARAMETERS}
    if any(len(value) > 128 for value in values.values()):
        raise ValueError("filter too long")
    registered_from, registered_to = _date_range(values["registered_from"], values["registered_to"])
    expires_from, expires_to = _date_range(values["expires_from"], values["expires_to"])
    payment_filter = values["payments"]
    if payment_filter not in {"", "paid", "unpaid"}:
        raise ValueError("invalid payment filter")
    source_filter = values["source"]
    if source_filter and source_filter not in USER_SOURCES:
        raise ValueError("invalid source filter")

    conditions: list[ColumnElement[bool]] = []
    if registered_from:
        conditions.append(User.registration_date >= registered_from)
    if registered_to:
        conditions.append(User.registration_date < registered_to)
    if expires_from or expires_to:
        displayed_expiry = (
            select(Subscription.end_date)
            .where(Subscription.user_id == User.user_id)
            .correlate(User)
            .order_by(Subscription.is_active.desc(), Subscription.end_date.desc().nullslast())
            .limit(1)
            .scalar_subquery()
        )
        if expires_from:
            conditions.append(displayed_expiry >= expires_from)
        if expires_to:
            conditions.append(displayed_expiry < expires_to)
    if payment_filter:
        paid = (
            select(Payment.payment_id)
            .where(
                Payment.user_id == User.user_id,
                Payment.status == "succeeded",
                Payment.funding_source == "external",
            )
            .exists()
        )
        conditions.append(paid if payment_filter == "paid" else ~paid)
    if source_filter:
        conditions.append(user_source() == source_filter)

    squad = values["squad"]
    has_devices = any(filters.get(key) for key in ("platform", "device", "client", "app"))
    if not squad and not has_devices:
        return tuple(conditions)

    if panel is None:
        raise DeviceInventoryUnavailable()
    squad_refs: set[str] | None = None
    if squad and viewer_id is None:
        panel_users = await panel.get_all_panel_users()
        if panel_users is None:
            raise DeviceInventoryUnavailable()
        squad_refs = {
            ref
            for entry in panel_users
            if squad in (normalize_panel_internal_squad_uuids(entry) or ())
            for field in ("uuid", "id")
            if (ref := panel_user_reference(entry.get(field)))
        }

    owners = await _owners_for_panel_filters(
        sessions, squad_refs, [viewer_id] if viewer_id is not None else None
    )
    if squad and viewer_id is not None:
        for reference in list(owners):
            account = await panel.get_user_by_uuid(reference, use_cache=True)
            if account is None:
                lookup = await panel.get_user_by_uuid_lookup(reference)
                if not (lookup.get("not_found") or lookup.get("reference_incompatible")):
                    raise DeviceInventoryUnavailable()
            if account is None or squad not in (
                normalize_panel_internal_squad_uuids(account) or ()
            ):
                del owners[reference]
    matching: set[int] = set()
    if has_devices:
        matches = device_filter_matcher(filters)

        def match(device: dict[str, Any], user_ids: set[int]) -> None:
            if matches(device):
                matching.update(user_ids)

        await visit_device_inventory(panel, owners, match, force_refresh=False)
    else:
        matching = {user_id for ids in owners.values() for user_id in ids}

    if viewer_id is not None:
        conditions.append(User.user_id.in_(matching.intersection({viewer_id})))
        return tuple(conditions)

    async with sessions() as session:
        if session.get_bind().dialect.name == "postgresql":
            # One array bind handles inventories larger than PostgreSQL's bind-parameter limit.
            conditions.append(
                User.user_id == any_(bindparam(None, sorted(matching), ARRAY(BigInteger)))
            )
        else:
            conditions.append(User.user_id.in_(matching))
    return tuple(conditions)


def device_filter_matcher(filters: Mapping[str, str]):
    fields = {"platform": "platform", "device": "deviceModel", "client": "userAgent"}
    required = {
        field: str(filters[key]).strip().casefold()
        for key, field in fields.items()
        if filters.get(key)
    }
    app = filters.get("app")
    threshold = version_key(filters.get("version"))
    comparison = filters.get("comparison", "lt")

    def matches(device: dict[str, Any]) -> bool:
        if not device.get("hwid") or not all(
            value in str(device.get(field) or "").casefold() for field, value in required.items()
        ):
            return False
        if not app:
            return True
        actual_app, actual = device_client(device.get("userAgent") or device.get("user_agent"))
        if actual_app != app:
            return False
        return not threshold or (
            actual is not None
            and {"lt": actual < threshold, "eq": actual == threshold, "gte": actual >= threshold}[
                comparison
            ]
        )

    return matches


async def _owners_for_panel_filters(
    sessions: sessionmaker, squad_refs: set[str] | None, user_ids: list[int] | None = None
) -> dict[str, set[int]]:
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
    mapped_ref = func.coalesce(func.nullif(User.panel_user_uuid, ""), latest_ref)
    owners: dict[str, set[int]] = {}
    stmt = select(User.user_id, mapped_ref).where(mapped_ref.is_not(None))
    if user_ids is not None:
        stmt = stmt.where(User.user_id.in_(user_ids))
    async with sessions() as session:
        for user_id, raw_ref in await session.execute(stmt):
            ref = panel_user_reference(raw_ref)
            if ref and (squad_refs is None or ref in squad_refs):
                owners.setdefault(ref, set()).add(int(user_id))
    return owners
