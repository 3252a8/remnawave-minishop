import asyncio
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest
from sqlalchemy import create_engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from bot import payment_providers
from bot.app.web.partner_serialization import partner_promo_out
from bot.handlers.user.subscription import core_purchase, payments_subscription
from bot.keyboards.inline.user_keyboards_context import sale_mode_promo_code_id
from bot.payment_providers.shared.callbacks import parse_payment_callback
from bot.services.partner_checkout_promos import eligible_partner_code
from config.tariffs_config import TariffsConfig
from db.dal.promo_code_dal import assigned_partner_promo, get_promo_codes_count
from db.models import Payment, PromoCode
from db.partner_models import PartnerClient, PartnerProfile
from tests.support.settings_stub import settings_stub


def test_attribution_first_payment_pending_order_and_unique_binding():
    engine = create_engine("sqlite://")
    for model in (PartnerProfile, PartnerClient, PromoCode, Payment):
        model.__table__.create(engine)
    now = datetime.now(UTC) - timedelta(days=1)
    with Session(engine) as session:
        session.add(
            PartnerProfile(partner_id=1, partner_code="P1", display_label_snapshot="Partner")
        )
        for uid, source in (
            (11, "partner_web_link"),
            (12, "partner_telegram_link"),
            (13, "admin_manual"),
        ):
            session.add(
                PartnerClient(
                    partner_client_id=uid,
                    partner_id=1,
                    client_user_id=uid,
                    public_client_id=str(uid),
                    public_label_snapshot=str(uid),
                    eligible_from=now,
                    attributed_at=now,
                    source=source,
                )
            )
        first = PromoCode(
            code="P20",
            partner_id=1,
            partner_enabled=True,
            bonus_days=0,
            discount_percent=20,
            max_activations=20,
        )
        session.add(first)
        session.commit()
        reader = SimpleNamespace(
            scalar=AsyncMock(side_effect=session.scalar),
            execute=AsyncMock(side_effect=session.execute),
        )
        owned_offer = asyncio.run(assigned_partner_promo(reader, 1))
        assert owned_offer == first
        assert asyncio.run(assigned_partner_promo(reader, 2)) is None
        summary = partner_promo_out(owned_offer, partner_active=True)
        assert summary and summary.code == "P20" and summary.available
        assert not partner_promo_out(owned_offer, partner_active=False).available
        first.current_activations = first.max_activations
        assert not partner_promo_out(first, partner_active=True).available
        first.current_activations = 0
        assert asyncio.run(get_promo_codes_count(reader, partner_only=True)) == 1
        assert session.scalar(eligible_partner_code(11)) == "P20"
        assert session.scalar(eligible_partner_code(12)) == "P20"
        assert session.scalar(eligible_partner_code(13)) is None
        assert session.scalar(eligible_partner_code(99)) is None
        second = PromoCode(
            code="P30",
            partner_id=1,
            partner_enabled=True,
            bonus_days=0,
            discount_percent=30,
            max_activations=20,
        )
        with pytest.raises(IntegrityError), session.begin_nested():
            session.add(second)
            session.flush()
        payment = Payment(
            user_id=11,
            provider="yookassa",
            amount=80,
            currency="RUB",
            status="pending",
            promo_code_id=first.promo_code_id,
            partner_first_purchase_promo=True,
            sale_mode="subscription",
        )
        session.add(payment)
        session.flush()
        first.partner_enabled = False
        first.partner_id = None
        session.flush()
        session.add(second)
        session.flush()
        assert session.scalar(eligible_partner_code(11)) is None
        assert session.scalar(eligible_partner_code(12)) == "P30"
        payment.status = "canceled"
        session.flush()
        assert session.scalar(eligible_partner_code(11)) == "P30"
        second.current_activations = second.max_activations
        session.flush()
        assert session.scalar(eligible_partner_code(11)) is None
        assert session.scalar(eligible_partner_code(11, exhausted=True)) == "P30"
        second.current_activations = 0
        payment.status = "succeeded"
        payment.amount = 0
        session.flush()
        assert session.scalar(eligible_partner_code(11)) is None
        payment.partner_first_purchase_promo = False
        session.flush()
        assert session.scalar(eligible_partner_code(11)) == "P30"
        payment.checkout_total_amount = 80
        payment.funding_source = "internal_user_balance"
        session.flush()
        assert session.scalar(eligible_partner_code(11)) is None
    engine.dispose()


