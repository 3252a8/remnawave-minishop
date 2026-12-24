"""Versioned Core contracts available to portable plugin packages."""

CORE_PLUGIN_CAPABILITIES: dict[str, int] = {
    "subscription_management": 1,
    "support_connector": 3,
    "user_ui": 1,
    "login_providers": 1,
    "ui_composition": 4,
    "admin_users_table": 1,
    "message_composition": 1,
    "broadcast_channels": 1,
    "install_guides": 1,
    "external_orders": 1,
    "durable_jobs": 2,
    "rewards": 1,
    "backups": 1,
    "panel_squads_resolver": 1,
    "invite_gate_policy": 1,
}
