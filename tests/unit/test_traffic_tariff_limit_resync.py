"""Recomputing the cap of a traffic tariff keeps exactly the traffic that is left."""

from __future__ import annotations

import asyncio
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from backend.scripts import resync_traffic_limits
from bot.services import payment_fulfillment
from bot.services.subscription_service_impl.core import SubscriptionService
from config.settings import Settings
from db.dal.user_merge_entitlements import merge_subscription_state
from tests.unit.test_subscription_service_behavior import (
    GIB,
    _configure_persisted_panel_echo,
    _make_service,
    _make_settings,
    _tariffs_config_payload,
)

USER_ID = 42
RUNTIME = "bot.services.subscription_service_impl._runtime"


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return _make_settings(_tariffs_config_payload(), str(tmp_path))


def _subscription(**overrides: Any) -> Any:
    """Bought 50 GB, used 30, bought 50 more: 70 GB were left of a 100 GB cap."""
    values: dict[str, Any] = {
        "subscription_id": 10,
        "user_id": USER_ID,
        "panel_user_uuid": "panel-user",
        "panel_subscription_uuid": "panel-sub",
        "tariff_key": "traffic",
        "provider": "yookassa",
        "status_from_panel": "ACTIVE",
        "auto_renew_enabled": False,
        "start_date": datetime.now(UTC) - timedelta(days=30),
        "end_date": datetime(2099, 1, 1, tzinfo=UTC),
        "duration_months": 0,
        "last_notification_sent": None,
        "effective_monthly_price_rub": None,
        "tier_baseline_bytes": 0,
        "topup_balance_bytes": 70 * GIB,
        "regular_bonus_bytes": 0,
        "regular_unlimited_override": False,
        "traffic_used_bytes": 30 * GIB,
        "traffic_limit_bytes": 100 * GIB,
        "premium_baseline_bytes": 0,
        "premium_topup_balance_bytes": 0,
        "premium_topup_used_bytes": 0,
        "premium_used_bytes": 0,
        "premium_bonus_bytes": 0,
        "premium_is_limited": False,
        "premium_period_start_at": None,
        "is_throttled": False,
        "extra_hwid_devices": 0,
        "hwid_device_limit": 3,
    }
    return SimpleNamespace(**{**values, **overrides})


def _run(settings: Settings, sub: Any, method: str, *args: Any, **kwargs: Any) -> int:
    """Call the service and return the traffic cap the panel ended up with."""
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
        username="traffic-user",
        first_name="Traffic",
        last_name="User",
    )

    async def update_subscription(_session: Any, _subscription_id: int, data: Any) -> Any:
        for field, value in data.items():
            setattr(sub, field, value)
        return sub

    summary = {"active_devices": 0, "legacy_active_devices": 0, "traffic_bonus_bytes": 0}
    with (
        patch(f"{RUNTIME}.user_dal.get_user_by_id", AsyncMock(return_value=user)),
        patch(
            f"{RUNTIME}.subscription_dal.get_active_subscription_by_user_id",
            AsyncMock(return_value=sub),
        ),
        patch(
            f"{RUNTIME}.subscription_dal.get_active_subscription_by_user_id_for_update",
            AsyncMock(return_value=sub),
        ),
        patch(
            f"{RUNTIME}.subscription_dal.update_subscription",
            AsyncMock(side_effect=update_subscription),
        ),
        patch(f"{RUNTIME}.tariff_dal.sum_active_hwid_devices", AsyncMock(return_value=0)),
        patch(
            f"{RUNTIME}.tariff_dal.get_hwid_device_entitlement_summary",
            AsyncMock(return_value=summary),
        ),
        patch(
            f"{RUNTIME}.tariff_dal.get_active_flexible_traffic_limits", AsyncMock(return_value={})
        ),
        patch(f"{RUNTIME}.tariff_dal.create_traffic_topup", AsyncMock()),
    ):
        assert asyncio.run(getattr(service, method)(AsyncMock(), USER_ID, *args, **kwargs))
    limit = cast(
        int,
        cast(Any, service.panel_service).update_user_details_on_panel.await_args.args[1][
            "trafficLimitBytes"
        ],
    )
    assert sub.traffic_limit_bytes == limit
    return limit


