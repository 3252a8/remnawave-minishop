"""Resolve the trial grant from the account's linked login methods."""

from collections.abc import Set
from dataclasses import dataclass

from sqlalchemy import literal, select
from sqlalchemy.ext.asyncio import AsyncSession

from config.settings import Settings
from config.settings_trial import TRIAL_LOGIN_METHODS
from db.models import User, UserExternalIdentity, UserPasskeyCredential


@dataclass(frozen=True, slots=True)
class TrialTerms:
    days: int
    traffic_gb: float
    premium_gb: float
    devices: int | None


def trial_terms(settings: Settings, linked: Set[str]) -> TrialTerms:
    """Only explicit values compete. Zero is unlimited for each quota."""
    methods = set(TRIAL_LOGIN_METHODS).intersection(linked)

    def best(suffix: str, default: int | float | None) -> int | float | None:
        values = [
            value
            for method in methods
            if (value := getattr(settings, f"TRIAL_{method.upper()}_{suffix}", None)) is not None
        ]
        if not values:
            return default
        if suffix != "DURATION_DAYS" and 0 in values:
            return 0
        return max(values)

    devices = best("HWID_DEVICE_LIMIT", settings.TRIAL_HWID_DEVICE_LIMIT)
    return TrialTerms(
        days=int(best("DURATION_DAYS", settings.TRIAL_DURATION_DAYS) or 0),
        traffic_gb=float(best("TRAFFIC_LIMIT_GB", settings.TRIAL_TRAFFIC_LIMIT_GB) or 0),
        premium_gb=float(
            best("PREMIUM_TRAFFIC_LIMIT_GB", settings.TRIAL_PREMIUM_TRAFFIC_LIMIT_GB) or 0
        ),
        devices=int(devices) if devices is not None else None,
    )


async def account_trial_terms(session: AsyncSession, settings: Settings, user: User) -> TrialTerms:
    """Read links at activation, independent of the current session's login method."""
    linked: set[str] = set()
    if getattr(user, "email", None):
        linked.add("email")
    if getattr(user, "telegram_id", None):
        linked.add("telegram")
    if any(
        getattr(settings, f"TRIAL_{method.upper()}_{suffix}", None) is not None
        for method in TRIAL_LOGIN_METHODS
        if method not in {"email", "telegram"}
        for suffix in (
            "DURATION_DAYS",
            "TRAFFIC_LIMIT_GB",
            "PREMIUM_TRAFFIC_LIMIT_GB",
            "HWID_DEVICE_LIMIT",
        )
    ):
        identities = select(UserExternalIdentity.provider).where(
            UserExternalIdentity.user_id == user.user_id
        )
        passkeys = select(literal("passkey")).where(UserPasskeyCredential.user_id == user.user_id)
        linked.update((await session.execute(identities.union(passkeys))).scalars().all())
    return trial_terms(settings, linked)
