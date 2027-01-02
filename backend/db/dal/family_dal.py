"""Queries for people who share a customer's subscription."""

from collections.abc import Sequence
from datetime import UTC, datetime, timedelta

from sqlalchemy import String, and_, cast, exists, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import InstrumentedAttribute, aliased
from sqlalchemy.sql.elements import ColumnElement

from db.family_models import FamilyMember
from db.models import Subscription, User

INVITED = "invited"
ACTIVE = "active"
CLOSED = "closed"
OPEN = (INVITED, ACTIVE)
PROVIDER = "family"
END_TOLERANCE = timedelta(seconds=1)


async def by_token(session: AsyncSession, token: str, *, lock: bool = False) -> FamilyMember | None:
    statement = select(FamilyMember).where(FamilyMember.token == token)
    if lock:
        statement = statement.with_for_update().execution_options(populate_existing=True)
    return await session.scalar(statement)


async def open_for_owner(
    session: AsyncSession, owner_id: int, *, lock: bool = False
) -> Sequence[FamilyMember]:
    """Oldest first: the order in which people keep their access when space runs out."""
    statement = (
        select(FamilyMember)
        .where(FamilyMember.owner_id == owner_id, FamilyMember.status.in_(OPEN))
        .order_by(FamilyMember.id)
    )
    if lock:
        statement = statement.with_for_update().execution_options(populate_existing=True)
    return (await session.scalars(statement)).all()


async def active_for_member(session: AsyncSession, member_id: int) -> FamilyMember | None:
    return await session.scalar(
        select(FamilyMember).where(
            FamilyMember.member_id == member_id, FamilyMember.status == ACTIVE
        )
    )


def shares_access(user_id: InstrumentedAttribute[int]) -> ColumnElement[bool]:
    """The same for a query over another table, by its column with the customer."""
    return (
        exists()
        .where(FamilyMember.member_id == user_id, FamilyMember.status == ACTIVE)
        .correlate(user_id.class_)
    )


async def holds_access(session: AsyncSession, user_id: int) -> bool:
    """Whether somebody shares with this customer, also while the owner has not renewed."""
    return bool(
        await session.scalar(
            select(exists().where(FamilyMember.member_id == user_id, FamilyMember.status == ACTIVE))
        )
    )


async def premium_sharing_owners(session: AsyncSession) -> set[int]:
    """Owners whose premium traffic somebody else has ever spent."""
    return set(
        (
            await session.scalars(
                select(FamilyMember.owner_id)
                .where(FamilyMember.premium_since.is_not(None))
                .distinct()
            )
        ).all()
    )


async def premium_sharers(
    session: AsyncSession, owner_id: int, since: datetime
) -> Sequence[tuple[str, datetime, datetime | None]]:
    """Panel profiles that spent the owner's premium traffic after ``since``, with their days.

    People who left stay here until the period ends: inviting somebody else must not give
    the allowance back.
    """
    rows = await session.execute(
        select(User.panel_user_uuid, FamilyMember.premium_since, FamilyMember.premium_until)
        .join(FamilyMember, FamilyMember.member_id == User.user_id)
        .where(
            FamilyMember.owner_id == owner_id,
            FamilyMember.premium_since.is_not(None),
            or_(FamilyMember.premium_until.is_(None), FamilyMember.premium_until >= since),
            User.panel_user_uuid.is_not(None),
        )
        .order_by(FamilyMember.id)
    )
    return [(str(uuid), start, end) for uuid, start, end in rows]


async def set_given_devices(session: AsyncSession, owner_id: int, devices: int) -> None:
    """Keep the number on every row of the owner: a renewal may continue any of them."""
    await session.execute(
        update(Subscription)
        .where(
            Subscription.user_id == owner_id,
            Subscription.family_devices != devices,
            # A former owner may use somebody else's subscription now: that one is not divided.
            func.coalesce(Subscription.provider, "") != PROVIDER,
        )
        .values(family_devices=devices)
    )


