"""Queries for people who share a customer's subscription."""

from collections.abc import Collection, Sequence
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


async def given_devices(session: AsyncSession, owner_id: int) -> int:
    """Devices of this customer that are promised to others, accepted or not."""
    statement = select(func.coalesce(func.sum(FamilyMember.devices), 0)).where(
        FamilyMember.owner_id == owner_id, FamilyMember.status.in_(OPEN)
    )
    return int(await session.scalar(statement) or 0)


async def last_limits(session: AsyncSession, member_ids: Collection[int]) -> dict[int, int]:
    """Device limits of these people on the access they have now or had last."""
    rows = await session.execute(
        select(Subscription.user_id, Subscription.hwid_device_limit)
        .where(Subscription.user_id.in_(member_ids), Subscription.provider == PROVIDER)
        # The last row of a person is the one that stays.
        .order_by(Subscription.is_active, Subscription.end_date, Subscription.subscription_id)
    )
    return {int(user_id): int(limit or 0) for user_id, limit in rows}


async def anybody_shares(session: AsyncSession) -> bool:
    """Whether the shop has an open invitation or access, also with sharing switched off."""
    return bool(await session.scalar(select(exists().where(FamilyMember.status.in_(OPEN)))))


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


async def premium_sharing_people(session: AsyncSession) -> set[int]:
    """Everybody who has ever given premium traffic away or spent somebody else's."""
    rows = await session.execute(
        select(FamilyMember.owner_id, FamilyMember.member_id).where(
            FamilyMember.premium_since.is_not(None)
        )
    )
    return {int(user_id) for row in rows for user_id in row if user_id is not None}


async def premium_members(
    session: AsyncSession, owner_id: int
) -> Sequence[tuple[FamilyMember, str | None]]:
    """People who spent the owner's premium traffic, with their panel profiles of today.

    Those who left stay here: inviting somebody else must not give the allowance back.
    """
    rows = await session.execute(
        select(FamilyMember, User.panel_user_uuid)
        .outerjoin(User, FamilyMember.member_id == User.user_id)
        .where(FamilyMember.owner_id == owner_id, FamilyMember.premium_since.is_not(None))
        .order_by(FamilyMember.id)
        .execution_options(populate_existing=True)
    )
    return [(member, str(uuid) if uuid else None) for member, uuid in rows]


async def premium_days(
    session: AsyncSession, owner_ids: Collection[int]
) -> Sequence[tuple[int, datetime]]:
    """Owners and the days since which each of their people spends premium traffic."""
    rows = await session.execute(
        select(FamilyMember.owner_id, FamilyMember.premium_since).where(
            FamilyMember.owner_id.in_(owner_ids),
            FamilyMember.status == ACTIVE,
            FamilyMember.premium_since.is_not(None),
            FamilyMember.premium_until.is_(None),
        )
    )
    return [(int(owner_id), since) for owner_id, since in rows]


async def premium_ends(
    session: AsyncSession, member_ids: Collection[int]
) -> Sequence[tuple[int, datetime]]:
    """People and the last day on which they spent somebody else's premium traffic."""
    rows = await session.execute(
        select(FamilyMember.member_id, func.max(FamilyMember.premium_until))
        .where(
            FamilyMember.member_id.in_(member_ids),
            FamilyMember.status == CLOSED,
            FamilyMember.premium_until.is_not(None),
        )
        .group_by(FamilyMember.member_id)
    )
    return [(int(member_id), until) for member_id, until in rows]


async def last_premium_access(
    session: AsyncSession, member_id: int, panel_user_uuid: str, since: datetime
) -> FamilyMember | None:
    """The last access with premium traffic that ended for this profile after ``since``.

    One that is still open comes first: a purchase closes it a little later.
    """
    return await session.scalar(
        select(FamilyMember)
        .where(
            FamilyMember.member_id == member_id,
            FamilyMember.owner_id != member_id,
            FamilyMember.premium_since.is_not(None),
            or_(
                FamilyMember.status == ACTIVE,
                and_(
                    FamilyMember.status == CLOSED,
                    FamilyMember.premium_profile == panel_user_uuid,
                    FamilyMember.premium_until >= since,
                ),
            ),
        )
        .order_by((FamilyMember.status == ACTIVE).desc(), FamilyMember.premium_until.desc())
        .limit(1)
        .execution_options(populate_existing=True)
    )


