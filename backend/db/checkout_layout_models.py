"""Checkout appearance templates, their pictures and the active template."""

from datetime import datetime
from typing import Any

from sqlalchemy import (
    JSON,
    CheckConstraint,
    DateTime,
    Integer,
    LargeBinary,
    SmallInteger,
    String,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from db.base import Base


class CheckoutLayoutRecord(Base):
    """An administrator's template; `layout` keeps only what differs from `based_on`."""

    __tablename__ = "checkout_layouts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    key: Mapped[str] = mapped_column(String(40), unique=True)
    name: Mapped[dict[str, str]] = mapped_column(JSON, default=dict)
    based_on: Mapped[str | None] = mapped_column(String(40))
    layout: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    # NULL: made in this shop; `theme:<key>/<file>`: installed from that file of a theme.
    origin: Mapped[str | None] = mapped_column(String(512), default=None)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class CheckoutLayoutAsset(Base):
    """An immutable template picture addressed by the SHA-256 of its stored bytes."""

    __tablename__ = "checkout_layout_assets"

    sha256: Mapped[str] = mapped_column(String(64), primary_key=True)
    content_type: Mapped[str] = mapped_column(String(32))
    body: Mapped[bytes] = mapped_column(LargeBinary)
    size: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class CheckoutLayoutState(Base):
    """The single row naming the active template (`NULL` = classic checkout)."""

    __tablename__ = "checkout_layout_state"
    __table_args__ = (CheckConstraint("id = 1", name="ck_checkout_layout_state_single_row"),)

    id: Mapped[int] = mapped_column(SmallInteger, primary_key=True, default=1)
    active_key: Mapped[str | None] = mapped_column(String(40))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