async def owner_subscription(session: AsyncSession, member_id: int) -> Subscription | None:
    """The subscription whose premium traffic this person spends."""
    return await session.scalar(
        select(Subscription)
        .join(FamilyMember, FamilyMember.owner_id == Subscription.user_id)
        .where(
            FamilyMember.member_id == member_id,
            FamilyMember.status == ACTIVE,
            FamilyMember.share_premium.is_(True),
            Subscription.is_active.is_(True),
            Subscription.suspended_at.is_(None),
        )
        .order_by(Subscription.end_date.desc())
        .limit(1)
    )


async def owners_to_check(session: AsyncSession, now: datetime) -> Sequence[int]:
    """Owners whose people may not match the current subscription.

    The comparison covers everything a renewal, a tariff change or an administrator can
    move. Terms that cannot be compared in SQL are checked when the owner is reconciled,
    which the caller also does on a slower full pass.
    """
    owner = aliased(Subscription)
    member = aliased(Subscription)
    owner_active = and_(
        owner.user_id == FamilyMember.owner_id,
        owner.is_active.is_(True),
        owner.end_date > now,
        owner.suspended_at.is_(None),
        func.coalesce(owner.provider, "") != PROVIDER,
        exists().where(User.user_id == owner.user_id, User.is_banned.is_(False)).correlate(owner),
    )
    served = exists().where(
        # Banned and suspended people wait: see ``reconcile_owner``.
        User.user_id == FamilyMember.member_id,
        User.is_banned.is_(False),
        ~exists().where(
            Subscription.user_id == User.user_id, Subscription.suspended_at.is_not(None)
        ),
    )
    outdated = (
        await session.scalars(
            select(FamilyMember.owner_id)
            .where(
                or_(
                    and_(
                        FamilyMember.status == INVITED,
                        FamilyMember.invite_expires_at <= now,
                    ),
                    and_(
                        FamilyMember.status == ACTIVE,
                        or_(
                            and_(
                                FamilyMember.choose_until <= now,
                                FamilyMember.paused_at.is_(None),
                            ),
                            and_(
                                FamilyMember.paused_at.is_(None),
                                ~exists().where(owner_active),
                            ),
                            # Access that came back without the owner, e.g. after a suspension.
                            and_(
                                FamilyMember.paused_at.is_not(None),
                                ~exists().where(owner_active),
                                exists().where(
                                    member.user_id == FamilyMember.member_id,
                                    member.provider == PROVIDER,
                                    member.is_active.is_(True),
                                    member.end_date > now,
                                    member.suspended_at.is_(None),
                                ),
                            ),
                            # A plan of their own, also bought while the owner had none.
                            exists().where(
                                member.user_id == FamilyMember.member_id,
                                member.is_active.is_(True),
                                func.coalesce(member.provider, "").not_in((PROVIDER, "trial")),
                                func.coalesce(member.status_from_panel, "") != "TRIAL",
                            ),
                            and_(
                                served,
                                exists().where(
                                    owner_active,
                                    ~exists()
                                    .where(
                                        member.user_id == FamilyMember.member_id,
                                        member.provider == PROVIDER,
                                        member.is_active.is_(True),
                                        # A panel sync keeps milliseconds only.
                                        member.end_date.between(
                                            owner.end_date - END_TOLERANCE,
                                            owner.end_date + END_TOLERANCE,
                                        ),
                                        member.tariff_key == owner.tariff_key,
                                    )
                                    .correlate(FamilyMember, owner),
                                ),
                            ),
                        ),
                    ),
                )
            )
            .distinct()
            .order_by(FamilyMember.owner_id)
        )
    ).all()
    given = (
        select(func.coalesce(func.sum(FamilyMember.devices), 0))
        .where(FamilyMember.owner_id == Subscription.user_id, FamilyMember.status.in_(OPEN))
        .correlate(Subscription)
        .scalar_subquery()
    )
    miscounted = (
        await session.scalars(
            select(Subscription.user_id)
            .where(
                Subscription.family_devices != given,
                func.coalesce(Subscription.provider, "") != PROVIDER,
            )
            .where(or_(Subscription.family_devices > 0, Subscription.is_active.is_(True)))
            .distinct()
        )
    ).all()
    return sorted({*outdated, *miscounted})


