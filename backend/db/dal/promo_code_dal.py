import logging
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import and_, case, delete, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from db.dal._sqlalchemy import rowcount
from db.dal.promo_usage_dal import PromoUserLimit, can_repeat_activation, pending_promo_payment
from db.models import Payment, PromoCode, PromoCodeActivation, User

logger = logging.getLogger(__name__)

_ARCHIVED_CODE_PREFIX = "__ARCHIVED_PROMO__"


@dataclass(frozen=True)
class PromoRevenueCurrency:
    currency: str
    amount: float
    payments: int


@dataclass(frozen=True)
class PromoRevenueSummary:
    payments_total: int
    revenue_payments: int
    currencies: list[PromoRevenueCurrency]


def _archived_storage_code(promo: PromoCode, attempt: int = 0) -> str:
    suffix = f"_{attempt}" if attempt else ""
    public_code = str(promo.archived_code or promo.code or "").strip()
    return f"{_ARCHIVED_CODE_PREFIX}{int(promo.promo_code_id)}{suffix}__{public_code}"


async def create_promo_code(session: AsyncSession, promo_data: dict[str, Any]) -> PromoCode:
    new_promo = PromoCode(**promo_data)
    session.add(new_promo)
    await session.flush()
    await session.refresh(new_promo)
    logger.info("Promo code '%s' created with ID %s", new_promo.code, new_promo.promo_code_id)
    return new_promo


async def get_promo_code_by_id(
    session: AsyncSession,
    promo_code_id: int,
    *,
    for_update: bool = False,
) -> PromoCode | None:
    if not for_update:
        return await session.get(PromoCode, promo_code_id)
    result = await session.execute(
        select(PromoCode).where(PromoCode.promo_code_id == promo_code_id).with_for_update()
    )
    return result.scalar_one_or_none()


def _promo_lookup_candidates(code_str: str, *, preserve_case: bool) -> list[str]:
    code = str(code_str or "").strip()
    if not code:
        return []
    candidates = [code] if preserve_case else []
    upper_code = code.upper()
    if upper_code not in candidates:
        candidates.append(upper_code)
    return candidates


async def get_promo_code_by_code(
    session: AsyncSession, code_str: str, *, preserve_case: bool = False
) -> PromoCode | None:
    """Get promo code by code string (regardless of active status)"""
    for candidate in _promo_lookup_candidates(code_str, preserve_case=preserve_case):
        stmt = select(PromoCode).where(PromoCode.code == candidate)
        result = await session.execute(stmt)
        promo = result.scalar_one_or_none()
        if promo:
            return promo
    return None


async def get_active_promo_code_by_code_str(
    session: AsyncSession,
    code_str: str,
    *,
    preserve_case: bool = False,
    for_update: bool = False,
) -> PromoCode | None:
    now = datetime.now(UTC)
    for candidate in _promo_lookup_candidates(code_str, preserve_case=preserve_case):
        stmt = select(PromoCode).where(
            PromoCode.code == candidate,
            PromoCode.is_active == True,
            PromoCode.archived_at == None,
            PromoCode.current_activations < PromoCode.max_activations,
            or_(PromoCode.valid_until == None, PromoCode.valid_until > now),
        )
        if for_update:
            stmt = stmt.with_for_update()
        result = await session.execute(stmt)
        promo = result.scalar_one_or_none()
        if promo:
            return promo
    return None


async def get_all_active_promo_codes(
    session: AsyncSession, limit: int = 20, offset: int = 0
) -> list[PromoCode]:
    stmt = (
        select(PromoCode)
        .where(
            PromoCode.is_active == True,
            PromoCode.archived_at == None,
            or_(PromoCode.valid_until == None, PromoCode.valid_until > datetime.now(UTC)),
        )
        .order_by(PromoCode.created_at.desc())
        .limit(limit)
        .offset(offset)
    )
    result = await session.execute(stmt)
    return list(result.scalars().all())


