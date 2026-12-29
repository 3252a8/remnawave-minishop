"""A purchase after the subscription has ended starts from the tariffs' own offer."""

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from typing import Any, cast
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, patch

import bot.app.web.subscription_webapp  # noqa: F401
from bot.app.web.webapp import serializers
from config.settings import Settings
from db.dal import subscription_dal

GB = 1024**3
PLANS = [{"tariff_key": "standard"}, {"tariff_key": "lite"}]


class _Stop(Exception):
    """Ends the payload right after the plans are priced."""


def _sub(*, ended: bool) -> SimpleNamespace:
    """The customer of "lite" who had 500 GB instead of the usual 350."""
    return SimpleNamespace(
        subscription_id=7,
        tariff_key="lite",
        provider="yookassa",
        status_from_panel="EXPIRED" if ended else "ACTIVE",
        end_date=datetime.now(UTC) + timedelta(days=-3 if ended else 3),
        duration_days=30,
        tier_baseline_bytes=500 * GB,
    )


class EndedSubscriptionCheckoutTests(IsolatedAsyncioTestCase):
    async def _priced_for(self, *, ended: bool, fresh: bool) -> dict[str, Any]:
        """What the add-ons are priced for, and which tariffs the customer is offered."""
        sub = _sub(ended=ended)
        # Only the panel, asked by a fresh request, describes an ended subscription.
        details = None if ended and not fresh else {"end_date": sub.end_date}
        attach = AsyncMock(side_effect=_Stop)
        welcome = AsyncMock(return_value=(0, None))
        user = SimpleNamespace(
            user_id=42, is_banned=False, panel_user_uuid="panel-user", language_code="ru"
        )
        session = AsyncMock()
        factory = AsyncMock()
        factory.__aenter__.return_value = session
        factory.__aexit__.return_value = False
        service = AsyncMock()
        service.get_active_subscription_details.return_value = details

        async def current_subscription(*args: object) -> SimpleNamespace | None:
            # A refresh can change the active row. Do not select it for checkout
            # until the panel has reconciled the subscription.
            if fresh:
                service.get_active_subscription_details.assert_awaited_once()
            return None if ended else sub

        partner = AsyncMock()
        settings = SimpleNamespace(
            referral_settings=None,
            support_settings=SimpleNamespace(tickets_enabled=False),
            SUBSCRIPTION_MINI_APP_URL="",
            PARTNER_PROGRAM_ENABLED=False,
            TRIAL_ENABLED=False,
            DEFAULT_LANGUAGE="ru",
        )
        values = {
            "get_settings": settings,
            "get_session_factory": lambda: factory,
            "get_subscription_service": service,
            "get_referral_service": None,
            "get_bot_username": "",
            "_get_cached_webapp_settings": {
                "subscription_options": None,
                "stars_subscription_options": None,
                "traffic_packages": None,
                "stars_traffic_packages": None,
            },
            "PartnerProgramService": partner,
            "UserBalanceService": AsyncMock(),
            "_build_webapp_referral_link": None,
            "invitation_link_prefix": "",
            "visible_referral_links": (None, None),
            "renewal_provider": None,
            "subscription_purchase_description_text": "",
            "request_tariff_access_code": None,
        }
        awaited = {
            "_refresh_pending_promo_payment": None,
            "_suggested_checkout_promo": None,
            "auto_renew_chargeable": False,
            "partner_promo_exhausted": False,
            "_attach_hwid_renewal_quotes_to_plans": None,
        }
        patches: list[Any] = [
            patch.object(serializers, name, return_value=v) for name, v in values.items()
        ]
        patches += [
            patch.object(serializers, name, AsyncMock(return_value=v))
            for name, v in awaited.items()
        ]
        patches += [
            patch.object(serializers.user_dal, "get_user_by_id", AsyncMock(return_value=user)),
            patch.object(serializers.user_dal, "ensure_referral_code", AsyncMock()),
            patch.object(
                serializers.payment_dal,
                "get_latest_resumable_promo_payment",
                AsyncMock(return_value=None),
            ),
            patch.object(
                subscription_dal,
                "get_active_subscription_by_user_id",
                AsyncMock(side_effect=current_subscription),
            ),
            patch.object(
                subscription_dal, "get_latest_subscription_by_user_id", AsyncMock(return_value=sub)
            ),
            patch.object(subscription_dal, "ensure_install_share_token", AsyncMock()),
            patch.object(serializers, "resolve_referral_welcome_state", welcome),
            patch.object(serializers, "attach_checkout_pricing_context_to_plans", attach),
        ]
        serialize = patch.object(serializers, "_serialize_plans", return_value=PLANS)
        for item in patches:
            item.start()
            self.addCleanup(item.stop)
        with serialize as plans, self.assertRaises(_Stop):
            await serializers._build_user_payload(
                cast(Any, SimpleNamespace(query={"fresh": "1"} if fresh else {})), 42
            )
        assert attach.await_args is not None
        assert welcome.await_args is not None
        profile = attach.await_args.kwargs["profile"]
        details_profile = service.get_active_subscription_details.await_args.kwargs["profile"]
        self.assertIs(details_profile, None if fresh else profile)
        self.assertIs(profile.user, user)
        return {
            "sub": attach.await_args.kwargs["local_sub"],
            "assigned": plans.call_args.kwargs["assigned_tariff_key"],
            "has_subscription": welcome.await_args.kwargs["has_subscription"],
        }

    async def test_an_ended_subscription_prices_no_addons(self) -> None:
        for fresh in (False, True):
            with self.subTest(fresh=fresh):
                priced = await self._priced_for(ended=True, fresh=fresh)
                # Neither its limits nor its tariff bind the next purchase.
                self.assertIsNone(priced["sub"])
                # A hidden tariff of the customer stays in the list.
                self.assertEqual(priced["assigned"], "lite")
                self.assertIs(priced["has_subscription"], True)

    async def test_an_active_subscription_still_prices_its_addons(self) -> None:
        for fresh in (False, True):
            with self.subTest(fresh=fresh):
                priced = await self._priced_for(ended=False, fresh=fresh)
                self.assertEqual(priced["sub"].subscription_id, 7)

    def test_both_kinds_of_request_name_the_last_paid_period(self) -> None:
        settings = Settings(
            _env_file=None, BOT_TOKEN="token", POSTGRES_USER="u", POSTGRES_PASSWORD="p"
        )
        sub = _sub(ended=True)
        panel = {"end_date": sub.end_date, "status_from_panel": "EXPIRED"}
        stored = serializers._serialize_subscription(settings, None, sub, "ru", last_sub=sub)
        fresh = serializers._serialize_subscription(settings, panel, None, "ru", last_sub=sub)
        for payload in (stored, fresh):
            self.assertIs(payload["active"], False)
            self.assertEqual(payload["last_paid_tariff_key"], "lite")
            self.assertEqual(payload["last_paid_duration_days"], 30)

    def test_an_ended_trial_with_a_stored_duration_is_not_a_paid_period(self) -> None:
        settings = Settings(
            _env_file=None, BOT_TOKEN="token", POSTGRES_USER="u", POSTGRES_PASSWORD="p"
        )
        sub = _sub(ended=True)
        sub.provider = "trial"
        for status in (None, "EXPIRED", "TRIAL"):
            panel = {"end_date": sub.end_date, "status_from_panel": status} if status else None
            payload = serializers._serialize_subscription(
                settings, panel, None if panel else sub, "ru", last_sub=sub
            )
            self.assertIsNone(payload["last_paid_tariff_key"])
            self.assertIsNone(payload["last_paid_duration_days"])
            self.assertIsNone(payload["trial_days_strategy"])

    async def test_without_a_panel_account_there_is_no_subscription(self) -> None:
        session = AsyncMock()
        found = await subscription_dal.get_active_and_last_subscriptions(session, 42, None)
        self.assertEqual(found, (None, None))
        session.execute.assert_not_awaited()
