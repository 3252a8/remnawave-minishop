from datetime import datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.sql import func

from db.base import Base


class MessageLog(Base):
    __tablename__ = "message_logs"

    log_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("users.user_id"), nullable=True, index=True
    )
    telegram_username: Mapped[str | None] = mapped_column(String, nullable=True)
    telegram_first_name: Mapped[str | None] = mapped_column(String, nullable=True)
    event_type: Mapped[str] = mapped_column(String, nullable=False, index=True)
    content: Mapped[str | None] = mapped_column(Text, nullable=True)
    raw_update_preview: Mapped[str | None] = mapped_column(Text, nullable=True)
    timestamp: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )
    is_admin_event: Mapped[bool | None] = mapped_column(Boolean, default=False)
    target_user_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("users.user_id"), nullable=True, index=True
    )

    author_user = relationship(
        "User", foreign_keys=[user_id], back_populates="message_logs_authored"
    )
    target_user = relationship(
        "User", foreign_keys=[target_user_id], back_populates="message_logs_targeted"
    )


class SupportTicket(Base):
    __tablename__ = "support_tickets"

    ticket_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("users.user_id"), nullable=False, index=True
    )
    subject: Mapped[str] = mapped_column(String(160), nullable=False)
    category: Mapped[str] = mapped_column(String(129), nullable=False, default="other", index=True)
    priority: Mapped[str] = mapped_column(String(16), nullable=False, default="normal", index=True)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="open", index=True)
    assigned_admin_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True, index=True)
    last_message_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )
    last_message_role: Mapped[str | None] = mapped_column(String(16), nullable=True)
    unread_user_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    unread_admin_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    admin_last_notified_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    admin_last_emailed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), onupdate=func.now()
    )
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    closed_by_admin_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    revision: Mapped[int] = mapped_column(BigInteger, nullable=False, default=1, server_default="1")
    change_cursor: Mapped[int] = mapped_column(
        BigInteger, nullable=False, default=0, server_default="0", index=True
    )
    # The address of the help article the customer was reading, if they came from one.
    help_article: Mapped[str | None] = mapped_column(String(256), nullable=True)

    user = relationship("User")
    messages = relationship(
        "SupportTicketMessage",
        back_populates="ticket",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )

    __table_args__ = (Index("ix_support_tickets_status_last_msg", "status", "last_message_at"),)


class SupportHelpVote(Base):
    """A help article helped a customer; one row however often the button is pressed."""

    __tablename__ = "support_help_votes"

    slug: Mapped[str] = mapped_column(String(256), primary_key=True)
    user_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("users.user_id", ondelete="CASCADE"), primary_key=True, index=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class SupportTicketMessage(Base):
    __tablename__ = "support_ticket_messages"

    message_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    ticket_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("support_tickets.ticket_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    author_role: Mapped[str] = mapped_column(String(16), nullable=False)
    author_user_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("users.user_id"), nullable=True, index=True
    )
    body: Mapped[str] = mapped_column(Text, nullable=False)
    # "text" for everything written before the rich composer; "html" for the
    # Telegram-subset markup it produces. Stored rather than guessed so an old
    # body containing literal tag characters keeps reading as literal text.
    body_format: Mapped[str] = mapped_column(
        String(8), nullable=False, default="text", server_default="text"
    )
    # Resolved buttons attached by an admin, as a JSON array of objects: the
    # caption plus the link every channel opens. Resolved at send time so the
    # chat, Telegram and e-mail agree even after the promo code is edited.
    buttons: Mapped[str | None] = mapped_column(Text, nullable=True)
    image_id: Mapped[str | None] = mapped_column(
        String(32),
        ForeignKey("message_images.image_id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    is_internal_note: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, index=True
    )
    created_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )
    read_by_user_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    read_by_admin_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    connector_source: Mapped[str | None] = mapped_column(String(64), nullable=True)
    author_label: Mapped[str | None] = mapped_column(String(160), nullable=True)
    idempotency_key: Mapped[str | None] = mapped_column(String(160), nullable=True)

    __table_args__ = (
        UniqueConstraint(
            "ticket_id",
            "connector_source",
            "idempotency_key",
            name="uq_support_connector_reply",
        ),
    )

    ticket = relationship("SupportTicket", back_populates="messages")
    author_user = relationship("User")
    additional_images: Mapped[list["SupportMessageImage"]] = relationship(
        lazy="selectin",
        order_by="SupportMessageImage.position",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )

    @property
    def image_ids(self) -> list[str]:
        return support_message_image_ids(self)