@pytest.mark.parametrize("legacy", [False, True], ids=["tariff", "legacy"])
@pytest.mark.parametrize("exhausted", [False, True], ids=["available", "exhausted"])
def test_period_callback_uses_partner_price_and_renders_a_notice(monkeypatch, legacy, exhausted):
    catalog = TariffsConfig.model_validate(
        {
            "default_tariff": "basic",
            "tariffs": [
                {
                    "key": "basic",
                    "names": {"en": "Basic"},
                    "billing_model": "period",
                    "enabled_periods": [1],
                    "prices_rub": {"1": 290},
                    "monthly_gb": 100,
                }
            ],
        }
    )
    settings = settings_stub(
        tariffs_config=None if legacy else catalog,
        payment_methods_order=["yookassa"],
        PARTNER_PROGRAM_ENABLED=True,
        DEFAULT_CURRENCY_SYMBOL="RUB",
        DEFAULT_LANGUAGE="en",
        traffic_sale_mode=False,
        traffic_packages={},
        stars_traffic_packages={},
        subscription_options={1: 290},
        stars_subscription_options={},
    )
    i18n = SimpleNamespace(gettext=lambda _lang, key, **_: key)
    module = payments_subscription if legacy else core_purchase
    callback = SimpleNamespace(
        data="subscribe_period:1" if legacy else "tariff:period:basic:1",
        message=SimpleNamespace(edit_text=AsyncMock()),
        from_user=SimpleNamespace(id=7),
        answer=AsyncMock(),
    )
    session = AsyncMock()
    service = SimpleNamespace(
        quote_hwid_device_renewal_for_subscription=AsyncMock(return_value=None)
    )
    quote = SimpleNamespace(promo_code_id=3, effective_amount=232, effective_stars=None)
    resolve_period = AsyncMock(return_value=(None if exhausted else quote, None))
    monkeypatch.setattr(module, "_resolve_period_promo", resolve_period)
    monkeypatch.setattr(module, "require_telegram_account_id", AsyncMock(return_value=9))
    monkeypatch.setattr(core_purchase, "_assigned_tariff_key", AsyncMock(return_value=None))
    monkeypatch.setattr(
        core_purchase.subscription_dal,
        "get_active_subscription_by_user_id",
        AsyncMock(return_value=None),
    )
    check_exhausted = AsyncMock(return_value=exhausted)
    monkeypatch.setattr(core_purchase, "partner_promo_exhausted", check_exhausted)
    # Exercise the real keyboard and provider callback encoding but isolate the shop's
    # payment-method switches. The provider sees the effective order price.
    real_spec = payment_providers.get_provider_spec("yookassa")
    accepts = Mock(return_value=True)
    spec = SimpleNamespace(
        price_source="rub",
        callback_prefix=real_spec.callback_prefix,
        callback_data=real_spec.callback_data,
        is_usable_for_payment=accepts,
        is_usable_for_payment_context=lambda *_: True,
        is_checkout_promo_supported=lambda *_: True,
        is_available_to_user=lambda *_, **__: True,
    )
    monkeypatch.setattr(payment_providers, "get_provider_spec", lambda _id: spec)
    monkeypatch.setattr(payment_providers, "provider_telegram_button_text", lambda *_, **__: "Card")
    args = {
        "callback": callback,
        "settings": settings,
        "i18n_data": {"i18n_instance": i18n},
        "session": session,
    }
    if legacy:
        asyncio.run(module.select_subscription_period_callback_handler(**args))
    else:
        asyncio.run(module.select_tariff_period_callback(**args, subscription_service=service))
    edit = callback.message.edit_text.await_args
    notice = "checkout_partner_promo_exhausted" if exhausted else "checkout_promo_applied_notice"
    assert edit.args == (f"choose_payment_method\n\n{notice}",)
    accepts.assert_called_once_with(settings, "RUB", 290 if exhausted else 232)
    parts = parse_payment_callback(edit.kwargs["reply_markup"].inline_keyboard[0][0].callback_data)
    assert parts and parts.price == 290
    assert sale_mode_promo_code_id(parts.sale_mode) == (None if exhausted else 3)
    resolve_period.assert_awaited_once()
    assert resolve_period.await_args.kwargs["user_id"] == 9
    if exhausted:
        check_exhausted.assert_awaited_once_with(session, 9, enabled=True)
    callback.answer.assert_awaited_once()
