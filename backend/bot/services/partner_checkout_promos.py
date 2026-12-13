"""Attribution and first-purchase checks shared by all checkout channels."""

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import and_, exists, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from db.models import Payment, PromoCode
from db.partner_models import PartnerClient, PartnerProfile


def eligible_partner_code(user_id: int, payment_id: int | None = None, *, exhausted: bool = False):
    # Balance deposits are not purchases. All completed store purchases exhaust the offer.
    prior = select(Payment.payment_id).where(
        Payment.user_id == user_id,
        or_(
            and_(
                Payment.status.in_(("succeeded", "refunded", "reversed")),
                or_(
                    Payment.amount > 0,
                    Payment.partner_first_purchase_promo.is_(True),
                    and_(
                        Payment.checkout_total_amount > 0,
                        Payment.funding_source.in_(
                            ("internal_user_balance", "internal_partner_balance")
                        ),
                    ),
                ),
            ),
            and_(
                Payment.partner_first_purchase_promo.is_(True),
                or_(
                    Payment.status.like("pending%"),
                    Payment.status.in_(
                        (
                            "waiting_for_capture",
                            "succeeded_pending_finalization",
                            "succeeded_pending_review",
                        )
                    ),
                ),
            ),
        ),
        or_(Payment.sale_mode.is_(None), ~Payment.sale_mode.like("balance_topup%")),
    )
    if payment_id:
        prior = prior.where(Payment.payment_id != payment_id)
    return (
        select(PromoCode.code)
        .join(PartnerProfile, PartnerProfile.partner_id == PromoCode.partner_id)
        .join(PartnerClient, PartnerClient.partner_id == PartnerProfile.partner_id)
        .where(
            PartnerClient.client_user_id == user_id,
            PartnerClient.source.in_(("partner_telegram_link", "partner_web_link")),
            PartnerClient.eligible_from <= datetime.now(UTC),
            PartnerProfile.status == "active",
            PromoCode.partner_enabled.is_(True),
            PromoCode.is_active.is_(True),
            PromoCode.archived_at.is_(None),
            (
                PromoCode.current_activations >= PromoCode.max_activations
                if exhausted
                else PromoCode.current_activations < PromoCode.max_activations
            ),
            or_(PromoCode.valid_until.is_(None), PromoCode.valid_until > datetime.now(UTC)),
            ~exists(prior),
        )
    )


async def partner_promo_exhausted(session: AsyncSession, user_id: int, *, enabled: bool) -> bool:
    return bool(enabled and await session.scalar(eligible_partner_code(user_id, exhausted=True)))


async def partner_checkout_suggestion(ctx: Any) -> str | None:
    if not getattr(ctx, "partner_program_enabled", True) or not isinstance(
        ctx.session, AsyncSession
    ):
        return None
    return await ctx.session.scalar(eligible_partner_code(ctx.user_id))


async def partner_redemption_allowed(ctx: Any) -> bool:
    if ctx.payment_id:
        # Once a provider payment has been created, its quoted discount is immutable.
        frozen = await ctx.session.scalar(
            select(Payment.payment_id).where(
                Payment.payment_id == ctx.payment_id,
                Payment.user_id == ctx.user_id,
                Payment.promo_code_id == ctx.promo_model.promo_code_id,
            )
        )
        if frozen:
            return True
    stmt = eligible_partner_code(ctx.user_id, ctx.payment_id).where(
        PromoCode.promo_code_id == ctx.promo_model.promo_code_id
    )
    return bool(await ctx.session.scalar(stmt))
