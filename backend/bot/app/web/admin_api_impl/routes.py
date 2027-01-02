from aiohttp import web

from .ads import (
    admin_ad_assign_route,
    admin_ad_create_route,
    admin_ad_delete_route,
    admin_ad_purchases_route,
    admin_ad_reset_stats_route,
    admin_ad_toggle_route,
    admin_ads_list_route,
)
from .api_tokens import (
    admin_api_token_create_route,
    admin_api_token_revoke_route,
    admin_api_tokens_list_route,
)
from .backups import (
    admin_backup_detail_route,
    admin_backup_download_route,
    admin_backups_create_route,
    admin_backups_list_route,
    admin_backups_restore_route,
    admin_backups_upload_route,
    backup_restore_status_route,
)
from .birthday_activation import (
    admin_birthday_activation_get_route,
    admin_birthday_activation_put_route,
)
from .broadcast import (
    admin_broadcast_audience_counts_route,
    admin_broadcast_delete_route,
    admin_broadcast_failures_route,
    admin_broadcast_reschedule_route,
    admin_broadcast_route,
    admin_broadcasts_list_route,
)
from .broadcast_shortcodes import (
    admin_broadcast_preview_route,
    admin_broadcast_shortcodes_route,
)
from .client_audiences import admin_client_audience_route
from .core_updates import (
    admin_core_apply_route,
    admin_core_changes_route,
    admin_core_check_route,
    admin_core_preference_route,
    admin_core_updates_route,
)
from .document_help import (
    admin_help_article_switch_route,
    admin_help_layout_route,
    admin_help_starters_route,
)
from .documents import (
    admin_document_create_route,
    admin_document_delete_route,
    admin_document_get_route,
    admin_document_update_route,
    admin_documents_list_route,
)
from .family import admin_families_route, admin_family_close_route, admin_user_family_route
from .gift_creation import (
    admin_gift_create_route,
    admin_gift_detail_route,
    admin_gift_options_route,
)
from .gifts import admin_gift_revoke_route, admin_gifts_route
from .health import (
    admin_health_route,
)
from .information_pages import (
    admin_information_page_get_route,
    admin_information_page_save_route,
)
from .logs import (
    admin_logs_route,
)
from .marketing_audiences import (
    admin_audience_members_route,
    admin_audience_save_route,
    admin_audiences_route,
)
from .mcp import admin_mcp_route
from .message_targets import admin_message_targets_route
from .panel import (
    admin_panel_external_squads_route,
    admin_panel_internal_squads_route,
)
from .partners import (
    admin_partner_application_approve_route,
    admin_partner_application_detail_route,
    admin_partner_application_reject_route,
    admin_partner_application_reopen_route,
    admin_partner_applications_route,
    admin_partner_attention_route,
    admin_partner_balance_adjustment_route,
    admin_partner_bulk_referral_import_preview_route,
    admin_partner_bulk_referral_import_route,
    admin_partner_close_route,
    admin_partner_create_route,
    admin_partner_detail_route,
    admin_partner_link_rotate_route,
    admin_partner_overview_route,
    admin_partner_pause_route,
    admin_partner_rate_route,
    admin_partner_referral_import_preview_route,
    admin_partner_referral_import_route,
    admin_partner_resume_route,
    admin_partner_withdrawal_detail_route,
    admin_partner_withdrawal_fail_route,
    admin_partner_withdrawal_paid_route,
    admin_partner_withdrawal_processing_route,
    admin_partner_withdrawal_reject_route,
    admin_partner_withdrawal_reveal_route,
    admin_partner_withdrawals_route,
    admin_partners_list_route,
)
from .payments import (
    admin_payment_detail_route,
    admin_payment_finalize_route,
    admin_payment_reverse_route,
    admin_payments_export_route,
    admin_payments_list_route,
)
from .promos import (
    admin_promo_activations_route,
    admin_promo_create_route,
    admin_promo_delete_route,
    admin_promo_detail_route,
    admin_promo_options_route,
    admin_promo_update_route,
    admin_promos_list_route,
)
from .roles import (
    admin_role_candidates_route,
    admin_role_grant_route,
    admin_role_revoke_route,
    admin_roles_list_route,
)
from .settings import (
    admin_settings_get_route,
    admin_settings_patch_route,
)
from .stats import (
    admin_me_route,
    admin_panel_stats_route,
    admin_stats_route,
)
from .support import (
    admin_message_image_route,
    admin_support_stats_route,
    admin_support_ticket_create_route,
    admin_support_ticket_detail_route,
    admin_support_ticket_patch_route,
    admin_support_ticket_read_route,
    admin_support_ticket_reply_route,
    admin_support_ticket_typing_route,
    admin_support_tickets_route,
)
from .sync import (
    admin_sync_route,
)
from .tariffs import (
    admin_tariff_reconciliation_apply_route,
    admin_tariff_reconciliation_get_route,
    admin_tariffs_get_route,
    admin_tariffs_save_route,
)
from .tariffs_tribute import (
    admin_tariffs_tribute_catalog_route,
)
from .telegram_emoji import (
    admin_telegram_emoji_add_route,
    admin_telegram_emoji_catalog_route,
    admin_telegram_emoji_library_route,
    admin_telegram_emoji_media_route,
    admin_telegram_emoji_previews_route,
    admin_telegram_emoji_refresh_route,
    admin_telegram_emoji_remove_route,
)
from .telegram_menu import (
    admin_telegram_menu_preview_route,
    admin_telegram_menu_route,
    admin_telegram_menu_save_route,
    admin_telegram_menu_test_route,
)
from .themes import (
    admin_appearance_favicon_upload_route,
    admin_appearance_logo_upload_route,
    admin_themes_get_route,
    admin_themes_save_route,
)
from .translations import (
    admin_translations_get_route,
    admin_translations_patch_route,
)
from .user_broadcast_audiences import (
    admin_user_broadcast_audiences_get_route,
    admin_user_broadcast_audiences_patch_route,
)
from .user_note import admin_user_note_get_route, admin_user_note_put_route
from .user_relationships import admin_user_relationships_route
from .users import (
    admin_user_avatar_route,
    admin_user_balance_adjustment_route,
    admin_user_balance_conversion_route,
    admin_user_ban_route,
    admin_user_delete_route,
    admin_user_detail_route,
    admin_user_extend_route,
    admin_user_hwid_device_limit_route,
    admin_user_hwid_devices_reset_route,
    admin_user_message_preview_route,
    admin_user_message_route,
    admin_user_notification_preferences_route,
    admin_user_premium_override_route,
    admin_user_referral_preference_route,
    admin_user_referrals_route,
    admin_user_regular_traffic_override_route,
    admin_user_reset_trial_route,
    admin_user_squad_overrides_refresh_route,
    admin_user_squad_overrides_route,
    admin_user_subscription_reissue_route,
    admin_user_tariff_route,
    admin_user_telegram_profile_link_route,
    admin_user_traffic_grant_route,
    admin_user_traffic_strategy_route,
    admin_users_list_route,
)
from .users_devices import (
    admin_user_device_disconnect_route,
    admin_user_device_edit_route,
    admin_user_devices_route,
)
from .users_merge import admin_user_merge_route
from .users_merge_context import admin_user_merge_context_route
from .users_offline_payment import admin_user_offline_payment_route
from .users_suspension import admin_user_subscription_suspension_route
from .users_traffic_reset import admin_user_traffic_reset_route


