"""Named segments use the same user and device criteria as the admin directory."""

import re
from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator
from sqlalchemy import select
from sqlalchemy.orm import sessionmaker

from bot.plugins.extensions import ExtensionError
from bot.services.client_version_audiences import (
    CLIENTS,
    device_client,
    parse_client_rule,
    version_key,
)
from bot.services.device_platform_audiences import (
    DeviceInventoryUnavailable,
    device_platform_target,
    is_platform_target,
    visit_device_inventory,
)
from bot.services.user_selection import (
    _date_range,
    _owners_for_panel_filters,
    device_filter_matcher,
    user_filter_predicates,
)
from bot.services.users_table_extensions import users_table_extensions
from db.client_audience import SavedAudience
from db.dal.admin_user_queries import _filter_and_sort_users
from db.models import User

Text = Annotated[str, StringConstraints(strip_whitespace=True, max_length=128)]
SAVED_TARGET = re.compile(r"saved:[a-f0-9]{32}")


class AudienceFilters(BaseModel):
    model_config = ConfigDict(extra="forbid")
    q: Text = ""
    filter: Literal[
        "all",
        "active",
        "banned",
        "active_today",
        "referred",
        "active_subscription",
        "paid",
        "free",
        "trial",
        "inactive_subscription",
        "expired_subscription",
        "unmapped_tariff",
        "tg_linked",
        "no_tg",
        "email_linked",
        "no_email",
        "panel_linked",
    ] = "all"
    panel_status: Literal["all", "active", "expired", "limited"] = "all"
    premium_traffic: Literal["all", "none", "unlimited", "good", "warn", "critical"] = "all"
    tariff_filter: Text = "all"
    payments: Literal["", "paid", "unpaid"] = ""
    source: Literal["", "partner", "invited", "ad", "self"] = ""
    registered_from: Text = ""
    registered_to: Text = ""
    expires_from: Text = ""
    expires_to: Text = ""
    squad: Text = ""
    platform: Text = ""
    device: Text = ""
    client: Text = ""
    app: Text = ""
    comparison: Literal["lt", "eq", "gte"] = "lt"
    version: Text = ""
    extensions: list[Text] = Field(default_factory=list, max_length=32)

    @model_validator(mode="after")
    def check_criteria(self) -> Self:
        _date_range(self.registered_from, self.registered_to)
        _date_range(self.expires_from, self.expires_to)
        if self.tariff_filter not in {
            "all",
            "trial",
            "no_subscription",
            "no_tariff",
        } and not re.fullmatch(r"tariff:[\w.:-]{1,64}", self.tariff_filter):
            raise ValueError("invalid_tariff_filter")
        if self.app and self.app not in CLIENTS:
            raise ValueError("invalid_client")
        if self.version and (not self.app or version_key(self.version) is None):
            raise ValueError("invalid_client_version")
        return self


async def saved_definitions(sessions: sessionmaker) -> list[SavedAudience]:
    async with sessions() as session:
        return list(
            await session.scalars(
                select(SavedAudience).order_by(SavedAudience.name, SavedAudience.target)
            )
        )


async def matching_users(
    sessions, panel, settings, filters: AudienceFilters, user_id: int | None = None
):
    values = filters.model_dump(exclude={"extensions"})
    predicates = await user_filter_predicates(values, sessions, panel, viewer_id=user_id)
    if filters.extensions:
        extensions = users_table_extensions()
        allowed = {f"{key}={o.id}" for key, item in extensions.filters for o in item.options}
        if not set(filters.extensions) <= allowed:
            raise DeviceInventoryUnavailable()
        try:
            predicates += extensions.predicates(filters.extensions)
        except ExtensionError as exc:
            raise DeviceInventoryUnavailable() from exc
    if user_id is not None:
        predicates += (User.user_id == user_id,)
    config = settings.tariffs_config if settings is not None else None
    tariff_keys = {str(t.key) for t in getattr(config, "tariffs", [])}
    async with sessions() as session:
        rows, _ = await _filter_and_sort_users(
            session,
            query=filters.q,
            filter_value=filters.filter,
            panel_status=filters.panel_status,
            premium_traffic=filters.premium_traffic,
            sort_value="registered_desc",
            tariff_filter=filters.tariff_filter,
            page=0,
            page_size=None,
            extension_predicates=predicates,
            valid_tariff_keys=tariff_keys,
        )
    return [int(row.user_id) for row in rows]


async def matching_device_facts(
    sessions, panel, user_ids: list[int], filters: AudienceFilters | None, target: str | None
) -> dict[int, list[dict[str, str]]]:
    values = filters.model_dump() if filters else {}
    platform = target if target and is_platform_target(target) else None
    if not user_ids or not (
        platform or any(values.get(k) for k in ("platform", "device", "client", "app"))
    ):
        return {}
    if panel is None:
        raise DeviceInventoryUnavailable()
    owners = await _owners_for_panel_filters(sessions, None, user_ids)
    matches = device_filter_matcher(values)
    legacy = parse_client_rule(target) if target else None
    facts: dict[int, list[dict[str, str]]] = {}

    def collect(device, ids):
        if not matches(device):
            return
        os = str(device.get("platform") or "")
        if legacy:
            app, version = device_client(device.get("userAgent") or device.get("user_agent"))
            if app != legacy.app or not legacy.matches(version, os.strip().casefold()):
                return
        if platform and device_platform_target(os) != platform:
            return
        item = {
            "platform": os[:128],
            "model": str(device.get("deviceModel") or "")[:128],
            "client": str(device.get("userAgent") or device.get("user_agent") or "")[:128],
        }
        for uid in ids:
            found = facts.setdefault(uid, [])
            if len(found) < 3 and item not in found:
                found.append(item)

    await visit_device_inventory(panel, owners, collect, force_refresh=False)
    return facts
