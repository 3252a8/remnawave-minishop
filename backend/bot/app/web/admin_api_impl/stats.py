# ruff: noqa: F401, I001
from collections.abc import Awaitable
from typing import cast

from bot.app.web.context import (
    get_panel_service,
    get_session_factory,
    get_settings,
)

import asyncio
import json


from aiohttp import web
from bot.app.web.route_contracts import (
    RouteContract,
    ok_envelope_for,
    ok_envelope_with,
    register_contract,
)
from bot.utils.message_queue import get_queue_manager
from config.settings import Settings
from config.tariffs_config import default_payment_currency_code_for_settings
from datetime import datetime, timedelta, timezone, UTC
from db.dal import panel_sync_dal, payment_dal, user_dal
from db.dal.audience_snapshot_dal import audience_history
from db.dal.user_sources import active_source_counts
from bot.services.renewal_forecast import read_forecast
from db.dal.payment_reporting_dal import get_active_subscription_mrr, load_reporting_fee_rates
from db.dal import user_subscription_plans
from .payment_schemas import PaymentOut
from .schemas import AdminMeOut, AdminPanelSyncOut, AdminStatsOut
from .subscription_plans import admin_active_tariffs
from sqlalchemy.orm import sessionmaker
from typing import Any
import logging
from .auth import _require_admin_user_id
from .common import (
    _enrich_bandwidth_nodes_with_online,
    _ok,
    _panel_nodes_online_by_uuid,
    _serialize_payment,
)
from .user_briefs import load_user_briefs
from bot.utils.ttl_cache import AsyncTTLCache

logger = logging.getLogger(__name__)

_ADMIN_PANEL_STATS_CACHES: dict[tuple[int, int], AsyncTTLCache] = {}
_ADMIN_DB_STATS_CACHES: dict[tuple[int, int], AsyncTTLCache] = {}


register_contract(
    "admin_me_route",
    RouteContract(
        response_schema=ok_envelope_for(AdminMeOut),
        models=(AdminMeOut,),
    ),
)
register_contract(
    "admin_stats_route",
    RouteContract(
        query_parameters=(
            {
                "name": "include_panel",
                "in": "query",
                "required": False,
                "schema": {"type": "boolean", "default": True},
            },
        ),
        response_schema=ok_envelope_for(AdminStatsOut),
        models=(AdminStatsOut, AdminPanelSyncOut, PaymentOut),
    ),
)
register_contract(
    "admin_panel_stats_route",
    RouteContract(
        response_schema=ok_envelope_with(
            {
                "panel": {
                    "anyOf": [{"type": "object", "additionalProperties": True}, {"type": "null"}]
                }
            }
        ),
    ),
)


async def admin_me_route(request: web.Request) -> web.Response:
    user_id = _require_admin_user_id(request)
    from bot.services.account_roles import active_admin_user_ids

    async with get_session_factory(request)() as session:
        admin_ids = await active_admin_user_ids(session)
    return _ok(AdminMeOut(user_id=user_id, admin_ids=admin_ids).model_dump())


async def admin_stats_route(request: web.Request) -> web.Response:
    _require_admin_user_id(request)
    settings: Settings = get_settings(request)
    async_session_factory: sessionmaker = get_session_factory(request)

    currency = default_payment_currency_code_for_settings(settings)
    panel_service = (
        get_panel_service(request)
        if request.query.get("include_panel", "true").lower() != "false"
        else None
    )
    db_stats = _load_admin_db_stats(settings, async_session_factory, currency)
    if panel_service is not None:
        local, panel = await asyncio.gather(
            db_stats, _load_admin_panel_stats(request, settings, panel_service)
        )
        payload = {**local, "panel": panel}
    else:
        payload = dict(await db_stats)
    payload["active_tariffs"] = admin_active_tariffs(settings, payload.pop("active_tariff_counts"))

    queue_manager = get_queue_manager()
    if queue_manager:
        try:
            payload["queue"] = queue_manager.get_queue_stats()
        except Exception:  # pragma: no cover - defensive
            payload["queue"] = None

    payload["currency_symbol"] = currency
    payload["manual_maintenance_enabled"] = settings.MAINTENANCE_MODE_ENABLED
    stats = AdminStatsOut.model_validate(payload)
    response = stats.model_dump(mode="json", exclude_none=True)
    response["active_tariffs"] = [row.model_dump(mode="json") for row in stats.active_tariffs]
    return _ok(response)


async def admin_panel_stats_route(request: web.Request) -> web.Response:
    _require_admin_user_id(request)
    panel_service = get_panel_service(request)
    panel = (
        await _load_admin_panel_stats(request, get_settings(request), panel_service)
        if panel_service is not None
        else None
    )
    return _ok({"panel": panel})


async def _load_admin_db_stats(
    settings: Settings,
    async_session_factory: sessionmaker,
    currency: str,
) -> dict[str, Any]:
    async def load_rates() -> dict[str, dict[str, float]]:
        async with async_session_factory() as session:
            return await load_reporting_fee_rates(session)

    cache = _admin_db_stats_cache(settings)
    if cache is None:
        return await _load_admin_db_stats_uncached(
            async_session_factory, currency, await load_rates()
        )
    # Rates affect the report key. Share concurrent reads, but never cache rates across updates.
    rates = await cache.coalesce(f"fees:{id(async_session_factory)}", load_rates)
    return cast(
        dict[str, Any],
        await cache.get_or_load(
            f"db:stats-v10:{datetime.now(UTC):%Y-%m}:{currency}:"
            f"{json.dumps(rates, sort_keys=True)}",
            lambda: _load_admin_db_stats_uncached(async_session_factory, currency, rates),
        ),
    )