class SupportMessageImage(Base):
    __tablename__ = "support_message_images"

    message_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("support_ticket_messages.message_id", ondelete="CASCADE"),
        primary_key=True,
    )
    position: Mapped[int] = mapped_column(Integer, primary_key=True)
    image_id: Mapped[str] = mapped_column(
        String(32),
        ForeignKey("message_images.image_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )


def support_message_image_ids(message: object) -> list[str]:
    fields = vars(message)
    first = fields.get("image_id")
    return [
        *([str(first)] if first else []),
        *(str(image.image_id) for image in fields.get("additional_images", ())),
    ]


class SupportChangeClock(Base):
    """One transactional counter; its row lock orders committed support changes."""

    __tablename__ = "support_change_clock"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=False)
    cursor: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0, server_default="0")


class PanelSyncStatus(Base):
    __tablename__ = "panel_sync_status"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1, autoincrement=False)
    last_sync_time: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    status: Mapped[str | None] = mapped_column(String, nullable=True)
    details: Mapped[str | None] = mapped_column(Text, nullable=True)
    users_processed_from_panel: Mapped[int | None] = mapped_column(Integer, default=0)
    subscriptions_synced: Mapped[int | None] = mapped_column(Integer, default=0)

    __table_args__ = (UniqueConstraint("id"),)


class AdCampaign(Base):
    __tablename__ = "ad_campaigns"

    ad_campaign_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    source: Mapped[str] = mapped_column(String, nullable=False, index=True)
    start_param: Mapped[str] = mapped_column(String, nullable=False, unique=True, index=True)
    cost: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    is_active: Mapped[bool | None] = mapped_column(Boolean, default=True, index=True)
    created_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    stats_reset_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    advertiser_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("users.user_id", ondelete="SET NULL"), nullable=True, index=True
    )
    name: Mapped[str | None] = mapped_column(String(160), nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    report_currency: Mapped[str] = mapped_column(
        String(8), nullable=False, default="RUB", server_default="RUB"
    )
    attribution_window_days: Mapped[int] = mapped_column(
        Integer, nullable=False, default=30, server_default="30"
    )
    spend_source: Mapped[str] = mapped_column(
        String(16), nullable=False, default="legacy", server_default="legacy"
    )

    advertiser = relationship("User", foreign_keys=[advertiser_id])
    attributions = relationship(
        "AdAttribution",
        back_populates="campaign",
        cascade="all, delete-orphan",
    )

    def __repr__(self) -> str:
        return f"<AdCampaign(id={self.ad_campaign_id}, source='{self.source}', start_param='{self.start_param}', cost={self.cost})>"  # noqa: E501


class AdAttribution(Base):
    __tablename__ = "ad_attributions"

    user_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("users.user_id"), primary_key=True, index=True
    )
    ad_campaign_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("ad_campaigns.ad_campaign_id"), nullable=False, index=True
    )
    first_start_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    trial_activated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    user = relationship("User")
    campaign = relationship("AdCampaign", back_populates="attributions")


class AppSettingOverride(Base):
    __tablename__ = "app_setting_overrides"

    key: Mapped[str] = mapped_column(String(128), primary_key=True)
    value: Mapped[str | None] = mapped_column(Text, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )
    updated_by: Mapped[int | None] = mapped_column(BigInteger, nullable=True)


class LocaleOverride(Base):
    __tablename__ = "locale_overrides"

    lang: Mapped[str] = mapped_column(String(16), primary_key=True)
    key: Mapped[str] = mapped_column(String(255), primary_key=True)
    value: Mapped[str] = mapped_column(Text, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )
    updated_by: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
