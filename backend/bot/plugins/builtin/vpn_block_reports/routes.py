"""Authenticated client ingestion and admin reporting routes for VPN block diagnostics."""

from __future__ import annotations

import logging
from datetime import datetime

from aiohttp import web
from pydantic import Field, field_validator

from bot.app.web.admin_api_impl.auth import _require_admin_user_id
from bot.app.web.context import get_session_factory, get_settings
from bot.app.web.http_contracts import HttpBodyModel, HttpResponseModel
from bot.app.web.request_parsing import parse_body_or_400
from bot.app.web.route_contracts import (
    ADMIN_SECURITY,
    BOOLEAN_SCHEMA,
    INTEGER_SCHEMA,
    STRING_SCHEMA,
    RouteContract,
    ok_envelope_with,
    schema_ref,
)
from bot.app.web.webapp.common import _json_error, _require_user_id
from bot.app.web.webapp.contract_schemas import user_contract
from bot.app.web.webapp.rate_limits import check_request_limits, client_ip
from bot.app.web.webapp.response_helpers import json_response
from db.dal import user_dal
from db.vpn_block_report_models import VpnBlockReport

from .ip_resolver import IpGeoResolver, get_default_ip_resolver
from .store import (
    VALID_FAILURE_STAGES,
    VALID_FLAVORS,
    VALID_NETWORK_TRANSPORTS,
    VALID_PLATFORMS,
    VpnBlockReportInput,
    VpnBlockReportStore,
)

logger = logging.getLogger(__name__)

MAX_REPORT_BODY_BYTES = 8 * 1024
APP_KEY_IP_RESOLVER = web.AppKey("vpn_block_reports_ip_resolver", IpGeoResolver)


def _clean_single_line(value: str | None, max_len: int) -> str:
    return " ".join(str(value or "").strip().split())[:max_len]


class VpnBlockReportBody(HttpBodyModel):
    platform: str = Field(default="android", max_length=16)
    app_version: str = Field(default="", max_length=32)
    app_flavor: str = Field(default="", max_length=16)

    server_name: str = Field(default="", max_length=160)
    server_address: str = Field(default="", max_length=255)
    server_port: int | None = Field(default=None, ge=1, le=65535)
    server_protocol: str = Field(default="", max_length=32)
    server_transport: str = Field(default="", max_length=32)
    server_security: str = Field(default="", max_length=32)
    server_sni: str = Field(default="", max_length=255)
    is_auto_selection: bool = False

    network_transport: str = Field(default="unknown", max_length=16)
    operator_name: str = Field(default="", max_length=120)
    mcc_mnc: str = Field(default="", max_length=16)

    failure_stage: str = Field(default="post_connect_probe", max_length=32)
    failure_reason: str = Field(min_length=1, max_length=64)
    failure_detail: str = Field(default="", max_length=240)
    direct_probe_ok: bool = True
    probe_latency_ms: int | None = Field(default=None, ge=0, le=300_000)

    @field_validator("platform")
    @classmethod
    def _clean_platform(cls, value: str) -> str:
        cleaned = _clean_single_line(value, 16).lower() or "android"
        if cleaned not in VALID_PLATFORMS:
            raise ValueError("invalid_platform")
        return cleaned

    @field_validator("app_flavor")
    @classmethod
    def _clean_flavor(cls, value: str) -> str:
        cleaned = _clean_single_line(value, 16).lower()
        if cleaned not in VALID_FLAVORS:
            raise ValueError("invalid_app_flavor")
        return cleaned

    @field_validator("network_transport")
    @classmethod
    def _clean_network_transport(cls, value: str) -> str:
        cleaned = _clean_single_line(value, 16).lower() or "unknown"
        if cleaned not in VALID_NETWORK_TRANSPORTS:
            raise ValueError("invalid_network_transport")
        return cleaned

    @field_validator("failure_stage")
    @classmethod
    def _clean_failure_stage(cls, value: str) -> str:
        cleaned = _clean_single_line(value, 32).lower() or "post_connect_probe"
        if cleaned not in VALID_FAILURE_STAGES:
            raise ValueError("invalid_failure_stage")
        return cleaned

    @field_validator("failure_reason")
    @classmethod
    def _clean_failure_reason(cls, value: str) -> str:
        cleaned = _clean_single_line(value, 64).lower()
        if not cleaned:
            raise ValueError("invalid_failure_reason")
        return cleaned

    @field_validator("mcc_mnc")
    @classmethod
    def _clean_mcc_mnc(cls, value: str) -> str:
        cleaned = "".join(ch for ch in str(value or "").strip() if ch.isdigit())[:16]
        return cleaned

    @field_validator(
        "app_version",
        "server_name",
        "server_address",
        "server_protocol",
        "server_transport",
        "server_security",
        "server_sni",
        "operator_name",
        "failure_detail",
    )
    @classmethod
    def _strip_control_whitespace(cls, value: str) -> str:
        return " ".join(str(value or "").strip().split())


