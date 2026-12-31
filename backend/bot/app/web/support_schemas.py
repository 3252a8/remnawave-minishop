"""Typed response contracts for support ticket endpoints."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import ConfigDict, Field

from bot.app.web.http_contracts import HttpBodyModel, HttpResponseModel
from bot.plugins.extensions.support_categories import plugin_support_categories
from bot.services.support_message_body import normalize_body_format
from bot.services.support_message_buttons import support_buttons_payload
from db.activity_models import support_message_image_ids
from db.models import Payment
from db.payment_history import PaymentHistoryState, payment_history_state
from db.payment_identity import payment_transaction_id


class SupportCategoryOut(HttpResponseModel):
    id: str
    label: str
    label_key: str | None = None

    @classmethod
    def plugin_options(cls) -> list[dict[str, Any]]:
        return [
            cls(id=key, label=category.label, label_key=category.label_key).model_dump(mode="json")
            for key, category in plugin_support_categories().items()
        ]


class SupportPaymentOut(HttpResponseModel):
    payment_id: int
    transaction_id: str | None = None
    amount: float
    currency: str | None = None
    provider: str | None = None
    created_at: datetime | None = None
    history_state: PaymentHistoryState

    @classmethod
    def from_orm_payment(cls, payment: Payment) -> SupportPaymentOut:
        return cls(
            payment_id=int(payment.payment_id),
            transaction_id=payment_transaction_id(payment),
            amount=float(payment.amount),
            currency=payment.currency,
            provider=payment.provider,
            created_at=payment.created_at,
            history_state=payment_history_state(payment),
        )


class SupportTypingIn(HttpBodyModel):
    typing: bool


class SupportCountsOut(HttpResponseModel):
    """Ticket counters keyed by known statuses, with room for future status keys."""

    model_config = ConfigDict(extra="allow")

    active: int
    closed: int
    total: int


class AdminSupportStatsOut(SupportCountsOut):
    partner_attention_total: int | None = Field(default_factory=lambda: None)
    open: int
    awaiting_user: int
    awaiting_admin: int
    total_unread_admin: int
    # Unread customer messages by ticket status; statuses without any are left out.
    unread_by_status: dict[str, int] = Field(default_factory=dict)


class EmptyObjectOut(HttpResponseModel):
    model_config = ConfigDict(extra="forbid")


class SupportTicketOut(HttpResponseModel):
    ticket_id: int
    user_id: int
    subject: str
    category: str
    priority: str
    status: str
    assigned_admin_id: int | None = None
    last_message_at: datetime | None = None
    last_message_role: str | None = None
    unread_user_count: int
    unread_admin_count: int
    created_at: datetime | None = None
    updated_at: datetime | None = None
    closed_at: datetime | None = None
    revision: int = 1
    change_cursor: int = 0

    @classmethod
    def from_orm_ticket(cls, ticket: Any) -> SupportTicketOut:
        return cls(
            ticket_id=int(ticket.ticket_id),
            user_id=int(ticket.user_id),
            subject=str(ticket.subject),
            category=str(ticket.category),
            priority=str(ticket.priority),
            status=str(ticket.status),
            assigned_admin_id=(
                int(ticket.assigned_admin_id) if ticket.assigned_admin_id is not None else None
            ),
            last_message_at=ticket.last_message_at,
            last_message_role=ticket.last_message_role,
            unread_user_count=int(ticket.unread_user_count or 0),
            unread_admin_count=int(ticket.unread_admin_count or 0),
            created_at=ticket.created_at,
            updated_at=ticket.updated_at,
            closed_at=ticket.closed_at,
            revision=int(ticket.__dict__.get("revision") or 1),
            change_cursor=int(ticket.__dict__.get("change_cursor") or 0),
        )


class AdminSupportUserOut(HttpResponseModel):
    user_id: int | None = None
    telegram_id: int | None = None
    username: str | None = None
    first_name: str | None = None
    last_name: str | None = None
    email: str | None = None
    telegram_photo_url: str | None = None
    is_banned: bool | None = None
    registration_date: datetime | None = None

    @classmethod
    def from_orm_user(cls, user: Any) -> AdminSupportUserOut:
        return cls(
            user_id=int(user.user_id),
            telegram_id=int(user.telegram_id) if user.telegram_id is not None else None,
            username=user.username,
            first_name=user.first_name,
            last_name=user.last_name,
            email=user.email,
            telegram_photo_url=user.telegram_photo_url,
            is_banned=bool(user.is_banned),
            registration_date=user.registration_date,
        )


class SupportTicketHelpArticleOut(HttpResponseModel):
    """The article the customer was reading before writing to support."""

    slug: str
    title: str


class AdminSupportTicketOut(SupportTicketOut):
    user: AdminSupportUserOut | EmptyObjectOut
    help_article: SupportTicketHelpArticleOut | None = Field(default_factory=lambda: None)


class AdminSupportTicketsCreateOut(HttpResponseModel):
    created_count: int
    ticket: AdminSupportTicketOut | None = Field(default_factory=lambda: None)
    ticket_ids: list[int] = Field(default_factory=list)


class SupportMessageButtonOut(HttpResponseModel):
    """A button the admin attached, already resolved to the link it opens."""

    label: str
    url: str
    kind: str
    promo_code: str = ""
    section: str = ""
    icon_custom_emoji_id: str | None = None
    icon_emoji: str = ""
    platform: str = Field(default_factory=str)
    app: str = Field(default_factory=str)


class SupportMessageOut(HttpResponseModel):
    message_id: int
    ticket_id: int
    author_role: str
    author_user_id: int | None = None
    body: str
    #: ``text`` for a plain body, ``html`` for the Telegram-subset markup the
    #: rich composer writes. Clients render the whitelist themselves rather
    #: than trusting the string.
    body_format: str = "text"
    buttons: list[SupportMessageButtonOut] = Field(default_factory=list)
    image_id: str | None = None
    image_ids: list[str] = Field(default_factory=list)
    is_internal_note: bool
    created_at: datetime | None = None
    read_by_user_at: datetime | None = None
    read_by_admin_at: datetime | None = None
    connector_source: str | None = None
    author_label: str | None = None

    @classmethod
    def from_orm_message(cls, message: Any) -> SupportMessageOut:
        return cls(
            message_id=int(message.message_id),
            ticket_id=int(message.ticket_id),
            author_role=str(message.author_role),
            author_user_id=(
                int(message.author_user_id) if message.author_user_id is not None else None
            ),
            body=str(message.body),
            body_format=normalize_body_format(message.__dict__.get("body_format")),
            buttons=[
                SupportMessageButtonOut(**button)
                for button in support_buttons_payload(message.__dict__.get("buttons"))
            ],
            image_id=str(message.image_id) if message.__dict__.get("image_id") else None,
            image_ids=support_message_image_ids(message),
            is_internal_note=bool(message.is_internal_note),
            created_at=message.created_at,
            read_by_user_at=message.read_by_user_at,
            read_by_admin_at=message.read_by_admin_at,
            connector_source=message.__dict__.get("connector_source"),
            author_label=message.__dict__.get("author_label"),
        )


class AdminSupportMessageOut(SupportMessageOut):
    author_name: str | None = None

    @classmethod
    def from_orm_message(
        cls,
        message: Any,
        *,
        author_name: str | None = None,
    ) -> AdminSupportMessageOut:
        payload = SupportMessageOut.from_orm_message(message).model_dump()
        payload["author_name"] = message.__dict__.get("author_label") or author_name
        return cls.model_validate(payload)


class SupportTrafficSnapshotOut(HttpResponseModel):
    used_bytes: int = 0
    limit_bytes: int = 0
    percent: float = 0.0
    left_bytes: int = 0


class AdminSupportUserSnapshotOut(HttpResponseModel):
    user_id: int | None = None
    name: str | None = None
    username: str | None = None
    email: str | None = None
    telegram_id: int | None = None
    language: str | None = None
    registration_date: str | None = None
    email_login: bool | None = None
    subscription_active: bool | None = None
    panel_status: str | None = None
    end_date: str | None = None
    remaining: str | None = None
    tariff: str | None = None
    traffic_regular: SupportTrafficSnapshotOut | None = None
    traffic_premium: SupportTrafficSnapshotOut | None = None
    is_throttled: bool | None = None
    topup_balance_bytes: int | None = None
    premium_topup_balance_bytes: int | None = None
    lifetime_used_traffic_bytes: int | None = None