def _escaped_like_fragment(value: str) -> str:
    """Escape user text before using it inside a LIKE contains pattern."""

    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


async def get_usable_promo_codes_for_picker(
    session: AsyncSession,
    *,
    search: str | None = None,
    personal: bool | None = None,
    limit: int = 50,
) -> list[PromoCode]:
    """Return redeemable promo codes ordered for an admin autocomplete.

    Search treats wildcard characters literally and ranks an exact code before
    prefix and substring matches. Without a search term, shared codes lead the
    result; callers can request each ownership kind separately to reserve room
    for both groups in a bounded dropdown.
    """

    now = datetime.now(UTC)
    normalized_search = str(search or "").strip().lower()
    lowered_code = func.lower(PromoCode.code)
    filters: list[Any] = [
        PromoCode.archived_at == None,
        PromoCode.is_active.is_(True),
        func.coalesce(PromoCode.current_activations, 0)
        < func.coalesce(PromoCode.max_activations, 0),
        or_(PromoCode.valid_until == None, PromoCode.valid_until > now),
        *_promo_owner_filter(personal),
    ]
    order: list[Any] = []
    if normalized_search:
        escaped_search = _escaped_like_fragment(normalized_search)
        filters.append(lowered_code.like(f"%{escaped_search}%", escape="\\"))
        order.append(
            case(
                (lowered_code == normalized_search, 0),
                (lowered_code.like(f"{escaped_search}%", escape="\\"), 1),
                else_=2,
            )
        )
    order.extend(
        (
            case((PromoCode.user_id.is_(None), 0), else_=1),
            lowered_code.asc(),
            PromoCode.promo_code_id.desc(),
        )
    )
    stmt = select(PromoCode).where(*filters).order_by(*order).limit(min(100, max(1, int(limit))))
    result = await session.execute(stmt)
    return list(result.scalars().all())


def _promo_owner_filter(personal: bool | None) -> list[Any]:
    """Narrow a promo query to personal or shared codes.

    ``user_id`` is the only ownership signal: a code minted for one customer
    carries it, an ordinary code does not. The number of allowed activations
    says nothing about ownership and is deliberately not consulted.
    """

    if personal is None:
        return []
    return [PromoCode.user_id != None] if personal else [PromoCode.user_id == None]


def _promo_management_filters(
    *,
    personal: bool | None,
    search: str | None,
    status: str | None,
    scope: str | None,
    partner_only: bool = False,
) -> list[Any]:
    now = datetime.now(UTC)
    filters: list[Any] = [PromoCode.archived_at == None, *_promo_owner_filter(personal)]
    if partner_only:
        filters.append(PromoCode.partner_id.is_not(None))
    normalized_search = str(search or "").strip().lower()
    if normalized_search:
        escaped_search = _escaped_like_fragment(normalized_search)
        filters.append(func.lower(PromoCode.code).like(f"%{escaped_search}%", escape="\\"))

    normalized_scope = str(scope or "").strip().lower()
    if normalized_scope in {"all", "subscription", "traffic", "traffic_topup", "hwid"}:
        filters.append(func.lower(PromoCode.applies_to) == normalized_scope)

    normalized_status = str(status or "").strip().lower()
    not_expired = or_(PromoCode.valid_until == None, PromoCode.valid_until > now)
    has_capacity = func.coalesce(PromoCode.current_activations, 0) < func.coalesce(
        PromoCode.max_activations, 0
    )
    if normalized_status == "active":
        filters.extend((PromoCode.is_active.is_(True), not_expired, has_capacity))
    elif normalized_status == "disabled":
        filters.append(PromoCode.is_active.is_(False))
    elif normalized_status == "expired":
        filters.extend(
            (
                PromoCode.is_active.is_(True),
                PromoCode.valid_until.is_not(None),
                PromoCode.valid_until <= now,
            )
        )
    elif normalized_status == "used_up":
        filters.extend(
            (
                PromoCode.is_active.is_(True),
                not_expired,
                func.coalesce(PromoCode.current_activations, 0)
                >= func.coalesce(PromoCode.max_activations, 0),
            )
        )
    return filters