def _sync(settings: Settings, sub: Any, **kwargs: Any) -> int:
    return _run(settings, sub, "sync_main_traffic_limit_to_panel", **kwargs)


def test_a_repeated_sync_changes_nothing(settings: Settings) -> None:
    sub = _subscription()
    assert _sync(settings, sub) == 100 * GIB
    assert _sync(settings, sub) == 100 * GIB


def test_spent_traffic_is_not_given_back(settings: Settings) -> None:
    # The first package on a fresh counter: the stored balance still says 50 GB.
    sub = _subscription(
        topup_balance_bytes=50 * GIB, traffic_used_bytes=30 * GIB, traffic_limit_bytes=50 * GIB
    )
    assert _sync(settings, sub) == 50 * GIB


def test_an_empty_balance_is_not_unlimited(settings: Settings) -> None:
    sub = _subscription(topup_balance_bytes=0, traffic_used_bytes=0, traffic_limit_bytes=0)
    assert _sync(settings, sub) == 1


@pytest.mark.parametrize("bonus", [15, -5], ids=["raised", "lowered"])
def test_a_bonus_moves_the_cap_by_its_change(settings: Settings, bonus: int) -> None:
    sub = _subscription(
        traffic_limit_bytes=110 * GIB,
        regular_bonus_bytes=(10 + bonus) * GIB,
    )
    assert _sync(settings, sub, granted_bytes=bonus * GIB) == (110 + bonus) * GIB


def test_real_unlimited_keeps_what_was_left(settings: Settings) -> None:
    sub = _subscription(traffic_used_bytes=80 * GIB, regular_unlimited_override=True)
    assert _sync(settings, sub) == 0
    assert _sync(settings, sub) == 0

    # Traffic served while unlimited is not charged to the 20 GB that were left.
    sub.traffic_used_bytes = 500 * GIB
    sub.regular_unlimited_override = False
    assert _sync(settings, sub) == 520 * GIB


@pytest.mark.parametrize(
    ("method", "args"),
    [("admin_grant_topup", (10,)), ("grant_promo_entitlements", ())],
)
def test_granted_traffic_is_added_to_the_cap(
    settings: Settings, method: str, args: tuple[Any, ...]
) -> None:
    kwargs = {} if args else {"regular_traffic_gb": 10}
    sub = _subscription(traffic_used_bytes=100 * GIB)
    assert _run(settings, sub, method, *args, **kwargs) == 110 * GIB
    assert sub.topup_balance_bytes == 80 * GIB


def test_period_tariff_still_counts_from_its_quota(settings: Settings) -> None:
    sub = _subscription(
        tariff_key="standard",
        tier_baseline_bytes=100 * GIB,
        topup_balance_bytes=20 * GIB,
        regular_bonus_bytes=5 * GIB,
        traffic_limit_bytes=120 * GIB,
    )
    assert _sync(settings, sub, granted_bytes=5 * GIB) == 125 * GIB


def test_resync_script_leaves_a_healthy_traffic_cap_alone(settings: Settings) -> None:
    service: SubscriptionService = _make_service(settings)
    with (
        patch.object(
            resync_traffic_limits.tariff_dal,
            "get_hwid_device_entitlement_summary",
            AsyncMock(return_value={}),
        ),
        patch.object(
            resync_traffic_limits, "resolve_main_traffic_baseline", AsyncMock(return_value=0)
        ),
    ):
        target = asyncio.run(
            resync_traffic_limits._target_limit(service, AsyncMock(), _subscription())
        )
    assert target == (100 * GIB, 0)


def _merge(source: Any, target: Any) -> None:
    merge_subscription_state(
        source,
        target,
        now=datetime.now(UTC),
        source_has_recurring=False,
        target_has_recurring=False,
    )


