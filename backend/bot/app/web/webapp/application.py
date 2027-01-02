import asyncio
import contextlib
import logging

from aiogram import Bot, Dispatcher
from aiohttp import web
from aiohttp.typedefs import Handler
from sqlalchemy.orm import sessionmaker

from bot.app.controllers.dispatcher_context import (
    get_dispatcher_bot_username,
    iter_dispatcher_services,
)
from bot.app.web.admin_api_impl.auth import (
    admin_auth_middleware,
)
from bot.app.web.cache_headers import api_no_store_middleware
from bot.app.web.context import (
    EMAIL_AUTH_SERVICE,
    SERVER_STATUS_SERVICE,
    get_app_i18n,
    get_session_factory,
    initialize_webapp_runtime_context,
    set_bot_username,
    set_core_context,
    set_service_context,
)
from bot.app.web.session import extract_authenticated_user_id
from bot.infra.observability import observability_error_middleware
from bot.services.email_auth_service import EmailAuthService
from bot.services.message_image_service import MESSAGE_IMAGE_REQUEST_MAX_BYTES
from bot.services.server_status import ServerStatusService
from bot.services.settings_override_service import refresh_overrides_from_db
from bot.services.telegram_emoji_catalog import stop_warming, warm_library
from config.settings import Settings
from config.telegram_menu import LIBRARY_KEY, parse_emoji_library
from db.dal import user_dal

from .action_audit import webapp_action_audit_middleware
from .advertising import advertising_identity_middleware
from .assets import (
    _close_shared_http_session,
    _csrf_protection_middleware,
    _ensure_shared_http_session,
    _security_headers_middleware,
    _warm_webapp_logo_cache,
    _webapp_edge_token_middleware,
)
from .assets_looks import look_style_sheets_version
from .common import _json_error
from .guides import warm_subscription_guides_config
from .maintenance import maintenance_middleware
from .owner_bootstrap import owner_bootstrap_middleware
from .resource_middleware import api_resource_middleware, checkout_resource_middleware
from .routes import (
    setup_subscription_webapp_routes,
)
from .telegram_oauth_transport import close_telegram_oauth_http_session
from .theme_settings_move import move_settings_into_themes

logger = logging.getLogger(__name__)

_BAN_CHECK_EXEMPT_PATHS = frozenset(
    {
        "/api/bootstrap",
        "/api/i18n",
        "/api/notification-preferences/unsubscribe",
        "/api/documents",
        "/api/support/help",
    }
)
_BAN_CHECK_EXEMPT_PREFIXES = (
    "/api/admin/",
    "/api/auth/",
    "/api/documents/",
    "/api/pages/",
    "/api/subscription-guides/public/",
    "/api/checkout-layouts/assets/",
)


def _is_ban_check_exempt(path: str) -> bool:
    return (
        not path.startswith("/api/")
        or path == "/api/admin"
        or path in _BAN_CHECK_EXEMPT_PATHS
        or path.startswith(_BAN_CHECK_EXEMPT_PREFIXES)
    )


@web.middleware
async def webapp_banned_user_middleware(
    request: web.Request,
    handler: Handler,
) -> web.StreamResponse:
    """Block banned or missing accounts from reusing existing WebApp API sessions."""

    if _is_ban_check_exempt(request.path):
        return await handler(request)

    user_id = extract_authenticated_user_id(request)
    if user_id is not None:
        async with get_session_factory(request)() as session:
            db_user = await user_dal.get_user_by_id(session, user_id)
        if db_user is None or bool(getattr(db_user, "is_banned", False)):
            return _json_error(403, "access_denied", "Access denied")

    return await handler(request)


