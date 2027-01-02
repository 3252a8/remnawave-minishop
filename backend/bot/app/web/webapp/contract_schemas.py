from __future__ import annotations

from typing import Any

from pydantic import ConfigDict, Field

from bot.app.web.http_contracts import HttpResponseModel
from bot.app.web.route_contracts import (
    BOOLEAN_SCHEMA,
    INTEGER_SCHEMA,
    NULLABLE_INTEGER_SCHEMA,
    NULLABLE_NUMBER_SCHEMA,
    NULLABLE_STRING_SCHEMA,
    NUMBER_SCHEMA,
    STRING_SCHEMA,
    USER_SECURITY,
    RouteContract,
    ok_envelope_with,
)
from bot.services.checkout_layout_schema import CheckoutLayout

STRING_ARRAY_SCHEMA: dict[str, Any] = {"type": "array", "items": STRING_SCHEMA}
NUMBER_ARRAY_SCHEMA: dict[str, Any] = {"type": "array", "items": NUMBER_SCHEMA}
JSON_ARRAY_SCHEMA: dict[str, Any] = {"type": "array", "items": {}}
OBJECT_MAP_SCHEMA: dict[str, Any] = {"type": "object", "additionalProperties": True}


def public_contract(**kwargs: Any) -> RouteContract:
    return RouteContract(**kwargs)


def user_contract(**kwargs: Any) -> RouteContract:
    return RouteContract(security=USER_SECURITY, **kwargs)


class WebappBootstrapLanguageOut(HttpResponseModel):
    code: str
    label: str
    flag: str
    base: bool


class WebappPluginLoginProviderOut(HttpResponseModel):
    id: str
    name: str
    start_path: str = Field(alias="startPath")


class WebappBootstrapConfigOut(HttpResponseModel):
    model_config = ConfigDict(extra="allow", populate_by_name=True)

    title: str
    maintenance_mode_enabled: bool = Field(default=False, alias="maintenanceModeEnabled")
    primary_color: str | None = Field(default=None, alias="primaryColor")
    user_theme_mode_enabled: bool = Field(alias="userThemeModeEnabled")
    admin_theme_effects_enabled: bool = Field(default=False, alias="adminThemeEffectsEnabled")
    user_theme_effects_toggle_enabled: bool = Field(
        default=False, alias="userThemeEffectsToggleEnabled"
    )
    compact_login_enabled: bool = Field(alias="compactLoginEnabled")
    checkout_addon_value_animation_enabled: bool = Field(alias="checkoutAddonValueAnimationEnabled")
    checkout_addon_editor_expanded_by_default: bool = Field(
        alias="checkoutAddonEditorExpandedByDefault"
    )
    themes_catalog: dict[str, Any] = Field(default_factory=dict, alias="themesCatalog")
    themes_dir: str = Field(alias="themesDir")
    theme_preview_key: str = Field(alias="themePreviewKey")
    logo_url: str = Field(alias="logoUrl")
    favicon_url: str = Field(alias="faviconUrl")
    favicon_use_custom: bool = Field(alias="faviconUseCustom")
    api_base: str = Field(alias="apiBase")
    admin_js_asset: str = Field(alias="adminJsAsset")
    admin_css_asset: str = Field(alias="adminCssAsset")
    # Version of the look style sheets (/webapp-looks/<name>.css?v=…); empty without them.
    look_style_sheets_version: str = Field(default="", alias="lookStyleSheetsVersion")
    telegram_login_bot_username: str = Field(alias="telegramLoginBotUsername")
    telegram_login_bot_id: int = Field(alias="telegramLoginBotId")
    telegram_oauth_client_id: int = Field(alias="telegramOAuthClientId")
    telegram_oauth_request_access: str = Field(alias="telegramOAuthRequestAccess")
    support_url: str = Field(alias="supportUrl")
    server_status_url: str = Field(alias="serverStatusUrl")
    server_status_internal: bool = Field(alias="serverStatusInternal")
    server_status_show_on_home: bool = Field(alias="serverStatusShowOnHome")
    privacy_policy_url: str = Field(alias="privacyPolicyUrl")
    user_agreement_url: str = Field(alias="userAgreementUrl")
    currency: str
    language: str
    languages: list[WebappBootstrapLanguageOut]
    email_auth_enabled: bool = Field(alias="emailAuthEnabled")
    notification_preferences_enabled: bool = Field(alias="notificationPreferencesEnabled")
    dev_mode: bool = Field(alias="devMode")
    auth_providers: list[str] = Field(alias="authProviders")
    plugin_login_providers: list[WebappPluginLoginProviderOut] = Field(
        default_factory=list, alias="pluginLoginProviders"
    )
    recommended_auth_providers: list[str] = Field(alias="recommendedAuthProviders")
    wide_auth_providers: list[str] = Field(alias="wideAuthProviders")
    registration_invite_only_enabled: bool = Field(alias="registrationInviteOnlyEnabled")
    invite_link_prefix: str = Field(default="discount", alias="inviteLinkPrefix")
    checkout_plans: list[dict[str, Any]] = Field(default_factory=list, alias="checkoutPlans")
    # The active purchase appearance template, fully resolved; null keeps the classic checkout.
    checkout_layout: CheckoutLayout | None = Field(default=None, alias="checkoutLayout")
    app_version: str = Field(alias="appVersion")
    app_repository_url: str = Field(alias="appRepositoryUrl")