def test_merging_adds_the_other_balance_to_the_cap(settings: Settings) -> None:
    target = _subscription()
    source = _subscription(
        subscription_id=11,
        topup_balance_bytes=20 * GIB,
        traffic_used_bytes=0,
        traffic_limit_bytes=20 * GIB,
    )
    _merge(source, target)
    assert _sync(settings, target) == 120 * GIB


def test_merging_into_another_panel_user_counts_from_its_usage(settings: Settings) -> None:
    source = _subscription(
        effective_monthly_price_rub=1, topup_balance_bytes=50 * GIB, traffic_limit_bytes=50 * GIB
    )
    target = _subscription(
        subscription_id=11,
        tariff_key="standard",
        tier_baseline_bytes=100 * GIB,
        topup_balance_bytes=0,
        traffic_used_bytes=90 * GIB,
    )
    _merge(source, target)
    assert target.tariff_key == "traffic"
    assert _sync(settings, target) == 140 * GIB


def _reverse(sale_mode: str, before: dict[str, Any], packages: list[int]) -> Any:
    """Reverse a payment and return what the entitlement sync was told."""
    sub = _subscription()
    after = {
        "subscription_id": 10,
        "tariff_key": sub.tariff_key,
        "topup_balance_bytes": sub.topup_balance_bytes,
    }

    def snapshot(state: dict[str, Any]) -> str:
        user = {"user_id": USER_ID, "panel_user_uuid": "panel-user", "subscriptions": [state]}
        return json.dumps({"version": 1, "users": [user]})

    payment = SimpleNamespace(
        payment_id=77,
        user_id=USER_ID,
        status="succeeded",
        sale_mode=sale_mode,
        provider="yookassa",
        promo_code_id=None,
        fulfilled_at=None,
        fulfillment_before_snapshot=snapshot({**after, **before}),
        fulfillment_after_snapshot=snapshot(after),
    )
    topups = [
        SimpleNamespace(subscription_id=10, purchased_bytes=gb * GIB, kind="traffic_package")
        for gb in packages
    ]
    users, subscriptions = MagicMock(), MagicMock()
    users.scalars.return_value.all.return_value = [
        SimpleNamespace(user_id=USER_ID, panel_user_uuid="panel-user")
    ]
    subscriptions.scalars.return_value.all.return_value = [sub]
    session = AsyncMock()
    session.execute.side_effect = [users, subscriptions]
    sync = AsyncMock(return_value=True)
    module = payment_fulfillment
    with (
        patch.object(
            module.payment_dal, "get_payment_by_db_id_for_update", AsyncMock(return_value=payment)
        ),
        patch.object(
            module.payment_dal, "update_payment_status_by_db_id", AsyncMock(return_value=payment)
        ),
        patch.object(module, "_traffic_topups_for_payment", AsyncMock(return_value=topups)),
        patch.object(module, "_delete_payment_effect_rows", AsyncMock()),
        patch.object(
            module.subscription_dal,
            "get_active_subscription_by_user_id",
            AsyncMock(return_value=sub),
        ),
    ):
        asyncio.run(
            module.reverse_payment_fulfillment(
                session,
                payment_id=77,
                actor_admin_id=1,
                reason="Provider refund",
                restore_promo_usage=False,
                subscription_service=SimpleNamespace(sync_main_traffic_limit_to_panel=sync),
            )
        )
    assert sync.await_args is not None
    return sync.await_args.kwargs["granted_bytes"]


@pytest.mark.parametrize("sale_mode", ["topup@traffic", "traffic_package@traffic"])
def test_a_reversed_package_takes_exactly_its_size(sale_mode: str) -> None:
    assert _reverse(sale_mode, {"topup_balance_bytes": 50 * GIB}, [50]) == -50 * GIB


def test_a_reversed_tariff_change_rebuilds_the_cap() -> None:
    assert _reverse("subscription@traffic", {"tariff_key": "other"}, []) is None


def test_a_removed_package_lowers_the_cap(settings: Settings) -> None:
    sub = _subscription(topup_balance_bytes=50 * GIB)
    assert _sync(settings, sub, granted_bytes=-50 * GIB) == 50 * GIB
