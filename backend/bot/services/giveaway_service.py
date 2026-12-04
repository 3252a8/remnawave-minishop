"""Shared giveaway participation, live ticket calculation, and export service."""

from __future__ import annotations

import csv
import io
import logging
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from typing import Literal

from aiogram import Bot
from aiogram.exceptions import TelegramAPIError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from bot.utils.channel_subscription import chat_member_is_present, normalize_required_channel_link
from bot.utils.csv_export import spreadsheet_cell
from config.settings import Settings
from db.dal import message_log_dal
from db.models import MessageLog, Payment, Subscription, User
from db.partner_models import PartnerClient, PartnerProfile

logger = logging.getLogger(__name__)

GIVEAWAY_EVENT_TYPE = "giveaway_join"
PARTNER_LINK_SOURCES = frozenset({"partner_telegram_link", "partner_web_link"})
NON_PAID_PROVIDERS = frozenset(
    {
        "",
        "trial",
        "referral",
        "referral_bonus",
        "bonus",
        "free",
        "admin",
        "admin_gift",
        "gift",
        "promo",
    }
)
AccessStatus = Literal["paid", "trial", "bonus", "none"]
ChannelVerifiedState = Literal["true", "false", "not_configured"]


def _utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


def _parse_iso_dt(raw: str | None) -> datetime | None:
    text = (raw or "").strip()
    if not text:
        return None
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None
    return _utc(parsed)


def _sale_mode_base(raw: str | None) -> str:
    text = (raw or "subscription").strip().lower()
    return text.split("@", 1)[0].split("|", 1)[0] or "subscription"


def _is_gift_sale_mode(raw: str | None) -> bool:
    return "gift" in (raw or "").strip().lower().split("|")


def _to_decimal(value: object) -> Decimal:
    try:
        return Decimal(str(value))
    except InvalidOperation:
        return Decimal("0")


def giveaway_slug(settings: Settings) -> str:
    return (settings.GIVEAWAY_SLUG or "").strip() or "giveaway-ym"


def parse_giveaway_window(settings: Settings) -> tuple[datetime | None, datetime | None]:
    return (
        _parse_iso_dt(settings.GIVEAWAY_STARTS_AT),
        _parse_iso_dt(settings.GIVEAWAY_ENDS_AT),
    )


def parse_channel_target(raw_chat_id: str | None) -> int | str | None:
    text = (raw_chat_id or "").strip()
    if not text:
        return None
    if text.lstrip("-").isdigit():
        return int(text)
    return text if text.startswith("@") else f"@{text}"


def resolve_giveaway_channel_url(settings: Settings) -> str | None:
    url = normalize_required_channel_link(settings.GIVEAWAY_CHANNEL_URL)
    if url:
        return url
    chat_id = (settings.GIVEAWAY_CHANNEL_CHAT_ID or "").strip()
    if chat_id and not chat_id.lstrip("-").isdigit():
        return normalize_required_channel_link(chat_id)
    return None


def mask_participant(username: str | None, telegram_id: int | None, user_id: int) -> str:
    clean = (username or "").strip().lstrip("@")
    if clean:
        if len(clean) <= 2:
            return f"@{clean[0]}***"
        if len(clean) <= 5:
            return f"@{clean[0]}***{clean[-1]}"
        return f"@{clean[:2]}***{clean[-2:]}"
    ident = str(telegram_id if telegram_id is not None else user_id)
    if len(ident) <= 4:
        return f"ID ***{ident[-2:]}"
    return f"ID ***{ident[-4:]}"


def _parse_channel_verified_from_log(content: str | None) -> bool | None:
    text = content or ""
    if "channel_verified=true" in text:
        return True
    if "channel_verified=false" in text:
        return False
    return None


def _in_window(
    moment: datetime | None,
    starts_at: datetime | None,
    ends_at: datetime | None,
) -> bool:
    ts = _utc(moment)
    if ts is None:
        return False
    if starts_at is not None and ts < starts_at:
        return False
    return not (ends_at is not None and ts > ends_at)


