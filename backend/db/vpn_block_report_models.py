"""Automatic VPN connectivity/block diagnostic reports.

Rows are owned by the built-in ``vpn_block_reports`` plugin. Client IP
addresses are resolved server-side into ASN/ISP/region metadata at ingestion
time and are never stored in this table.
"""

from sqlalchemy import (
    BigInteger,
    Boolean,
    Column,
    DateTime,
    Index,
    Integer,
    String,
)
from sqlalchemy.sql import func

from db.base import Base


class VpnBlockReport(Base):
    __tablename__ = "ext_vpn_block_reports"
    __table_args__ = (
        Index("ix_ext_vpn_block_reports_created_at", "created_at"),
        Index("ix_ext_vpn_block_reports_server_created", "server_address", "created_at"),
        Index(
            "ix_ext_vpn_block_reports_operator_created",
            "mcc_mnc",
            "client_asn",
            "created_at",
        ),
        Index(
            "ix_ext_vpn_block_reports_user_dedup",
            "user_id",
            "server_address",
            "failure_stage",
            "failure_reason",
            "created_at",
        ),
    )

    id = Column(String(32), primary_key=True)
    user_id = Column(BigInteger, nullable=False, index=True)
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())

    platform = Column(String(16), nullable=False, default="android")
    app_version = Column(String(32), nullable=False, default="")
    app_flavor = Column(String(16), nullable=False, default="")

    server_name = Column(String(160), nullable=False, default="")
    server_address = Column(String(255), nullable=False, default="", index=True)
    server_port = Column(Integer, nullable=True)
    server_protocol = Column(String(32), nullable=False, default="")
    server_transport = Column(String(32), nullable=False, default="")
    server_security = Column(String(32), nullable=False, default="")
    server_sni = Column(String(255), nullable=False, default="")
    is_auto_selection = Column(Boolean, nullable=False, default=False)

    network_transport = Column(String(16), nullable=False, default="unknown")
    operator_name = Column(String(120), nullable=False, default="")
    mcc_mnc = Column(String(16), nullable=False, default="", index=True)

    client_asn = Column(String(32), nullable=False, default="", index=True)
    client_isp = Column(String(160), nullable=False, default="")
    client_country = Column(String(8), nullable=False, default="")
    client_region = Column(String(120), nullable=False, default="")
    client_city = Column(String(120), nullable=False, default="")

    failure_stage = Column(String(32), nullable=False, default="post_connect_probe")
    failure_reason = Column(String(64), nullable=False, default="unknown")
    failure_detail = Column(String(240), nullable=False, default="")
    direct_probe_ok = Column(Boolean, nullable=False, default=True)
    probe_latency_ms = Column(Integer, nullable=True)
