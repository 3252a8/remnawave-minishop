"""Converting a period tariff that is worth nothing must not turn into unlimited traffic."""

from __future__ import annotations

import asyncio
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from aiohttp import web

from bot.app.web.webapp import billing_options
from bot.handlers.user.subscription import core_topup
from bot.middlewares.i18n import JsonI18n
from config.settings import Settings
from tests.unit.test_subscription_service_behavior import (
    GIB,
    _configure_persisted_panel_echo,
    _make_service,
    _make_settings,
    _tariffs_config_payload,
)

USER_ID = 42
SWITCH = "bot.services.subscription_service_impl.lifecycle_switch"


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return _make_settings(_tariffs_config_payload(), str(tmp_path))


def _subscription(**overrides: Any) -> Any:
    values: dict[str, Any] = {
        "subscription_id": 10,
        "user_id": USER_ID,
        "panel_user_uuid": "panel-user",
        "panel_subscription_uuid": "panel-sub",
        "tariff_key": "standard",
        "provider": "yookassa",
        "status_from_panel": "ACTIVE",
        "auto_renew_enabled": False,
        "start_date": datetime.now(UTC) - timedelta(days=30),
        "end_date": datetime.now(UTC) + timedelta(hours=5),
        "effective_monthly_price_rub": 150,
        "tariff_binding_source": None,
        "premium_topup_balance_bytes": 0,
        "premium_topup_used_bytes": 0,
        "premium_used_bytes": 0,
        "topup_balance_bytes": 0,
        "regular_bonus_bytes": 0,
        "regular_unlimited_override": False,
        "traffic_used_bytes": 0,
        "traffic_limit_bytes": 100 * GIB,
        "extra_hwid_devices": 0,
        "hwid_device_limit": 3,
    }
    return SimpleNamespace(**{**values, **overrides})


def _switch(
    settings: Settings, sub: Any, mode: str = "convert_days_to_gb"
) -> tuple[Any, dict[str, Any] | None]:
    """Run the whole move and return its result with what the panel was told."""
    service = _make_service(settings)
    _configure_persisted_panel_echo(
        service,
        initial={
            "uuid": "panel-user",
            "userTraffic": {"usedTrafficBytes": sub.traffic_used_bytes},
            "trafficLimitBytes": sub.traffic_limit_bytes,
        },
    )
    user = SimpleNamespace(
        user_id=USER_ID,
        telegram_id=USER_ID,
        panel_user_uuid="panel-user",
        email=None,
        username="period-user",
        first_name="Period",
        last_name="User",
    )

    async def update_subscription(_session: Any, _subscription_id: int, data: Any) -> Any:
        return SimpleNamespace(**{**sub.__dict__, **data})

    with (
        patch(f"{SWITCH}.user_dal.get_user_by_id", AsyncMock(return_value=user)),
        patch(
            f"{SWITCH}.subscription_dal.get_active_subscription_by_user_id",
            AsyncMock(return_value=sub),
        ),
        patch(
            "bot.services.subscription_service_impl.tariffs.tariff_dal.get_hwid_device_value_entries",
            AsyncMock(return_value=[]),
        ),
        patch(f"{SWITCH}.tariff_dal.sum_active_hwid_devices", AsyncMock(return_value=0)),
        patch(
            f"{SWITCH}.subscription_dal.update_subscription",
            AsyncMock(side_effect=update_subscription),
        ),
        patch(f"{SWITCH}.subscription_dal.deactivate_other_active_subscriptions", AsyncMock()),
        patch(f"{SWITCH}.tariff_dal.create_tariff_change", AsyncMock()),
        patch(f"{SWITCH}.tariff_dal.create_traffic_topup", AsyncMock()),
        patch(f"{SWITCH}.record_subscription_panel_activity", AsyncMock()),
    ):
        result = asyncio.run(
            service.switch_tariff_without_payment(
                session=AsyncMock(),
                user_id=USER_ID,
                target_tariff_key="traffic",
                mode=mode,
            )
        )
    update = service.panel_service.update_user_details_on_panel
    return result, (update.await_args.args[1] if update.await_args else None)