async def check_giveaway_channel_membership(
    bot: Bot | None,
    settings: Settings,
    telegram_id: int,
) -> bool | None:
    target = parse_channel_target(settings.GIVEAWAY_CHANNEL_CHAT_ID)
    if target is None or bot is None:
        return None
    try:
        member = await bot.get_chat_member(target, telegram_id)
    except TelegramAPIError as exc:
        logger.warning(
            "Giveaway channel check failed for telegram_id=%s target=%s: %s",
            telegram_id,
            target,
            exc,
        )
        return None
    return chat_member_is_present(member)


async def record_giveaway_join(
    session: AsyncSession,
    user: User,
    *,
    slug: str,
    channel_verified: ChannelVerifiedState,
    telegram_username: str | None = None,
    telegram_first_name: str | None = None,
) -> tuple[datetime, bool]:
    existing = (
        await session.execute(
            select(MessageLog)
            .where(
                MessageLog.user_id == user.user_id,
                MessageLog.event_type == GIVEAWAY_EVENT_TYPE,
                MessageLog.content.contains(f"slug={slug}"),
            )
            .order_by(MessageLog.timestamp.asc(), MessageLog.log_id.asc())
            .limit(1)
        )
    ).scalar_one_or_none()
    if existing is not None:
        existing_ts = _utc(existing.timestamp) or datetime.now(UTC)
        return existing_ts, True

    tg_id = int(user.telegram_id) if user.telegram_id is not None else 0
    created = await message_log_dal.create_message_log(
        session,
        {
            "user_id": int(user.user_id),
            "telegram_username": telegram_username
            if telegram_username is not None
            else user.username,
            "telegram_first_name": telegram_first_name
            if telegram_first_name is not None
            else user.first_name,
            "event_type": GIVEAWAY_EVENT_TYPE,
            "content": (f"slug={slug} telegram_id={tg_id} channel_verified={channel_verified}"),
            "is_admin_event": False,
        },
    )
    created_ts = _utc(created.timestamp) if created is not None else None
    return created_ts or datetime.now(UTC), False


@dataclass(frozen=True, slots=True)
class GiveawayUserStatus:
    enabled: bool
    slug: str
    joined: bool
    joined_at: datetime | None
    channel_required: bool
    channel_verified: bool | None
    channel_url: str | None
    telegram_linked: bool
    has_active_access: bool
    active_access_status: AccessStatus
    eligible: bool
    base_tickets: int
    payment_qualified: bool
    payment_tickets: int
    qualified_referrals_count: int
    referral_tickets: int
    total_tickets: int
    starts_at: datetime | None
    ends_at: datetime | None
    min_payment_rub: float
    min_payment_xtr: int


@dataclass(frozen=True, slots=True)
class AdminGiveawayParticipant:
    user_id: int
    telegram_id: int | None
    username: str
    masked_participant: str
    joined_at: datetime
    active_access_status: AccessStatus
    channel_verified: bool | None
    eligible: bool
    disqualification_reason: str
    base_tickets: int
    payment_tickets: int
    qualifying_payment_id: int | None
    referral_tickets: int
    qualified_referrals_count: int
    total_tickets: int
    ticket_from: int | None
    ticket_to: int | None


@dataclass(frozen=True, slots=True)
class AdminGiveawayOverview:
    enabled: bool
    slug: str
    channel_required: bool
    channel_url: str | None
    starts_at: datetime | None
    ends_at: datetime | None
    min_payment_rub: float
    min_payment_xtr: int
    confirmations_total: int
    eligible_participants: int
    disqualified_participants: int
    total_tickets: int
    payment_bonuses_count: int
    qualified_referrals_total: int
    participants: list[AdminGiveawayParticipant]


