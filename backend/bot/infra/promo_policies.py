from __future__ import annotations

import inspect as inspect_module
import logging
from collections.abc import Awaitable, Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from bot.services.partner_checkout_promos import (
    partner_checkout_suggestion,
    partner_redemption_allowed,
)
from bot.services.promo_effects import PromoEffects
from db.dal import promo_code_dal
from db.dal.promo_usage_dal import can_repeat_activation, new_customer_redemption_allowed

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class PromoRedemptionContext:
    session: Any
    user_id: int
    promo_model: Any
    effects: PromoEffects
    sale_mode_base: str
    months: int | None = None
    duration_days: int | None = None
    traffic_gb: float | None = None
    payment_id: int | None = None


@dataclass(frozen=True)
class PromoRedemptionDecision:
    allowed: bool
    reason_key: str | None = None
    reason_kwargs: Mapping[str, object] = field(default_factory=dict)

    @classmethod
    def allow(cls) -> PromoRedemptionDecision:
        return cls(allowed=True)

    @classmethod
    def deny(
        cls,
        reason_key: str,
        **reason_kwargs: object,
    ) -> PromoRedemptionDecision:
        return cls(allowed=False, reason_key=reason_key, reason_kwargs=reason_kwargs)


PromoRedemptionPolicy = Callable[
    [PromoRedemptionContext],
    PromoRedemptionDecision | Awaitable[PromoRedemptionDecision],
]


@dataclass(frozen=True)
class PromoCheckoutSuggestionContext:
    """Read-only context for plugins that can suggest a checkout promo code."""

    session: Any
    user_id: int
    sale_mode_base: str | None = None
    months: int | None = None
    traffic_gb: float | None = None
    partner_program_enabled: bool = True


PromoCheckoutSuggestionProvider = Callable[
    [PromoCheckoutSuggestionContext],
    str | Sequence[str] | Awaitable[str | Sequence[str] | None] | None,
]

_extra_promo_redemption_policies: list[PromoRedemptionPolicy] = []
_owner_policy_plugins: set[str] = set()
_promo_checkout_suggestion_providers: list[PromoCheckoutSuggestionProvider] = []


async def _core_state_policy(ctx: PromoRedemptionContext) -> PromoRedemptionDecision:
    promo = ctx.promo_model
    now = datetime.now(UTC)
    valid_until = getattr(promo, "valid_until", None)
    if valid_until is not None and valid_until.tzinfo is None:
        valid_until = valid_until.replace(tzinfo=UTC)
    if not bool(getattr(promo, "is_active", False)):
        return PromoRedemptionDecision.deny("promo_code_not_found")
    if valid_until is not None and valid_until <= now:
        return PromoRedemptionDecision.deny("promo_code_expired")
    if int(getattr(promo, "current_activations", 0) or 0) >= int(
        getattr(promo, "max_activations", 0) or 0
    ):
        return PromoRedemptionDecision.deny("promo_code_exhausted")
    activation = await promo_code_dal.get_user_activation_for_promo(
        ctx.session,
        int(promo.promo_code_id),
        ctx.user_id,
        payment_id=ctx.payment_id,
    )
    if activation is not None:
        if ctx.payment_id is not None and int(getattr(activation, "payment_id", 0) or 0) == int(
            ctx.payment_id
        ):
            return PromoRedemptionDecision.allow()
        maximum = getattr(promo, "max_uses_per_user", 1)
        if not ctx.effects.allows_repeat_purchases or not await can_repeat_activation(
            ctx.session, int(promo.promo_code_id), ctx.user_id, maximum
        ):
            return PromoRedemptionDecision.deny("promo_code_already_used_by_user")
    has_pending = await promo_code_dal.user_has_pending_payment_with_promo(
        ctx.session,
        ctx.user_id,
        int(promo.promo_code_id),
        exclude_payment_id=ctx.payment_id,
    )
    if has_pending:
        return PromoRedemptionDecision.deny("promo_code_pending_payment_exists")
    pending_reservations = await promo_code_dal.count_pending_payments_with_promo(
        ctx.session,
        int(promo.promo_code_id),
        exclude_payment_id=ctx.payment_id,
    )
    if int(getattr(promo, "current_activations", 0) or 0) + pending_reservations >= int(
        getattr(promo, "max_activations", 0) or 0
    ):
        return PromoRedemptionDecision.deny("promo_code_exhausted")
    if bool(
        getattr(promo, "new_customers_only", False)
    ) and not await new_customer_redemption_allowed(
        ctx.session,
        ctx.user_id,
        promo_code_id=int(promo.promo_code_id),
        payment_id=ctx.payment_id,
    ):
        return PromoRedemptionDecision.deny("promo_code_new_customers_only")
    return PromoRedemptionDecision.allow()


