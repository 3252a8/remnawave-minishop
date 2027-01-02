"""A gift by its link: what a person sees before signing in, and what only the buyer does."""

import asyncio
import json
from datetime import UTC, datetime, timedelta
from typing import Any
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, MagicMock, patch

from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer

from bot.app.web.context import (
    BOT_USERNAME,
    SESSION_FACTORY,
    SETTINGS,
    WEBAPP_RATE_LIMIT_BUCKETS,
    WEBAPP_RATE_LIMIT_LOCK,
)
from bot.app.web.webapp import gifts
from bot.app.web.webapp_auth import create_webapp_session_token
from bot.services.subscription_order_terms import freeze_subscription_terms
from config.tariffs_config import TariffsConfig
from db.gift_models import SubscriptionGift
from db.models import Payment, Subscription, User
from tests.support.settings_stub import settings_stub

TOKEN = "R" * 43
BUYER, RECIPIENT, STRANGER = 10, 20, 30


class GiftPreviewTests(IsolatedAsyncioTestCase):
    maxDiff = None

    async def asyncSetUp(self) -> None:
        self.settings = settings_stub(
            DEFAULT_LANGUAGE="en",
            SUBSCRIPTION_MINI_APP_URL="https://shop.test",
            WEBAPP_SESSION_SECRET="gift-session-secret",
            WEBAPP_SESSION_TTL_SECONDS=3600,
            WEBAPP_RATE_LIMIT_MAX_REQUESTS=30,
            WEBAPP_RATE_LIMIT_TTL_SECONDS=60,
            REDIS_URL="",
            USER_HWID_DEVICE_LIMIT=3,
            USER_TRAFFIC_STRATEGY="NO_RESET",
            tariffs_config=TariffsConfig.model_validate(
                {
                    "schema_version": 2,
                    "period_unit": "day",
                    "default_tariff": "base",
                    "tariffs": [
                        {
                            "key": "base",
                            "names": {"ru": "Base in Russian", "en": "Base in English"},
                            "billing_model": "period",
                            "period_unit": "day",
                            "monthly_gb": 100,
                            "enabled_periods": [7],
                            "prices_rub": {"7": 100},
                        }
                    ],
                }
            ),
        )
        self.gift = SubscriptionGift(
            gift_id=8,
            payment_id=77,
            purchaser_id=BUYER,
            token=TOKEN,
            status="ready",
            recipient_email="friend@example.com",
            delivery_status="sent",
            created_at=datetime(2026, 9, 1, tzinfo=UTC),
        )
        self.payment = Payment(
            payment_id=77,
            user_id=BUYER,
            status="succeeded",
            sale_mode="subscription@base|d7|gift",
            tariff_key="base",
            amount=100,
            subscription_duration_days=7,
            subscription_terms_snapshot=freeze_subscription_terms(
                self.settings, "subscription@base|d7|gift"
            ),
        )
        self.active = AsyncMock(return_value=None)
        self.buyer: User | None = User(
            user_id=BUYER, first_name="Anna", username="anna_k", language_code="ru"
        )

        async def by_token(_session: object, token: str) -> SubscriptionGift | None:
            return self.gift if token == TOKEN else None

        async def user(_session: object, user_id: int) -> User | None:
            if user_id == BUYER:
                return self.buyer
            return User(user_id=user_id, language_code="ru")

        for target, mock in (
            (gifts.gift_dal, {"by_token": by_token}),
            (
                gifts.payment_dal,
                {"get_payment_by_db_id": AsyncMock(side_effect=lambda *_: self.payment)},
            ),
            (gifts.user_dal, {"get_user_by_id": user}),
            (gifts.subscription_dal, {"get_active_subscription_by_user_id": self.active}),
        ):
            patcher = patch.multiple(target, **mock)
            patcher.start()
            self.addCleanup(patcher.stop)

        app = web.Application()
        app[SETTINGS] = self.settings
        app[SESSION_FACTORY] = MagicMock(side_effect=AsyncMock)
        app[BOT_USERNAME] = "shop_bot"
        app[WEBAPP_RATE_LIMIT_BUCKETS] = {}
        app[WEBAPP_RATE_LIMIT_LOCK] = asyncio.Lock()
        app.router.add_post("/api/gifts/preview", gifts.gift_preview_route)
        app.router.add_post("/api/gifts/claim", gifts.gift_claim_route)
        self.client: TestClient[Any, Any] = TestClient(TestServer(app, host="127.0.0.1"))
        await self.client.start_server()
        self.addAsyncCleanup(self.client.close)

    async def ask(
        self, user_id: int | None = None, *, action: str = "preview", **body: str
    ) -> tuple[int, dict[str, Any]]:
        headers = {}
        if user_id is not None:
            token = create_webapp_session_token(self.settings, user_id)
            headers["Authorization"] = f"Bearer {token}"
        async with self.client.post(
            f"/api/gifts/{action}", headers=headers, json={"token": TOKEN, **body}
        ) as response:
            return response.status, await response.json()

    async def gift_for(self, user_id: int | None = None, **body: str) -> dict[str, Any]:
        status, payload = await self.ask(user_id, **body)
        self.assertEqual((status, payload["ok"]), (200, True))
        gift: dict[str, Any] = payload["gift"]
        return gift

    async def test_a_guest_sees_the_gift_and_nothing_of_the_buyer(self) -> None:
        gift = await self.gift_for()
        self.assertEqual(
            gift,
            {
                "status": "ready",
                "tariff_title": "Base in English",
                "duration_days": 7,
                "devices": 3,
                "regular_limit_gb": 100,
                "premium_limit_gb": None,
                "premium_unlimited": False,
                "created_at": "2026-09-01T00:00:00+00:00",
                # Only the buyer copies the link again.
                "link": None,
                "telegram_link": None,
                "owned": False,
                # There is no recipient yet, which is not the same as being the recipient.
                "claimed_by_me": False,
                "conflict": "",
                "bonus_days": 0,
                "regular_bonus_gb": 0,
                "premium_bonus_gb": 0,
                "extends_subscription": False,
                # The buyer did not allow it.
                "sender_name": None,
            },
        )
        self.active.assert_not_awaited()

    async def test_the_name_of_the_buyer_only_with_permission(self) -> None:
        for user_id in (None, RECIPIENT, STRANGER):
            with self.subTest(user_id=user_id):
                self.gift.show_sender = False
                answer = json.dumps((await self.ask(user_id))[1])
                self.assertNotIn("Anna", answer)
                self.assertNotIn("anna_k", answer)
                self.gift.show_sender = True
                gift = await self.gift_for(user_id)
                self.assertEqual(gift["sender_name"], "Anna")
                # Nothing else of the account: no username, no id.
                self.assertNotIn("anna_k", json.dumps(gift))
                self.assertFalse({"purchaser_id", "sender_id", "recipient_email"} & gift.keys())

    async def test_an_account_without_a_first_name_or_a_deleted_one(self) -> None:
        self.gift.show_sender = True
        for buyer, purchaser_id, expected in (
            (User(user_id=BUYER, username="anna_k"), BUYER, "anna_k"),
            (User(user_id=BUYER), BUYER, None),
            (None, BUYER, None),
            (User(user_id=BUYER, first_name="Anna"), None, None),
        ):
            with self.subTest(purchaser_id=purchaser_id, expected=expected):
                self.buyer, self.gift.purchaser_id = buyer, purchaser_id
                self.assertEqual((await self.gift_for())["sender_name"], expected)

    async def test_the_name_in_a_used_gift_is_for_its_recipient(self) -> None:
        self.gift.show_sender = True
        self.gift.recipient_id = RECIPIENT
        for status in ("activating", "activated"):
            self.gift.status = status
            for user_id, expected in ((None, None), (STRANGER, None), (RECIPIENT, "Anna")):
                with self.subTest(status=status, user_id=user_id):
                    self.assertEqual((await self.gift_for(user_id))["sender_name"], expected)

    async def test_the_language_of_the_tariff_name(self) -> None:
        for language, expected in (
            ("", "Base in English"),
            ("ru", "Base in Russian"),
            ("en", "Base in English"),
        ):
            with self.subTest(language=language):
                gift = await self.gift_for(language=language)
                self.assertEqual(gift["tariff_title"], expected)
        # The language of the account comes first.
        gift = await self.gift_for(RECIPIENT, language="en")
        self.assertEqual(gift["tariff_title"], "Base in Russian")

    async def test_a_used_gift(self) -> None:
        self.gift.status = "activated"
        self.gift.recipient_id = RECIPIENT
        self.gift.activated_at = datetime(2026, 9, 2, tzinfo=UTC)
        for user_id, mine in ((None, False), (STRANGER, False), (RECIPIENT, True)):
            with self.subTest(user_id=user_id):
                gift = await self.gift_for(user_id)
                self.assertEqual(
                    (gift["status"], gift["claimed_by_me"], gift["owned"]),
                    ("activated", mine, False),
                )
                self.assertIsNone(gift["link"])
                # When it was taken and until when it lasts is the recipient's own matter.
                self.assertFalse({"activated_at", "activation_end_at"} & gift.keys())

    async def test_a_revoked_gift(self) -> None:
        for gift_status, payment_status in (("ready", "reversed"), ("revoked", "succeeded")):
            self.gift.status, self.payment.status = gift_status, payment_status
            for user_id in (None, RECIPIENT, BUYER):
                with self.subTest(gift=gift_status, payment=payment_status, user_id=user_id):
                    gift = await self.gift_for(user_id)
                    self.assertEqual((gift["status"], gift["link"]), ("revoked", None))

    async def test_the_buyer_gets_the_link_again(self) -> None:
        gift = await self.gift_for(BUYER)
        self.assertTrue(gift["owned"])
        self.assertIn(TOKEN, gift["link"])
        self.assertIn(TOKEN, gift["telegram_link"])
        self.assertNotIn("recipient_email", gift)

    async def test_the_plan_of_a_signed_in_person_is_compared(self) -> None:
        ends = datetime.now(UTC) + timedelta(days=3)
        plans: tuple[tuple[dict[str, Any], str, bool], ...] = (
            ({"provider": "platega", "tariff_key": "other"}, "gift_tariff_conflict", False),
            ({"provider": "platega", "tariff_key": "base"}, "", True),
            # A trial and shared access give way to the gift.
            ({"provider": "trial", "tariff_key": "base"}, "", False),
            ({"provider": "family", "tariff_key": "other"}, "", False),
        )
        for values, conflict, extends in plans:
            self.active.return_value = Subscription(
                auto_renew_enabled=False, hwid_device_limit=3, end_date=ends, **values
            )
            with self.subTest(values=values):
                gift = await self.gift_for(RECIPIENT)
                self.assertEqual(
                    (gift["conflict"], gift["extends_subscription"]), (conflict, extends)
                )
                self.assertEqual((await self.gift_for())["conflict"], "")

    async def test_wrong_links(self) -> None:
        status, payload = await self.ask(token="x")
        self.assertEqual((status, payload["error"]), (400, "invalid_payload"))
        status, payload = await self.ask(token="x" * 43)
        self.assertEqual((status, payload["error"]), (404, "gift_not_found"))

    async def test_taking_the_gift_needs_an_account(self) -> None:
        self.assertEqual((await self.ask(action="claim"))[0], 401)

    async def test_visitors_have_a_limit_of_their_own(self) -> None:
        self.settings.WEBAPP_RATE_LIMIT_MAX_REQUESTS = 2
        self.assertEqual([(await self.ask())[0] for _ in range(3)], [200, 200, 429])
        self.assertEqual((await self.ask(RECIPIENT))[0], 200)


def test_private_fields_stay_out_of_the_answer_to_a_link() -> None:
    private = set(gifts.GiftView.model_fields) - set(gifts.GiftPreviewView.model_fields)
    assert private == {
        "gift_id",
        "payment_id",
        "recipient_email",
        "delivery_status",
        "delivered_at",
        "activated_at",
        "activation_end_at",
    }
