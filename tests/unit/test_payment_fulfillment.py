import json
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, patch

from bot.services.payment_fulfillment import (
    PaymentFulfillmentError,
    payment_action_state,
    persist_payment_fulfillment,
    reverse_payment_fulfillment,
)


def _payment(**overrides):
    data = {
        "payment_id": 77,
        "user_id": 42,
        "status": "failed",
        "sale_mode": "subscription",
        "provider_payment_id": "provider-77",
        "yookassa_payment_id": None,
        "promo_code_id": None,
        "fulfillment_before_snapshot": None,
        "fulfillment_after_snapshot": None,
        "fulfillment_source": None,
        "reversed_at": None,
    }
    data.update(overrides)
    return SimpleNamespace(**data)


class _ScalarResult:
    def __init__(self, values):
        self._values = values

    def scalars(self):
        return self

    def all(self):
        return self._values


class PaymentFulfillmentTests(IsolatedAsyncioTestCase):
    async def test_changed_subscription_end_requires_explicit_manual_confirmation(self):
        end = datetime(2026, 10, 17, tzinfo=UTC)
        payment = _payment(
            status="succeeded_pending_review",
            sale_mode="subscription@basic",
            tariff_key="basic",
            checkout_bundle_snapshot=json.dumps(
                {
                    "version": 2,
                    "items": [],
                    "active_context": {"subscription_id": 11, "end_at": end.isoformat()},
                }
            ),
        )
        subscription = SimpleNamespace(
            subscription_id=11, tariff_key="basic", end_date=end + timedelta(days=3)
        )
        with patch(
            "bot.services.payment_fulfillment.subscription_dal.get_active_subscription_by_user_id",
            AsyncMock(return_value=subscription),
        ):
            state = await payment_action_state(AsyncMock(), payment)
            self.assertTrue(state["can_manual_finalize"])
            self.assertTrue(state["manual_finalize_requires_context_confirmation"])
            self.assertIn("active_subscription_end_changed", state["manual_finalize_warnings"])

            for changed_field, value in (("tariff_key", "other"), ("subscription_id", 12)):
                with self.subTest(changed_field=changed_field):
                    original = getattr(subscription, changed_field)
                    setattr(subscription, changed_field, value)
                    blocked = await payment_action_state(AsyncMock(), payment)
                    self.assertFalse(blocked["can_manual_finalize"])
                    self.assertFalse(blocked["manual_finalize_requires_context_confirmation"])
                    self.assertIn(
                        "entitlement_context_conflict", blocked["manual_finalize_warnings"]
                    )
                    setattr(subscription, changed_field, original)

    async def test_merged_payment_history_does_not_require_a_false_promo_override(self):
        payment = _payment(promo_code_id=5)
        session = AsyncMock()
        with patch(
            "bot.services.payment_fulfillment.promo_code_dal.get_user_activation_for_promo",
            AsyncMock(return_value=SimpleNamespace(payment_id=77, merged_from_user_id=-7)),
        ) as find_activation:
            state = await payment_action_state(session, payment)
        self.assertFalse(state["manual_finalize_requires_promo_confirmation"])
        self.assertNotIn("promo_used_by_another_payment", state["manual_finalize_warnings"])
        find_activation.assert_awaited_once_with(session, 5, 42, payment_id=77)

    async def test_action_state_requires_confirmation_for_reused_promo(self):
        payment = _payment(promo_code_id=5)
        with patch(
            "bot.services.payment_fulfillment.promo_code_dal.get_user_activation_for_promo",
            AsyncMock(return_value=SimpleNamespace(payment_id=76)),
        ):
            state = await payment_action_state(AsyncMock(), payment)

        self.assertTrue(state["can_manual_finalize"])
        self.assertTrue(state["manual_finalize_requires_promo_confirmation"])
        self.assertIn("promo_used_by_another_payment", state["manual_finalize_warnings"])

    async def test_repeatable_promo_does_not_require_manual_override(self):
        payment = _payment(promo_code_id=5, promo_max_uses_per_user=3)
        with (
            patch(
                "bot.services.payment_fulfillment.promo_code_dal.get_user_activation_for_promo",
                AsyncMock(return_value=SimpleNamespace(payment_id=76)),
            ),
            patch(
                "bot.services.payment_fulfillment.can_repeat_activation",
                AsyncMock(return_value=True),
            ) as check_budget,
        ):
            session = AsyncMock()
            state = await payment_action_state(session, payment)
        self.assertFalse(state["manual_finalize_requires_promo_confirmation"])
        self.assertNotIn("promo_used_by_another_payment", state["manual_finalize_warnings"])
        check_budget.assert_awaited_once_with(session, 5, 42, 3)

    async def test_action_state_allows_reversal_only_with_snapshots(self):
        state = await payment_action_state(
            AsyncMock(),
            _payment(
                status="succeeded",
                fulfillment_before_snapshot='{"version": 1, "users": []}',
                fulfillment_after_snapshot='{"version": 1, "users": []}',
            ),
        )

        self.assertTrue(state["can_reverse"])
        self.assertFalse(state["can_manual_finalize"])

    async def test_action_state_allows_balance_topup_reversal_without_snapshots(self):
        state = await payment_action_state(
            AsyncMock(),
            _payment(status="succeeded", sale_mode="balance_topup|account"),
        )

        self.assertTrue(state["can_reverse"])
        self.assertIsNone(state["reversal_block_reason"])

    def test_persist_fulfillment_records_auditable_snapshots(self):
        payment = _payment()

        persist_payment_fulfillment(
            payment,
            before={"version": 1, "users": []},
            after={"version": 1, "users": [{"user_id": 42}]},
        )

        self.assertEqual(payment.fulfillment_source, "provider")
        self.assertIsNotNone(payment.fulfilled_at)
        self.assertIn('"version": 1', payment.fulfillment_before_snapshot)
        self.assertIn('"user_id": 42', payment.fulfillment_after_snapshot)

    async def test_reversal_rejects_payment_without_snapshot(self):
        payment = _payment(status="succeeded")
        with (
            patch(
                "bot.services.payment_fulfillment.payment_dal.get_payment_by_db_id_for_update",
                AsyncMock(return_value=payment),
            ),
            self.assertRaisesRegex(PaymentFulfillmentError, "has no reversible"),
        ):
            await reverse_payment_fulfillment(
                AsyncMock(),
                payment_id=77,
                actor_admin_id=1,
                reason="Provider refund",
                restore_promo_usage=True,
                subscription_service=AsyncMock(),
            )

    async def test_balance_topup_reversal_debits_ledger_without_entitlement_snapshot(self):
        payment = _payment(status="succeeded", sale_mode="balance_topup")
        updated = SimpleNamespace(payment_id=77, status="reversed")
        reverse_topup = AsyncMock(return_value=SimpleNamespace(entry_id=8))
        update_status = AsyncMock(return_value=updated)
        session = AsyncMock()
        with (
            patch(
                "bot.services.payment_fulfillment.payment_dal.get_payment_by_db_id_for_update",
                AsyncMock(return_value=payment),
            ),
            patch(
                "bot.services.user_balance_service.UserBalanceService.reverse_payment_topup",
                reverse_topup,
            ),
            patch(
                "bot.services.payment_fulfillment.payment_dal.update_payment_status_by_db_id",
                update_status,
            ),
        ):
            result = await reverse_payment_fulfillment(
                session,
                payment_id=77,
                actor_admin_id=1,
                reason="Provider refund",
                restore_promo_usage=True,
                subscription_service=AsyncMock(),
            )

        self.assertIs(result, updated)
        reverse_topup.assert_awaited_once_with(
            session,
            payment_id=77,
            reason="Provider refund",
        )
        update_status.assert_awaited_once_with(session, 77, "reversed")
        self.assertEqual(payment.reversed_by_admin_id, 1)
        self.assertEqual(payment.reversal_note, "Provider refund")
        self.assertFalse(payment.promo_usage_restored)

    async def test_balance_topup_reversal_rejects_missing_credit(self):
        payment = _payment(status="succeeded", sale_mode="balance_topup")
        with (
            patch(
                "bot.services.payment_fulfillment.payment_dal.get_payment_by_db_id_for_update",
                AsyncMock(return_value=payment),
            ),
            patch(
                "bot.services.user_balance_service.UserBalanceService.reverse_payment_topup",
                AsyncMock(return_value=None),
            ),
            self.assertRaises(PaymentFulfillmentError) as raised,
        ):
            await reverse_payment_fulfillment(
                AsyncMock(),
                payment_id=77,
                actor_admin_id=1,
                reason="Provider refund",
                restore_promo_usage=False,
                subscription_service=AsyncMock(),
            )

        self.assertEqual(raised.exception.code, "balance_topup_credit_missing")

    async def test_gift_reversal_delegates_refund_choice_to_the_atomic_gift_flow(self):
        payment = _payment(status="succeeded", sale_mode="subscription|gift")
        gift = SimpleNamespace(gift_id=8, status="ready")
        revoke = AsyncMock(return_value=gift)
        for refund_to_balance in (True, False):
            with (
                self.subTest(refund_to_balance=refund_to_balance),
                patch(
                    "bot.services.payment_fulfillment.payment_dal.get_payment_by_db_id_for_update",
                    AsyncMock(return_value=payment),
                ),
                patch(
                    "bot.services.payment_fulfillment.gift_dal.by_payment",
                    AsyncMock(return_value=gift),
                ),
                patch("bot.services.gift_revoke.revoke_paid_gift", revoke),
            ):
                result = await reverse_payment_fulfillment(
                    AsyncMock(),
                    payment_id=77,
                    actor_admin_id=1,
                    reason="Duplicate gift",
                    restore_promo_usage=True,
                    refund_to_balance=refund_to_balance,
                    subscription_service=AsyncMock(),
                )
                self.assertIs(result, payment)
                self.assertEqual(revoke.await_args.kwargs["refund_to_balance"], refund_to_balance)

    async def test_gift_reversal_passes_the_explicit_without_reason_flag(self):
        payment = _payment(status="succeeded", sale_mode="subscription|gift")
        gift = SimpleNamespace(gift_id=8, status="ready")
        revoke = AsyncMock(return_value=gift)
        with (
            patch(
                "bot.services.payment_fulfillment.payment_dal.get_payment_by_db_id_for_update",
                AsyncMock(return_value=payment),
            ),
            patch(
                "bot.services.payment_fulfillment.gift_dal.by_payment",
                AsyncMock(return_value=gift),
            ),
            patch("bot.services.gift_revoke.revoke_paid_gift", revoke),
        ):
            await reverse_payment_fulfillment(
                AsyncMock(),
                payment_id=77,
                actor_admin_id=1,
                reason="   ",
                without_reason=True,
                restore_promo_usage=True,
                subscription_service=AsyncMock(),
            )

        self.assertEqual(revoke.await_args.kwargs["reason"], "")
        self.assertTrue(revoke.await_args.kwargs["without_reason"])

    async def test_reversal_rejects_a_later_successful_payment(self):
        timestamp = datetime.now(UTC)
        payment = _payment(
            status="succeeded",
            fulfilled_at=timestamp,
            fulfillment_before_snapshot='{"version": 1, "users": []}',
            fulfillment_after_snapshot='{"version": 1, "users": []}',
        )
        session = AsyncMock()
        session.scalar.return_value = 88
        with (
            patch(
                "bot.services.payment_fulfillment.payment_dal.get_payment_by_db_id_for_update",
                AsyncMock(return_value=payment),
            ),
            self.assertRaises(PaymentFulfillmentError) as raised,
        ):
            await reverse_payment_fulfillment(
                session,
                payment_id=77,
                actor_admin_id=1,
                reason="Provider refund",
                restore_promo_usage=True,
                subscription_service=AsyncMock(),
            )

        self.assertEqual(raised.exception.code, "payment_reversal_conflict")
        self.assertEqual(raised.exception.details, ["later_payment:88"])

    async def test_reversal_removes_linked_traffic_topup_despite_snapshot_drift(self):
        fulfilled_at = datetime.now(UTC)
        before = {
            "version": 1,
            "users": [
                {
                    "user_id": 42,
                    "panel_user_uuid": "panel-user",
                    "subscriptions": [
                        {"subscription_id": 9, "topup_balance_bytes": 0},
                    ],
                }
            ],
        }
        after = {
            "version": 1,
            "users": [
                {
                    "user_id": 42,
                    "panel_user_uuid": "panel-user",
                    "subscriptions": [
                        {
                            "subscription_id": 9,
                            "topup_balance_bytes": 100,
                            "end_date": "2026-09-20T00:00:00+00:00",
                        },
                    ],
                }
            ],
        }
        payment = _payment(
            status="succeeded",
            sale_mode="topup@standard",
            fulfilled_at=fulfilled_at,
            fulfillment_before_snapshot=json.dumps(before),
            fulfillment_after_snapshot=json.dumps(after),
        )
        user = SimpleNamespace(user_id=42, panel_user_uuid="panel-user")
        subscription = SimpleNamespace(
            subscription_id=9,
            user_id=42,
            topup_balance_bytes=100,
            premium_topup_balance_bytes=0,
            premium_topup_used_bytes=0,
            end_date=datetime(2026, 9, 21, tzinfo=UTC),
        )
        topup = SimpleNamespace(
            topup_id=3,
            subscription_id=9,
            purchased_bytes=100,
            kind="topup",
        )
        updated = SimpleNamespace(payment_id=77, status="reversed")
        session = AsyncMock()
        session.scalar.return_value = None
        session.execute.side_effect = [
            _ScalarResult([user]),
            _ScalarResult([subscription]),
        ]
        subscription_service = SimpleNamespace(
            sync_premium_squad_access_to_panel=AsyncMock(return_value=True)
        )

        with (
            patch(
                "bot.services.payment_fulfillment.payment_dal.get_payment_by_db_id_for_update",
                AsyncMock(return_value=payment),
            ),
            patch(
                "bot.services.payment_fulfillment._traffic_topups_for_payment",
                AsyncMock(return_value=[topup]),
            ),
            patch(
                "bot.services.payment_fulfillment._delete_payment_effect_rows",
                AsyncMock(),
            ) as delete_effects,
            patch(
                "bot.services.payment_fulfillment._sync_reversed_user",
                AsyncMock(),
            ) as sync_user,
            patch(
                "bot.services.payment_fulfillment.payment_dal.update_payment_status_by_db_id",
                AsyncMock(return_value=updated),
            ),
        ):
            result = await reverse_payment_fulfillment(
                session,
                payment_id=77,
                actor_admin_id=1,
                reason="Provider refund",
                restore_promo_usage=False,
                subscription_service=subscription_service,
            )

        self.assertIs(result, updated)
        self.assertEqual(subscription.topup_balance_bytes, 0)
        delete_effects.assert_awaited_once_with(session, 77)
        sync_user.assert_awaited_once()
        subscription_service.sync_premium_squad_access_to_panel.assert_not_awaited()