def _classify_active_access(subs: list[Subscription], now: datetime) -> AccessStatus:
    has_paid = False
    has_trial = False
    has_any = False
    for sub in subs:
        if not bool(sub.is_active):
            continue
        end_dt = _utc(sub.end_date)
        if end_dt is None or end_dt <= now:
            continue
        has_any = True
        provider = str(sub.provider or "").strip().lower()
        panel_status = str(sub.status_from_panel or "").strip().upper()
        if provider == "trial" or panel_status == "TRIAL":
            has_trial = True
        elif provider not in NON_PAID_PROVIDERS:
            has_paid = True
    if has_paid:
        return "paid"
    if has_trial:
        return "trial"
    if has_any:
        return "bonus"
    return "none"


def _is_qualifying_payment(
    payment: Payment,
    *,
    starts_at: datetime | None,
    ends_at: datetime | None,
    min_rub: Decimal,
    min_xtr: Decimal,
) -> bool:
    if not _in_window(payment.created_at, starts_at, ends_at):
        return False
    if str(payment.status or "").strip().lower() != "succeeded":
        return False
    if payment.reversed_at is not None:
        return False
    if _sale_mode_base(payment.sale_mode) not in {"subscription", "tariff_upgrade"}:
        return False
    if _is_gift_sale_mode(payment.sale_mode):
        return False
    currency = str(payment.currency or "").strip().upper()
    amount = _to_decimal(payment.amount)
    if currency == "RUB":
        return amount >= min_rub
    if currency == "XTR":
        return min_xtr > 0 and amount >= min_xtr
    return False


def _friend_has_vpn_connection(friend: User, subs: list[Subscription]) -> bool:
    if int(friend.lifetime_used_traffic_bytes or 0) > 0:
        return True
    for sub in subs:
        if sub.last_connected_at is not None or int(sub.traffic_used_bytes or 0) > 0:
            return True
    return False


def _friend_activated_in_window(
    subs: list[Subscription],
    *,
    starts_at: datetime | None,
    ends_at: datetime | None,
) -> bool:
    if not subs:
        return False
    start_dates = [_utc(sub.start_date) for sub in subs if sub.start_date is not None]
    if not start_dates:
        return starts_at is None
    first_start = min(dt for dt in start_dates if dt is not None)
    return _in_window(first_start, starts_at, ends_at)


