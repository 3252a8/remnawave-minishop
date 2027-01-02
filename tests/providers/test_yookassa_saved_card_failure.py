from __future__ import annotations

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

from bot.payment_providers.yookassa import callback_common


def test_failed_saved_card_charge_is_not_reported_as_started() -> None:
    message = MagicMock()
    message.edit_text = AsyncMock()
    yookassa_service = SimpleNamespace(
        config=SimpleNamespace(DEFAULT_RECEIPT_EMAIL=None),
        create_payment=AsyncMock(return_value={"error": True, "failure_kind": "network"}),
    )
    update_status = AsyncMock()
    set_default = AsyncMock()
    with (
        patch.object(callback_common, "callback_message_or_none", return_value=message),
        patch.object(callback_common, "freeze_subscription_terms", return_value=None),
        patch.object(callback_common, "build_payment_description", return_value="Order"),
        patch.object(
            callback_common.payment_dal,
            "create_payment_record",
            AsyncMock(return_value=SimpleNamespace(payment_id=7)),
        ),
        patch.object(callback_common.payment_dal, "update_payment_status_by_db_id", update_status),
        patch.object(
            callback_common.user_billing_dal, "set_user_default_payment_method", set_default
        ),
    ):
        started = asyncio.run(
            callback_common._initiate_yk_payment(
                MagicMock(),
                settings=MagicMock(),
                session=AsyncMock(),
                yookassa_service=yookassa_service,
                i18n=None,
                current_lang="en",
                get_text=lambda key, **_kwargs: key,
                user_id=42,
                months=1,
                price_rub=100.0,
                currency_code_for_yk="RUB",
                save_payment_method=False,
                back_callback="back",
                payment_method_id="saved-card-1",
                selected_method_internal_id=3,
            )
        )

    assert started is False
    assert update_status.await_args is not None
    assert update_status.await_args.args[2] == "failed_creation"
    set_default.assert_not_awaited()
    shown = [call.args[0] for call in message.edit_text.await_args_list]
    assert "yookassa_autopay_charge_initiated" not in shown
    assert "error_payment_gateway" in shown


def test_pay_yk_use_saved_blocks_suspended_user_before_charging() -> None:
    from bot.payment_providers.shared import PaymentCallbackParts
    from bot.payment_providers.yookassa import callback_saved

    cb = SimpleNamespace(
        data="pay_yk_use_saved:1:100.0:7:subscription",
        from_user=SimpleNamespace(id=42),
        message=MagicMock(),
        answer=AsyncMock(),
    )
    initiate = AsyncMock()
    parts = PaymentCallbackParts(months=1, price=100.0, sale_mode="subscription")
    method = SimpleNamespace(method_id=7, provider_payment_method_id="pm-7")
    suspended = SimpleNamespace(user_id=42, suspended_subscription_id=82)
    settings = SimpleNamespace(
        DEFAULT_LANGUAGE="en",
        DEFAULT_CURRENCY_SYMBOL="RUB",
        yookassa_autopayments_active=True,
        traffic_sale_mode=False,
        tariffs_config=None,
    )
    i18n = {
        "current_language": "ru",
        "i18n_instance": SimpleNamespace(gettext=lambda lang, k: f"{lang}:{k}"),
    }
    svc = SimpleNamespace(configured=True, subscription_service=object())
    with patch.multiple(
        callback_saved,
        callback_message_or_none=lambda _cb: cb.message,
        require_telegram_account_id=AsyncMock(return_value=42),
        _yookassa_available_to_callback_user=AsyncMock(return_value=True),
        quote_hwid_callback_parts=AsyncMock(return_value=(parts, None)),
        _initiate_yk_payment=initiate,
        user_billing_dal=SimpleNamespace(
            list_user_payment_methods=AsyncMock(return_value=[method])
        ),
        user_dal=SimpleNamespace(get_user_by_id=AsyncMock(return_value=suspended)),
    ):
        asyncio.run(callback_saved.pay_yk_use_saved_handler(cb, settings, i18n, svc, AsyncMock()))
    initiate.assert_not_awaited()
    cb.answer.assert_awaited_once_with("ru:wa_subscription_suspended", show_alert=True)