def _core_threshold_policy(ctx: PromoRedemptionContext) -> PromoRedemptionDecision:
    if ctx.effects.meets_threshold(
        sale_mode_base=ctx.sale_mode_base,
        months=ctx.months,
        duration_days=ctx.duration_days,
        traffic_gb=ctx.traffic_gb,
    ):
        return PromoRedemptionDecision.allow()
    if ctx.effects.min_subscription_days is not None and ctx.sale_mode_base == "subscription":
        return PromoRedemptionDecision.deny(
            "promo_code_min_days_required", days=ctx.effects.min_subscription_days
        )
    if ctx.effects.min_subscription_months is not None and ctx.sale_mode_base == "subscription":
        return PromoRedemptionDecision.deny(
            "promo_code_min_period_required",
            months=ctx.effects.min_subscription_months,
        )
    return PromoRedemptionDecision.deny(
        "promo_code_min_traffic_required",
        traffic_gb=ctx.effects.min_traffic_gb,
    )


_CORE_PROMO_REDEMPTION_POLICIES: tuple[PromoRedemptionPolicy, ...] = (
    _core_state_policy,
    _core_threshold_policy,
)


def register_promo_redemption_policy(
    policy: PromoRedemptionPolicy, *, owner_plugin_id: str | None = None
) -> None:
    if not callable(policy):
        raise TypeError("policy must be callable")
    if policy not in _extra_promo_redemption_policies:
        _extra_promo_redemption_policies.append(policy)
    if owner_plugin_id:
        _owner_policy_plugins.add(owner_plugin_id)


def register_promo_checkout_suggestion_provider(
    provider: PromoCheckoutSuggestionProvider,
) -> None:
    """Register a non-authoritative source of personal checkout promo codes."""

    if not callable(provider):
        raise TypeError("provider must be callable")
    if provider not in _promo_checkout_suggestion_providers:
        _promo_checkout_suggestion_providers.append(provider)


def reset_promo_redemption_policies() -> None:
    _extra_promo_redemption_policies.clear()
    _owner_policy_plugins.clear()
    _promo_checkout_suggestion_providers.clear()


def iter_promo_redemption_policies() -> tuple[PromoRedemptionPolicy, ...]:
    return (*_CORE_PROMO_REDEMPTION_POLICIES, *_extra_promo_redemption_policies)


async def evaluate_promo_access(
    ctx: PromoRedemptionContext,
    *,
    include_policies: bool = True,
) -> PromoRedemptionDecision:
    if getattr(ctx.promo_model, "partner_id", None) and not await partner_redemption_allowed(ctx):
        return PromoRedemptionDecision.deny("promo_code_not_found")
    recipient = getattr(ctx.promo_model, "user_id", None)
    if recipient is not None and int(recipient) != int(ctx.user_id):
        return PromoRedemptionDecision.deny("promo_code_not_found")
    owner = getattr(ctx.promo_model, "owner_plugin_id", None)
    if owner:
        # This policy is part of Core's persisted resource boundary. It works
        # even when the owner failed to import or the process is in safe mode.
        if owner not in _owner_policy_plugins:
            return PromoRedemptionDecision.deny("promo_code_not_found")
        if recipient is None:
            return PromoRedemptionDecision.deny("promo_code_not_found")
    for policy in tuple(_extra_promo_redemption_policies) if include_policies else ():
        result = policy(ctx)
        if inspect_module.isawaitable(result):
            result = await result
        if not result.allowed:
            return result
    return PromoRedemptionDecision.allow()


async def evaluate_promo_redemption(ctx: PromoRedemptionContext) -> PromoRedemptionDecision:
    access = await evaluate_promo_access(ctx)
    if not access.allowed:
        return access
    for policy in _CORE_PROMO_REDEMPTION_POLICIES:
        result = policy(ctx)
        if inspect_module.isawaitable(result):
            result = await result
        if not result.allowed:
            return result
    return PromoRedemptionDecision.allow()


async def resolve_promo_checkout_suggestion(
    ctx: PromoCheckoutSuggestionContext,
) -> str | None:
    """Return the first usable-looking code contributed by a plugin.

    Checkout still validates the code against the selected plan and payment
    method. Suggestions are optional presentation hints, so a broken provider
    is logged and skipped instead of making the core account payload fail.
    """

    suggestions = await resolve_promo_checkout_suggestions(ctx)
    return suggestions[0] if suggestions else None


async def resolve_promo_checkout_suggestions(
    ctx: PromoCheckoutSuggestionContext,
) -> tuple[str, ...]:
    """Collect de-duplicated checkout candidates contributed by plugins."""

    suggestions: list[str] = []
    seen: set[str] = set()
    for provider in (partner_checkout_suggestion, *tuple(_promo_checkout_suggestion_providers)):
        try:
            result = provider(ctx)
            if inspect_module.isawaitable(result):
                result = await result
        except Exception:
            logger.exception("Promo checkout suggestion provider failed")
            continue
        values = [result] if isinstance(result, str) else list(result or ())
        for value in values:
            code = str(value or "").strip()
            normalized = code.casefold()
            if not code or normalized in seen:
                continue
            seen.add(normalized)
            suggestions.append(code)
            if len(suggestions) >= 50:
                return tuple(suggestions)
    return tuple(suggestions)
