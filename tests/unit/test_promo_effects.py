from types import SimpleNamespace

import pytest

from bot.services.promo_effects import (
    PromoEffects,
    PromoEffectsValidationError,
    validate_effects,
)


def test_promo_effects_normalize_model_defaults():
    effects = PromoEffects.from_model(
        SimpleNamespace(
            bonus_days=7,
            discount_percent=None,
            duration_multiplier=None,
            traffic_multiplier=None,
            applies_to="unknown",
        )
    )

    assert effects.bonus_days == 7
    assert effects.discount_percent is None
    assert effects.duration_multiplier == 1.0
    assert effects.traffic_multiplier == 1.0
    assert effects.applies_to == "all"
    assert effects.is_bonus_days_only is True
    assert effects.can_apply_standalone is True


@pytest.mark.parametrize(
    "effects",
    [
        PromoEffects(),
        PromoEffects(balance_amount_minor=-1),
        PromoEffects(balance_amount_minor=5000, discount_percent=10),
        PromoEffects(balance_amount_minor=5000, bonus_days=7),
        PromoEffects(balance_amount_minor=5000, applies_to="subscription"),
        PromoEffects(balance_amount_minor=5000, min_subscription_days=30),
        PromoEffects(balance_amount_minor=5000, target_tariff_key="premium"),
        PromoEffects(discount_percent=0),
        PromoEffects(discount_percent=101),
        PromoEffects(duration_multiplier=0.5),
        PromoEffects(traffic_multiplier=13),
        PromoEffects(bonus_days=1, applies_to="bad"),
        PromoEffects(bonus_days=1, applies_to="traffic"),
        PromoEffects(duration_multiplier=2, applies_to="traffic"),
        PromoEffects(traffic_multiplier=2, applies_to="subscription"),
        PromoEffects(bonus_days=1, applies_to="hwid"),
        PromoEffects(applies_to="hwid"),
        PromoEffects(bonus_days=1, min_subscription_months=12),
        PromoEffects(bonus_days=1, applies_to="traffic", min_subscription_months=12),
        PromoEffects(bonus_days=1, applies_to="subscription", min_traffic_gb=50),
        PromoEffects(discount_percent=10, bonus_requires_payment=True),
        PromoEffects(regular_traffic_gb=-1),
        PromoEffects(regular_traffic_gb=0.0005),
        PromoEffects(regular_traffic_gb=float("inf")),
        PromoEffects(premium_traffic_gb=1.0004),
        PromoEffects(premium_traffic_gb=1_000_001),
        PromoEffects(regular_traffic_gb=10, traffic_multiplier=2),
    ],
)
def test_validate_effects_rejects_invalid_combinations(effects):
    with pytest.raises(PromoEffectsValidationError):
        validate_effects(effects, max_traffic_multiplier=12)


def test_thresholds_are_inclusive_and_dimension_scoped():
    subscription_effects = PromoEffects(
        duration_multiplier=2,
        applies_to="subscription",
        min_subscription_months=12,
    )
    traffic_effects = PromoEffects(
        traffic_multiplier=2,
        applies_to="traffic",
        min_traffic_gb=100,
    )

    assert subscription_effects.meets_threshold(
        sale_mode_base="subscription",
        months=12,
        traffic_gb=None,
    )
    assert not subscription_effects.meets_threshold(
        sale_mode_base="subscription",
        months=11,
        traffic_gb=None,
    )
    assert subscription_effects.meets_threshold(
        sale_mode_base="traffic",
        months=None,
        traffic_gb=1,
    )
    assert traffic_effects.meets_threshold(
        sale_mode_base="traffic",
        months=None,
        traffic_gb=100,
    )
    assert not traffic_effects.meets_threshold(
        sale_mode_base="traffic",
        months=None,
        traffic_gb=99.9,
    )


def test_fixed_grants_stack_and_can_apply_standalone():
    effects = PromoEffects(
        bonus_days=7,
        regular_traffic_gb=50,
        premium_traffic_gb=20,
        applies_to="subscription",
    )

    validate_effects(effects)

    assert effects.active_effect_count == 3
    assert effects.has_traffic_grant is True
    assert effects.can_apply_standalone is True


def test_checkout_effects_can_stack_with_fixed_grants_for_subscription():
    effects = PromoEffects(
        bonus_days=7,
        regular_traffic_gb=50,
        premium_traffic_gb=20,
        discount_percent=10,
        duration_multiplier=2,
        applies_to="subscription",
    )

    validate_effects(effects)

    assert effects.active_effect_count == 5
    assert effects.can_apply_standalone is False


def test_bonus_days_payment_mode_controls_standalone_redemption():
    instant = PromoEffects(bonus_days=7)
    after_payment = PromoEffects(bonus_days=7, bonus_requires_payment=True)
    thresholded = PromoEffects(
        bonus_days=7,
        bonus_requires_payment=True,
        min_subscription_months=3,
    )

    validate_effects(instant)
    validate_effects(after_payment)
    validate_effects(thresholded)
    assert instant.is_bonus_days_only is True
    assert after_payment.is_bonus_days_only is True
    assert thresholded.is_bonus_days_only is True
    assert instant.can_apply_standalone is True
    assert after_payment.can_apply_standalone is False
    assert thresholded.can_apply_standalone is False


def test_promo_effects_from_payment_snapshot_normalizes_scope_and_discount():
    effects = PromoEffects.from_payment_snapshot(
        SimpleNamespace(
            promo_effect_summary="old terms",
            promo_bonus_days=5,
            promo_regular_traffic_gb=12.5,
            promo_premium_traffic_gb=3,
            promo_discount_percent=0,
            promo_duration_multiplier=None,
            promo_traffic_multiplier=None,
            promo_applies_to="unknown",
            promo_min_subscription_months=None,
            promo_min_traffic_gb=None,
        )
    )

    assert effects is not None
    assert effects.bonus_days == 5
    assert effects.regular_traffic_gb == 12.5
    assert effects.premium_traffic_gb == 3
    assert effects.discount_percent is None
    assert effects.applies_to == "all"


def test_promotional_assignment_is_a_standalone_exclusive_effect():
    effects = PromoEffects.from_payload({"target_tariff_key": "premium"})
    validate_effects(effects)
    assert effects.can_apply_standalone and not effects.applies_to_sale_mode("subscription")
    with pytest.raises(PromoEffectsValidationError):
        validate_effects(PromoEffects(target_tariff_key="premium", discount_percent=15))
