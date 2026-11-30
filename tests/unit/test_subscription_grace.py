import asyncio
import json
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

import pytest

from bot.app.web.admin_settings_manifest import coerce_value, get_field_by_key
from bot.app.web.webapp.serializers import _serialize_subscription
from bot.services import subscription_grace as grace
from config.settings import Settings


@pytest.mark.parametrize("manual", [None, "manual"])
def test_restricted_access_preserves_dates_and_releases_squad(manual):
    now = datetime.now(UTC)
    paid = now - timedelta(hours=1)
    user = SimpleNamespace(is_banned=False, suspended_subscription_id=None, panel_user_uuid="17")
    sub = SimpleNamespace(
        subscription_id=8,
        panel_user_uuid="17",
        end_date=paid,
        grace_until=None,
        grace_applied_at=None,
        grace_finished_at=None,
        suspended_at=None,
        auto_renew_enabled=False,
        tariff_managed_external_uuid="tariff",
    )
    service = Mock()
    service.settings.parsed_user_external_squad_uuid = "global"
    service._managed_panel_squad_uuids_for_subscription.return_value = (["paid-internal"], "tariff")
    service._subscription_billing_model.return_value = "period"
    service.capture_panel_squad_overrides = AsyncMock()
    service._confirmed_panel_entitlement = AsyncMock(return_value=True)
    service._panel_entitlement_mismatches.return_value = []
    service.panel_service = panel = AsyncMock()
    panel.get_user_by_uuid.return_value = {"status": "EXPIRED", "expireAt": paid.isoformat()}
    session = AsyncMock()

    async def scenario():
        with (
            patch.object(grace.user_dal, "lock_user_by_id", AsyncMock(return_value=user)),
            patch.object(
                grace.subscription_dal,
                "get_subscription_by_id_for_update",
                AsyncMock(return_value=sub),
            ),
            patch.object(
                grace.subscription_dal,
                "get_latest_subscription_by_user_id",
                AsyncMock(return_value=sub),
            ),
            patch.object(
                grace.override_dal,
                "get_active_external_override",
                AsyncMock(return_value=SimpleNamespace(squad_uuid=manual) if manual else None),
            ),
        ):
            await grace._reconcile_one(session, service, 8, 1, now, 2, "restricted", "profile")
            assert sub.end_date == paid
            assert grace.visible_grace_until(sub, now) == paid + timedelta(days=2)
            fields = panel.update_user_details_on_panel.await_args.args[1]
            assert fields["activeInternalSquads"] == ["restricted"]
            assert fields["externalSquadUuid"] == (manual or "profile")
            assert fields["expireAt"] == (paid + timedelta(days=2)).isoformat()
            panel.get_user_by_uuid.return_value = fields | {"status": "ACTIVE"}
            await grace._reconcile_one(session, service, 8, 1, now, 2, "restricted", "profile")
            assert panel.update_user_details_on_panel.await_count == 1
            await grace._reconcile_one(
                session, service, 8, 1, now + timedelta(days=3), 2, "restricted", "profile"
            )
            fields = panel.update_user_details_on_panel.await_args.args[1]
            assert fields["activeInternalSquads"] == []
            assert fields["externalSquadUuid"] == (manual or "global")
            assert fields["expireAt"] == paid.isoformat()
            assert not grace.visible_grace_until(sub, now)
            assert panel.drop_user_connections.await_count == 2

    asyncio.run(scenario())


def test_grace_banner_settings_reach_grace_view_and_reject_invalid_colours():
    field = get_field_by_key("SUBSCRIPTION_GRACE_APPEARANCE_JSON")
    assert field is not None
    raw = coerce_value(field, '{"tone":"info","color":"#556699","icon":"🌙"}')
    with pytest.raises(ValueError):
        coerce_value(field, '{"color":"url(bad)"}')
    now = datetime.now(UTC)
    sub = SimpleNamespace(
        end_date=now - timedelta(days=1),
        grace_until=now + timedelta(days=2),
        grace_applied_at=now - timedelta(days=1),
    )
    payload = _serialize_subscription(
        SimpleNamespace(SUBSCRIPTION_GRACE_APPEARANCE_JSON=raw), None, sub, "en"
    )
    assert json.loads(payload["grace_banner_appearance"]) == {
        "tone": "info",
        "color": "#556699",
        "icon": "🌙",
    }


@pytest.mark.parametrize(
    ("legacy_days", "enabled", "expected_enabled", "expected_days"),
    [(0, None, False, 3), (7, None, True, 7), (7, False, False, 7), (0, True, True, 3)],
)
def test_grace_switch_preserves_legacy_settings_and_saved_duration(
    monkeypatch, legacy_days, enabled, expected_enabled, expected_days
):
    monkeypatch.setenv("SUBSCRIPTION_GRACE_DAYS", str(legacy_days))
    if enabled is None:
        monkeypatch.delenv("SUBSCRIPTION_GRACE_ENABLED", raising=False)
    else:
        monkeypatch.setenv("SUBSCRIPTION_GRACE_ENABLED", str(enabled))
    settings = Settings(_env_file=None)
    assert settings.SUBSCRIPTION_GRACE_ENABLED is expected_enabled
    assert settings.subscription_grace_duration == expected_days
    settings.SUBSCRIPTION_GRACE_DAYS = 12
    assert settings.SUBSCRIPTION_GRACE_ENABLED is expected_enabled
    settings.SUBSCRIPTION_GRACE_ENABLED = not expected_enabled
    assert settings.subscription_grace_duration == 12
