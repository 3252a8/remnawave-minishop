"""Let a customer give part of their devices to people with accounts of their own.

Each person gets a separate panel profile on the owner's tariff. Their devices are taken
from the owner's limit and their access ends together with the owner's subscription, so
sharing never adds devices or days. ``reconcile_owner`` is the single place that turns the
memberships into panel state; everything else only records a decision and calls it.
"""

from __future__ import annotations

import json
import logging
import secrets
from collections.abc import Coroutine, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING, Any, Literal, NoReturn

from sqlalchemy.ext.asyncio import AsyncSession

from bot.infra.event_payloads import (
    FamilyAccessEndedPayload,
    FamilyChoiceRequiredPayload,
    FamilyMemberJoinedPayload,
)
from bot.services.subscription_order_terms import gift_tariff
from bot.services.subscription_service_impl.entitlement_helpers import (
    subscription_is_shared,
    subscription_is_trial,
    yields_to_purchase,
)
from bot.services.subscription_service_impl.hwid_limits import resolve_hwid_base_limit
from bot.utils.traffic_reset import aware_utc
from config.settings import Settings
from config.tariffs_config import Tariff
from db.advisory_locks import acquire_subscription_background_sync_lock
from db.dal import family_dal, subscription_dal, user_dal
from db.family_models import FamilyMember
from db.models import Subscription
from db.transaction_events import defer_event_until_commit

if TYPE_CHECKING:
    from bot.services.subscription_service_impl.core import SubscriptionService

logger = logging.getLogger(__name__)

NAME_MAX_LENGTH = 40
# A recurring charge may confirm minutes after the end; the core waits as long before its own
# grace period. Until then nobody is told that the access has ended.
RENEWAL_WAIT = timedelta(minutes=15)
# What the person gets. Prices and wording of a tariff change more often and mean nothing here.
_TERM_FIELDS = (
    "key",
    "names",
    "premium_names",
    "billing_model",
    "monthly_gb",
    "traffic_limit_strategy",
    "premium_squad_uuids",
    "premium_monthly_gb",
    "premium_unlimited",
    "premium_traffic_limit_strategy",
    "hwid_device_limit",
    "squad_uuids",
    "external_squad_uuid",
)
# Without a device limit there is nothing to divide, but one link must not serve a crowd.
UNLIMITED_TARIFF_DEVICES = 10

CloseReason = Literal[
    "closed_by_owner",
    "closed_by_admin",
    "canceled",
    "expired",
    "left",
    "own_subscription",
    "no_room",
    "account_merged",
]


class FamilyAccessError(ValueError):
    """Stable error code for the API and the bot."""

    def __init__(self, code: str, status: int = 409) -> None:
        super().__init__(code)
        self.code = code
        self.status = status


@dataclass(frozen=True)
class FamilyPlan:
    """What the owner's current subscription allows. ``capacity`` 0 means no limit.

    A subscription without a tariff is one whose tariff the catalog does not know now.
    """

    subscription: Subscription | None
    tariff: Tariff | None
    seats: int = 0
    capacity: int = 0

    def fits(self, members: Sequence[FamilyMember]) -> bool:
        if len(members) > self.seats:
            return False
        # The owner keeps at least one device: zero would lift the limit in the panel.
        return not self.capacity or sum(m.devices for m in members) < self.capacity

    def devices_left(self, members: Sequence[FamilyMember], occupied: int) -> int:
        """Devices the owner can still give without touching the ones in use."""
        if not self.capacity:
            return UNLIMITED_TARIFF_DEVICES
        given = sum(m.devices for m in members)
        return max(0, self.capacity - given - max(1, occupied))


def family_access_available(settings: Settings, *, is_admin: bool) -> bool:
    return bool(settings.FAMILY_ACCESS_ENABLED) and (
        is_admin or not settings.FAMILY_ACCESS_ADMIN_ONLY
    )


def clean_name(value: str) -> str:
    name = " ".join(str(value or "").split())
    if not name or len(name) > NAME_MAX_LENGTH:
        raise FamilyAccessError("family_name_invalid", 400)
    return name


