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


@pytest.mark.parametrize("used", [0, 30, 50])
def test_merging_into_another_panel_user_counts_from_its_usage(
    settings: Settings, used: int
) -> None:
    source = _subscription(
        effective_monthly_price_rub=1,
        topup_balance_bytes=50 * GIB,
        traffic_limit_bytes=50 * GIB,
        traffic_used_bytes=used * GIB,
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
    assert _sync(settings, target) == (140 - used) * GIB


def test_merging_two_packages_preserves_only_their_remaining_traffic(settings: Settings) -> None:
    source = _subscription(subscription_id=11, traffic_used_bytes=90 * GIB)
    target = _subscription(traffic_used_bytes=80 * GIB)
    _merge(source, target)
    assert _sync(settings, target) == 110 * GIB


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


def _purchase(
    settings: Settings,
    sub: Any,
    method: str,
    *,
    captured: dict[str, Any] | None = None,
    **kwargs: Any,
) -> Any:
    """Pay for something on top of ``sub`` and return the subscription after it."""
    service = _make_service(settings)
    stubs = cast(Any, service)
    stubs.build_effective_panel_squad_fields = AsyncMock(return_value={})
    stubs.deactivate_panel_managed_internal_overrides = AsyncMock()
    stubs._get_or_create_panel_user_link_details = AsyncMock(
        return_value=("panel-user", "panel-sub", "short", sub is None)
    )
    stubs._send_payment_success_email = AsyncMock()
    _configure_persisted_panel_echo(
        service,
        initial={
            "uuid": "panel-user",
            "userTraffic": {"usedTrafficBytes": sub.traffic_used_bytes if sub else 0},
            "trafficLimitBytes": sub.traffic_limit_bytes if sub else 0,
        },
    )
    user = SimpleNamespace(
        user_id=USER_ID,
        telegram_id=USER_ID,
        panel_user_uuid="panel-user" if sub else None,
        email=None,
        username="traffic-user",
        first_name="Traffic",
        last_name="User",
        language_code="en",
    )
    payment = SimpleNamespace(
        payment_id=33,
        sale_mode=None,
        tariff_key=None,
        purchased_gb=None,
        purchased_hwid_devices=0,
        hwid_full_price=0,
        hwid_valid_from=None,
        hwid_valid_until=None,
        subscription_duration_months=1,
        subscription_duration_days=30,
        period_semantics="fixed_days",
        checkout_bundle_snapshot=None,
    )
    bought: dict[str, Any] = {}

    async def upsert(_session: Any, payload: dict[str, Any]) -> Any:
        bought.update(payload)
        if captured is not None and sub is not None:
            sub.__dict__.update(payload)
            return sub
        base = sub.__dict__ if sub else {"subscription_id": 10}
        return SimpleNamespace(**{**base, **payload})

    summary = {"active_devices": 0, "active_until": None}
    with (
        patch(f"{RUNTIME}.user_dal.get_user_by_id", AsyncMock(return_value=user)),
        patch(f"{RUNTIME}.payment_dal.get_payment_by_db_id", AsyncMock(return_value=payment)),
        patch(
            f"{RUNTIME}.subscription_dal.get_active_subscription_by_user_id",
            AsyncMock(return_value=sub),
        ),
        patch(
            f"{RUNTIME}.subscription_dal.get_active_subscription_by_user_id_for_update",
            AsyncMock(return_value=sub),
        ),
        patch(f"{RUNTIME}.subscription_dal.deactivate_other_active_subscriptions", AsyncMock()),
        patch(f"{RUNTIME}.subscription_dal.upsert_subscription", AsyncMock(side_effect=upsert)),
        patch(f"{RUNTIME}.tariff_dal.sum_active_hwid_devices", AsyncMock(return_value=0)),
        patch(
            f"{RUNTIME}.tariff_dal.get_hwid_device_entitlement_summary",
            AsyncMock(return_value=summary),
        ),
        patch(
            f"{RUNTIME}.tariff_dal.get_active_flexible_traffic_limits", AsyncMock(return_value={})
        ),
        patch(f"{RUNTIME}.tariff_dal.create_traffic_topup", AsyncMock()),
        patch(f"{RUNTIME}.tariff_dal.clear_period_warnings", AsyncMock()),
        patch(
            "bot.services.subscription_service_impl.traffic.record_subscription_panel_activity",
            AsyncMock(),
        ),
        patch(
            "bot.services.subscription_service_impl.lifecycle_activation"
            ".record_subscription_panel_activity",
            AsyncMock(),
        ),
    ):
        result = asyncio.run(
            getattr(service, method)(
                session=AsyncMock(),
                user_id=USER_ID,
                payment_amount=400,
                payment_db_id=33,
                provider="qa",
                **kwargs,
            )
        )
    assert result is not None
    if captured is not None:
        captured["payload"] = dict(bought)
        captured["create_options"] = stubs._get_or_create_panel_user_link_details.await_args.kwargs[
            "create_options"
        ]
        captured["squad_kwargs"] = stubs.build_effective_panel_squad_fields.await_args.kwargs
    base = sub.__dict__ if sub else {"subscription_id": 10}
    return SimpleNamespace(**{**base, **bought})


def _buy_package(settings: Settings, sub: Any) -> Any:
    return _purchase(
        settings,
        sub,
        "_activate_traffic_package",
        traffic_gb=50,
        tariff_key="traffic",
        sale_mode="traffic_package",
    )


@pytest.mark.parametrize("bonus", [0, 5])
def test_a_package_bought_while_unlimited_keeps_the_older_traffic(
    settings: Settings, bonus: int
) -> None:
    # 20 GB of packages are left, plus the bonus.
    sub = _subscription(
        traffic_used_bytes=80 * GIB,
        traffic_limit_bytes=(100 + bonus) * GIB,
        regular_bonus_bytes=bonus * GIB,
        regular_unlimited_override=True,
    )
    assert _sync(settings, sub) == 0

    sub = _buy_package(settings, sub)
    assert sub.traffic_limit_bytes == 0
    assert sub.topup_balance_bytes == (70 + bonus) * GIB

    sub.regular_unlimited_override = False
    assert _sync(settings, sub) == (150 + bonus) * GIB


def test_paid_topups_of_an_unlimited_period_move_to_the_traffic_tariff(
    settings: Settings,
) -> None:
    sub = _subscription(
        tariff_key="standard",
        provider="trial",
        tier_baseline_bytes=100 * GIB,
        topup_balance_bytes=20 * GIB,
        regular_bonus_bytes=5 * GIB,
        traffic_limit_bytes=0,
        regular_unlimited_override=True,
    )
    assert _buy_package(settings, sub).topup_balance_bytes == 75 * GIB


@pytest.mark.parametrize("unlimited", [False, True])
def test_moving_to_a_period_counts_the_bonus_once(settings: Settings, unlimited: bool) -> None:
    sub = _subscription(
        topup_balance_bytes=20 * GIB,
        regular_bonus_bytes=5 * GIB,
        traffic_used_bytes=80 * GIB,
        traffic_limit_bytes=0 if unlimited else 105 * GIB,
        regular_unlimited_override=unlimited,
    )
    period = _purchase(
        settings, sub, "activate_subscription", months=1, sale_mode="subscription@standard"
    )

    assert period.topup_balance_bytes == 20 * GIB
    assert period.regular_bonus_bytes == 5 * GIB
    assert period.traffic_limit_bytes == (0 if unlimited else 125 * GIB)


@pytest.mark.parametrize(
    ("premium_state", "expected_limited", "expected_squads"),
    [
        (
            (20 * GIB, 5 * GIB, 5 * GIB, 2 * GIB, False, False),
            False,
            ["traffic-squad", "premium-squad"],
        ),
        ((0, 10 * GIB, 10 * GIB, 0, False, True), True, ["traffic-squad"]),
        ((0, 10 * GIB, 10 * GIB, 0, True, False), False, ["traffic-squad", "premium-squad"]),
        (None, True, ["traffic-squad"]),
    ],
)
def test_traffic_package_preserves_premium_state_and_squad_limit(
    tmp_path: Path,
    premium_state: tuple[int, int, int, int, bool, bool] | None,
    expected_limited: bool,
    expected_squads: list[str],
) -> None:
    cfg = _tariffs_config_payload()
    cfg["tariffs"][1].update(
        premium_squad_uuids=["premium-squad"], premium_monthly_gb=0, premium_unlimited=False
    )
    cfg["tariffs"][0].update(squad_uuids=["previous-squad"])
    active_sub = None
    if premium_state is not None:
        bal, t_used, used, bonus, unl, lim = premium_state
        active_sub = _subscription(
            tariff_key="standard",
            premium_topup_balance_bytes=bal,
            premium_topup_used_bytes=t_used,
            premium_used_bytes=used,
            premium_bonus_bytes=bonus,
            premium_unlimited_override=unl,
            premium_is_limited=lim,
            premium_period_start_at=datetime(2026, 1, 1, tzinfo=UTC),
        )
    captured: dict[str, Any] = {}
    _purchase(
        _make_settings(cfg, str(tmp_path)),
        active_sub,
        "_activate_traffic_package",
        captured=captured,
        traffic_gb=50,
        tariff_key="traffic",
        sale_mode="traffic",
    )

    payload = captured["payload"]
    assert payload["premium_is_limited"] is expected_limited
    for field in (
        "premium_topup_balance_bytes",
        "premium_topup_used_bytes",
        "premium_used_bytes",
        "premium_bonus_bytes",
    ):
        assert payload[field] == getattr(active_sub, field, 0)
    assert payload["premium_unlimited_override"] is bool(
        getattr(active_sub, "premium_unlimited_override", False)
    )
    assert payload["premium_period_start_at"] == getattr(
        active_sub, "premium_period_start_at", None
    )
    assert captured["create_options"].include_premium is (not expected_limited)
    assert captured["create_options"].specific_squad_uuids == tuple(expected_squads)
    squad_kwargs = captured["squad_kwargs"]
    assert squad_kwargs["include_premium"] is (not expected_limited)
    assert squad_kwargs["managed_internal_squads"] == expected_squads
    assert "premium-squad" in squad_kwargs["override_detection_managed_internal_squads"]
    if premium_state is not None:
        assert "previous-squad" in squad_kwargs["override_detection_managed_internal_squads"]


def test_period_unlimited_stays_uncapped_with_purchased_and_granted_bytes(
    settings: Settings,
) -> None:
    service = _make_service(settings)
    assert (
        service._compute_main_traffic_limit_bytes(
            tier_baseline_bytes=0,
            topup_balance_bytes=20 * GIB,
            regular_bonus_bytes=10 * GIB,
            regular_unlimited_override=False,
            traffic_used_bytes=70 * GIB,
            hwid_device_bonus_bytes=5 * GIB,
        )
        == 0
    )
