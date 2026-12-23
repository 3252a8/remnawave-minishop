"""Admin API for the help: topics, the order of articles, the switch, ready articles."""

from __future__ import annotations

from aiohttp import web
from pydantic import Field, StrictBool

from bot.app.web.context import get_i18n
from bot.app.web.http_contracts import HttpBodyModel, HttpResponseModel
from bot.app.web.request_parsing import parse_body_or_400
from bot.app.web.route_contracts import RouteContract, ok_envelope_for, register_contract
from bot.app.web.webapp.asset_paths import APP_ROOT
from bot.services.help_starters import help_starters
from config.document_help import (
    HelpTopicLayout,
    add_help_starters,
    save_help_layout,
    set_help_article_enabled,
)
from config.document_help_file import (
    HELP_ICON_PATTERN,
    HELP_TOPIC_ID_PATTERN,
    MAX_HELP_ARTICLES,
    MAX_HELP_TOPIC_TITLE_LENGTH,
    MAX_HELP_TOPICS,
    normalize_help_topic,
)
from config.document_storage import MAX_DOCUMENT_SLUG_LENGTH
from config.documents import DocumentConflictError, DocumentError

from .auth import _require_admin_user_id
from .common import _error, _ok
from .documents import (
    AdminDocumentOut,
    AdminDocumentsOut,
    AdminHelpPlacementOut,
    AdminHelpTopicOut,
    HelpLinkOut,
    documents_payload,
    invalidate_webapp_settings_cache,
    storage_error,
)


class AdminHelpTopicBody(HttpBodyModel):
    id: str = Field(pattern=HELP_TOPIC_ID_PATTERN)
    title: str = Field(min_length=1, max_length=MAX_HELP_TOPIC_TITLE_LENGTH)
    icon: str = Field(pattern=HELP_ICON_PATTERN)
    articles: list[str] = Field(default_factory=list, max_length=MAX_HELP_ARTICLES)


class AdminHelpLayoutBody(HttpBodyModel):
    """Every topic in order, each with the slugs of all its articles in order."""

    topics: list[AdminHelpTopicBody] = Field(max_length=MAX_HELP_TOPICS)
    # "help_revision" of the list the order was made from.
    revision: str = Field(max_length=64)


class AdminHelpArticleSwitchBody(HttpBodyModel):
    slug: str = Field(min_length=1, max_length=MAX_DOCUMENT_SLUG_LENGTH)
    enabled: StrictBool


class AdminHelpArticleSwitchOut(HttpResponseModel):
    slug: str
    enabled: bool


class AdminHelpStartersBody(HttpBodyModel):
    language: str = Field(min_length=2, max_length=16)


class AdminHelpStartersOut(AdminDocumentsOut):
    added: int


_DOCUMENT_MODELS = (HelpLinkOut, AdminHelpPlacementOut, AdminHelpTopicOut, AdminDocumentOut)

register_contract(
    "admin_help_layout_route",
    RouteContract(
        request_model=AdminHelpLayoutBody,
        response_schema=ok_envelope_for(AdminDocumentsOut),
        models=(AdminHelpTopicBody, AdminHelpLayoutBody, *_DOCUMENT_MODELS, AdminDocumentsOut),
    ),
)
register_contract(
    "admin_help_article_switch_route",
    RouteContract(
        request_model=AdminHelpArticleSwitchBody,
        response_schema=ok_envelope_for(AdminHelpArticleSwitchOut),
        models=(AdminHelpArticleSwitchBody, AdminHelpArticleSwitchOut),
    ),
)
register_contract(
    "admin_help_starters_route",
    RouteContract(
        request_model=AdminHelpStartersBody,
        response_schema=ok_envelope_for(AdminHelpStartersOut),
        models=(AdminHelpStartersBody, *_DOCUMENT_MODELS, AdminHelpStartersOut),
    ),
)


async def admin_help_layout_route(request: web.Request) -> web.Response:
    _require_admin_user_id(request)
    body = await parse_body_or_400(request, AdminHelpLayoutBody)
    try:
        save_help_layout(
            APP_ROOT,
            [
                HelpTopicLayout(
                    topic=normalize_help_topic(
                        topic_id=topic.id, title=topic.title, icon=topic.icon
                    ),
                    slugs=tuple(topic.articles),
                )
                for topic in body.topics
            ],
            body.revision,
        )
        payload = await documents_payload(request, APP_ROOT)
    except DocumentConflictError:
        return _error(409, "help_changed")
    except DocumentError as exc:
        return storage_error(exc)
    return _ok(payload.model_dump())


async def admin_help_article_switch_route(request: web.Request) -> web.Response:
    _require_admin_user_id(request)
    body = await parse_body_or_400(request, AdminHelpArticleSwitchBody)
    try:
        article = set_help_article_enabled(APP_ROOT, body.slug, body.enabled)
    except DocumentError as exc:
        return storage_error(exc)
    invalidate_webapp_settings_cache(request)
    return _ok(AdminHelpArticleSwitchOut(slug=article.slug, enabled=article.enabled).model_dump())


async def admin_help_starters_route(request: web.Request) -> web.Response:
    _require_admin_user_id(request)
    body = await parse_body_or_400(request, AdminHelpStartersBody)
    i18n = get_i18n(request)
    if i18n is None:
        return _error(503, "i18n_unavailable")
    try:
        added = add_help_starters(APP_ROOT, help_starters(i18n, body.language))
        payload = await documents_payload(request, APP_ROOT)
    except DocumentError as exc:
        return storage_error(exc)
    return _ok(AdminHelpStartersOut(**payload.model_dump(), added=added).model_dump())
