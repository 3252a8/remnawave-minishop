from __future__ import annotations

from bot.app.web.route_contracts import (
    BOOLEAN_SCHEMA,
    INTEGER_SCHEMA,
    NULLABLE_INTEGER_SCHEMA,
    NULLABLE_NUMBER_SCHEMA,
    NULLABLE_STRING_SCHEMA,
    NUMBER_SCHEMA,
    STRING_SCHEMA,
    RouteContract,
    ok_envelope_with,
)

from .contract_schemas import (
    AUTH_RESPONSE_SCHEMA,
    EMAIL_REQUEST_RESPONSE_SCHEMA,
    public_contract,
    user_contract,
)
from .payloads import (
    WebAppEmailChangeCurrentPayload,
    WebAppEmailCodeAuthPayload,
    WebAppEmailMagicAuthPayload,
    WebAppEmailPasswordPayload,
    WebAppEmailRequestPayload,
    WebAppPasskeyCredentialPayload,
    WebAppPromoApplyPayload,
    WebAppQrLoginApprovePayload,
    WebAppQrLoginClaimPayload,
    WebAppQrLoginRequestPayload,
    WebAppTelegramAuthPayload,
)
from .referral_preference import ReferralPreferenceBody
from .trial_captcha import TrialCaptchaBody, TrialCaptchaResponse