class VpnBlockReportOut(HttpResponseModel):
    id: str
    user_id: int
    created_at: datetime | None = None
    platform: str
    app_version: str
    app_flavor: str
    server_name: str
    server_address: str
    server_port: int | None = None
    server_protocol: str
    server_transport: str
    server_security: str
    server_sni: str
    is_auto_selection: bool
    network_transport: str
    operator_name: str
    mcc_mnc: str
    client_asn: str
    client_isp: str
    client_country: str
    client_region: str
    client_city: str
    failure_stage: str
    failure_reason: str
    failure_detail: str
    direct_probe_ok: bool
    probe_latency_ms: int | None = None


class VpnBlockServerSummaryOut(HttpResponseModel):
    server_name: str
    server_address: str
    server_protocol: str
    server_security: str
    reports: int
    unique_users: int
    last_seen_at: datetime | None = None


class VpnBlockOperatorSummaryOut(HttpResponseModel):
    network_transport: str
    operator_name: str
    mcc_mnc: str
    client_asn: str
    client_isp: str
    client_country: str
    client_region: str
    reports: int
    unique_users: int
    last_seen_at: datetime | None = None


class VpnBlockServerOperatorSummaryOut(HttpResponseModel):
    server_name: str
    server_address: str
    network_transport: str
    operator_name: str
    mcc_mnc: str
    client_asn: str
    client_isp: str
    client_region: str
    reports: int
    unique_users: int
    last_seen_at: datetime | None = None


def _serialize_report(row: VpnBlockReport) -> VpnBlockReportOut:
    return VpnBlockReportOut(
        id=str(row.id),
        user_id=int(row.user_id),
        created_at=row.created_at,
        platform=str(row.platform or ""),
        app_version=str(row.app_version or ""),
        app_flavor=str(row.app_flavor or ""),
        server_name=str(row.server_name or ""),
        server_address=str(row.server_address or ""),
        server_port=int(row.server_port) if row.server_port is not None else None,
        server_protocol=str(row.server_protocol or ""),
        server_transport=str(row.server_transport or ""),
        server_security=str(row.server_security or ""),
        server_sni=str(row.server_sni or ""),
        is_auto_selection=bool(row.is_auto_selection),
        network_transport=str(row.network_transport or ""),
        operator_name=str(row.operator_name or ""),
        mcc_mnc=str(row.mcc_mnc or ""),
        client_asn=str(row.client_asn or ""),
        client_isp=str(row.client_isp or ""),
        client_country=str(row.client_country or ""),
        client_region=str(row.client_region or ""),
        client_city=str(row.client_city or ""),
        failure_stage=str(row.failure_stage or ""),
        failure_reason=str(row.failure_reason or ""),
        failure_detail=str(row.failure_detail or ""),
        direct_probe_ok=bool(row.direct_probe_ok),
        probe_latency_ms=(int(row.probe_latency_ms) if row.probe_latency_ms is not None else None),
    )


async def _bounded_body(request: web.Request) -> None:
    length = request.content_length
    if length is not None and length > MAX_REPORT_BODY_BYTES:
        raise web.HTTPRequestEntityTooLarge(
            max_size=MAX_REPORT_BODY_BYTES,
            actual_size=length,
            text='{"ok": false, "error": "payload_too_large"}',
            content_type="application/json",
        )


