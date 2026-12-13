import json
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from pydantic import ValidationError
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from bot.app.web import home_banners as banners
from bot.services import checkout_promos
from bot.services import home_banner_actions as actions
from bot.services.home_banner_actions import CheckoutPromoOffer
from db.home_banner_model import HomeBanner


class _Tariff:
    """Just the parts of a period tariff the banner offer reads."""

    def __init__(self, key: str, days: dict[int, int], *, enabled: bool = True) -> None:
        self.key = key
        self.billing_model = "period"
        self.enabled = enabled
        self.enabled_periods = list(days)
        self._days = days

    def period_price(self, period: int, currency: str = "rub") -> float | None:
        return 100.0 * period if currency == "rub" else None

    def period_duration_days(self, period: int) -> int:
        return self._days[period]


class _Tariffs:
    def __init__(self, *tariffs: _Tariff, default: str) -> None:
        self.tariffs = list(tariffs)
        self.default_tariff = default

    def available_tariffs_for_user(self, assigned: str | None, access_code: str | None = None):
        return [tariff for tariff in self.tariffs if tariff.enabled or tariff.key == assigned]


def _settings(tariffs: _Tariffs | None) -> SimpleNamespace:
    return SimpleNamespace(
        tariffs_config=tariffs,
        traffic_sale_mode=False,
        MIGRATION_REMNASHOP_PROMO_CODE_COMPAT_ENABLED=False,
    )


def _promo(**fields) -> SimpleNamespace:
    return SimpleNamespace(
        code="START30",
        discount_percent=30,
        applies_to="subscription",
        user_id=None,
        owner_plugin_id=None,
        archived_at=None,
        **fields,
    )


STANDARD = _Tariff("standard", {1: 30, 3: 90, 6: 180})
PRO = _Tariff("pro", {1: 30, 12: 365})


class CheckoutPromoOfferTests(IsolatedAsyncioTestCase):
    async def _offer(
        self, promo, tariffs, assigned="standard", allowed=True, *, traffic_only=False
    ):
        allow = AsyncMock(return_value=allowed)
        settings = _settings(tariffs)
        settings.traffic_sale_mode = traffic_only
        with (
            patch.object(actions, "usable_checkout_promo", AsyncMock(return_value=promo)),
            patch.object(actions, "subscription_checkout_promo_allowed", allow),
            patch.object(actions, "default_currency_key_for_settings", return_value="rub"),
        ):
            offer = await actions.checkout_promo_offer(
                MagicMock(),
                settings,
                user_id=7,
                promo_code="start30",
                assigned_tariff_key=assigned,
            )
        return offer, allow

    async def test_exact_term_opens_that_period_of_the_customers_tariff(self):
        offer, allow = await self._offer(
            _promo(exact_subscription_days=30), _Tariffs(STANDARD, PRO, default="pro")
        )
        assert offer == CheckoutPromoOffer("START30", "standard:period:1")
        checked = allow.await_args.kwargs
        assert (checked["user_id"], checked["tariff_key"], checked["duration_days"]) == (
            7,
            "standard",
            30,
        )
        assert checked["months"] == 1

    async def test_minimum_term_opens_the_shortest_period_that_meets_it(self):
        offer, _ = await self._offer(
            _promo(min_subscription_days=60), _Tariffs(STANDARD, default="standard")
        )
        assert offer == CheckoutPromoOffer("START30", "standard:period:3")

    async def test_code_without_period_conditions_opens_the_checked_tariff(self):
        offer, allow = await self._offer(
            _promo(), _Tariffs(STANDARD, PRO, default="standard"), assigned="pro"
        )
        assert offer == CheckoutPromoOffer("START30", "pro:period:1")
        assert allow.await_args.kwargs["tariff_key"] == "pro"
        assert allow.await_args.kwargs["months"] == 1

    async def test_code_of_another_tariff_opens_that_tariff(self):
        offer, _ = await self._offer(
            _promo(subscription_tariff_key="pro"), _Tariffs(STANDARD, PRO, default="standard")
        )
        assert offer == CheckoutPromoOffer("START30", "pro:period:1")

    async def test_no_offer_without_a_matching_period_code_or_permission(self):
        tariffs = _Tariffs(STANDARD, default="standard")
        assert (await self._offer(_promo(exact_subscription_days=14), tariffs))[0] is None
        assert (await self._offer(None, tariffs))[0] is None
        assert (await self._offer(_promo(), tariffs, allowed=False))[0] is None

    async def test_customer_without_subscription_gets_the_default_tariff(self):
        offer, _ = await self._offer(
            _promo(exact_subscription_days=365), _Tariffs(STANDARD, PRO, default="pro"), None
        )
        assert offer == CheckoutPromoOffer("START30", "pro:period:12")

    async def test_without_tariffs_only_codes_for_any_period_are_offered(self):
        assert (await self._offer(_promo(exact_subscription_days=30), None))[0] is None
        assert (await self._offer(_promo(), None, traffic_only=True))[0] is None
        offer, allow = await self._offer(_promo(), None)
        assert offer == CheckoutPromoOffer("START30", None)
        assert allow.await_args.kwargs["duration_days"] is None

    async def test_assigned_traffic_tariff_does_not_open_the_default_subscription_tariff(self):
        traffic = _Tariff("traffic", {})
        traffic.billing_model = "traffic"
        offer, allow = await self._offer(
            _promo(), _Tariffs(STANDARD, traffic, default="standard"), assigned="traffic"
        )
        assert offer is None
        allow.assert_not_awaited()


