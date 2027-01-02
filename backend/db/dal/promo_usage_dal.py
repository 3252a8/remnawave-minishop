"""Per-customer redemption budgets and customer eligibility checks."""

from dataclasses import dataclass

from sqlalchemy import ColumnElement, Select, and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from db.models import Payment, PromoCodeActivation, Subscription
from db.payment_history import (
    AWAITING_PAYMENT_STATUSES,
    CONFIRMED_PAYMENT_STATUSES,
    PROCESSING_PAYMENT_STATUSES,
)

_CONFIRMED_PAYMENT_STATUSES = tuple(sorted(CONFIRMED_PAYMENT_STATUSES))
_PENDING_PAYMENT_STATUSES = tuple(sorted(AWAITING_PAYMENT_STATUSES | PROCESSING_PAYMENT_STATUSES))

# Subscriptions nobody paid for (admin/bonus/trial/gift/welcome grants or
# panel-synced rows without a payment provider). Matches user_subscription_segments
# plus free trial, gift, manual, and registration grants.
_UNPAID_SUBSCRIPTION_PROVIDERS = (
    "",
    "admin",
    "promo",
    "referral",
    "bonus",
    "trial",
    "gift",
    "family",
    "manual",
    "registration",
)


@dataclass(frozen=True)
class PromoUserLimit:
    maximum: int | None


async def can_repeat_activation(
    session: AsyncSession, promo_code_id: int, user_id: int, maximum: int | None
) -> bool:
    """Called after an earlier redemption was found; NULL means unlimited.

    Retained merged-account history and explicit administrator grants still
    count: merging accounts must not create another redemption allowance.
    Writers must hold the user's transaction lock before relying on this result.
    """
    if maximum is None:
        return True
    if maximum <= 1:
        return False
    result = await session.execute(
        select(func.count(PromoCodeActivation.activation_id)).where(
            PromoCodeActivation.promo_code_id == promo_code_id,
            PromoCodeActivation.user_id == user_id,
        )
    )
    return int(result.scalar_one()) < maximum


def pending_promo_payment() -> ColumnElement[bool]:
    """Reserve a code consistently across providers, including active Crypto Pay invoices."""
    status = func.lower(Payment.status)
    return or_(status.like("pending%"), status.in_(_PENDING_PAYMENT_STATUSES))


def prior_first_purchase_payment_query(user_id: int, payment_id: int | None = None) -> Select[int]:
    """Return a query matching prior store purchases or in-flight first-purchase promo invoices."""
    status = func.lower(Payment.status)
    prior_payment = select(Payment.payment_id).where(
        Payment.user_id == user_id,
        or_(
            and_(
                status.in_(_CONFIRMED_PAYMENT_STATUSES),
                or_(
                    Payment.amount > 0,
                    Payment.partner_first_purchase_promo.is_(True),
                    Payment.promo_new_customers_only.is_(True),
                    Payment.funding_source == "checkout_promo",
                    and_(
                        Payment.checkout_total_amount > 0,
                        Payment.funding_source.in_(
                            ("internal_user_balance", "internal_partner_balance")
                        ),
                    ),
                ),
            ),
            and_(
                or_(
                    Payment.promo_new_customers_only.is_(True),
                    Payment.partner_first_purchase_promo.is_(True),
                ),
                pending_promo_payment(),
            ),
        ),
        or_(Payment.sale_mode.is_(None), ~Payment.sale_mode.like("balance_topup%")),
    )
    if payment_id is not None:
        prior_payment = prior_payment.where(Payment.payment_id != payment_id)
    return prior_payment


async def new_customer_redemption_allowed(
    session: AsyncSession,
    user_id: int,
    *,
    promo_code_id: int | None = None,
    payment_id: int | None = None,
) -> bool:
    """Return True only when the customer has no prior store purchases or paid subscriptions.

    Already-created invoices carrying this code remain immutable on webhook
    fulfillment or replay, matching partner first-purchase semantics. Balance
    deposits, free trials, referral welcome bonuses, and canceled/failed
    payment attempts do not disqualify a new customer.
    """
    if payment_id is not None and promo_code_id is not None:
        frozen = await session.scalar(
            select(Payment.payment_id).where(
                Payment.payment_id == payment_id,
                Payment.user_id == user_id,
                Payment.promo_code_id == promo_code_id,
            )
        )
        if frozen is not None:
            return True

    if (
        await session.scalar(prior_first_purchase_payment_query(user_id, payment_id).limit(1))
        is not None
    ):
        return False

    provider_value = func.lower(func.trim(func.coalesce(Subscription.provider, "")))
    panel_status = func.upper(func.trim(func.coalesce(Subscription.status_from_panel, "")))
    prior_paid_subscription = (
        select(Subscription.subscription_id)
        .where(
            Subscription.user_id == user_id,
            panel_status != "TRIAL",
            panel_status != "PANEL_UPDATE_FAILED",
            provider_value.not_in(_UNPAID_SUBSCRIPTION_PROVIDERS),
        )
        .limit(1)
    )
    return await session.scalar(prior_paid_subscription) is None
