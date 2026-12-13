from sqlalchemy import select

from bot.app.web.content_audiences import resolve_audience_service
from bot.app.web.context import get_session_factory, get_settings
from bot.app.web.http_contracts import HttpResponseModel
from bot.app.web.request_parsing import parse_body_or_400
from bot.app.web.route_contracts import RouteContract, ok_envelope_for, register_contract
from bot.services.audience_segmentation import AudienceNotFoundError, AudienceUnavailableError
from bot.services.partner_common import currency_scale
from bot.services.surveys import (
    SurveyAudienceBody,
    SurveyBody,
    SurveyEditBody,
    attached_surveys,
    edit_survey,
    edit_survey_audience,
    publish,
    survey_questions,
    survey_revision,
)
from db.dal import survey_dal
from db.survey_models import Survey

from ..webapp.common import _json_error
from ..webapp.response_helpers import json_response
from ..webapp.surveys import SurveyIdBody, SurveyResult, _item
from .auth import _require_admin_user_id


class SurveyStatusCounts(HttpResponseModel):
    all: int
    active: int
    draft: int
    closed: int


class SurveyCatalog(HttpResponseModel):
    surveys: list[SurveyResult]
    status_counts: SurveyStatusCounts
    balance_enabled: bool
    currency: str
    currency_scale: int


class SurveyOption(HttpResponseModel):
    id: int
    question: str
    options: list[str]
    multiple_questions: bool


async def admin_survey_options_route(request):
    _require_admin_user_id(request)
    async with get_session_factory(request)() as session:
        rows = await session.scalars(
            select(Survey).where(Survey.closed.is_(False)).order_by(Survey.id.desc())
        )
        options = []
        for survey in rows:
            questions = survey_questions(survey)
            options.append(
                {
                    "id": survey.id,
                    "question": survey.question,
                    "options": questions[0]["options"],
                    "multiple_questions": len(questions) > 1,
                }
            )
    return json_response({"ok": True, "surveys": options})


async def admin_surveys_route(request):
    _require_admin_user_id(request)
    async with get_session_factory(request)() as session:
        query = select(Survey).order_by(Survey.id.desc()).limit(100)
        if cursor := request.query.get("before_id"):
            if not cursor.isascii() or not cursor.isdigit() or len(cursor) > 10:
                return _json_error(400, "invalid_cursor", "Invalid survey cursor")
            query = query.where(Survey.id < int(cursor))
        status = request.query.get("status") or "all"
        if status != "all":
            selected = next((s for s in survey_dal.SURVEY_STATUSES if s == status), None)
            if selected is None:
                return _json_error(400, "invalid_status", "Invalid survey status")
            query = query.where(survey_dal.status_condition(selected))
        surveys = (await session.scalars(query)).all()
        attached = await attached_surveys(session, [s.id for s in surveys])
        results = []
        for survey in surveys:
            counts = await survey_dal.counts(session, survey.id)
            invited = (
                await survey_dal.counts(session, survey.id, invitations_only=True)
                if survey.audience_targets is None
                else None
            )
            results.append(
                _item(
                    survey,
                    editable=not (
                        survey.closed
                        or survey.targets
                        or survey.audience_targets is not None
                        or counts
                        or survey.id in attached
                    ),
                    revision=survey_revision(survey),
                    sent=sum(invited.values()) if invited == counts else None,
                    targets=survey.targets,
                    audience_targets=survey.audience_targets,
                    results=await survey_dal.question_totals(session, survey),
                    answers=[counts.get(i, 0) for i in range(len(survey.options))],
                )
            )
        status_counts = await survey_dal.status_counts(session)
    balance = get_settings(request).balance_settings
    return json_response(
        {
            "ok": True,
            "surveys": results,
            "status_counts": status_counts,
            "balance_enabled": balance.enabled,
            "currency": balance.currency,
            "currency_scale": currency_scale(balance.currency),
        }
    )


