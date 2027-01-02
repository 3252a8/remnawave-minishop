"""Pin the exact ordered migration chain the migrator would apply.

The migration chain is append-only (CONTRIBUTING В§3.4): existing ids must never
be edited, reordered or renumbered. This snapshot turns that rule into a CI
failure instead of a review comment. Adding a new migration is the only change
that may touch this list вЂ” append its id at the end.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from typing import cast
from unittest import TestCase

from sqlalchemy.engine import Connection

from db.migrator import (
    CORE_MIGRATION_NAMESPACE,
    MIGRATIONS,
    Migration,
    run_migration_chains,
)

EXPECTED_CORE_MIGRATION_IDS = [
    "0001_add_channel_subscription_fields",
    "0002_add_referral_code",
    "0003_normalize_referral_codes",
    "0004_add_lifetime_used_traffic",
    "0005_add_email_auth_fields",
    "0006_add_security_throttles",
    "0007_add_telegram_photo_url",
    "0008_add_email_verification_code_status",
    "0009_add_composite_indexes",
    "0010_add_email_magic_token_hash",
    "0011_add_user_telegram_avatars",
    "0012_add_tariffs_schema",
    "0013_add_app_setting_overrides",
    "0014_add_premium_squad_traffic_fields",
    "0015_add_premium_topup_carryover_fields",
    "0016_add_message_logs_admin_fields",
    "0017_reconcile_legacy_admin_api_schema",
    "0018_add_premium_admin_overrides",
    "0019_clear_subscription_months_for_non_subscription_payments",
    "0020_add_regular_bonus_bytes",
    "0021_add_regular_unlimited_override",
    "0022_add_indexes_for_admin_reports",
    "0023_add_email_password_auth_fields",
    "0024_add_support_tickets",
    "0025_add_support_notification_timestamps",
    "0026_add_lifetime_traffic_synced_at",
    "0027_add_subscription_install_share_token",
    "0028_add_locale_overrides",
    "0029_add_hwid_device_purchase_validity",
    "0030_add_hwid_pricing_metadata",
    "0031_add_subscription_notifications",
    "0032_add_telegram_notification_status",
    "0033_add_trial_eligibility_reset_marker",
    "0034_add_legacy_import_compatibility",
    "0035_add_subscription_promo_expiry_flag",
    "0036_add_provider_payment_url",
    "0037_add_referral_welcome_bonus_marker",
    "0038_extend_promo_code_effects",
    "0039_add_promo_activation_effect_snapshots",
    "0040_add_code_checkout_snapshots",
    "0041_add_bonus_payment_mode_flag",
    "0042_release_archived_promo_codes",
    "0043_add_user_panel_squad_overrides",
    "0044_add_subscription_last_connected_at",
    "0045_scope_provider_payment_ids",
    "0046_add_recurring_payment_attribution",
    "0047_add_hwid_traffic_bonus_snapshots",
    "0048_add_promo_code_owner",
    "0049_add_support_message_rich_body",
    "0050_add_tribute_webhook_state",
    "0051_add_tariff_change_quote_snapshots",
    "0052_add_entitlement_context_snapshots",
    "0053_restore_active_subscription_start_dates",
    "0054_add_payment_checkout_lifecycle",
    "0055_add_auto_renew_retry_state",
    "0056_add_tariff_binding_audit",
    "0057_add_platega_subscriptions",
    "0058_add_partner_program",
    "0059_add_partner_client_welcome_eligibility",
    "0060_add_promo_traffic_grants",
    "0061_add_partner_checkout_balance",
    "0062_add_admin_broadcast_history",
    "0063_reconcile_tgshop_promo_codes",
    "0064_add_checkout_bundle_snapshot",
    "0065_add_flexible_traffic_limits",
    "0066_add_payment_fulfillment_audit",
    "0067_add_message_images",
    "0068_add_broadcast_blocked_filter",
    "0069_normalize_auto_renew_attempt_index",
    "0070_add_rollypay_subscriptions",
    "0071_add_hwid_device_limit_override",
    "0072_add_external_login_credentials",
    "0073_add_user_email_addresses",
    "0074_add_user_balance",
    "0075_add_period_days",
    "0076_track_tariff_managed_squads",
    "0077_subscription_gifts",
    "0078_gift_entitlements",
    "0084_add_gift_refund_ledger_kind",
    "0085_add_user_notification_preferences",
    "0086_add_managed_panel_tariff_tag",
    "0087_add_wata_subscriptions",
    "0088_bind_install_share_to_panel_link",
    "0089_persist_plugin_owned_codes",
    "0090_extension_operations_and_orders",
    "0091_account_identity",
    "0092_user_id_sequence",
    "0093_panel_origin",
    "0094_referral_accruals",
    "0095_access_rotations",
    "0096_user_device_names",
    "0096_advertiser_campaign_fields",
    "0097_advertising_evidence",
    "0098_topup_period_lifetime",
    "0099_regular_topup_accounting",
    "0100_subscription_notification_periods",
    "0101_qr_login_requests",
    "0102_balance_auto_renew",
    "0103_promo_activation_merge_history",
    "0104_gift_referral_qualification",
    "0105_provider_mandates",
    "0106_support_connector",
    "0107_cleaned_trial_history",
    "0108_telegram_observations",
    "0109_subscription_days_payments",
    "0110_telegram_birthdays",
    "0111_payment_provider_method",
    "0112_payment_provider_fee_amount",
    "0113_promo_subscription_restrictions",
    "0114_support_message_images",
    "0115_broadcast_audiences",
    "0116_grant_balance_renewal",
    "0117_subscription_suspension",
    "0118_admin_device_notes",
    "0119_tariff_external_squad",
    "0120_device_cleanup",
    "0121_subscription_grace",
    "0122_promo_assign",
    "0123_home_banners",
    "0126_reward_grants",
    "0127_referral_preference",
    "0128_login_rewards",
    "0129_client_audiences",
    "0130_surveys",
    "0132_initial_channel_membership",
    "0133_admin_payment_failure_log",
    "0134_audience_snapshots",
    "0135_renewal_forecast",
    "0138_partner_promo",
    "0139_home_banner_appearance",
    "0140_saved_audiences",
    "0141_survey_questions",
    "0142_subscription_grace_toggle",
    "0143_pending_reward_balance",
    "0144_audience_history",
    "0145_promo_balance",
    "0146_promo_issuance",
    "0147_support_categories",
    "0148_survey_audiences",
    "0149_home_banner_audiences",
    "0150_survey_promo_deliveries",
    "0151_survey_banners",
    "0152_payment_lknpd_receipt",
    "0153_subscription_provider_period_end",
    "0154_home_banner_action",
    "0155_promo_per_user_limit",
    "0156_audience_tariffs",
    "0157_checkout_layouts",
    "0159_admin_api_tokens",
    "0158_payment_delivery",
    "0160_audience_sources",
    "0161_audience_ended_purchases",
    "0162_broadcast_channels",
    "0163_support_help",
    "0164_subscription_promo_code",
    "0165_promo_new_customers_only",
    "0166_payment_transaction_id",
    "0167_lookup_indexes",
    "0168_checkout_layout_origin",
    "0169_checkout_layout_source_names",
    "0170_renewal_forecast_months",
    "0171_family_access",
    "0172_gift_sender",
    "0173_family_traffic",
]


class _RecordingConnection:
    """Just enough of a Connection for run_migration_chains to run dry."""

    def __init__(self, already_applied: set[str]) -> None:
        self._already_applied = already_applied
        self.recorded_inserts: list[str] = []

    def execute(self, clause: object, params: dict[str, str] | None = None) -> list[tuple[str]]:
        sql = str(clause)
        if "SELECT id FROM schema_migrations" in sql:
            return [(revision,) for revision in sorted(self._already_applied)]
        if "INSERT INTO schema_migrations" in sql and params is not None:
            self.recorded_inserts.append(params["revision"])
        return []

    @contextmanager
    def begin_nested(self) -> Iterator[None]:
        yield


class CoreMigrationChainSnapshotTests(TestCase):
    def test_core_chain_matches_ordered_snapshot(self) -> None:
        actual = [migration.id for migration in MIGRATIONS]
        self.assertEqual(
            EXPECTED_CORE_MIGRATION_IDS,
            actual,
            "The core migration chain diverged from the pinned snapshot. "
            "Migrations are append-only: never edit, reorder or renumber "
            "existing ids вЂ” only append a new id at the end of both the "
            "MIGRATIONS list and this snapshot.",
        )

    def test_core_chain_ids_are_unique(self) -> None:
        ids = [migration.id for migration in MIGRATIONS]
        self.assertEqual(len(ids), len(set(ids)), "Duplicate migration ids in the core chain")

    def test_every_core_migration_has_a_description(self) -> None:
        for migration in MIGRATIONS:
            with self.subTest(migration=migration.id):
                self.assertTrue(migration.description.strip())


class MigrationRunnerOrderTests(TestCase):
    """Characterize the runner semantics the 9.2 split must preserve."""

    @staticmethod
    def _chain(namespace: str, ids: list[str]) -> list[Migration]:
        def _noop(_: Connection) -> None:
            return None

        return [Migration(id=item, description=f"test {item}", upgrade=_noop) for item in ids]

    def test_runner_applies_chains_in_declared_order_core_first(self) -> None:
        connection = _RecordingConnection(already_applied=set())
        chains = {
            CORE_MIGRATION_NAMESPACE: self._chain(CORE_MIGRATION_NAMESPACE, ["0001_a", "0002_b"]),
            "demo": self._chain("demo", ["demo.0001_c", "demo.0002_d"]),
        }

        run_migration_chains(cast(Connection, connection), chains)

        self.assertEqual(
            ["0001_a", "0002_b", "demo.0001_c", "demo.0002_d"],
            connection.recorded_inserts,
        )

    def test_runner_skips_already_applied_revisions(self) -> None:
        connection = _RecordingConnection(already_applied={"0001_a", "demo.0001_c"})
        chains = {
            CORE_MIGRATION_NAMESPACE: self._chain(CORE_MIGRATION_NAMESPACE, ["0001_a", "0002_b"]),
            "demo": self._chain("demo", ["demo.0001_c", "demo.0002_d"]),
        }

        run_migration_chains(cast(Connection, connection), chains)

        self.assertEqual(["0002_b", "demo.0002_d"], connection.recorded_inserts)

    def test_runner_rejects_unnamespaced_plugin_ids(self) -> None:
        connection = _RecordingConnection(already_applied=set())
        chains = {"demo": self._chain("demo", ["0001_not_prefixed"])}

        with self.assertRaises(ValueError):
            run_migration_chains(cast(Connection, connection), chains)
