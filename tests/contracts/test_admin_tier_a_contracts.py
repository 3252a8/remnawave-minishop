from __future__ import annotations

import asyncio
import json
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import patch

from aiohttp import web

import bot.app.web.admin_api  # noqa: F401 - populates admin_api_impl module namespaces
from bot.app.web.admin_api_impl import ads as ads_module
from bot.app.web.admin_api_impl import common as common_module
from bot.app.web.admin_api_impl.payment_schemas import PaymentDetailOut, PaymentOut
from bot.app.web.admin_api_impl.schemas import (
    AdminTariffsCatalogOut,
    AdminTariffsOut,
    AdOut,
    AdStatsOut,
    LogOut,
    ProviderCurrencySupportOut,
)
from bot.payment_providers.base import PaymentProviderPresentation, PaymentProviderSpec
from config.tariffs_config import TariffsConfig


class _FakeRequest:
    def __init__(self, payload, *, app=None, match_info=None, query=None):
        self._payload = payload
        self.app = app or {}
        self.match_info = match_info or {}
        self.query = query or {}

    async def json(self):
        if isinstance(self._payload, Exception):
            raise self._payload
        return self._payload


def _json_body(response):
    return json.loads(response.text)


def _run_direct_bad_request(coro):
    try:
        return asyncio.run(coro)
    except web.HTTPBadRequest as exc:
        return exc


def _payment(**overrides):
    values = {
        "payment_id": 10,
        "user_id": 42,
        "provider": "wata",
        "provider_payment_id": "provider-10",
        "yookassa_payment_id": None,
        "idempotence_key": "idem-10",
        "promo_code_used": SimpleNamespace(code="GIFT"),
        "amount": 120.0,
        "currency": "RUB",
        "status": "succeeded",
        "description": "Top-up",
        "subscription_duration_months": None,
        "sale_mode": "premium_topup@standard",
        "tariff_key": "standard",
        "purchased_gb": 12.5,
        "purchased_hwid_devices": 2,
        "created_at": datetime(2026, 1, 2, 3, 4, tzinfo=UTC),
        "updated_at": datetime(2026, 1, 2, 4, 5, tzinfo=UTC),
        "user": SimpleNamespace(
            user_id=42,
            telegram_id=42,
            username="alice",
            first_name="Alice",
            last_name="",
            email="alice@example.test",
        ),
    }
    values.update(overrides)
    return SimpleNamespace(**values)


def test_payment_response_models_match_legacy_serializer():
    payment = _payment()

    assert PaymentOut.from_orm_payment(payment).model_dump(
        mode="json"
    ) == common_module._serialize_payment(payment)
    assert PaymentDetailOut.from_orm_payment_detail(payment).model_dump(mode="json") == {
        **common_module._serialize_payment(payment),
        "yookassa_payment_id": None,
        "idempotence_key": "idem-10",
        "lknpd_receipt_status": None,
        "lknpd_receipt_at": None,
        "lknpd_receipt_uuid": None,
        "promo_code": "GIFT",
        "checkout_base_amount": None,
        "balance_enabled": True,
        "fulfilled_at": None,
        "fulfilled_by_admin_id": None,
        "fulfillment_note": None,
        "provider_method": None,
        "promo_conflict_override": False,
        "reversed_at": None,
        "reversed_by_admin_id": None,
        "reversal_note": None,
        "promo_usage_restored": False,
        "can_manual_finalize": False,
        "manual_finalize_requires_promo_confirmation": False,
        "manual_finalize_requires_context_confirmation": False,
        "manual_finalize_warnings": [],
        "can_reverse": False,
        "reversal_block_reason": None,
        "updated_at": "2026-01-02T04:05:00+00:00",
    }


def test_payment_detail_prefers_archived_promo_display_code():
    payment = _payment(
        promo_code_used=SimpleNamespace(
            code="__ARCHIVED_PROMO__5__GIFT",
            archived_code="GIFT",
        )
    )

    payload = PaymentDetailOut.from_orm_payment_detail(payment).model_dump(mode="json")

    assert payload["promo_code"] == "GIFT"


def test_ad_response_model_matches_legacy_serializer():
    campaign = SimpleNamespace(
        ad_campaign_id=5,
        source="telegram",
        start_param="summer",
        cost=15,
        is_active=True,
        created_at=datetime(2026, 1, 1, tzinfo=UTC),
    )
    stats = {"starts": 4, "trials": 2, "payers": 1, "revenue": 120.0}

    assert AdOut.from_orm_ad(campaign, stats).model_dump(
        mode="json"
    ) == common_module._serialize_ad(campaign, stats)


