import json
from datetime import UTC, datetime
from types import SimpleNamespace

from bot.app.web.admin_api_impl.common import _serialize_payment
from bot.app.web.admin_api_impl.payment_schemas import PaymentDetailOut, PaymentOut


def _payment(**overrides):
    data = {
        "payment_id": 10,
        "user_id": 42,
        "provider": "wata",
        "provider_payment_id": "provider-10",
        "amount": 120.0,
        "currency": "RUB",
        "status": "succeeded",
        "description": "Top-up",
        "subscription_duration_months": None,
        "sale_mode": "topup@standard",
        "tariff_key": "standard",
        "purchased_gb": 12.5,
        "purchased_hwid_devices": 2,
        "checkout_bundle_snapshot": None,
        "provider_payment_url": "https://pay.example.test/provider-10",
        "promo_code_id": 5,
        "promo_discount_percent": 20,
        "checkout_discount_amount": 30,
        "checkout_base_amount": 150,
        "fulfillment_source": "admin",
        "fulfilled_at": datetime(2026, 1, 2, 3, 5, tzinfo=UTC),
        "fulfilled_by_admin_id": 7,
        "fulfillment_note": "Provider confirmed the charge",
        "promo_conflict_override": False,
        "reversed_at": None,
        "reversed_by_admin_id": None,
        "reversal_note": None,
        "promo_usage_restored": False,
        "yookassa_payment_id": None,
        "idempotence_key": "payment-10",
        "updated_at": datetime(2026, 1, 2, 3, 5, tzinfo=UTC),
        "promo_code_used": SimpleNamespace(code="SAVE20", archived_code=None),
        "created_at": datetime(2026, 1, 2, 3, 4, tzinfo=UTC),
        "user": SimpleNamespace(
            user_id=42,
            telegram_id=42,
            username="alice",
            first_name="Alice",
            last_name="",
            email="alice@example.test",
        ),
    }
    data.update(overrides)
    return SimpleNamespace(**data)


def test_admin_payment_serializer_exposes_regular_traffic_and_hwid_devices():
    payload = _serialize_payment(_payment())

    assert payload["traffic_regular_gb"] == 12.5
    assert payload["traffic_premium_gb"] is None
    assert payload["purchased_gb"] == 12.5
    assert payload["purchased_hwid_devices"] == 2
    assert payload["purchases"] == [
        {
            "kind": "traffic",
            "amount": 12.5,
            "unit": "gb",
            "scope": "regular",
            "mode": "topup",
        },
        {
            "kind": "hwid_devices",
            "amount": 2.0,
            "unit": "device",
            "scope": None,
            "mode": "topup",
        },
    ]


def test_admin_payment_serializer_exposes_premium_traffic_split():
    payload = _serialize_payment(_payment(sale_mode="premium_topup@standard", purchased_gb=7))

    assert payload["traffic_regular_gb"] is None
    assert payload["traffic_premium_gb"] == 7.0


def test_admin_payment_serializer_exposes_subscription_checkout_addons():
    snapshot = json.dumps(
        {
            "version": 2,
            "tariff_key": "standard",
            "months": 3,
            "addons_amount": 270,
            "items": [
                {"kind": "devices", "extra_units": 2, "traffic_bonus_gb": 0},
                {"kind": "traffic", "total_units": 150, "future_amount": 150},
                {"kind": "premium_traffic", "total_units": 30, "future_amount": 90},
            ],
        }
    )

    payload = _serialize_payment(
        _payment(
            sale_mode="subscription@standard",
            purchased_gb=None,
            purchased_hwid_devices=2,
            checkout_bundle_snapshot=snapshot,
        )
    )

    assert payload["purchases"] == [
        {
            "kind": "traffic",
            "amount": 150.0,
            "unit": "gb",
            "scope": "regular",
            "mode": "limit",
        },
        {
            "kind": "traffic",
            "amount": 30.0,
            "unit": "gb",
            "scope": "premium",
            "mode": "limit",
        },
        {
            "kind": "hwid_devices",
            "amount": 2.0,
            "unit": "device",
            "scope": None,
            "mode": "limit",
        },
    ]


def test_payment_list_schema_exposes_discount_and_provider_link():
    payload = PaymentOut.from_orm_payment(_payment())

    assert payload.provider_payment_url == "https://pay.example.test/provider-10"
    assert payload.promo_code_id == 5
    assert payload.promo_discount_percent == 20
    assert payload.checkout_discount_amount == 30


def test_payment_detail_schema_exposes_promo_and_manual_audit():
    payload = PaymentDetailOut.from_orm_payment_detail(_payment())

    assert payload.promo_code == "SAVE20"
    assert payload.checkout_base_amount == 150
    assert payload.fulfillment_source == "admin"
    assert payload.fulfilled_by_admin_id == 7
    assert payload.fulfillment_note == "Provider confirmed the charge"


def test_payment_schemas_expose_hashed_transaction_id():
    expected_hash = "dff9989138c117398e042b3938a6ce94c632e0eec12f042a8d67f947c8b49071"
    payment = _payment(
        payment_id=42,
        user=SimpleNamespace(
            user_id=42,
            minishop_id="ms_a2d5cc84cceb40d28ea7ca82e7720767",
            telegram_id=42,
            username="alice",
            first_name="Alice",
            last_name="",
            email="alice@example.test",
        ),
    )

    list_payload = PaymentOut.from_orm_payment(payment)
    detail_payload = PaymentDetailOut.from_orm_payment_detail(payment)

    assert list_payload.transaction_id == expected_hash
    assert detail_payload.transaction_id == expected_hash
    assert _serialize_payment(payment)["transaction_id"] == expected_hash


def test_payment_schemas_keep_persisted_transaction_id_when_user_differs():
    persisted = "dff9989138c117398e042b3938a6ce94c632e0eec12f042a8d67f947c8b49071"
    payment = _payment(
        payment_id=42,
        transaction_id=persisted,
        user=SimpleNamespace(
            user_id=99,
            minishop_id="ms_00000000000000000000000000000000",
            telegram_id=99,
            username="merged",
            first_name="Merged",
            last_name="",
            email="merged@example.test",
        ),
    )

    assert PaymentOut.from_orm_payment(payment).transaction_id == persisted
    assert PaymentDetailOut.from_orm_payment_detail(payment).transaction_id == persisted
