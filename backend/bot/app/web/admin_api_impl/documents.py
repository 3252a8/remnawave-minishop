"""Admin API for versioned public Markdown documents."""

from __future__ import annotations

import logging
from collections.abc import Mapping
from pathlib import Path
from typing import NamedTuple

from aiohttp import web
from pydantic import Field, StrictBool, field_validator
from sqlalchemy.exc import SQLAlchemyError

from bot.app.web.context import get_session_factory
from bot.app.web.http_contracts import HttpBodyModel, HttpResponseModel
from bot.app.web.request_parsing import parse_body_or_400
from bot.app.web.route_contracts import RouteContract, ok_envelope_for, register_contract
from bot.app.web.webapp.asset_paths import APP_ROOT
from config.document_help import load_help
from config.document_help_file import (
    HELP_ICON_PATTERN,
    HELP_TOPIC_ID_PATTERN,
    MAX_HELP_LINK_LABEL_LENGTH,
    MAX_HELP_LINK_URL_LENGTH,
    MAX_HELP_TOPIC_TITLE_LENGTH,
    HelpAction,
    HelpArticle,
    HelpLink,
    HelpTopic,
    normalize_help_link,
    normalize_help_topic,
)
from config.document_storage import (
    MAX_DOCUMENT_SLUG_LENGTH,
    DocumentTextRequiredError,
    normalize_document_slug,
)
from config.documents import (
    MAX_DOCUMENT_BYTES,
    Document,
    DocumentConflictError,
    DocumentError,
    DocumentMetadata,
    DocumentNotFoundError,
    DocumentRole,
    DocumentStorageError,
    HelpPlacement,
    create_document,
    delete_document,
    get_document,
    list_documents,
    normalize_document_metadata,
    update_document,
)
from db.dal import support_help_dal
from db.dal.support_help_dal import HelpArticleCounts

from .auth import _require_admin_user_id
from .common import _error, _ok

logger = logging.getLogger(__name__)


class HelpLinkError(DocumentError):
    """The owner's own button has no words or an address customers must not open."""


class AdminHelpLinkBody(HttpBodyModel):
    label: str = Field(min_length=1, max_length=MAX_HELP_LINK_LABEL_LENGTH)
    url: str = Field(min_length=1, max_length=MAX_HELP_LINK_URL_LENGTH)


class AdminHelpNewTopicBody(HttpBodyModel):
    title: str = Field(min_length=1, max_length=MAX_HELP_TOPIC_TITLE_LENGTH)
    icon: str = Field(pattern=HELP_ICON_PATTERN)


class AdminHelpPlacementBody(HttpBodyModel):
    topic: str = Field(pattern=HELP_TOPIC_ID_PATTERN)
    # Creates the topic together with the article. "topic" is then the id it gets unless
    # that is taken; a topic of the same name is used instead of a second one.
    new_topic: AdminHelpNewTopicBody | None = Field(default_factory=lambda: None)
    action: HelpAction = "none"
    enabled: StrictBool = False
    # Read only with the action "link".
    link: AdminHelpLinkBody | None = Field(default_factory=lambda: None)


class AdminDocumentBody(HttpBodyModel):
    title: str = Field(min_length=1, max_length=160)
    markdown: str = ""
    role: DocumentRole = "none"
    show_in_settings: StrictBool = False
    show_in_sidebar: StrictBool = False
    group_title: str | None = Field(default=None, max_length=120)
    sort_order: int = Field(default=0, ge=-100_000, le=100_000)
    # Absent leaves the document's place in the help alone, so a client that knows
    # nothing about the help cannot take an article out of it; null takes it out.
    help: AdminHelpPlacementBody | None = Field(default_factory=lambda: None)

    @field_validator("markdown")
    @classmethod
    def _validate_markdown_size(cls, value: str) -> str:
        if len(value.encode("utf-8")) > MAX_DOCUMENT_BYTES:
            raise ValueError("document markdown is too large")
        return value


class AdminDocumentCreateBody(AdminDocumentBody):
    slug: str = Field(min_length=1, max_length=MAX_DOCUMENT_SLUG_LENGTH)


class AdminDocumentUpdateBody(AdminDocumentBody):
    slug: str = Field(min_length=1, max_length=MAX_DOCUMENT_SLUG_LENGTH)


class AdminHelpTopicOut(HttpResponseModel):
    id: str
    title: str
    icon: str

    @classmethod
    def from_topic(cls, topic: HelpTopic) -> AdminHelpTopicOut:
        return cls(id=topic.id, title=topic.title, icon=topic.icon)


class HelpLinkOut(HttpResponseModel):
    label: str
    url: str

    @classmethod
    def from_link(cls, link: HelpLink | None) -> HelpLinkOut | None:
        return cls(label=link.label, url=link.url) if link else None