class BannerPromoProblemTests(IsolatedAsyncioTestCase):
    async def _problem(self, promo):
        with patch.object(
            actions.promo_code_dal, "get_promo_code_by_code", AsyncMock(return_value=promo)
        ):
            return await actions.banner_promo_problem(MagicMock(), _settings(None), "START30")

    async def test_only_shared_checkout_codes_can_be_offered(self):
        assert await self._problem(_promo()) is None
        assert await self._problem(None) == "not_found"
        archived = _promo()
        archived.archived_at = datetime.now(UTC)
        assert await self._problem(archived) == "not_found"

    async def test_personal_plugin_and_instant_codes_are_refused(self):
        personal = _promo()
        personal.user_id = 5
        assert await self._problem(personal) == "personal"
        plugin = _promo()
        plugin.owner_plugin_id = "wheel"
        assert await self._problem(plugin) == "plugin"
        instant = _promo(bonus_days=7)
        instant.discount_percent = None
        assert await self._problem(instant) == "not_checkout"
        traffic = _promo()
        traffic.applies_to = "traffic"
        assert await self._problem(traffic) == "not_checkout"


class SubscriptionCheckoutPromoAllowedTests(IsolatedAsyncioTestCase):
    async def test_offer_checks_do_not_count_a_typed_code_attempt(self):
        settings = SimpleNamespace(
            PARTNER_PROGRAM_ENABLED=False,
            PROMO_DURATION_MULTIPLIER_MAX=3,
            PROMO_TRAFFIC_MULTIPLIER_MAX=3,
            tariffs_config=None,
        )
        allow = SimpleNamespace(allowed=True)
        with (
            patch.object(checkout_promos, "check_code_attempt", AsyncMock()) as attempt,
            patch.object(checkout_promos, "evaluate_promo_access", AsyncMock(return_value=allow)),
            patch.object(
                checkout_promos, "evaluate_promo_redemption", AsyncMock(return_value=allow)
            ) as redemption,
        ):
            allowed = await checkout_promos.subscription_checkout_promo_allowed(
                session=MagicMock(),
                settings=settings,
                user_id=7,
                promo=_promo(exact_subscription_days=30),
                tariff_key="standard",
                duration_days=30,
                months=1,
            )
            mismatch = await checkout_promos.subscription_checkout_promo_allowed(
                session=MagicMock(),
                settings=settings,
                user_id=7,
                promo=_promo(exact_subscription_days=30),
                tariff_key="standard",
                duration_days=90,
                months=3,
            )
        assert allowed is True
        assert mismatch is False
        attempt.assert_not_awaited()
        assert redemption.await_args.args[0].duration_days == 30