def test_a_worthless_remainder_is_not_converted(settings: Settings) -> None:
    assert _switch(settings, _subscription()) == (None, None)


def test_a_used_up_period_is_not_traded_for_nothing(settings: Settings) -> None:
    assert _switch(settings, _subscription(traffic_used_bytes=30 * GIB)) == (None, None)


def test_a_worthless_remainder_leaves_the_recurrence_alone(settings: Settings) -> None:
    sub = _subscription(provider="wata", auto_renew_enabled=True)
    with patch("bot.infra.auto_renew.stop_provider_managed_recurrence", AsyncMock()) as stop:
        assert _switch(settings, sub) == (None, None)
    stop.assert_not_awaited()


@pytest.mark.parametrize(
    ("overrides", "limit"),
    [
        ({"end_date": datetime.now(UTC) + timedelta(days=20, hours=1)}, 12 * GIB),
        ({"topup_balance_bytes": 5 * GIB}, 5 * GIB),
        ({"regular_bonus_bytes": 3 * GIB}, 3 * GIB),
        ({"regular_unlimited_override": True}, 0),
    ],
    ids=["days left", "bought traffic", "bonus traffic", "real unlimited"],
)
def test_a_move_that_carries_something_over_still_works(
    settings: Settings, overrides: dict[str, Any], limit: int
) -> None:
    result, panel = _switch(settings, _subscription(**overrides))

    assert result == {"subscription_id": 10, "tariff_key": "traffic"}
    assert panel is not None
    assert panel["trafficLimitBytes"] == limit


def test_conversion_uses_the_quote_checked_before_stopping_renewal(settings: Settings) -> None:
    sub = _subscription(provider="wata", auto_renew_enabled=True)
    with (
        patch(
            "bot.infra.auto_renew.stop_provider_managed_recurrence", AsyncMock(return_value=True)
        ),
        patch(
            "bot.services.subscription_service_impl.tariffs.TariffMixin."
            "calculate_tariff_switch_options_with_hwid",
            AsyncMock(
                side_effect=[
                    {"mode": "period_to_traffic", "converted_gb": 1},
                    {"mode": "period_to_traffic", "converted_gb": 0},
                ]
            ),
        ) as quote,
    ):
        result, panel = _switch(settings, sub)
    quote.assert_awaited_once()
    assert result is not None and panel is not None
    assert panel["trafficLimitBytes"] == GIB


def test_bought_traffic_that_is_spent_does_not_count(settings: Settings) -> None:
    sub = _subscription(
        topup_balance_bytes=5 * GIB,
        traffic_limit_bytes=105 * GIB,
        traffic_used_bytes=105 * GIB,
    )
    assert _switch(settings, sub) == (None, None)


def test_admin_reassignment_keeps_the_traffic_grant_once(settings: Settings) -> None:
    sub = _subscription(
        tariff_key="traffic",
        topup_balance_bytes=50 * GIB,
        regular_bonus_bytes=5 * GIB,
        traffic_limit_bytes=55 * GIB,
        traffic_used_bytes=30 * GIB,
    )
    result, panel = _switch(settings, sub, mode="admin_assign")
    assert result is not None and panel is not None
    assert panel["trafficLimitBytes"] == 55 * GIB


def test_an_assignment_without_a_balance_is_exhausted_rather_than_unlimited(
    settings: Settings,
) -> None:
    result, panel = _switch(settings, _subscription(), mode="admin_assign")

    assert result is not None
    assert panel is not None
    assert panel["trafficLimitBytes"] == 1


def _refusing_service(settings: Settings) -> Any:
    service = _make_service(settings)
    cast(Any, service).switch_tariff_without_payment = AsyncMock(return_value=None)
    return service


