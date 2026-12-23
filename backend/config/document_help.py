"""Reading and changing the help that is built from public documents.

Every operation takes the document lock once and works on both indexes under it.
"""

from __future__ import annotations

from collections.abc import Sequence
from contextlib import suppress
from dataclasses import dataclass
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


def _known(index: HelpIndex, slugs: set[str]) -> HelpIndex:
    return HelpIndex(
        topics=index.topics,
        articles=tuple(article for article in index.articles if article.slug in slugs),
    )


def load_help(app_root: Path) -> HelpContents:
    """Return topics and articles whose documents exist, in the stored order."""

    with locked_storage(app_root):
        by_slug = {document.slug: document for document in documents.read_documents(app_root)}
        index = _known(read_help_index(app_root), set(by_slug))
    return HelpContents(
        topics=index.topics,
        entries=tuple(
            HelpEntry(article=article, document=by_slug[article.slug]) for article in index.articles
        ),
    )


def published_help(app_root: Path) -> HelpContents:
    """The help as customers see it: switched on, written, and without empty topics."""

    contents = load_help(app_root)
    entries = tuple(
        entry
        for entry in contents.entries
        if entry.article.enabled and entry.document.markdown.strip()
    )
    used = {entry.article.topic for entry in entries}
    return HelpContents(
        topics=tuple(topic for topic in contents.topics if topic.id in used), entries=entries
    )


def published_help_article(app_root: Path, slug: object) -> Document | None:
    """The document of an article customers can open now, or ``None``."""

    try:
        normalized = normalize_document_slug(slug)
    except DocumentError:
        return None
    return next(
        (
            entry.document
            for entry in published_help(app_root).entries
            if entry.document.slug == normalized
        ),
        None,
    )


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


def save_help_layout(app_root: Path, layout: Sequence[HelpTopicLayout]) -> HelpIndex:
    """Store topics and the place of every article.

    The layout names each article exactly once. An article it misses or invents means it
    was made from an outdated list, or drops a topic that still has articles.
    """

    with locked_storage(app_root):
        slugs = {document.slug for document in documents.read_documents(app_root)}
        current = {article.slug: article for article in read_help_index(app_root).articles}
        placed = [slug for item in layout for slug in item.slugs]
        expected = {slug for slug in current if slug in slugs}
        if len(placed) != len(set(placed)) or set(placed) != expected:
            raise DocumentConflictError("help layout does not match the stored articles")
        index = HelpIndex(
            topics=tuple(item.topic for item in layout),
            articles=tuple(
                HelpArticle(
                    slug=slug,
                    topic=item.topic.id,
                    action=current[slug].action,
                    enabled=current[slug].enabled,
                )
                for item in layout
                for slug in item.slugs
            ),
        )
        write_help_index(app_root, index)
        return index


def set_help_article_enabled(app_root: Path, slug: object, enabled: bool) -> HelpArticle:
    normalized = normalize_document_slug(slug)
    with locked_storage(app_root):
        slugs = {document.slug for document in documents.read_documents(app_root)}
        index = _known(read_help_index(app_root), slugs)
        current = index.article(normalized)
        if current is None:
            raise DocumentNotFoundError("document is not in the help")
        article = HelpArticle(
            slug=current.slug, topic=current.topic, action=current.action, enabled=enabled
        )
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
        index = _known(read_help_index(app_root), slugs)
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
