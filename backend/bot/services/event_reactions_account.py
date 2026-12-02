"""Account linking, security push, and merge event reactions."""

from __future__ import annotations

import logging
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any

from bot.services.email_templates import render_account_merged
from bot.services.event_reactions_external_auth import (
    ACCOUNT_MERGE_NOTIFY_REASONS,
    EXTERNAL_MERGE_PROVIDERS,
    react_to_external_identity_link,
)
from bot.services.notification_channels import (
    NotificationOccurrence,
    fanout_push_occurrence,
    occurrence_id_for,
)
from bot.services.user_notification_policy import (
    UserNotificationCategory,
    resolve_user_notification_delivery_plan,
)
from db.models import Subscription, User

if TYPE_CHECKING:
    from bot.plugins import PluginContext
    from bot.services.notification_service import NotificationService

logger = logging.getLogger(__name__)


def _parse_account_datetime(value: Any) -> datetime | None:
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=UTC)
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(str(value))
    except (TypeError, ValueError):
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)


def _format_account_datetime(value: datetime | None) -> str:
    if not value:
        return ""
    normalized = value if value.tzinfo else value.replace(tzinfo=UTC)
    return normalized.strftime("%d.%m.%Y %H:%M")


def _truthy_flag(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return bool(value)
    if isinstance(value, str):
        return value.strip().lower() in {"1", "true", "yes", "on"}
    return bool(value)


class AccountEventReactionsMixin:
    if TYPE_CHECKING:
        ctx: PluginContext

        def _notification_service(self) -> NotificationService | None: ...

        async def _load_user(self, user_id: Any) -> User | None: ...

        async def _load_active_subscription(
            self, user_id: Any, panel_user_uuid: str | None = None
        ) -> Subscription | None: ...

    async def _fanout_security_push(
        self,
        *,
        user: User | None,
        occurrence_id: str,
        event_type: str,
        title_key: str,
        title_fallback: str,
        body_key: str,
        body_fallback: str,
        push_url: str = "/security",
        **format_kwargs: Any,
    ) -> None:
        if user is None:
            return
        raw_user_id = getattr(user, "user_id", None)
        if raw_user_id is None:
            return
        lang = (
            getattr(user, "language_code", None)
            or getattr(self.ctx.settings, "DEFAULT_LANGUAGE", "ru")
            or "ru"
        )
        i18n = self.ctx.i18n

        def _t(key: str, fallback: str) -> str:
            if i18n is not None:
                translated = i18n.gettext(lang, key, **format_kwargs)
                if translated and translated != key:
                    return translated
            return fallback.format(**format_kwargs) if format_kwargs else fallback

        try:
            plan = await resolve_user_notification_delivery_plan(
                self.ctx.settings,
                UserNotificationCategory.SUPPORT,
                user,
                telegram_available=False,
                email_available=False,
            )
            if not plan.push:
                return
            await fanout_push_occurrence(
                settings=self.ctx.settings,
                user=user,
                occurrence=NotificationOccurrence(
                    occurrence_id=occurrence_id,
                    category=UserNotificationCategory.SUPPORT,
                    user_id=int(raw_user_id),
                    push_title=_t(title_key, title_fallback),
                    push_body=_t(body_key, body_fallback),
                    push_url=push_url,
                    event_type=event_type,
                ),
                allowed_namespaces=plan.push_namespaces,
                enforce_category_selection=False,
            )
        except Exception:
            logger.exception(
                "Failed to fan out account security push %s for user %s.",
                occurrence_id,
                raw_user_id,
            )

    async def on_account_email_linked(self, event_name: str, payload: dict[str, Any]) -> None:
        del event_name
        if not _truthy_flag(payload.get("first_link")):
            return
        user_id = payload.get("user_id")
        email = payload.get("email")
        if user_id is None or not email:
            return
        user = await self._load_user(user_id)
        service = self._notification_service()
        if service is not None:
            try:
                await service.notify_account_email_linked(
                    user_id=int(user_id),
                    email=str(email),
                    telegram_id=payload.get("telegram_id") or getattr(user, "telegram_id", None),
                    username=payload.get("username") or getattr(user, "username", None),
                    first_name=payload.get("first_name") or getattr(user, "first_name", None),
                )
            except Exception:
                logger.exception("Failed to react to email link for user %s.", user_id)
        await self._fanout_security_push(
            user=user,
            occurrence_id=occurrence_id_for("account-security-email-linked", int(user_id)),
            event_type="account_security_email_linked",
            title_key="push_account_email_linked_title",
            title_fallback="Email linked to your account",
            body_key="push_account_email_linked_body",
            body_fallback=(
                "A new email address was linked to your account. "
                "If this wasn't you, contact support."
            ),
            push_url="/security",
        )

    async def on_account_telegram_linked(self, event_name: str, payload: dict[str, Any]) -> None:
        del event_name
        if not _truthy_flag(payload.get("first_link")):
            return
        user_id = payload.get("user_id")
        telegram_id = payload.get("telegram_id")
        if user_id is None or not telegram_id:
            return
        user = await self._load_user(user_id)
        service = self._notification_service()
        if service is not None:
            try:
                await service.notify_account_telegram_linked(
                    user_id=int(user_id),
                    email=payload.get("email") or getattr(user, "email", None),
                    telegram_id=int(telegram_id),
                    username=payload.get("username") or getattr(user, "username", None),
                    first_name=payload.get("first_name") or getattr(user, "first_name", None),
                )
            except Exception:
                logger.exception("Failed to react to Telegram link for user %s.", user_id)
        await self._fanout_security_push(
            user=user,
            occurrence_id=occurrence_id_for(
                "account-security-telegram-linked", int(user_id), int(telegram_id)
            ),
            event_type="account_security_telegram_linked",
            title_key="push_account_telegram_linked_title",
            title_fallback="Telegram linked to your account",
            body_key="push_account_telegram_linked_body",
            body_fallback=(
                "A Telegram account was linked to your profile. "
                "If this wasn't you, contact support."
            ),
            push_url="/security",
        )

    async def on_account_external_identity_linked(
        self, event_name: str, payload: dict[str, Any]
    ) -> None:
        del event_name
        await react_to_external_identity_link(self, payload)

    async def on_account_merged(self, event_name: str, payload: dict[str, Any]) -> None:
        del event_name
        reason = str(payload.get("reason") or "").split(":", 1)[0]
        if reason not in ACCOUNT_MERGE_NOTIFY_REASONS:
            return

        target_user_id = payload.get("target_user_id")
        source_user_id = payload.get("source_user_id")
        if target_user_id is None or source_user_id is None:
            return

        service = self._notification_service()
        final_end_date = _parse_account_datetime(payload.get("final_end_date"))
        if final_end_date is None:
            subscription = await self._load_active_subscription(
                target_user_id,
                payload.get("target_panel_user_uuid"),
            )
            final_end_date = getattr(subscription, "end_date", None)

        if service is not None:
            try:
                await service.notify_account_merged(
                    primary_user_id=int(target_user_id),
                    removed_user_id=int(source_user_id),
                    **(
                        {"primary_minishop_id": payload["target_minishop_id"]}
                        if payload.get("target_minishop_id")
                        else {}
                    ),
                    **(
                        {"removed_minishop_id": payload["source_minishop_id"]}
                        if payload.get("source_minishop_id")
                        else {}
                    ),
                    email=payload.get("email"),
                    telegram_id=payload.get("telegram_id"),
                    username=payload.get("username"),
                    first_name=payload.get("first_name"),
                    final_end_date_text=_format_account_datetime(final_end_date),
                    primary_panel_user_uuid=payload.get("target_panel_user_uuid"),
                    source_panel_user_uuid=payload.get("source_panel_user_uuid"),
                    reason=reason,
                    provider=EXTERNAL_MERGE_PROVIDERS.get(reason),
                )
            except Exception:
                logger.exception(
                    "Failed to react to account merge %s -> %s.",
                    source_user_id,
                    target_user_id,
                )

        email_service = self.ctx.email_auth_service
        email = str(payload.get("email") or "").strip()
        if email_service is not None and email and _truthy_flag(payload.get("send_user_email")):
            try:
                content = render_account_merged(
                    self.ctx.settings,
                    language_code=payload.get("language")
                    or getattr(self.ctx.settings, "DEFAULT_LANGUAGE", "ru"),
                    primary_user_id=int(target_user_id),
                    removed_user_id=int(source_user_id),
                    final_end_date_text=_format_account_datetime(final_end_date),
                    i18n=self.ctx.i18n,
                )
                await email_service.send_rendered_email(email=email, content=content)
            except Exception:
                logger.exception("Failed to send account merge email to %s.", email)

        merged_user = await self._load_user(target_user_id)
        await self._fanout_security_push(
            user=merged_user,
            occurrence_id=occurrence_id_for(
                "account-merged", int(target_user_id), int(source_user_id)
            ),
            event_type="account_merged",
            title_key="push_account_merged_title",
            title_fallback="Accounts merged",
            body_key="push_account_merged_body",
            body_fallback="Your accounts were merged. Open the app to review your subscription.",
            push_url="/settings",
        )