def member_tariff(settings: Settings, plan: FamilyPlan, member: FamilyMember) -> Tariff:
    """The owner's tariff with the given devices and without anything to buy separately."""
    assert plan.subscription is not None and plan.tariff is not None
    tariff = plan.tariff
    update: dict[str, object] = {
        # A renamed tariff stays under the owner's key: both rows are compared by it.
        "key": plan.subscription.tariff_key,
        "legacy_keys": [],
        "hwid_device_limit": member.devices,
        "hwid_device_packages": None,
        "family_members": 0,
        "topup_packages": None,
        "premium_topup_packages": None,
        "traffic_limit_strategy": tariff.traffic_limit_strategy or settings.USER_TRAFFIC_STRATEGY,
    }
    if not member.share_premium:
        update.update(
            premium_squad_uuids=[],
            premium_monthly_gb=None,
            premium_unlimited=False,
            premium_flexible_traffic_limit=None,
        )
    return Tariff.model_validate({**tariff.model_dump(mode="json"), **update})


async def owner_plan(
    session: AsyncSession, service: SubscriptionService, owner_id: int, *, lock: bool = False
) -> FamilyPlan:
    owner = await user_dal.get_user_by_id(session, owner_id)
    if owner is None or owner.is_banned:
        return FamilyPlan(None, None)
    read = (
        subscription_dal.get_active_subscription_by_user_id_for_update
        if lock
        else subscription_dal.get_active_subscription_by_user_id
    )
    sub = await read(session, owner_id)
    catalog = service.settings.tariffs_config
    if (
        sub is None
        or not sub.tariff_key
        or subscription_is_trial(sub)
        or subscription_is_shared(sub)
    ):
        return FamilyPlan(None, None)
    configured = catalog.get(sub.tariff_key) if catalog else None
    tariff = gift_tariff(sub) or configured
    if configured is None or tariff is None:
        return FamilyPlan(sub, None)
    base = resolve_hwid_base_limit(
        sub.hwid_device_limit,
        service._base_hwid_limit_for_subscription(sub, tariff),
        is_override=bool(sub.hwid_device_limit_is_override),
    )
    extra = await service._active_hwid_extra_devices_for_sub(session, sub)
    return FamilyPlan(
        subscription=sub,
        tariff=tariff,
        seats=configured.family_members,
        capacity=int(service._effective_hwid_limit(base, extra) or 0),
    )


async def lock_people(session: AsyncSession, *user_ids: int) -> None:
    """One order for every path, so two requests cannot wait for each other."""
    await acquire_subscription_background_sync_lock(session)
    for user_id in sorted(set(user_ids)):
        await user_dal.lock_user_by_id(session, user_id)


async def _share_devices(
    session: AsyncSession,
    service: SubscriptionService,
    owner_id: int,
    plan: FamilyPlan,
    members: Sequence[FamilyMember],
    *,
    push: bool = False,
) -> None:
    """Take the given devices from the owner's own limit.

    ``push`` repeats the limit in the panel: a renewal after the end sets the full one.
    """
    if plan.subscription is not None and plan.tariff is not None and plan.fits(members):
        for member in members:
            member.choose_until = None
    given = sum(member.devices for member in members)
    sub = plan.subscription
    changed = sub is not None and (push or sub.family_devices != given)
    # An ended subscription keeps the number too, or its renewal would take devices for nobody.
    await family_dal.set_given_devices(session, owner_id, given)
    if sub is None or not changed:
        return
    sub.family_devices = given
    await session.flush()
    if plan.capacity and await service.sync_hwid_device_limit_to_panel(session, sub.user_id) is (
        None
    ):
        raise FamilyAccessError("family_panel_unavailable", 502)


def _track_premium(member: FamilyMember, now: datetime) -> None:
    """Remember the days on which this person could spend the owner's premium traffic."""
    if member.status == family_dal.ACTIVE and member.share_premium:
        member.premium_since = member.premium_since or now
        member.premium_until = None
    elif member.premium_since is not None and member.premium_until is None:
        member.premium_until = now