async def assigned_partner_promo(session: AsyncSession, partner_id: int) -> PromoCode | None:
    return await session.scalar(
        select(PromoCode)
        .where(
            PromoCode.partner_id == partner_id,
            PromoCode.partner_enabled.is_(True),
            PromoCode.is_active.is_(True),
            PromoCode.archived_at.is_(None),
            PromoCode.user_id.is_(None),
        )
        .order_by(PromoCode.promo_code_id.desc())
        .limit(1)
    )


async def get_all_promo_codes_with_details(
    session: AsyncSession,
    limit: int = 50,
    offset: int = 0,
    *,
    personal: bool | None = None,
    sort: str = "created_desc",
    search: str | None = None,
    status: str | None = None,
    scope: str | None = None,
    partner_only: bool = False,
) -> list[PromoCode]:
    """Get all promo codes (active and inactive) with pagination for management"""
    has_bonus = func.coalesce(PromoCode.bonus_days, 0) > 0
    has_regular_traffic_grant = func.coalesce(PromoCode.regular_traffic_gb, 0) > 0
    has_premium_traffic_grant = func.coalesce(PromoCode.premium_traffic_gb, 0) > 0
    has_discount = func.coalesce(PromoCode.discount_percent, 0) > 0
    has_duration = func.coalesce(PromoCode.duration_multiplier, 1) > 1
    has_traffic = func.coalesce(PromoCode.traffic_multiplier, 1) > 1
    has_balance_credit = func.coalesce(PromoCode.balance_amount_minor, 0) > 0
    effect_count = (
        case((has_bonus, 1), else_=0)
        + case((has_regular_traffic_grant, 1), else_=0)
        + case((has_premium_traffic_grant, 1), else_=0)
        + case((has_discount, 1), else_=0)
        + case((has_duration, 1), else_=0)
        + case((has_traffic, 1), else_=0)
    )
    type_rank = case(
        (effect_count > 1, 2),
        (has_discount, 1),
        (or_(has_duration, has_traffic), 3),
        (has_balance_credit, 4),
        else_=0,
    )
    status_rank = case(
        (PromoCode.is_active.is_(False), 0),
        (
            and_(PromoCode.valid_until.is_not(None), PromoCode.valid_until <= datetime.now(UTC)),
            1,
        ),
        (PromoCode.current_activations >= PromoCode.max_activations, 2),
        else_=3,
    )
    issuer = func.coalesce(PromoCode.issuer_plugin_id, PromoCode.owner_plugin_id)
    source_rank = case(
        (or_(issuer.is_not(None), PromoCode.origin == "extension"), 2),
        (PromoCode.origin == "admin", 0),
        (PromoCode.origin.startswith("birthday-"), 1),
        (PromoCode.origin.startswith("survey_", autoescape=True), 3),
        else_=4,
    )
    sort_columns: dict[str, tuple[Any, ...]] = {
        "code": (PromoCode.code,),
        "source": (source_rank, issuer, func.coalesce(PromoCode.issuance_reason, PromoCode.origin)),
        "type": (type_rank,),
        "effect": (
            PromoCode.bonus_days,
            PromoCode.regular_traffic_gb,
            PromoCode.premium_traffic_gb,
            PromoCode.discount_percent,
            PromoCode.duration_multiplier,
            PromoCode.traffic_multiplier,
            PromoCode.balance_amount_minor,
        ),
        "scope": (PromoCode.applies_to,),
        "eligibility": (
            PromoCode.new_customers_only,
            PromoCode.subscription_tariff_key,
            PromoCode.exact_subscription_days,
            PromoCode.min_subscription_days,
            PromoCode.min_subscription_months,
            PromoCode.min_traffic_gb,
        ),
        "activations": (PromoCode.current_activations, PromoCode.max_activations),
        "status": (status_rank,),
        "valid_until": (PromoCode.valid_until,),
        "created": (PromoCode.created_at,),
    }
    sort_key, _, direction = (sort or "created_desc").lower().rpartition("_")
    descending = direction != "asc"
    columns = sort_columns.get(sort_key, sort_columns["created"])
    order = [
        column.desc().nullslast() if descending else column.asc().nullslast() for column in columns
    ]
    order.append(PromoCode.promo_code_id.desc() if descending else PromoCode.promo_code_id.asc())
    stmt = (
        select(PromoCode)
        .where(
            *_promo_management_filters(
                personal=personal,
                search=search,
                status=status,
                scope=scope,
                partner_only=partner_only,
            )
        )
        .order_by(*order)
        .limit(limit)
        .offset(offset)
    )
    result = await session.execute(stmt)
    return list(result.scalars().all())