async def _qualified_referral_ids_by_inviter(
    session: AsyncSession,
    *,
    inviter_ids: set[int] | None,
    starts_at: datetime | None,
    ends_at: datetime | None,
) -> dict[int, list[int]]:
    partner_stmt = (
        select(
            PartnerClient.client_user_id,
            PartnerProfile.user_id,
            PartnerClient.attributed_at,
            PartnerClient.source,
        )
        .join(PartnerProfile, PartnerProfile.partner_id == PartnerClient.partner_id)
        .where(
            PartnerClient.client_user_id.is_not(None),
            PartnerProfile.user_id.is_not(None),
        )
    )
    if inviter_ids is not None:
        if not inviter_ids:
            return {}
        partner_stmt = partner_stmt.where(PartnerProfile.user_id.in_(inviter_ids))

    partner_rows = (await session.execute(partner_stmt)).all()
    partner_by_client: dict[int, tuple[int, datetime | None, str]] = {}
    candidate_friend_ids: set[int] = set()
    for client_uid, partner_uid, attributed_at, source in partner_rows:
        if client_uid is None or partner_uid is None:
            continue
        c_uid = int(client_uid)
        p_uid = int(partner_uid)
        if c_uid == p_uid:
            continue
        src = str(source or "").strip().lower()
        if src not in PARTNER_LINK_SOURCES:
            continue
        if _in_window(attributed_at, starts_at, ends_at):
            partner_by_client[c_uid] = (p_uid, _utc(attributed_at), src)
            candidate_friend_ids.add(c_uid)

    legacy_stmt = select(User.user_id).where(User.referred_by_id.is_not(None))
    if inviter_ids is not None:
        legacy_stmt = legacy_stmt.where(User.referred_by_id.in_(inviter_ids))
    legacy_ids = [int(uid) for uid in (await session.execute(legacy_stmt)).scalars().all()]
    candidate_friend_ids.update(legacy_ids)

    if not candidate_friend_ids:
        return {}

    friends = list(
        (
            await session.execute(
                select(User)
                .where(User.user_id.in_(candidate_friend_ids))
                .order_by(User.user_id.asc())
            )
        )
        .scalars()
        .all()
    )
    subs_rows = list(
        (
            await session.execute(
                select(Subscription).where(Subscription.user_id.in_(candidate_friend_ids))
            )
        )
        .scalars()
        .all()
    )
    subs_by_user: dict[int, list[Subscription]] = {}
    for sub in subs_rows:
        subs_by_user.setdefault(int(sub.user_id), []).append(sub)

    result: dict[int, list[int]] = {}
    seen_friend_tg_ids: set[int] = set()
    for friend in friends:
        if bool(friend.is_banned):
            continue
        friend_uid = int(friend.user_id)
        tg_id = int(friend.telegram_id) if friend.telegram_id is not None else None
        if tg_id is not None and tg_id in seen_friend_tg_ids:
            continue

        inviter_uid: int | None = None
        if friend_uid in partner_by_client:
            inviter_uid = partner_by_client[friend_uid][0]
        elif (
            friend.referred_by_id is not None
            and int(friend.referred_by_id) != friend_uid
            and (inviter_ids is None or int(friend.referred_by_id) in inviter_ids)
            and _in_window(friend.registration_date, starts_at, ends_at)
        ):
            inviter_uid = int(friend.referred_by_id)

        if inviter_uid is None:
            continue

        friend_subs = subs_by_user.get(friend_uid, [])
        if not _friend_activated_in_window(friend_subs, starts_at=starts_at, ends_at=ends_at):
            continue
        if not _friend_has_vpn_connection(friend, friend_subs):
            continue

        result.setdefault(inviter_uid, []).append(friend_uid)
        if tg_id is not None:
            seen_friend_tg_ids.add(tg_id)

    return result