class WebappBootstrapOut(HttpResponseModel):
    config: WebappBootstrapConfigOut
    i18n: dict[str, dict[str, Any]]


class WebappI18nOut(HttpResponseModel):
    scope: str
    i18n: dict[str, dict[str, Any]]


class SubscriptionGuidesOut(HttpResponseModel):
    enabled: bool
    config: dict[str, Any] | None = None
    guide_document: dict[str, Any] | None = None
    source: str | None = None
    error: str | None = None


class PublicSubscriptionContextOut(HttpResponseModel):
    active: bool
    config_link: str
    connect_url: str
    http_url: str | None = None
    link_mode: str = "panel"
    panel_short_uuid: str | None = None
    install_share_token: str
    username: str
    share_url: str


class PublicSubscriptionGuidesOut(SubscriptionGuidesOut):
    subscription: PublicSubscriptionContextOut | None = None


class InformationPageOut(HttpResponseModel):
    path: str
    markdown: str


ACCOUNT_MERGE_SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "required": [
        "merged",
        "language",
        "primary_user_id",
        "removed_user_id",
        "primary_panel_user_uuid",
        "removed_panel_user_uuid",
        "final_end_date",
        "final_end_date_text",
    ],
    "properties": {
        "merged": BOOLEAN_SCHEMA,
        "language": STRING_SCHEMA,
        "primary_user_id": INTEGER_SCHEMA,
        "removed_user_id": INTEGER_SCHEMA,
        "primary_panel_user_uuid": NULLABLE_STRING_SCHEMA,
        "removed_panel_user_uuid": NULLABLE_STRING_SCHEMA,
        "final_end_date": NULLABLE_STRING_SCHEMA,
        "final_end_date_text": NULLABLE_STRING_SCHEMA,
    },
}
AUTH_RESPONSE_SCHEMA: dict[str, Any] = ok_envelope_with(
    {
        "user_id": NULLABLE_INTEGER_SCHEMA,
        "telegram_id": NULLABLE_INTEGER_SCHEMA,
        "token": STRING_SCHEMA,
        "csrf_token": STRING_SCHEMA,
        "account_merge": ACCOUNT_MERGE_SCHEMA,
    },
    required=["token", "csrf_token"],
)
EMAIL_REQUEST_RESPONSE_SCHEMA: dict[str, Any] = ok_envelope_with(
    {
        "retry_after": NULLABLE_INTEGER_SCHEMA,
        "email_code": STRING_SCHEMA,
        "code": STRING_SCHEMA,
    },
    required=[],
)

PAYMENT_PROVIDER_SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": True,
    "description": "Provider-specific payment payload returned by the selected integration.",
}
PAYMENT_RESPONSE_SCHEMA: dict[str, Any] = ok_envelope_with(
    {
        "action": STRING_SCHEMA,
        "payment_id": INTEGER_SCHEMA,
        "status": STRING_SCHEMA,
        "paid": BOOLEAN_SCHEMA,
        "payment": PAYMENT_PROVIDER_SCHEMA,
        "payment_url": NULLABLE_STRING_SCHEMA,
        "confirmation_url": NULLABLE_STRING_SCHEMA,
    },
    required=[],
)