AUTH_ROUTE_CONTRACTS: dict[str, RouteContract] = {
    "trial_captcha_route": user_contract(
        response_schema=TrialCaptchaResponse.model_json_schema(),
        models=(TrialCaptchaResponse,),
    ),
    "trial_captcha_verify_route": user_contract(
        request_model=TrialCaptchaBody,
        response_schema=ok_envelope_with({}),
    ),
    "passkey_auth_options_route": public_contract(
        response_schema=ok_envelope_with(
            {"options": {"type": "object", "additionalProperties": True}}
        )
    ),
    "passkey_auth_verify_route": public_contract(
        request_model=WebAppPasskeyCredentialPayload,
        response_schema=AUTH_RESPONSE_SCHEMA,
    ),
    "telegram_oauth_nonce_route": public_contract(
        response_schema=ok_envelope_with(
            {
                "nonce": STRING_SCHEMA,
                "client_id": STRING_SCHEMA,
                "request_access": STRING_SCHEMA,
            }
        )
    ),
    "auth_token_route": public_contract(
        request_model=WebAppTelegramAuthPayload,
        response_schema=AUTH_RESPONSE_SCHEMA,
    ),
    "email_auth_request_route": public_contract(
        request_model=WebAppEmailRequestPayload,
        response_schema=EMAIL_REQUEST_RESPONSE_SCHEMA,
    ),
    "email_auth_verify_route": public_contract(
        request_model=WebAppEmailCodeAuthPayload,
        response_schema=AUTH_RESPONSE_SCHEMA,
    ),
    "email_auth_magic_route": public_contract(
        request_model=WebAppEmailMagicAuthPayload,
        response_schema=AUTH_RESPONSE_SCHEMA,
    ),
    "email_password_auth_route": public_contract(
        request_model=WebAppEmailPasswordPayload,
        response_schema=AUTH_RESPONSE_SCHEMA,
    ),
    "external_oauth_pending_status_route": public_contract(
        response_schema=ok_envelope_with(
            {
                "provider": STRING_SCHEMA,
                "email": STRING_SCHEMA,
                "retry_after": INTEGER_SCHEMA,
                "email_code": STRING_SCHEMA,
            },
            required=["provider", "email", "retry_after"],
        )
    ),
    "external_oauth_pending_request_route": public_contract(
        response_schema=EMAIL_REQUEST_RESPONSE_SCHEMA,
    ),
    "external_oauth_pending_verify_route": public_contract(
        request_model=WebAppEmailChangeCurrentPayload,
        response_schema=AUTH_RESPONSE_SCHEMA,
    ),
    "external_oauth_pending_cancel_route": public_contract(
        response_schema=ok_envelope_with(),
    ),
    "qr_login_start_route": public_contract(
        response_schema=ok_envelope_with(
            {
                "request_id": STRING_SCHEMA,
                "qr_url": STRING_SCHEMA,
                "expires_in": INTEGER_SCHEMA,
                "poll_interval": INTEGER_SCHEMA,
            }
        )
    ),
    "qr_login_poll_route": public_contract(
        request_model=WebAppQrLoginRequestPayload,
        response_schema=ok_envelope_with(
            {
                "status": STRING_SCHEMA,
                "match_number": INTEGER_SCHEMA,
                "expires_in": INTEGER_SCHEMA,
                "user_id": NULLABLE_INTEGER_SCHEMA,
                "telegram_id": NULLABLE_INTEGER_SCHEMA,
                "token": STRING_SCHEMA,
                "csrf_token": STRING_SCHEMA,
            },
            required=["status"],
        ),
    ),
    "qr_login_cancel_route": public_contract(
        request_model=WebAppQrLoginRequestPayload,
        response_schema=ok_envelope_with(),
    ),
    "account_qr_login_claim_route": user_contract(
        request_model=WebAppQrLoginClaimPayload,
        response_schema=ok_envelope_with(
            {
                "request_id": STRING_SCHEMA,
                "browser": STRING_SCHEMA,
                "os": STRING_SCHEMA,
                "ip": STRING_SCHEMA,
                "expires_in": INTEGER_SCHEMA,
            }
        ),
    ),
    "account_qr_login_approve_route": user_contract(
        request_model=WebAppQrLoginApprovePayload,
        response_schema=ok_envelope_with(
            {"status": STRING_SCHEMA, "attempts_left": INTEGER_SCHEMA},
            required=[],
        ),
    ),
    "account_qr_login_deny_route": user_contract(
        request_model=WebAppQrLoginRequestPayload,
        response_schema=ok_envelope_with(),
    ),
    "logout_route": public_contract(response_schema=ok_envelope_with()),
    "session_route": public_contract(
        response_schema=ok_envelope_with(
            {
                "authenticated": BOOLEAN_SCHEMA,
                "csrf_token": STRING_SCHEMA,
            },
            required=["authenticated"],
        )
    ),
    "referral_preference_route": user_contract(
        request_model=ReferralPreferenceBody,
        response_schema=ok_envelope_with({"choice": STRING_SCHEMA}),
    ),
    "referral_welcome_bonus_claim_route": user_contract(
        response_schema=ok_envelope_with(
            {
                "claimed": BOOLEAN_SCHEMA,
                "end_date": NULLABLE_STRING_SCHEMA,
                "end_date_text": NULLABLE_STRING_SCHEMA,
            }
        )
    ),
    "promo_status_route": user_contract(
        request_model=WebAppPromoApplyPayload,
        response_schema=ok_envelope_with(
            {
                "status": STRING_SCHEMA,
                "code": STRING_SCHEMA,
                "message": STRING_SCHEMA,
                "effect_summary": STRING_SCHEMA,
                "applies_to": STRING_SCHEMA,
                "min_subscription_months": NULLABLE_INTEGER_SCHEMA,
                "min_subscription_days": NULLABLE_INTEGER_SCHEMA,
                "min_traffic_gb": NULLABLE_NUMBER_SCHEMA,
                "bonus_days": INTEGER_SCHEMA,
                "regular_traffic_gb": NUMBER_SCHEMA,
                "premium_traffic_gb": NUMBER_SCHEMA,
                "balance_amount_minor": INTEGER_SCHEMA,
                "balance_currency": NULLABLE_STRING_SCHEMA,
                "discount_percent": NULLABLE_NUMBER_SCHEMA,
                "duration_multiplier": NULLABLE_NUMBER_SCHEMA,
                "traffic_multiplier": NULLABLE_NUMBER_SCHEMA,
                "end_date_text": NULLABLE_STRING_SCHEMA,
            },
            required=["status", "code"],
        ),
    ),
    "apply_promo_route": user_contract(
        request_model=WebAppPromoApplyPayload,
        response_schema=ok_envelope_with(
            {
                "end_date": NULLABLE_STRING_SCHEMA,
                "end_date_text": NULLABLE_STRING_SCHEMA,
                "target_tariff_key": STRING_SCHEMA,
                "requires_confirmation": BOOLEAN_SCHEMA,
                "message": STRING_SCHEMA,
                "source_tariff_name": STRING_SCHEMA,
                "target_tariff_name": STRING_SCHEMA,
                "devices_limit": NULLABLE_INTEGER_SCHEMA,
                "traffic_limit_gb": NULLABLE_NUMBER_SCHEMA,
                "requires_checkout": BOOLEAN_SCHEMA,
                "code": STRING_SCHEMA,
                "effect_summary": STRING_SCHEMA,
                "applies_to": STRING_SCHEMA,
                "min_subscription_months": NULLABLE_INTEGER_SCHEMA,
                "min_subscription_days": NULLABLE_INTEGER_SCHEMA,
                "min_traffic_gb": NULLABLE_NUMBER_SCHEMA,
                "bonus_days": INTEGER_SCHEMA,
                "regular_traffic_gb": NUMBER_SCHEMA,
                "premium_traffic_gb": NUMBER_SCHEMA,
                "balance_amount_minor": INTEGER_SCHEMA,
                "balance_currency": STRING_SCHEMA,
                "discount_percent": NULLABLE_NUMBER_SCHEMA,
                "duration_multiplier": NULLABLE_NUMBER_SCHEMA,
                "traffic_multiplier": NULLABLE_NUMBER_SCHEMA,
            },
            required=[],
        ),
    ),
    "activate_trial_route": user_contract(
        response_schema=ok_envelope_with(
            {
                "activated": BOOLEAN_SCHEMA,
                "days": INTEGER_SCHEMA,
                "end_date": NULLABLE_STRING_SCHEMA,
                "end_date_text": NULLABLE_STRING_SCHEMA,
                "traffic_gb": {"type": ["number", "null"]},
                "config_link": NULLABLE_STRING_SCHEMA,
                "connect_url": NULLABLE_STRING_SCHEMA,
            }
        )
    ),
}
