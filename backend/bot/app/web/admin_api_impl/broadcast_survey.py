"""Compose an attached survey before validating previews and outgoing messages."""

from html import escape

from aiohttp import web
from sqlalchemy.ext.asyncio import AsyncSession

from bot.app.web.context import get_i18n, get_session_factory, get_settings
from bot.services.surveys import survey_buttons, survey_revision
from db.survey_models import Survey

from .schemas import AdminBroadcastBody, AdminBroadcastButtonBody, AdminBroadcastPreviewBody


async def append_survey(
    request: web.Request, body: AdminBroadcastBody | AdminBroadcastPreviewBody
) -> str | None:
    if body.survey_id is None:
        return ""
    async with get_session_factory(request)() as session:
        survey = await session.get(Survey, body.survey_id)
        if survey is None or survey.closed:
            return None
        title = escape(survey.question)
        body.text = f"{body.text}\n\n{title}".strip() if body.text else title
        body.texts = {lang: f"{value}\n\n{title}".strip() for lang, value in body.texts.items()}
        start_labels = {
            lang: get_i18n(request).gettext(lang, "wa_survey_start")
            for lang in ("ru", "en", get_settings(request).DEFAULT_LANGUAGE)
        }
        body.buttons.extend(
            AdminBroadcastButtonBody.model_validate(value)
            for value in survey_buttons(survey, start_labels)
        )
        return survey_revision(survey, include_banner=False)


async def survey_matches_preview(session: AsyncSession, survey_id: int, revision: str) -> bool:
    survey = await session.get(
        Survey, survey_id, with_for_update={"read": True}, populate_existing=True
    )
    return bool(
        survey and not survey.closed and survey_revision(survey, include_banner=False) == revision
    )
