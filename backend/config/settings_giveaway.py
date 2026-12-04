"""Feature-flagged Telegram bot giveaway participation settings."""

from __future__ import annotations

from pydantic import Field
from pydantic_settings import BaseSettings


class GiveawaySettings(BaseSettings):
    GIVEAWAY_ENABLED: bool = Field(
        default=False,
        description="Show the giveaway participation button in the Telegram bot main menu.",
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
