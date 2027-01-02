"""Append-only core migration chain, assembled from the chain modules."""

from .chain_0001_0021 import CHAIN_0001_0021
from .chain_0022_0041 import CHAIN_0022_0041
from .chain_0046_0060 import CHAIN_0046_0060
from .chain_0056_0070 import CHAIN_0056_0070
from .chain_0069_0083 import CHAIN_0069_0083
from .chain_0075_period_days import CHAIN_0075_PERIOD_DAYS
from .chain_0076_tariff_squad_sync import CHAIN_0076_TARIFF_SQUAD_SYNC
from .chain_0077_subscription_gifts import CHAIN_0077_SUBSCRIPTION_GIFTS
from .chain_0078_gift_entitlements import CHAIN_0078_GIFT_ENTITLEMENTS
from .chain_0084_gift_refunds import CHAIN_0084_GIFT_REFUNDS
from .chain_0085_user_notification_preferences import CHAIN_0085_USER_NOTIFICATION_PREFERENCES
from .chain_0086_panel_tariff_tag import CHAIN_0086_PANEL_TARIFF_TAG
from .chain_0087_wata_subscriptions import CHAIN_0087_WATA_SUBSCRIPTIONS
from .chain_0088_install_share_binding import CHAIN_0088_INSTALL_SHARE_BINDING
from .chain_0089_plugin_owned_codes import CHAIN_0089_PLUGIN_OWNED_CODES
from .chain_0090_extensions import CHAIN_0090_EXTENSIONS
from .chain_0091_account_identity import CHAIN_0091_ACCOUNT_IDENTITY
from .chain_0092_user_id_sequence import CHAIN_0092_USER_ID_SEQUENCE
from .chain_0093_panel_origin import CHAIN_0093_PANEL_ORIGIN
from .chain_0094_referral_accruals import CHAIN_0094_REFERRAL_ACCRUALS
from .chain_0095_access_rotations import CHAIN_0095_ACCESS_ROTATIONS
from .chain_0096_advertiser_campaign_fields import CHAIN_0096_ADVERTISER_CAMPAIGN_FIELDS
from .chain_0096_user_device_names import CHAIN_0096_USER_DEVICE_NAMES
from .chain_0097_advertising_evidence import CHAIN_0097_ADVERTISING_EVIDENCE
from .chain_0098_topup_period_lifetime import CHAIN_0098_TOPUP_PERIOD_LIFETIME
from .chain_0099_regular_topup_accounting import CHAIN_0099_REGULAR_TOPUP_ACCOUNTING
from .chain_0100_subscription_notification_periods import (
    CHAIN_0100_SUBSCRIPTION_NOTIFICATION_PERIODS,
)
from .chain_0101_qr_login_requests import CHAIN_0101_QR_LOGIN_REQUESTS
from .chain_0102_balance_auto_renew import CHAIN_0102_BALANCE_AUTO_RENEW
from .chain_0103_promo_activation_merge_history import CHAIN_0103_PROMO_ACTIVATION_MERGE_HISTORY
from .chain_0104_gift_referral_qualification import CHAIN_0104_GIFT_REFERRAL_QUALIFICATION
from .chain_0105_provider_mandates import CHAIN_0105_PROVIDER_MANDATES
from .chain_0106_support_connector import CHAIN_0106_SUPPORT_CONNECTOR
from .chain_0107_cleaned_trial_history import CHAIN_0107_CLEANED_TRIAL_HISTORY
from .chain_0108_telegram_observations import CHAIN_0108_TELEGRAM_OBSERVATIONS
from .chain_0109_subscription_days_payments import CHAIN_0109_SUBSCRIPTION_DAYS_PAYMENTS
from .chain_0110_telegram_birthdays import CHAIN_0110_TELEGRAM_BIRTHDAYS
from .chain_0111_payment_provider_method import CHAIN_0111_PAYMENT_PROVIDER_METHOD
from .chain_0112_payment_provider_fee_amount import CHAIN_0112_PAYMENT_PROVIDER_FEE_AMOUNT
from .chain_0113_promo_subscription_restrictions import CHAIN_0113_PROMO_SUBSCRIPTION_RESTRICTIONS
from .chain_0114_support_message_images import CHAIN_0114_SUPPORT_MESSAGE_IMAGES
from .chain_0115_broadcast_audiences import CHAIN_0115_BROADCAST_AUDIENCES
from .chain_0116_grant_balance_renewal import CHAIN_0116_GRANT_BALANCE_RENEWAL
from .chain_0117_subscription_suspension import CHAIN_0117_SUBSCRIPTION_SUSPENSION
from .chain_0118_admin_device_notes import CHAIN_0118_ADMIN_DEVICE_NOTES
from .chain_0119_tariff_external_squad import CHAIN_0119_TARIFF_EXTERNAL_SQUAD
from .chain_0120_device_cleanup import CHAIN_0120_DEVICE_CLEANUP
from .chain_0121_subscription_grace import CHAIN_0121_SUBSCRIPTION_GRACE
from .chain_0122_promo_assign import CHAIN_0122_PROMO_ASSIGN
from .chain_0123_home_banners import CHAIN_0123_HOME_BANNERS
from .chain_0126_reward_grants import CHAIN_0126_REWARD_GRANTS
from .chain_0127_referral_preference import CHAIN_0127_REFERRAL_PREFERENCE
from .chain_0128_login_rewards import CHAIN_0128_LOGIN_REWARDS
from .chain_0129_client_audiences import CHAIN_0129_CLIENT_AUDIENCES
from .chain_0130_surveys import CHAIN_0130_SURVEYS
from .chain_0132_initial_channel_membership import CHAIN_0132_INITIAL_CHANNEL_MEMBERSHIP
from .chain_0133_admin_payment_failure_log import CHAIN_0133_ADMIN_PAYMENT_FAILURE_LOG
from .chain_0134_audience_snapshots import CHAIN_0134_AUDIENCE_SNAPSHOTS
from .chain_0135_renewal_forecast import CHAIN_0135_RENEWAL_FORECAST
from .chain_0138_partner_promo import CHAIN_0138_PARTNER_PROMO
from .chain_0139_home_banner_appearance import CHAIN_0139_HOME_BANNER_APPEARANCE
from .chain_0140_saved_audiences import CHAIN_0140_SAVED_AUDIENCES
from .chain_0141_survey_questions import CHAIN_0141_SURVEY_QUESTIONS
from .chain_0142_subscription_grace_toggle import CHAIN_0142_SUBSCRIPTION_GRACE_TOGGLE
from .chain_0143_pending_reward_balance import CHAIN_0143_PENDING_REWARD_BALANCE
from .chain_0144_audience_history import CHAIN_0144_AUDIENCE_HISTORY
from .chain_0145_promo_balance import CHAIN_0145_PROMO_BALANCE
from .chain_0146_promo_issuance import CHAIN_0146_PROMO_ISSUANCE
from .chain_0147_support_categories import CHAIN_0147_SUPPORT_CATEGORIES
from .chain_0148_survey_audiences import CHAIN_0148_SURVEY_AUDIENCES
from .chain_0149_home_banner_audiences import CHAIN_0149_HOME_BANNER_AUDIENCES
from .chain_0150_survey_promo_deliveries import CHAIN_0150_SURVEY_PROMO_DELIVERIES
from .chain_0151_survey_banners import CHAIN_0151_SURVEY_BANNERS
from .chain_0152_payment_lknpd_receipt import CHAIN_0152_PAYMENT_LKNPD_RECEIPT
from .chain_0153_subscription_provider_period_end import (
    CHAIN_0153_SUBSCRIPTION_PROVIDER_PERIOD_END,
)
from .chain_0154_home_banner_action import CHAIN_0154_HOME_BANNER_ACTION
from .chain_0155_promo_per_user_limit import CHAIN_0155_PROMO_PER_USER_LIMIT
from .chain_0156_audience_tariffs import CHAIN_0156_AUDIENCE_TARIFFS
from .chain_0157_checkout_layouts import CHAIN_0157_CHECKOUT_LAYOUTS
from .chain_0158_payment_delivery import CHAIN_0158_PAYMENT_DELIVERY
from .chain_0159_admin_api_tokens import CHAIN_0159_ADMIN_API_TOKENS
from .chain_0160_audience_sources import CHAIN_0160_AUDIENCE_SOURCES
from .chain_0161_audience_ended_purchases import CHAIN_0161_AUDIENCE_ENDED_PURCHASES
from .chain_0162_broadcast_channels import CHAIN_0162_BROADCAST_CHANNELS
from .chain_0163_support_help import CHAIN_0163_SUPPORT_HELP
from .chain_0164_subscription_promo_code import CHAIN_0164_SUBSCRIPTION_PROMO_CODE
from .chain_0165_promo_new_customers_only import CHAIN_0165_PROMO_NEW_CUSTOMERS_ONLY
from .chain_0166_payment_transaction_id import CHAIN_0166_PAYMENT_TRANSACTION_ID
from .chain_0167_lookup_indexes import CHAIN_0167_LOOKUP_INDEXES
from .chain_0168_checkout_layout_origin import CHAIN_0168_CHECKOUT_LAYOUT_ORIGIN
from .chain_0169_checkout_layout_source_names import CHAIN_0169_CHECKOUT_LAYOUT_SOURCE_NAMES
from .chain_0170_renewal_forecast_months import CHAIN_0170_RENEWAL_FORECAST_MONTHS
from .chain_0171_family_access import CHAIN_0171_FAMILY_ACCESS
from .chain_0172_gift_sender import CHAIN_0172_GIFT_SENDER
from .chain_0173_family_traffic import CHAIN_0173_FAMILY_TRAFFIC
from .engine import Migration

