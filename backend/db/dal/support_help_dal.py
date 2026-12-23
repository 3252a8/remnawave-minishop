"""What customers answered to help articles: whom one helped and who wrote after it."""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import delete, func, literal, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from db.activity_models import SupportHelpVote, SupportTicket


@dataclass(frozen=True)
class HelpArticleCounts:
    """Customers, not presses and not tickets."""

    helped: int = 0
    wrote: int = 0


async def mark_article_helped(session: AsyncSession, slug: str, user_id: int) -> None:
    await session.execute(
        insert(SupportHelpVote).values(slug=slug, user_id=user_id).on_conflict_do_nothing()
    )


async def help_article_counts(
    session: AsyncSession, slug: str | None = None
) -> dict[str, HelpArticleCounts]:
    """Counts by address, of one article or of all; an article without answers is absent."""

    votes = select(SupportHelpVote.slug, func.count()).group_by(SupportHelpVote.slug)
    tickets = (
        select(SupportTicket.help_article, func.count(SupportTicket.user_id.distinct()))
        .where(SupportTicket.help_article.is_not(None))
        .group_by(SupportTicket.help_article)
    )
    if slug is not None:
        votes = votes.where(SupportHelpVote.slug == slug)
        tickets = tickets.where(SupportTicket.help_article == slug)
    helped = {str(key): int(count) for key, count in (await session.execute(votes)).all()}
    wrote = {str(key): int(count) for key, count in (await session.execute(tickets)).all()}
    return {
        key: HelpArticleCounts(helped=helped.get(key, 0), wrote=wrote.get(key, 0))
        for key in helped.keys() | wrote.keys()
    }


async def rename_help_article(session: AsyncSession, slug: str, new_slug: str) -> None:
    """Tickets and votes follow an article that got another address."""

    await session.execute(
        update(SupportTicket)
        .where(SupportTicket.help_article == slug)
        .values(help_article=new_slug)
        .execution_options(synchronize_session=False)
    )
    # Not an update: the new address may already have a vote of the same customer.
    await session.execute(
        insert(SupportHelpVote)
        .from_select(
            ["slug", "user_id", "created_at"],
            select(literal(new_slug), SupportHelpVote.user_id, SupportHelpVote.created_at).where(
                SupportHelpVote.slug == slug
            ),
        )
        .on_conflict_do_nothing()
    )
    await _delete_votes(session, slug)


async def _delete_votes(session: AsyncSession, slug: str) -> None:
    await session.execute(
        delete(SupportHelpVote)
        .where(SupportHelpVote.slug == slug)
        .execution_options(synchronize_session=False)
    )


async def forget_article(session: AsyncSession, slug: str) -> None:
    """A deleted article leaves no answers to another one written at its address."""

    await session.execute(
        update(SupportTicket)
        .where(SupportTicket.help_article == slug)
        .values(help_article=None)
        .execution_options(synchronize_session=False)
    )
    await _delete_votes(session, slug)


async def merge_votes(session: AsyncSession, source_id: int, target_id: int) -> None:
    """Give the kept account the votes of the other; the rest leave with that account."""

    await session.execute(
        insert(SupportHelpVote)
        .from_select(
            ["slug", "user_id", "created_at"],
            select(SupportHelpVote.slug, literal(target_id), SupportHelpVote.created_at).where(
                SupportHelpVote.user_id == source_id
            ),
        )
        .on_conflict_do_nothing()
    )
