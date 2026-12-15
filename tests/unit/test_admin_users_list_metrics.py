import unittest
from contextlib import nullcontext
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

from sqlalchemy.dialects import postgresql
from sqlalchemy.ext.asyncio import AsyncSession

from bot.app.web.admin_api_impl import users as users_module
from bot.app.web.admin_api_impl import users_listing
from bot.app.web.admin_api_impl.users_extensions import UsersTableExtensions
from bot.plugins.extensions import AdminUserColumn, AdminUserFilter, AdminUserFilterOption
from bot.utils.ttl_cache import AsyncTTLCache
from config.settings import Settings
from db.dal import partner_dal, user_balance_dal
from db.models import User


class FakeResult:
    def __init__(self, rows=None, scalar_value=0):
        self._rows = rows or []
        self._scalar_value = scalar_value

    def all(self):
        return self._rows

    def scalars(self):
        return self

    def scalar_one(self):
        return self._scalar_value


def _compile_sql(stmt) -> str:
    return str(
        stmt.compile(
            dialect=postgresql.dialect(),
            compile_kwargs={"literal_binds": True},
        )
    ).lower()


class AdminUsersListMetricsTests(unittest.IsolatedAsyncioTestCase):
    async def test_plugin_column_is_fresh_on_a_shared_base_page(self):
        settings = Mock(spec=Settings)
        settings.tariffs_config = None
        settings.DEFAULT_CURRENCY_SYMBOL = "RUB"
        settings.balance_settings.currency = "RUB"
        cache = AsyncTTLCache(ttl_seconds=60)
        base = {"users": [{"user_id": 7}], "total": 1}
        load = AsyncMock(return_value=base)
        session = AsyncMock(spec=AsyncSession)
        session.begin_nested.return_value = nullcontext()
        factory = Mock(return_value=nullcontext(session))
        resolve = AsyncMock(side_effect=[{7: "first"}, {7: "second"}])
        extensions = UsersTableExtensions(
            columns=(("sample:status", AdminUserColumn("status", "Status", resolve)),)
        )

        async def page(selected):
            return await users_listing._load_admin_users_list_payload(
                settings,
                factory,
                page=0,
                page_size=25,
                query="",
                filter_value="all",
                panel_status="all",
                premium_traffic="all",
                sort_value="registered_desc",
                extensions=selected,
            )

        with (
            patch.object(users_listing, "_load_admin_users_list_payload_uncached", load),
            patch.object(users_listing, "_admin_users_list_cache", return_value=cache),
        ):
            first = await page(extensions)
            second = await page(extensions)
            plain = await page(UsersTableExtensions())
        load.assert_awaited_once()
        self.assertEqual(resolve.await_count, 2)
        self.assertEqual(first["users"][0]["extension_values"], {"sample:status": "first"})
        self.assertEqual(second["users"][0]["extension_values"], {"sample:status": "second"})
        self.assertNotIn("extension_values", plain["users"][0])

    async def test_plugin_filter_applies_to_rows_and_total_before_pagination(self):
        extensions = UsersTableExtensions(
            filters=(
                (
                    "audit:account",
                    AdminUserFilter(
                        "account",
                        "Account",
                        (AdminUserFilterOption("telegram", "Telegram"),),
                        lambda value: User.telegram_id.is_not(None),
                    ),
                ),
            ),
        )
        assert extensions.predicates(["audit:account=unknown", "removed:filter=telegram"]) == ()
        session = SimpleNamespace(
            execute=AsyncMock(side_effect=[FakeResult([]), FakeResult(scalar_value=12)])
        )
        _, total = await users_module._filter_and_sort_users(
            session,
            filter_value="all",
            sort_value="registered_desc",
            page=1,
            page_size=10,
            extension_predicates=extensions.predicates(["audit:account=telegram"]),
        )
        rows, count = [_compile_sql(call.args[0]) for call in session.execute.await_args_list]
        self.assertEqual(total, 12)
        self.assertIn("users.telegram_id is not null", rows)
        self.assertIn("limit 10 offset 10", rows)
        self.assertIn("users.telegram_id is not null", count)
        self.assertNotIn("limit", count)

    async def test_plugin_column_resolves_once_for_page_and_ignores_other_users(self):
        resolve = AsyncMock(return_value={1: "First", 3: "Off page"})
        session = AsyncMock(spec=AsyncSession)
        session.begin_nested.return_value = nullcontext()
        extensions = UsersTableExtensions(
            columns=(("audit:label", AdminUserColumn("label", "Label", resolve)),)
        )
        self.assertEqual(
            await extensions.column_values(session, (1, 2)),
            {1: {"audit:label": "First"}, 2: {"audit:label": None}},
        )
        resolve.assert_awaited_once_with(session, (1, 2))

    async def test_bulk_user_balances_use_one_grouped_currency_query(self):
        session = SimpleNamespace(
            execute=AsyncMock(
                return_value=FakeResult(
                    [
                        SimpleNamespace(user_id=101, amount=12500),
                        SimpleNamespace(user_id=202, amount=-300),
                    ]
                )
            )
        )

        result = await user_balance_dal.balance_minor_by_user_ids(
            session,
            [101, 202, 101],
            "USD",
        )

        self.assertEqual(result, {101: 12500, 202: -300})
        sql = _compile_sql(session.execute.await_args.args[0])
        self.assertIn("user_balance_ledger_entries.user_id in (101, 202)", sql)
        self.assertIn("upper(user_balance_ledger_entries.currency) = 'usd'", sql)
        self.assertIn("state = 'posted'", sql)
        self.assertIn("group by user_balance_ledger_entries.user_id", sql)

    async def test_bulk_partner_balances_map_profiles_to_users(self):
        session = SimpleNamespace(
            execute=AsyncMock(return_value=FakeResult([SimpleNamespace(user_id=101, amount=4200)]))
        )

        result = await partner_dal.balance_minor_by_user_ids(session, [101, 202], "EUR")

        self.assertEqual(result, {101: 4200})
        sql = _compile_sql(session.execute.await_args.args[0])
        self.assertIn("partner_profiles", sql)
        self.assertIn("partner_ledger_entries", sql)
        self.assertIn("partner_profiles.user_id in (101, 202)", sql)
        self.assertIn("upper(partner_ledger_entries.currency) = 'eur'", sql)
        self.assertIn("state = 'posted'", sql)
        self.assertIn("group by partner_profiles.user_id", sql)

    async def test_bulk_user_payment_summaries_returns_succeeded_totals(self):
        session = SimpleNamespace(
            execute=AsyncMock(return_value=FakeResult([(101, 1234.5, 3, "RUB")]))
        )

        result = await users_module._bulk_user_payment_summaries(session, [101])

        self.assertEqual(
            result,
            {
                101: {
                    "total_amount": 1234.5,
                    "by_currency": {"RUB": 1234.5},
                    "count": 3,
                    "currency": "RUB",
                }
            },
        )
        sql = _compile_sql(session.execute.await_args.args[0])
        self.assertIn("payments.status = 'succeeded'", sql)
        self.assertIn("sum(payments.amount)", sql)
        self.assertIn("count(payments.payment_id)", sql)

    async def test_totals_do_not_add_stars_to_money(self):
        session = SimpleNamespace(
            execute=AsyncMock(return_value=FakeResult([(9, 500, 2, "RUB"), (9, 100, 1, "XTR")]))
        )
        result = await users_module._bulk_user_payment_summaries(session, [9])
        self.assertEqual(
            result[9],
            {
                "count": 3,
                "currency": "RUB",
                "total_amount": 500.0,
                "by_currency": {"RUB": 500.0, "XTR": 100.0},
            },
        )

    async def test_bulk_user_referral_counts_groups_invited_users(self):
        session = SimpleNamespace(execute=AsyncMock(return_value=FakeResult([(101, 7)])))

        result = await users_module._bulk_user_referral_counts(session, [101])

        self.assertEqual(result, {101: 7})
        sql = _compile_sql(session.execute.await_args.args[0])
        self.assertIn("referred_by_id", sql)
        self.assertIn("group by", sql)

    async def test_filter_sort_users_supports_payment_total_sort(self):
        session = SimpleNamespace(
            execute=AsyncMock(side_effect=[FakeResult([]), FakeResult(scalar_value=0)])
        )

        await users_module._filter_and_sort_users(
            session,
            query="",
            filter_value="all",
            panel_status="all",
            premium_traffic="all",
            sort_value="payments_total_desc",
            page=0,
            page_size=25,
        )

        sql = _compile_sql(session.execute.await_args_list[0].args[0])
        self.assertIn("user_payment_summary", sql)
        self.assertIn("payments_total_amount", sql)
        self.assertIn("order by coalesce", sql)
        self.assertIn("desc", sql)

    async def test_filter_sort_users_orders_premium_by_used_bytes(self):
        for sort_value, direction in (
            ("premium_ratio_asc", "asc"),
            ("premium_ratio_desc", "desc"),
        ):
            with self.subTest(sort_value=sort_value):
                session = SimpleNamespace(
                    execute=AsyncMock(side_effect=[FakeResult([]), FakeResult(scalar_value=0)])
                )

                await users_module._filter_and_sort_users(
                    session,
                    query="",
                    filter_value="all",
                    panel_status="all",
                    premium_traffic="all",
                    sort_value=sort_value,
                    page=0,
                    page_size=25,
                )

                sql = _compile_sql(session.execute.await_args_list[0].args[0])
                order_by = sql.split(" order by ", 1)[1]
                self.assertIn("premium_used_bytes", order_by)
                self.assertIn(direction, order_by)
                self.assertNotIn(" / ", order_by)

    async def test_active_panel_filter_requires_live_unbanned_subscription(self):
        session = SimpleNamespace(
            execute=AsyncMock(side_effect=[FakeResult([]), FakeResult(scalar_value=0)])
        )

        await users_module._filter_and_sort_users(
            session,
            query="",
            filter_value="all",
            panel_status="active",
            premium_traffic="all",
            sort_value="created_desc",
            page=0,
            page_size=25,
        )

        sql = _compile_sql(session.execute.await_args_list[0].args[0])
        self.assertIn("users.is_banned is false", sql)
        self.assertIn("subscriptions.is_active is true", sql)
        self.assertIn("subscriptions.end_date >", sql)

    async def test_subscription_segment_filters_match_dashboard_priority(self):
        expected_conditions = {
            "paid": ("active_subscription_segment_flags.has_paid_subscription = 1",),
            "trial": (
                "active_subscription_segment_flags.has_paid_subscription = 0",
                "active_subscription_segment_flags.has_trial_subscription = 1",
            ),
            "free": (
                "active_subscription_segment_flags.has_paid_subscription = 0",
                "active_subscription_segment_flags.has_trial_subscription = 0",
                "active_subscription_segment_flags.has_free_subscription = 1",
            ),
        }

        for filter_value, conditions in expected_conditions.items():
            with self.subTest(filter_value=filter_value):
                session = SimpleNamespace(
                    execute=AsyncMock(side_effect=[FakeResult([]), FakeResult(scalar_value=0)])
                )

                await users_module._filter_and_sort_users(
                    session,
                    query="",
                    filter_value=filter_value,
                    panel_status="all",
                    premium_traffic="all",
                    sort_value="registered_desc",
                    page=0,
                    page_size=25,
                )

                sql = _compile_sql(session.execute.await_args_list[0].args[0])
                self.assertIn("subscriptions.is_active is true", sql)
                self.assertIn("subscriptions.end_date >", sql)
                for condition in conditions:
                    self.assertIn(condition, sql)

    async def test_dashboard_counter_filters_match_statistics_queries(self):
        expected_conditions = {
            "active_today": ("users.registration_date >=",),
            "referred": ("users.referred_by_id is not null",),
            "active_subscription": (
                "subscriptions_1.is_active is true",
                "subscriptions_1.end_date >",
                "exists",
            ),
            "inactive_subscription": (
                "subscriptions_1.is_active is true",
                "subscriptions_1.end_date >",
                "not (exists",
            ),
            "expired_subscription": (
                "lower(coalesce(subscriptions_1.status_from_panel, '')) = 'expired'",
                "subscriptions_2.is_active is true",
                "not (exists",
            ),
        }

        for filter_value, conditions in expected_conditions.items():
            with self.subTest(filter_value=filter_value):
                session = SimpleNamespace(
                    execute=AsyncMock(side_effect=[FakeResult([]), FakeResult(scalar_value=0)])
                )

                await users_module._filter_and_sort_users(
                    session,
                    query="",
                    filter_value=filter_value,
                    panel_status="all",
                    premium_traffic="all",
                    sort_value="registered_desc",
                    page=0,
                    page_size=25,
                )

                sql = _compile_sql(session.execute.await_args_list[0].args[0])
                for condition in conditions:
                    self.assertIn(condition, sql)

    async def test_unmapped_tariff_filter_includes_missing_and_unknown_catalog_keys(self):
        session = SimpleNamespace(
            execute=AsyncMock(side_effect=[FakeResult([]), FakeResult(scalar_value=0)])
        )

        await users_module._filter_and_sort_users(
            session,
            query="",
            filter_value="unmapped_tariff",
            panel_status="all",
            premium_traffic="all",
            sort_value="registered_desc",
            page=0,
            page_size=25,
            valid_tariff_keys={"standard", "premium"},
        )

        sql = _compile_sql(session.execute.await_args_list[0].args[0])
        self.assertIn("tariff_key is null", sql)
        self.assertIn("trim(", sql)
        self.assertIn("not in ('premium', 'standard')", sql)

    async def test_bulk_user_statuses_treats_expired_active_rows_as_expired(self):
        now = datetime.now(UTC)
        session = SimpleNamespace(
            execute=AsyncMock(
                return_value=FakeResult(
                    [
                        (101, "ACTIVE", True, now - timedelta(days=1)),
                        (202, "ACTIVE", True, now + timedelta(days=1)),
                        (303, None, False, now - timedelta(days=1)),
                    ]
                )
            )
        )

        result = await users_module._bulk_user_statuses(session, [101, 202, 303, 404])

        self.assertEqual(result[101]["status"], "expired")
        self.assertEqual(result[202]["status"], "active")
        self.assertEqual(result[303]["status"], "expired")
        self.assertEqual(result[404]["status"], "bot_only")

    async def test_filter_sort_users_supports_referral_and_subscription_sorts(self):
        for sort_value, expected_alias in (
            ("invited_users_count_desc", "user_referral_count"),
            ("subscription_expires_at_asc", "user_subscription_expiry"),
        ):
            with self.subTest(sort_value=sort_value):
                session = SimpleNamespace(
                    execute=AsyncMock(side_effect=[FakeResult([]), FakeResult(scalar_value=0)])
                )

                await users_module._filter_and_sort_users(
                    session,
                    query="",
                    filter_value="all",
                    panel_status="all",
                    premium_traffic="all",
                    sort_value=sort_value,
                    page=0,
                    page_size=25,
                )

                sql = _compile_sql(session.execute.await_args_list[0].args[0])
                self.assertIn(expected_alias, sql)
                self.assertIn("order by", sql)


if __name__ == "__main__":
    unittest.main()