async def get_user_giveaway_status(
    session: AsyncSession,
    settings: Settings,
    user: User,
    *,
    now: datetime | None = None,
) -> GiveawayUserStatus:
    current_time = _utc(now) or datetime.now(UTC)
    slug = giveaway_slug(settings)
    starts_at, ends_at = parse_giveaway_window(settings)
    channel_required = parse_channel_target(settings.GIVEAWAY_CHANNEL_CHAT_ID) is not None
    channel_url = resolve_giveaway_channel_url(settings)
    min_rub = Decimal(str(settings.GIVEAWAY_MIN_PAYMENT_RUB))
    min_xtr = Decimal(str(settings.GIVEAWAY_MIN_PAYMENT_XTR))
    uid = int(user.user_id)

    join_logs = list(
        (
            await session.execute(
                select(MessageLog)
                .where(
                    MessageLog.user_id == uid,
                    MessageLog.event_type == GIVEAWAY_EVENT_TYPE,
                    MessageLog.content.contains(f"slug={slug}"),
                )
                .order_by(MessageLog.timestamp.asc(), MessageLog.log_id.asc())
            )
        )
        .scalars()
        .all()
    )
    in_window_logs = [
        log for log in join_logs if _in_window(log.timestamp, starts_at, ends_at)
    ] or join_logs
    joined = bool(in_window_logs)
    joined_at = _utc(in_window_logs[0].timestamp) if in_window_logs else None
    channel_verified: bool | None = None
    for log in in_window_logs:
        parsed = _parse_channel_verified_from_log(log.content)
        if parsed is True:
            channel_verified = True
            break
        if parsed is not None:
            channel_verified = parsed
    if channel_verified is None and user.channel_subscription_verified is not None:
        channel_verified = bool(user.channel_subscription_verified)

    subs = list(
        (await session.execute(select(Subscription).where(Subscription.user_id == uid)))
        .scalars()
        .all()
    )
    access_status = _classify_active_access(subs, current_time)
    has_active_access = access_status != "none"

    payments = list(
        (
            await session.execute(
                select(Payment)
                .where(Payment.user_id == uid, Payment.status == "succeeded")
                .order_by(Payment.created_at.asc(), Payment.payment_id.asc())
            )
        )
        .scalars()
        .all()
    )
    payment_qualified = any(
        _is_qualifying_payment(
            p,
            starts_at=starts_at,
            ends_at=ends_at,
            min_rub=min_rub,
            min_xtr=min_xtr,
        )
        for p in payments
    )

    qualified_refs_map = await _qualified_referral_ids_by_inviter(
        session,
        inviter_ids={uid},
        starts_at=starts_at,
        ends_at=ends_at,
    )
    qualified_referrals_count = len(qualified_refs_map.get(uid, []))

    channel_ok = (not channel_required) or (channel_verified is True)
    eligible = (not bool(user.is_banned)) and joined and has_active_access and channel_ok

    base_tickets = 1 if eligible else 0
    payment_tickets = 3 if (eligible and payment_qualified) else 0
    referral_tickets = 2 * qualified_referrals_count if eligible else 0
    total_tickets = base_tickets + payment_tickets + referral_tickets

    return GiveawayUserStatus(
        enabled=bool(settings.GIVEAWAY_ENABLED),
        slug=slug,
        joined=joined,
        joined_at=joined_at,
        channel_required=channel_required,
        channel_verified=channel_verified,
        channel_url=channel_url,
        telegram_linked=user.telegram_id is not None,
        has_active_access=has_active_access,
        active_access_status=access_status,
        eligible=eligible,
        base_tickets=base_tickets,
        payment_qualified=payment_qualified,
        payment_tickets=payment_tickets,
        qualified_referrals_count=qualified_referrals_count,
        referral_tickets=referral_tickets,
        total_tickets=total_tickets,
        starts_at=starts_at,
        ends_at=ends_at,
        min_payment_rub=float(settings.GIVEAWAY_MIN_PAYMENT_RUB),
        min_payment_xtr=int(settings.GIVEAWAY_MIN_PAYMENT_XTR),
    )