async def get_promo_codes_count(
    session: AsyncSession,
    *,
    personal: bool | None = None,
    search: str | None = None,
    status: str | None = None,
    scope: str | None = None,
    partner_only: bool = False,
) -> int:
    """Get total count of all promo codes"""
    stmt = select(func.count(PromoCode.promo_code_id)).where(
        *_promo_management_filters(
            personal=personal,
            search=search,
            status=status,
            scope=scope,
            partner_only=partner_only,
        )
    )
    result = await session.execute(stmt)
    return result.scalar_one()


async def get_promo_activations_by_code_id(
    session: AsyncSession,
    promo_code_id: int,
    limit: int | None = None,
    offset: int = 0,
    *,
    sort: str = "date_desc",
) -> list[PromoCodeActivation]:
    """Get activation history for a specific promo code with optional pagination."""
    user_name = func.nullif(
        func.trim(func.coalesce(User.first_name, "") + " " + func.coalesce(User.last_name, "")),
        "",
    )
    user_label = func.coalesce(user_name, User.username, User.email)
    sort_columns: dict[str, tuple[Any, ...]] = {
        "user": (user_label, PromoCodeActivation.user_id),
        "date": (PromoCodeActivation.activated_at,),
        "payment": (PromoCodeActivation.payment_id,),
        "amount": (Payment.amount,),
        "base": (PromoCodeActivation.base_amount,),
        "discount": (PromoCodeActivation.discount_amount,),
        "grant": (
            PromoCodeActivation.granted_days,
            PromoCodeActivation.granted_gb,
            PromoCodeActivation.balance_amount_minor,
        ),
        "effect": (PromoCodeActivation.effect_summary,),
        "status": (Payment.status,),
        "provider": (Payment.provider,),
    }
    sort_key, _, direction = (sort or "date_desc").lower().rpartition("_")
    descending = direction != "asc"
    columns = sort_columns.get(sort_key, sort_columns["date"])
    order = [
        column.desc().nullslast() if descending else column.asc().nullslast() for column in columns
    ]
    order.append(
        PromoCodeActivation.activation_id.desc()
        if descending
        else PromoCodeActivation.activation_id.asc()
    )
    stmt = (
        select(PromoCodeActivation)
        .outerjoin(User, User.user_id == PromoCodeActivation.user_id)
        .outerjoin(Payment, Payment.payment_id == PromoCodeActivation.payment_id)
        .options(
            selectinload(PromoCodeActivation.user),
            selectinload(PromoCodeActivation.payment),
        )
        .where(PromoCodeActivation.promo_code_id == promo_code_id)
        .order_by(*order)
        .offset(offset)
    )
    if limit is not None:
        stmt = stmt.limit(limit)
    result = await session.execute(stmt)
    return list(result.scalars().all())


async def count_promo_activations_by_code_id(session: AsyncSession, promo_code_id: int) -> int:
    """Count total activations for a specific promo code."""
    stmt = (
        select(func.count())
        .select_from(PromoCodeActivation)
        .where(PromoCodeActivation.promo_code_id == promo_code_id)
    )
    result = await session.execute(stmt)
    return result.scalar_one()


