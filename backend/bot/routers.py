from aiogram import F, Router

from bot.filters.admin_filter import AdminFilter
from bot.handlers import inline_mode
from bot.handlers.admin import admin_router_aggregate
from bot.handlers.telegram_membership import build_telegram_membership_router
from bot.handlers.user import user_router_aggregate
from bot.handlers.user.checkout_email import build_checkout_email_router
from bot.handlers.user.support_hint import build_support_hint_router
from bot.middlewares.checkout_navigation import CheckoutNavigationMiddleware
from bot.middlewares.confirmation import ConfirmationMiddleware
from bot.plugins import PluginContext, setup_bot_plugins
from config.settings import Settings


def build_root_router(
    settings: Settings,
    plugin_context: PluginContext | None = None,
) -> Router:
    root = Router(name="root")

    # Allow all updates only in private chats (messages, callback queries, etc.)
    root.message.filter(F.chat.type == "private")
    root.callback_query.filter(F.message.chat.type == "private")
    root.callback_query.outer_middleware(ConfirmationMiddleware())
    root.callback_query.middleware(CheckoutNavigationMiddleware())

    root.include_router(build_telegram_membership_router())

    # Public routers
    root.include_router(build_checkout_email_router())
    root.include_router(user_router_aggregate)
    root.include_router(inline_mode.router)

    # Admin routers behind filter
    admin_main_router = Router(name="admin_main_filtered_router")
    admin_filter_instance = AdminFilter()
    admin_main_router.message.filter(admin_filter_instance)
    admin_main_router.callback_query.filter(admin_filter_instance)
    admin_main_router.include_router(admin_router_aggregate)
    root.include_router(admin_main_router)

    # Plugin routers run after the core ones; admin_root keeps the admin filter.
    if plugin_context is not None:
        setup_bot_plugins(plugin_context, user_root=root, admin_root=admin_main_router)

    root.include_router(build_support_hint_router())

    return root
