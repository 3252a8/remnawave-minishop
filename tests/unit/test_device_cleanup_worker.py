import asyncio
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from bot.services.device_cleanup_worker import DeviceCleanupWorker, stale_hwid

NOW = datetime(2026, 11, 29, tzinfo=UTC)
CUTOFF = NOW - timedelta(days=30)


@pytest.mark.parametrize(
    ("data", "expected"),
    [
        ({"hwid": "old", "updatedAt": "2026-01-01T00:00:00Z"}, "old"),
        ({"hwid": "unknown", "createdAt": "2026-01-01T00:00:00Z"}, None),
        ({"hwid": "boundary", "updatedAt": CUTOFF}, None),
        ({"hwid": "old", "updatedAt": CUTOFF - timedelta(microseconds=1)}, "old"),
        ({"hwid": "recent", "updatedAt": CUTOFF + timedelta(seconds=1)}, None),
        ({"hwid": "refreshed", "updatedAt": NOW, "createdAt": "2025-01-01"}, None),
        ({"hwid": "invalid", "updatedAt": "unknown", "createdAt": "2020-01-01"}, None),
        ({"hwid": "unknown"}, None),
        ({"hwid": 123, "updatedAt": "2020-01-01"}, None),
        ({"updatedAt": "2020-01-01"}, None),
    ],
)
def test_cleanup_requires_reliable_stale_registration(data, expected):
    assert stale_hwid(data, CUTOFF) == expected


@pytest.mark.parametrize(
    ("consent", "active", "status", "limit", "disconnect"),
    [
        (False, True, "ACTIVE", 3, False),
        (True, False, "ACTIVE", 3, False),
        (True, True, "DISABLED", 3, False),
        (True, True, "ACTIVE", 0, False),
        (True, True, "ACTIVE", 3, True),
    ],
)
def test_clean_rechecks_consent_subscription_limit_and_fresh_registration(
    consent, active, status, limit, disconnect
):
    session = AsyncMock()
    session.scalar.return_value = SimpleNamespace(last_connected_at=NOW) if active else None
    panel = AsyncMock()
    panel.get_user_by_uuid.return_value = {
        "hwidDeviceLimit": limit,
        "status": status,
        "userTraffic": {"onlineAt": NOW},
    }
    panel.get_user_devices.return_value = [
        {"hwid": "old", "updatedAt": "2020-01-01"},
        {"hwid": "renewed", "updatedAt": NOW},
    ]
    user = SimpleNamespace(inactive_device_cleanup=consent, is_banned=False, panel_user_uuid="17")
    worker = DeviceCleanupWorker(MagicMock(), MagicMock(), panel)
    with (
        patch(
            "bot.services.device_cleanup_worker.user_dal.lock_user_by_id",
            AsyncMock(return_value=user),
        ),
        patch(
            "bot.services.device_cleanup_worker.message_log_dal.create_message_log_no_commit",
            AsyncMock(),
        ) as audit,
        patch("bot.services.device_cleanup_worker.invalidate_webapp_user_caches", AsyncMock()),
    ):
        asyncio.run(worker.clean(session, 9, "17", {"old", "renewed"}, CUTOFF))
        if disconnect:
            panel.disconnect_device.assert_awaited_once_with("17", "old")
            audit.assert_awaited_once()
        else:
            panel.disconnect_device.assert_not_awaited()


@pytest.mark.parametrize(
    ("latest", "keep"),
    [
        (None, True),
        ([], True),
        ([{"hwid": "second", "updatedAt": NOW}], True),
        ([{"hwid": "second", "createdAt": "2020-01-01"}], True),
        ([{"hwid": "second", "updatedAt": "2020-01-01"}], False),
    ],
)
def test_cleanup_rechecks_each_device_even_when_account_vpn_activity_is_unknown(latest, keep):
    session, panel = AsyncMock(), AsyncMock()
    session.scalar.return_value = SimpleNamespace(last_connected_at=None)
    panel.get_user_by_uuid.return_value = {"hwidDeviceLimit": 3, "status": "ACTIVE"}
    panel.get_user_devices.side_effect = [
        [{"hwid": name, "updatedAt": "2020-01-01"} for name in ("first", "second")],
        latest,
    ]
    user = SimpleNamespace(inactive_device_cleanup=True, is_banned=False, panel_user_uuid="17")
    with (
        patch(
            "bot.services.device_cleanup_worker.user_dal.lock_user_by_id",
            AsyncMock(return_value=user),
        ),
        patch(
            "bot.services.device_cleanup_worker.message_log_dal.create_message_log_no_commit",
            new_callable=AsyncMock,
        ) as audit,
        patch(
            "bot.services.device_cleanup_worker.invalidate_webapp_user_caches",
            new_callable=AsyncMock,
        ),
    ):
        asyncio.run(
            DeviceCleanupWorker(MagicMock(), MagicMock(), panel).clean(
                session, 9, "17", {"first", "second"}, CUTOFF
            )
        )
    expected = ["first"] if keep else ["first", "second"]
    assert [call.args for call in panel.disconnect_device.await_args_list] == [
        ("17", hwid) for hwid in expected
    ]
    assert audit.await_count == len(expected)
    session.commit.assert_awaited_once()


def test_bounded_inventory_skips_full_panel_pages():
    import asyncio

    from bot.services.device_platform_audiences import visit_device_inventory

    panel = AsyncMock()
    panel.get_user_devices.return_value = []
    owners = {str(i): {i} for i in range(1, 100)}
    owners["uuid"] = {100}
    asyncio.run(visit_device_inventory(panel, owners, lambda *_: None, allow_bulk=False))
    assert panel.get_user_devices.await_count == 100
    panel.get_all_panel_users.assert_not_awaited()
    panel.get_hwid_devices_page.assert_not_awaited()