async def count_payments_by_promo_code_id(session: AsyncSession, promo_code_id: int) -> int:
    stmt = select(func.count()).select_from(Payment).where(Payment.promo_code_id == promo_code_id)
    result = await session.execute(stmt)
    return int(result.scalar_one() or 0)


async def get_promo_revenue_summary(
    session: AsyncSession, promo_code_id: int
) -> PromoRevenueSummary:
    """Summarize recognized external revenue without mixing currencies."""

    total_result = await session.execute(
        select(func.count(Payment.payment_id)).where(Payment.promo_code_id == promo_code_id)
    )
    payments_total = int(total_result.scalar_one() or 0)
    currency = func.upper(
        func.coalesce(func.nullif(func.trim(Payment.currency), ""), "UNKNOWN")
    ).label("currency")
    revenue_result = await session.execute(
        select(
            currency,
            func.coalesce(func.sum(Payment.amount), 0.0).label("amount"),
            func.count(Payment.payment_id).label("payments"),
        )
        .where(
            Payment.promo_code_id == promo_code_id,
            Payment.status == "succeeded",
            Payment.funding_source == "external",
        )
        .group_by(currency)
        .order_by(currency.asc())
    )
    currencies = [
        PromoRevenueCurrency(
            currency=str(row.currency),
            amount=float(row.amount or 0),
            payments=int(row.payments or 0),
        )
        for row in revenue_result.all()
    ]
    return PromoRevenueSummary(
        payments_total=payments_total,
        revenue_payments=sum(row.payments for row in currencies),
        currencies=currencies,
    )


async def update_promo_code(
    session: AsyncSession, promo_id: int, update_data: dict[str, Any]
) -> PromoCode | None:
    promo = await get_promo_code_by_id(session, promo_id)
    if not promo:
        return None
    for key, value in update_data.items():
        setattr(promo, key, value)
    await session.flush()
    await session.refresh(promo)
    from bot.services.advertising.offers import version_bindings

    await version_bindings(session, promo)
    return promo


async def release_archived_promo_code(session: AsyncSession, promo: PromoCode) -> PromoCode:
    if promo.archived_at is None:
        return promo
    if not promo.archived_code:
        promo.archived_code = str(promo.code or "").strip()
    if str(promo.code or "").startswith(_ARCHIVED_CODE_PREFIX):
        await session.flush()
        await session.refresh(promo)
        return promo

    for attempt in range(32):
        storage_code = _archived_storage_code(promo, attempt)
        existing = await get_promo_code_by_code(session, storage_code, preserve_case=True)
        if existing is None or int(existing.promo_code_id) == int(promo.promo_code_id):
            promo.code = storage_code
            promo.is_active = False
            await session.flush()
            await session.refresh(promo)
            return promo

    raise ValueError("archived_code_release_failed")


async def delete_promo_code(session: AsyncSession, promo_id: int) -> PromoCode | None:
    promo = await get_promo_code_by_id(session, promo_id)
    if not promo:
        return None
    activations_count = await count_promo_activations_by_code_id(session, promo_id)
    payments_count = await count_payments_by_promo_code_id(session, promo_id)
    from db.advertising_models import AdPromoBinding

    bound = (
        await session.execute(
            select(AdPromoBinding.id).where(AdPromoBinding.promo_code_id == promo_id).limit(1)
        )
    ).first()
    if activations_count > 0 or payments_count > 0 or bound:
        promo.is_active = False
        promo.archived_at = datetime.now(UTC)
        from bot.services.advertising.offers import version_bindings

        await version_bindings(session, promo)
        return await release_archived_promo_code(session, promo)

    await session.delete(promo)
    await session.flush()
    return promo


