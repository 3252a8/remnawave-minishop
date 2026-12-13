"""Trial-related runtime settings."""

from typing import Annotated, Literal

from pydantic import AliasChoices, BeforeValidator, Field
from pydantic_settings import BaseSettings

TRIAL_LOGIN_METHODS = ("email", "telegram", "google", "yandex", "discord", "passkey")


def _blank_as_none(value: object) -> object:
    return None if isinstance(value, str) and not value.strip() else value


TrialDays = Annotated[int | None, Field(ge=1, le=36500), BeforeValidator(_blank_as_none)]
TrialTraffic = Annotated[
    float | None, Field(ge=0, le=1_000_000, allow_inf_nan=False), BeforeValidator(_blank_as_none)
]
TrialDevices = Annotated[int | None, Field(ge=0, le=2_147_483_647), BeforeValidator(_blank_as_none)]


class TrialSettings(BaseSettings):
    TRIAL_EMAIL_DURATION_DAYS: TrialDays = None
    TRIAL_EMAIL_TRAFFIC_LIMIT_GB: TrialTraffic = None
    TRIAL_EMAIL_PREMIUM_TRAFFIC_LIMIT_GB: TrialTraffic = None
    TRIAL_EMAIL_HWID_DEVICE_LIMIT: TrialDevices = None

    TRIAL_TELEGRAM_DURATION_DAYS: TrialDays = None
    TRIAL_TELEGRAM_TRAFFIC_LIMIT_GB: TrialTraffic = None
    TRIAL_TELEGRAM_PREMIUM_TRAFFIC_LIMIT_GB: TrialTraffic = None
    TRIAL_TELEGRAM_HWID_DEVICE_LIMIT: TrialDevices = None

    TRIAL_GOOGLE_DURATION_DAYS: TrialDays = None
    TRIAL_GOOGLE_TRAFFIC_LIMIT_GB: TrialTraffic = None
    TRIAL_GOOGLE_PREMIUM_TRAFFIC_LIMIT_GB: TrialTraffic = None
    TRIAL_GOOGLE_HWID_DEVICE_LIMIT: TrialDevices = None

    TRIAL_YANDEX_DURATION_DAYS: TrialDays = None
    TRIAL_YANDEX_TRAFFIC_LIMIT_GB: TrialTraffic = None
    TRIAL_YANDEX_PREMIUM_TRAFFIC_LIMIT_GB: TrialTraffic = None
    TRIAL_YANDEX_HWID_DEVICE_LIMIT: TrialDevices = None

    TRIAL_DISCORD_DURATION_DAYS: TrialDays = None
    TRIAL_DISCORD_TRAFFIC_LIMIT_GB: TrialTraffic = None
    TRIAL_DISCORD_PREMIUM_TRAFFIC_LIMIT_GB: TrialTraffic = None
    TRIAL_DISCORD_HWID_DEVICE_LIMIT: TrialDevices = None

    TRIAL_PASSKEY_DURATION_DAYS: TrialDays = None
    TRIAL_PASSKEY_TRAFFIC_LIMIT_GB: TrialTraffic = None
    TRIAL_PASSKEY_PREMIUM_TRAFFIC_LIMIT_GB: TrialTraffic = None
    TRIAL_PASSKEY_HWID_DEVICE_LIMIT: TrialDevices = None

    TRIAL_CAPTCHA_ENABLED: bool = Field(default=False)
    UNUSED_ACCOUNTS_CLEANUP_ENABLED: bool = Field(default=False)
    UNUSED_ACCOUNTS_NO_TRIAL_DAYS: int = Field(default=30, ge=1, le=3650)
    UNUSED_ACCOUNTS_UNUSED_TRIAL_DAYS: int = Field(default=30, ge=1, le=3650)
    UNUSED_ACCOUNTS_NO_TRIAL_ENABLED: bool = Field(default=False)
    UNUSED_ACCOUNTS_UNUSED_TRIAL_ENABLED: bool = Field(default=False)
    TRIAL_ENABLED: bool = Field(default=True)
    TRIAL_PAYMENT_ENABLED: bool = Field(
        default=False,
        description="Require a successful payment before trial activation.",
    )
    TRIAL_PAYMENT_PRICE: float = Field(
        default=100.0,
        ge=0,
        allow_inf_nan=False,
        description="Trial activation price in the default payment currency.",
    )
    TRIAL_PAYMENT_STARS_PRICE: int = Field(
        default=100,
        ge=0,
        description="Trial activation price in Telegram Stars; 0 disables Stars for trial.",
    )
    TRIAL_DURATION_DAYS: int = Field(default=3)
    TRIAL_TRAFFIC_LIMIT_GB: float | None = Field(default=5.0)
    TRIAL_PREMIUM_TRAFFIC_LIMIT_GB: float | None = Field(
        default=0.0,
        description=(
            "Separate premium traffic limit for trial subscriptions. "
            "0 disables premium traffic enforcement for trials."
        ),
    )
    TRIAL_PREMIUM_TITLE: str | None = Field(
        default=None,
        description=(
            "Custom premium section title for trial subscriptions. "
            "Empty value uses the localized default."
        ),
    )
    TRIAL_HWID_DEVICE_LIMIT: int | None = Field(
        default=None,
        ge=0,
        description=(
            "Hardware device limit for trial subscriptions. "
            "Empty keeps the panel/default limit; 0 means unlimited."
        ),
    )
    TRIAL_DAYS_STRATEGY: Literal["add_remaining", "start_from_payment"] = Field(
        default="add_remaining",
        description=(
            "How a paid tariff starts while a trial is active: keep the remaining trial "
            "days or start the paid period on the payment date."
        ),
    )
    TRIAL_TRAFFIC_STRATEGY: str = Field(default="NO_RESET")
    TRIAL_WITHOUT_OAUTH_ENABLED: bool = Field(
        default=True,
        description=(
            "Allow trial activation without a linked Telegram or external OAuth identity. "
            "Disposable email domains are still blocked until Telegram is linked."
        ),
        validation_alias=AliasChoices(
            "TRIAL_WITHOUT_OAUTH_ENABLED",
            "TRIAL_WITHOUT_TELEGRAM_ENABLED",
        ),
    )
    TRIAL_SQUAD_UUIDS: str | None = Field(
        default=None,
        description=(
            "Comma-separated UUIDs of internal squads to assign during trial activation. "
            "Falls back to USER_SQUAD_UUIDS when empty."
        ),
    )
    TRIAL_PREMIUM_SQUAD_UUIDS: str | None = Field(
        default=None,
        description=(
            "Comma-separated premium internal squad UUIDs to assign during trial activation. "
            "Empty value disables premium squads for trials."
        ),
    )