async def invite(
    session: AsyncSession,
    service: SubscriptionService,
    owner_id: int,
    *,
    name: str,
    devices: int,
    share_premium: bool,
    occupied: int,
    device_token: str | None = None,
) -> FamilyMember:
    """Reserve devices for one person and create a single-use link."""
    await lock_people(session, owner_id)
    plan = await owner_plan(session, service, owner_id, lock=True)
    if plan.subscription is None or plan.tariff is None or not plan.seats:
        raise FamilyAccessError("family_not_in_plan")
    members = await family_dal.open_for_owner(session, owner_id, lock=True)
    if len(members) >= plan.seats:
        raise FamilyAccessError("family_full")
    if not 1 <= devices <= plan.devices_left(members, occupied):
        raise FamilyAccessError("family_devices_unavailable")
    now = datetime.now(UTC)
    member = FamilyMember(
        owner_id=owner_id,
        name=clean_name(name),
        devices=devices,
        share_premium=bool(share_premium and plan.tariff.premium_squad_uuids),
        status=family_dal.INVITED,
        token=secrets.token_urlsafe(32),
        invite_expires_at=now + timedelta(days=service.settings.FAMILY_ACCESS_INVITE_DAYS),
        device_token=device_token,
        created_at=now,
    )
    session.add(member)
    await session.flush()
    await _share_devices(session, service, owner_id, plan, [*members, member])
    return member


async def invitation(session: AsyncSession, token: str, user_id: int) -> FamilyMember:
    """A link that this person can still use."""
    member = await family_dal.by_token(session, token)
    if member is None or member.status != family_dal.INVITED:
        await _refuse_used_link(session, user_id)
    assert member is not None
    expires_at = aware_utc(member.invite_expires_at)
    if expires_at is None or expires_at <= datetime.now(UTC):
        raise FamilyAccessError("family_link_expired", 410)
    if member.owner_id == user_id:
        raise FamilyAccessError("family_own_link")
    return member


async def _refuse_used_link(session: AsyncSession, user_id: int) -> NoReturn:
    """The same message opened again by the person who accepted it is not a mistake."""
    if await family_dal.active_for_member(session, user_id) is not None:
        raise FamilyAccessError("family_already_open")
    raise FamilyAccessError("family_link_used", 404)


async def acceptance_conflict(session: AsyncSession, user_id: int) -> tuple[str, datetime | None]:
    """Why this person cannot use a valid link now, with the end of their own plan."""
    if await family_dal.active_for_member(session, user_id) is not None:
        return "family_already_member", None
    current = await subscription_dal.get_active_subscription_by_user_id(session, user_id)
    if current is not None and not yields_to_purchase(current):
        return "family_own_subscription", aware_utc(current.end_date)
    return "", None


async def accept(
    session: AsyncSession, service: SubscriptionService, *, token: str, user_id: int
) -> FamilyMember:
    member = await invitation(session, token, user_id)
    await lock_people(session, int(member.owner_id), user_id)
    locked = await family_dal.by_token(session, token, lock=True)
    if locked is None or locked.status != family_dal.INVITED:
        await _refuse_used_link(session, user_id)
    assert locked is not None
    person = await user_dal.get_user_by_id(session, user_id, with_suspension=True)
    if person is None or person.is_banned or person.suspended_subscription_id:
        raise FamilyAccessError("access_denied", 403)
    conflict, _ = await acceptance_conflict(session, user_id)
    if conflict:
        raise FamilyAccessError(conflict)
    plan = await owner_plan(session, service, int(locked.owner_id), lock=True)
    if (
        plan.subscription is None
        or plan.tariff is None
        # Sold by the gigabyte: there is no term that somebody else could use.
        or plan.tariff.billing_model != "period"
    ):
        raise FamilyAccessError("family_owner_inactive")
    locked.member_id = user_id
    locked.status = family_dal.ACTIVE
    locked.joined_at = datetime.now(UTC)
    locked.token = None
    locked.invite_expires_at = None
    _track_premium(locked, locked.joined_at)
    await session.flush()
    await _grant(session, service, plan, locked)
    defer_event_until_commit(
        session,
        FamilyMemberJoinedPayload(
            membership_id=locked.id, owner_id=int(locked.owner_id), member_id=user_id
        ),
    )
    return locked