def _parse_int_query(request: web.Request, key: str, default: int, *, low: int, high: int) -> int:
    raw = request.query.get(key)
    if raw is None or not str(raw).strip():
        return default
    try:
        parsed = int(raw)
    except (TypeError, ValueError):
        return default
    return min(max(parsed, low), high)


async def vpn_block_report_create_route(request: web.Request) -> web.Response:
    user_id = _require_user_id(request)
    limited = await check_request_limits(
        request,
        (
            (f"vpn-block-reports:create:user:{int(user_id)}", 20),
            (f"vpn-block-reports:create:ip:{client_ip(request)}", 120),
        ),
        window_seconds=60,
    )
    if limited is not None:
        return limited
    await _bounded_body(request)
    body = await parse_body_or_400(
        request.clone(client_max_size=MAX_REPORT_BODY_BYTES),
        VpnBlockReportBody,
    )
    if not body.server_name and not body.server_address:
        return _json_error(
            400,
            "server_identifier_required",
            "Server name or address is required",
        )

    async with get_session_factory(request)() as session:
        user = await user_dal.get_user_by_id(session, user_id)
    if user is None or user.is_banned:
        return _json_error(403, "access_denied", "Access denied")

    settings = get_settings(request)
    resolver = request.app.get(APP_KEY_IP_RESOLVER) or get_default_ip_resolver()
    # Resolve caller IP to coarse ASN/ISP/region and immediately discard the raw IP.
    geo = await resolver.resolve(client_ip(request), settings=settings)

    store = VpnBlockReportStore(get_session_factory(request))
    try:
        row, deduplicated = await store.record_report(
            VpnBlockReportInput(
                user_id=user_id,
                platform=body.platform,
                app_version=body.app_version[:32],
                app_flavor=body.app_flavor[:16],
                server_name=body.server_name[:160],
                server_address=body.server_address[:255],
                server_port=body.server_port,
                server_protocol=body.server_protocol[:32].lower(),
                server_transport=body.server_transport[:32].lower(),
                server_security=body.server_security[:32].lower(),
                server_sni=body.server_sni[:255].lower(),
                is_auto_selection=body.is_auto_selection,
                network_transport=body.network_transport,
                operator_name=body.operator_name[:120],
                mcc_mnc=body.mcc_mnc[:16],
                failure_stage=body.failure_stage,
                failure_reason=body.failure_reason[:64],
                failure_detail=body.failure_detail[:240],
                direct_probe_ok=body.direct_probe_ok,
                probe_latency_ms=body.probe_latency_ms,
                geo=geo,
            )
        )
    except Exception:
        logger.exception("Failed to persist VPN block report for user %s.", user_id)
        return _json_error(500, "vpn_block_report_storage_error", "Could not store block report")

    return json_response(
        {
            "ok": True,
            "report_id": str(row.id),
            "deduplicated": deduplicated,
        }
    )


async def admin_vpn_block_reports_list_route(request: web.Request) -> web.Response:
    _require_admin_user_id(request)
    hours = _parse_int_query(request, "hours", 24, low=1, high=720)
    limit = _parse_int_query(request, "limit", 50, low=1, high=200)
    offset = _parse_int_query(request, "offset", 0, low=0, high=100_000)

    store = VpnBlockReportStore(get_session_factory(request))
    rows, total = await store.list_reports(
        hours=hours,
        server_address=str(request.query.get("server_address") or ""),
        mcc_mnc=str(request.query.get("mcc_mnc") or ""),
        client_asn=str(request.query.get("client_asn") or ""),
        network_transport=str(request.query.get("network_transport") or ""),
        failure_stage=str(request.query.get("failure_stage") or ""),
        limit=limit,
        offset=offset,
    )
    return json_response(
        {
            "ok": True,
            "window_hours": hours,
            "total": total,
            "limit": limit,
            "offset": offset,
            "reports": [_serialize_report(row).model_dump(mode="json") for row in rows],
        }
    )