async def admin_survey_publish_route(request):
    actor = _require_admin_user_id(request)
    body = await parse_body_or_400(request, SurveyBody)
    try:
        if body.audience_targets:
            body.audience_targets = await resolve_audience_service(
                request
            ).validate_content_targets(body.audience_targets)
        ids = (
            await resolve_audience_service(request).resolve_targets(body.targets)
            if body.targets
            else []
        )
    except (AudienceNotFoundError, AudienceUnavailableError) as exc:
        return _json_error(400, "invalid_audience", str(exc))
    async with get_session_factory(request)() as session:
        try:
            survey = await publish(session, get_settings(request), actor, body, ids)
        except ValueError as exc:
            await session.rollback()
            return _json_error(409, str(exc), str(exc))
        return json_response({"ok": True, "survey_id": survey.id})


async def admin_survey_edit_route(request):
    _require_admin_user_id(request)
    body = await parse_body_or_400(request, SurveyEditBody)
    if body.audience_targets:
        try:
            body.audience_targets = await resolve_audience_service(
                request
            ).validate_content_targets(body.audience_targets)
        except (AudienceNotFoundError, AudienceUnavailableError) as exc:
            return _json_error(400, "invalid_audience", str(exc))
    async with get_session_factory(request)() as session:
        try:
            survey = await edit_survey(session, get_settings(request), body)
            await session.commit()
            return json_response({"ok": True, "survey_id": survey.id})
        except ValueError as exc:
            await session.rollback()
            return _json_error(409, str(exc), str(exc))


async def admin_survey_audience_route(request):
    _require_admin_user_id(request)
    body = await parse_body_or_400(request, SurveyAudienceBody)
    if body.audience_targets:
        try:
            body.audience_targets = await resolve_audience_service(
                request
            ).validate_content_targets(body.audience_targets)
        except (AudienceNotFoundError, AudienceUnavailableError) as exc:
            return _json_error(400, "invalid_audience", str(exc))
    async with get_session_factory(request)() as session:
        try:
            survey = await edit_survey_audience(session, body)
            await session.commit()
        except ValueError as exc:
            await session.rollback()
            return _json_error(409, str(exc), str(exc))
    return json_response({"ok": True, "survey_id": survey.id})


async def admin_survey_close_route(request):
    _require_admin_user_id(request)
    body = await parse_body_or_400(request, SurveyIdBody)
    async with get_session_factory(request)() as session:
        survey = await session.get(Survey, body.survey_id, with_for_update=True)
        if survey is None:
            return _json_error(404, "survey_unavailable", "Survey unavailable")
        survey.closed = True
        await session.commit()
    return json_response({"ok": True, "survey_id": body.survey_id})


register_contract(
    "admin_surveys_route",
    RouteContract(
        response_schema=ok_envelope_for(SurveyCatalog),
        models=(SurveyCatalog, SurveyResult, SurveyStatusCounts),
        query_parameters=(
            {
                "name": "status",
                "in": "query",
                "required": False,
                "description": "Only surveys collecting answers, drafts or closed surveys.",
                "schema": {
                    "type": "string",
                    "enum": ["all", "active", "draft", "closed"],
                    "default": "all",
                },
            },
            {
                "name": "before_id",
                "in": "query",
                "required": False,
                "description": "Next page: surveys with a smaller id.",
                "schema": {"type": "string"},
            },
        ),
    ),
)

register_contract(
    "admin_survey_publish_route",
    RouteContract(
        request_model=SurveyBody,
        response_schema=ok_envelope_for(SurveyIdBody),
        models=(SurveyIdBody,),
    ),
)

register_contract(
    "admin_survey_close_route",
    RouteContract(
        request_model=SurveyIdBody,
        response_schema=ok_envelope_for(SurveyIdBody),
        models=(SurveyIdBody,),
    ),
)

register_contract(
    "admin_survey_options_route",
    RouteContract(
        response_schema=ok_envelope_for(SurveyOption, key="surveys", many=True),
        models=(SurveyOption,),
    ),
)

register_contract(
    "admin_survey_edit_route",
    RouteContract(
        request_model=SurveyEditBody,
        response_schema=ok_envelope_for(SurveyIdBody),
        models=(SurveyIdBody,),
    ),
)

register_contract(
    "admin_survey_audience_route",
    RouteContract(
        request_model=SurveyAudienceBody,
        response_schema=ok_envelope_for(SurveyIdBody),
        models=(SurveyIdBody,),
    ),
)