async def change(
    session: AsyncSession,
    service: SubscriptionService,
    owner_id: int,
    membership_id: int,
    *,
    name: str,
    devices: int,
    share_premium: bool,
    occupied: int,
    member_occupied: int,
) -> FamilyMember:
    """Rename a person or change what they get, without disconnecting used devices."""
    member = await _owned(session, owner_id, membership_id)
    await lock_people(session, owner_id, *([int(member.member_id)] if member.member_id else []))
    member = await _owned(session, owner_id, membership_id)
    plan = await owner_plan(session, service, owner_id, lock=True)
    members = await family_dal.open_for_owner(session, owner_id, lock=True)
    others = [item for item in members if item.id != member.id]
    if plan.subscription is None or plan.tariff is None:
        raise FamilyAccessError("family_not_in_plan")
    if devices != member.devices:
        smaller = devices < member.devices
        allowed = plan.devices_left(others, occupied)
        if devices < max(1, member_occupied) or (not smaller and devices > allowed):
            raise FamilyAccessError("family_devices_unavailable")
    member.name = clean_name(name)
    member.devices = devices
    member.share_premium = bool(share_premium and plan.tariff.premium_squad_uuids)
    _track_premium(member, datetime.now(UTC))
    await session.flush()
    await _share_devices(session, service, owner_id, plan, members)
    if (
        member.status == family_dal.ACTIVE
        and member.paused_at is None
        # By the gigabyte there is no term to give; the name is changed all the same.
        and plan.tariff.billing_model == "period"
    ):
        await _grant(session, service, plan, member)
    return member


async def close(
    session: AsyncSession,
    service: SubscriptionService,
    owner_id: int,
    membership_id: int,
    *,
    seen_as: str | None = None,
    by_admin: bool = False,
) -> None:
    """The owner takes the devices back."""
    member = await _owned(session, owner_id, membership_id)
    await lock_people(session, owner_id, *([int(member.member_id)] if member.member_id else []))
    member = await _owned(session, owner_id, membership_id)
    if seen_as == family_dal.INVITED and member.status == family_dal.ACTIVE:
        # Accepted after the owner opened the invitation: that is not what they cancel.
        raise FamilyAccessError("family_already_accepted")
    reason: CloseReason = (
        "canceled"
        if member.status == family_dal.INVITED
        else "closed_by_admin"
        if by_admin
        else "closed_by_owner"
    )
    await close_membership(session, service, member, reason)
    plan = await owner_plan(session, service, owner_id, lock=True)
    members = await family_dal.open_for_owner(session, owner_id, lock=True)
    await _share_devices(session, service, owner_id, plan, members)


async def leave(session: AsyncSession, service: SubscriptionService, user_id: int) -> None:
    """The person gives the access up."""
    member = await family_dal.active_for_member(session, user_id)
    if member is None:
        raise FamilyAccessError("family_not_member", 404)
    owner_id = int(member.owner_id)
    await lock_people(session, owner_id, user_id)
    member = await family_dal.active_for_member(session, user_id)
    if member is None or member.owner_id != owner_id:
        raise FamilyAccessError("family_not_member", 404)
    await close_membership(session, service, member, "left")
    plan = await owner_plan(session, service, owner_id, lock=True)
    members = await family_dal.open_for_owner(session, owner_id, lock=True)
    await _share_devices(session, service, owner_id, plan, members)


async def keep_only(
    session: AsyncSession, service: SubscriptionService, owner_id: int, keep: Sequence[int]
) -> None:
    """Settle who stays after the owner moved to a smaller tariff."""
    members = await family_dal.open_for_owner(session, owner_id)
    await lock_people(session, owner_id, *(int(m.member_id) for m in members if m.member_id))
    members = await family_dal.open_for_owner(session, owner_id, lock=True)
    plan = await owner_plan(session, service, owner_id, lock=True)
    staying = [member for member in members if member.id in set(keep)]
    if len(staying) != len(set(keep)):
        raise FamilyAccessError("family_member_not_found", 404)
    if plan.subscription is None or not plan.fits(staying):
        raise FamilyAccessError("family_full")
    for member in members:
        if member not in staying:
            await close_membership(session, service, member, "no_room")
        else:
            member.choose_until = None
    await session.flush()
    await _share_devices(session, service, owner_id, plan, staying)


