from bot.app.web.admin_settings_manifest_types import SettingField

CHANNEL_SETTINGS_FIELDS = [
    SettingField(
        "REQUIRED_CHANNEL_ID",
        "int",
        "general",
        "Required Channel ID",
        ("Controls the 'Required Channel ID' setting in admin overrides."),
    ),
    SettingField(
        "REQUIRED_CHANNEL_LINK",
        "string",
        "general",
        "Required Channel Link",
        ("Controls the 'Required Channel Link' setting in admin overrides."),
    ),
    SettingField(
        "REQUIRED_CHANNEL_RECHECK_ENABLED",
        "bool",
        "general",
        "Recheck required channel membership",
        "Ask users who left the channel to join again on their next protected bot action.",
        optional=False,
    ),
    SettingField(
        "REQUIRED_CHANNEL_VERIFICATION_TTL_SECONDS",
        "int",
        "general",
        "Channel membership verification lifetime",
        "Seconds to trust channel membership before checking again.",
        placeholder="900",
        optional=False,
        min=5,
        max=86400,
        i18n_label_key="admin_channel_verification_ttl",
        i18n_description_key="admin_channel_verification_ttl_hint",
    ),
]
