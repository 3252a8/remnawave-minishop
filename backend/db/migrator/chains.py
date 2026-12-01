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
from .chain_0110_push_notification_preference import CHAIN_0110_PUSH_NOTIFICATION_PREFERENCE
from .chain_0110_telegram_birthdays import CHAIN_0110_TELEGRAM_BIRTHDAYS
from .chain_0111_broadcast_channel_destinations import (
    CHAIN_0111_BROADCAST_CHANNEL_DESTINATIONS,
)
from .chain_0111_payment_provider_method import CHAIN_0111_PAYMENT_PROVIDER_METHOD
from .chain_0112_payment_provider_fee_amount import CHAIN_0112_PAYMENT_PROVIDER_FEE_AMOUNT
from .chain_0112_setup_rewards import CHAIN_0112_SETUP_REWARDS
from .chain_0113_promo_subscription_restrictions import CHAIN_0113_PROMO_SUBSCRIPTION_RESTRICTIONS
from .chain_0114_support_message_images import CHAIN_0114_SUPPORT_MESSAGE_IMAGES
from .chain_0115_broadcast_audiences import CHAIN_0115_BROADCAST_AUDIENCES
from .chain_0116_grant_balance_renewal import CHAIN_0116_GRANT_BALANCE_RENEWAL
from .chain_0117_split_push_notification_preferences import (
    CHAIN_0117_SPLIT_PUSH_NOTIFICATION_PREFERENCES,
)
from .chain_0118_broadcast_mobile_push_platform import (
    CHAIN_0118_BROADCAST_MOBILE_PUSH_PLATFORM,
)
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
    *CHAIN_0110_PUSH_NOTIFICATION_PREFERENCE,
    *CHAIN_0111_BROADCAST_CHANNEL_DESTINATIONS,
    *CHAIN_0112_SETUP_REWARDS,
    *CHAIN_0110_TELEGRAM_BIRTHDAYS,
    *CHAIN_0111_PAYMENT_PROVIDER_METHOD,
    *CHAIN_0112_PAYMENT_PROVIDER_FEE_AMOUNT,
    *CHAIN_0113_PROMO_SUBSCRIPTION_RESTRICTIONS,
    *CHAIN_0114_SUPPORT_MESSAGE_IMAGES,
    *CHAIN_0115_BROADCAST_AUDIENCES,
    *CHAIN_0116_GRANT_BALANCE_RENEWAL,
    *CHAIN_0117_SPLIT_PUSH_NOTIFICATION_PREFERENCES,
    *CHAIN_0118_BROADCAST_MOBILE_PUSH_PLATFORM,
]
