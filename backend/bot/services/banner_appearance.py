from typing import Annotated, Literal

from pydantic import BaseModel, Field, field_validator

from bot.utils.custom_emoji import valid_emoji_fallback

Tone = Literal["info", "warning", "danger", "success"]


class BannerAppearance(BaseModel):
    color: Annotated[str, Field(pattern=r"^#[0-9a-fA-F]{6}$")] | None = None
    icon: Annotated[str, Field(max_length=64)] | None = None
    icon_custom_emoji_id: Annotated[str, Field(pattern=r"^[1-9][0-9]{0,19}$")] | None = None

    @field_validator("icon")
    @classmethod
    def validate_emoji(cls, value: str | None) -> str | None:
        if value is not None and not valid_emoji_fallback(value):
            raise ValueError("Expected one Unicode emoji")
        return value


class MaintenanceAppearance(BannerAppearance):
    tone: Tone = "warning"
