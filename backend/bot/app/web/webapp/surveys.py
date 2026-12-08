from pydantic import Field

from bot.app.web.content_audiences import resolve_audience_service
from bot.app.web.context import get_session_factory, get_settings
from bot.app.web.http_contracts import HttpBodyModel, HttpResponseModel
from bot.app.web.request_parsing import parse_body_or_400
from bot.app.web.route_contracts import ok_envelope_for, register_contract
from bot.services.reward_service import GIB, RewardDeliveryStatus, delivery_status
from bot.services.surveys import (
    SurveyAppearance,
    SurveyQuestion,
    available_surveys,
    previous_answers,
    survey_questions,
    vote,
)
from db.dal import reward_dal, user_dal
from db.survey_models import Survey

from .common import _json_error, _require_user_id
from .contract_schemas import user_contract
from .response_helpers import json_response


class SurveyVoteBody(HttpBodyModel):
    survey_id: int = Field(ge=1)
    choice: int = Field(ge=0, le=3)
    step: int = Field(default=0, ge=0, lt=20)


class SurveyIdBody(HttpBodyModel):
    survey_id: int = Field(ge=1)


class SurveyItem(HttpResponseModel):
    id: int
    question: str
    options: list[str]
    questions: list[SurveyQuestion]
    appearance: SurveyAppearance
    progress: list[int] = Field(default_factory=list)
    mode: str
    days: int
    regular_gb: float
    premium_gb: float
    amount_minor: int = 0
    currency: str = ""
    closed: bool
    hide_answered_banner: bool
    reward_status: RewardDeliveryStatus | None = None
    choice: int | None = None
    promo_code: str | None = None


class SurveyResult(SurveyItem):
    editable: bool
    revision: str
    sent: int | None
    answers: list[int]
    results: list[list[int]] = Field(default_factory=list)
    targets: list[str]
    audience_targets: list[str] | None


class SurveyReceipt(HttpResponseModel):
    amount_minor: int = 0
    currency: str = ""
    reward_status: RewardDeliveryStatus | None = None
    completed: bool
    progress: list[int]
    choice: int
    promo_code: str | None


def _item(survey: Survey, **kwargs):
    return dict(
        id=survey.id,
        question=survey.question,
        options=survey.options,
        questions=survey_questions(survey),
        appearance=survey.appearance or {},
        mode=survey.mode,
        closed=survey.closed,
        hide_answered_banner=survey.hide_answered_banner,
        **{**survey.benefit, **kwargs},
    )


async def user_surveys_route(request):
    uid = _require_user_id(request)
    raw_id = request.query.get("id")
    if raw_id is not None and (not raw_id.isascii() or not raw_id.isdigit() or len(raw_id) > 10):
        return _json_error(400, "invalid_survey", "Invalid survey id")
    async with get_session_factory(request)() as session:
        user = await user_dal.get_user_by_id(session, uid)
        if user is None or user.is_banned:
            return _json_error(403, "access_denied", "Access denied")
        rows = await available_surveys(
            session,
            resolve_audience_service(request),
            uid,
            int(raw_id) if raw_id is not None else None,
            include_closed=raw_id is not None,
            banners_only=raw_id is None,
        )
        if rows and rows[0][0].closed:
            return _json_error(409, "survey_closed", "This survey has ended")
        grants = await reward_dal.grants_for_events(
            session,
            uid,
            "survey",
            {str(s.id) for s, r in rows if s.mode == "instant" and r and r.choice is not None},
        )
        items = []
        for survey, recipient in rows:
            item = _item(
                survey,
                choice=recipient.choice if recipient else None,
                promo_code=recipient.promo_code if recipient else None,
                progress=previous_answers(recipient),
            )
            if grant := grants.get(str(survey.id)):
                item.update(
                    days=grant.days,
                    regular_gb=grant.regular_bytes / GIB,
                    premium_gb=grant.premium_bytes / GIB,
                    amount_minor=grant.amount_minor,
                    currency=grant.currency,
                    reward_status=delivery_status(grant),
                )
            items.append(item)
    return json_response({"ok": True, "surveys": items}, headers={"Cache-Control": "no-store"})


async def user_survey_vote_route(request):
    uid = _require_user_id(request)
    body = await parse_body_or_400(request, SurveyVoteBody)
    async with get_session_factory(request)() as session:
        try:
            row = await vote(
                session,
                get_settings(request),
                uid,
                body.survey_id,
                body.choice,
                body.step,
                audience_service=resolve_audience_service(request),
            )
            receipt = SurveyReceipt(
                choice=row.choice,
                promo_code=row.promo_code,
                completed=row.completed,
                progress=row.answers,
                amount_minor=row.amount_minor,
                currency=row.currency,
                reward_status=row.reward_status,
            )
            await session.commit()
        except ValueError as exc:
            await session.rollback()
            code = str(exc)
            if code not in ("survey_balance_unavailable", "survey_closed"):
                code = "survey_unavailable"
            return _json_error(409, code, str(exc))
    return json_response({"ok": True, **receipt.model_dump()})


register_contract(
    "user_surveys_route",
    user_contract(
        response_schema=ok_envelope_for(SurveyItem, key="surveys", many=True), models=(SurveyItem,)
    ),
)

register_contract(
    "user_survey_vote_route",
    user_contract(
        request_model=SurveyVoteBody,
        response_schema=ok_envelope_for(SurveyReceipt),
        models=(SurveyReceipt,),
    ),
)
