"""Customer checkout settings for the payments section."""

from bot.app.web.admin_settings_manifest_types import SettingField

CHECKOUT_SETTINGS_FIELDS = [
    SettingField(
        "CHECKOUT_VERIFIED_EMAIL_REQUIRED",
        "bool",
        "payments",
        "Require a verified account email",
        "Customer-initiated purchases and top-ups require a verified account email. Requires SMTP.",
        subsection="checkout",
        i18n_label_key="admin_checkout_email_label",
        i18n_description_key="admin_checkout_email_description",
    ),
    SettingField(
        "PAYMENT_METHODS_DISPLAY_MODE",
        "string",
        "payments",
        "Payment methods display",
        "Choose a compact dropdown or separate payment method buttons in checkout dialogs.",
        optional=False,
        choices=(("dropdown", "Dropdown"), ("buttons", "Separate buttons")),
        subsection="checkout",
        i18n_label_key="admin_settings_field_payment_methods_display_mode_label",
        i18n_description_key="admin_settings_field_payment_methods_display_mode_description",
    ),
]