def test_ad_response_model_exposes_typed_stats_contract():
    stats_schema = AdOut.model_json_schema()["properties"]["stats"]

    assert stats_schema == {"$ref": "#/$defs/AdStatsOut"}
    assert set(AdStatsOut.model_fields) == {
        "starts",
        "trials",
        "payers",
        "revenue",
        "revenue_by_currency",
    }


class _LazyLogEntry:
    log_id = 9
    user_id = 42
    target_user_id = 43
    telegram_username = "neo"
    telegram_first_name = "Neo"
    event_type = "message"
    content = "hello"
    is_admin_event = True
    timestamp = datetime(2026, 1, 3, 5, 6, tzinfo=UTC)

    @property
    def author_user(self):
        raise AssertionError("author_user relationship was lazy-loaded")

    @property
    def target_user(self):
        raise AssertionError("target_user relationship was lazy-loaded")


def test_log_response_model_avoids_lazy_relationship_loads():
    entry = _LazyLogEntry()

    assert LogOut.from_orm_log(entry).model_dump(mode="json") == {
        "log_id": 9,
        "user_id": 42,
        "user_label": "Neo",
        "telegram_username": "neo",
        "telegram_first_name": "Neo",
        "email": None,
        "event_type": "message",
        "content": "hello",
        "is_admin_event": True,
        "target_user_id": 43,
        "target_user_label": "—",
        "timestamp": "2026-01-03T05:06:00+00:00",
        "reward": None,
        "user": None,
        "target_user": None,
    }


def test_tariffs_response_models_match_legacy_catalog_payload():
    config = TariffsConfig.model_validate(
        {
            "default_tariff": "standard",
            "referral_welcome_bonus_tariff": "standard",
            "default_currency": "rub",
            "tariffs": [
                {
                    "key": "standard",
                    "billing_model": "period",
                    "monthly_gb": 100,
                    "prices_rub": {"1": 199},
                    "enabled_periods": [1],
                }
            ],
        }
    )

    assert AdminTariffsCatalogOut.from_config(config).to_legacy_payload() == config.model_dump(
        mode="json",
        exclude_none=True,
    )
    assert AdminTariffsCatalogOut.empty().to_legacy_payload() == {
        "schema_version": 2,
        "period_unit": "day",
        "default_tariff": "",
        "default_currency": "rub",
        "topup_packages_default": {"rub": [], "stars": []},
        "tariffs": [],
    }


def test_provider_currency_support_model_matches_legacy_provider_payload():
    spec = PaymentProviderSpec(
        id="platega_sbp",
        provider_key="platega",
        label="Platega",
        pending_status="pending",
        enabled=lambda _settings: True,
        requires_configured_service=False,
        supported_currencies=("RUB", "USD"),
    )
    presentation = PaymentProviderPresentation(
        webapp_label="Platega card",
        webapp_icon="CreditCard",
        telegram_label="Platega TG",
        telegram_emoji="",
        telegram_customized=False,
    )

    provider = ProviderCurrencySupportOut.from_provider_spec(
        spec,
        presentation,
        settings=SimpleNamespace(),
        app={},
        default_currency="RUB",
    )

    assert provider.model_dump(mode="json") == {
        "id": "platega_sbp",
        "provider_key": "platega",
        "provider_label": "Platega SBP/card",
        "settings_path": ["payments", "platega", "sbp"],
        "label": "Platega card",
        "telegram_label": "Platega TG",
        "icon": "CreditCard",
        "icon_url": None,
        "enabled": True,
        "configured": True,
        "admin_only": False,
        "price_source": "rub",
        "currencies": ["RUB", "USD"],
        "accepts_any_currency": False,
        "supports_default_currency": True,
        "directly_supports_default_currency": True,
        "default_currency": "RUB",
        "note": "",
        "docs_url": None,
    }


def test_admin_tariffs_response_model_preserves_nested_legacy_payload_shape():
    payload = AdminTariffsOut(
        exists=False,
        path="data/tariffs.json",
        bot_username="shop_bot",
        catalog=AdminTariffsCatalogOut.empty(),
        provider_currency_support=[],
    ).to_legacy_payload()

    assert payload == {
        "exists": False,
        "path": "data/tariffs.json",
        "user_hwid_device_limit": None,
        "bot_username": "shop_bot",
        "catalog": {
            "schema_version": 2,
            "period_unit": "day",
            "default_tariff": "",
            "default_currency": "rub",
            "topup_packages_default": {"rub": [], "stars": []},
            "tariffs": [],
        },
        "provider_currency_support": [],
    }


def test_ad_create_rejects_malformed_typed_body():
    async def run():
        request = _FakeRequest({"start_param": "summer"})
        with patch.object(ads_module, "_require_admin_user_id", return_value=100):
            return await ads_module.admin_ad_create_route(request)

    response = _run_direct_bad_request(run())

    assert response.status == 400
    assert _json_body(response)["error"] == "invalid_payload"
