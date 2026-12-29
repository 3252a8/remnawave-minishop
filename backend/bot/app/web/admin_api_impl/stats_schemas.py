"""Statistics, audience history and renewal forecasts for the admin dashboard."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import Field

from bot.app.web.http_contracts import HttpResponseModel

from .payment_schemas import PaymentOut
from .subscription_plan_schemas import AdminActiveTariffOut


class AdminPanelSyncOut(HttpResponseModel):
    status: str
    last_sync_time: datetime | None = None
    details: Any = None
    users_processed: int
    subscriptions_synced: int

    @classmethod
    def from_sync_status(cls, sync_status: Any) -> AdminPanelSyncOut:
        return cls(
            status=sync_status.status if sync_status else "never_run",
            last_sync_time=sync_status.last_sync_time
            if sync_status and sync_status.last_sync_time
            else None,
            details=sync_status.details if sync_status else None,
            users_processed=sync_status.users_processed_from_panel if sync_status else 0,
            subscriptions_synced=sync_status.subscriptions_synced if sync_status else 0,
        )


class AdminAudienceSnapshotOut(HttpResponseModel):
    date: str
    total: int
    paid: int
    trial: int
    free: int
    tariffs: dict[str, int] | None = Field(
        default=None,
        description=(
            "Users outside the trial segment by tariff key; an empty key means no tariff. "
            "Absent when the day has no breakdown."
        ),
    )
    tariffs_restored: bool = Field(
        default=False, description="The breakdown was estimated from purchases after the fact."
    )
    sources: dict[str, int] | None = Field(
        default=None,
        description=(
            "Users by where they came from: partner, invited, ad or self. A user with several "
            "sources counts under the first of these. Absent when the day has no breakdown."
        ),
    )
    sources_restored: bool = Field(
        default=False,
        description="The breakdown was estimated from current attributions after the fact.",
    )


class AdminRenewalMonthOut(HttpResponseModel):
    month: str
    automatic: str
    manual: str
    balance: str
    external: str = Field(description="Expected external payments, net of provider fees.")
    received: str = Field(
        default="0", description="Settled external renewals, net of provider fees."
    )
    total: str | None = Field(
        default=None, description="Settled and still expected external payments, net of fees."
    )
    fees: str = Field(default="0", description="Provider fees already deducted from the month.")


class AdminRenewalWindowOut(HttpResponseModel):
    days: int
    external: str


class AdminRenewalResultOut(HttpResponseModel):
    month: str
    expected: str = Field(description="Last forecast made before the month, net of provider fees.")
    received: str = Field(description="Settled external renewals, net of provider fees.")


class AdminRenewalForecastOut(HttpResponseModel):
    as_of: str
    currency: str
    months: list[AdminRenewalMonthOut]
    rolling: list[AdminRenewalWindowOut] = Field(default_factory=list)
    history: list[AdminRenewalResultOut] = Field(
        default_factory=list, description="Finished months with a saved forecast, newest first."
    )
    unknown: int
    other_currency: int


class AdminStatsOut(HttpResponseModel):
    renewal_forecast: AdminRenewalForecastOut | None = None
    audience_history: list[AdminAudienceSnapshotOut] = Field(default_factory=list)
    users: dict[str, Any]
    financial: dict[str, Any]
    manual_maintenance_enabled: bool = False
    subscription_mrr: float | None = Field(
        default=None,
        description=(
            "Monthly run rate of active subscriptions in the reporting currency, before fees."
        ),
    )
    panel_sync: AdminPanelSyncOut
    recent_payments: list[PaymentOut]
    currency_symbol: str
    active_tariffs: list[AdminActiveTariffOut]
    active_sources: dict[str, int] = Field(
        default_factory=dict,
        description=(
            "Users with an active subscription by where they came from: partner, invited, ad "
            "or self. A user with several sources counts under the first of these."
        ),
    )
    panel: dict[str, Any] | None = None
    queue: dict[str, Any] | None = None