async def get_admin_giveaway_overview(
    session: AsyncSession,
    settings: Settings,
    *,
    now: datetime | None = None,
) -> AdminGiveawayOverview:
    current_time = _utc(now) or datetime.now(UTC)
    slug = giveaway_slug(settings)
    starts_at, ends_at = parse_giveaway_window(settings)
    channel_required = parse_channel_target(settings.GIVEAWAY_CHANNEL_CHAT_ID) is not None
    channel_url = resolve_giveaway_channel_url(settings)
    min_rub = Decimal(str(settings.GIVEAWAY_MIN_PAYMENT_RUB))
    min_xtr = Decimal(str(settings.GIVEAWAY_MIN_PAYMENT_XTR))

    logs = list(
        (
            await session.execute(
                select(MessageLog)
                .where(
                    MessageLog.event_type == GIVEAWAY_EVENT_TYPE,
                    MessageLog.content.contains(f"slug={slug}"),
                    MessageLog.user_id.is_not(None),
                )
                .order_by(MessageLog.timestamp.asc(), MessageLog.log_id.asc())
            )
        )
        .scalars()
        .all()
    )

    confirmations: dict[int, tuple[datetime, bool | None]] = {}
    for log in logs:
        if log.user_id is None:
            continue
        ts = _utc(log.timestamp)
        if ts is None or not _in_window(ts, starts_at, ends_at):
            continue
        uid = int(log.user_id)
        parsed_ver = _parse_channel_verified_from_log(log.content)
        if uid not in confirmations:
            confirmations[uid] = (ts, parsed_ver)
        else:
            prev_ts, prev_ver = confirmations[uid]
            merged_ver = (
                True
                if (prev_ver is True or parsed_ver is True)
                else (parsed_ver if parsed_ver is not None else prev_ver)
            )
            confirmations[uid] = (min(prev_ts, ts), merged_ver)

    if not confirmations:
        return AdminGiveawayOverview(
            enabled=bool(settings.GIVEAWAY_ENABLED),
            slug=slug,
            channel_required=channel_required,
            channel_url=channel_url,
            starts_at=starts_at,
            ends_at=ends_at,
            min_payment_rub=float(settings.GIVEAWAY_MIN_PAYMENT_RUB),
            min_payment_xtr=int(settings.GIVEAWAY_MIN_PAYMENT_XTR),
            confirmations_total=0,
            eligible_participants=0,
            disqualified_participants=0,
            total_tickets=0,
            payment_bonuses_count=0,
            qualified_referrals_total=0,
            participants=[],
        )

    participant_ids = set(confirmations)
    users = {
        int(u.user_id): u
        for u in (await session.execute(select(User).where(User.user_id.in_(participant_ids))))
        .scalars()
        .all()
    }
    subs_by_user: dict[int, list[Subscription]] = {}
    for sub in (
        (
            await session.execute(
                select(Subscription).where(Subscription.user_id.in_(participant_ids))
            )
        )
        .scalars()
        .all()
    ):
        subs_by_user.setdefault(int(sub.user_id), []).append(sub)

    qualifying_payment_by_user: dict[int, int] = {}
    for payment in (
        (
            await session.execute(
                select(Payment)
                .where(Payment.user_id.in_(participant_ids), Payment.status == "succeeded")
                .order_by(Payment.created_at.asc(), Payment.payment_id.asc())
            )
        )
        .scalars()
        .all()
    ):
        p_uid = int(payment.user_id)
        if p_uid in qualifying_payment_by_user:
            continue
        if _is_qualifying_payment(
            payment,
            starts_at=starts_at,
            ends_at=ends_at,
            min_rub=min_rub,
            min_xtr=min_xtr,
        ):
            qualifying_payment_by_user[p_uid] = int(payment.payment_id)

    qualified_refs_by_inviter = await _qualified_referral_ids_by_inviter(
        session,
        inviter_ids=participant_ids,
        starts_at=starts_at,
        ends_at=ends_at,
    )

    participants: list[AdminGiveawayParticipant] = []
    seen_tg_ids: set[int] = set()
    next_ticket = 1
    eligible_count = 0
    total_tickets = 0
    payment_bonuses_count = 0
    qualified_referrals_total = 0

    for uid, (joined_at, log_verified) in sorted(
        confirmations.items(),
        key=lambda item: (item[1][0], item[0]),
    ):
        user = users.get(uid)
        if user is None:
            continue
        tg_id = int(user.telegram_id) if user.telegram_id is not None else None
        reasons: list[str] = []
        if bool(user.is_banned):
            reasons.append("banned")
        if tg_id is not None:
            if tg_id in seen_tg_ids:
                reasons.append("duplicate_telegram_id")
            else:
                seen_tg_ids.add(tg_id)

        access_status = _classify_active_access(subs_by_user.get(uid, []), current_time)
        if access_status == "none":
            reasons.append("no_active_access")

        channel_verified = (
            log_verified
            if log_verified is not None
            else (
                bool(user.channel_subscription_verified)
                if user.channel_subscription_verified is not None
                else None
            )
        )
        if channel_required and channel_verified is not True:
            reasons.append(
                "not_subscribed_to_channel" if channel_verified is False else "channel_not_verified"
            )

        eligible = len(reasons) == 0
        base_tickets = 1 if eligible else 0
        qual_pay_id = qualifying_payment_by_user.get(uid) if eligible else None
        payment_tickets = 3 if qual_pay_id is not None else 0
        ref_count = len(qualified_refs_by_inviter.get(uid, [])) if eligible else 0
        referral_tickets = 2 * ref_count if eligible else 0
        row_total = base_tickets + payment_tickets + referral_tickets

        ticket_from: int | None = None
        ticket_to: int | None = None
        if eligible and row_total > 0:
            eligible_count += 1
            ticket_from = next_ticket
            ticket_to = next_ticket + row_total - 1
            next_ticket += row_total
            total_tickets += row_total
            if payment_tickets > 0:
                payment_bonuses_count += 1
            qualified_referrals_total += ref_count

        participants.append(
            AdminGiveawayParticipant(
                user_id=uid,
                telegram_id=tg_id,
                username=str(user.username or ""),
                masked_participant=mask_participant(user.username, tg_id, uid),
                joined_at=joined_at,
                active_access_status=access_status,
                channel_verified=channel_verified,
                eligible=eligible,
                disqualification_reason=";".join(reasons),
                base_tickets=base_tickets,
                payment_tickets=payment_tickets,
                qualifying_payment_id=qual_pay_id,
                referral_tickets=referral_tickets,
                qualified_referrals_count=ref_count,
                total_tickets=row_total,
                ticket_from=ticket_from,
                ticket_to=ticket_to,
            )
        )

    return AdminGiveawayOverview(
        enabled=bool(settings.GIVEAWAY_ENABLED),
        slug=slug,
        channel_required=channel_required,
        channel_url=channel_url,
        starts_at=starts_at,
        ends_at=ends_at,
        min_payment_rub=float(settings.GIVEAWAY_MIN_PAYMENT_RUB),
        min_payment_xtr=int(settings.GIVEAWAY_MIN_PAYMENT_XTR),
        confirmations_total=len(participants),
        eligible_participants=eligible_count,
        disqualified_participants=len(participants) - eligible_count,
        total_tickets=total_tickets,
        payment_bonuses_count=payment_bonuses_count,
        qualified_referrals_total=qualified_referrals_total,
        participants=participants,
    )


