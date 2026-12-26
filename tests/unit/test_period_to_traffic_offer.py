"""A subscriber on a period tariff is only offered moves to a traffic tariff that go through."""

from __future__ import annotations

import asyncio
import json
from collections.abc import Callable, Coroutine
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from aiohttp import web
from sqlalchemy.ext.asyncio import AsyncSession

from bot.app.web.webapp import billing_payments
from bot.app.web.webapp.serializers_billing_options import _serialize_tariff_change_target
from bot.handlers.user.subscription import core_purchase, core_topup
from bot.middlewares.i18n import JsonI18n
from bot.payment_providers.base import PaymentProviderSpec
from config.settings import Settings
from tests.support.settings_stub import settings_stub
from tests.unit.test_subscription_service_behavior import (
    _make_service,
    _make_settings,
    _tariffs_config_payload,
)

USER_ID = 42


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return _make_settings(_tariffs_config_payload(), str(tmp_path))


def _subscription(tariff_key: str | None = "standard", provider: str = "yookassa") -> Any:
    return SimpleNamespace(
        subscription_id=11,
        user_id=USER_ID,
        tariff_key=tariff_key,
        provider=provider,
        status_from_panel="ACTIVE",
        end_date=datetime.now(UTC) + timedelta(days=20),
        effective_monthly_price_rub=150,
        tariff_binding_source=None,
    )


def _traffic_actions(settings: Settings) -> list[dict[str, Any]]:
    config = settings.tariffs_config
    assert config is not None
    target = config.require_configured("traffic")
    options = _make_service(settings).calculate_tariff_switch_options(_subscription(), target)
    return cast(
        list[dict[str, Any]],
        _serialize_tariff_change_target(settings, config, target, options, "en")["actions"],
    )


def _create_payment(sale_mode: str, active: Any) -> web.Response:
    provider = PaymentProviderSpec(
        id="provider",
        provider_key="provider",
        label="Provider",
        pending_status="pending_provider",
        enabled=lambda _settings: True,
        create_webapp_payment=AsyncMock(return_value=web.json_response({"ok": True})),
    )
    with (
        patch("db.dal.gift_dal.activating_for_user", AsyncMock(return_value=None)),
        patch.object(billing_payments, "get_settings", return_value=settings_stub()),
        patch.object(billing_payments, "get_i18n", return_value=None),
        patch.object(
            billing_payments.subscription_dal,
            "get_active_subscription_by_user_id",
            AsyncMock(return_value=active),
        ),
        patch("bot.payment_providers.get_provider_spec", return_value=provider),
    ):
        response: web.Response = asyncio.run(
            billing_payments._create_subscription_payment(
                request=cast(Any, SimpleNamespace(app={})),
                session=AsyncMock(),
                user_id=USER_ID,
                method="provider",
                months=50,
                price=400,
                stars_price=None,
                lang="en",
                currency="RUB",
                sale_mode=sale_mode,
                traffic_gb=50,
            )
        )
    return response


def test_every_paid_move_offered_in_the_mini_app_can_be_paid(settings: Settings) -> None:
    for action in _traffic_actions(settings):
        if action["kind"] != "payment":
            continue
        # The Mini App posts it to /api/payments, which sells a traffic tariff as a package.
        response = _create_payment("traffic_package@traffic", _subscription())
        assert response.status == 200, (action["mode"], json.loads(cast(bytes, response.body)))


def test_mini_app_offers_to_turn_the_paid_days_into_traffic(settings: Settings) -> None:
    actions = _traffic_actions(settings)

    assert [(action["mode"], action["kind"]) for action in actions] == [
        ("convert_days_to_gb", "free")
    ]
    assert actions[0]["converted_gb"] > 0


def test_a_package_is_sold_once_the_subscriber_is_on_the_traffic_tariff() -> None:
    assert _create_payment("traffic_package@traffic", _subscription()).status == 409
    assert _create_payment("traffic_package@traffic", _subscription("traffic")).status == 200