def test_a_banner_with_an_action_needs_a_button_label_in_every_language():
    base = {
        "enabled": True,
        "tone": "success",
        "texts": {"ru": {"title": "Скидка", "button": "Применить"}, "en": {"title": "Sale"}},
    }
    action = {"kind": "checkout_promo", "promo_code": "START30"}
    assert banners.BannerWrite.model_validate(base).action is None
    with pytest.raises(ValidationError):
        banners.BannerWrite.model_validate({**base, "action": action})
    old_row = banners.BannerAdminItem.model_validate(
        {**base, "id": 1, "revision": 1, "audience_targets": [], "action": action}
    )
    assert old_row.action and old_row.texts["en"].button == ""
    base["texts"]["en"]["button"] = "Apply"
    saved = banners.BannerWrite.model_validate({**base, "action": action})
    assert saved.action and saved.action.hide_unavailable is True
    imported_code = "MixedCase" * 10
    stored = banners.BannerAction(kind="checkout_promo", promo_code=imported_code)
    assert stored.promo_code == imported_code
    with pytest.raises(ValidationError):
        banners.BannerWrite.model_validate(
            {**base, "texts": {"ru": {"title": "Скидка", "button": "x" * 33}}, "action": action}
        )


class HomeBannerActionRouteTests(IsolatedAsyncioTestCase):
    async def test_customers_get_the_button_only_when_the_code_works_for_them(self):
        engine = create_async_engine("sqlite+aiosqlite://")
        factory = async_sessionmaker(engine)
        texts = {"ru": {"title": "Скидка", "button": "Применить"}}
        try:
            async with engine.begin() as connection:
                await connection.run_sync(HomeBanner.__table__.create)
            async with factory.begin() as session:
                for title, action in (
                    ("plain", None),
                    ("offer", {"kind": "checkout_promo", "promo_code": "START30"}),
                    (
                        "keep",
                        {
                            "kind": "checkout_promo",
                            "promo_code": "GONE",
                            "hide_unavailable": False,
                        },
                    ),
                    ("hide", {"kind": "checkout_promo", "promo_code": "GONE"}),
                    ("broken", {"kind": "unknown"}),
                ):
                    session.add(
                        HomeBanner(
                            tone="success",
                            enabled=True,
                            texts={"ru": {**texts["ru"], "title": title}},
                            ends_at=datetime.now(UTC) + timedelta(days=1),
                            action=action,
                        )
                    )
            offers = {"START30": CheckoutPromoOffer("START30", "standard:period:1"), "GONE": None}
            offer = AsyncMock(side_effect=lambda *_, promo_code, **__: offers[promo_code])
            with (
                patch.object(banners, "get_session_factory", return_value=factory),
                patch.object(banners, "get_settings", return_value=MagicMock()),
                patch.object(banners, "_require_user_id", return_value=7),
                patch.object(banners, "customer_tariff_key", AsyncMock(return_value="standard")),
                patch.object(banners, "checkout_promo_offer", offer),
                patch.object(banners, "request_tariff_access_code", return_value=None),
            ):
                response = await banners.home_banners_route(MagicMock())
            payload = json.loads(response.body)
            shown = {row["texts"]["ru"]["title"]: row["action"] for row in payload["banners"]}
            assert shown == {
                "plain": None,
                "offer": {
                    "kind": "checkout_promo",
                    "promo_code": "START30",
                    "plan_id": "standard:period:1",
                },
                "keep": None,
                "broken": None,
            }
            assert offer.await_count == 2
        finally:
            await engine.dispose()

    async def test_saving_refuses_a_code_that_cannot_be_offered(self):
        body = banners.BannerWrite.model_validate(
            {
                "enabled": True,
                "tone": "success",
                "texts": {"ru": {"title": "Скидка", "button": "Применить"}},
                "action": {"kind": "checkout_promo", "promo_code": "VIP-IVAN"},
            }
        )
        with (
            patch.object(banners, "_require_admin_user_id"),
            patch.object(banners, "parse_body_or_400", AsyncMock(return_value=body)),
            patch.object(banners, "get_session_factory", return_value=MagicMock()),
            patch.object(banners, "get_settings", return_value=MagicMock()),
            patch.object(banners, "banner_promo_problem", AsyncMock(return_value="personal")),
        ):
            response = await banners.admin_home_banner_save_route(MagicMock())
        assert response.status == 400
        assert json.loads(response.body)["error"] == "banner_promo_personal"
