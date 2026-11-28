"""Optional admin user-list filters shared by pagination and bulk selection."""

from datetime import UTC, date, datetime, time, timedelta
from typing import Any

from aiohttp import web
from sqlalchemy import BigInteger, any_, bindparam, func, select
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import sessionmaker
from sqlalchemy.sql.elements import ColumnElement

from bot.app.web.context import get_panel_service
from bot.services.device_platform_audiences import (
    DeviceInventoryUnavailable,
    visit_device_inventory,
)
from bot.services.subscription_service_impl.squad_overrides import (
    normalize_panel_internal_squad_uuids,
)
from db.dal.user_reads_dal import panel_user_reference
from db.models import Payment, Subscription, User

USER_FILTER_PARAMETERS = (
    "registered_from",
    "registered_to",
    "expires_from",
    "expires_to",
    "payments",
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


async def build_advanced_user_predicates(
    request: web.Request,
    sessions: sessionmaker,
) -> tuple[ColumnElement[bool], ...]:
    values = {key: str(request.query.get(key, "")).strip() for key in USER_FILTER_PARAMETERS}
    if any(len(value) > 128 for value in values.values()):
        raise ValueError("filter too long")
    registered_from, registered_to = _date_range(values["registered_from"], values["registered_to"])
    expires_from, expires_to = _date_range(values["expires_from"], values["expires_to"])
    payment_filter = values["payments"]
    if payment_filter not in {"", "paid", "unpaid"}:
        raise ValueError("invalid payment filter")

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

    squad = values["squad"]
    device_filters = {
        key: values[key].casefold() for key in ("platform", "device", "client") if values[key]
    }
    if not squad and not device_filters:
        return tuple(conditions)

    panel = get_panel_service(request)
    if panel is None:
        raise DeviceInventoryUnavailable()
    squad_refs: set[str] | None = None
    if squad:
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

    owners = await _owners_for_panel_filters(sessions, squad_refs)
    matching: set[int] = set()
    if device_filters:
        fields = {"platform": "platform", "device": "deviceModel", "client": "userAgent"}

        def match(device: dict[str, Any], user_ids: set[int]) -> None:
            if device.get("hwid") and all(
                value in str(device.get(fields[key]) or "").casefold()
                for key, value in device_filters.items()
            ):
                matching.update(user_ids)

        await visit_device_inventory(panel, owners, match, force_refresh=False)
    else:
        matching = {user_id for ids in owners.values() for user_id in ids}

    async with sessions() as session:
        if session.get_bind().dialect.name == "postgresql":
            # One array bind handles inventories larger than PostgreSQL's bind-parameter limit.
            conditions.append(
                User.user_id == any_(bindparam(None, sorted(matching), ARRAY(BigInteger)))
            )
        else:
            conditions.append(User.user_id.in_(matching))
    return tuple(conditions)


async def _owners_for_panel_filters(
    sessions: sessionmaker, squad_refs: set[str] | None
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
    async with sessions() as session:
        for user_id, raw_ref in await session.execute(
            select(User.user_id, mapped_ref).where(mapped_ref.is_not(None))
        ):
            ref = panel_user_reference(raw_ref)
            if ref and (squad_refs is None or ref in squad_refs):
                owners.setdefault(ref, set()).add(int(user_id))
    return owners
