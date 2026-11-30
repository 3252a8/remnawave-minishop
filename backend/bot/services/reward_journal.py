"""Reward journal lines in the reader's language, for the bot's log views and its CSV export.

``complete_grant`` stores a fixed English line. The web journal words it from the grant's
terms (``frontend/src/lib/admin/rewardLog.ts``); this is the same wording, through the same
``admin_reward_log_*`` locale keys, for the Telegram admin and the exported file:
"#1 · Friend invited · 3 days · permanent traffic 5 GB · premium traffic 2 GB · 150.00 ₽".
"""

from collections.abc import Callable, Iterable, Mapping
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from bot.services.partner_common import currency_scale
from bot.services.reward_service import GIB, journal_grant_id
from db.dal import reward_dal
from db.reward_models import RewardGrant

# Keeps a number on the same line as its unit, as in the web journal.
NBSP = "\u00a0"
# ``translate(key, **params)`` in the reader's language; an unknown key comes back as is.
Translate = Callable[..., str]
_SLAVIC_PLURALS = {"ru", "uk", "be"}


async def journal_rewards(session: AsyncSession, entries: Iterable[Any]) -> dict[int, RewardGrant]:
    """The grants behind the ``reward.granted`` lines among ``entries``, by grant id."""
    grant_ids = {
        grant_id
        for entry in entries
        if (grant_id := journal_grant_id(entry.event_type, entry.content)) is not None
    }
    return await reward_dal.grants_by_ids(session, grant_ids)


def journal_reward(entry: Any, rewards: Mapping[int, RewardGrant]) -> RewardGrant | None:
    """The stored grant of one journal line, or ``None`` for other lines and lost grants."""
    grant_id = journal_grant_id(entry.event_type, entry.content)
    return rewards.get(grant_id) if grant_id is not None else None


def journal_content_text(
    entry: Any, rewards: Mapping[int, RewardGrant], translate: Translate
) -> str:
    """A journal line's content: reward terms when its grant is known, else the stored text."""
    grant = journal_reward(entry, rewards)
    if grant is None:
        return str(entry.content or "")
    return reward_journal_text(grant, translate)


def reward_journal_text(grant: RewardGrant, translate: Translate) -> str:
    """A granted reward part by part; an unknown (plugin) source keeps its raw name."""
    source_key = f"admin_reward_log_source_{grant.source}"
    source = translate(source_key)
    parts = [f"#{grant.id}", grant.source if source == source_key else source]
    days = int(grant.days or 0)
    if days > 0:
        form = _plural_form(days, translate("admin_period_plural_locale"))
        parts.append(translate(f"admin_reward_log_days_{form}", count=days))
    regular, premium = int(grant.regular_bytes or 0), int(grant.premium_bytes or 0)
    mode = "permanent" if grant.permanent else "carry"
    if regular > 0:
        parts.append(translate(f"admin_reward_log_regular_{mode}", amount=_gigabytes(regular)))
    # One mode covers both traffic kinds of a grant, so it is named once, on the first of them.
    if premium > 0:
        premium_key = (
            "admin_reward_log_premium" if regular > 0 else f"admin_reward_log_premium_{mode}"
        )
        parts.append(translate(premium_key, amount=_gigabytes(premium)))
    amount_minor = int(grant.amount_minor or 0)
    if amount_minor > 0:
        parts.append(_admin_money(amount_minor, str(grant.currency or "")))
    return " · ".join(parts)


def _plural_form(count: int, plural_locale: str) -> str:
    """The ``_one|_few|_many`` key suffix, as the panel picks it with ``Intl.PluralRules``."""
    if plural_locale.split("-", 1)[0].lower() in _SLAVIC_PLURALS:
        if count % 10 == 1 and count % 100 != 11:
            return "one"
        if count % 10 in (2, 3, 4) and count % 100 not in (12, 13, 14):
            return "few"
        return "many"
    return "one" if count == 1 else "many"


def _gigabytes(byte_count: int) -> str:
    """Gigabytes as 3.5 or 1 024: a dot decimal, no trailing zeros, grouped like the panel."""
    integer, _, fraction = f"{byte_count / GIB:.3f}".partition(".")
    grouped = f"{int(integer):,}".replace(",", NBSP)
    fraction = fraction.rstrip("0")
    return f"{grouped}.{fraction}" if fraction else grouped


def _admin_money(amount_minor: int, currency: str) -> str:
    """Admin money keeps two decimals ("150.00 ₽"); currencies other than RUB show their code."""
    code = currency.strip()
    major = Decimal(amount_minor) / (Decimal(10) ** currency_scale(code))
    text = format(major.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP), ",.2f")
    symbol = "₽" if code.upper() == "RUB" else code
    return f"{text.replace(',', NBSP)}{NBSP}{symbol}".strip()