async def ended_access(session: AsyncSession, panel_sub_uuid: str) -> Subscription | None:
    """The row that shared access left on a profile; the next grant to the person reuses it."""
    return await session.scalar(
        select(Subscription).where(
            Subscription.panel_subscription_uuid == panel_sub_uuid,
            Subscription.provider == PROVIDER,
        )
    )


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


async def shares_traffic(session: AsyncSession, owner_id: int) -> bool:
    """Whether somebody else spends this customer's regular traffic or did in this period."""
    return bool(
        await session.scalar(
            select(
                exists().where(
                    FamilyMember.owner_id == owner_id,
                    or_(FamilyMember.status == ACTIVE, FamilyMember.traffic_used_bytes > 0),
                )
            )
        )
    )


async def traffic_sharing_owners(session: AsyncSession) -> frozenset[int]:
    """The same for the whole shop."""
    return frozenset(
        (
            await session.scalars(
                select(FamilyMember.owner_id)
                .where(or_(FamilyMember.status == ACTIVE, FamilyMember.traffic_used_bytes > 0))
                .distinct()
            )
        ).all()
    )


async def spent_traffic(session: AsyncSession, owner_id: int) -> int:
    """Regular traffic of everybody in this period. Those who left keep what they spent."""
    return int(
        await session.scalar(
            select(func.coalesce(func.sum(FamilyMember.traffic_used_bytes), 0)).where(
                FamilyMember.owner_id == owner_id
            )
        )
        or 0
    )


async def restart_traffic(session: AsyncSession, owner_id: int) -> None:
    """The owner's period has ended, and so has the count of the people.

    The counters of their profiles are read anew: whatever was used since the last look, even
    days ago, belongs to the old period.
    """
    await session.execute(
        update(FamilyMember)
        .where(FamilyMember.owner_id == owner_id)
        .values(traffic_used_bytes=0, traffic_mark_bytes=None)
    )


async def owner_subscription(
    session: AsyncSession, member_id: int, *, premium: bool = False
) -> Subscription | None:
    """The subscription whose traffic this person spends, ``premium`` only when it is shared."""
    return await session.scalar(
        select(Subscription)
        .join(FamilyMember, FamilyMember.owner_id == Subscription.user_id)
        .where(
            FamilyMember.member_id == member_id,
            FamilyMember.status == ACTIVE,
            *([FamilyMember.share_premium.is_(True)] if premium else []),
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
                    # Somebody without a limit next to an owner who has one: not counted yet.
                    and_(
                        FamilyMember.status.in_(OPEN),
                        FamilyMember.devices == 0,
                        or_(FamilyMember.status == INVITED, served),
                        exists().where(owner_active, owner.hwid_device_limit > 0),
                    ),
                )
            )
            .distinct()
            .order_by(FamilyMember.owner_id)
        )
    ).all()
    # Counted once for the few who share, not for every subscription of the shop.
    given = (
        select(FamilyMember.owner_id, func.sum(FamilyMember.devices).label("devices"))
        .where(FamilyMember.status.in_(OPEN))
        .group_by(FamilyMember.owner_id)
        .subquery()
    )
    miscounted = (
        await session.scalars(
            select(Subscription.user_id)
            .outerjoin(given, given.c.owner_id == Subscription.user_id)
            .where(
                or_(
                    Subscription.family_devices > 0,
                    and_(given.c.owner_id.is_not(None), Subscription.is_active.is_(True)),
                ),
                Subscription.family_devices != func.coalesce(given.c.devices, 0),
                func.coalesce(Subscription.provider, "") != PROVIDER,
            )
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
        # A typed "%" or "_" is text, not a wildcard.
        value = query.strip().lstrip("@")
        value = value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        pattern = f"%{value}%"
        statement = statement.where(
            or_(
                FamilyMember.name.ilike(pattern, escape="\\"),
                *(
                    column.ilike(pattern, escape="\\")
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
    now = datetime.now(UTC)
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
        .values(
            status=CLOSED,
            close_reason="account_merged",
            closed_at=now,
            premium_until=func.coalesce(FamilyMember.premium_until, now),
        )
    )
    for column in (FamilyMember.owner_id, FamilyMember.member_id):
        await session.execute(
            update(FamilyMember).where(column == source_id).values({column.key: target_id})
        )