async def all_owners(session: AsyncSession) -> Sequence[int]:
    return (
        await session.scalars(
            select(FamilyMember.owner_id)
            .where(FamilyMember.status.in_(OPEN))
            .distinct()
            .order_by(FamilyMember.owner_id)
        )
    ).all()


async def abandoned_members(session: AsyncSession, now: datetime) -> Sequence[int]:
    """Customers left with shared access after its membership is gone."""
    return (
        await session.scalars(
            select(Subscription.user_id).where(
                Subscription.provider == PROVIDER,
                Subscription.is_active.is_(True),
                Subscription.end_date > now,
                ~exists().where(
                    FamilyMember.member_id == Subscription.user_id,
                    FamilyMember.status == ACTIVE,
                ),
            )
        )
    ).all()


async def open_for_owners(
    session: AsyncSession, owner_ids: Sequence[int]
) -> Sequence[FamilyMember]:
    if not owner_ids:
        return []
    return (
        await session.scalars(
            select(FamilyMember)
            .where(FamilyMember.owner_id.in_(owner_ids), FamilyMember.status.in_(OPEN))
            .order_by(FamilyMember.id)
        )
    ).all()


async def search_owners(
    session: AsyncSession, *, query: str, page: int, page_size: int
) -> tuple[list[int], int]:
    """Owners with open access, latest first; the text matches either side."""
    owner, person = aliased(User), aliased(User)
    latest = func.max(FamilyMember.id)
    statement = (
        select(FamilyMember.owner_id)
        .join(owner, owner.user_id == FamilyMember.owner_id)
        .outerjoin(person, person.user_id == FamilyMember.member_id)
        .where(FamilyMember.status.in_(OPEN))
        .group_by(FamilyMember.owner_id)
    )
    if query.strip():
        pattern = f"%{query.strip().lstrip('@')}%"
        statement = statement.where(
            or_(
                FamilyMember.name.ilike(pattern),
                *(
                    column.ilike(pattern)
                    for side in (owner, person)
                    for column in (side.username, side.first_name, side.last_name, side.email)
                ),
                *(
                    cast(column, String) == query.strip()
                    for side in (owner, person)
                    for column in (side.user_id, side.telegram_id)
                ),
            )
        )
    total = int(await session.scalar(select(func.count()).select_from(statement.subquery())) or 0)
    rows = await session.scalars(
        statement.order_by(latest.desc()).offset(page * page_size).limit(page_size)
    )
    return [int(item) for item in rows], total


async def totals(session: AsyncSession) -> dict[str, int]:
    """How sharing is used, for the administrator."""
    row = (
        await session.execute(
            select(
                func.count(func.distinct(FamilyMember.owner_id)).filter(
                    FamilyMember.status == ACTIVE
                ),
                func.count(FamilyMember.id).filter(FamilyMember.status == ACTIVE),
                func.count(FamilyMember.id).filter(FamilyMember.status == INVITED),
                func.count(FamilyMember.id).filter(FamilyMember.close_reason == "own_subscription"),
            )
        )
    ).one()
    return {
        "owners": int(row[0] or 0),
        "active": int(row[1] or 0),
        "invited": int(row[2] or 0),
        "own_subscription": int(row[3] or 0),
    }


async def merge_people(session: AsyncSession, source_id: int, target_id: int) -> None:
    """Move both sides of sharing to the surviving account, keeping one access per person."""
    survivor = aliased(FamilyMember)
    await session.execute(
        update(FamilyMember)
        .where(
            FamilyMember.status == ACTIVE,
            or_(
                and_(FamilyMember.owner_id == source_id, FamilyMember.member_id == target_id),
                and_(FamilyMember.owner_id == target_id, FamilyMember.member_id == source_id),
                and_(
                    FamilyMember.member_id == source_id,
                    exists().where(survivor.member_id == target_id, survivor.status == ACTIVE),
                ),
            ),
        )
        .values(status=CLOSED, close_reason="account_merged", closed_at=datetime.now(UTC))
    )
    for column in (FamilyMember.owner_id, FamilyMember.member_id):
        await session.execute(
            update(FamilyMember).where(column == source_id).values({column.key: target_id})
        )
