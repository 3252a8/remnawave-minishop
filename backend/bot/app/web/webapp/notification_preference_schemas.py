from __future__ import annotations

from typing import Any

from bot.app.web.http_contracts import HttpBodyModel, HttpResponseModel
from bot.services.user_notification_preferences import UserNotificationPreferences


class NotificationPreferencesPatchBody(HttpBodyModel):
    marketing_email: bool | None = None
    marketing_telegram: bool | None = None
    marketing_push: bool | None = None
    system_email: bool | None = None
    system_telegram: bool | None = None
    system_push: bool | None = None
    push: bool | None = None
    push_notifications_enabled: bool | None = None

    def to_preferences(
        self, current: UserNotificationPreferences | None = None
    ) -> UserNotificationPreferences:
        base = current or UserNotificationPreferences(
            marketing_email=True,
            marketing_telegram=True,
            system_email=True,
            system_telegram=True,
            system_push=True,
            marketing_push=True,
        )
        requested_push = self.push
        if self.push_notifications_enabled is not None:
            requested_push = self.push_notifications_enabled
        system_push = (
            self.system_push
            if self.system_push is not None
            else (requested_push if requested_push is not None else base.system_push)
        )
        marketing_push = (
            self.marketing_push
            if self.marketing_push is not None
            else (requested_push if requested_push is not None else base.marketing_push)
        )
        return UserNotificationPreferences(
            marketing_email=self.marketing_email
            if self.marketing_email is not None
            else base.marketing_email,
            marketing_telegram=self.marketing_telegram
            if self.marketing_telegram is not None
            else base.marketing_telegram,
            system_email=self.system_email if self.system_email is not None else base.system_email,
            system_telegram=self.system_telegram
            if self.system_telegram is not None
            else base.system_telegram,
            system_push=system_push,
            marketing_push=marketing_push,
        )


class EmailNotificationPreferencesPatchBody(HttpBodyModel):
    token: str
    marketing_email: bool
    system_email: bool


class NotificationPreferencesOut(HttpResponseModel):
    marketing_email: bool
    marketing_telegram: bool
    marketing_push: bool = True
    system_email: bool
    system_telegram: bool
    system_push: bool = True
    push: bool = True
    push_notifications_enabled: bool = True

    @classmethod
    def from_user(cls, user: Any) -> NotificationPreferencesOut:
        preferences = UserNotificationPreferences.from_user(user)
        return cls(
            marketing_email=preferences.marketing_email,
            marketing_telegram=preferences.marketing_telegram,
            marketing_push=preferences.marketing_push,
            system_email=preferences.system_email,
            system_telegram=preferences.system_telegram,
            system_push=preferences.system_push,
            push=preferences.push_enabled,
            push_notifications_enabled=preferences.push_enabled,
        )