async def admin_vpn_block_reports_summary_route(request: web.Request) -> web.Response:
    _require_admin_user_id(request)
    hours = _parse_int_query(request, "hours", 24, low=1, high=720)
    limit = _parse_int_query(request, "limit", 50, low=1, high=200)

    store = VpnBlockReportStore(get_session_factory(request))
    summary = await store.summarize_reports(hours=hours, limit=limit)
    return json_response(
        {
            "ok": True,
            "window_hours": summary.window_hours,
            "total_reports": summary.total_reports,
            "unique_users": summary.unique_users,
            "by_server": [
                VpnBlockServerSummaryOut(
                    server_name=item.server_name,
                    server_address=item.server_address,
                    server_protocol=item.server_protocol,
                    server_security=item.server_security,
                    reports=item.reports,
                    unique_users=item.unique_users,
                    last_seen_at=item.last_seen_at,
                ).model_dump(mode="json")
                for item in summary.by_server
            ],
            "by_operator": [
                VpnBlockOperatorSummaryOut(
                    network_transport=item.network_transport,
                    operator_name=item.operator_name,
                    mcc_mnc=item.mcc_mnc,
                    client_asn=item.client_asn,
                    client_isp=item.client_isp,
                    client_country=item.client_country,
                    client_region=item.client_region,
                    reports=item.reports,
                    unique_users=item.unique_users,
                    last_seen_at=item.last_seen_at,
                ).model_dump(mode="json")
                for item in summary.by_operator
            ],
            "by_server_operator": [
                VpnBlockServerOperatorSummaryOut(
                    server_name=item.server_name,
                    server_address=item.server_address,
                    network_transport=item.network_transport,
                    operator_name=item.operator_name,
                    mcc_mnc=item.mcc_mnc,
                    client_asn=item.client_asn,
                    client_isp=item.client_isp,
                    client_region=item.client_region,
                    reports=item.reports,
                    unique_users=item.unique_users,
                    last_seen_at=item.last_seen_at,
                ).model_dump(mode="json")
                for item in summary.by_server_operator
            ],
        }
    )


VPN_BLOCK_REPORTS_ROUTE_CONTRACTS: dict[str, RouteContract] = {
    "vpn_block_report_create_route": user_contract(
        request_model=VpnBlockReportBody,
        response_schema=ok_envelope_with(
            {
                "report_id": STRING_SCHEMA,
                "deduplicated": BOOLEAN_SCHEMA,
            }
        ),
    ),
    "admin_vpn_block_reports_list_route": RouteContract(
        security=ADMIN_SECURITY,
        response_schema=ok_envelope_with(
            {
                "window_hours": INTEGER_SCHEMA,
                "total": INTEGER_SCHEMA,
                "limit": INTEGER_SCHEMA,
                "offset": INTEGER_SCHEMA,
                "reports": {"type": "array", "items": schema_ref(VpnBlockReportOut)},
            }
        ),
        models=(VpnBlockReportOut,),
    ),
    "admin_vpn_block_reports_summary_route": RouteContract(
        security=ADMIN_SECURITY,
        response_schema=ok_envelope_with(
            {
                "window_hours": INTEGER_SCHEMA,
                "total_reports": INTEGER_SCHEMA,
                "unique_users": INTEGER_SCHEMA,
                "by_server": {"type": "array", "items": schema_ref(VpnBlockServerSummaryOut)},
                "by_operator": {"type": "array", "items": schema_ref(VpnBlockOperatorSummaryOut)},
                "by_server_operator": {
                    "type": "array",
                    "items": schema_ref(VpnBlockServerOperatorSummaryOut),
                },
            }
        ),
        models=(
            VpnBlockServerSummaryOut,
            VpnBlockOperatorSummaryOut,
            VpnBlockServerOperatorSummaryOut,
        ),
    ),
}


def register_vpn_block_reports_contracts() -> None:
    from bot.app.web.route_contracts import register_contract

    for handler_name, contract in VPN_BLOCK_REPORTS_ROUTE_CONTRACTS.items():
        register_contract(handler_name, contract)


__all__ = [
    "APP_KEY_IP_RESOLVER",
    "VPN_BLOCK_REPORTS_ROUTE_CONTRACTS",
    "VpnBlockOperatorSummaryOut",
    "VpnBlockReportBody",
    "VpnBlockReportOut",
    "VpnBlockServerOperatorSummaryOut",
    "VpnBlockServerSummaryOut",
    "admin_vpn_block_reports_list_route",
    "admin_vpn_block_reports_summary_route",
    "register_vpn_block_reports_contracts",
    "vpn_block_report_create_route",
]