def setup_admin_routes(app: web.Application) -> None:
    from bot.app.web.checkout_layouts import setup_checkout_layout_routes
    from bot.app.web.home_banners import setup_banner_routes
    from bot.app.web.theme_fonts import setup_theme_font_routes

    from .payment_icons import setup_payment_icon_routes
    from .plugin_packages import setup_plugin_packages
    from .theme_builder import setup_theme_builder, setup_theme_migration
    from .theme_library import setup_theme_jobs, setup_theme_library

    setup_banner_routes(app.router)
    setup_checkout_layout_routes(app.router)
    setup_theme_font_routes(app.router)
    setup_theme_jobs(app)
    setup_theme_library(app.router)
    setup_theme_migration(app.router)
    setup_theme_builder(app.router)
    setup_plugin_packages(app.router)
    setup_payment_icon_routes(app.router)
    router = app.router
    router.add_get("/api/admin/core-updates", admin_core_updates_route)
    router.add_post("/api/admin/core-updates/check", admin_core_check_route)
    router.add_post("/api/admin/core-updates/changes", admin_core_changes_route)
    router.add_put("/api/admin/core-updates/notifications", admin_core_preference_route)
    router.add_post("/api/admin/core-updates/apply", admin_core_apply_route)
    router.add_get("/api/admin/telegram-menu", admin_telegram_menu_route)
    router.add_put("/api/admin/telegram-menu", admin_telegram_menu_save_route)
    router.add_post("/api/admin/telegram-menu/preview", admin_telegram_menu_preview_route)
    router.add_post("/api/admin/telegram-menu/test", admin_telegram_menu_test_route)
    router.add_get("/api/admin/telegram-emoji/library", admin_telegram_emoji_library_route)
    router.add_post("/api/admin/telegram-emoji/library", admin_telegram_emoji_add_route)
    router.add_delete("/api/admin/telegram-emoji/library", admin_telegram_emoji_remove_route)
    router.add_post("/api/admin/telegram-emoji/library/refresh", admin_telegram_emoji_refresh_route)
    router.add_get("/api/admin/telegram-emoji/catalog", admin_telegram_emoji_catalog_route)
    router.add_get("/api/admin/telegram-emoji/previews", admin_telegram_emoji_previews_route)
    router.add_get("/api/admin/telegram-emoji/media/{emoji_id}", admin_telegram_emoji_media_route)
    router.add_get("/api/admin/me", admin_me_route)
    router.add_get("/api/admin/api-tokens", admin_api_tokens_list_route)
    router.add_post("/api/admin/api-tokens", admin_api_token_create_route)
    router.add_post("/api/admin/api-tokens/{token_id:\\d+}/revoke", admin_api_token_revoke_route)
    router.add_post("/api/admin/mcp", admin_mcp_route)
    router.add_get("/api/admin/roles", admin_roles_list_route)
    router.add_get("/api/admin/roles/candidates", admin_role_candidates_route)
    router.add_post("/api/admin/roles", admin_role_grant_route)
    router.add_delete("/api/admin/roles/{user_id:\\d+}/{role}", admin_role_revoke_route)
    router.add_get("/api/admin/stats", admin_stats_route)
    router.add_get("/api/admin/stats/panel", admin_panel_stats_route)
    router.add_get("/api/admin/health", admin_health_route)

    router.add_get("/api/admin/partners/attention", admin_partner_attention_route)
    router.add_get("/api/admin/partners/overview", admin_partner_overview_route)
    router.add_get("/api/admin/partners", admin_partners_list_route)
    router.add_post("/api/admin/partners", admin_partner_create_route)
    router.add_get(
        "/api/admin/partners/referral-import",
        admin_partner_bulk_referral_import_preview_route,
    )
    router.add_post(
        "/api/admin/partners/referral-import",
        admin_partner_bulk_referral_import_route,
    )
    router.add_get("/api/admin/partners/{id:\\d+}", admin_partner_detail_route)
    router.add_get(
        "/api/admin/partners/{id:\\d+}/referral-import",
        admin_partner_referral_import_preview_route,
    )
    router.add_post(
        "/api/admin/partners/{id:\\d+}/referral-import",
        admin_partner_referral_import_route,
    )
    router.add_post(
        "/api/admin/partners/{id:\\d+}/commission-rate",
        admin_partner_rate_route,
    )
    router.add_post(
        "/api/admin/partners/{id:\\d+}/balance-adjustments",
        admin_partner_balance_adjustment_route,
    )
    router.add_post("/api/admin/partners/{id:\\d+}/pause", admin_partner_pause_route)
    router.add_post("/api/admin/partners/{id:\\d+}/resume", admin_partner_resume_route)
    router.add_post("/api/admin/partners/{id:\\d+}/close", admin_partner_close_route)
    router.add_post(
        "/api/admin/partners/{id:\\d+}/link/rotate",
        admin_partner_link_rotate_route,
    )
    router.add_get("/api/admin/partner-applications", admin_partner_applications_route)
    router.add_get(
        "/api/admin/partner-applications/{id:\\d+}",
        admin_partner_application_detail_route,
    )
    router.add_post(
        "/api/admin/partner-applications/{id:\\d+}/approve",
        admin_partner_application_approve_route,
    )
    router.add_post(
        "/api/admin/partner-applications/{id:\\d+}/reject",
        admin_partner_application_reject_route,
    )
    router.add_post(
        "/api/admin/partner-applications/{id:\\d+}/reopen",
        admin_partner_application_reopen_route,
    )
    router.add_get("/api/admin/partner-withdrawals", admin_partner_withdrawals_route)
    router.add_get(
        "/api/admin/partner-withdrawals/{id:\\d+}",
        admin_partner_withdrawal_detail_route,
    )
    router.add_post(
        "/api/admin/partner-withdrawals/{id:\\d+}/reveal",
        admin_partner_withdrawal_reveal_route,
    )
    router.add_post(
        "/api/admin/partner-withdrawals/{id:\\d+}/processing",
        admin_partner_withdrawal_processing_route,
    )
    router.add_post(
        "/api/admin/partner-withdrawals/{id:\\d+}/paid",
        admin_partner_withdrawal_paid_route,
    )
    router.add_post(
        "/api/admin/partner-withdrawals/{id:\\d+}/reject",
        admin_partner_withdrawal_reject_route,
    )
    router.add_post(
        "/api/admin/partner-withdrawals/{id:\\d+}/fail",
        admin_partner_withdrawal_fail_route,
    )

    router.add_get("/api/admin/users", admin_users_list_route)
    router.add_get("/api/admin/users/relationships", admin_user_relationships_route)
    router.add_get("/api/admin/users/{user_id:-?\\d+|ms_[a-fA-F0-9]+}", admin_user_detail_route)
    router.add_get("/api/admin/users/{user_id:-?\\d+}/referrals", admin_user_referrals_route)
    router.add_patch(
        "/api/admin/users/{user_id:-?\\d+}/referral-preference",
        admin_user_referral_preference_route,
    )
    router.add_get("/api/admin/users/{user_id:-?\\d+}/avatar", admin_user_avatar_route)
    router.add_post("/api/admin/users/{user_id:-?\\d+}/ban", admin_user_ban_route)
    router.add_post(
        "/api/admin/users/{user_id:-?\\d+}/subscription-suspension",
        admin_user_subscription_suspension_route,
    )
    router.add_post("/api/admin/users/{user_id:-?\\d+}/merge", admin_user_merge_route)
    router.add_get(
        "/api/admin/users/{user_id:-?\\d+}/merge-context", admin_user_merge_context_route
    )
    router.add_post(
        "/api/admin/users/{user_id:-?\\d+}/balance-adjustment",
        admin_user_balance_adjustment_route,
    )
    router.add_post(
        "/api/admin/users/{user_id:-?\\d+}/balance-conversion",
        admin_user_balance_conversion_route,
    )
    router.add_post("/api/admin/users/{user_id:-?\\d+}/message", admin_user_message_route)
    router.add_get(
        "/api/admin/users/{user_id:-?\\d+}/broadcast-audiences",
        admin_user_broadcast_audiences_get_route,
    )
    router.add_patch(
        "/api/admin/users/{user_id:-?\\d+}/broadcast-audiences",
        admin_user_broadcast_audiences_patch_route,
    )
    router.add_patch(
        "/api/admin/users/{user_id:-?\\d+}/notification-preferences",
        admin_user_notification_preferences_route,
    )
    router.add_post(
        "/api/admin/users/{user_id:-?\\d+}/message/preview", admin_user_message_preview_route
    )
    router.add_post(
        "/api/admin/users/{user_id:-?\\d+}/telegram-profile-link",
        admin_user_telegram_profile_link_route,
    )
    router.add_get("/api/admin/family", admin_families_route)
    router.add_get("/api/admin/users/{user_id:-?\\d+}/family", admin_user_family_route)
    router.add_post(
        "/api/admin/users/{user_id:-?\\d+}/family/{member_id:\\d+}/close",
        admin_family_close_route,
    )
    router.add_get("/api/admin/gifts", admin_gifts_route)
    router.add_get("/api/admin/gifts/options", admin_gift_options_route)
    router.add_post("/api/admin/gifts", admin_gift_create_route)
    router.add_get("/api/admin/gifts/{gift_id}", admin_gift_detail_route)
    router.add_post("/api/admin/users/{user_id:-?\\d+}/reset-trial", admin_user_reset_trial_route)
    router.add_get("/api/admin/users/{user_id:-?\\d+}/hwid-devices", admin_user_devices_route)
    router.add_get("/api/admin/users/{user_id:-?\\d+}/note", admin_user_note_get_route)
    router.add_put("/api/admin/users/{user_id:-?\\d+}/note", admin_user_note_put_route)
    router.add_put(
        "/api/admin/users/{user_id:-?\\d+}/hwid-devices/edit", admin_user_device_edit_route
    )
    router.add_post(
        "/api/admin/users/{user_id:-?\\d+}/hwid-devices/disconnect",
        admin_user_device_disconnect_route,
    )
    router.add_post(
        "/api/admin/users/{user_id:-?\\d+}/hwid-devices/reset",
        admin_user_hwid_devices_reset_route,
    )
    router.add_post(
        "/api/admin/users/{user_id:-?\\d+}/subscription-reissue",
        admin_user_subscription_reissue_route,
    )
    router.add_patch(
        "/api/admin/users/{user_id:-?\\d+}/squad-overrides",
        admin_user_squad_overrides_route,
    )
    router.add_post(
        "/api/admin/users/{user_id:-?\\d+}/squad-overrides/refresh",
        admin_user_squad_overrides_refresh_route,
    )
    router.add_post("/api/admin/users/{user_id:-?\\d+}/extend", admin_user_extend_route)
    router.add_post(
        "/api/admin/users/{user_id:-?\\d+}/offline-payment",
        admin_user_offline_payment_route,
    )
    router.add_post("/api/admin/users/{user_id:-?\\d+}/tariff", admin_user_tariff_route)
    router.add_post(
        "/api/admin/users/{user_id:-?\\d+}/premium-override",
        admin_user_premium_override_route,
    )
    router.add_post(
        "/api/admin/users/{user_id:-?\\d+}/regular-traffic-override",
        admin_user_regular_traffic_override_route,
    )
    router.add_post(
        "/api/admin/users/{user_id:-?\\d+}/traffic-strategy",
        admin_user_traffic_strategy_route,
    )
    router.add_post(
        "/api/admin/users/{user_id:-?\\d+}/hwid-device-limit",
        admin_user_hwid_device_limit_route,
    )
    router.add_post(
        "/api/admin/users/{user_id:-?\\d+}/traffic-grant",
        admin_user_traffic_grant_route,
    )
    router.add_delete("/api/admin/users/{user_id:-?\\d+}", admin_user_delete_route)
    router.add_post(
        "/api/admin/users/{user_id:-?\\d+}/traffic-reset", admin_user_traffic_reset_route
    )

    router.add_get("/api/admin/payments", admin_payments_list_route)
    router.add_get("/api/admin/payments/{payment_id:\\d+}", admin_payment_detail_route)
    router.add_post("/api/admin/payments/{payment_id:\\d+}/finalize", admin_payment_finalize_route)
    router.add_post("/api/admin/payments/{payment_id:\\d+}/reverse", admin_payment_reverse_route)
    router.add_get("/api/admin/payments/export.csv", admin_payments_export_route)

    router.add_post("/api/admin/gifts/{gift_id:\\d+}/revoke", admin_gift_revoke_route)

    router.add_get("/api/admin/promos", admin_promos_list_route)
    router.add_get("/api/admin/promos/birthday", admin_birthday_activation_get_route)
    router.add_put("/api/admin/promos/birthday", admin_birthday_activation_put_route)
    router.add_post("/api/admin/promos", admin_promo_create_route)
    router.add_get("/api/admin/promos/options", admin_promo_options_route)
    router.add_get("/api/admin/promos/{promo_id:\\d+}", admin_promo_detail_route)
    router.add_get("/api/admin/promos/{promo_id:\\d+}/activations", admin_promo_activations_route)
    router.add_patch("/api/admin/promos/{promo_id:\\d+}", admin_promo_update_route)
    router.add_delete("/api/admin/promos/{promo_id:\\d+}", admin_promo_delete_route)

    router.add_get("/api/admin/logs", admin_logs_route)

    router.add_get("/api/admin/support/tickets", admin_support_tickets_route)
    router.add_post("/api/admin/support/tickets", admin_support_ticket_create_route)
    router.add_get("/api/admin/support/tickets/{id:\\d+}", admin_support_ticket_detail_route)
    router.add_post(
        "/api/admin/support/tickets/{id:\\d+}/messages",
        admin_support_ticket_reply_route,
    )
    router.add_patch("/api/admin/support/tickets/{id:\\d+}", admin_support_ticket_patch_route)
    router.add_post("/api/admin/support/tickets/{id:\\d+}/read", admin_support_ticket_read_route)
    router.add_post(
        "/api/admin/support/tickets/{id:\\d+}/typing",
        admin_support_ticket_typing_route,
    )
    router.add_get("/api/admin/support/stats", admin_support_stats_route)
    router.add_get(
        r"/api/admin/message-images/{image_id:[0-9a-f]{32}}",
        admin_message_image_route,
    )

    router.add_get("/api/admin/broadcast/audience-counts", admin_broadcast_audience_counts_route)
    router.add_get("/api/admin/audiences", admin_audiences_route)
    router.add_post("/api/admin/audiences", admin_audience_save_route)
    router.add_post("/api/admin/audiences/members", admin_audience_members_route)
    router.add_post("/api/admin/broadcast/client-audiences", admin_client_audience_route)
    from .surveys import (
        admin_survey_audience_route,
        admin_survey_close_route,
        admin_survey_edit_route,
        admin_survey_options_route,
        admin_survey_publish_route,
        admin_surveys_route,
    )

    router.add_get("/api/admin/surveys/options", admin_survey_options_route)
    router.add_get("/api/admin/surveys", admin_surveys_route)
    router.add_post("/api/admin/surveys", admin_survey_publish_route)
    router.add_post("/api/admin/surveys/edit", admin_survey_edit_route)
    router.add_post("/api/admin/surveys/audience", admin_survey_audience_route)
    router.add_post("/api/admin/surveys/close", admin_survey_close_route)
    router.add_get("/api/admin/broadcast/shortcodes", admin_broadcast_shortcodes_route)
    router.add_get("/api/admin/message/targets", admin_message_targets_route)
    router.add_post("/api/admin/broadcast/preview", admin_broadcast_preview_route)
    router.add_post("/api/admin/broadcast", admin_broadcast_route)
    router.add_get("/api/admin/broadcasts", admin_broadcasts_list_route)
    router.add_get("/api/admin/broadcasts/{id:\\d+}/failures", admin_broadcast_failures_route)
    router.add_patch("/api/admin/broadcasts/{id:\\d+}", admin_broadcast_reschedule_route)
    router.add_delete("/api/admin/broadcasts/{id:\\d+}", admin_broadcast_delete_route)
    router.add_post("/api/admin/sync", admin_sync_route)

    router.add_get("/api/admin/ads", admin_ads_list_route)
    from .advertising import setup_advertising_routes

    setup_advertising_routes(router)
    router.add_post("/api/admin/ads", admin_ad_create_route)
    router.add_post("/api/admin/ads/{campaign_id:\\d+}/toggle", admin_ad_toggle_route)
    router.add_post("/api/admin/ads/{campaign_id:\\d+}/assign", admin_ad_assign_route)
    router.add_post("/api/admin/ads/{campaign_id:\\d+}/reset-stats", admin_ad_reset_stats_route)
    router.add_get("/api/admin/ads/{campaign_id:\\d+}/purchases", admin_ad_purchases_route)
    router.add_delete("/api/admin/ads/{campaign_id:\\d+}", admin_ad_delete_route)

    router.add_get("/api/admin/settings", admin_settings_get_route)
    router.add_patch("/api/admin/settings", admin_settings_patch_route)
    router.add_get("/api/admin/information-pages", admin_information_page_get_route)
    router.add_put("/api/admin/information-pages", admin_information_page_save_route)
    router.add_get("/api/admin/documents", admin_documents_list_route)
    router.add_post("/api/admin/documents", admin_document_create_route)
    router.add_get(
        r"/api/admin/documents/{slug:.+}",
        admin_document_get_route,
    )
    router.add_put(
        r"/api/admin/documents/{slug:.+}",
        admin_document_update_route,
    )
    router.add_delete(
        r"/api/admin/documents/{slug:.+}",
        admin_document_delete_route,
    )
    # Not under /documents: every path there is a possible document address.
    router.add_put("/api/admin/help", admin_help_layout_route)
    router.add_put("/api/admin/help/articles", admin_help_article_switch_route)
    router.add_post("/api/admin/help/starters", admin_help_starters_route)
    router.add_get("/api/admin/translations", admin_translations_get_route)
    router.add_patch("/api/admin/translations", admin_translations_patch_route)

    router.add_get("/api/admin/tariffs", admin_tariffs_get_route)
    router.add_put("/api/admin/tariffs", admin_tariffs_save_route)
    router.add_get(
        "/api/admin/tariffs/reconciliation",
        admin_tariff_reconciliation_get_route,
    )
    router.add_post(
        "/api/admin/tariffs/reconciliation",
        admin_tariff_reconciliation_apply_route,
    )
    router.add_get("/api/admin/tariffs/tribute/catalog", admin_tariffs_tribute_catalog_route)
    router.add_get("/api/admin/themes", admin_themes_get_route)
    router.add_put("/api/admin/themes", admin_themes_save_route)
    router.add_post("/api/admin/appearance/logo", admin_appearance_logo_upload_route)
    router.add_post("/api/admin/appearance/favicon", admin_appearance_favicon_upload_route)
    router.add_get("/api/admin/backups", admin_backups_list_route)
    router.add_get("/api/admin/backup-archives/{archive_name}", admin_backup_detail_route)
    router.add_get(
        "/api/admin/backup-archives/{archive_name}/download", admin_backup_download_route
    )
    router.add_post("/api/admin/backups/create", admin_backups_create_route)
    router.add_post("/api/admin/backups/upload", admin_backups_upload_route)
    router.add_post("/api/admin/backups/restore", admin_backups_restore_route)
    router.add_get("/api/backup-restore-status/{job_id}", backup_restore_status_route)
    router.add_get("/api/admin/panel/external-squads", admin_panel_external_squads_route)
    router.add_get("/api/admin/panel/internal-squads", admin_panel_internal_squads_route)