class AdminHelpPlacementOut(HttpResponseModel):
    topic: str
    action: HelpAction
    link: HelpLinkOut | None
    enabled: bool
    position: int
    # Customers who pressed "It helped" and who wrote to support from the article.
    helped: int
    wrote: int

    @classmethod
    def from_article(
        cls, article: HelpArticle, position: int, counts: HelpArticleCounts
    ) -> AdminHelpPlacementOut:
        return cls(
            topic=article.topic,
            action=article.action,
            link=HelpLinkOut.from_link(article.link),
            enabled=article.enabled,
            position=position,
            helped=counts.helped,
            wrote=counts.wrote,
        )


class AdminDocumentOut(HttpResponseModel):
    title: str
    slug: str
    markdown: str
    role: DocumentRole
    show_in_settings: bool
    show_in_sidebar: bool
    group_title: str | None
    sort_order: int
    help: AdminHelpPlacementOut | None

    @classmethod
    def from_document(
        cls, document: Document, help_placement: AdminHelpPlacementOut | None = None
    ) -> AdminDocumentOut:
        return cls(
            title=document.title,
            slug=document.slug,
            markdown=document.markdown,
            role=document.role,
            show_in_settings=document.show_in_settings,
            show_in_sidebar=document.show_in_sidebar,
            group_title=document.group_title,
            sort_order=document.sort_order,
            help=help_placement,
        )


class AdminDocumentsOut(HttpResponseModel):
    documents: list[AdminDocumentOut]
    help_topics: list[AdminHelpTopicOut]
    # Sent back with a new order of the help; empty while the help cannot be read.
    help_revision: str


class _HelpOverview(NamedTuple):
    topics: list[AdminHelpTopicOut]
    placements: dict[str, AdminHelpPlacementOut]
    revision: str


async def _help_counts(
    request: web.Request, slug: str | None = None
) -> dict[str, HelpArticleCounts]:
    """The answers of customers; documents stay manageable when they cannot be read."""

    try:
        async with get_session_factory(request)() as session:
            return await support_help_dal.help_article_counts(session, slug)
    except SQLAlchemyError:
        logger.exception("The answers to help articles cannot be read; none are shown.")
        return {}


def _help_overview(app_root: Path, counts: Mapping[str, HelpArticleCounts]) -> _HelpOverview:
    """Topics and placements; documents stay manageable when the help cannot be read."""

    try:
        contents = load_help(app_root)
    except DocumentStorageError:
        logger.exception("The help index cannot be read; documents are shown without it.")
        return _HelpOverview([], {}, "")
    return _HelpOverview(
        topics=[AdminHelpTopicOut.from_topic(topic) for topic in contents.topics],
        placements={
            entry.document.slug: AdminHelpPlacementOut.from_article(
                entry.article, position, counts.get(entry.document.slug, HelpArticleCounts())
            )
            for position, entry in enumerate(contents.entries)
        },
        revision=contents.revision,
    )


async def documents_payload(request: web.Request, app_root: Path) -> AdminDocumentsOut:
    documents = list_documents(app_root)
    overview = _help_overview(app_root, await _help_counts(request))
    return AdminDocumentsOut(
        documents=[
            AdminDocumentOut.from_document(item, overview.placements.get(item.slug))
            for item in documents
        ],
        help_topics=overview.topics,
        help_revision=overview.revision,
    )


async def _document_out(
    request: web.Request, app_root: Path, document: Document
) -> AdminDocumentOut:
    counts = await _help_counts(request, document.slug)
    return AdminDocumentOut.from_document(
        document, _help_overview(app_root, counts).placements.get(document.slug)
    )


def _placement(body: AdminDocumentBody, slug: str) -> HelpPlacement | None:
    if "help" not in body.model_fields_set:
        return None
    if body.help is None:
        return HelpPlacement(article=None)
    link = None
    if body.help.action == "link":
        if body.help.link is None:
            raise HelpLinkError("the button needs a link")
        try:
            link = normalize_help_link(label=body.help.link.label, url=body.help.link.url)
        except DocumentError as exc:
            raise HelpLinkError(str(exc)) from exc
    new_topic = None
    if body.help.new_topic is not None:
        new_topic = normalize_help_topic(
            topic_id=body.help.topic,
            title=body.help.new_topic.title,
            icon=body.help.new_topic.icon,
        )
    return HelpPlacement(
        article=HelpArticle(
            slug=slug,
            topic=body.help.topic,
            action=body.help.action,
            enabled=body.help.enabled,
            link=link,
        ),
        new_topic=new_topic,
    )


def _metadata(body: AdminDocumentBody, slug: str) -> DocumentMetadata:
    return normalize_document_metadata(
        title=body.title,
        slug=slug,
        role=body.role,
        show_in_settings=body.show_in_settings,
        show_in_sidebar=body.show_in_sidebar,
        group_title=body.group_title,
        sort_order=body.sort_order,
    )


def invalidate_webapp_settings_cache(request: web.Request) -> None:
    cache = request.app.get("webapp_settings_cache")
    if isinstance(cache, dict):
        cache["ts"] = 0.0
        cache["data"] = {}