async def increment_promo_code_usage(session: AsyncSession, promo_code_id: int) -> PromoCode | None:
    stmt = (
        update(PromoCode)
        .where(
            PromoCode.promo_code_id == promo_code_id,
            PromoCode.current_activations < PromoCode.max_activations,
        )
        .values(current_activations=PromoCode.current_activations + 1)
        .returning(PromoCode.promo_code_id)
    )
    result = await session.execute(stmt)
    updated_id = result.scalar_one_or_none()
    if updated_id is None:
        logger.warning("Promo code ID %s already reached max activations.", promo_code_id)
        return None
    promo = await get_promo_code_by_id(session, int(updated_id))
    if promo:
        await session.refresh(promo)
    return promo


async def get_user_activation_for_promo(
    session: AsyncSession,
    promo_code_id: int,
    user_id: int,
    *,
    payment_id: int | None = None,
) -> PromoCodeActivation | None:
    stmt = select(PromoCodeActivation).where(
        PromoCodeActivation.promo_code_id == promo_code_id,
        PromoCodeActivation.user_id == user_id,
    )
    if payment_id is not None:
        # All historical redemptions survive a merge; payment retries must
        # find their own record rather than the first redemption of the code.
        stmt = stmt.order_by((PromoCodeActivation.payment_id == payment_id).desc().nulls_last())
    stmt = stmt.order_by(
        PromoCodeActivation.is_manual_override.asc(),
        PromoCodeActivation.merged_from_user_id.is_not(None).asc(),
        PromoCodeActivation.activated_at.asc(),
        PromoCodeActivation.activation_id.asc(),
    ).limit(1)
    result = await session.execute(stmt)
    return result.scalar_one_or_none()


async def record_promo_activation(
    session: AsyncSession,
    promo_code_id: int,
    user_id: int,
    payment_id: int | None = None,
    *,
    effect_summary: str | None = None,
    bonus_days: int | None = None,
    regular_traffic_gb: float | None = None,
    premium_traffic_gb: float | None = None,
    discount_percent: float | None = None,
    duration_multiplier: float | None = None,
    traffic_multiplier: float | None = None,
    applies_to: str | None = None,
    base_amount: float | None = None,
    discount_amount: float | None = None,
    charged_months: int | None = None,
    charged_days: int | None = None,
    charged_gb: float | None = None,
    granted_days: int | None = None,
    granted_gb: float | None = None,
    granted_regular_traffic_gb: float | None = None,
    granted_premium_traffic_gb: float | None = None,
) -> PromoCodeActivation | None:
    from .user_dal import lock_user_by_id

    if await lock_user_by_id(session, user_id) is None:
        logger.error("Cannot record promo activation: User %s not found.", user_id)
        return None

    existing_activation = await get_user_activation_for_promo(
        session, promo_code_id, user_id, payment_id=payment_id
    )
    if existing_activation:
        logger.info(
            "User %s has already activated promo code %s. Activation ID: %s",
            user_id,
            promo_code_id,
            existing_activation.activation_id,
        )
        return existing_activation

    from .user_dal import get_user_by_id

    user = await get_user_by_id(session, user_id)
    promo = await get_promo_code_by_id(session, promo_code_id)
    if not user or not promo:
        logger.error(
            "Cannot record promo activation: User %s or Promo %s not found.", user_id, promo_code_id
        )
        return None

    if payment_id:
        from .payment_dal import get_payment_by_db_id

        payment = await get_payment_by_db_id(session, payment_id)
        if not payment:
            logger.error("Cannot record promo activation: Payment %s not found.", payment_id)
            return None

    activation_data = {
        "promo_code_id": promo_code_id,
        "user_id": user_id,
        "payment_id": payment_id,
        "effect_summary": effect_summary,
        "bonus_days": bonus_days,
        "regular_traffic_gb": regular_traffic_gb,
        "premium_traffic_gb": premium_traffic_gb,
        "discount_percent": discount_percent,
        "duration_multiplier": duration_multiplier,
        "traffic_multiplier": traffic_multiplier,
        "applies_to": applies_to,
        "base_amount": base_amount,
        "discount_amount": discount_amount,
        "charged_months": charged_months,
        "charged_days": charged_days,
        "charged_gb": charged_gb,
        "granted_days": granted_days,
        "granted_gb": granted_gb,
        "granted_regular_traffic_gb": granted_regular_traffic_gb,
        "granted_premium_traffic_gb": granted_premium_traffic_gb,
        "activated_at": datetime.now(UTC),
    }
    new_activation = PromoCodeActivation(**activation_data)
    session.add(new_activation)
    await session.flush()
    await session.refresh(new_activation)
    from bot.services.advertising.offers import record_offer_activation

    await record_offer_activation(session, new_activation)
    logger.info(
        "Promo code %s activated by user %s. Activation ID: %s",
        promo_code_id,
        user_id,
        new_activation.activation_id,
    )
    return new_activation


