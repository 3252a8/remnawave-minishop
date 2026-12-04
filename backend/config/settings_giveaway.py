"""Feature-flagged giveaway participation and ticket-tracking settings."""

from __future__ import annotations

from pydantic import Field
from pydantic_settings import BaseSettings


class GiveawaySettings(BaseSettings):
    GIVEAWAY_ENABLED: bool = Field(
        default=False,
        description="Show the giveaway participation UI in the Telegram bot and Mini App.",
    )
    GIVEAWAY_SLUG: str = Field(
        default="giveaway-ym",
        description="Slug recorded in message logs when users confirm giveaway participation.",
    )
    GIVEAWAY_CHANNEL_CHAT_ID: str | None = Field(
        default=None,
        description=(
            "Telegram channel @username or numeric ID checked via getChatMember "
            "before recording giveaway participation. Empty skips the channel check."
        ),
    )
    GIVEAWAY_CHANNEL_URL: str | None = Field(
        default=None,
        description=(
            "Public Telegram channel URL shown on the subscribe button during giveaway check."
        ),
    )
    GIVEAWAY_STARTS_AT: str | None = Field(
        default=None,
        description=(
            "Optional ISO-8601 UTC start timestamp for counting qualifying giveaway "
            "payments and referrals (for example 2026-05-01T00:00:00Z)."
        ),
    )
    GIVEAWAY_ENDS_AT: str | None = Field(
        default=None,
        description=(
            "Optional ISO-8601 UTC end timestamp for counting qualifying giveaway "
            "payments and referrals (for example 2026-05-15T23:59:59Z)."
        ),
    )
    GIVEAWAY_MIN_PAYMENT_RUB: float = Field(
        default=199.0,
        ge=0,
        allow_inf_nan=False,
        description="Minimum RUB subscription payment that grants +3 giveaway bonus tickets.",
    )
    GIVEAWAY_MIN_PAYMENT_XTR: int = Field(
        default=200,
        ge=0,
        description=(
            "Minimum Telegram Stars (XTR) subscription payment that grants +3 giveaway "
            "bonus tickets. 0 disables Stars qualification."
        ),
    )
