from __future__ import annotations

from bot.app.web.route_contracts import RouteContract, register_contract

from .account_contracts import ACCOUNT_ROUTE_CONTRACTS
from .assets_contracts import ASSET_ROUTE_CONTRACTS
from .auth_contracts import AUTH_ROUTE_CONTRACTS
from .balance_contracts import BALANCE_ROUTE_CONTRACTS
from .billing_contracts import BILLING_ROUTE_CONTRACTS
from .devices_contracts import DEVICES_ROUTE_CONTRACTS
from .documents_contracts import DOCUMENTS_ROUTE_CONTRACTS
from .extension_orders import EXTENSION_ORDER_ROUTE_CONTRACTS
from .extension_runtime import EXTENSION_RUNTIME_ROUTE_CONTRACTS
from .family_contracts import FAMILY_ROUTE_CONTRACTS
from .gift_contracts import GIFT_ROUTE_CONTRACTS
from .guides_contracts import GUIDES_ROUTE_CONTRACTS
from .notification_preferences_contracts import NOTIFICATION_PREFERENCES_ROUTE_CONTRACTS
from .pages_contracts import PAGES_ROUTE_CONTRACTS
from .partner_contracts import PARTNER_ROUTE_CONTRACTS
from .payment_history_contracts import PAYMENT_HISTORY_ROUTE_CONTRACTS
from .server_status_contracts import SERVER_STATUS_ROUTE_CONTRACTS
from .subscription_reissue_contracts import SUBSCRIPTION_REISSUE_ROUTE_CONTRACTS
from .support_contracts import SUPPORT_ROUTE_CONTRACTS
from .support_help import SUPPORT_HELP_ROUTE_CONTRACTS
from .telegram_notifications_contracts import TELEGRAM_NOTIFICATIONS_ROUTE_CONTRACTS

WEBAPP_ROUTE_CONTRACTS: dict[str, RouteContract] = {
    **ASSET_ROUTE_CONTRACTS,
    **AUTH_ROUTE_CONTRACTS,
    **BALANCE_ROUTE_CONTRACTS,
    **ACCOUNT_ROUTE_CONTRACTS,
    **BILLING_ROUTE_CONTRACTS,
    **DEVICES_ROUTE_CONTRACTS,
    **DOCUMENTS_ROUTE_CONTRACTS,
    **SUPPORT_HELP_ROUTE_CONTRACTS,
    **EXTENSION_ORDER_ROUTE_CONTRACTS,
    **EXTENSION_RUNTIME_ROUTE_CONTRACTS,
    **GUIDES_ROUTE_CONTRACTS,
    **NOTIFICATION_PREFERENCES_ROUTE_CONTRACTS,
    **PAGES_ROUTE_CONTRACTS,
    **FAMILY_ROUTE_CONTRACTS,
    **GIFT_ROUTE_CONTRACTS,
    **PARTNER_ROUTE_CONTRACTS,
    **PAYMENT_HISTORY_ROUTE_CONTRACTS,
    **SERVER_STATUS_ROUTE_CONTRACTS,
    **SUBSCRIPTION_REISSUE_ROUTE_CONTRACTS,
    **SUPPORT_ROUTE_CONTRACTS,
    **TELEGRAM_NOTIFICATIONS_ROUTE_CONTRACTS,
}


def register_webapp_route_contracts() -> None:
    for handler_name, contract in WEBAPP_ROUTE_CONTRACTS.items():
        register_contract(handler_name, contract)
