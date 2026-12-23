"""Reading and changing the help that is built from public documents.

Every operation takes the document lock once and works on both indexes under it.
"""

from __future__ import annotations

from collections.abc import Sequence
from contextlib import suppress
from dataclasses import dataclass, replace
from pathlib import Path

from . import documents
from .document_help_file import (
    HelpAction,
    HelpArticle,
    HelpIndex,
    HelpTopic,
    read_help_index,
    write_help_index,
)
from .document_storage import (
    DocumentConflictError,
    DocumentError,
    DocumentNotFoundError,
    DocumentTextRequiredError,
    locked_storage,
    normalize_document_slug,
)
from .documents import Document


@dataclass(frozen=True)
class HelpEntry:
    article: HelpArticle
    document: Document


@dataclass(frozen=True)
class HelpContents:
    topics: tuple[HelpTopic, ...]
    entries: tuple[HelpEntry, ...]
    # What an order made from these contents names to prove that it is not outdated.
    revision: str = ""


@dataclass(frozen=True)
class HelpTopicLayout:
    topic: HelpTopic
    slugs: tuple[str, ...]


@dataclass(frozen=True)
class HelpStarter:
    """A ready article an administrator can add and then edit like any other."""

    topic: HelpTopic
    slug: str
    title: str
    markdown: str
    action: HelpAction = "none"


def _stored_help(app_root: Path) -> HelpIndex:
    """The help without leftovers of deleted documents.

    A document whose body is damaged or missing is not a leftover: it keeps its place
    until the body is restored.
    """

    return read_help_index(app_root).only(
        {
            metadata.slug
            for metadata in documents.read_document_metadata(app_root)
            if metadata.role == "none"
        }
    )


def load_help(app_root: Path) -> HelpContents:
    """Return topics and articles whose documents exist, in the stored order."""

    with locked_storage(app_root):
        by_slug = {document.slug: document for document in documents.read_documents(app_root)}
        index = _stored_help(app_root)
    return HelpContents(
        topics=index.topics,
        entries=tuple(
            HelpEntry(article=article, document=by_slug[article.slug])
            for article in index.articles
            if article.slug in by_slug
        ),
        revision=index.revision,
    )


def published_help(app_root: Path, *, slug: str | None = None) -> HelpContents:
    """The help as customers see it: switched on, written, and without empty topics."""

    with locked_storage(app_root):
        index = read_help_index(app_root)
        visible = {
            article.slug
            for article in index.articles
            if article.enabled and (slug is None or article.slug == slug)
        }
        if not visible:
            return HelpContents(topics=(), entries=())
        by_slug = {
            document.slug: document
            for document in documents.read_documents(
                app_root, bootstrap_legacy=False, slugs=visible
            )
            if document.role == "none" and document.markdown.strip()
        }
    entries = tuple(
        HelpEntry(article=article, document=by_slug[article.slug])
        for article in index.articles
        if article.slug in by_slug
    )
    used = {entry.article.topic for entry in entries}
    return HelpContents(
        topics=tuple(topic for topic in index.topics if topic.id in used), entries=entries
    )


def published_help_article(app_root: Path, slug: object) -> Document | None:
    """The document of an article customers can open now, or ``None``."""

    try:
        normalized = normalize_document_slug(slug)
    except DocumentError:
        return None
    entries = published_help(app_root, slug=normalized).entries
    return entries[0].document if entries else None


def help_article_title(app_root: Path, slug: object) -> str | None:
    """The title behind the slug a ticket keeps, whether the article is shown or not."""

    with suppress(DocumentError), locked_storage(app_root):
        normalized = normalize_document_slug(slug)
        return next(
            (
                metadata.title
                for metadata in documents.read_document_metadata(app_root)
                if metadata.slug == normalized
            ),
            None,
        )
    return None


def help_is_enabled(app_root: Path) -> bool:
    """Cheap answer for the start payload: is any article switched on.

    The index is replaced atomically, so one small read needs no lock.
    """

    with suppress(DocumentError):
        return any(article.enabled for article in read_help_index(app_root).articles)
    return False


def save_help_layout(app_root: Path, layout: Sequence[HelpTopicLayout], revision: str) -> HelpIndex:
    """Store topics and the place of every article.

    ``revision`` is the one of the list the layout was made from: another means that
    somebody has changed a topic or a place since. The layout names each article of the
    list exactly once. An article whose document cannot be read is not in the list; it
    stays in its topic, at the end, as long as the topic does.
    """

    with locked_storage(app_root):
        readable = {document.slug for document in documents.read_documents(app_root)}
        stored = _stored_help(app_root)
        if stored.revision != revision:
            raise DocumentConflictError("help layout is made from an outdated list")
        current = {article.slug: article for article in stored.articles}
        placed = [slug for item in layout for slug in item.slugs]
        if len(placed) != len(set(placed)) or set(placed) != current.keys() & readable:
            raise DocumentConflictError("help layout does not match the stored articles")
        topic_ids = {item.topic.id for item in layout}
        index = HelpIndex(
            topics=tuple(item.topic for item in layout),
            articles=(
                *(
                    replace(current[slug], topic=item.topic.id)
                    for item in layout
                    for slug in item.slugs
                ),
                *(
                    article
                    for article in stored.articles
                    if article.slug not in readable and article.topic in topic_ids
                ),
            ),
        )
        write_help_index(app_root, index)
        return index


def set_help_article_enabled(app_root: Path, slug: object, enabled: bool) -> HelpArticle:
    normalized = normalize_document_slug(slug)
    with locked_storage(app_root):
        texts = {
            document.slug: document.markdown for document in documents.read_documents(app_root)
        }
        index = _stored_help(app_root)
        current = index.article(normalized)
        if current is None or normalized not in texts:
            raise DocumentNotFoundError("document is not in the help")
        if enabled and not texts[normalized].strip():
            raise DocumentTextRequiredError("a shown article needs a text")
        article = replace(current, enabled=enabled)
        if article != current:
            write_help_index(app_root, index.with_article(article))
        return article


def add_help_starters(app_root: Path, starters: Sequence[HelpStarter]) -> int:
    """Add the missing ready articles switched off; return how many were added.

    An article is taken for present when its address or its title is already used.
    """

    with locked_storage(app_root):
        existing = documents.read_document_metadata(app_root)
        slugs = {metadata.slug for metadata in existing}
        titles = {metadata.title.casefold() for metadata in existing}
        missing = [
            starter
            for starter in starters
            if starter.slug not in slugs and starter.title.casefold() not in titles
        ]
        if not missing:
            return 0
        index = _stored_help(app_root)
        topics = {topic.id: topic for topic in index.topics}
        for starter in missing:
            topics.setdefault(starter.topic.id, starter.topic)
        documents.add_documents(
            app_root,
            [
                (
                    documents.normalize_document_metadata(title=starter.title, slug=starter.slug),
                    starter.markdown,
                )
                for starter in missing
            ],
            HelpIndex(
                topics=tuple(topics.values()),
                articles=(
                    *index.articles,
                    *(
                        HelpArticle(
                            slug=starter.slug, topic=starter.topic.id, action=starter.action
                        )
                        for starter in missing
                    ),
                ),
            ),
        )
        return len(missing)
