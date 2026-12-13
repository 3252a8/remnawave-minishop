"""Login method settings shown together in the admin Web App."""

from bot.app.web.admin_settings_manifest_types import SettingField

LOGIN_METHOD_SETTINGS_FIELDS: tuple[SettingField, ...] = (
    SettingField(
        "LINK_REWARD_REQUIRES_PAID_SUBSCRIPTION",
        "bool",
        "login_methods",
        "Award first-link rewards only with an active subscription",
        description=(
            "With an active paid subscription, the reward is granted at linking. Otherwise it "
            "waits for a successful subscription purchase and activation. Turn this off to "
            "grant rewards at linking even to users who have never bought a subscription."
        ),
    ),
    SettingField(
        "TELEGRAM_LOGIN_ENABLED",
        "bool",
        "login_methods",
        "Telegram login",
        subsection="telegram",
    ),
    SettingField(
        "TELEGRAM_LOGIN_RECOMMENDED",
        "bool",
        "login_methods",
        "Recommended login method",
        description="Prompt users to link this login method until it is configured",
        subsection="telegram",
    ),
    SettingField(
        "TELEGRAM_LOGIN_WIDE_BUTTON",
        "bool",
        "login_methods",
        "Wide login button",
        description="Keep a full-width button when compact login methods are enabled.",
        subsection="telegram",
    ),
    SettingField(
        "TELEGRAM_OAUTH_CLIENT_ID",
        "int",
        "login_methods",
        "Telegram OAuth client ID",
        subsection="telegram",
    ),
    SettingField(
        "TELEGRAM_OAUTH_CLIENT_SECRET",
        "string",
        "login_methods",
        "Telegram OAuth client secret",
        secret=True,
        subsection="telegram",
    ),
    SettingField(
        "TELEGRAM_OAUTH_REQUEST_ACCESS",
        "string",
        "login_methods",
        "Telegram OAuth permissions",
        placeholder="write",
        subsection="telegram",
    ),
    SettingField("EMAIL_LOGIN_ENABLED", "bool", "login_methods", "Email login", subsection="email"),
    SettingField(
        "EMAIL_LOGIN_RECOMMENDED",
        "bool",
        "login_methods",
        "Recommended login method",
        description="Prompt users to link this login method until it is configured",
        subsection="email",
    ),
    SettingField(
        "EMAIL_LOGIN_WIDE_BUTTON",
        "bool",
        "login_methods",
        "Wide login button",
        description="Keep the email form visible when compact login methods are enabled.",
        subsection="email",
    ),
    SettingField(
        "EMAIL_ADDRESS_CHANGE_ENABLED",
        "bool",
        "login_methods",
        "Email address change",
        description=(
            "Allow users to change their primary email after confirming both the current "
            "and new addresses"
        ),
        subsection="email",
    ),
    SettingField(
        "GOOGLE_OIDC_ENABLED", "bool", "login_methods", "Google login", subsection="google"
    ),
    SettingField(
        "GOOGLE_LOGIN_RECOMMENDED",
        "bool",
        "login_methods",
        "Recommended login method",
        description="Prompt users to link this login method until it is configured",
        subsection="google",
    ),
    SettingField(
        "GOOGLE_LOGIN_WIDE_BUTTON",
        "bool",
        "login_methods",
        "Wide login button",
        description="Keep a full-width button when compact login methods are enabled.",
        subsection="google",
    ),
    SettingField(
        "GOOGLE_OIDC_CLIENT_ID",
        "string",
        "login_methods",
        "Google client ID",
        subsection="google",
    ),
    SettingField(
        "GOOGLE_OIDC_CLIENT_SECRET",
        "string",
        "login_methods",
        "Google client secret",
        secret=True,
        subsection="google",
    ),
    SettingField(
        "YANDEX_OIDC_ENABLED", "bool", "login_methods", "Yandex login", subsection="yandex"
    ),
    SettingField(
        "YANDEX_LOGIN_RECOMMENDED",
        "bool",
        "login_methods",
        "Recommended login method",
        description="Prompt users to link this login method until it is configured",
        subsection="yandex",
    ),
    SettingField(
        "YANDEX_LOGIN_WIDE_BUTTON",
        "bool",
        "login_methods",
        "Wide login button",
        description="Keep a full-width button when compact login methods are enabled.",
        subsection="yandex",
    ),
    SettingField(
        "YANDEX_OIDC_CLIENT_ID",
        "string",
        "login_methods",
        "Yandex client ID",
        subsection="yandex",
    ),
    SettingField(
        "YANDEX_OIDC_CLIENT_SECRET",
        "string",
        "login_methods",
        "Yandex client secret",
        secret=True,
        subsection="yandex",
    ),
    SettingField(
        "DISCORD_OIDC_ENABLED", "bool", "login_methods", "Discord login", subsection="discord"
    ),
    SettingField(
        "DISCORD_LOGIN_RECOMMENDED",
        "bool",
        "login_methods",
        "Recommended login method",
        description="Prompt users to link this login method until it is configured",
        subsection="discord",
    ),
    SettingField(
        "DISCORD_LOGIN_WIDE_BUTTON",
        "bool",
        "login_methods",
        "Wide login button",
        description="Keep a full-width button when compact login methods are enabled.",
        subsection="discord",
    ),
    SettingField(
        "DISCORD_OIDC_CLIENT_ID",
        "string",
        "login_methods",
        "Discord client ID",
        subsection="discord",
    ),
    SettingField(
        "DISCORD_OIDC_CLIENT_SECRET",
        "string",
        "login_methods",
        "Discord client secret",
        secret=True,
        subsection="discord",
    ),
    SettingField(
        "PASSKEY_LOGIN_ENABLED", "bool", "login_methods", "Passkey login", subsection="passkey"
    ),
    SettingField(
        "PASSKEY_LOGIN_RECOMMENDED",
        "bool",
        "login_methods",
        "Recommended login method",
        description="Prompt users to link this login method until it is configured",
        subsection="passkey",
    ),
    SettingField(
        "PASSKEY_LOGIN_WIDE_BUTTON",
        "bool",
        "login_methods",
        "Wide login button",
        description="Keep a full-width button when compact login methods are enabled.",
        subsection="passkey",
    ),
    SettingField(
        "PASSKEY_RP_ID",
        "string",
        "login_methods",
        "Passkey RP ID",
        placeholder="app.example.com",
        subsection="passkey",
    ),
    SettingField(
        "PASSKEY_RP_NAME", "string", "login_methods", "Passkey RP name", subsection="passkey"
    ),
    SettingField(
        "PASSKEY_ORIGINS",
        "string",
        "login_methods",
        "Allowed passkey origins",
        placeholder="https://app.example.com",
        subsection="passkey",
    ),
    SettingField(
        "PASSKEY_CHALLENGE_TTL_SECONDS",
        "int",
        "login_methods",
        "Passkey challenge TTL",
        optional=False,
        min=60,
        max=900,
        subsection="passkey",
    ),
    SettingField(
        "QR_LOGIN_ENABLED",
        "bool",
        "login_methods",
        "QR login",
        description=(
            "The browser shows a QR code; a device that is already signed in scans it and "
            "confirms with the number on screen. The new device never contacts Telegram."
        ),
        subsection="qr",
    ),
    SettingField(
        "QR_LOGIN_WIDE_BUTTON",
        "bool",
        "login_methods",
        "Wide login button",
        description="Keep a full-width button when compact login methods are enabled.",
        subsection="qr",
    ),
)


LOGIN_METHOD_SETTINGS_FIELDS += tuple(
    SettingField(
        f"LINK_REWARD_{method.upper()}_{suffix}",
        kind,
        "login_methods",
        label,
        subsection=method,
        **limits,
    )
    for method in ("telegram", "email", "google", "yandex", "discord", "passkey")
    for suffix, kind, label, limits in (
        ("ENABLED", "bool", "Reward first link", {}),
        ("DAYS", "int", "Subscription days for linking", {"min": 0, "max": 36500}),
        (
            "BALANCE_MINOR",
            "int",
            "Personal balance reward",
            {
                "min": 0,
                "max": 10**15,
                "money_minor": True,
                "description": (
                    "Requires an enabled personal balance. The value is stored in minor units "
                    "of the wallet currency; the admin panel edits it in major units."
                ),
            },
        ),
        ("REGULAR_GB", "float", "Regular traffic for linking, GB", {"min": 0, "max": 1_000_000}),
        ("PREMIUM_GB", "float", "Premium traffic for linking, GB", {"min": 0, "max": 1_000_000}),
    )
)
