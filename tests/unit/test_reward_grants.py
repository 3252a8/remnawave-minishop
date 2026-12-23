"""Stored rewards survive a replay, a missing subscription and an account merge."""

import asyncio
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, patch

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from bot.services.promo_code_service import PromoBalanceCredited, PromoCodeService
from bot.services.promo_effects import PromoEffects
from bot.services.referral_service import ReferralService
from bot.services.reward_service import GIB, Reward, grant_reward, journal_grant_id
from bot.services.reward_worker import RewardWorker
from bot.services.subscription_order_terms import freeze_subscription_terms
from config.tariffs_config import TariffsConfig
from db.activity_models import MessageLog
from db.base import Base
from db.dal.reward_dal import merge_grants, received_totals
from db.models import (
    Payment,
    PromoCode,
    PromoCodeActivation,
    Subscription,
    User,
    UserBalanceLedgerEntry,
)
from db.reward_models import RewardGrant
from tests.support.settings_stub import settings_stub

LOCALES_DIR = Path(__file__).resolve().parents[2] / "locales"


class RewardGrantTests(IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.directory = TemporaryDirectory()
        path = Path(self.directory.name, "rewards.db").as_posix()
        self.engine = create_async_engine(f"sqlite+aiosqlite:///{path}")
        async with self.engine.begin() as connection:
            await connection.run_sync(Base.metadata.create_all)
        self.sessions = async_sessionmaker(self.engine, expire_on_commit=False)
        self.settings = settings_stub(USER_BALANCE_ENABLED=True)
        async with self.sessions.begin() as session:
            session.add_all([User(user_id=1), User(user_id=2)])

    async def asyncTearDown(self):
        await self.engine.dispose()
        self.directory.cleanup()

    async def credit(self, user_id, reward):
        async with self.sessions.begin() as session:
            grant = await grant_reward(
                session,
                self.settings,
                user_id=user_id,
                source="referral_inviter",
                event_key="payment:5",
                reward=reward,
            )
            return grant.id

    async def test_admin_changes_referral_choice_once_without_affecting_past_grants(self):
        from aiohttp import web
        from aiohttp.test_utils import make_mocked_request

        from bot.app.web.admin_api_impl import users_referral_preference as route
        from bot.app.web.webapp.referral_preference import ReferralPreferenceBody

        request = make_mocked_request(
            "PATCH", "/api/admin/users/2/referral-preference", match_info={"user_id": "2"}
        )
        with patch("bot.app.web.session.extract_authenticated_user_id", return_value=1):
            with self.assertRaises(web.HTTPForbidden):
                await route.admin_user_referral_preference_route(request)
            with (
                patch.object(route, "_require_admin_user_id", return_value=1),
                patch.object(route, "get_settings", return_value=self.settings),
                patch.object(route, "get_session_factory", return_value=self.sessions),
                patch.object(
                    route,
                    "parse_body_or_400",
                    AsyncMock(return_value=ReferralPreferenceBody(choice="balance")),
                ),
                patch.object(route, "_invalidate_after_admin_user_mutation", AsyncMock()),
                patch.object(
                    route, "user_can_choose_reward", AsyncMock(side_effect=[True, True, False])
                ),
            ):
                self.assertEqual(
                    (await route.admin_user_referral_preference_route(request)).status, 200
                )
                self.assertEqual(
                    (await route.admin_user_referral_preference_route(request)).status, 200
                )
                self.assertEqual(
                    (await route.admin_user_referral_preference_route(request)).status, 409
                )
        async with self.sessions() as session:
            self.assertTrue((await session.get(User, 2)).referral_reward_balance)
            log = (await session.scalars(select(MessageLog))).one()
            self.assertEqual((log.user_id, log.target_user_id, log.content), (1, 2, "balance"))
            self.assertIsNone(await session.scalar(select(UserBalanceLedgerEntry)))

    async def test_concurrent_balance_delivery_and_replay(self):
        reward = Reward(amount_minor=120)
        first, second = await asyncio.gather(self.credit(1, reward), self.credit(1, reward))
        self.assertEqual(first, second)
        async with self.sessions() as session:
            self.assertEqual(
                await session.scalar(select(func.sum(UserBalanceLedgerEntry.amount_minor))), 120
            )
            log = (await session.scalars(select(MessageLog))).one()
            self.assertEqual(log.target_user_id, 1)
            self.assertEqual(log.event_type, "reward.granted")
            self.assertIn("1.20 RUB", log.content)
            self.assertEqual(
                (await received_totals(session, 1, "referral_inviter"))["balance"], {"RUB": 120}
            )

    async def test_promo_balance_credit_spends_one_use_only_after_ledger_posting(self):
        subscriptions = SimpleNamespace(extend_active_subscription_days=AsyncMock())
        i18n = SimpleNamespace(gettext=lambda _locale, key, **_params: key)
        service = PromoCodeService(self.settings, subscriptions, None, i18n)
        async with self.sessions.begin() as session:
            await service.issue_code(
                session,
                code="CREDIT",
                effects=PromoEffects(balance_amount_minor=15050, balance_currency="RUB"),
                max_activations=2,
                valid_until=None,
                origin="admin",
                created_by_admin_id=1,
            )

        for settings, reason in (
            (settings_stub(USER_BALANCE_ENABLED=False), "promo_balance_disabled"),
            (
                settings_stub(USER_BALANCE_ENABLED=True, USER_BALANCE_CURRENCY="JPY"),
                "promo_balance_currency_changed",
            ),
        ):
            unavailable = PromoCodeService(settings, subscriptions, None, i18n)
            async with self.sessions.begin() as session:
                status = await unavailable.get_promo_code_status(session, 1, "CREDIT", "en")
                self.assertEqual((status.status, status.message), ("unavailable", reason))
                self.assertEqual(
                    await unavailable.apply_promo_code(session, 1, "CREDIT", "en"), (False, reason)
                )

        async with self.sessions.begin() as session:
            with (
                patch(
                    "bot.services.reward_service.post_reward_balance",
                    AsyncMock(side_effect=RuntimeError("ledger unavailable")),
                ),
                self.assertRaisesRegex(RuntimeError, "ledger unavailable"),
            ):
                await service.apply_promo_code(session, 1, "CREDIT", "en")
            self.assertEqual(await session.scalar(select(PromoCode.current_activations)), 0)
            self.assertIsNone(await session.scalar(select(PromoCodeActivation)))
            self.assertIsNone(await session.scalar(select(RewardGrant)))

        async with self.sessions.begin() as session:
            status = await service.get_promo_code_status(session, 1, "CREDIT", "en")
            self.assertEqual((status.status, status.balance_amount_minor), ("standalone", 15050))
            self.assertEqual(
                await service.apply_promo_code(session, 1, "CREDIT", "en"),
                (True, PromoBalanceCredited(15050, "RUB")),
            )
        async with self.sessions.begin() as session:
            success, _ = await service.apply_promo_code(session, 1, "CREDIT", "en")
            self.assertFalse(success)
            self.assertEqual(await session.scalar(select(PromoCode.current_activations)), 1)
            activation = (await session.scalars(select(PromoCodeActivation))).one()
            entry = (await session.scalars(select(UserBalanceLedgerEntry))).one()
            self.assertEqual((activation.user_id, activation.balance_amount_minor), (1, 15050))
            self.assertEqual((entry.user_id, entry.amount_minor, entry.currency), (1, 15050, "RUB"))
            self.assertEqual(entry.state, "posted")
        subscriptions.extend_active_subscription_days.assert_not_awaited()

    async def test_admin_journal_carries_reward_terms_and_keeps_old_text(self):
        from aiohttp.test_utils import make_mocked_request

        from bot.app.web.admin_api_impl import logs as route

        grant_id = await self.credit(2, Reward(amount_minor=15000))
        legacy = "#999 · survey · 2 days"
        other = f"#{grant_id} · not a reward line"
        async with self.sessions.begin() as session:
            session.add_all(
                [
                    MessageLog(target_user_id=2, event_type="reward.granted", content=legacy),
                    MessageLog(user_id=2, event_type="command:/start", content=other),
                ]
            )
        for query in ("page_size=10", "user_id=2"):
            with (
                patch.object(route, "_require_admin_user_id", return_value=1),
                patch.object(route, "get_session_factory", return_value=self.sessions),
            ):
                response = await route.admin_logs_route(
                    make_mocked_request("GET", f"/api/admin/logs?{query}")
                )
            rows = json.loads(response.text)["logs"]
            granted = next(row for row in rows if row["reward"])
            # The stored English text stays for exports and old clients; the terms ride along.
            self.assertTrue(granted["content"].startswith(f"#{grant_id} · referral_inviter"))
            self.assertEqual(
                granted["reward"],
                {
                    "grant_id": grant_id,
                    "source": "referral_inviter",
                    "days": 0,
                    "regular_bytes": 0,
                    "premium_bytes": 0,
                    "permanent": False,
                    "amount_minor": 15000,
                    "currency": "RUB",
                },
            )
            by_content = {row["content"]: row for row in rows}
            self.assertIsNone(by_content[legacy]["reward"])
            self.assertIsNone(by_content[other]["reward"])

    async def test_merge_preserves_history_and_blocks_replay(self):
        first = await self.credit(1, Reward(amount_minor=220))
        async with self.sessions.begin() as session:
            await merge_grants(session, 1, 2)
        self.assertEqual(await self.credit(2, Reward(amount_minor=220)), first)

    async def test_traffic_waits_without_spending_failure_budget(self):
        grant_id = await self.credit(1, Reward(regular_bytes=GIB))
        panel = AsyncMock()
        await RewardWorker(self.sessions, panel).tick()
        async with self.sessions() as session:
            grant = await session.get(RewardGrant, grant_id)
            self.assertEqual(grant.status, "pending")
            self.assertEqual(grant.last_error, "awaiting_subscription")
            self.assertEqual(grant.attempts, 0)
        panel.grant_promo_entitlements.assert_not_awaited()

    async def prepare_referral_payment(
        self, *, friend_days=0, friend_gb=0, legacy=False, enabled=True
    ):
        self.settings = settings_stub(
            USER_BALANCE_ENABLED=enabled,
            USER_BALANCE_CURRENCY="USD",
            REFERRAL_PROGRAM_ENABLED=True,
            REFERRAL_INVITER_BALANCE_ENABLED=True,
            REFERRAL_ONE_BONUS_PER_REFEREE=True,
        )
        self.settings.tariffs_config = TariffsConfig.model_validate(
            {
                "schema_version": 2,
                "default_tariff": "standard",
                "tariffs": [
                    {
                        "key": "standard",
                        "billing_model": "period",
                        "period_unit": "day",
                        "monthly_gb": 10,
                        "enabled_periods": [7],
                        "prices_rub": {"7": 100},
                        "referral_inviter_balance_minor": {"7": 120},
                        "referral_referee_balance_minor": {"7": 250},
                        "referral_bonus_days_inviter": {"7": 3},
                        "referral_bonus_days_referee": {"7": friend_days},
                        "referral_traffic_referee": {"7": {"regular_gb": friend_gb}},
                    }
                ],
            }
        )
        mode = "subscription@standard|d7"
        snapshot = json.loads(freeze_subscription_terms(self.settings, mode))
        if legacy:
            snapshot.pop("referee_balance_currency", None)
            snapshot["tariff"].pop("referral_referee_balance_minor")
        async with self.sessions.begin() as session:
            inviter = await session.get(User, 1)
            inviter.referral_reward_balance = True
            friend = await session.get(User, 2)
            friend.referred_by_id = inviter.user_id
            friend.referral_reward_balance = False
            session.add(
                Payment(
                    payment_id=42,
                    user_id=2,
                    status="succeeded",
                    sale_mode=mode,
                    tariff_key="standard",
                    amount=99,
                    currency="XTR",
                    subscription_duration_days=7,
                    subscription_terms_snapshot=json.dumps(snapshot),
                )
            )

    async def settle_referral(self, session):
        return await ReferralService(
            self.settings, AsyncMock(), None, None
        ).apply_referral_bonuses_for_payment(
            session,
            2,
            0,
            current_payment_db_id=42,
            duration_days=7,
            tariff_key="standard",
            skip_if_active_before_payment=False,
            defer=True,
        )

    async def test_both_roles_credit_frozen_amounts_once_and_referee_keeps_other_rewards(self):
        await self.prepare_referral_payment(friend_days=2, friend_gb=3)
        self.settings.tariffs_config.tariffs.clear()
        async with self.sessions() as session:
            await self.settle_referral(session)
            await session.rollback()
        async with self.sessions.begin() as session:
            self.assertEqual(await session.scalar(select(func.count(RewardGrant.id))), 0)
            await self.settle_referral(session)
        async with self.sessions.begin() as session:
            await self.settle_referral(session)
            grants = (
                await session.scalars(select(RewardGrant).order_by(RewardGrant.user_id))
            ).all()
            self.assertEqual(
                [(g.source, g.days, g.regular_bytes, g.amount_minor) for g in grants],
                [("referral_inviter", 0, 0, 120), ("referral_referee", 2, 3 * GIB, 250)],
            )
            entries = (
                await session.scalars(
                    select(UserBalanceLedgerEntry).order_by(UserBalanceLedgerEntry.user_id)
                )
            ).all()
            self.assertEqual(
                [(e.user_id, e.amount_minor, e.currency) for e in entries],
                [(1, 120, "USD"), (2, 250, "USD")],
            )

    async def test_friend_credit_waits_for_promised_currency_and_ignores_inviter_toggle(self):
        await self.prepare_referral_payment()
        self.settings.REFERRAL_INVITER_BALANCE_ENABLED = False
        self.settings.USER_BALANCE_CURRENCY = "RUB"
        async with self.sessions.begin() as session:
            await self.settle_referral(session)
            grant = (
                await session.scalars(select(RewardGrant).where(RewardGrant.user_id == 2))
            ).one()
            self.assertTrue(grant.balance_pending)
            self.assertEqual((await received_totals(session, 2, "referral_referee"))["balance"], {})
        worker = RewardWorker(self.sessions, AsyncMock(settings=self.settings))
        await worker.tick()
        async with self.sessions.begin() as session:
            grant = (
                await session.scalars(select(RewardGrant).where(RewardGrant.user_id == 2))
            ).one()
            self.assertEqual(
                (grant.last_error, grant.attempts, grant.currency),
                ("awaiting_balance_currency", 0, "USD"),
            )
            self.assertEqual(
                await session.scalar(select(func.count(UserBalanceLedgerEntry.entry_id))), 0
            )
            grant.next_attempt_at = None
        self.settings.USER_BALANCE_CURRENCY = "USD"
        await worker.tick()
        await worker.tick()
        async with self.sessions.begin() as session:
            await self.settle_referral(session)
            self.assertEqual(
                (await received_totals(session, 2, "referral_referee"))["balance"], {"USD": 250}
            )
            log = (
                await session.scalars(select(MessageLog).where(MessageLog.target_user_id == 2))
            ).one()
            self.assertIn("2.50 USD", log.content)
            entry = (await session.scalars(select(UserBalanceLedgerEntry))).one()
            self.assertEqual((entry.user_id, entry.currency, entry.amount_minor), (2, "USD", 250))

    async def test_archived_terms_preserve_only_historical_inviter_credit(self):
        await self.prepare_referral_payment(legacy=True)
        async with self.sessions.begin() as session:
            await self.settle_referral(session)
            await self.settle_referral(session)
            row = (await session.scalars(select(RewardGrant))).one()
            self.assertEqual((row.user_id, row.amount_minor), (1, 120))

    async def test_disabled_ledger_when_ordered_does_not_promise_friend_cash(self):
        await self.prepare_referral_payment(enabled=False)
        self.settings.USER_BALANCE_ENABLED = True
        async with self.sessions.begin() as session:
            await self.settle_referral(session)
            self.assertIsNone(
                await session.scalar(select(RewardGrant).where(RewardGrant.user_id == 2))
            )

    async def test_first_link_pays_balance_once_and_preserves_other_resources(self):
        from bot.middlewares.i18n import JsonI18n
        from bot.services.login_method_rewards import record_method
        from bot.services.notification_service import NotificationService

        async def link(user_id, subject, enabled):
            settings = settings_stub(
                USER_BALANCE_ENABLED=enabled,
                USER_BALANCE_CURRENCY="USD",
                LINK_REWARD_REQUIRES_PAID_SUBSCRIPTION=False,
                LINK_REWARD_GOOGLE_ENABLED=True,
                LINK_REWARD_GOOGLE_DAYS=1,
                LINK_REWARD_GOOGLE_REGULAR_GB=2,
                LINK_REWARD_GOOGLE_PREMIUM_GB=3,
                LINK_REWARD_GOOGLE_BALANCE_MINOR=1250,
            )
            async with self.sessions.begin() as session:
                return await record_method(
                    session, settings, user_id, "google", subject, explicit_link=True
                )

        grant_id = await link(1, "first", True)
        self.assertIsNotNone(grant_id)
        self.assertIsNone(await link(1, "first", True))
        await link(2, "second", False)
        await link(2, "second", True)
        service = NotificationService(
            None,
            settings_stub(DEFAULT_LANGUAGE="ru", LOG_NEW_USERS=True, LOG_NEW_USERS_THREAD_ID=17),
            JsonI18n(str(LOCALES_DIR)),
            session_factory=self.sessions,
        )
        with patch.object(service, "_send_to_log_channel", AsyncMock()) as send:
            for receipt in (grant_id, None):
                await service.notify_account_external_identity_linked(
                    user_id=1,
                    provider="google",
                    link_source="settings",
                    email=None,
                    telegram_id=None,
                    reward_grant_id=receipt,
                )
            first, replay = send.await_args_list
            self.assertEqual(first.kwargs["thread_id"], 17)
            credited, waiting = first.args[0].split("⏳ <b>В обработке</b>")
            self.assertIn("Начислено за привязку", credited)
            self.assertIn("+12.50 USD на личный баланс", credited)
            self.assertIn("+1 день подписки", waiting)
            self.assertIn("+2 ГБ обычного трафика", waiting)
            self.assertIn("+3 ГБ премиум-трафика", waiting)
            self.assertNotIn("🎁", replay.args[0])
            self.assertNotIn("⏳", replay.args[0])
        async with self.sessions() as session:
            rows = (await session.scalars(select(RewardGrant).order_by(RewardGrant.user_id))).all()
            self.assertEqual(
                [(row.amount_minor, row.currency) for row in rows], [(1250, "USD"), (0, "")]
            )
            for row in rows:
                self.assertEqual(
                    (row.days, row.regular_bytes, row.premium_bytes), (1, 2 * GIB, 3 * GIB)
                )
            entry = (await session.scalars(select(UserBalanceLedgerEntry))).one()
            self.assertEqual((entry.user_id, entry.currency, entry.amount_minor), (1, "USD", 1250))

    async def test_first_link_only_excludes_signup_reuse_and_merge(self):
        from bot.services.login_method_rewards import record_method
        from db.dal.login_reward_dal import merge_link_history

        settings = settings_stub(
            LINK_REWARD_REQUIRES_PAID_SUBSCRIPTION=False,
            LINK_REWARD_EMAIL_ENABLED=True,
            DISPOSABLE_EMAIL_DOMAINS="example.test",
            LINK_REWARD_GOOGLE_ENABLED=True,
            LINK_REWARD_GOOGLE_DAYS=2,
            LINK_REWARD_GOOGLE_REGULAR_GB=1,
            LINK_REWARD_GOOGLE_PREMIUM_GB=0,
        )
        async with self.sessions.begin() as session:
            await record_method(
                session, settings, 1, "email", "me@sub.example.test", explicit_link=True
            )
            await record_method(session, settings, 1, "google", "registered", explicit_link=False)
            await record_method(session, settings, 1, "google", "later", explicit_link=True)
            await record_method(session, settings, 2, "google", "registered", explicit_link=True)
            self.assertIsNone(await session.scalar(select(RewardGrant)))
            session.add(User(user_id=3))
            await session.flush()
            await record_method(session, settings, 3, "google", "unique", explicit_link=True)
            await record_method(session, settings, 3, "google", "also-unique", explicit_link=True)
            await merge_link_history(session, 3, 2)
            await record_method(session, settings, 2, "google", "once-more", explicit_link=True)
            rows = (await session.scalars(select(RewardGrant))).all()
            self.assertEqual([(r.days, r.regular_bytes) for r in rows], [(2, GIB)])

    async def test_link_rewards_wait_for_paid_activation_and_keep_original_terms(self):
        from bot.infra import events
        from bot.middlewares.i18n import JsonI18n
        from bot.plugins import PluginContext
        from bot.services.event_reactions import CoreEventReactions
        from bot.services.login_method_rewards import (
            record_method,
            release_after_purchase,
            reward_views,
        )
        from bot.services.notification_service import NotificationService

        settings = settings_stub(
            LOG_NEW_USERS=True,
            DEFAULT_LANGUAGE="en",
            USER_BALANCE_ENABLED=True,
            USER_BALANCE_CURRENCY="USD",
            LINK_REWARD_GOOGLE_ENABLED=True,
            LINK_REWARD_GOOGLE_DAYS=2,
            LINK_REWARD_GOOGLE_REGULAR_GB=3,
            LINK_REWARD_GOOGLE_PREMIUM_GB=4,
            LINK_REWARD_GOOGLE_BALANCE_MINOR=1250,
            LINK_REWARD_PASSKEY_ENABLED=True,
            LINK_REWARD_PASSKEY_DAYS=0,
            LINK_REWARD_PASSKEY_REGULAR_GB=0,
            LINK_REWARD_PASSKEY_PREMIUM_GB=0,
            LINK_REWARD_PASSKEY_BALANCE_MINOR=2500,
            webapp_auth_providers=["passkey"],
        )
        async with self.sessions.begin() as session:
            offer = (await reward_views(session, settings, 1, set()))[0]
            self.assertEqual((offer["method"], offer["status"]), ("passkey", "available"))
            self.assertTrue(offer["requires_purchase"])
            self.assertEqual(await reward_views(session, settings, 1, {"passkey"}), [])
            session.add(
                Subscription(
                    user_id=1,
                    panel_user_uuid="trial-user",
                    end_date=datetime.now(UTC) + timedelta(days=2),
                    provider="trial",
                    status_from_panel="TRIAL",
                )
            )
            await record_method(session, settings, 1, "google", "first", explicit_link=True)
            passkey_id = await record_method(
                session, settings, 1, "passkey", "second", explicit_link=True
            )
            await record_method(session, settings, 1, "google", "replay", explicit_link=True)
            await release_after_purchase(session, settings, 1, mode="subscription", amount=0)
            await release_after_purchase(session, settings, 1, mode="topup", amount=100)

        service = NotificationService(
            None, settings, JsonI18n(str(LOCALES_DIR)), session_factory=self.sessions
        )
        reactions = CoreEventReactions(
            PluginContext(settings=settings, services={"notification_service": service})
        )
        with patch.object(service, "_send_to_log_channel", AsyncMock()) as send:
            await reactions.on_account_passkey_linked(
                events.ACCOUNT_PASSKEY_LINKED, {"user_id": 1, "reward_grant_id": passkey_id}
            )
            await reactions.on_account_passkey_linked(events.ACCOUNT_PASSKEY_LINKED, {"user_id": 1})
            send.assert_awaited_once()
            message = send.await_args.args[0]
            self.assertIn("Passkey linked", message)
            self.assertIn("after subscription payment", message)
            self.assertIn("+25.00 USD", message)
            self.assertNotIn("Credited", message)

        worker = RewardWorker(self.sessions, SimpleNamespace(settings=settings))
        await worker.tick()
        emit = self.enterContext(patch.object(events, "emit_model", AsyncMock()))
        async with self.sessions.begin() as session:
            totals = await received_totals(session, 1, "login_method")
            self.assertEqual(
                totals, {"days": 0, "regular_bytes": 0, "premium_bytes": 0, "balance": {}}
            )
            self.assertIsNone(await session.scalar(select(UserBalanceLedgerEntry)))
            settings.LINK_REWARD_GOOGLE_BALANCE_MINOR = 9000
            receipts = await reward_views(session, settings, 1, {"google", "passkey"})
            self.assertEqual(
                [(r["method"], r["status"], r["amount_minor"]) for r in receipts],
                [("google", "awaiting_payment", 1250), ("passkey", "awaiting_payment", 2500)],
            )
            await release_after_purchase(session, settings, 1, mode="subscription", amount=100)
            await release_after_purchase(session, settings, 1, mode="subscription", amount=100)

        emit.assert_awaited_once()
        receipt = emit.await_args.args[0]
        self.assertEqual(receipt.deferred_login_method, "passkey")
        with patch.object(service, "_send_to_log_channel", AsyncMock()) as send:
            await reactions.on_reward_granted(events.REWARD_GRANTED, receipt.to_payload())
            send.assert_awaited_once()
            message = send.await_args.args[0]
            self.assertIn("Sign-in reward credited", message)
            self.assertIn("Passkey", message)
            self.assertIn("+25.00 USD", message)

        async with self.sessions() as session:
            receipts = await reward_views(session, settings, 1, {"google", "passkey"})
            self.assertEqual([r["status"] for r in receipts], ["pending", "applied"])
            rows = (await session.scalars(select(RewardGrant).order_by(RewardGrant.id))).all()
            self.assertEqual(
                [(row.event_key, row.status, row.amount_minor) for row in rows],
                [("google", "pending", 1250), ("passkey", "applied", 2500)],
            )
            self.assertEqual(
                (rows[0].days, rows[0].regular_bytes, rows[0].premium_bytes), (2, 3 * GIB, 4 * GIB)
            )
            self.assertEqual(
                (await received_totals(session, 1, "login_method"))["balance"], {"USD": 3750}
            )

    async def test_active_paid_subscription_unlocks_first_link_immediately(self):
        from bot.services.login_method_rewards import record_method

        settings = settings_stub(
            USER_BALANCE_ENABLED=True,
            LINK_REWARD_TELEGRAM_ENABLED=True,
            LINK_REWARD_TELEGRAM_DAYS=0,
            LINK_REWARD_TELEGRAM_REGULAR_GB=0,
            LINK_REWARD_TELEGRAM_PREMIUM_GB=0,
            LINK_REWARD_TELEGRAM_BALANCE_MINOR=150,
        )
        async with self.sessions.begin() as session:
            for user_id, amount in ((1, 200), (2, 0)):
                session.add(
                    Subscription(
                        user_id=user_id,
                        panel_user_uuid=f"panel-{user_id}",
                        end_date=datetime.now(UTC) + timedelta(days=30),
                        provider="yookassa",
                        tariff_key="monthly",
                    )
                )
                session.add(
                    Payment(
                        user_id=user_id,
                        amount=amount,
                        currency="RUB",
                        status="succeeded",
                        provider="yookassa",
                        sale_mode="subscription@monthly",
                        tariff_key="monthly",
                    )
                )
                await record_method(
                    session, settings, user_id, "telegram", str(user_id), explicit_link=True
                )
            entries = (await session.scalars(select(UserBalanceLedgerEntry))).all()
            self.assertEqual([(entry.user_id, entry.amount_minor) for entry in entries], [(1, 150)])

    async def test_survey_cross_channel_replay_eligibility_and_locked_results(self):
        from bot.services.surveys import vote
        from db.dal.home_banner_dal import dismiss_banner, dismissed_banners, merge_dismissals
        from db.dal.survey_dal import candidates, counts, merge_votes
        from db.survey_models import Survey, SurveyRecipient

        async with self.sessions.begin() as session:
            survey = Survey(
                request_key="synthetic",
                question="Feedback?",
                options=["Yes", "No"],
                targets=["all"],
                mode="instant",
                hide_answered_banner=False,
                benefit={"days": 3, "regular_gb": 0, "premium_gb": 0},
            )
            session.add(survey)
            await session.flush()
            session.add(SurveyRecipient(survey_id=survey.id, user_id=1))
            await session.flush()
            with self.assertRaisesRegex(ValueError, "survey_unavailable"):
                await vote(session, self.settings, 2, survey.id, 0)
            row = await vote(session, self.settings, 1, survey.id, 1)
            replay = await vote(session, self.settings, 1, survey.id, 0)
            self.assertEqual((row.choice, replay.choice), (1, 1))
            self.assertTrue(row.first_vote)
            self.assertFalse(replay.first_vote)
            self.assertTrue(await candidates(session, 1, banners_only=True))
            key = f"survey:{survey.id}"
            await dismiss_banner(session, 2, "announcement:1")
            self.assertTrue(await candidates(session, 1, banners_only=True))
            await dismiss_banner(session, 1, key)
            await dismiss_banner(session, 1, key)
            self.assertFalse(await candidates(session, 1, banners_only=True))
            self.assertTrue(await candidates(session, 1, survey.id))
            await merge_votes(session, 1, 2)
            await merge_dismissals(session, 1, 2)
            self.assertEqual(await dismissed_banners(session, 2), ["announcement:1", key])
            await merge_grants(session, 1, 2)
            self.assertEqual((await vote(session, self.settings, 2, survey.id, 0)).choice, 1)
            self.assertEqual(await counts(session, survey.id), {1: 1})
            self.assertEqual(await session.scalar(select(func.count()).select_from(RewardGrant)), 1)
            self.assertFalse(await candidates(session, 2, banners_only=True))
            survey.appearance = {"tone": "danger"}
            self.assertTrue(await candidates(session, 2, banners_only=True))
            survey.closed = True
            with self.assertRaisesRegex(ValueError, "survey_closed"):
                await vote(session, self.settings, 2, survey.id, 0)

    async def test_reward_notifications_explain_the_source_and_credited_components(self):
        from aiogram import Bot

        from bot.middlewares.i18n import JsonI18n
        from bot.plugins import PluginContext
        from bot.services.event_reactions import CoreEventReactions
        from db.survey_models import Survey

        settings = settings_stub(
            smtp_delivery_configured=True,
            TELEGRAM_ENABLED=True,
            USER_NOTIFICATION_REFERRALS_TELEGRAM_ENABLED=True,
            USER_NOTIFICATION_REFERRALS_EMAIL_ENABLED=True,
            USER_BALANCE_ENABLED=True,
        )
        bot = AsyncMock(spec=Bot)
        async with self.sessions.begin() as session:
            user = await session.get(User, 1)
            assert user is not None
            user.telegram_id = 1234567
            user.notification_email = "reader@example.test"
            user.language_code = "ru"
            survey = Survey(
                request_key="synthetic-reward-notice",
                question="Планы <на лето>?",
                options=["Да", "Нет"],
                targets=["all"],
                mode="instant",
                benefit={"days": 50, "regular_gb": 2.5, "premium_gb": 1},
            )
            session.add(survey)
            await session.flush()
            grant = await grant_reward(
                session,
                settings,
                user_id=1,
                source="survey",
                event_key=str(survey.id),
                reward=Reward(days=50, regular_bytes=round(2.5 * GIB), premium_bytes=GIB),
            )
        reactions = CoreEventReactions(
            PluginContext(
                settings=settings,
                session_factory=self.sessions,
                bot=bot,
                i18n=JsonI18n(str(LOCALES_DIR)),
            )
        )
        payload = {
            "user_id": 1,
            "grant_id": grant.id,
            "source": "survey",
            "days": 50,
            "regular_bytes": round(2.5 * GIB),
            "premium_bytes": GIB,
            "amount_minor": 0,
            "currency": "",
            "permanent": False,
        }
        with patch(
            "bot.services.event_reactions.send_user_notification_email", AsyncMock()
        ) as email:
            await reactions.on_reward_granted("reward.granted", payload)
            message = (
                "🎁 Награда за участие в опросе «Планы <на лето>?»\n\n"
                "• +50 дней к длительности подписки\n"
                "• +2.5 ГБ обычного трафика\n"
                "• +1 ГБ премиум-трафика"
            )
            bot.send_message.assert_awaited_once_with(1234567, message, parse_mode=None)
            self.assertIn("Планы &lt;на лето&gt;?", email.await_args.kwargs["message_text"])
            for source, reason in (
                ("login_method", "за привязку способа входа"),
                ("referral_inviter", "за покупку подписки приглашённым другом"),
                ("referral_referee", "за покупку подписки по приглашению"),
                ("referral_welcome", "за регистрацию по приглашению"),
                ("plugin", "Вам начислена награда"),
            ):
                with self.subTest(source=source):
                    await reactions.on_reward_granted(
                        "reward.granted",
                        {
                            **payload,
                            "source": source,
                            "days": 0,
                            "regular_bytes": 0,
                            "amount_minor": 15000,
                            "currency": "RUB",
                            "permanent": True,
                        },
                    )
                    actual = bot.send_message.await_args.args[1]
                    self.assertIn(reason, actual)
                    self.assertIn("+150.00 ₽ на личный баланс", actual)
                    self.assertIn("+1 ГБ премиум-трафика (не сгорает при сбросе)", actual)

    async def test_survey_promo_is_issued_once_and_channels_retry_independently(self):
        from aiogram import Bot

        from bot.middlewares.i18n import JsonI18n
        from bot.services.survey_promo_delivery import deliver_next_survey_promo
        from bot.services.surveys import vote
        from db.survey_models import Survey, SurveyPromoDelivery, SurveyRecipient

        settings = settings_stub(
            smtp_delivery_configured=True,
            TELEGRAM_ENABLED=True,
            USER_NOTIFICATION_MARKETING_EMAIL_ENABLED=True,
            USER_NOTIFICATION_MARKETING_TELEGRAM_ENABLED=True,
            SUBSCRIPTION_MINI_APP_URL="https://shop.example.test",
        )
        i18n = JsonI18n(str(LOCALES_DIR))
        async with self.sessions.begin() as session:
            user = await session.get(User, 1)
            assert user is not None
            user.telegram_id = 1234567
            user.notification_email = "reader@example.test"
            user.language_code = "en"
            survey = Survey(
                request_key="synthetic-promo",
                question="Feedback?",
                options=["Yes", "No"],
                targets=["all"],
                mode="promo",
                benefit={"days": 3, "regular_gb": 0, "premium_gb": 0},
            )
            session.add(survey)
            await session.flush()
            session.add(SurveyRecipient(survey_id=survey.id, user_id=1))
            await session.flush()
            receipt = await vote(session, settings, 1, survey.id, 0)
            replay = await vote(session, settings, 1, survey.id, 1)
            code = receipt.promo_code
            assert code is not None
            self.assertEqual(replay.promo_code, code)
            self.assertFalse(replay.first_vote)
            self.assertEqual(
                await session.scalar(select(func.count()).select_from(SurveyPromoDelivery)), 2
            )

        bot = AsyncMock(spec=Bot)
        bot.send_message.side_effect = [RuntimeError("temporary network error"), None]
        with patch(
            "bot.services.survey_promo_delivery.send_user_notification_email",
            AsyncMock(return_value=True),
        ) as send_email:
            for _ in range(2):
                async with self.sessions.begin() as session:
                    self.assertTrue(await deliver_next_survey_promo(session, settings, i18n, bot))
            async with self.sessions.begin() as session:
                self.assertFalse(await deliver_next_survey_promo(session, settings, i18n, bot))
                retry = await session.scalar(
                    select(SurveyPromoDelivery).where(SurveyPromoDelivery.channel == "telegram")
                )
                assert retry is not None
                self.assertIsNone(retry.sent_at)
                retry.next_attempt_at = datetime.now(UTC) - timedelta(seconds=1)
            async with self.sessions.begin() as session:
                self.assertTrue(await deliver_next_survey_promo(session, settings, i18n, bot))
            async with self.sessions.begin() as session:
                self.assertFalse(await deliver_next_survey_promo(session, settings, i18n, bot))

            send_email.assert_awaited_once()
            self.assertIn(code, send_email.await_args.kwargs["message_text"])
            self.assertIn(code, send_email.await_args.kwargs["dashboard_url"])
            self.assertEqual(bot.send_message.await_count, 2)
            self.assertIn(code, bot.send_message.await_args.args[1])
            self.assertIn(
                "Personal promo code for completing the survey", bot.send_message.await_args.args[1]
            )
            self.assertIn("Feedback?", bot.send_message.await_args.args[1])
            self.assertIn("+3 days added to your subscription", bot.send_message.await_args.args[1])

    async def test_questionnaire_starts_at_dispatch_and_rewards_only_completion(self):
        from uuid import uuid4

        from bot.services.surveys import (
            SurveyBody,
            enroll_recipients,
            publish,
            survey_buttons,
            vote,
        )
        from db.dal.survey_dal import question_totals
        from db.models import AdminBroadcast

        questions = [
            {"question": "First?", "options": ["A", "B"]},
            {"question": "Second?", "options": ["X", "Y"]},
        ]
        body = SurveyBody.model_validate(
            {
                "request_key": uuid4(),
                "question": "Experience",
                "options": ["A", "B"],
                "questions": questions,
                "mode": "instant",
                "days": 3,
            }
        )
        async with self.sessions() as session:
            survey = await publish(session, self.settings, 1, body, [])
            self.assertEqual(
                await session.scalar(select(func.count()).select_from(AdminBroadcast)), 0
            )
            self.assertEqual(
                survey_buttons(survey, {"en": "Start"})[0]["section"], f"{survey.id}:start"
            )
            with self.assertRaises(ValueError):
                await vote(session, self.settings, 1, survey.id, 0)
            await enroll_recipients(session, survey.id, [1])
            await enroll_recipients(session, survey.id, [1])
            with self.assertRaises(ValueError):
                await vote(session, self.settings, 1, survey.id, 0, 1)
            partial = await vote(session, self.settings, 1, survey.id, 1)
            self.assertFalse(partial.completed)
            self.assertEqual(await session.scalar(select(func.count()).select_from(RewardGrant)), 0)
            await session.commit()
            survey_id = survey.id
        async with self.sessions.begin() as session:
            replay = await vote(session, self.settings, 1, survey_id, 0)
            self.assertEqual(replay.answers, [1])
            final = await vote(session, self.settings, 1, survey_id, 0, 1)
            self.assertTrue(final.completed)
            self.assertEqual(final.answers, [1, 0])
            self.assertFalse((await vote(session, self.settings, 1, survey_id, 1, 1)).first_vote)
            self.assertEqual(await session.scalar(select(func.count()).select_from(RewardGrant)), 1)
            self.assertEqual(await question_totals(session, survey), [[0, 1], [1, 0]])

    async def test_survey_draft_edit_and_single_balance_credit(self):
        from uuid import uuid4

        from bot.services.surveys import (
            SurveyBody,
            SurveyEditBody,
            edit_survey,
            enroll_recipients,
            publish,
            survey_revision,
            vote,
        )
        from db.survey_models import Survey

        body = SurveyBody(request_key=uuid4(), question="Original", options=["A", "B"])
        async with self.sessions() as session:
            survey = await publish(session, self.settings, 1, body, [])
            survey_id = survey.id
            edit = SurveyEditBody.model_validate(
                {
                    **body.model_dump(),
                    "mode": "instant",
                    "amount_minor": 5025,
                    "currency": self.settings.balance_settings.currency,
                    "question": "Edited",
                    "survey_id": survey_id,
                    "revision": survey_revision(survey),
                }
            )
            with self.assertRaisesRegex(ValueError, "survey_balance_unavailable"):
                await edit_survey(session, settings_stub(USER_BALANCE_ENABLED=False), edit)
            updated = await edit_survey(session, self.settings, edit)
            self.assertEqual(updated.question, "Edited")
            version = survey_revision(updated)
            await session.refresh(updated)
            self.assertEqual(survey_revision(updated), version)
            self.assertEqual((await edit_survey(session, self.settings, edit)).id, survey_id)
            with self.assertRaisesRegex(ValueError, "survey_changed"):
                await edit_survey(
                    session, self.settings, edit.model_copy(update={"question": "Stale"})
                )
            await enroll_recipients(session, survey_id, [1])
            await session.commit()
        async with self.sessions.begin() as session:
            with self.assertRaisesRegex(ValueError, "survey_in_use"):
                await edit_survey(session, self.settings, edit)
            survey = await session.get(Survey, survey_id)
            self.assertEqual(survey.benefit["amount_minor"], 5025)
        async with self.sessions() as session:
            with self.assertRaisesRegex(ValueError, "survey_balance_unavailable"):
                await vote(session, settings_stub(USER_BALANCE_ENABLED=False), 1, survey_id, 0)
            await session.rollback()
        async with self.sessions.begin() as session:
            self.assertTrue((await vote(session, self.settings, 1, survey_id, 1)).first_vote)
        async with self.sessions.begin() as session:
            self.assertFalse((await vote(session, self.settings, 1, survey_id, 0)).first_vote)
            self.assertEqual(
                (await session.scalars(select(UserBalanceLedgerEntry.amount_minor))).all(), [5025]
            )
            self.assertEqual(await session.scalar(select(func.count()).select_from(RewardGrant)), 1)

    async def test_final_survey_vote_keeps_the_promised_currency_across_an_await(self):
        from uuid import uuid4

        from bot.services.surveys import SurveyBody, enroll_recipients, publish, vote
        from db.dal import reward_dal
        from db.survey_models import SurveyRecipient

        body = SurveyBody.model_validate(
            {
                "request_key": uuid4(),
                "question": "Feedback",
                "options": ["A", "B"],
                "questions": [
                    {"question": "Step one", "options": ["A", "B"]},
                    {"question": "Step two", "options": ["C", "D"]},
                ],
                "mode": "instant",
                "amount_minor": 5025,
                "currency": "RUB",
            }
        )
        async with self.sessions() as session:
            survey = await publish(session, self.settings, 1, body, [])
            sid = survey.id
            await enroll_recipients(session, sid, [1])
            await session.commit()
        async with self.sessions.begin() as session:
            partial = await vote(session, self.settings, 1, sid, 0)
            self.assertEqual(
                (partial.completed, partial.amount_minor, partial.currency), (False, 0, "")
            )

        original_lookup = reward_dal.grant_for_event

        async def change_currency_during_lookup(*args):
            result = await original_lookup(*args)
            self.settings.USER_BALANCE_CURRENCY = "JPY"
            return result

        async with self.sessions.begin() as session:
            with (
                patch.object(
                    reward_dal, "grant_for_event", side_effect=change_currency_during_lookup
                ),
                self.assertRaisesRegex(ValueError, "survey_balance_unavailable"),
            ):
                await vote(session, self.settings, 1, sid, 1, step=1)
            recipient = await session.get(SurveyRecipient, (sid, 1))
            self.assertEqual((recipient.answers, recipient.choice), ([0], None))
            self.assertIsNone(await session.scalar(select(RewardGrant)))
            self.assertIsNone(await session.scalar(select(UserBalanceLedgerEntry)))
        self.settings.USER_BALANCE_CURRENCY = "RUB"
        async with self.sessions.begin() as session:
            receipt = await vote(session, self.settings, 1, sid, 1, step=1)
            self.assertEqual(
                (receipt.amount_minor, receipt.currency, receipt.completed), (5025, "RUB", True)
            )
        self.settings.USER_BALANCE_CURRENCY = "JPY"
        async with self.sessions.begin() as session:
            replay = await vote(session, self.settings, 1, sid, 0, step=1)
            self.assertEqual(
                (replay.amount_minor, replay.currency, replay.first_vote), (5025, "RUB", False)
            )
            ledger = (await session.scalars(select(UserBalanceLedgerEntry))).one()
            grant = (await session.scalars(select(RewardGrant))).one()
            self.assertEqual((ledger.amount_minor, ledger.currency), (5025, "RUB"))
            self.assertEqual((grant.amount_minor, grant.currency), (5025, "RUB"))

    async def test_survey_publication_is_atomic_and_retry_returns_same_broadcast(self):
        from uuid import uuid4

        from bot.services.surveys import SurveyBody, publish, vote
        from db.models import AdminBroadcast
        from db.survey_models import Survey

        body = SurveyBody(
            request_key=uuid4(),
            question="Choose",
            options=["One", "Two"],
            targets=["all"],
            mode="promo",
            days=2,
        )
        async with self.sessions() as session:
            one = await publish(session, self.settings, 1, body, [1, 2])
            two = await publish(session, self.settings, 1, body, [1, 2])
            self.assertEqual(one.id, two.id)
            from bot.services.audience_segmentation import AudienceSegmentationService
            from bot.services.message_composition import (
                MessageButtonInput,
                resolve_message_buttons,
                telegram_markup_for_buttons,
            )

            recipients = await AudienceSegmentationService(self.sessions).resolve_user_ids(
                f"survey:{one.id}"
            )
            self.assertEqual(set(recipients), {1, 2})
            buttons = resolve_message_buttons(
                [MessageButtonInput(kind="survey_vote", label="Two", section=f"{one.id}:1")],
                mini_app_url=None,
                bot_username=None,
            )
            markup = telegram_markup_for_buttons(buttons)
            self.assertEqual(markup.inline_keyboard[0][0].callback_data, f"survey:{one.id}:1")
            self.assertEqual(
                await session.scalar(select(func.count()).select_from(AdminBroadcast)), 1
            )
            promo = (await vote(session, self.settings, 1, one.id, 0)).promo_code
            self.assertTrue(promo)
            self.assertEqual((await vote(session, self.settings, 1, one.id, 1)).promo_code, promo)
            survey = await session.get(Survey, one.id)
            survey.closed = True
            await session.flush()
            with self.assertRaisesRegex(ValueError, "survey_closed"):
                await vote(session, self.settings, 2, one.id, 1)

    async def test_survey_audience_edits_control_listing_and_voting_keep_progress(self):
        from uuid import uuid4

        from bot.services.audience_segmentation import AudienceSegmentationService
        from bot.services.surveys import (
            SurveyAudienceBody,
            SurveyBody,
            available_surveys,
            edit_survey_audience,
            enroll_recipients,
            publish,
            survey_revision,
            vote,
        )
        from db.dal.broadcast_audience_dal import set_user_exclusions

        audiences = AudienceSegmentationService(self.sessions)
        async with self.sessions.begin() as session:
            await set_user_exclusions(session, 2, set(), {"never"})
        async with self.sessions() as session:
            survey = await publish(
                session,
                self.settings,
                1,
                SurveyBody(
                    request_key=uuid4(),
                    question="Experience",
                    options=["A", "B"],
                    audience_targets=["never"],
                    questions=[
                        {"question": "First?", "options": ["A", "B"]},
                        {"question": "Next?", "options": ["C", "D"]},
                    ],
                ),
                [],
            )
            survey_id = survey.id
            assert (await available_surveys(session, audiences, 1))[0][0].id == survey_id
            assert await available_surveys(session, audiences, 2, survey_id) == []
            with self.assertRaisesRegex(ValueError, "survey_unavailable"):
                await vote(session, self.settings, 2, survey_id, 0, audience_service=audiences)
            partial = await vote(
                session, self.settings, 1, survey_id, 1, audience_service=audiences
            )
            assert partial.answers == [1]
            await session.commit()

            async def change(targets):
                await edit_survey_audience(
                    session,
                    SurveyAudienceBody(
                        survey_id=survey_id,
                        revision=survey_revision(survey),
                        audience_targets=targets,
                    ),
                )
                await session.commit()

            await change([])
            assert (await available_surveys(session, audiences, 2))[0][0].id == survey_id
            await change(None)
            assert await available_surveys(session, audiences, 1) == []
            with self.assertRaisesRegex(ValueError, "survey_unavailable"):
                await vote(session, self.settings, 1, survey_id, 0, step=1)
            await enroll_recipients(session, survey_id, [1])
            final = await vote(session, self.settings, 1, survey_id, 0, step=1)
            assert final.completed and final.answers == [1, 0]
            assert not await available_surveys(session, audiences, 1, banners_only=True)
            assert await available_surveys(session, audiences, 1, survey_id)

    async def test_recovered_broadcast_invites_recipients_outside_the_survey_audience(self):
        from uuid import uuid4

        from bot.middlewares.i18n import JsonI18n
        from bot.services.admin_broadcast_delivery import AdminBroadcastDeliveryService
        from bot.services.audience_segmentation import AudienceSegmentationService
        from bot.services.surveys import available_surveys, vote
        from db.dal import broadcast_dal
        from db.dal.broadcast_audience_dal import set_user_exclusions
        from db.survey_models import Survey

        async with self.sessions() as session:
            for user in await session.scalars(select(User)):
                user.telegram_id = 100 + user.user_id
            survey = Survey(
                request_key=str(uuid4()),
                question="Experience",
                options=["A", "B"],
                targets=[],
                audience_targets=[],
                mode="none",
                benefit={"days": 0, "regular_gb": 0, "premium_gb": 0},
            )
            session.add(survey)
            session.add(User(user_id=3))
            await session.flush()
            survey_id = survey.id
            broadcast = await broadcast_dal.create_broadcast(
                session,
                actor_id=None,
                target="all",
                user_ids=[1, 2],
                channels=["telegram"],
                exclude_blocked_telegram=False,
                texts={"en": "Survey"},
                email_subjects={},
                buttons=[],
                survey_id=survey.id,
                scheduled_at=datetime.now(UTC),
            )
            broadcast.status = "running"
            deliveries = await broadcast_dal.add_deliveries(
                session,
                broadcast,
                [
                    {"user_id": uid, "channel": "telegram", "destination": str(100 + uid)}
                    for uid in (1, 2)
                ],
            )
            for delivery in deliveries:
                await broadcast_dal.mark_delivery_queued(session, int(delivery.delivery_id))
            assert await broadcast_dal.recover_interrupted_broadcasts(session) == 2
            survey.audience_targets = ["never"]
            for uid in (2, 3):
                await set_user_exclusions(session, uid, set(), {"never"})
            broadcast.status = "running"
            await session.commit()

        audiences = AudienceSegmentationService(self.sessions)
        async with self.sessions() as session:
            assert await available_surveys(session, audiences, 1, survey_id)
            assert not await available_surveys(session, audiences, 2, survey_id)
            assert not await available_surveys(session, audiences, 3, survey_id)
            with self.assertRaisesRegex(ValueError, "survey_unavailable"):
                await vote(session, self.settings, 2, survey_id, 0, audience_service=audiences)
        service = AdminBroadcastDeliveryService(
            settings=self.settings,
            session_factory=self.sessions,
            i18n=JsonI18n(str(LOCALES_DIR), default="en"),
            audience_service=audiences,
            queue_manager=None,
            bot_username=None,
        )
        pending = await service._prepare_deliveries(broadcast, [1, 2], ["telegram"])
        assert [int(delivery.user_id) for delivery in pending] == [1, 2]
        async with self.sessions() as session:
            invited = await available_surveys(session, audiences, 2, survey_id)
            assert invited
            recipient = invited[0][1]
            assert recipient is not None and recipient.invited
            assert not await available_surveys(session, audiences, 3, survey_id)
            assert (
                await vote(session, self.settings, 2, survey_id, 1, audience_service=audiences)
            ).completed


def test_journal_grant_id_reads_only_the_line_prefix():
    assert journal_grant_id("reward.granted", "#12 · survey · 3 days") == 12
    assert journal_grant_id("reward.granted", "survey #12 · 3 days") is None
    assert journal_grant_id("reward.granted", None) is None
    assert journal_grant_id("command:/start", "#12 · survey · 3 days") is None