PAYMENT_METHOD_SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        "id": STRING_SCHEMA,
        "name": STRING_SCHEMA,
        "icon": STRING_SCHEMA,
        "icon_url": STRING_SCHEMA,
        "min_amount": NUMBER_SCHEMA,
        "minimum_amount": NUMBER_SCHEMA,
        "minimum_amount_text": STRING_SCHEMA,
        "shop_min_amount": NUMBER_SCHEMA,
        "shop_max_amount": NUMBER_SCHEMA,
        "shop_limit_currency": STRING_SCHEMA,
        "currency": STRING_SCHEMA,
        "price_managed_externally": BOOLEAN_SCHEMA,
        "balance_supported": BOOLEAN_SCHEMA,
    },
}
PENDING_PAYMENT_SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "required": [
        "payment_id",
        "payment_url",
        "provider",
        "status",
        "amount",
        "base_amount",
        "currency",
        "discount_amount",
        "discount_percent",
        "partner_balance_amount",
        "partner_balance_amount_minor",
        "partner_balance_currency_scale",
        "months",
        "purchased_gb",
        "purchased_hwid_devices",
        "sale_mode",
        "tariff_key",
        "promo_code",
        "promo_effect_summary",
        "checkout_addons",
        "checkout_addons_amount",
        "created_at",
    ],
    "properties": {
        "payment_id": INTEGER_SCHEMA,
        "payment_url": STRING_SCHEMA,
        "provider": STRING_SCHEMA,
        "status": STRING_SCHEMA,
        "amount": NUMBER_SCHEMA,
        "base_amount": NUMBER_SCHEMA,
        "currency": STRING_SCHEMA,
        "discount_amount": NUMBER_SCHEMA,
        "discount_percent": NUMBER_SCHEMA,
        "partner_balance_amount": NUMBER_SCHEMA,
        "partner_balance_amount_minor": INTEGER_SCHEMA,
        "partner_balance_currency_scale": INTEGER_SCHEMA,
        "months": NULLABLE_INTEGER_SCHEMA,
        "purchased_gb": NULLABLE_NUMBER_SCHEMA,
        "purchased_hwid_devices": NULLABLE_INTEGER_SCHEMA,
        "sale_mode": STRING_SCHEMA,
        "tariff_key": NULLABLE_STRING_SCHEMA,
        "promo_code": STRING_SCHEMA,
        "promo_effect_summary": STRING_SCHEMA,
        "checkout_addons": JSON_ARRAY_SCHEMA,
        "checkout_addons_amount": NUMBER_SCHEMA,
        "created_at": STRING_SCHEMA,
    },
}
BALANCE_SOURCE_SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        "id": STRING_SCHEMA,
        "available": BOOLEAN_SCHEMA,
        "recurring_available": BOOLEAN_SCHEMA,
        "adjustable": BOOLEAN_SCHEMA,
        "convertible": BOOLEAN_SCHEMA,
        "status": NULLABLE_STRING_SCHEMA,
        "amount_minor": INTEGER_SCHEMA,
        "amount": STRING_SCHEMA,
        "currency": STRING_SCHEMA,
    },
}
BALANCE_ENTRY_SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        "entry_id": INTEGER_SCHEMA,
        "source_id": STRING_SCHEMA,
        "amount_minor": INTEGER_SCHEMA,
        "kind": STRING_SCHEMA,
        "state": STRING_SCHEMA,
        "reason": NULLABLE_STRING_SCHEMA,
        "reference_type": STRING_SCHEMA,
        "reference_id": STRING_SCHEMA,
        "created_at": NULLABLE_STRING_SCHEMA,
    },
}
BALANCE_SCHEMA: dict[str, Any] = ok_envelope_with(
    {
        "enabled": BOOLEAN_SCHEMA,
        "recurring_enabled": BOOLEAN_SCHEMA,
        "currency": STRING_SCHEMA,
        "currency_scale": INTEGER_SCHEMA,
        "amount_minor": INTEGER_SCHEMA,
        "amount": STRING_SCHEMA,
        "topup_min_amount": NUMBER_SCHEMA,
        "topup_max_amount": NUMBER_SCHEMA,
        "topup_presets": NUMBER_ARRAY_SCHEMA,
        "sources": {"type": "array", "items": BALANCE_SOURCE_SCHEMA},
        "history": {"type": "array", "items": BALANCE_ENTRY_SCHEMA},
    },
    required=[
        "enabled",
        "currency",
        "currency_scale",
        "amount_minor",
        "amount",
        "topup_min_amount",
        "topup_max_amount",
        "topup_presets",
        "sources",
    ],
)
HWID_RENEWAL_SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        "available": BOOLEAN_SCHEMA,
        "device_count": INTEGER_SCHEMA,
        "price": NUMBER_SCHEMA,
        "stars_price": INTEGER_SCHEMA,
        "currency": STRING_SCHEMA,
        "valid_from": NULLABLE_STRING_SCHEMA,
        "valid_from_text": NULLABLE_STRING_SCHEMA,
        "valid_until": NULLABLE_STRING_SCHEMA,
        "valid_until_text": NULLABLE_STRING_SCHEMA,
        "active_until": NULLABLE_STRING_SCHEMA,
        "active_until_text": NULLABLE_STRING_SCHEMA,
        "pricing_period_months": INTEGER_SCHEMA,
        "traffic_bonus_gb": NUMBER_SCHEMA,
    },
}
HWID_DEVICE_PACKAGE_SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        "id": STRING_SCHEMA,
        "tariff_key": STRING_SCHEMA,
        "tariff_name": STRING_SCHEMA,
        "billing_model": STRING_SCHEMA,
        "sale_mode": STRING_SCHEMA,
        "months": NUMBER_SCHEMA,
        "device_count": INTEGER_SCHEMA,
        "price": NUMBER_SCHEMA,
        "stars_price": INTEGER_SCHEMA,
        "currency": STRING_SCHEMA,
        "title": STRING_SCHEMA,
        "subtitle": STRING_SCHEMA,
        "available_payment_method_ids": STRING_ARRAY_SCHEMA,
        "externally_managed_price_method_ids": STRING_ARRAY_SCHEMA,
    },
}
SUBSCRIPTION_DAYS_QUOTE_SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        "eligible": BOOLEAN_SCHEMA,
        "disabled_reason": NULLABLE_STRING_SCHEMA,
        "days_to_charge": NULLABLE_INTEGER_SCHEMA,
        "current_expires_at": NULLABLE_STRING_SCHEMA,
        "next_expires_at": NULLABLE_STRING_SCHEMA,
        "minimum_remaining_days": INTEGER_SCHEMA,
        "quote_token": NULLABLE_STRING_SCHEMA,
        "price_amount": NULLABLE_NUMBER_SCHEMA,
        "currency": STRING_SCHEMA,
    },
    "required": [
        "eligible",
        "disabled_reason",
        "days_to_charge",
        "current_expires_at",
        "next_expires_at",
        "minimum_remaining_days",
        "quote_token",
        "price_amount",
        "currency",
    ],
}
# How a tariff looks (config/tariff_appearance.py); a template's own looks win over it.
TARIFF_APPEARANCE_SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        "accent": STRING_SCHEMA,
        "picture": STRING_SCHEMA,
        "figure": STRING_SCHEMA,
        "label": {"type": "object", "additionalProperties": STRING_SCHEMA},
        "corner": STRING_SCHEMA,
    },
}
PLAN_SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        "id": STRING_SCHEMA,
        "tariff_key": STRING_SCHEMA,
        "tariff_appearance": TARIFF_APPEARANCE_SCHEMA,
        "access_via_link": BOOLEAN_SCHEMA,
        "subscription_days": SUBSCRIPTION_DAYS_QUOTE_SCHEMA,
        "is_default_tariff": BOOLEAN_SCHEMA,
        "tariff_name": STRING_SCHEMA,
        "billing_model": STRING_SCHEMA,
        "description": STRING_SCHEMA,
        "squad_uuids": STRING_ARRAY_SCHEMA,
        "currency": STRING_SCHEMA,
        "hwid_device_limit": NULLABLE_INTEGER_SCHEMA,
        "effective_hwid_device_limit": NULLABLE_INTEGER_SCHEMA,
        "premium_enabled": BOOLEAN_SCHEMA,
        "shop_premium_enabled": BOOLEAN_SCHEMA,
        "premium_monthly_gb": NULLABLE_NUMBER_SCHEMA,
        "premium_title": STRING_SCHEMA,
        "premium_unlimited": BOOLEAN_SCHEMA,
        "traffic_limit_strategy": STRING_SCHEMA,
        "premium_traffic_limit_strategy": STRING_SCHEMA,
        "hwid_device_packages": {"type": "array", "items": HWID_DEVICE_PACKAGE_SCHEMA},
        "sale_mode": STRING_SCHEMA,
        "months": NUMBER_SCHEMA,
        "duration_days": INTEGER_SCHEMA,
        "traffic_gb": NUMBER_SCHEMA,
        "device_count": INTEGER_SCHEMA,
        "price": NUMBER_SCHEMA,
        "stars_price": INTEGER_SCHEMA,
        "title": STRING_SCHEMA,
        "subtitle": STRING_SCHEMA,
        "monthly_gb": NULLABLE_NUMBER_SCHEMA,
        "valid_from": NULLABLE_STRING_SCHEMA,
        "valid_from_text": NULLABLE_STRING_SCHEMA,
        "valid_until": NULLABLE_STRING_SCHEMA,
        "valid_until_text": NULLABLE_STRING_SCHEMA,
        "proration_ratio": NUMBER_SCHEMA,
        "traffic_bonus_gb": NUMBER_SCHEMA,
        "hwid_renewal": HWID_RENEWAL_SCHEMA,
        "available_payment_method_ids": STRING_ARRAY_SCHEMA,
        "externally_managed_price_method_ids": STRING_ARRAY_SCHEMA,
        "checkout_addons": OBJECT_MAP_SCHEMA,
        "checkout_addons_unavailable_payment_method_ids": STRING_ARRAY_SCHEMA,
    },
}
PLAN_LIST_SCHEMA: dict[str, Any] = {"type": "array", "items": PLAN_SCHEMA}
PLAN_OPTIONS_RESPONSE_SCHEMA: dict[str, Any] = ok_envelope_with(
    {
        "plans": PLAN_LIST_SCHEMA,
        "tariff_key": STRING_SCHEMA,
        "tariff_name": STRING_SCHEMA,
        "topup_kind": STRING_SCHEMA,
        "premium_title": STRING_SCHEMA,
        "traffic_percent": INTEGER_SCHEMA,
        "premium_traffic_percent": INTEGER_SCHEMA,
        "premium_limit_bytes": INTEGER_SCHEMA,
        "premium_used_bytes": INTEGER_SCHEMA,
        "premium_baseline_bytes": INTEGER_SCHEMA,
        "premium_topup_balance_bytes": INTEGER_SCHEMA,
        "premium_topup_used_bytes": INTEGER_SCHEMA,
        "premium_bonus_bytes": INTEGER_SCHEMA,
        "premium_unlimited_override": BOOLEAN_SCHEMA,
        "premium_traffic_limited": BOOLEAN_SCHEMA,
        "premium_is_limited": BOOLEAN_SCHEMA,
        "premium_squad_labels": STRING_ARRAY_SCHEMA,
        "premium_node_labels": STRING_ARRAY_SCHEMA,
        "warning_levels": NUMBER_ARRAY_SCHEMA,
        "current_limit": NULLABLE_INTEGER_SCHEMA,
        "extra_hwid_devices": INTEGER_SCHEMA,
        "extra_hwid_devices_valid_until": NULLABLE_STRING_SCHEMA,
        "extra_hwid_devices_valid_until_text": NULLABLE_STRING_SCHEMA,
        "renewal_available": BOOLEAN_SCHEMA,
        "renewal_recommended_count": INTEGER_SCHEMA,
    },
    required=[],
)

