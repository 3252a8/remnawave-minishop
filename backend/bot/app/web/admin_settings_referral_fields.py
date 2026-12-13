"""Ordinary referral and welcome-benefit settings."""

from .admin_settings_manifest_types import SettingField

REFERRAL_SETTINGS_FIELDS = (
    SettingField(
        "REFERRAL_PROGRAM_ENABLED",
        "bool",
        "pricing",
        "Referral program",
        (
            "Enable ordinary referral links, attribution, welcome bonuses and payment bonuses. "
            "Promo codes and the partner program remain available."
        ),
        subsection="referral",
    ),
    SettingField(
        "REFERRAL_ONE_BONUS_PER_REFEREE",
        "bool",
        "pricing",
        "First qualifying referral event only",
        (
            "Limit accrual for both participants to the first personal purchase or gift "
            "activation counted through the gift referral option."
        ),
        subsection="referral",
    ),
    SettingField(
        "REFERRAL_GIFT_ACTIVATION_ENABLED",
        "bool",
        "pricing",
        "Count gift activation for referrals",
        (
            "Count successful recipient redemption through an existing invitation. "
            "Enabled by default; no retrospective accrual."
        ),
        subsection="referral",
    ),
    SettingField(
        "REFERRAL_INVITER_BALANCE_ENABLED",
        "bool",
        "pricing",
        "Let inviters choose personal balance instead of days",
        subsection="referral",
    ),
    SettingField(
        "REFERRAL_WELCOME_PREMIUM_GB",
        "float",
        "pricing",
        "Welcome premium traffic (GB)",
        min=0,
        max=1_000_000,
        subsection="referral",
    ),
    SettingField(
        "REFERRAL_WELCOME_BONUS_DAYS",
        "int",
        "pricing",
        "Referral Welcome Bonus Days",
        min=0,
        subsection="referral",
    ),
    SettingField(
        "REFERRAL_WELCOME_BONUS_ADDS_TO_TRIAL",
        "bool",
        "pricing",
        "Referral Welcome Bonus Adds To Trial",
        (
            "Add the welcome bonus days to the free trial instead of granting a separate "
            "bonus subscription at sign-up. Applies while a free trial is enabled."
        ),
        subsection="referral",
    ),
    SettingField(
        "REFERRAL_WELCOME_BONUS_WITHOUT_TELEGRAM_ENABLED",
        "bool",
        "system",
        "Referral Welcome Bonus Without Telegram",
        (
            "If disabled, email-only users must link Telegram before receiving the referral "
            "welcome bonus. Disposable email domains always require Telegram."
        ),
        subsection="email_anti_abuse",
    ),
    SettingField(
        "REFERRAL_WEBAPP_LINK_ENABLED",
        "bool",
        "pricing",
        "Website referral link",
        "Show the website referral link in the user Web App bonus section.",
        subsection="referral",
    ),
    SettingField(
        "REFERRAL_TELEGRAM_LINK_ENABLED",
        "bool",
        "pricing",
        "Telegram referral link",
        "Show the Telegram bot referral link in the user Web App bonus section.",
        subsection="referral",
    ),
)
