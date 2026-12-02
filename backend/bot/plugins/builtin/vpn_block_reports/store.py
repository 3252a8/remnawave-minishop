"""Database persistence and aggregation store for VPN block reports."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import desc, func, select
from sqlalchemy.orm import sessionmaker

from db.vpn_block_report_models import VpnBlockReport

from .ip_resolver import IpGeoInfo

VALID_PLATFORMS = frozenset({"android", "ios", "macos", "windows", "linux"})
VALID_FLAVORS = frozenset({"", "play", "direct", "appstore", "desktop"})
VALID_NETWORK_TRANSPORTS = frozenset({"cellular", "wifi", "ethernet", "other", "unknown"})
VALID_FAILURE_STAGES = frozenset(
    {
        "post_connect_probe",
        "tunnel_start",
        "network_change",
        "xray_outbound_errors",
        "manual_report",
    }
)
DEFAULT_DEDUP_WINDOW_SECONDS = 10 * 60


@dataclass(frozen=True)
class VpnBlockReportInput:
    user_id: int
    platform: str
    app_version: str
    app_flavor: str
    server_name: str
    server_address: str
    server_port: int | None
    server_protocol: str
    server_transport: str
    server_security: str
    server_sni: str
    is_auto_selection: bool
    network_transport: str
    operator_name: str
    mcc_mnc: str
    failure_stage: str
    failure_reason: str
    failure_detail: str
    direct_probe_ok: bool
    probe_latency_ms: int | None
    geo: IpGeoInfo


@dataclass(frozen=True)
class VpnBlockServerSummary:
    server_name: str
    server_address: str
    server_protocol: str
    server_security: str
    reports: int
    unique_users: int
    last_seen_at: datetime | None


@dataclass(frozen=True)
class VpnBlockOperatorSummary:
    network_transport: str
    operator_name: str
    mcc_mnc: str
    client_asn: str
    client_isp: str
    client_country: str
    client_region: str
    reports: int
    unique_users: int
    last_seen_at: datetime | None


@dataclass(frozen=True)
class VpnBlockServerOperatorSummary:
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
    last_seen_at: datetime | None


@dataclass(frozen=True)
class VpnBlockSummary:
    window_hours: int
    total_reports: int
    unique_users: int
    by_server: list[VpnBlockServerSummary]
    by_operator: list[VpnBlockOperatorSummary]
    by_server_operator: list[VpnBlockServerOperatorSummary]


class VpnBlockReportStore:
    """Async store for storing, deduplicating, listing, and summarizing block reports."""

    def __init__(
        self,
        session_factory: sessionmaker,
        *,
        dedup_window_seconds: int = DEFAULT_DEDUP_WINDOW_SECONDS,
    ) -> None:
        self._session_factory = session_factory
        self._dedup_window_seconds = max(0, int(dedup_window_seconds))

    async def record_report(
        self,
        payload: VpnBlockReportInput,
        *,
        now: datetime | None = None,
    ) -> tuple[VpnBlockReport, bool]:
        current = now or datetime.now(UTC)
        async with self._session_factory() as session:
            if self._dedup_window_seconds > 0:
                cutoff = current - timedelta(seconds=self._dedup_window_seconds)
                existing_stmt = (
                    select(VpnBlockReport)
                    .where(
                        VpnBlockReport.user_id == int(payload.user_id),
                        VpnBlockReport.server_address == payload.server_address,
                        VpnBlockReport.failure_stage == payload.failure_stage,
                        VpnBlockReport.failure_reason == payload.failure_reason,
                        VpnBlockReport.created_at >= cutoff,
                    )
                    .order_by(desc(VpnBlockReport.created_at))
                    .limit(1)
                )
                existing = (await session.execute(existing_stmt)).scalar_one_or_none()
                if existing is not None:
                    return existing, True

            row = VpnBlockReport(
                id=uuid.uuid4().hex,
                user_id=int(payload.user_id),
                created_at=current,
                platform=payload.platform,
                app_version=payload.app_version,
                app_flavor=payload.app_flavor,
                server_name=payload.server_name,
                server_address=payload.server_address,
                server_port=payload.server_port,
                server_protocol=payload.server_protocol,
                server_transport=payload.server_transport,
                server_security=payload.server_security,
                server_sni=payload.server_sni,
                is_auto_selection=bool(payload.is_auto_selection),
                network_transport=payload.network_transport,
                operator_name=payload.operator_name,
                mcc_mnc=payload.mcc_mnc,
                client_asn=payload.geo.asn,
                client_isp=payload.geo.isp,
                client_country=payload.geo.country,
                client_region=payload.geo.region,
                client_city=payload.geo.city,
                failure_stage=payload.failure_stage,
                failure_reason=payload.failure_reason,
                failure_detail=payload.failure_detail,
                direct_probe_ok=bool(payload.direct_probe_ok),
                probe_latency_ms=payload.probe_latency_ms,
            )
            session.add(row)
            await session.commit()
            await session.refresh(row)
            return row, False

    async def list_reports(
        self,
        *,
        hours: int = 24,
        server_address: str = "",
        mcc_mnc: str = "",
        client_asn: str = "",
        network_transport: str = "",
        failure_stage: str = "",
        limit: int = 50,
        offset: int = 0,
        now: datetime | None = None,
    ) -> tuple[list[VpnBlockReport], int]:
        window_hours = min(max(1, int(hours)), 720)
        bounded_limit = min(max(1, int(limit)), 200)
        bounded_offset = max(0, int(offset))
        cutoff = (now or datetime.now(UTC)) - timedelta(hours=window_hours)

        conditions: list[Any] = [VpnBlockReport.created_at >= cutoff]
        if server_address.strip():
            conditions.append(VpnBlockReport.server_address == server_address.strip())
        if mcc_mnc.strip():
            conditions.append(VpnBlockReport.mcc_mnc == mcc_mnc.strip())
        if client_asn.strip():
            conditions.append(VpnBlockReport.client_asn == client_asn.strip().upper())
        if network_transport.strip():
            conditions.append(VpnBlockReport.network_transport == network_transport.strip().lower())
        if failure_stage.strip():
            conditions.append(VpnBlockReport.failure_stage == failure_stage.strip().lower())

        async with self._session_factory() as session:
            count_stmt = select(func.count()).select_from(VpnBlockReport).where(*conditions)
            total = int((await session.execute(count_stmt)).scalar() or 0)
            rows_stmt = (
                select(VpnBlockReport)
                .where(*conditions)
                .order_by(desc(VpnBlockReport.created_at), desc(VpnBlockReport.id))
                .limit(bounded_limit)
                .offset(bounded_offset)
            )
            rows = list((await session.execute(rows_stmt)).scalars().all())
        return rows, total

    async def summarize_reports(
        self,
        *,
        hours: int = 24,
        limit: int = 50,
        now: datetime | None = None,
    ) -> VpnBlockSummary:
        window_hours = min(max(1, int(hours)), 720)
        bounded_limit = min(max(1, int(limit)), 200)
        cutoff = (now or datetime.now(UTC)) - timedelta(hours=window_hours)

        async with self._session_factory() as session:
            totals_stmt = select(
                func.count(VpnBlockReport.id),
                func.count(func.distinct(VpnBlockReport.user_id)),
            ).where(VpnBlockReport.created_at >= cutoff)
            totals_row = (await session.execute(totals_stmt)).one()
            total_reports = int(totals_row[0] or 0)
            unique_users = int(totals_row[1] or 0)

            server_count = func.count(VpnBlockReport.id).label("reports")
            server_users = func.count(func.distinct(VpnBlockReport.user_id)).label("unique_users")
            server_last = func.max(VpnBlockReport.created_at).label("last_seen_at")
            by_server_stmt = (
                select(
                    VpnBlockReport.server_name,
                    VpnBlockReport.server_address,
                    VpnBlockReport.server_protocol,
                    VpnBlockReport.server_security,
                    server_count,
                    server_users,
                    server_last,
                )
                .where(VpnBlockReport.created_at >= cutoff)
                .group_by(
                    VpnBlockReport.server_name,
                    VpnBlockReport.server_address,
                    VpnBlockReport.server_protocol,
                    VpnBlockReport.server_security,
                )
                .order_by(desc(server_users), desc(server_count), desc(server_last))
                .limit(bounded_limit)
            )
            by_server_rows = (await session.execute(by_server_stmt)).all()

            op_count = func.count(VpnBlockReport.id).label("reports")
            op_users = func.count(func.distinct(VpnBlockReport.user_id)).label("unique_users")
            op_last = func.max(VpnBlockReport.created_at).label("last_seen_at")
            by_operator_stmt = (
                select(
                    VpnBlockReport.network_transport,
                    VpnBlockReport.operator_name,
                    VpnBlockReport.mcc_mnc,
                    VpnBlockReport.client_asn,
                    VpnBlockReport.client_isp,
                    VpnBlockReport.client_country,
                    VpnBlockReport.client_region,
                    op_count,
                    op_users,
                    op_last,
                )
                .where(VpnBlockReport.created_at >= cutoff)
                .group_by(
                    VpnBlockReport.network_transport,
                    VpnBlockReport.operator_name,
                    VpnBlockReport.mcc_mnc,
                    VpnBlockReport.client_asn,
                    VpnBlockReport.client_isp,
                    VpnBlockReport.client_country,
                    VpnBlockReport.client_region,
                )
                .order_by(desc(op_users), desc(op_count), desc(op_last))
                .limit(bounded_limit)
            )
            by_operator_rows = (await session.execute(by_operator_stmt)).all()

            pair_count = func.count(VpnBlockReport.id).label("reports")
            pair_users = func.count(func.distinct(VpnBlockReport.user_id)).label("unique_users")
            pair_last = func.max(VpnBlockReport.created_at).label("last_seen_at")
            by_pair_stmt = (
                select(
                    VpnBlockReport.server_name,
                    VpnBlockReport.server_address,
                    VpnBlockReport.network_transport,
                    VpnBlockReport.operator_name,
                    VpnBlockReport.mcc_mnc,
                    VpnBlockReport.client_asn,
                    VpnBlockReport.client_isp,
                    VpnBlockReport.client_region,
                    pair_count,
                    pair_users,
                    pair_last,
                )
                .where(VpnBlockReport.created_at >= cutoff)
                .group_by(
                    VpnBlockReport.server_name,
                    VpnBlockReport.server_address,
                    VpnBlockReport.network_transport,
                    VpnBlockReport.operator_name,
                    VpnBlockReport.mcc_mnc,
                    VpnBlockReport.client_asn,
                    VpnBlockReport.client_isp,
                    VpnBlockReport.client_region,
                )
                .order_by(desc(pair_users), desc(pair_count), desc(pair_last))
                .limit(bounded_limit)
            )
            by_pair_rows = (await session.execute(by_pair_stmt)).all()

        return VpnBlockSummary(
            window_hours=window_hours,
            total_reports=total_reports,
            unique_users=unique_users,
            by_server=[
                VpnBlockServerSummary(
                    server_name=str(r[0] or ""),
                    server_address=str(r[1] or ""),
                    server_protocol=str(r[2] or ""),
                    server_security=str(r[3] or ""),
                    reports=int(r[4] or 0),
                    unique_users=int(r[5] or 0),
                    last_seen_at=r[6],
                )
                for r in by_server_rows
            ],
            by_operator=[
                VpnBlockOperatorSummary(
                    network_transport=str(r[0] or ""),
                    operator_name=str(r[1] or ""),
                    mcc_mnc=str(r[2] or ""),
                    client_asn=str(r[3] or ""),
                    client_isp=str(r[4] or ""),
                    client_country=str(r[5] or ""),
                    client_region=str(r[6] or ""),
                    reports=int(r[7] or 0),
                    unique_users=int(r[8] or 0),
                    last_seen_at=r[9],
                )
                for r in by_operator_rows
            ],
            by_server_operator=[
                VpnBlockServerOperatorSummary(
                    server_name=str(r[0] or ""),
                    server_address=str(r[1] or ""),
                    network_transport=str(r[2] or ""),
                    operator_name=str(r[3] or ""),
                    mcc_mnc=str(r[4] or ""),
                    client_asn=str(r[5] or ""),
                    client_isp=str(r[6] or ""),
                    client_region=str(r[7] or ""),
                    reports=int(r[8] or 0),
                    unique_users=int(r[9] or 0),
                    last_seen_at=r[10],
                )
                for r in by_pair_rows
            ],
        )


__all__ = [
    "DEFAULT_DEDUP_WINDOW_SECONDS",
    "VALID_FAILURE_STAGES",
    "VALID_FLAVORS",
    "VALID_NETWORK_TRANSPORTS",
    "VALID_PLATFORMS",
    "VpnBlockOperatorSummary",
    "VpnBlockReportInput",
    "VpnBlockReportStore",
    "VpnBlockServerOperatorSummary",
    "VpnBlockServerSummary",
    "VpnBlockSummary",
]
