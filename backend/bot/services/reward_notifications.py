"""Describe credited rewards and the benefits of personal survey promo codes."""

from html import escape

from sqlalchemy import String, cast, select
from sqlalchemy.ext.asyncio import AsyncSession

from bot.payment_providers.shared.common import Translator
from bot.services.partner_common import currency_scale, minor_to_decimal_string
from bot.services.reward_service import GIB
from bot.utils.plurals import integer_plural_form
from db.dal.reward_dal import AWAITING_PAYMENT
from db.reward_models import RewardGrant
from db.survey_models import Survey

_REWARD_HEADINGS = {
    "survey": "reward_received_survey",
    "login_method": "reward_received_login_method",
    "referral_inviter": "reward_received_referral_inviter",
    "referral_referee": "reward_received_referral_referee",
    "referral_welcome": "reward_received_referral_welcome",
}


async def credited_survey_title(session: AsyncSession, grant_id: int, user_id: int) -> str | None:
    return await session.scalar(
        select(Survey.question)
        .join(RewardGrant, RewardGrant.event_key == cast(Survey.id, String))
        .where(
            RewardGrant.id == grant_id,
            RewardGrant.user_id == user_id,
            RewardGrant.source == "survey",
        )
    )


async def survey_promo_title(session: AsyncSession, origin: str) -> str | None:
    if not origin.startswith("survey_"):
        return None
    survey_id = origin.removeprefix("survey_")
    if survey_id.isascii() and survey_id.isdecimal() and len(survey_id) <= 10:
        return await session.scalar(select(Survey.question).where(Survey.id == int(survey_id)))
    return None


def reward_lines(
    tr: Translator,
    language: str,
    *,
    days: int = 0,
    regular_gb: float = 0,
    premium_gb: float = 0,
    amount_minor: int = 0,
    currency: str = "",
    permanent: bool = False,
) -> list[str]:
    lines = []
    if days:
        form = integer_plural_form(days, language)
        lines.append(tr(f"reward_received_days_{form}", days=days))
    for gb, key in (
        (regular_gb, "wa_reward_regular_traffic"),
        (premium_gb, "wa_reward_premium_traffic"),
    ):
        if gb:
            line = tr(key, gb=f"{gb:g}")
            lines.append(
                tr("reward_received_traffic_permanent", traffic=line) if permanent else line
            )
    if amount_minor:
        amount = minor_to_decimal_string(amount_minor, scale=currency_scale(currency))
        lines.append(
            tr(
                "reward_balance_credit",
                amount=amount,
                currency="₽" if currency == "RUB" else currency,
            )
        )
    return lines


def login_reward_log(tr: Translator, language: str, grant: RewardGrant) -> str:
    """Keep posted components separate from those still waiting on payment or the panel."""
    credited: list[str] = []
    waiting: list[str] = []
    if grant.days and not grant.skip_days:
        form = integer_plural_form(grant.days, language)
        parts = credited if grant.days_applied else waiting
        parts.append(tr(f"wa_reward_subscription_days_{form}", days=grant.days))
    if not grant.skip_traffic:
        parts = credited if grant.traffic_applied else waiting
        parts.extend(
            reward_lines(
                tr,
                language,
                regular_gb=grant.regular_bytes / GIB,
                premium_gb=grant.premium_bytes / GIB,
            )
        )
    if grant.amount_minor:
        parts = waiting if grant.balance_pending else credited
        amount = minor_to_decimal_string(grant.amount_minor, scale=currency_scale(grant.currency))
        parts.append(
            tr(
                "log_login_reward_balance",
                amount=amount,
                currency="₽" if grant.currency == "RUB" else grant.currency,
            )
        )
    pending_key = {
        AWAITING_PAYMENT: "log_login_reward_after_payment",
        "failed": "log_login_reward_failed",
    }.get(grant.status, "log_login_reward_pending")
    sections = []
    for key, items in (("log_login_reward_credited", credited), (pending_key, waiting)):
        if items:
            sections.append("\n".join([tr(key), *(f"• {escape(item)}" for item in items)]))
    return "\n".join(sections)


def credited_reward_message(
    tr: Translator, source: str, parts: list[str], survey: str | None = None
) -> str:
    title = (
        tr("reward_received_survey_named", survey=survey)
        if source == "survey" and survey
        else tr(_REWARD_HEADINGS.get(source, "reward_received_summary"))
    )
    return "\n".join((title, "", *(f"• {part}" for part in parts)))


def survey_promo_message(
    tr: Translator, code: str, parts: list[str], survey: str | None = None
) -> str:
    title = (
        tr("reward_received_survey_promo_named", survey=survey)
        if survey
        else tr("reward_received_survey_promo")
    )
    lines = [title, "", tr("reward_received_promo_code", code=code)]
    if parts:
        lines.extend(("", tr("reward_received_promo_after_activation")))
        lines.extend(f"• {part}" for part in parts)
    return "\n".join(lines)