def storage_error(error: DocumentError) -> web.Response:
    if isinstance(error, DocumentNotFoundError):
        return _error(404, "document_not_found")
    if isinstance(error, DocumentConflictError):
        return _error(409, "document_conflict")
    if isinstance(error, DocumentStorageError):
        return _error(500, "document_storage_failed")
    if isinstance(error, DocumentTextRequiredError):
        return _error(400, "help_text_required")
    if isinstance(error, HelpLinkError):
        return _error(400, "help_link_invalid")
    return _error(400, "invalid_document")


register_contract(
    "admin_documents_list_route",
    RouteContract(
        response_schema=ok_envelope_for(AdminDocumentsOut),
        models=(
            HelpLinkOut,
            AdminHelpPlacementOut,
            AdminHelpTopicOut,
            AdminDocumentOut,
            AdminDocumentsOut,
        ),
    ),
)
register_contract(
    "admin_document_create_route",
    RouteContract(
        request_model=AdminDocumentCreateBody,
        response_schema=ok_envelope_for(AdminDocumentOut),
        models=(
            AdminHelpLinkBody,
            AdminHelpNewTopicBody,
            AdminHelpPlacementBody,
            AdminDocumentCreateBody,
            HelpLinkOut,
            AdminHelpPlacementOut,
            AdminDocumentOut,
        ),
    ),
)
register_contract(
    "admin_document_get_route",
    RouteContract(
        response_schema=ok_envelope_for(AdminDocumentOut),
        models=(HelpLinkOut, AdminHelpPlacementOut, AdminDocumentOut),
    ),
)
register_contract(
    "admin_document_update_route",
    RouteContract(
        request_model=AdminDocumentUpdateBody,
        response_schema=ok_envelope_for(AdminDocumentOut),
        models=(
            AdminHelpLinkBody,
            AdminHelpNewTopicBody,
            AdminHelpPlacementBody,
            AdminDocumentUpdateBody,
            HelpLinkOut,
            AdminHelpPlacementOut,
            AdminDocumentOut,
        ),
    ),
)
register_contract(
    "admin_document_delete_route",
    RouteContract(response_schema=ok_envelope_for()),
)


async def _move_answers(request: web.Request, slug: str, new_slug: str) -> None:
    """Tickets and votes follow a document to its new address.

    Also outside the help: an article moved to the documents keeps them for its way back.
    """

    try:
        async with get_session_factory(request)() as session:
            await support_help_dal.rename_help_article(session, slug, new_slug)
            await session.commit()
    except SQLAlchemyError:
        logger.exception("Tickets and votes keep the old address of the renamed %s.", slug)


async def _forget_answers(request: web.Request, slug: str) -> None:
    try:
        async with get_session_factory(request)() as session:
            await support_help_dal.forget_article(session, slug)
            await session.commit()
    except SQLAlchemyError:
        logger.exception("The answers to the deleted article %s are left behind.", slug)


async def admin_documents_list_route(request: web.Request) -> web.Response:
    _require_admin_user_id(request)
    try:
        payload = await documents_payload(request, APP_ROOT)
    except DocumentError as exc:
        return storage_error(exc)
    return _ok(payload.model_dump())


async def admin_document_create_route(request: web.Request) -> web.Response:
    _require_admin_user_id(request)
    body = await parse_body_or_400(request, AdminDocumentCreateBody)
    try:
        metadata = _metadata(body, body.slug)
        document = create_document(
            APP_ROOT, metadata, body.markdown, placement=_placement(body, metadata.slug)
        )
    except DocumentError as exc:
        return storage_error(exc)
    invalidate_webapp_settings_cache(request)
    return _ok((await _document_out(request, APP_ROOT, document)).model_dump())


async def admin_document_get_route(request: web.Request) -> web.Response:
    _require_admin_user_id(request)
    try:
        document = get_document(APP_ROOT, request.match_info["slug"])
    except DocumentError as exc:
        return storage_error(exc)
    if document is None:
        return _error(404, "document_not_found")
    return _ok((await _document_out(request, APP_ROOT, document)).model_dump())


async def admin_document_update_route(request: web.Request) -> web.Response:
    _require_admin_user_id(request)
    body = await parse_body_or_400(request, AdminDocumentUpdateBody)
    slug = request.match_info["slug"]
    try:
        metadata = _metadata(body, body.slug)
        document = update_document(
            APP_ROOT, slug, metadata, body.markdown, placement=_placement(body, metadata.slug)
        )
    except DocumentError as exc:
        return storage_error(exc)
    previous_slug = normalize_document_slug(slug)
    if document.slug != previous_slug:
        await _move_answers(request, previous_slug, document.slug)
    invalidate_webapp_settings_cache(request)
    return _ok((await _document_out(request, APP_ROOT, document)).model_dump())


async def admin_document_delete_route(request: web.Request) -> web.Response:
    _require_admin_user_id(request)
    slug = request.match_info["slug"]
    try:
        delete_document(APP_ROOT, slug)
    except DocumentError as exc:
        return storage_error(exc)
    await _forget_answers(request, normalize_document_slug(slug))
    invalidate_webapp_settings_cache(request)
    return _ok({})
