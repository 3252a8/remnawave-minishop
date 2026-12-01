"""Built-in multi-platform App Push notifications plugin.

Registers an ``app`` namespaced provider under ``NotificationChannel.PUSH``,
the ``mobile_push`` broadcast channel (with platform filtering), authenticated
device routes under ``/api/push/devices/*``, encrypted device storage and the
durable FCM HTTP v1 delivery worker.
"""

from __future__ import annotations

from collections.abc import Coroutine
from typing import TYPE_CHECKING, Any

from aiohttp import web

from bot.plugins.spec import (
    WEB_SCOPE_WEBAPP,
    Plugin,
    PluginContext,
    WorkerTaskSpec,
)

if TYPE_CHECKING:
    from db.migrator import Migration


def _worker_task(ctx: PluginContext) -> Coroutine[Any, Any, None]:
    from .worker import AppPushDeliveryWorker

    return AppPushDeliveryWorker(
        ctx.settings,
        ctx.require_session_factory(),
    ).run()


class AppPushPlugin(Plugin):
    name = "app_push"
    version = "1.0.0"
    plugin_api_min_version = 1
    plugin_api_max_version = 1

    def setup(self, ctx: PluginContext) -> None:
        from bot.services.broadcast_channels import register_broadcast_channel_provider
        from bot.services.notification_channels import register_notification_channel_provider

        if ctx.session_factory is None:
            return
        from .broadcast import (
            AppPushBroadcastChannelProvider,
            configure_broadcast_session_factory,
        )
        from .provider import AppPushChannelProvider

        configure_broadcast_session_factory(ctx.session_factory)
        register_notification_channel_provider(
            AppPushChannelProvider(ctx.settings, ctx.session_factory)
        )
        register_broadcast_channel_provider(
            AppPushBroadcastChannelProvider(ctx.settings, ctx.session_factory)
        )

    def setup_web(self, ctx: PluginContext, app: web.Application, *, scope: str) -> None:
        if scope != WEB_SCOPE_WEBAPP:
            return
        from .routes import (
            app_push_register_route,
            app_push_status_route,
            app_push_unregister_route,
            register_app_push_contracts,
        )

        app.router.add_get("/api/push/devices/status", app_push_status_route)
        app.router.add_post("/api/push/devices/register", app_push_register_route)
        app.router.add_post("/api/push/devices/unregister", app_push_unregister_route)
        register_app_push_contracts()

    def worker_tasks(self, ctx: PluginContext) -> list[WorkerTaskSpec]:
        return [
            WorkerTaskSpec(
                name="AppPushDeliveryWorker",
                factory=_worker_task,
                enabled=lambda settings: bool(getattr(settings, "APP_PUSH_ENABLED", False)),
            )
        ]

    def migrations(self) -> list[Migration]:
        from .migrations import APP_PUSH_MIGRATIONS

        return list(APP_PUSH_MIGRATIONS)


__all__ = ["AppPushPlugin"]
