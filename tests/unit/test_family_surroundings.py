"""What the rest of the shop says and allows to a person who uses somebody else's subscription."""

from datetime import date
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, patch

from bot.app.web.webapp import billing_tariff_access
from bot.app.web.webapp.serializers_subscription import serialize_inactive_subscription
from bot.handlers.user.subscription import core_common
from bot.services import tariff_worker_premium_usage as premium_usage
from bot.services.family_notifications import FamilyNotifications
from bot.services.subscription_gifts import activation_conflict


def _sub(provider: str, **fields: object) -> SimpleNamespace:
    return SimpleNamespace(
        provider=provider, tariff_key="hidden", auto_renew_enabled=False, **fields
    )


class FamilySurroundingsTests(IsolatedAsyncioTestCase):
    async def _told(self, reason: str) -> list[tuple[int, str]]:
        notices = FamilyNotifications(SimpleNamespace())
        with patch.object(notices, "_notify", AsyncMock()) as notify:
            await notices.on_access_ended(
                "family.access_ended",
                {"membership_id": 1, "owner_id": 10, "member_id": 20, "reason": reason},
            )
        return [(call.args[0], call.args[1]) for call in notify.await_args_list]

    async def test_everyone_hears_only_what_they_did_not_do(self) -> None:
        self.assertEqual(await self._told("closed_by_owner"), [(20, "family_ended_closed")])
        self.assertEqual(await self._told("left"), [(10, "family_member_left")])
        self.assertEqual(await self._told("own_subscription"), [(10, "family_member_left")])
        self.assertEqual(
            await self._told("closed_by_admin"),
            [(20, "family_ended_closed_unnamed"), (10, "family_closed_by_admin")],
        )
        self.assertEqual(await self._told("account_merged"), [])

    def test_a_gift_replaces_shared_access(self) -> None:
        payment = SimpleNamespace(tariff_key="basic", subscription_terms_snapshot=None)
        self.assertEqual(activation_conflict(SimpleNamespace(), payment, _sub("family")), "")
        self.assertEqual(
            activation_conflict(SimpleNamespace(), payment, _sub("platega")),
            "gift_tariff_conflict",
        )

    async def test_the_owners_hidden_plan_is_not_sold_to_the_person(self) -> None:
        for provider, expected in (("family", None), ("platega", "hidden")):
            active = AsyncMock(return_value=_sub(provider))
            with patch.object(
                core_common.subscription_dal, "get_active_subscription_by_user_id", active
            ):
                self.assertEqual(await core_common._assigned_tariff_key(AsyncMock(), 20), expected)
            config = SimpleNamespace(
                require=lambda key: (_ for _ in ()).throw(KeyError(key)),
                require_for_user=lambda _key, assigned, _code: assigned or None,
            )
            with patch.object(
                billing_tariff_access.subscription_dal,
                "get_active_subscription_by_user_id",
                active,
            ):
                self.assertEqual(
                    await billing_tariff_access.require_user_available_tariff(
                        AsyncMock(), config, user_id=20, tariff_key="hidden"
                    ),
                    expected,
                )

    def test_an_ended_subscription_still_tells_whose_it_was(self) -> None:
        ended = _sub("family", end_date=None, status_from_panel="EXPIRED")
        self.assertEqual(
            serialize_inactive_subscription(ended, remaining_text="")["provider"], "family"
        )

    async def test_a_deleted_profile_does_not_stop_the_owners_premium_count(self) -> None:
        totals = {"by_uuid": {}, "by_username": {"mom": 7}, "by_uuid_username": {}}
        day = date(2026, 1, 1)
        for lookup, expected in (
            ({"ok": False, "not_found": True}, (0, True)),
            # A failed request says nothing about the traffic.
            ({"ok": False, "not_found": False}, None),
        ):
            worker = premium_usage.TariffWorkerPremiumUsageMixin()
            worker.panel_service = AsyncMock()
            worker.panel_service.get_user_by_uuid.return_value = None
            worker.panel_service.get_user_by_uuid_lookup.return_value = lookup
            snapshot = AsyncMock(return_value=SimpleNamespace(totals=totals, complete=True))
            with patch.object(worker, "_premium_usage_snapshot_for_nodes", snapshot):
                self.assertEqual(
                    await worker._shared_profile_usage(["node"], "gone", day, day), expected
                )
