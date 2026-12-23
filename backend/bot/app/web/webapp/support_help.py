"""Public help inside the support section, built from the managed documents."""

from __future__ import annotations

import asyncio
import re

from aiohttp import web
from pydantic import Field

from bot.app.web.context import get_session_factory, get_settings
from bot.app.web.http_contracts import HttpBodyModel, HttpResponseModel
from bot.app.web.route_contracts import RouteContract, ok_envelope_for
from config.document_help import HelpEntry, published_help, published_help_article
from config.document_help_file import HelpAction
from config.document_storage import MAX_DOCUMENT_SLUG_LENGTH
from config.documents import DocumentError
from db.dal import support_help_dal, user_dal

from .asset_paths import APP_ROOT
from .common import _json_error, _parse_model_payload, _require_user_id
from .contract_schemas import user_contract
from .response_helpers import json_response

# Enough for any real answer; a long legal text must not weigh the whole help down.
MAX_SEARCH_TEXT_LENGTH = 4000

# Cleaned at most: marks and addresses take room, the rest could not get into the answer.
_MAX_CLEANED_LENGTH = 4 * MAX_SEARCH_TEXT_LENGTH

# The route is public and the text is up to 512 KB, so no pattern may read the same
# characters again from every start: the marks of a line stay within the line, a bracket
# ends at the next one, an address is bounded, and a run of underscores is tried from its
# beginning only.
_FENCE_RE = re.compile(r"^[ \t]*(?:```|~~~).*$", re.MULTILINE)
_IMAGE_RE = re.compile(r"!\[([^\[\]\n]{0,1000})\]\([^)\n]{0,2048}\)")
_LINK_RE = re.compile(r"\[([^\[\]\n]{0,1000})\]\([^)\n]{0,2048}\)")
_LINE_MARK_RE = re.compile(
    r"^[ \t]*(?:#{1,6}(?:[ \t]+|$)|>[ \t]?|[-*+](?:[ \t]+|$)|\d{1,9}[.)](?:[ \t]+|$))+",
    re.MULTILINE,
)
_TABLE_RULE_RE = re.compile(r"^[ \t|:-]+$", re.MULTILINE)
_EMPHASIS_RE = re.compile(r"[*`~\\]+|(?<!\w)_+|(?<!_)_+(?!\w)")


class PublicHelpTopicOut(HttpResponseModel):
    id: str
    title: str
    icon: str


class PublicHelpLinkOut(HttpResponseModel):
    label: str
    url: str


class PublicHelpArticleOut(HttpResponseModel):
    slug: str
    title: str
    topic: str
    action: HelpAction
    link: PublicHelpLinkOut | None
    text: str

    @classmethod
    def from_entry(cls, entry: HelpEntry) -> PublicHelpArticleOut:
        link = entry.article.link
        return cls(
            slug=entry.document.slug,
            title=entry.document.title,
            topic=entry.article.topic,
            action=entry.article.action,
            link=PublicHelpLinkOut(label=link.label, url=link.url) if link else None,
            text=markdown_plain_text(entry.document.markdown),
        )


class PublicHelpOut(HttpResponseModel):
    topics: list[PublicHelpTopicOut]
    articles: list[PublicHelpArticleOut]


class HelpArticleHelpedPayload(HttpBodyModel):
    slug: str = Field(min_length=1, max_length=MAX_DOCUMENT_SLUG_LENGTH)


SUPPORT_HELP_ROUTE_CONTRACTS: dict[str, RouteContract] = {
    "support_help_route": RouteContract(
        response_schema=ok_envelope_for(PublicHelpOut),
        models=(PublicHelpTopicOut, PublicHelpLinkOut, PublicHelpArticleOut, PublicHelpOut),
    ),
    "support_help_vote_route": user_contract(
        request_model=HelpArticleHelpedPayload,
        response_schema=ok_envelope_for(),
        models=(HelpArticleHelpedPayload,),
    ),
}


def markdown_plain_text(markdown: str, limit: int = MAX_SEARCH_TEXT_LENGTH) -> str:
    """Words of a Markdown text for the search, without its marks, in one line."""

    text = _FENCE_RE.sub(" ", markdown[:_MAX_CLEANED_LENGTH])
    text = _LINK_RE.sub(r"\1", _IMAGE_RE.sub(r"\1", text))
    text = _TABLE_RULE_RE.sub(" ", _LINE_MARK_RE.sub("", text))
    text = " ".join(_EMPHASIS_RE.sub("", text).replace("|", " ").split())
    if len(text) <= limit:
        return text
    return text[:limit].rsplit(" ", 1)[0]


def _public_help() -> PublicHelpOut:
    contents = published_help(APP_ROOT)
    return PublicHelpOut(
        topics=[
            PublicHelpTopicOut(id=topic.id, title=topic.title, icon=topic.icon)
            for topic in contents.topics
        ],
        articles=[PublicHelpArticleOut.from_entry(entry) for entry in contents.entries],
    )


async def support_help_route(_: web.Request) -> web.Response:
    try:
        payload = await asyncio.to_thread(_public_help)
    except DocumentError:
        return json_response({"ok": False, "error": "help_unavailable"}, status=503)
    response = json_response({"ok": True, **payload.model_dump(mode="json")})
    response.headers["Cache-Control"] = "no-store"
    return response


async def support_help_vote_route(request: web.Request) -> web.Response:
    """Count a customer an article helped, once however often the button is pressed."""

    user_id = _require_user_id(request)
    payload = await _parse_model_payload(request, HelpArticleHelpedPayload)
    try:
        article = await asyncio.to_thread(published_help_article, APP_ROOT, payload.slug)
    except DocumentError:
        return json_response({"ok": False, "error": "help_unavailable"}, status=503)
    if article is None:
        return _json_error(404, "not_found", "Article not found")
    async with get_session_factory(request)() as session:
        user = await user_dal.get_user_by_id(session, user_id)
        if not user or user.is_banned or not get_settings(request).support_settings.tickets_enabled:
            return _json_error(403, "ticket_forbidden", "Support ticket action is forbidden")
        await support_help_dal.mark_article_helped(session, article.slug, user_id)
        await session.commit()
    return json_response({"ok": True})