async def _owned(session: AsyncSession, owner_id: int, membership_id: int) -> FamilyMember:
    member = await session.get(FamilyMember, membership_id, populate_existing=True)
    if member is None or member.owner_id != owner_id or member.status not in family_dal.OPEN:
        raise FamilyAccessError("family_member_not_found", 404)
    return member


async def _grant(
    session: AsyncSession,
    service: SubscriptionService,
    plan: FamilyPlan,
    member: FamilyMember,
    *,
    terms: Tariff | None = None,
) -> None:
    """Give the owner's term with their tariff, or with ``terms`` the person already has."""
    assert plan.subscription is not None
    end_at = aware_utc(plan.subscription.end_date)
    assert end_at is not None and member.member_id is not None
    granted = await service.apply_family_access(
        session,
        int(member.member_id),
        tariff=terms or member_tariff(service.settings, plan, member),
        end_at=end_at,
    )
    if granted is None:
        raise FamilyAccessError("family_panel_unavailable", 502)
    member.paused_at = None


async def _stop(
    session: AsyncSession,
    service: SubscriptionService,
    member: FamilyMember,
    reason: str,
) -> None:
    if member.member_id is None:
        return
    if not await service.end_family_access(session, int(member.member_id)):
        raise FamilyAccessError("family_panel_unavailable", 502)
    defer_event_until_commit(
        session,
        FamilyAccessEndedPayload(
            membership_id=member.id,
            owner_id=int(member.owner_id),
            member_id=int(member.member_id),
            reason=reason,
        ),
    )


async def close_membership(
    session: AsyncSession,
    service: SubscriptionService,
    member: FamilyMember,
    reason: CloseReason,
) -> None:
    if member.status == family_dal.ACTIVE:
        # While the owner has not renewed there is nothing to stop, but both still hear of it.
        await _stop(session, service, member, reason)
    member.status = family_dal.CLOSED
    member.close_reason = reason
    member.closed_at = datetime.now(UTC)
    _track_premium(member, member.closed_at)
    member.token = None
    member.choose_until = None
    await session.flush()


def _matches(current: Subscription | None, plan: FamilyPlan, terms: Tariff) -> bool:
    """Whether the person already has exactly the owner's current terms."""
    return (
        current is not None
        and subscription_is_shared(current)
        and _same_end(current, plan)
        and _same_terms(current.gift_terms_snapshot, terms)
    )


def _same_end(current: Subscription | None, plan: FamilyPlan) -> bool:
    if current is None or plan.subscription is None:
        return False
    ends, owner_ends = aware_utc(current.end_date), aware_utc(plan.subscription.end_date)
    return (
        ends is not None
        and owner_ends is not None
        and abs(ends - owner_ends) <= family_dal.END_TOLERANCE
    )


def _same_terms(snapshot: object, terms: Tariff) -> bool:
    if not isinstance(snapshot, str) or not snapshot:
        return False
    stored = json.loads(snapshot).get("tariff") or {}
    wanted = terms.model_dump(mode="json")
    return all(stored.get(field) == wanted[field] for field in _TERM_FIELDS)