def create_subscription_webapp_application(
    dp: Dispatcher,
    bot: Bot | None,
    settings: Settings,
    async_session_factory: sessionmaker,
) -> web.Application:
    app = web.Application(
        client_max_size=MESSAGE_IMAGE_REQUEST_MAX_BYTES,
        middlewares=[
            observability_error_middleware,
            api_no_store_middleware,
            _security_headers_middleware,
            _webapp_edge_token_middleware,
            _csrf_protection_middleware,
            api_resource_middleware,
            checkout_resource_middleware,
            owner_bootstrap_middleware,
            admin_auth_middleware,
            webapp_banned_user_middleware,
            maintenance_middleware,
            advertising_identity_middleware,
            webapp_action_audit_middleware,
        ],
    )
    set_core_context(
        app,
        bot=bot,
        dp=dp,
        settings=settings,
        async_session_factory=async_session_factory,
    )
    initialize_webapp_runtime_context(app)
    app[EMAIL_AUTH_SERVICE] = EmailAuthService(settings, get_app_i18n(app))
    set_service_context(app, "email_auth_service", app[EMAIL_AUTH_SERVICE])
    app[SERVER_STATUS_SERVICE] = ServerStatusService(settings)

    async def _warm_caches(app_obj: web.Application) -> None:
        # Every page names the version of the looks' sheets: half a second of parsing.
        await asyncio.to_thread(look_style_sheets_version)
        try:
            await _warm_webapp_logo_cache(app_obj)
        except Exception:
            logger.exception("Failed to warm webapp logo cache")
        await warm_subscription_guides_config(app_obj)

    warmup_task: asyncio.Task[None] | None = None
    emoji_warmup_task: asyncio.Task[None] | None = None

    async def _warm_emoji_cache() -> None:
        if bot is None:
            return
        try:
            await refresh_overrides_from_db(settings, async_session_factory, keys={LIBRARY_KEY})
            library = parse_emoji_library(settings.TELEGRAM_CUSTOM_EMOJI_LIBRARY_JSON)
            if library.sets or library.manual_ids:
                await warm_library(bot, library)
        except Exception:
            logger.exception("Failed to warm custom emoji cache")

    # The warms fetch the logo from a remote URL and the guides config from the
    # panel; both may hang on network timeouts right after a restart, so they
    # must not delay opening the webapp listener.
    async def _startup(app_obj: web.Application) -> None:
        nonlocal warmup_task, emoji_warmup_task
        # Before the first page: the shop's look moves into its themes once.
        i18n = get_app_i18n(app_obj)
        language = settings.DEFAULT_LANGUAGE

        def theme_name(name: str) -> str:
            if i18n is None:
                return name
            return i18n.gettext(language, "theme_moved_name", name=name)

        await move_settings_into_themes(settings, async_session_factory, theme_name)
        await app_obj[SERVER_STATUS_SERVICE].start()
        await _ensure_shared_http_session()
        warmup_task = asyncio.create_task(_warm_caches(app_obj))
        emoji_warmup_task = asyncio.create_task(_warm_emoji_cache())

    async def _shutdown(app_obj: web.Application) -> None:
        if emoji_warmup_task is not None and not emoji_warmup_task.done():
            emoji_warmup_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await emoji_warmup_task
        if bot is not None:
            await stop_warming(bot)
        if warmup_task is not None and not warmup_task.done():
            warmup_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await warmup_task
        await close_telegram_oauth_http_session()
        await _close_shared_http_session()
        await app_obj[SERVER_STATUS_SERVICE].close()

    app.on_startup.append(_startup)
    app.on_shutdown.append(_shutdown)

    from bot.payment_providers import iter_service_keys

    for key, service in iter_dispatcher_services(
        dp,
        (
            "subscription_service",
            "promo_code_service",
            "referral_service",
            "support_service",
            "notification_service",
            "email_auth_service",
            "panel_service",
            "audience_segmentation_service",
            *iter_service_keys(),
        ),
    ):
        set_service_context(app, key, service)

    bot_username = get_dispatcher_bot_username(dp)
    if bot_username:
        set_bot_username(app, bot_username)

    setup_subscription_webapp_routes(app)
    return app