TARIFF_CHANGE_LIMIT_PROPERTIES: dict[str, Any] = {
    "monthly_gb": NULLABLE_NUMBER_SCHEMA,
    "hwid_device_limit": NULLABLE_INTEGER_SCHEMA,
    "effective_hwid_device_limit": NULLABLE_INTEGER_SCHEMA,
    "premium_enabled": BOOLEAN_SCHEMA,
    "premium_monthly_gb": NULLABLE_NUMBER_SCHEMA,
    "premium_title": STRING_SCHEMA,
    "premium_unlimited": BOOLEAN_SCHEMA,
    "traffic_limit_strategy": STRING_SCHEMA,
    "premium_traffic_limit_strategy": STRING_SCHEMA,
    "traffic_packages": {"type": "array", "items": NUMBER_SCHEMA},
}
TARIFF_CHANGE_CURRENT_SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "required": ["tariff_key", "title", "description", "billing_model"],
    "properties": {
        "tariff_key": STRING_SCHEMA,
        "title": STRING_SCHEMA,
        "description": STRING_SCHEMA,
        "billing_model": STRING_SCHEMA,
        **TARIFF_CHANGE_LIMIT_PROPERTIES,
    },
}
TARIFF_CHANGE_ACTION_SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        "mode": STRING_SCHEMA,
        "kind": STRING_SCHEMA,
        "title": STRING_SCHEMA,
        "days_after": INTEGER_SCHEMA,
        "remaining_days": INTEGER_SCHEMA,
        "converted_hwid_value_rub": NUMBER_SCHEMA,
        "converted_hwid_days": INTEGER_SCHEMA,
        "converted_hwid_gb": NUMBER_SCHEMA,
        "converted_gb": NUMBER_SCHEMA,
        "traffic_gb": NUMBER_SCHEMA,
        "months": INTEGER_SCHEMA,
        "price": NUMBER_SCHEMA,
        "currency": STRING_SCHEMA,
        "available_payment_method_ids": STRING_ARRAY_SCHEMA,
        "externally_managed_price_method_ids": STRING_ARRAY_SCHEMA,
    },
}
TARIFF_SWITCH_OPTIONS_SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": True,
    "description": "Raw switch calculation details from the subscription service.",
}
TARIFF_CHANGE_TARGET_SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "required": ["tariff_key", "title", "description", "billing_model", "actions"],
    "properties": {
        "tariff_key": STRING_SCHEMA,
        "title": STRING_SCHEMA,
        "description": STRING_SCHEMA,
        "billing_model": STRING_SCHEMA,
        **TARIFF_CHANGE_LIMIT_PROPERTIES,
        "options": TARIFF_SWITCH_OPTIONS_SCHEMA,
        "actions": {"type": "array", "items": TARIFF_CHANGE_ACTION_SCHEMA},
    },
}
TARIFF_CHANGE_OPTIONS_RESPONSE_SCHEMA: dict[str, Any] = ok_envelope_with(
    {
        "current": TARIFF_CHANGE_CURRENT_SCHEMA,
        "targets": {"type": "array", "items": TARIFF_CHANGE_TARGET_SCHEMA},
    },
)
TARIFF_CHANGE_RESPONSE_SCHEMA: dict[str, Any] = ok_envelope_with(
    {
        "subscription_id": INTEGER_SCHEMA,
        "tariff_key": STRING_SCHEMA,
    },
)

