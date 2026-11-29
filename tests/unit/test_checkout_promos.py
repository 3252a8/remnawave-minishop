from datetime import UTC, datetime
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, patch

from bot.infra.promo_policies import PromoRedemptionDecision
from bot.services.checkout_promos import (
    CheckoutPromoResult,
    checkout_promo_payment_fields,
    resolve_best_checkout_promo,
    resolve_checkout_promo,
)
from bot.services.promo_effects import PromoEffects


def _quote(
    promo_code_id: int,
    discount_percent: float,
    discount_amount: float,
) -> CheckoutPromoResult:
    return CheckoutPromoResult(
        promo_code_id=promo_code_id,
        code=f"SAVE{promo_code_id}",
        effects=PromoEffects(discount_percent=discount_percent),
        base_amount=1_000,
        effective_amount=1_000 - discount_amount,
        effective_stars=None,
        discount_percent=discount_percent,
        discount_amount=discount_amount,
        effect_summary=f"discount:{discount_percent:g}",
        charged_months=3,
        charged_gb=None,
        quoted_at=datetime.now(UTC),
    )


class CheckoutPromoTests(IsolatedAsyncioTestCase):
    async def test_shared_attempt_lock_stops_checkout_before_code_lookup(self):
        self.attempt.return_value = SimpleNamespace(locked=True, retry_after=1800)
        with patch("bot.services.checkout_promos._promo_model", AsyncMock()) as lookup:
            result, error = await resolve_checkout_promo(
                session=AsyncMock(),
                settings=SimpleNamespace(),
                user_id=42,
                sale_mode="subscription",
                payment_units=1,
                traffic_gb=None,
                method="yookassa",
                base_amount=100,
                base_stars=None,
                code_input="UNKNOWN",
            )
        lookup.assert_not_awaited()
        self.assertIsNone(result)
        assert error is not None
        self.assertEqual(error.status, 429)
        self.assertEqual(error.retry_after, 1800)

    async def asyncSetUp(self):
        attempt = patch(
            "bot.services.checkout_promos.check_code_attempt",
            AsyncMock(return_value=SimpleNamespace(locked=False, retry_after=None)),
        )
        self.attempt = attempt.start()
        self.addCleanup(attempt.stop)

    async def test_premium_fixed_grant_rejects_tariff_without_premium_squads(self):
        promo = SimpleNamespace(
            promo_code_id=9,
            code="PREMIUM20",
            bonus_days=0,
            regular_traffic_gb=0,
            premium_traffic_gb=20,
            bonus_requires_payment=True,
            applies_to="subscription",
        )
        settings = SimpleNamespace(
            PROMO_DURATION_MULTIPLIER_MAX=12,
            PROMO_TRAFFIC_MULTIPLIER_MAX=12,
            tariffs_config=SimpleNamespace(
                default_tariff="standard",
                require=lambda key: SimpleNamespace(premium_squad_uuids=[]),
                require_configured=lambda key: SimpleNamespace(premium_squad_uuids=[]),
            ),
        )
        with patch(
            "bot.services.checkout_promos._promo_model",
            AsyncMock(return_value=promo),
        ):
            result, error = await resolve_checkout_promo(
                session=AsyncMock(),
                settings=settings,
                user_id=42,
                sale_mode="subscription@standard",
                payment_units=1,
                traffic_gb=None,
                method="yookassa",
                base_amount=100,
                base_stars=None,
                code_input="PREMIUM20",
            )

        self.assertIsNone(result)
        self.assertIsNotNone(error)
        assert error is not None
        self.assertEqual(error.code, "promo_code_premium_traffic_unavailable")

    async def test_restricted_code_requires_both_tariff_and_exact_duration(self):
        promo = SimpleNamespace(
            promo_code_id=10,
            code="STANDARD30",
            discount_percent=50,
            subscription_tariff_key="standard",
            exact_subscription_days=30,
        )
        settings = SimpleNamespace(
            PROMO_DURATION_MULTIPLIER_MAX=12, PROMO_TRAFFIC_MULTIPLIER_MAX=12
        )
        with (
            patch("bot.services.checkout_promos._promo_model", AsyncMock(return_value=promo)),
            patch(
                "bot.services.checkout_promos.evaluate_promo_redemption",
                AsyncMock(return_value=PromoRedemptionDecision.allow()),
            ),
        ):
            for sale_mode in (
                "subscription@standard|d30",
                "subscription@standard|d90",
                "subscription@premium|d30",
            ):
                result, error = await resolve_checkout_promo(
                    session=AsyncMock(),
                    settings=settings,
                    user_id=42,
                    sale_mode=sale_mode,
                    payment_units=1,
                    traffic_gb=None,
                    method="stars",
                    base_amount=100,
                    base_stars=100,
                    code_input="STANDARD30",
                )
                if sale_mode == "subscription@standard|d30":
                    assert result is not None
                    self.assertEqual(result.effective_stars, 50)
                    snapshot = checkout_promo_payment_fields(result)
                    self.assertEqual(snapshot["promo_subscription_tariff_key"], "standard")
                    self.assertEqual(snapshot["promo_exact_subscription_days"], 30)
                else:
                    assert error is not None
                    self.assertEqual(error.code, "promo_code_not_applicable")
                    self.assertIsNone(result)

    async def test_period_preview_keeps_payment_validation_and_redemption_state(self):
        promo = SimpleNamespace(
            promo_code_id=11,
            code="STANDARD90",
            discount_percent=25,
            subscription_tariff_key="standard",
            is_active=True,
            max_activations=10,
            min_subscription_months=3,
            exact_subscription_days=None,
        )
        settings = SimpleNamespace(
            PROMO_DURATION_MULTIPLIER_MAX=12, PROMO_TRAFFIC_MULTIPLIER_MAX=12
        )
        with (
            patch("bot.services.checkout_promos._promo_model", AsyncMock(return_value=promo)),
            patch(
                "bot.infra.promo_policies.promo_code_dal.get_user_activation_for_promo",
                AsyncMock(return_value=None),
            ) as activation,
            patch(
                "bot.infra.promo_policies.promo_code_dal.user_has_pending_payment_with_promo",
                AsyncMock(return_value=False),
            ),
            patch(
                "bot.infra.promo_policies.promo_code_dal.count_pending_payments_with_promo",
                AsyncMock(return_value=0),
            ),
        ):
            for min_months, exact_days in ((3, None), (None, 90)):
                promo.min_subscription_months = min_months
                promo.exact_subscription_days = exact_days
                for duration, preview, code_state, tariff, expected_preview in (
                    (30, True, "available", "standard", True),
                    (30, False, "available", "standard", False),
                    (30, True, "used", "standard", False),
                    (30, True, "expired", "standard", False),
                    (30, True, "available", "premium", False),
                    (90, False, "available", "standard", False),
                ):
                    with self.subTest(
                        duration=duration, preview=preview, code_state=code_state, tariff=tariff
                    ):
                        promo.valid_until = (
                            datetime(2000, 1, 1, tzinfo=UTC) if code_state == "expired" else None
                        )
                        activation.return_value = object() if code_state == "used" else None
                        result, error = await resolve_checkout_promo(
                            session=AsyncMock(),
                            settings=settings,
                            user_id=42,
                            sale_mode=f"subscription@{tariff}|d{duration}",
                            payment_units=1,
                            traffic_gb=None,
                            method="stars",
                            base_amount=100,
                            base_stars=100,
                            code_input=promo.code,
                            preview_subscription_period=preview,
                        )
                        if duration == 90:
                            assert result is not None
                            self.assertIsNone(error)
                            self.assertEqual(result.effective_stars, 75)
                        else:
                            assert error is not None
                            self.assertIsNone(result)
                            if expected_preview:
                                assert error.period_mismatch is not None
                                code, effects = error.period_mismatch
                                self.assertEqual(code, promo.code)
                                self.assertEqual(effects.discount_percent, 25)
                            else:
                                self.assertIsNone(error.period_mismatch)

    async def test_best_candidate_uses_largest_discount_for_selected_period(self):
        quotes = {
            "NEWEST10": _quote(10, 10, 100),
            "OLDER30": _quote(30, 30, 300),
        }

        async def resolve(**kwargs):
            return quotes[kwargs["code_input"]], None

        with patch(
            "bot.services.checkout_promos.resolve_checkout_promo",
            AsyncMock(side_effect=resolve),
        ):
            result = await resolve_best_checkout_promo(
                ["NEWEST10", "OLDER30"],
                session=AsyncMock(),
                settings=AsyncMock(),
                user_id=42,
                sale_mode="subscription@standard",
                payment_units=3,
                base_amount=1_000,
            )

        self.assertIsNotNone(result)
        assert result is not None
        self.assertEqual(result.promo_code_id, 30)

    async def test_zero_price_candidate_is_not_selected(self):
        free = _quote(100, 100, 1_000)

        with patch(
            "bot.services.checkout_promos.resolve_checkout_promo",
            AsyncMock(return_value=(free, None)),
        ):
            result = await resolve_best_checkout_promo(
                ["FREE100"],
                session=AsyncMock(),
                settings=AsyncMock(),
                user_id=42,
                sale_mode="subscription@standard",
                payment_units=1,
                base_amount=1_000,
            )

        self.assertIsNone(result)

    def test_payment_snapshot_contains_promo_attribution(self):
        base_quote = _quote(30, 30, 300)
        quote = CheckoutPromoResult(
            **{
                **base_quote.__dict__,
                "effects": PromoEffects(
                    discount_percent=30,
                    regular_traffic_gb=50,
                    premium_traffic_gb=20,
                    applies_to="subscription",
                ),
            }
        )

        fields = checkout_promo_payment_fields(quote)

        self.assertEqual(fields["promo_code_id"], 30)
        self.assertEqual(fields["checkout_base_amount"], 1_000)
        self.assertEqual(fields["checkout_discount_amount"], 300)
        self.assertEqual(fields["checkout_charged_months"], 3)
        self.assertEqual(fields["promo_regular_traffic_gb"], 50)
        self.assertEqual(fields["promo_premium_traffic_gb"], 20)