def render_giveaway_csv(
    overview: AdminGiveawayOverview,
    *,
    kind: Literal["internal", "public"],
) -> str:
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    if kind == "public":
        writer.writerow(["ticket_number", "participant", "ticket_reason"])
        for item in overview.participants:
            if not item.eligible or item.ticket_from is None:
                continue
            ticket_no = item.ticket_from
            writer.writerow([ticket_no, spreadsheet_cell(item.masked_participant), "base"])
            ticket_no += 1
            for _ in range(item.payment_tickets):
                writer.writerow([ticket_no, spreadsheet_cell(item.masked_participant), "payment"])
                ticket_no += 1
            for _ in range(item.referral_tickets):
                writer.writerow([ticket_no, spreadsheet_cell(item.masked_participant), "referral"])
                ticket_no += 1
        return buffer.getvalue()

    writer.writerow(
        [
            "user_id",
            "telegram_id",
            "username",
            "masked_participant",
            "joined_at",
            "active_access_status",
            "channel_verified",
            "eligible",
            "disqualification_reason",
            "base_tickets",
            "payment_tickets",
            "qualifying_payment_id",
            "referral_tickets",
            "qualified_referrals_count",
            "total_tickets",
            "ticket_from",
            "ticket_to",
        ]
    )
    for item in overview.participants:
        writer.writerow(
            [
                spreadsheet_cell(value)
                for value in [
                    item.user_id,
                    item.telegram_id or "",
                    item.username,
                    item.masked_participant,
                    item.joined_at.isoformat(),
                    item.active_access_status,
                    "" if item.channel_verified is None else str(item.channel_verified).lower(),
                    str(item.eligible).lower(),
                    item.disqualification_reason,
                    item.base_tickets,
                    item.payment_tickets,
                    item.qualifying_payment_id or "",
                    item.referral_tickets,
                    item.qualified_referrals_count,
                    item.total_tickets,
                    item.ticket_from or "",
                    item.ticket_to or "",
                ]
            ]
        )
    return buffer.getvalue()
