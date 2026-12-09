from typing import Literal

from sqlalchemy import ColumnElement, String, and_, case, cast, func, not_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from db.broadcast_models import AdminBroadcast
from db.home_banner_model import HomeBannerDismissal
from db.survey_models import Survey, SurveyRecipient

SurveyStatus = Literal["active", "draft", "closed"]
SURVEY_STATUSES: tuple[SurveyStatus, ...] = ("active", "draft", "closed")


def _draft() -> ColumnElement[bool]:
    # Mirrors the catalog's `editable`: nothing sent, answered or attached yet.
    return and_(
        Survey.closed.is_(False),
        Survey.audience_targets.is_(None),
        func.json_array_length(Survey.targets) == 0,
        ~select(SurveyRecipient.user_id).where(SurveyRecipient.survey_id == Survey.id).exists(),
        ~select(AdminBroadcast.broadcast_id).where(AdminBroadcast.survey_id == Survey.id).exists(),
    )


def status_condition(status: SurveyStatus) -> ColumnElement[bool]:
    if status == "closed":
        return Survey.closed.is_(True)
    if status == "draft":
        return _draft()
    return and_(Survey.closed.is_(False), not_(_draft()))


async def status_counts(session: AsyncSession) -> dict[str, int]:
    columns = [
        func.coalesce(func.sum(case((status_condition(status), 1), else_=0)), 0)
        for status in SURVEY_STATUSES
    ]
    row = (await session.execute(select(func.count(Survey.id), *columns))).one()
    return {
        "all": int(row[0]),
        **{s: int(v) for s, v in zip(SURVEY_STATUSES, row[1:], strict=True)},
    }


async def candidates(
    session: AsyncSession,
    user_id: int,
    survey_id: int | None = None,
    *,
    include_closed: bool = False,
    banners_only: bool = False,
) -> list[tuple[Survey, SurveyRecipient | None]]:
    query = (
        select(Survey, SurveyRecipient)
        .outerjoin(
            SurveyRecipient,
            and_(SurveyRecipient.survey_id == Survey.id, SurveyRecipient.user_id == user_id),
        )
        .where(or_(Survey.audience_targets.is_not(None), SurveyRecipient.invited.is_(True)))
    )
    if not include_closed:
        query = query.where(Survey.closed.is_(False))
    if banners_only:
        dismissed = (
            select(HomeBannerDismissal.user_id)
            .where(
                HomeBannerDismissal.user_id == user_id,
                HomeBannerDismissal.banner_key == ("survey:" + cast(Survey.id, String)),
            )
            .exists()
        )
        query = query.where(
            or_(SurveyRecipient.choice.is_(None), Survey.hide_answered_banner.is_(False)),
            or_(~dismissed, Survey.appearance["tone"].as_string() == "danger"),
        )
    if survey_id is not None:
        query = query.where(Survey.id == survey_id)
    else:
        query = query.order_by(SurveyRecipient.choice.is_not(None), Survey.id.desc())
    return [(survey, recipient) for survey, recipient in await session.execute(query)]


async def counts(
    session: AsyncSession, survey_id: int, *, invitations_only: bool = False
) -> dict[int | None, int]:
    # Keep prior answers in results even if the survey later switches to invitations.
    query = select(SurveyRecipient.choice, func.count()).where(
        SurveyRecipient.survey_id == survey_id
    )
    if invitations_only:
        query = query.where(SurveyRecipient.invited.is_(True))
    rows = await session.execute(query.group_by(SurveyRecipient.choice))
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
            target.invited = target.invited or row.invited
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