MIGRATIONS: list[Migration] = [
    *CHAIN_0001_0021,
    *CHAIN_0022_0041,
    *CHAIN_0046_0060,
    *CHAIN_0056_0070,
    *CHAIN_0069_0083,
    *CHAIN_0075_PERIOD_DAYS,
    *CHAIN_0076_TARIFF_SQUAD_SYNC,
    *CHAIN_0077_SUBSCRIPTION_GIFTS,
    *CHAIN_0078_GIFT_ENTITLEMENTS,
    *CHAIN_0084_GIFT_REFUNDS,
    *CHAIN_0085_USER_NOTIFICATION_PREFERENCES,
    *CHAIN_0086_PANEL_TARIFF_TAG,
    *CHAIN_0087_WATA_SUBSCRIPTIONS,
    *CHAIN_0088_INSTALL_SHARE_BINDING,
    *CHAIN_0089_PLUGIN_OWNED_CODES,
    *CHAIN_0090_EXTENSIONS,
    *CHAIN_0091_ACCOUNT_IDENTITY,
    *CHAIN_0092_USER_ID_SEQUENCE,
    *CHAIN_0093_PANEL_ORIGIN,
    *CHAIN_0094_REFERRAL_ACCRUALS,
    *CHAIN_0095_ACCESS_ROTATIONS,
    *CHAIN_0096_USER_DEVICE_NAMES,
    *CHAIN_0096_ADVERTISER_CAMPAIGN_FIELDS,
    *CHAIN_0097_ADVERTISING_EVIDENCE,
    *CHAIN_0098_TOPUP_PERIOD_LIFETIME,
    *CHAIN_0099_REGULAR_TOPUP_ACCOUNTING,
    *CHAIN_0100_SUBSCRIPTION_NOTIFICATION_PERIODS,
    *CHAIN_0101_QR_LOGIN_REQUESTS,
    *CHAIN_0102_BALANCE_AUTO_RENEW,
    *CHAIN_0103_PROMO_ACTIVATION_MERGE_HISTORY,
    *CHAIN_0104_GIFT_REFERRAL_QUALIFICATION,
    *CHAIN_0105_PROVIDER_MANDATES,
    *CHAIN_0106_SUPPORT_CONNECTOR,
    *CHAIN_0107_CLEANED_TRIAL_HISTORY,
    *CHAIN_0108_TELEGRAM_OBSERVATIONS,
    *CHAIN_0109_SUBSCRIPTION_DAYS_PAYMENTS,
    *CHAIN_0110_TELEGRAM_BIRTHDAYS,
    *CHAIN_0111_PAYMENT_PROVIDER_METHOD,
    *CHAIN_0112_PAYMENT_PROVIDER_FEE_AMOUNT,
    *CHAIN_0113_PROMO_SUBSCRIPTION_RESTRICTIONS,
    *CHAIN_0114_SUPPORT_MESSAGE_IMAGES,
    *CHAIN_0115_BROADCAST_AUDIENCES,
    *CHAIN_0116_GRANT_BALANCE_RENEWAL,
    *CHAIN_0117_SUBSCRIPTION_SUSPENSION,
    *CHAIN_0118_ADMIN_DEVICE_NOTES,
    *CHAIN_0119_TARIFF_EXTERNAL_SQUAD,
    *CHAIN_0120_DEVICE_CLEANUP,
    *CHAIN_0121_SUBSCRIPTION_GRACE,
    *CHAIN_0122_PROMO_ASSIGN,
    *CHAIN_0123_HOME_BANNERS,
    *CHAIN_0126_REWARD_GRANTS,
    *CHAIN_0127_REFERRAL_PREFERENCE,
    *CHAIN_0128_LOGIN_REWARDS,
    *CHAIN_0129_CLIENT_AUDIENCES,
    *CHAIN_0130_SURVEYS,
    *CHAIN_0132_INITIAL_CHANNEL_MEMBERSHIP,
    *CHAIN_0133_ADMIN_PAYMENT_FAILURE_LOG,
    *CHAIN_0134_AUDIENCE_SNAPSHOTS,
    *CHAIN_0135_RENEWAL_FORECAST,
    *CHAIN_0138_PARTNER_PROMO,
    *CHAIN_0139_HOME_BANNER_APPEARANCE,
    *CHAIN_0140_SAVED_AUDIENCES,
    *CHAIN_0141_SURVEY_QUESTIONS,
    *CHAIN_0142_SUBSCRIPTION_GRACE_TOGGLE,
    *CHAIN_0143_PENDING_REWARD_BALANCE,
    *CHAIN_0144_AUDIENCE_HISTORY,
    *CHAIN_0145_PROMO_BALANCE,
    *CHAIN_0146_PROMO_ISSUANCE,
    *CHAIN_0147_SUPPORT_CATEGORIES,
    *CHAIN_0148_SURVEY_AUDIENCES,
    *CHAIN_0149_HOME_BANNER_AUDIENCES,
    *CHAIN_0150_SURVEY_PROMO_DELIVERIES,
    *CHAIN_0151_SURVEY_BANNERS,
    *CHAIN_0152_PAYMENT_LKNPD_RECEIPT,
    *CHAIN_0153_SUBSCRIPTION_PROVIDER_PERIOD_END,
    *CHAIN_0154_HOME_BANNER_ACTION,
    *CHAIN_0155_PROMO_PER_USER_LIMIT,
    *CHAIN_0156_AUDIENCE_TARIFFS,
    *CHAIN_0157_CHECKOUT_LAYOUTS,
    *CHAIN_0159_ADMIN_API_TOKENS,
    # 0159 shipped first. Keep both revision IDs and append the independent payment DDL.
    *CHAIN_0158_PAYMENT_DELIVERY,
    *CHAIN_0160_AUDIENCE_SOURCES,
    *CHAIN_0161_AUDIENCE_ENDED_PURCHASES,
    *CHAIN_0162_BROADCAST_CHANNELS,
    *CHAIN_0163_SUPPORT_HELP,
    *CHAIN_0164_SUBSCRIPTION_PROMO_CODE,
    *CHAIN_0165_PROMO_NEW_CUSTOMERS_ONLY,
    *CHAIN_0166_PAYMENT_TRANSACTION_ID,
    *CHAIN_0167_LOOKUP_INDEXES,
    *CHAIN_0168_CHECKOUT_LAYOUT_ORIGIN,
    *CHAIN_0169_CHECKOUT_LAYOUT_SOURCE_NAMES,
    *CHAIN_0170_RENEWAL_FORECAST_MONTHS,
    *CHAIN_0171_FAMILY_ACCESS,
    *CHAIN_0172_GIFT_SENDER,
    *CHAIN_0173_FAMILY_TRAFFIC,
]
