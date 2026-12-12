"""Trial settings exposed by the admin settings editor."""

from bot.app.web.admin_settings_manifest_types import TRAFFIC_STRATEGY_CHOICES, SettingField
from config.settings_trial import TRIAL_LOGIN_METHODS

TRIAL_SETTINGS_FIELDS: tuple[SettingField, ...] = (
    SettingField(
        "TRIAL_CAPTCHA_ENABLED",
        "bool",
        "pricing",
        "CAPTCHA before trial",
        "Require a short-lived image challenge in Telegram and Mini App before "
        "activating a trial or creating its invoice. Requires Redis.",
        optional=False,
        subsection="trial",
        i18n_label_key="admin_settings_trial_captcha_label",
        i18n_description_key="admin_settings_trial_captcha_description",
    ),
    SettingField(
        "UNUSED_ACCOUNTS_CLEANUP_ENABLED",
        "bool",
        "system",
        "Unused account cleanup",
        "Permanently delete eligible accounts from the panel and shop. Disabled by default. "
        "Payment, balance, gift, partner and usage history protect an account; "
        "unknown panel state is skipped.",
        optional=False,
        subsection="account_cleanup",
        i18n_label_key="admin_settings_account_cleanup_label",
        i18n_description_key="admin_settings_account_cleanup_description",
        i18n_subsection_key="admin_settings_account_cleanup_subsection",
    ),
    SettingField(
        "UNUSED_ACCOUNTS_NO_TRIAL_ENABLED",
        "bool",
        "system",
        "Delete accounts without a trial",
        "Only Telegram accounts without any subscriptions. The period starts at registration.",
        optional=False,
        subsection="account_cleanup",
        i18n_label_key="admin_settings_cleanup_no_trial_label",
        i18n_description_key="admin_settings_cleanup_no_trial_description",
        i18n_subsection_key="admin_settings_account_cleanup_subsection",
    ),
    SettingField(
        "UNUSED_ACCOUNTS_NO_TRIAL_DAYS",
        "int",
        "system",
        "Days without a trial",
        "",
        optional=False,
        min=1,
        max=3650,
        subsection="account_cleanup",
        i18n_label_key="admin_settings_cleanup_no_trial_days_label",
        i18n_subsection_key="admin_settings_account_cleanup_subsection",
    ),
    SettingField(
        "UNUSED_ACCOUNTS_UNUSED_TRIAL_ENABLED",
        "bool",
        "system",
        "Delete unused trials",
        "Only expired trials that have never connected. "
        "The period starts at trial activation. Used-trial history survives cleanup.",
        optional=False,
        subsection="account_cleanup",
        i18n_label_key="admin_settings_cleanup_unused_trial_label",
        i18n_description_key="admin_settings_cleanup_unused_trial_description",
        i18n_subsection_key="admin_settings_account_cleanup_subsection",
    ),
    SettingField(
        "UNUSED_ACCOUNTS_UNUSED_TRIAL_DAYS",
        "int",
        "system",
        "Days after trial activation",
        "",
        optional=False,
        min=1,
        max=3650,
        subsection="account_cleanup",
        i18n_label_key="admin_settings_cleanup_unused_trial_days_label",
        i18n_subsection_key="admin_settings_account_cleanup_subsection",
    ),
    SettingField(
        "TRIAL_ENABLED",
        "bool",
        "pricing",
        "Trial Enabled",
        optional=False,
        subsection="trial",
    ),
    SettingField(
        "TRIAL_PAYMENT_ENABLED",
        "bool",
        "pricing",
        "Paid trial activation",
        "Require a successful payment before trial activation.",
        optional=False,
        subsection="trial",
    ),
    SettingField(
        "TRIAL_PAYMENT_PRICE",
        "float",
        "pricing",
        "Trial activation price",
        (
            "Price in the default payment currency. "
            "Set a positive value when paid activation is enabled."
        ),
        optional=False,
        min=0,
        subsection="trial",
    ),
    SettingField(
        "TRIAL_PAYMENT_STARS_PRICE",
        "int",
        "pricing",
        "Trial activation price in Stars",
        "Telegram Stars price. Set to 0 to hide Stars from the trial checkout.",
        optional=False,
        min=0,
        subsection="trial",
    ),
    SettingField(
        "TRIAL_DURATION_DAYS",
        "int",
        "pricing",
        "Trial Duration Days",
        optional=False,
        min=0,
        subsection="trial",
    ),
    SettingField(
        "TRIAL_TRAFFIC_LIMIT_GB",
        "float",
        "pricing",
        "Trial Traffic Limit Gb",
        optional=False,
        min=0,
        subsection="trial",
    ),
    SettingField(
        "TRIAL_PREMIUM_TRAFFIC_LIMIT_GB",
        "float",
        "pricing",
        "Trial premium traffic limit (GB)",
        (
            "Separate premium traffic limit for trial subscriptions. "
            "0 disables premium traffic enforcement."
        ),
        min=0,
        subsection="trial",
    ),
    SettingField(
        "TRIAL_PREMIUM_TITLE",
        "string",
        "pricing",
        "Trial premium section title",
        "Custom premium section title for trial subscriptions. Empty uses the localized default.",
        subsection="trial",
    ),
    SettingField(
        "TRIAL_HWID_DEVICE_LIMIT",
        "int",
        "pricing",
        "Trial HWID device limit",
        (
            "Hardware device limit for trial subscriptions. "
            "Empty keeps the panel/default limit; 0 means unlimited."
        ),
        min=0,
        subsection="trial",
    ),
    *(
        SettingField(
            f"TRIAL_{method.upper()}_{suffix}",
            kind,
            "pricing",
            f"{method.title()} · {label}",
            min=minimum,
            max=maximum,
            subsection="trial",
            i18n_label_key=f"admin_settings_field_trial_{suffix.lower()}_label",
        )
        for method in TRIAL_LOGIN_METHODS
        for suffix, kind, label, minimum, maximum in (
            ("DURATION_DAYS", "int", "Trial duration, days", 1, 36500),
            ("TRAFFIC_LIMIT_GB", "float", "Trial traffic, GB", 0, 1_000_000),
            ("PREMIUM_TRAFFIC_LIMIT_GB", "float", "Trial premium traffic, GB", 0, 1_000_000),
            ("HWID_DEVICE_LIMIT", "int", "Trial device limit", 0, 2_147_483_647),
        )
    ),
    SettingField(
        "TRIAL_DAYS_STRATEGY",
        "string",
        "pricing",
        "Trial days purchase strategy",
        (
            "Choose whether remaining trial days are added to a purchased tariff or the paid "
            "period starts on the payment date."
        ),
        optional=False,
        choices=(
            ("add_remaining", "Add remaining trial days"),
            ("start_from_payment", "Start from payment date"),
        ),
        subsection="trial",
    ),
    SettingField(
        "TRIAL_TRAFFIC_STRATEGY",
        "string",
        "pricing",
        "Trial Traffic Strategy",
        optional=False,
        choices=TRAFFIC_STRATEGY_CHOICES,
        subsection="trial",
    ),
    SettingField(
        "TRIAL_WITHOUT_OAUTH_ENABLED",
        "bool",
        "system",
        "Trial without OAuth",
        (
            "If disabled, users must link Telegram or an external OAuth provider before "
            "activating a trial. "
            "Disposable email domains always require Telegram."
        ),
        optional=False,
        subsection="email_anti_abuse",
    ),
    SettingField(
        "TRIAL_SQUAD_UUIDS",
        "string",
        "pricing",
        "Trial Internal Squads",
        "Comma-separated UUIDs. Uses USER_SQUAD_UUIDS when empty.",
        subsection="trial",
    ),
    SettingField(
        "TRIAL_PREMIUM_SQUAD_UUIDS",
        "string",
        "pricing",
        "Premium Internal Squads for trial",
        (
            "Comma-separated premium internal squad UUIDs. "
            "Empty value disables premium squads for trials."
        ),
        subsection="trial",
    ),
)