WEBAPP_USER_SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        "id": INTEGER_SCHEMA,
        "username": NULLABLE_STRING_SCHEMA,
        "email": NULLABLE_STRING_SCHEMA,
        "email_verified": BOOLEAN_SCHEMA,
        "checkout_email_required": BOOLEAN_SCHEMA,
        "notification_email": NULLABLE_STRING_SCHEMA,
        "notification_preferences": {
            "type": "object",
            "additionalProperties": False,
            "required": [
                "marketing_email",
                "marketing_telegram",
                "system_email",
                "system_telegram",
            ],
            "properties": {
                "marketing_email": BOOLEAN_SCHEMA,
                "marketing_telegram": BOOLEAN_SCHEMA,
                "system_email": BOOLEAN_SCHEMA,
                "system_telegram": BOOLEAN_SCHEMA,
            },
        },
        "email_addresses": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "email": STRING_SCHEMA,
                    "verified": BOOLEAN_SCHEMA,
                    "is_primary": BOOLEAN_SCHEMA,
                    "is_notification": BOOLEAN_SCHEMA,
                    "sources": STRING_ARRAY_SCHEMA,
                },
            },
        },
        "password_auth_enabled": BOOLEAN_SCHEMA,
        "telegram_id": NULLABLE_INTEGER_SCHEMA,
        "telegram_linked": BOOLEAN_SCHEMA,
        "telegram_notifications_status": STRING_SCHEMA,
        "telegram_notifications_enabled": BOOLEAN_SCHEMA,
        "telegram_notifications_need_prompt": BOOLEAN_SCHEMA,
        "telegram_notifications_start_link": NULLABLE_STRING_SCHEMA,
        "telegram_photo_url": STRING_SCHEMA,
        "telegram_photo_fallback_url": STRING_SCHEMA,
        "first_name": NULLABLE_STRING_SCHEMA,
        "language_code": STRING_SCHEMA,
        "is_admin": BOOLEAN_SCHEMA,
        "login_method_rewards": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": [
                    "method",
                    "status",
                    "requires_purchase",
                    "days",
                    "regular_gb",
                    "premium_gb",
                    "amount_minor",
                    "currency",
                ],
                "properties": {
                    "method": STRING_SCHEMA,
                    "status": {
                        "type": "string",
                        "enum": ["available", "awaiting_payment", "pending", "applied", "failed"],
                    },
                    "requires_purchase": BOOLEAN_SCHEMA,
                    "days": INTEGER_SCHEMA,
                    "regular_gb": NUMBER_SCHEMA,
                    "premium_gb": NUMBER_SCHEMA,
                    "amount_minor": INTEGER_SCHEMA,
                    "currency": STRING_SCHEMA,
                },
            },
        },
        "external_identities": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "provider": STRING_SCHEMA,
                    "email": NULLABLE_STRING_SCHEMA,
                    "email_verified": BOOLEAN_SCHEMA,
                    "display_name": NULLABLE_STRING_SCHEMA,
                    "can_unlink": BOOLEAN_SCHEMA,
                },
            },
        },
        "passkeys": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "credential_id": STRING_SCHEMA,
                    "name": STRING_SCHEMA,
                    "created_at": NULLABLE_STRING_SCHEMA,
                    "last_used_at": NULLABLE_STRING_SCHEMA,
                    "backed_up": BOOLEAN_SCHEMA,
                },
            },
        },
    },
}
WEBAPP_SUBSCRIPTION_SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        "active": BOOLEAN_SCHEMA,
        "status": STRING_SCHEMA,
        "grace_until": NULLABLE_STRING_SCHEMA,
        "grace_banner_appearance": STRING_SCHEMA,
        "end_date": NULLABLE_STRING_SCHEMA,
        "end_date_text": NULLABLE_STRING_SCHEMA,
        "days_left": INTEGER_SCHEMA,
        "remaining_text": STRING_SCHEMA,
        "config_link": NULLABLE_STRING_SCHEMA,
        "connect_url": NULLABLE_STRING_SCHEMA,
        "http_url": NULLABLE_STRING_SCHEMA,
        "link_mode": STRING_SCHEMA,
        "panel_short_uuid": NULLABLE_STRING_SCHEMA,
        "install_share_token": NULLABLE_STRING_SCHEMA,
        "install_share_url": NULLABLE_STRING_SCHEMA,
        "traffic_limit": STRING_SCHEMA,
        "traffic_used": STRING_SCHEMA,
        "traffic_limit_bytes": NULLABLE_INTEGER_SCHEMA,
        "traffic_used_bytes": NULLABLE_INTEGER_SCHEMA,
        "tariff_key": NULLABLE_STRING_SCHEMA,
        "tariff_name": NULLABLE_STRING_SCHEMA,
        "tariff_description": NULLABLE_STRING_SCHEMA,
        "premium_title": NULLABLE_STRING_SCHEMA,
        "billing_model": NULLABLE_STRING_SCHEMA,
        "traffic_limit_strategy": STRING_SCHEMA,
        "traffic_next_reset_at": NULLABLE_STRING_SCHEMA,
        "traffic_next_reset_text": NULLABLE_STRING_SCHEMA,
        "tier_baseline_bytes": NULLABLE_INTEGER_SCHEMA,
        "topup_balance_bytes": NULLABLE_INTEGER_SCHEMA,
        "premium_limit": STRING_SCHEMA,
        "premium_used": STRING_SCHEMA,
        "premium_limit_bytes": NULLABLE_INTEGER_SCHEMA,
        "premium_used_bytes": NULLABLE_INTEGER_SCHEMA,
        "premium_baseline_bytes": NULLABLE_INTEGER_SCHEMA,
        "premium_topup_balance_bytes": NULLABLE_INTEGER_SCHEMA,
        "premium_topup_used_bytes": NULLABLE_INTEGER_SCHEMA,
        "premium_bonus_bytes": INTEGER_SCHEMA,
        "regular_bonus_bytes": INTEGER_SCHEMA,
        "regular_unlimited_override": BOOLEAN_SCHEMA,
        "premium_unlimited_override": BOOLEAN_SCHEMA,
        "premium_traffic_limited": BOOLEAN_SCHEMA,
        "premium_is_limited": BOOLEAN_SCHEMA,
        "premium_traffic_limit_strategy": STRING_SCHEMA,
        "premium_next_reset_at": NULLABLE_STRING_SCHEMA,
        "premium_next_reset_text": NULLABLE_STRING_SCHEMA,
        "premium_squad_labels": STRING_ARRAY_SCHEMA,
        "premium_node_labels": STRING_ARRAY_SCHEMA,
        "can_topup_traffic": BOOLEAN_SCHEMA,
        "can_topup_regular_traffic": BOOLEAN_SCHEMA,
        "can_topup_premium_traffic": BOOLEAN_SCHEMA,
        "can_topup_devices": BOOLEAN_SCHEMA,
        "device_topup_unavailable_reason": NULLABLE_STRING_SCHEMA,
        "device_topup_available_currencies": STRING_ARRAY_SCHEMA,
        "topup_always_available": BOOLEAN_SCHEMA,
        "premium_topup_always_available": BOOLEAN_SCHEMA,
        "period_start_at": NULLABLE_STRING_SCHEMA,
        "is_throttled": BOOLEAN_SCHEMA,
        "max_devices": NULLABLE_INTEGER_SCHEMA,
        "base_hwid_device_limit": NULLABLE_INTEGER_SCHEMA,
        "extra_hwid_devices": INTEGER_SCHEMA,
        "extra_hwid_devices_valid_until": NULLABLE_STRING_SCHEMA,
        "extra_hwid_devices_valid_until_text": NULLABLE_STRING_SCHEMA,
        "extra_hwid_devices_next_valid_from": NULLABLE_STRING_SCHEMA,
        "device_topup_renewal_available": BOOLEAN_SCHEMA,
        "auto_renew_enabled": BOOLEAN_SCHEMA,
        "auto_renew_available": BOOLEAN_SCHEMA,
        "auto_renew_can_enable": BOOLEAN_SCHEMA,
        "auto_renew_provider_label": NULLABLE_STRING_SCHEMA,
        "balance_renewal_eligible_tariff_key": NULLABLE_STRING_SCHEMA,
        "provider": NULLABLE_STRING_SCHEMA,
        "last_paid_tariff_key": NULLABLE_STRING_SCHEMA,
        "last_paid_duration_days": NULLABLE_INTEGER_SCHEMA,
        "trial_days_strategy": NULLABLE_STRING_SCHEMA,
    },
}
REFERRAL_BONUS_PERIOD_SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        "id": STRING_SCHEMA,
        "tariff_key": STRING_SCHEMA,
        "tariff_name": STRING_SCHEMA,
        "months": INTEGER_SCHEMA,
        "duration_days": INTEGER_SCHEMA,
        "title": STRING_SCHEMA,
        "inviter_balance_minor": INTEGER_SCHEMA,
        "referee_balance_minor": INTEGER_SCHEMA,
        "inviter_days": INTEGER_SCHEMA,
        "friend_days": INTEGER_SCHEMA,
        "traffic": OBJECT_MAP_SCHEMA,
    },
}
REFERRAL_BONUS_DETAIL_SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        **REFERRAL_BONUS_PERIOD_SCHEMA["properties"],
        "type": STRING_SCHEMA,
        "tariff_keys": {"type": "array", "items": STRING_SCHEMA},
        "tariff_names": {"type": "array", "items": STRING_SCHEMA},
        "inviter_min_days": INTEGER_SCHEMA,
        "inviter_max_days": INTEGER_SCHEMA,
        "friend_min_days": INTEGER_SCHEMA,
        "friend_max_days": INTEGER_SCHEMA,
        "details": {"type": "array", "items": REFERRAL_BONUS_PERIOD_SCHEMA},
    },
}
WEBAPP_REFERRAL_SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        "code": NULLABLE_STRING_SCHEMA,
        "bot_link": NULLABLE_STRING_SCHEMA,
        "webapp_link": NULLABLE_STRING_SCHEMA,
        "invited_count": INTEGER_SCHEMA,
        "purchased_count": INTEGER_SCHEMA,
        "received_bonus_days": NULLABLE_INTEGER_SCHEMA,
        "received_bonus_since": NULLABLE_STRING_SCHEMA,
        "reward_choice": NULLABLE_STRING_SCHEMA,
        "reward_currency": NULLABLE_STRING_SCHEMA,
        "referee_reward_currency": NULLABLE_STRING_SCHEMA,
        "welcome_premium_gb": NUMBER_SCHEMA,
        "received_reward_totals": {
            "type": ["object", "null"],
            "additionalProperties": False,
            "properties": {
                "days": INTEGER_SCHEMA,
                "regular_bytes": INTEGER_SCHEMA,
                "premium_bytes": INTEGER_SCHEMA,
                "balance": {"type": "object", "additionalProperties": INTEGER_SCHEMA},
            },
        },
        "welcome_bonus_days": INTEGER_SCHEMA,
        "welcome_bonus_without_telegram_enabled": BOOLEAN_SCHEMA,
        "welcome_bonus_requires_telegram": BOOLEAN_SCHEMA,
        "welcome_bonus_block_reason": NULLABLE_STRING_SCHEMA,
        "one_bonus_per_referee": BOOLEAN_SCHEMA,
        "bonus_details": {"type": "array", "items": REFERRAL_BONUS_DETAIL_SCHEMA},
    },
}
THEME_SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": True,
    "properties": {
        "key": STRING_SCHEMA,
        "label": STRING_SCHEMA,
        "enabled": BOOLEAN_SCHEMA,
        "default": BOOLEAN_SCHEMA,
    },
}
THEMES_CATALOG_SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": True,
    "properties": {
        "default_theme": STRING_SCHEMA,
        "themes": {"type": "array", "items": THEME_SCHEMA},
    },
}
MENU_BUTTON_SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "required": [
        "id",
        "kind",
        "target",
        "icon",
        "label",
        "show_in_telegram_webapp",
        "show_in_browser",
    ],
    "properties": {
        "id": STRING_SCHEMA,
        "kind": {"type": "string", "enum": ["external", "telegram", "webapp", "page"]},
        "target": STRING_SCHEMA,
        "icon": STRING_SCHEMA,
        "label": STRING_SCHEMA,
        "show_in_telegram_webapp": BOOLEAN_SCHEMA,
        "show_in_browser": BOOLEAN_SCHEMA,
    },
}
WEBAPP_SETTINGS_SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        "support_url": NULLABLE_STRING_SCHEMA,
        "server_status_url": NULLABLE_STRING_SCHEMA,
        "support_tickets_enabled": BOOLEAN_SCHEMA,
        "admin_on_start": BOOLEAN_SCHEMA,
        "support_ticket_max_body_length": INTEGER_SCHEMA,
        "support_ticket_max_subject_length": INTEGER_SCHEMA,
        "support_help_enabled": BOOLEAN_SCHEMA,
        "traffic_mode": BOOLEAN_SCHEMA,
        "my_devices_enabled": BOOLEAN_SCHEMA,
        "partner_program_enabled": BOOLEAN_SCHEMA,
        "user_balance_enabled": BOOLEAN_SCHEMA,
        "referral_program_enabled": BOOLEAN_SCHEMA,
        "gifts_enabled": BOOLEAN_SCHEMA,
        "subscription_reissue_enabled": BOOLEAN_SCHEMA,
        "user_hwid_device_limit": NULLABLE_INTEGER_SCHEMA,
        "trial_enabled": BOOLEAN_SCHEMA,
        "trial_available": BOOLEAN_SCHEMA,
        "trial_payment_enabled": BOOLEAN_SCHEMA,
        "trial_payment_plan": {"anyOf": [PLAN_SCHEMA, {"type": "null"}]},
        "trial_without_oauth_enabled": BOOLEAN_SCHEMA,
        "trial_requires_oauth": BOOLEAN_SCHEMA,
        "trial_without_telegram_enabled": BOOLEAN_SCHEMA,
        "trial_requires_telegram": BOOLEAN_SCHEMA,
        "trial_block_reason": NULLABLE_STRING_SCHEMA,
        "trial_duration_days": INTEGER_SCHEMA,
        "trial_traffic_limit_gb": NUMBER_SCHEMA,
        "trial_traffic_strategy": STRING_SCHEMA,
        "subscription_purchase_description": STRING_SCHEMA,
        # The part of the description every checkout template must show: a notice to this customer.
        "subscription_purchase_notice": STRING_SCHEMA,
        "payment_methods_display_mode": STRING_SCHEMA,
        "subscription_guides_enabled": BOOLEAN_SCHEMA,
        "email_auth_enabled": BOOLEAN_SCHEMA,
        "notification_preferences_enabled": BOOLEAN_SCHEMA,
        "email_address_change_enabled": BOOLEAN_SCHEMA,
        "auth_providers": STRING_ARRAY_SCHEMA,
        "recommended_auth_providers": STRING_ARRAY_SCHEMA,
        "public_url": STRING_SCHEMA,
        "menu_buttons": {"type": "array", "items": MENU_BUTTON_SCHEMA},
    },
}
ME_RESPONSE_SCHEMA: dict[str, Any] = ok_envelope_with(
    {
        "user": WEBAPP_USER_SCHEMA,
        "subscription": WEBAPP_SUBSCRIPTION_SCHEMA,
        "shared_access": {
            "anyOf": [
                {
                    "type": "object",
                    "required": ["owner_name", "owner_avatar_url", "paused"],
                    "properties": {
                        "owner_name": STRING_SCHEMA,
                        "owner_avatar_url": NULLABLE_STRING_SCHEMA,
                        "paused": BOOLEAN_SCHEMA,
                    },
                },
                {"type": "null"},
            ]
        },
        "referral": WEBAPP_REFERRAL_SCHEMA,
        "plans": PLAN_LIST_SCHEMA,
        "pending_payment": {
            "anyOf": [
                PENDING_PAYMENT_SCHEMA,
                {"type": "null"},
            ]
        },
        "suggested_promo_code": NULLABLE_STRING_SCHEMA,
        "payment_methods": {"type": "array", "items": PAYMENT_METHOD_SCHEMA},
        "themes_catalog": THEMES_CATALOG_SCHEMA,
        "support_unread_count": INTEGER_SCHEMA,
        "balance": BALANCE_SCHEMA,
        "settings": WEBAPP_SETTINGS_SCHEMA,
    },
)
