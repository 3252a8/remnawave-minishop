from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from db.survey_models import Survey, SurveyRecipient


async def available(session: AsyncSession, user_id: int, survey_id: int | None = None):
    query = (
        select(Survey, SurveyRecipient)
        .join(SurveyRecipient)
        .where(SurveyRecipient.user_id == user_id, Survey.closed.is_(False))
    )
    if survey_id is not None:
        query = query.where(Survey.id == survey_id)
    else:
        query = query.order_by(SurveyRecipient.choice.is_not(None), Survey.id.desc()).limit(50)
    return (await session.execute(query)).all()


async def counts(session: AsyncSession, survey_id: int) -> dict[int | None, int]:
    rows = await session.execute(
        select(SurveyRecipient.choice, func.count())
        .where(SurveyRecipient.survey_id == survey_id)
        .group_by(SurveyRecipient.choice)
    )
    return dict(rows.tuples().all())


async def question_totals(session: AsyncSession, survey: Survey) -> list[list[int]]:
    questions = survey.questions or [{"options": survey.options}]
    totals = [[0] * len(q["options"]) for q in questions]
    rows = await session.stream(
        select(SurveyRecipient.answers, SurveyRecipient.choice).where(
            SurveyRecipient.survey_id == survey.id
        )
    )
    async for answers, choice in rows:
        for i, option in enumerate(answers or ([choice] if choice is not None else [])):
            if i < len(totals) and 0 <= option < len(totals[i]):
                totals[i][option] += 1
    return totals


async def merge_votes(session: AsyncSession, source_id: int, target_id: int) -> None:
    sources = (
        await session.execute(select(SurveyRecipient).where(SurveyRecipient.user_id == source_id))
    ).scalars()
    for row in sources.all():
        target = await session.get(SurveyRecipient, (row.survey_id, target_id))
        if target is None:
            row.user_id = target_id
        else:
            if target.choice is None and (
                row.choice is not None or len(row.answers or []) > len(target.answers or [])
            ):
                target.answers = row.answers
                target.choice, target.voted_at, target.promo_code = (
                    row.choice,
                    row.voted_at,
                    row.promo_code,
                )
            await session.delete(row)
    await session.flush()
