"""Admin-editable feature-flagged giveaway participation settings."""

from bot.app.web.admin_settings_manifest_types import SettingField

GIVEAWAY_SETTINGS_FIELDS: list[SettingField] = [
    SettingField(
        "GIVEAWAY_ENABLED",
        "bool",
        "general",
        "Giveaway participation button",
        "Show the giveaway participation confirmation button in the Telegram bot main menu.",
        optional=False,
        i18n_label_key="admin_settings_field_giveaway_enabled_label",
        i18n_description_key="admin_settings_field_giveaway_enabled_description",
    ),
    SettingField(
        "GIVEAWAY_SLUG",
        "string",
        "general",
        "Giveaway slug",
        "Identifier saved in message logs when a user confirms participation.",
        placeholder="giveaway-ym",
        optional=False,
        i18n_label_key="admin_settings_field_giveaway_slug_label",
        i18n_description_key="admin_settings_field_giveaway_slug_description",
    ),
    SettingField(
        "GIVEAWAY_CHANNEL_CHAT_ID",
        "string",
        "general",
        "Giveaway channel ID or @username",
        (
            "Telegram channel checked via getChatMember before confirming participation. "
            "Leave empty to skip the channel check."
        ),
        placeholder="@your_channel",
        allow_empty=True,
        i18n_label_key="admin_settings_field_giveaway_channel_chat_id_label",
        i18n_description_key="admin_settings_field_giveaway_channel_chat_id_description",
    ),
    SettingField(
        "GIVEAWAY_CHANNEL_URL",
        "url",
        "general",
        "Giveaway channel URL",
        "Link shown on the subscribe button when the user is not yet subscribed to the channel.",
        placeholder="https://t.me/your_channel",
        allow_empty=True,
        i18n_label_key="admin_settings_field_giveaway_channel_url_label",
        i18n_description_key="admin_settings_field_giveaway_channel_url_description",
    ),
]