async def reconcile_owner(
    session: AsyncSession, service: SubscriptionService, owner_id: int
) -> None:
    """Bring every person of one owner to the state their membership describes."""
    members = await family_dal.open_for_owner(session, owner_id)
    await lock_people(session, owner_id, *(int(m.member_id) for m in members if m.member_id))
    members = list(await family_dal.open_for_owner(session, owner_id, lock=True))
    now = datetime.now(UTC)
    for member in list(members):
        expires_at = aware_utc(member.invite_expires_at)
        if member.status == family_dal.INVITED and expires_at is not None and expires_at <= now:
            await close_membership(session, service, member, "expired")
            members.remove(member)
    for member in list(members):
        if member.member_id is None:
            continue
        current = await subscription_dal.get_active_subscription_by_user_id_for_update(
            session, int(member.member_id)
        )
        if current is not None and not yields_to_purchase(current):
            # Paying for a plan replaces shared access. The panel already has the new terms, so
            # closing leaves them alone and only tells the owner.
            await close_membership(session, service, member, "own_subscription")
            members.remove(member)
    plan = await owner_plan(session, service, owner_id, lock=True)
    active = [m for m in members if m.status == family_dal.ACTIVE and m.member_id is not None]
    if plan.subscription is not None and plan.tariff is None:
        # A mistake in the catalog: the owner keeps working, and so do the people, on the terms
        # they have and up to the owner's end.
        for member in active:
            current = await subscription_dal.get_active_subscription_by_user_id_for_update(
                session, int(member.member_id)
            )
            terms = gift_tariff(current) if subscription_is_shared(current) else None
            if terms is not None and not _same_end(current, plan):
                await _separately(
                    session,
                    plan,
                    members,
                    _grant(session, service, plan, member, terms=terms),
                    member,
                )
        return
    if plan.subscription is None or plan.tariff is None:
        await _share_devices(session, service, owner_id, plan, members)
        may_renew = await _renewal_may_come(session, owner_id, now)
        for member in active:
            current = await subscription_dal.get_active_subscription_by_user_id(
                session, int(member.member_id)
            )
            if current is None and may_renew:
                # Ended together with the owner's own, and a late charge brings both back.
                continue
            if member.paused_at is None or subscription_is_shared(current):
                await _separately(
                    session, plan, members, _pause(session, service, member, now), member
                )
        return
    await _settle_room(session, service, plan, members, now)
    divides = plan.tariff.billing_model == "period"
    resumed = divides and any(member.paused_at is not None for member in active)
    await _share_devices(session, service, owner_id, plan, members, push=resumed)
    if not divides:
        # Sold by the gigabyte: no term to follow. People keep theirs until the owner chooses.
        return
    for member in active:
        if member not in members:
            continue
        person = await user_dal.get_user_by_id(session, int(member.member_id), with_suspension=True)
        if person is None or person.is_banned or person.suspended_subscription_id:
            # Switched off by the administrator; the terms follow once that is lifted.
            continue
        current = await subscription_dal.get_active_subscription_by_user_id_for_update(
            session, int(member.member_id)
        )
        if not _matches(current, plan, member_tariff(service.settings, plan, member)):
            await _separately(
                session, plan, members, _grant(session, service, plan, member), member
            )
    await session.flush()


async def _renewal_may_come(session: AsyncSession, owner_id: int, now: datetime) -> bool:
    latest = await subscription_dal.get_latest_subscription_by_user_id(session, owner_id)
    ended_at = aware_utc(latest.end_date) if latest is not None else None
    return (
        latest is not None
        and latest.suspended_at is None
        and ended_at is not None
        and now - RENEWAL_WAIT < ended_at <= now
    )


async def _pause(
    session: AsyncSession, service: SubscriptionService, member: FamilyMember, now: datetime
) -> None:
    await _stop(session, service, member, "owner_inactive")
    member.paused_at = now
    await session.flush()


async def _separately(
    session: AsyncSession,
    plan: FamilyPlan,
    members: Sequence[FamilyMember],
    action: Coroutine[Any, Any, None],
    member: FamilyMember,
) -> None:
    """Undo only this person's change when the panel refuses it; the worker repeats it."""
    membership_id = member.id
    try:
        async with session.begin_nested():
            await action
    except FamilyAccessError as exc:
        logger.warning("Shared access %s is not updated yet: %s", membership_id, exc.code)
        # The rollback expired what was loaded before it.
        for row in (plan.subscription, *members):
            if row is not None:
                await session.refresh(row)


async def _settle_room(
    session: AsyncSession,
    service: SubscriptionService,
    plan: FamilyPlan,
    members: list[FamilyMember],
    now: datetime,
) -> None:
    """Give the owner time to choose, then keep the people invited first."""
    if plan.fits(members):
        return
    deadlines = [value for m in members if (value := aware_utc(m.choose_until)) is not None]
    if not deadlines:
        until = now + timedelta(days=service.settings.FAMILY_ACCESS_CHOICE_DAYS)
        for member in members:
            member.choose_until = until
        defer_event_until_commit(
            session,
            FamilyChoiceRequiredPayload(owner_id=int(members[0].owner_id), choose_until=until),
        )
        return
    if min(deadlines) > now:
        return
    staying: list[FamilyMember] = []
    for member in list(members):
        if plan.fits([*staying, member]):
            staying.append(member)
            member.choose_until = None
        else:
            await close_membership(session, service, member, "no_room")
            members.remove(member)