def _press(
    handler: Callable[..., Coroutine[Any, Any, None]],
    data: str,
    settings: Settings,
    active: Any,
    **extra: Any,
) -> tuple[MagicMock, AsyncMock]:
    message = MagicMock()
    message.edit_text = AsyncMock()
    callback = SimpleNamespace(
        data=data,
        from_user=SimpleNamespace(id=USER_ID),
        message=message,
        answer=AsyncMock(),
    )
    i18n = MagicMock(spec=JsonI18n)
    i18n.gettext.side_effect = lambda _lang, key, **_kwargs: key
    account = AsyncMock(return_value=USER_ID)
    with (
        patch.object(core_purchase, "require_telegram_account_id", account),
        patch.object(core_topup, "require_telegram_account_id", account),
        patch.object(core_purchase, "_assigned_tariff_key", AsyncMock(return_value=None)),
        patch.object(core_purchase, "_promo_candidates", AsyncMock(return_value=[])),
        patch.object(
            core_purchase, "_with_checkout_promo_notice", AsyncMock(return_value="tariff")
        ),
        patch.object(core_purchase, "get_payment_method_keyboard", MagicMock()),
        patch(
            "db.dal.subscription_dal.get_active_subscription_by_user_id",
            AsyncMock(return_value=active),
        ),
    ):
        asyncio.run(
            handler(
                cast(Any, callback),
                {"current_language": "en", "i18n_instance": i18n},
                settings,
                session=AsyncMock(spec=AsyncSession),
                **extra,
            )
        )
    return message, callback.answer


def test_bot_offers_the_same_free_move(settings: Settings) -> None:
    service = SimpleNamespace(
        calculate_tariff_switch_options_with_hwid=AsyncMock(
            return_value={"mode": "period_to_traffic", "converted_gb": 12}
        )
    )
    message, _ = _press(
        core_topup.tariff_change_select_callback,
        "tariff_change:select:traffic",
        settings,
        _subscription(),
        subscription_service=service,
    )

    markup = message.edit_text.await_args.kwargs["reply_markup"]
    assert [button.callback_data for row in markup.inline_keyboard for button in row] == [
        "tariff_change:confirm_apply:traffic:g",
        "tariff_change:list",
    ]


PACKAGE_BUTTONS = [
    (core_purchase.select_tariff_callback, "tariff:select:traffic"),
    (core_purchase.select_tariff_package_callback, "tariff:package:traffic:50"),
    # A button from a message that was sent before the paid move was withdrawn.
    (core_purchase.select_tariff_package_callback, "tariff:package:traffic:50:sw"),
]


@pytest.mark.parametrize(("handler", "data"), PACKAGE_BUTTONS)
def test_bot_explains_the_tariff_change_before_the_payment_step(
    settings: Settings, handler: Callable[..., Coroutine[Any, Any, None]], data: str
) -> None:
    message, answer = _press(handler, data, settings, _subscription())

    answer.assert_awaited_once_with("wa_purchase_subscription_mismatch", show_alert=True)
    message.edit_text.assert_not_awaited()


@pytest.mark.parametrize(("handler", "data"), PACKAGE_BUTTONS)
@pytest.mark.parametrize(
    "active",
    [None, _subscription("traffic"), _subscription("standard", provider="trial")],
    ids=["no subscription", "same tariff", "trial"],
)
def test_bot_still_sells_packages_that_can_be_applied(
    settings: Settings, handler: Callable[..., Coroutine[Any, Any, None]], data: str, active: Any
) -> None:
    message, answer = _press(handler, data, settings, active)

    message.edit_text.assert_awaited_once()
    answer.assert_awaited_once_with()


@pytest.mark.parametrize("language", ["ru", "en"])
def test_refusal_text_fits_a_telegram_alert(language: str) -> None:
    locales = Path(__file__).resolve().parents[2] / "locales"
    text = json.loads((locales / f"{language}.json").read_text(encoding="utf-8"))
    assert 0 < len(text["wa_purchase_subscription_mismatch"]) <= 200