async def consume_promo_activation(
    session: AsyncSession,
    promo_code_id: int,
    user_id: int,
    payment_id: int | None = None,
    *,
    enforce_limit: bool = True,
    effect_summary: str | None = None,
    bonus_days: int | None = None,
    regular_traffic_gb: float | None = None,
    premium_traffic_gb: float | None = None,
    discount_percent: float | None = None,
    duration_multiplier: float | None = None,
    traffic_multiplier: float | None = None,
    applies_to: str | None = None,
    base_amount: float | None = None,
    discount_amount: float | None = None,
    charged_months: int | None = None,
    charged_days: int | None = None,
    charged_gb: float | None = None,
    granted_days: int | None = None,
    granted_gb: float | None = None,
    granted_regular_traffic_gb: float | None = None,
    granted_premium_traffic_gb: float | None = None,
    balance_amount_minor: int | None = None,
    balance_currency: str | None = None,
    allow_existing_user: bool = False,
    user_limit: PromoUserLimit | None = None,
) -> PromoCodeActivation | None:
    """Atomically increment usage and record the activation in one transaction.

    ``enforce_limit=False`` is used only for already-created invoices: those
    rows carry their own frozen checkout terms and are honored even if the
    code later expires, is disabled, or reaches the configured limit.
    """
    from .user_dal import lock_user_by_id

    if await lock_user_by_id(session, user_id) is None:
        logger.error("Cannot consume promo activation: User %s not found.", user_id)
        return None

    existing_activation = await get_user_activation_for_promo(
        session, promo_code_id, user_id, payment_id=payment_id
    )
    if existing_activation:
        existing_payment_id = int(getattr(existing_activation, "payment_id", 0) or 0)
        if payment_id is not None and existing_payment_id == int(payment_id):
            return existing_activation
        # A standalone grant must never be repeated, even for an inconsistent legacy row.
        if payment_id is None:
            return None
        if user_limit is None:
            promo = await get_promo_code_by_id(session, promo_code_id)
            maximum = getattr(promo, "max_uses_per_user", 1)
        else:
            maximum = user_limit.maximum
        if not allow_existing_user and not await can_repeat_activation(
            session, promo_code_id, user_id, maximum
        ):
            logger.info(
                "User %s has already activated promo code %s. Activation ID: %s",
                user_id,
                promo_code_id,
                existing_activation.activation_id,
            )
            return None

    update_conditions = [
        PromoCode.promo_code_id == promo_code_id,
        or_(PromoCode.user_id.is_(None), PromoCode.user_id == user_id),
    ]
    if enforce_limit:
        update_conditions.append(PromoCode.current_activations < PromoCode.max_activations)
    stmt = (
        update(PromoCode)
        .where(and_(*update_conditions))
        .values(current_activations=PromoCode.current_activations + 1)
        .returning(PromoCode.promo_code_id)
    )
    result = await session.execute(stmt)
    updated_id = result.scalar_one_or_none()
    if updated_id is None:
        logger.warning("Promo code ID %s cannot be consumed.", promo_code_id)
        return None

    activation_data = {
        "promo_code_id": promo_code_id,
        "user_id": user_id,
        "payment_id": payment_id,
        "effect_summary": effect_summary,
        "bonus_days": bonus_days,
        "regular_traffic_gb": regular_traffic_gb,
        "premium_traffic_gb": premium_traffic_gb,
        "discount_percent": discount_percent,
        "duration_multiplier": duration_multiplier,
        "traffic_multiplier": traffic_multiplier,
        "applies_to": applies_to,
        "base_amount": base_amount,
        "discount_amount": discount_amount,
        "charged_months": charged_months,
        "charged_days": charged_days,
        "charged_gb": charged_gb,
        "granted_days": granted_days,
        "granted_gb": granted_gb,
        "granted_regular_traffic_gb": granted_regular_traffic_gb,
        "granted_premium_traffic_gb": granted_premium_traffic_gb,
        "balance_amount_minor": balance_amount_minor,
        "balance_currency": balance_currency,
        "is_manual_override": bool(existing_activation and allow_existing_user),
        "is_repeat_use": bool(existing_activation and not allow_existing_user),
        "activated_at": datetime.now(UTC),
    }
    activation = PromoCodeActivation(**activation_data)
    session.add(activation)
    await session.flush()
    await session.refresh(activation)
    from bot.services.advertising.offers import record_offer_activation

    await record_offer_activation(session, activation)
    return activation


