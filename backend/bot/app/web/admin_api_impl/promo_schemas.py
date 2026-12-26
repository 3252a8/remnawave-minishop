"""Activation-code response contracts, re-exported by the admin schema facade."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from bot.app.web.http_contracts import HttpResponseModel
from bot.services.promo_effects import PromoEffects, summarize_effects

from .user_brief_schema import AdminUserBriefOut


class PromoOptionOut(HttpResponseModel):
    code: str
    max_activations: int
    current_activations: int
    user_id: int | None = None

    @classmethod
    def from_orm_promo(cls, promo: Any) -> PromoOptionOut:
        return cls(
            code=str(promo.code),
            max_activations=int(promo.max_activations),
            current_activations=int(promo.current_activations or 0),
            user_id=int(promo.user_id) if getattr(promo, "user_id", None) else None,
        )


class PromoIssuanceSourceOut(HttpResponseModel):
    kind: Literal["manual", "birthday", "plugin", "survey", "unknown"]
    plugin: str | None = None
    reason: str | None = None

    @classmethod
    def from_orm_promo(cls, promo: Any, origin: str) -> PromoIssuanceSourceOut:
        plugin = getattr(promo, "issuer_plugin_id", None) or getattr(promo, "owner_plugin_id", None)
        if plugin or origin == "extension":
            reason = getattr(promo, "issuance_reason", None)
            if not reason and plugin and origin not in {"admin", "extension"}:
                # Existing issuers can have a short, owner-prefixed origin key.
                reason = origin.removeprefix(f"{plugin}_").removeprefix(f"{plugin}-")
            return cls(kind="plugin", plugin=plugin, reason=reason or None)
        if origin == "admin":
            return cls(kind="manual")
        if origin.startswith("birthday-"):
            return cls(kind="birthday")
        if origin.startswith("survey_"):
            return cls(kind="survey")
        return cls(kind="unknown")


class PromoOut(HttpResponseModel):
    partner_id: int | None = None
    partner_enabled: bool = False
    # The partner a first-purchase code belongs to, as the partners list names them.
    partner_label: str | None = None
    partner_user: AdminUserBriefOut | None = None
    id: int
    code: str
    bot_link: str | None = None
    webapp_link: str | None = None
    bonus_days: int
    regular_traffic_gb: float = 0
    premium_traffic_gb: float = 0
    balance_amount_minor: int = 0
    balance_currency: str | None = None
    discount_percent: float | None = None
    duration_multiplier: float | None = None
    traffic_multiplier: float | None = None
    bonus_requires_payment: bool = False
    new_customers_only: bool = False
    applies_to: str
    min_subscription_months: int | None = None
    min_subscription_days: int | None = None
    target_tariff_key: str | None = None
    subscription_tariff_key: str | None = None
    exact_subscription_days: int | None = None
    min_traffic_gb: float | None = None
    origin: str
    issuance_source: PromoIssuanceSourceOut | None = None
    effect_summary: str
    max_activations: int
    max_uses_per_user: int | None = 1
    current_activations: int
    is_active: bool
    valid_until: datetime | None = None
    created_at: datetime | None = None
    created_by_admin_id: int | None = None
    # Set by whoever issued the code for one customer; the sole personal
    # signal. Read-only here: the admin API never assigns or clears an owner.
    user_id: int | None = None
    user_username: str | None = None
    user_name: str | None = None

    @classmethod
    def from_orm_promo(
        cls,
        promo: Any,
        *,
        bot_link: str | None = None,
        webapp_link: str | None = None,
        owner: tuple[str | None, str | None] | None = None,
        partner: tuple[str, AdminUserBriefOut | None] | None = None,
    ) -> PromoOut:
        effects = PromoEffects.from_model(promo)
        origin = str(getattr(promo, "origin", None) or "admin")
        return cls(
            id=int(promo.promo_code_id),
            code=promo.code,
            bot_link=bot_link,
            webapp_link=webapp_link,
            bonus_days=int(promo.bonus_days),
            regular_traffic_gb=effects.regular_traffic_gb,
            premium_traffic_gb=effects.premium_traffic_gb,
            balance_amount_minor=effects.balance_amount_minor,
            balance_currency=effects.balance_currency,
            discount_percent=effects.discount_percent,
            duration_multiplier=(
                effects.duration_multiplier if effects.duration_multiplier != 1.0 else None
            ),
            traffic_multiplier=(
                effects.traffic_multiplier if effects.traffic_multiplier != 1.0 else None
            ),
            bonus_requires_payment=bool(effects.bonus_requires_payment),
            new_customers_only=bool(effects.new_customers_only),
            applies_to=effects.applies_to,
            min_subscription_months=effects.min_subscription_months,
            min_subscription_days=effects.min_subscription_days,
            partner_id=getattr(promo, "partner_id", None),
            partner_enabled=bool(getattr(promo, "partner_enabled", False)),
            partner_label=partner[0] if partner else None,
            partner_user=partner[1] if partner else None,
            target_tariff_key=effects.target_tariff_key,
            subscription_tariff_key=effects.subscription_tariff_key,
            exact_subscription_days=effects.exact_subscription_days,
            min_traffic_gb=effects.min_traffic_gb,
            origin=origin,
            issuance_source=PromoIssuanceSourceOut.from_orm_promo(promo, origin)
            if getattr(promo, "user_id", None)
            else None,
            effect_summary=summarize_effects(effects),
            max_activations=int(promo.max_activations),
            max_uses_per_user=getattr(promo, "max_uses_per_user", 1),
            current_activations=int(promo.current_activations or 0),
            is_active=bool(promo.is_active),
            valid_until=promo.valid_until,
            created_at=promo.created_at,
            created_by_admin_id=int(promo.created_by_admin_id)
            if promo.created_by_admin_id
            else None,
            user_id=int(promo.user_id) if getattr(promo, "user_id", None) else None,
            user_username=owner[0] if owner else None,
            user_name=owner[1] if owner else None,
        )
