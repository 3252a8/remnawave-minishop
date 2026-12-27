import unittest
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

from sqlalchemy import Select
from sqlalchemy.dialects import postgresql
from sqlalchemy.sql.dml import Delete, Update

from db.dal import subscription_dal, user_dal
from db.models import PromoCodeActivation, User


class FakeResult:
    def __init__(self, scalar_value=None, rowcount=1):
        self._scalar_value = scalar_value
        self.rowcount = rowcount

    def scalar_one_or_none(self):
        return self._scalar_value

    def scalar_one(self):
        return self._scalar_value

    def __iter__(self):
        return iter(self.all())

    def scalars(self):
        return self

    def all(self):
        if self._scalar_value is None:
            return []
        if isinstance(self._scalar_value, list):
            return self._scalar_value
        return [self._scalar_value]

    def one(self):
        return self._scalar_value


class UserDalStatisticsTests(unittest.IsolatedAsyncioTestCase):
    async def test_get_enhanced_user_statistics_splits_paid_trial_and_free_users(self):
        session = SimpleNamespace(
            execute=AsyncMock(
                side_effect=[
                    FakeResult((10, 1, 2, 3)),
                    FakeResult((8, 4, 2, 2)),
                    FakeResult(3),
                ]
            )
        )

        stats = await user_dal.get_enhanced_user_statistics(session)

        self.assertEqual(
            stats,
            {
                "total_users": 10,
                "banned_users": 1,
                "active_today": 2,
                "active_subscriptions": 8,
                "paid_subscriptions": 4,
                "trial_users": 2,
                "free_subscription_users": 2,
                "inactive_users": 2,
                "expired_subscription_users": 3,
                "referral_users": 3,
            },
        )

        stmt = session.execute.await_args_list[1].args[0]
        sql = str(
            stmt.compile(
                dialect=postgresql.dialect(),
                compile_kwargs={"literal_binds": True},
            )
        ).upper()
        self.assertIn("GROUP BY SUBSCRIPTIONS.USER_ID", sql)
        self.assertIn("SUBSCRIPTIONS.PROVIDER", sql)
        self.assertIn("TRIAL", sql)


class UserDalReferralTests(unittest.IsolatedAsyncioTestCase):
    async def test_get_users_referred_by_filters_with_pagination(self):
        invited = [SimpleNamespace(user_id=1001), SimpleNamespace(user_id=1002)]
        session = SimpleNamespace(execute=AsyncMock(return_value=FakeResult(invited)))

        result = await user_dal.get_users_referred_by(session, 42, limit=2, offset=10)

        self.assertEqual(result, invited)
        stmt = session.execute.await_args.args[0]
        sql = str(
            stmt.compile(
                dialect=postgresql.dialect(),
                compile_kwargs={"literal_binds": True},
            )
        ).upper()
        self.assertIn("REFERRED_BY_ID = 42", sql)
        self.assertIn("ORDER BY", sql)
        self.assertIn("LIMIT 2", sql)
        self.assertIn("OFFSET 10", sql)

    async def test_count_users_referred_by_counts_matching_rows(self):
        session = SimpleNamespace(execute=AsyncMock(return_value=FakeResult(3)))

        result = await user_dal.count_users_referred_by(session, 42)

        self.assertEqual(result, 3)
        stmt = session.execute.await_args.args[0]
        sql = str(
            stmt.compile(
                dialect=postgresql.dialect(),
                compile_kwargs={"literal_binds": True},
            )
        ).upper()
        self.assertIn("COUNT", sql)
        self.assertIn("REFERRED_BY_ID = 42", sql)

    async def test_get_referrer_for_user_uses_referred_by_id(self):
        referrer = SimpleNamespace(user_id=7)
        session = SimpleNamespace(execute=AsyncMock(return_value=FakeResult(referrer)))

        result = await user_dal.get_referrer_for_user(
            session, SimpleNamespace(user_id=42, referred_by_id=7)
        )

        self.assertIs(result, referrer)

    async def test_mark_trial_eligibility_reset_updates_user_marker(self):
        reset_at = datetime(2026, 6, 1, tzinfo=UTC)
        session = SimpleNamespace(execute=AsyncMock(return_value=FakeResult(rowcount=1)))

        result = await user_dal.mark_trial_eligibility_reset(session, 42, reset_at=reset_at)

        self.assertEqual(result, reset_at)
        stmt = session.execute.await_args.args[0]
        sql = str(
            stmt.compile(
                dialect=postgresql.dialect(),
                compile_kwargs={"literal_binds": True},
            )
        ).upper()
        self.assertIn("UPDATE USERS", sql)
        self.assertIn("TRIAL_ELIGIBILITY_RESET_AT", sql)
        self.assertIn("USER_ID = 42", sql)