async def _load_admin_db_stats_uncached(
    async_session_factory: sessionmaker, currency: str, rates: dict[str, dict[str, float]]
) -> dict[str, Any]:
    async with async_session_factory() as session:
        now = datetime.now(UTC)
        history = await audience_history(session)
        forecast = await read_forecast(session, currency, now)
        user_stats = await user_dal.get_enhanced_user_statistics(session, now=now)
        active_tariff_counts = await user_subscription_plans.get_active_subscription_plan_counts(
            session, now=now
        )
        active_sources = await active_source_counts(session, now)
        financial_stats = await payment_dal.get_financial_statistics(
            session, currency=currency, provider_fee_rates=rates
        )
        subscription_mrr = await get_active_subscription_mrr(session, currency=currency, now=now)
        sync_status = await panel_sync_dal.get_panel_sync_status(session)
        recent_payments = await payment_dal.get_recent_payment_logs_with_user(session, limit=10)
        payers = await load_user_briefs(session, (p.user_id for p in recent_payments))

    return {
        "users": user_stats,
        "audience_history": history,
        "renewal_forecast": forecast,
        "active_tariff_counts": active_tariff_counts,
        "active_sources": active_sources,
        "financial": financial_stats,
        "subscription_mrr": subscription_mrr,
        "panel_sync": AdminPanelSyncOut.from_sync_status(sync_status).model_dump(mode="json"),
        "recent_payments": [_serialize_payment(p, payers) for p in recent_payments],
    }


def _admin_db_stats_cache(settings: Settings) -> AsyncTTLCache | None:
    ttl_seconds = int(settings.ADMIN_DB_STATS_CACHE_TTL_SECONDS or 0)
    if ttl_seconds <= 0:
        return None
    cache_key = (id(settings), ttl_seconds)
    cache = _ADMIN_DB_STATS_CACHES.get(cache_key)
    if cache is None:
        cache = AsyncTTLCache(
            ttl_seconds=ttl_seconds,
            settings=settings,
            namespace="admin:db_stats",
        )
        _ADMIN_DB_STATS_CACHES[cache_key] = cache
    return cache


async def _load_admin_panel_stats(
    request: web.Request,
    settings: Settings,
    panel_service: Any,
) -> dict[str, Any]:
    cache = _admin_panel_stats_cache(settings)
    if cache is None:
        return await _load_admin_panel_stats_uncached(panel_service)
    return cast(
        dict[str, Any],
        await cache.get_or_load("panel", lambda: _load_admin_panel_stats_uncached(panel_service)),
    )


def _admin_panel_stats_cache(settings: Settings) -> AsyncTTLCache | None:
    ttl_seconds = int(settings.ADMIN_PANEL_STATS_CACHE_TTL_SECONDS or 0)
    if ttl_seconds <= 0:
        return None
    cache_key = (id(settings), ttl_seconds)
    cache = _ADMIN_PANEL_STATS_CACHES.get(cache_key)
    if cache is None:
        cache = AsyncTTLCache(
            ttl_seconds=ttl_seconds,
            settings=settings,
            namespace="admin:panel_stats",
        )
        _ADMIN_PANEL_STATS_CACHES[cache_key] = cache
    return cache


async def _load_admin_panel_stats_uncached(panel_service: Any) -> dict[str, Any]:
    try:
        today = datetime.now(UTC).date()
        start_d = today - timedelta(days=7)
        system, bandwidth, nodes, nodes_bw, lookups = await asyncio.gather(
            _safe_panel_call(panel_service.get_system_stats(), "system stats"),
            _safe_panel_call(panel_service.get_bandwidth_stats(), "bandwidth stats"),
            _safe_panel_call(panel_service.get_nodes_statistics(), "nodes stats"),
            _safe_panel_call(
                panel_service.get_nodes_bandwidth_usage(
                    start=start_d.isoformat(),
                    end=today.isoformat(),
                    top_nodes_limit=64,
                ),
                "nodes bandwidth range",
            ),
            _safe_panel_call(panel_service.get_nodes_online_lookups(), "nodes online lookups"),
        )

        panel_body: dict[str, Any] = {
            "system": system or {},
            "bandwidth": bandwidth or {},
            "nodes": nodes or {},
            "nodes_bandwidth": nodes_bw or {},
        }
        if isinstance(lookups, dict):
            try:
                online_map = _panel_nodes_online_by_uuid(panel_body.get("nodes"))
                for k, v in lookups.get("byUuid", {}).items():
                    online_map[k] = v
                _enrich_bandwidth_nodes_with_online(
                    panel_body.get("nodes_bandwidth"),
                    online_map,
                    lookups.get("byName") or {},
                )
            except Exception as exc_merge:  # pragma: no cover
                logger.debug("Panel nodes online merge skipped: %s", exc_merge)
        return panel_body
    except Exception as exc:
        logger.debug("Panel stats unavailable: %s", exc)
        return {"error": "unavailable"}


async def _safe_panel_call(awaitable: Awaitable[Any], label: str) -> Any:
    try:
        return await awaitable
    except Exception as exc:  # pragma: no cover - optional panel endpoints
        logger.debug("Panel %s unavailable: %s", label, exc)
        return None
