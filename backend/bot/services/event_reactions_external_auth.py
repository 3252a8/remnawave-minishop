"""External-auth event routing shared by the core reaction registry."""

from __future__ import annotations

import logging
from typing import Any

logger = logging.getLogger(__name__)

EXTERNAL_REGISTRATION_PROVIDERS = {
    "discord_oauth": "discord",
    "google_oauth": "google",
    "yandex_oauth": "yandex",
}
EXTERNAL_MERGE_PROVIDERS = {
    "discord_verified_email_link": "discord",
    "discord_oauth_link": "discord",
    "explicit_discord_merge": "discord",
    "explicit_google_merge": "google",
    "explicit_yandex_merge": "yandex",
    "google_verified_email_link": "google",
    "google_oauth_link": "google",
    "yandex_verified_email_link": "yandex",
    "yandex_oauth_link": "yandex",
}
ACCOUNT_MERGE_NOTIFY_REASONS = {
    "admin_manual_merge",
    "email_link",
    "explicit_email_merge",
    "explicit_telegram_merge",
    "telegram_link",
    "login",
    *EXTERNAL_MERGE_PROVIDERS,
}


async def react_to_external_identity_link(reactions: Any, payload: dict[str, Any]) -> None:
    user_id = payload.get("user_id")
    provider = str(payload.get("provider") or "")
    if user_id is None or provider not in {"discord", "google", "yandex"}:
        return
    user = await reactions._load_user(user_id)
    service = reactions._notification_service()
    if service is not None:
        try:
            await service.notify_account_external_identity_linked(
                user_id=int(user_id),
                provider=provider,
                link_source=str(payload.get("link_source") or "settings"),
                email=payload.get("email") or getattr(user, "email", None),
                telegram_id=payload.get("telegram_id") or getattr(user, "telegram_id", None),
                username=payload.get("username") or getattr(user, "username", None),
                first_name=payload.get("first_name") or getattr(user, "first_name", None),
            )
        except Exception:
            logger.exception(
                "Failed to react to external identity link provider=%s user_id=%s.",
                provider,
                user_id,
            )
    fanout = getattr(reactions, "_fanout_security_push", None)
    if callable(fanout):
        from bot.services.notification_channels import occurrence_id_for

        provider_label = {"google": "Google", "yandex": "Yandex", "discord": "Discord"}.get(
            provider, provider.title()
        )
        await fanout(
            user=user,
            occurrence_id=occurrence_id_for(
                "account-security-external-linked", int(user_id), provider
            ),
            event_type="account_security_external_linked",
            title_key="push_account_external_linked_title",
            title_fallback="{provider} linked to your account",
            body_key="push_account_external_linked_body",
            body_fallback=(
                "{provider} sign-in was linked to your account. "
                "If this wasn't you, contact support."
            ),
            push_url="/security",
            provider=provider_label,
        )