class SubscriptionDalTrialEligibilityTests(unittest.IsolatedAsyncioTestCase):
    async def test_trial_blocking_history_honors_user_reset_marker(self):
        session = SimpleNamespace(execute=AsyncMock(return_value=FakeResult(7)))

        result = await subscription_dal.has_trial_blocking_subscription_for_user(session, 42)

        self.assertTrue(result)
        stmt = session.execute.await_args.args[0]
        sql = str(
            stmt.compile(
                dialect=postgresql.dialect(),
                compile_kwargs={"literal_binds": True},
            )
        ).upper()
        self.assertIn("TRIAL_ELIGIBILITY_RESET_AT", sql)
        self.assertIn("SUBSCRIPTIONS.IS_ACTIVE = TRUE", sql)
        self.assertIn("PANEL_UPDATE_FAILED", sql)
        self.assertIn("COALESCE(SUBSCRIPTIONS.START_DATE, SUBSCRIPTIONS.END_DATE)", sql)
        self.assertIn("SUBSCRIPTIONS.USER_ID = 42", sql)


class UserDalMergeTests(unittest.IsolatedAsyncioTestCase):
    async def test_get_panel_user_uuids_for_user_includes_subscription_fallbacks_once(self):
        main_uuid = "11111111-1111-4111-8111-111111111111"
        subscription_uuid = "22222222-2222-4222-8222-222222222222"
        user = SimpleNamespace(user_id=42, panel_user_uuid=main_uuid)
        session = SimpleNamespace(
            get=AsyncMock(return_value=None),
            execute=AsyncMock(
                return_value=FakeResult(
                    [
                        main_uuid,
                        subscription_uuid,
                        subscription_uuid,
                        "00042",
                        "legacy-import-user-42",
                        "",
                    ]
                )
            ),
        )

        result = await user_dal.get_panel_user_uuids_for_user(session, 42, user=user)

        self.assertEqual(result, [main_uuid, subscription_uuid, "42"])
        stmt = session.execute.await_args.args[0]
        sql = str(
            stmt.compile(
                dialect=postgresql.dialect(),
                compile_kwargs={"literal_binds": True},
            )
        )
        self.assertIn("subscriptions", sql)
        self.assertIn("42", sql)

    async def test_delete_user_and_relations_cleans_dependent_tables_before_parents(self):
        user = SimpleNamespace(user_id=42)
        session = SimpleNamespace(
            get=AsyncMock(return_value=None),
            execute=AsyncMock(side_effect=lambda stmt: FakeResult()),
            delete=AsyncMock(),
            flush=AsyncMock(),
        )

        with patch("db.dal.user_delete_dal.get_user_by_id", AsyncMock(return_value=user)) as lookup:
            deleted = await user_dal.delete_user_and_relations(session, 42)

        lookup.assert_awaited_once_with(session, 42)
        self.assertTrue(deleted)

        delete_tables = []
        update_tables = []
        for call in session.execute.await_args_list:
            stmt = call.args[0]
            if isinstance(stmt, Delete):
                delete_tables.append(stmt.table.name)
            elif isinstance(stmt, Update):
                update_tables.append(stmt.table.name)

        self.assertLess(delete_tables.index("traffic_topups"), delete_tables.index("payments"))
        self.assertLess(delete_tables.index("traffic_topups"), delete_tables.index("subscriptions"))
        self.assertLess(
            delete_tables.index("hwid_device_purchases"),
            delete_tables.index("payments"),
        )
        self.assertLess(delete_tables.index("tariff_changes"), delete_tables.index("payments"))
        self.assertLess(
            delete_tables.index("traffic_warnings"),
            delete_tables.index("subscriptions"),
        )
        self.assertLess(
            delete_tables.index("subscription_notifications"),
            delete_tables.index("subscriptions"),
        )
        self.assertLess(
            delete_tables.index("promo_code_activations"),
            delete_tables.index("payments"),
        )
        self.assertLess(
            delete_tables.index("support_ticket_messages"),
            delete_tables.index("support_tickets"),
        )
        self.assertIn("support_ticket_messages", update_tables)
        self.assertEqual(update_tables.count("message_logs"), 2)
        self.assertNotIn("message_logs", delete_tables)
        self.assertIn("email_verification_codes", delete_tables)
        self.assertIn("legacy_referral_codes", delete_tables)
        self.assertIn("legacy_import_mappings", delete_tables)
        for anchor in (
            "auto_renew_cycles",
            "wata_subscriptions",
            "rollypay_subscriptions",
            "platega_subscriptions",
        ):
            self.assertLess(delete_tables.index(anchor), delete_tables.index("payments"))
        for retained in ("tribute_entitlements", "tribute_product_purchases", "promo_codes"):
            self.assertIn(retained, update_tables)
        session.delete.assert_awaited_once_with(user)
        session.flush.assert_awaited_once()

    async def test_get_user_ids_without_active_subscription_uses_left_join_null_check(self):
        session = SimpleNamespace(
            get=AsyncMock(return_value=None),
            execute=AsyncMock(return_value=FakeResult([2, 3])),
        )

        result = await user_dal.get_user_ids_without_active_subscription(session)

        self.assertEqual(result, [2, 3])
        stmt = session.execute.await_args.args[0]
        sql = str(
            stmt.compile(
                dialect=postgresql.dialect(),
                compile_kwargs={"literal_binds": True},
            )
        ).upper()
        self.assertIn("LEFT OUTER JOIN", sql)
        self.assertIn("IS NULL", sql)

    async def test_count_users_with_expired_subscription_excludes_currently_active(self):
        session = SimpleNamespace(execute=AsyncMock(return_value=FakeResult(4)))

        result = await user_dal.count_users_with_expired_subscription(session)

        self.assertEqual(result, 4)
        stmt = session.execute.await_args.args[0]
        sql = str(
            stmt.compile(
                dialect=postgresql.dialect(),
                compile_kwargs={"literal_binds": True},
            )
        ).upper()
        self.assertIn("EXISTS", sql)
        self.assertIn("EXPIRED", sql)
        self.assertIn("END_DATE <=", sql)
        self.assertIn("NOT (EXISTS", sql)
        self.assertIn("USERS.IS_BANNED IS NOT TRUE", sql)

    async def test_get_user_ids_with_expired_subscription_excludes_banned_users(self):
        session = SimpleNamespace(execute=AsyncMock(return_value=FakeResult([2, 3])))

        result = await user_dal.get_user_ids_with_expired_subscription(session)

        self.assertEqual(result, [2, 3])
        stmt = session.execute.await_args.args[0]
        sql = str(
            stmt.compile(
                dialect=postgresql.dialect(),
                compile_kwargs={"literal_binds": True},
            )
        ).upper()
        self.assertIn("USERS.IS_BANNED = FALSE", sql)
        self.assertIn("EXPIRED", sql)
        self.assertIn("NOT (EXISTS", sql)

    async def test_merge_users_uses_bulk_updates_for_related_tables(self):
        source = SimpleNamespace(
            user_id=1,
            email="source@example.com",
            telegram_id=111,
            panel_user_uuid="panel-source",
            email_verified_at=datetime.now(UTC),
            username="source-user",
            first_name="Source",
            last_name="User",
            language_code="ru",
            telegram_photo_url="https://example.com/source.jpg",
            channel_subscription_verified=True,
            channel_subscription_checked_at=datetime.now(UTC),
            channel_subscription_observation_order=21,
            channel_subscription_verified_for=1,
            lifetime_used_traffic_bytes=512,
            referred_by_id=999,
            referral_code="SRC123",
        )
        target = SimpleNamespace(
            user_id=2,
            email=None,
            telegram_id=None,
            panel_user_uuid=None,
            email_verified_at=None,
            username=None,
            first_name=None,
            last_name=None,
            language_code=None,
            telegram_photo_url=None,
            channel_subscription_verified=False,
            channel_subscription_checked_at=None,
            channel_subscription_observation_order=0,
            channel_subscription_verified_for=None,
            lifetime_used_traffic_bytes=128,
            referred_by_id=None,
            referral_code=None,
        )

        flush_states = []

        async def _flush():
            flush_states.append((source.panel_user_uuid, target.panel_user_uuid))

        session = SimpleNamespace(
            get=AsyncMock(return_value=None),
            execute=AsyncMock(side_effect=lambda stmt: FakeResult()),
            add=Mock(),
            delete=AsyncMock(),
            flush=AsyncMock(side_effect=_flush),
            refresh=AsyncMock(),
        )

        with (
            patch("db.dal.user_merge_dal.defer_event_until_commit", Mock()),
            patch(
                "db.dal.user_merge_dal._lock_users_for_merge",
                AsyncMock(return_value=(source, target)),
            ),
            patch("db.dal.user_merge_dal._get_active_subscription_for_user", return_value=None),
            patch("db.dal.user_merge_dal._get_latest_subscription_for_user", return_value=None),
        ):
            merged = await user_dal.merge_users(
                session,
                source_user_id=source.user_id,
                target_user_id=target.user_id,
            )

        self.assertIs(merged, target)
        self.assertEqual(flush_states[0], (None, None))
        self.assertEqual(flush_states[-1], (None, "panel-source"))

        update_tables = []
        delete_tables = []
        for call in session.execute.await_args_list:
            stmt = call.args[0]
            if isinstance(stmt, Update):
                update_tables.append(stmt.table.name)
            elif isinstance(stmt, Delete):
                delete_tables.append(stmt.table.name)

        self.assertIn("user_billing", update_tables)
        self.assertIn("ad_attributions", update_tables)
        self.assertIn("subscriptions", update_tables)
        self.assertIn("payments", update_tables)
        self.assertIn("promo_code_activations", update_tables)
        self.assertIn("user_payment_methods", update_tables)
        self.assertIn("legacy_referral_codes", update_tables)
        self.assertIn("legacy_import_mappings", update_tables)
        self.assertIn("message_logs", update_tables)
        self.assertIn("support_tickets", update_tables)
        self.assertIn("support_ticket_messages", update_tables)
        self.assertIn("email_verification_codes", update_tables)
        self.assertIn("users", update_tables)
        self.assertIn("user_payment_methods", delete_tables)
        self.assertNotIn("promo_code_activations", delete_tables)
        self.assertNotIn("support_tickets", delete_tables)
        session.delete.assert_awaited_once_with(source)

    async def test_merge_users_reassigns_support_history_before_deleting_source(self):
        """A source account that opened a support ticket must still merge.

        ``support_tickets.user_id`` and ``support_ticket_messages.author_user_id``
        are plain foreign keys with no ``ON DELETE`` clause, and ``User`` declares
        no relationship for them, so nothing reassigns or cascades them
        implicitly. Deleting the source row while a ticket still points at it
        raises ``ForeignKeyViolationError`` and the whole merge is rolled back --
        the user simply cannot link their email. The same holds for
        ``email_verification_codes.target_user_id``.
        """

        source = SimpleNamespace(
            user_id=-8795979672785453,
            email="user@example.com",
            telegram_id=None,
            panel_user_uuid=None,
            email_verified_at=datetime.now(UTC),
            username=None,
            first_name=None,
            last_name=None,
            language_code="ru",
            telegram_photo_url=None,
            channel_subscription_verified=None,
            channel_subscription_checked_at=None,
            channel_subscription_observation_order=0,
            channel_subscription_verified_for=None,
            lifetime_used_traffic_bytes=None,
            referred_by_id=None,
            referral_code="YESHX7KVN",
        )
        target = SimpleNamespace(
            user_id=850641041,
            email=None,
            telegram_id=850641041,
            panel_user_uuid="panel-target",
            email_verified_at=None,
            username="avtozen",
            first_name="Target",
            last_name=None,
            language_code="ru",
            telegram_photo_url=None,
            channel_subscription_verified=None,
            channel_subscription_checked_at=None,
            channel_subscription_observation_order=0,
            channel_subscription_verified_for=None,
            lifetime_used_traffic_bytes=None,
            referred_by_id=None,
            referral_code=None,
        )

        events: list[str] = []

        async def _execute(stmt):
            if isinstance(stmt, Update):
                events.append(f"update:{stmt.table.name}")
            elif isinstance(stmt, Delete):
                events.append(f"delete:{stmt.table.name}")
            return FakeResult()

        async def _delete(obj):
            events.append("delete_source_row")

        session = SimpleNamespace(
            get=AsyncMock(return_value=None),
            execute=AsyncMock(side_effect=_execute),
            add=Mock(),
            delete=AsyncMock(side_effect=_delete),
            flush=AsyncMock(),
            refresh=AsyncMock(),
        )

        with (
            patch("db.dal.user_merge_dal.defer_event_until_commit", Mock()),
            patch(
                "db.dal.user_merge_dal._lock_users_for_merge",
                AsyncMock(return_value=(source, target)),
            ),
            patch("db.dal.user_merge_dal._get_active_subscription_for_user", return_value=None),
            patch("db.dal.user_merge_dal._get_latest_subscription_for_user", return_value=None),
        ):
            await user_dal.merge_users(
                session,
                source_user_id=source.user_id,
                target_user_id=target.user_id,
                reason="email_link",
            )

        source_row_delete = events.index("delete_source_row")
        for table in (
            "support_tickets",
            "support_ticket_messages",
            "email_verification_codes",
        ):
            with self.subTest(table=table):
                self.assertIn(
                    f"update:{table}",
                    events,
                    f"{table} rows are never moved off the source account",
                )
                self.assertLess(
                    events.index(f"update:{table}"),
                    source_row_delete,
                    f"{table} must be reassigned before the source row is deleted",
                )

        statements = [call.args[0] for call in session.execute.await_args_list]
        by_table = {stmt.table.name: stmt for stmt in statements if isinstance(stmt, Update)}
        ticket_sql = str(
            by_table["support_tickets"].compile(
                dialect=postgresql.dialect(),
                compile_kwargs={"literal_binds": True},
            )
        ).upper()
        self.assertIn(f"SET USER_ID={target.user_id}", ticket_sql.replace(" = ", "="))
        self.assertIn(f"USER_ID = {source.user_id}", ticket_sql)

    async def test_merge_users_preserves_shared_promo_redemptions(self):
        source = User(user_id=1, email="source@example.com", language_code="ru")
        target = User(user_id=2, email="target@example.com", language_code="ru")

        def execute(statement):
            if isinstance(statement, Select) and any(
                description.get("entity") is PromoCodeActivation
                for description in statement.column_descriptions
            ):
                return FakeResult(99)
            return FakeResult()

        session = SimpleNamespace(
            get=AsyncMock(return_value=None),
            execute=AsyncMock(side_effect=execute),
            scalar=AsyncMock(return_value=None),
            add=Mock(),
            delete=AsyncMock(),
            flush=AsyncMock(),
            refresh=AsyncMock(),
        )

        with (
            patch("db.dal.user_merge_dal.defer_event_until_commit", Mock()),
            patch(
                "db.dal.user_merge_dal._lock_users_for_merge",
                AsyncMock(return_value=(source, target)),
            ),
            patch("db.dal.user_merge_dal._get_active_subscription_for_user", return_value=None),
            patch("db.dal.user_merge_dal._get_latest_subscription_for_user", return_value=None),
        ):
            merged = await user_dal.merge_users(
                session,
                source_user_id=source.user_id,
                target_user_id=target.user_id,
            )

        self.assertIs(merged, target)
        session.delete.assert_awaited_once_with(source)
        statements = [call.args[0] for call in session.execute.await_args_list]
        self.assertEqual(
            sum(
                isinstance(statement, Update) and statement.table.name == "promo_code_activations"
                for statement in statements
            ),
            2,
        )
        self.assertFalse(
            any(
                isinstance(statement, Delete) and statement.table.name == "promo_code_activations"
                for statement in statements
            )
        )

    async def test_merge_users_moves_active_email_subscription_onto_expired_telegram_account(self):
        before = datetime.now(UTC)
        source = SimpleNamespace(
            user_id=-100,
            email="paid@example.com",
            telegram_id=None,
            panel_user_uuid="panel-email",
            email_verified_at=before,
            username=None,
            first_name=None,
            last_name=None,
            language_code="ru",
            telegram_photo_url=None,
            channel_subscription_verified=False,
            channel_subscription_checked_at=None,
            channel_subscription_observation_order=0,
            channel_subscription_verified_for=None,
            lifetime_used_traffic_bytes=0,
            referred_by_id=None,
            referral_code=None,
        )
        target = SimpleNamespace(
            user_id=42,
            email=None,
            telegram_id=42,
            panel_user_uuid="panel-telegram",
            email_verified_at=None,
            username="old",
            first_name=None,
            last_name=None,
            language_code="ru",
            telegram_photo_url=None,
            channel_subscription_verified=False,
            channel_subscription_checked_at=None,
            channel_subscription_observation_order=0,
            channel_subscription_verified_for=None,
            lifetime_used_traffic_bytes=0,
            referred_by_id=None,
            referral_code=None,
        )
        source_active_sub = SimpleNamespace(
            subscription_id=100,
            end_date=before + timedelta(days=30),
            duration_months=1,
            provider="stripe",
            is_active=True,
            skip_notifications=False,
            last_notification_sent=before,
            status_from_panel="ACTIVE",
            panel_user_uuid="panel-email",
        )
        expired_target_sub = SimpleNamespace(
            subscription_id=200,
            end_date=before - timedelta(days=3),
            duration_months=1,
            provider="yookassa",
            is_active=False,
            skip_notifications=False,
            last_notification_sent=before,
            status_from_panel="EXPIRED",
            panel_user_uuid="panel-telegram",
        )
        session = SimpleNamespace(
            get=AsyncMock(return_value=None),
            execute=AsyncMock(side_effect=lambda stmt: FakeResult()),
            add=Mock(),
            delete=AsyncMock(),
            flush=AsyncMock(),
            refresh=AsyncMock(),
        )

        async def fake_get_active_subscription(_session, user_id, panel_user_uuid=None):
            if user_id == source.user_id and panel_user_uuid == source.panel_user_uuid:
                return source_active_sub
            return None

        async def fake_get_latest_subscription(_session, user_id, panel_user_uuid=None, **_kwargs):
            if user_id == target.user_id and panel_user_uuid == target.panel_user_uuid:
                return expired_target_sub
            return None

        with (
            patch("db.dal.user_merge_dal.defer_event_until_commit", Mock()),
            patch(
                "db.dal.user_merge_dal._lock_users_for_merge",
                AsyncMock(return_value=(source, target)),
            ),
            patch(
                "db.dal.user_merge_dal._get_active_subscription_for_user",
                side_effect=fake_get_active_subscription,
            ),
            patch(
                "db.dal.user_merge_dal._get_latest_subscription_for_user",
                side_effect=fake_get_latest_subscription,
            ),
        ):
            merged = await user_dal.merge_users(
                session,
                source_user_id=source.user_id,
                target_user_id=target.user_id,
            )

        self.assertIs(merged, target)
        self.assertEqual(target.email, "paid@example.com")
        self.assertTrue(expired_target_sub.is_active)
        self.assertEqual(expired_target_sub.status_from_panel, "ACTIVE_EXTENDED_BY_MERGE")
        self.assertIsNone(expired_target_sub.last_notification_sent)
        self.assertGreater(expired_target_sub.end_date, before + timedelta(days=29))
        self.assertLess(expired_target_sub.end_date, before + timedelta(days=31))
        self.assertFalse(source_active_sub.is_active)
        self.assertTrue(source_active_sub.skip_notifications)
        self.assertEqual(source_active_sub.status_from_panel, "MERGED_INTO_ACCOUNT")


class RegistrationConflictTests(unittest.IsolatedAsyncioTestCase):
    async def test_conflict_returns_identity_owner_without_registering_again(self):
        for data, lookup in [
            ({"telegram_id": 987}, "get_user_by_telegram_id"),
            (
                {"email": "user@example.org", "email_verified_at": datetime.now(UTC)},
                "get_user_by_email",
            ),
        ]:
            result = Mock()
            result.first.return_value = None
            session = SimpleNamespace(execute=AsyncMock(return_value=result))
            existing = SimpleNamespace(user_id=42)
            with (
                patch.object(user_dal, "generate_account_user_id", AsyncMock(return_value=100)),
                patch.object(user_dal, lookup, AsyncMock(return_value=existing)),
            ):
                user, created = await user_dal.create_user(
                    session, {**data, "referral_code": "example"}
                )
            self.assertIs(user, existing)
            self.assertFalse(created)
            self.assertIn(
                "ON CONFLICT DO NOTHING",
                str(session.execute.await_args.args[0].compile(dialect=postgresql.dialect())),
            )
