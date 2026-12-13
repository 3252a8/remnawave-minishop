"""Administrative controls for exchanging subscription days for add-ons."""

from bot.app.web.admin_settings_manifest_types import SettingField

SUBSCRIPTION_DAYS_SETTINGS_FIELDS: tuple[SettingField, ...] = (
    SettingField(
        "SUBSCRIPTION_DAYS_DEVICES_ENABLED",
        "bool",
        "payments",
        "Pay for extra devices with subscription days",
        "Allow paid period subscriptions to exchange remaining days for device packages.",
        subsection="subscription_days",
    ),
    SettingField(
        "SUBSCRIPTION_DAYS_TRAFFIC_ENABLED",
        "bool",
        "payments",
        "Pay for extra traffic with subscription days",
        "Allow paid period subscriptions to exchange days for regular or premium traffic.",
        subsection="subscription_days",
    ),
    SettingField(
        "SUBSCRIPTION_DAYS_MIN_REMAINING",
        "int",
        "payments",
        "Minimum remaining subscription days",
        "At least this many full days must remain after a purchase paid with days.",
        min=1,
        subsection="subscription_days",
    ),
)

GRACE_SETTINGS_FIELDS: tuple[SettingField, ...] = (
    SettingField(
        "SUBSCRIPTION_GRACE_ENABLED",
        "bool",
        "remnawave",
        "Enable grace access",
        "Keep restricted access temporarily after paid access ends.",
        subsection="subscription_grace",
        i18n_subsection_key="admin_subscription_grace_settings",
    ),
    SettingField(
        "SUBSCRIPTION_GRACE_DAYS",
        "int",
        "remnawave",
        "Grace period (days)",
        "Number of days of restricted access after paid service ends.",
        min=1,
        max=30,
        subsection="subscription_grace",
        i18n_subsection_key="admin_subscription_grace_settings",
    ),
    SettingField(
        "SUBSCRIPTION_GRACE_INTERNAL_UUID",
        "string",
        "remnawave",
        "Grace internal squad",
        "UUID of the restricted internal squad. Required for grace access.",
        subsection="subscription_grace",
        i18n_subsection_key="admin_subscription_grace_settings",
    ),
    SettingField(
        "SUBSCRIPTION_GRACE_EXTERNAL_UUID",
        "string",
        "remnawave",
        "Grace external squad",
        "Optional external squad used during the grace period.",
        subsection="subscription_grace",
        i18n_subsection_key="admin_subscription_grace_settings",
    ),
    SettingField(
        "SUBSCRIPTION_GRACE_APPEARANCE_JSON",
        "text",
        "remnawave",
        "Grace banner appearance",
        "Choose the colour and icon for the customer's grace period notice.",
        subsection="subscription_grace",
        i18n_subsection_key="admin_subscription_grace_settings",
    ),
)