@pytest.mark.parametrize(
    ("days", "status", "error"),
    [(0, 409, "tariff_change_grants_no_traffic"), (20, 400, "change_failed")],
)
def test_mini_app_tells_this_refusal_from_other_failures(
    settings: Settings, days: int, status: int, error: str
) -> None:
    session = AsyncMock()
    factory = MagicMock()
    factory.return_value.__aenter__ = AsyncMock(return_value=session)
    factory.return_value.__aexit__ = AsyncMock(return_value=None)
    payload = SimpleNamespace(tariff_key="traffic", mode="convert_days_to_gb")
    active = _subscription(end_date=datetime.now(UTC) + timedelta(days=days, hours=5))
    user = SimpleNamespace(is_banned=False, panel_user_uuid="panel-user")
    with (
        patch.object(billing_options, "_require_user_id", return_value=USER_ID),
        patch.object(billing_options, "_parse_model_payload", AsyncMock(return_value=payload)),
        patch.object(billing_options, "get_settings", return_value=settings),
        patch.object(billing_options, "get_session_factory", return_value=factory),
        patch.object(
            billing_options, "get_subscription_service", return_value=_refusing_service(settings)
        ),
        patch.object(billing_options.user_dal, "get_user_by_id", AsyncMock(return_value=user)),
        patch.object(
            billing_options.subscription_dal,
            "get_active_subscription_by_user_id",
            AsyncMock(return_value=active),
        ),
        patch(
            "bot.services.subscription_service_impl.tariffs.tariff_dal.get_hwid_device_value_entries",
            AsyncMock(return_value=[]),
        ),
    ):
        response: web.Response = asyncio.run(
            billing_options.tariff_change_route(cast(Any, SimpleNamespace()))
        )

    assert response.status == status
    assert json.loads(cast(bytes, response.body))["error"] == error
    session.rollback.assert_awaited_once()
    session.commit.assert_not_awaited()


@pytest.mark.parametrize(
    ("days", "text"),
    [(0, "wa_tariff_change_grants_no_traffic"), (20, "wa_tariff_change_failed")],
)
def test_bot_tells_this_refusal_from_other_failures(
    settings: Settings, days: int, text: str
) -> None:
    callback = SimpleNamespace(
        data="tariff_change:apply:traffic:g",
        from_user=SimpleNamespace(id=USER_ID),
        message=MagicMock(),
        answer=AsyncMock(),
    )
    i18n = MagicMock(spec=JsonI18n)
    i18n.gettext.side_effect = lambda _lang, key, **_kwargs: key
    active = _subscription(end_date=datetime.now(UTC) + timedelta(days=days, hours=5))
    session = AsyncMock()
    with (
        patch.object(core_topup, "require_telegram_account_id", AsyncMock(return_value=USER_ID)),
        patch.object(
            core_topup.subscription_dal,
            "get_active_subscription_by_user_id",
            AsyncMock(return_value=active),
        ),
        patch(
            "bot.services.subscription_service_impl.tariffs.tariff_dal.get_hwid_device_value_entries",
            AsyncMock(return_value=[]),
        ),
    ):
        asyncio.run(
            core_topup.tariff_change_apply_callback(
                cast(Any, callback),
                {"current_language": "en", "i18n_instance": i18n},
                settings,
                _refusing_service(settings),
                session,
            )
        )

    callback.answer.assert_awaited_once_with(text, show_alert=True)
    session.rollback.assert_awaited_once()


@pytest.mark.parametrize("language", ["ru", "en"])
def test_refusal_text_fits_a_telegram_alert(language: str) -> None:
    locales = Path(__file__).resolve().parents[2] / "locales"
    texts = json.loads((locales / f"{language}.json").read_text(encoding="utf-8"))
    assert 0 < len(texts["wa_tariff_change_grants_no_traffic"]) <= 200