async def release_promo_activation(
    session: AsyncSession,
    promo_code_id: int,
    user_id: int,
    payment_id: int | None = None,
) -> bool:
    from db.advertising_models import AdOfferActivation

    from .user_dal import lock_user_by_id

    await lock_user_by_id(session, user_id)
    conditions = [
        PromoCodeActivation.promo_code_id == promo_code_id,
        PromoCodeActivation.user_id == user_id,
    ]
    if payment_id is not None:
        conditions.append(PromoCodeActivation.payment_id == payment_id)
    else:
        conditions.append(PromoCodeActivation.payment_id.is_(None))
    result = await session.execute(
        select(PromoCodeActivation)
        .where(and_(*conditions))
        .order_by(PromoCodeActivation.activation_id.desc())
        .limit(1)
        .with_for_update()
    )
    activation = result.scalar_one_or_none()
    if activation is None:
        return False
    await session.execute(
        delete(AdOfferActivation).where(AdOfferActivation.activation_id == activation.activation_id)
    )
    deleted = await session.execute(
        delete(PromoCodeActivation).where(
            PromoCodeActivation.activation_id == activation.activation_id
        )
    )
    if rowcount(deleted) != 1:
        return False
    await session.execute(
        update(PromoCode)
        .where(PromoCode.promo_code_id == promo_code_id)
        .values(
            current_activations=case(
                (PromoCode.current_activations > 0, PromoCode.current_activations - 1),
                else_=0,
            )
        )
    )
    await session.flush()
    return True


async def user_has_pending_payment_with_promo(
    session: AsyncSession,
    user_id: int,
    promo_code_id: int,
    *,
    exclude_payment_id: int | None = None,
) -> bool:
    conditions = [
        Payment.user_id == user_id,
        Payment.promo_code_id == promo_code_id,
        pending_promo_payment(),
    ]
    if exclude_payment_id is not None:
        conditions.append(Payment.payment_id != exclude_payment_id)
    result = await session.execute(select(Payment.payment_id).where(and_(*conditions)).limit(1))
    return result.scalar_one_or_none() is not None


async def count_pending_payments_with_promo(
    session: AsyncSession,
    promo_code_id: int,
    *,
    exclude_payment_id: int | None = None,
) -> int:
    """Count unpaid invoices that currently reserve a limited promo slot."""
    conditions = [
        Payment.promo_code_id == promo_code_id,
        pending_promo_payment(),
    ]
    if exclude_payment_id is not None:
        conditions.append(Payment.payment_id != exclude_payment_id)
    result = await session.execute(select(func.count(Payment.payment_id)).where(and_(*conditions)))
    return int(result.scalar_one() or 0)
