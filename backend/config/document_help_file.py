"""The help built from public documents: its model and its own index file.

``help.json`` lies next to the document index instead of inside it on purpose. An
older release rewrites ``index.json`` with the fields it knows, so anything added
there would be lost by one edit after a rollback; a file it has never heard of is
left alone, and the documents themselves stay exactly as readable as before.

An entry whose document is gone (renamed or deleted by such an older release) is not
an error: readers skip it and the next change drops it.
"""

from __future__ import annotations

import hashlib
import json
import re
from contextlib import suppress
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Literal, get_args

from .document_storage import (
    DocumentError,
    DocumentStorageError,
    assert_storage_directories,
    atomic_write,
    documents_root,
    normalize_document_slug,
)
from .link_targets import normalize_button_link

HELP_INDEX_NAME = "help.json"
HELP_INDEX_VERSION = 1
MAX_HELP_TOPICS = 30
MAX_HELP_ARTICLES = 100
MAX_HELP_TOPIC_ID_LENGTH = 48
MAX_HELP_TOPIC_TITLE_LENGTH = 80
MAX_HELP_ICON_LENGTH = 48
MAX_HELP_LINK_LABEL_LENGTH = 64
MAX_HELP_LINK_URL_LENGTH = 2048
DEFAULT_HELP_ICON = "CircleQuestionMark"

HelpAction = Literal["none", "install", "renew", "traffic", "devices", "payments", "link"]
HELP_ACTIONS: tuple[HelpAction, ...] = get_args(HelpAction)

HELP_TOPIC_ID_PATTERN = r"^[a-z0-9][a-z0-9-]{0,47}$"
HELP_ICON_PATTERN = r"^[A-Z][A-Za-z0-9]{0,47}$"
_TOPIC_ID_RE = re.compile(HELP_TOPIC_ID_PATTERN)
_ICON_RE = re.compile(HELP_ICON_PATTERN)
_TELEGRAM_APP_LINK_RE = re.compile(r"^tg://[A-Za-z][A-Za-z0-9_-]*/?(?:[?#][^\s\x00-\x1f\x7f]*)?$")


@dataclass(frozen=True)
class HelpTopic:
    id: str
    title: str
    icon: str = DEFAULT_HELP_ICON


@dataclass(frozen=True)
class HelpLink:
    """The owner's own button: its words and the address it opens."""

    label: str
    url: str


@dataclass(frozen=True)
class HelpArticle:
    """The place of one document in the help."""

    slug: str
    topic: str
    action: HelpAction = "none"
    enabled: bool = False
    # Only with the action "link", and always with it.
    link: HelpLink | None = None


@dataclass(frozen=True)
class HelpIndex:
    """Topics and articles in the order the customer sees them."""

    topics: tuple[HelpTopic, ...] = ()
    articles: tuple[HelpArticle, ...] = ()

    def article(self, slug: str) -> HelpArticle | None:
        return next((item for item in self.articles if item.slug == slug), None)

    def in_topic(self, topic_id: str) -> tuple[HelpArticle, ...]:
        return tuple(item for item in self.articles if item.topic == topic_id)

    def with_article(self, article: HelpArticle, *, previous_slug: str | None = None) -> HelpIndex:
        """Put an article in: where it was within its topic, or last in a new one."""

        slug = previous_slug or article.slug
        current = self.article(slug)
        if current is not None and current.topic == article.topic:
            articles = tuple(article if item.slug == slug else item for item in self.articles)
        else:
            articles = (*(item for item in self.articles if item.slug != slug), article)
        return replace(self, articles=articles)

    def renamed(self, slug: str, new_slug: str) -> HelpIndex:
        return replace(
            self,
            articles=tuple(
                replace(item, slug=new_slug) if item.slug == slug else item
                for item in self.articles
                # A leftover of a deleted document must not claim the name twice.
                if item.slug != new_slug or slug == new_slug
            ),
        )

    def with_topic(self, topic: HelpTopic) -> tuple[HelpIndex, str]:
        """Add a topic last and return its id; one of the same name is used as it is.

        Somebody else may have taken the id in the meantime, so it is only a wish.
        """

        named = topic.title.casefold()
        taken = {item.id for item in self.topics}
        for item in self.topics:
            if item.title.casefold() == named:
                return self, item.id
        topic_id, suffix = topic.id, 2
        while topic_id in taken:
            topic_id = f"{topic.id[: MAX_HELP_TOPIC_ID_LENGTH - 4]}-{suffix}"
            suffix += 1
        return replace(self, topics=(*self.topics, replace(topic, id=topic_id))), topic_id

    def only(self, slugs: set[str]) -> HelpIndex:
        return replace(self, articles=tuple(item for item in self.articles if item.slug in slugs))

    @property
    def revision(self) -> str:
        """Changes with the topics and with the place of any article, not with its switch."""

        content = [
            [[topic.id, topic.title, topic.icon] for topic in self.topics],
            [[article.slug, article.topic] for article in self.articles],
        ]
        return hashlib.sha256(json.dumps(content).encode("utf-8")).hexdigest()[:32]

    def without(self, slug: str) -> HelpIndex:
        return replace(self, articles=tuple(item for item in self.articles if item.slug != slug))


def normalize_help_topic(*, topic_id: object, title: object, icon: object) -> HelpTopic:
    normalized_id = str(topic_id or "").strip()
    normalized_title = " ".join(str(title or "").split())
    normalized_icon = str(icon or "").strip() or DEFAULT_HELP_ICON
    if not _TOPIC_ID_RE.fullmatch(normalized_id):
        raise DocumentError("help topic id is invalid")
    if not normalized_title or len(normalized_title) > MAX_HELP_TOPIC_TITLE_LENGTH:
        raise DocumentError("help topic title is invalid")
    if not _ICON_RE.fullmatch(normalized_icon):
        raise DocumentError("help topic icon is invalid")
    return HelpTopic(id=normalized_id, title=normalized_title, icon=normalized_icon)


def normalize_help_link(*, label: object, url: object) -> HelpLink:
    """Accept https:// and tg:// only; a Telegram shortcut becomes its https address."""

    normalized_label = " ".join(str(label or "").split())
    if not normalized_label or len(normalized_label) > MAX_HELP_LINK_LABEL_LENGTH:
        raise DocumentError("help link label is invalid")
    raw = str(url or "").strip()
    if len(raw) <= MAX_HELP_LINK_URL_LENGTH and _TELEGRAM_APP_LINK_RE.fullmatch(raw):
        return HelpLink(label=normalized_label, url=raw)
    normalized_url = normalize_button_link(raw)
    if normalized_url is None or not normalized_url.startswith("https://"):
        raise DocumentError("help link address is invalid")
    return HelpLink(label=normalized_label, url=normalized_url)


def _stored_button(item: dict[str, object]) -> tuple[HelpAction, HelpLink | None]:
    """An action a newer release added or a spoiled link is no button, not a broken file."""

    action: HelpAction = next(
        (action for action in HELP_ACTIONS if item.get("action") == action), "none"
    )
    if action != "link":
        return action, None
    raw = item.get("link")
    if isinstance(raw, dict):
        with suppress(DocumentError):
            return action, normalize_help_link(label=raw.get("label"), url=raw.get("url"))
    return "none", None


def _stored_article(item: dict[str, object]) -> HelpArticle:
    action, link = _stored_button(item)
    return HelpArticle(
        slug=normalize_document_slug(item["slug"]),
        topic=str(item["topic"]),
        action=action,
        enabled=item.get("enabled") is True,
        link=link,
    )


def _article_record(article: HelpArticle) -> dict[str, object]:
    record: dict[str, object] = {
        "slug": article.slug,
        "topic": article.topic,
        "action": article.action,
        "enabled": article.enabled,
    }
    if article.link is not None:
        record["link"] = {"label": article.link.label, "url": article.link.url}
    return record


def validate_help_index(index: HelpIndex) -> HelpIndex:
    """Reject an index that names a topic twice or places an article nowhere."""

    topic_ids = {topic.id for topic in index.topics}
    if len(topic_ids) != len(index.topics) or len(index.topics) > MAX_HELP_TOPICS:
        raise DocumentError("help topics are invalid")
    slugs = {article.slug for article in index.articles}
    if len(slugs) != len(index.articles) or len(index.articles) > MAX_HELP_ARTICLES:
        raise DocumentError("help articles are invalid")
    if any(article.topic not in topic_ids for article in index.articles):
        raise DocumentError("help article has an unknown topic")
    if any((article.action == "link") != (article.link is not None) for article in index.articles):
        raise DocumentError("help article has a wrong button")
    return index


def _help_path(app_root: Path) -> Path:
    path = documents_root(app_root) / HELP_INDEX_NAME
    if path.is_symlink() or (path.exists() and not path.is_file()):
        raise DocumentStorageError("help index is unsafe")
    return path


def read_help_index(app_root: Path) -> HelpIndex:
    """Read the stored help; a storage error never says anything about documents."""

    assert_storage_directories(app_root)
    path = _help_path(app_root)
    if not path.exists():
        return HelpIndex()
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise DocumentStorageError("help index is unreadable") from exc
    if not isinstance(raw, dict) or raw.get("version") != HELP_INDEX_VERSION:
        raise DocumentStorageError("help index has an unsupported version")
    raw_topics, raw_articles = raw.get("topics"), raw.get("articles")
    if not isinstance(raw_topics, list) or not isinstance(raw_articles, list):
        raise DocumentStorageError("help index is malformed")
    try:
        return validate_help_index(
            HelpIndex(
                topics=tuple(
                    normalize_help_topic(
                        topic_id=item["id"], title=item["title"], icon=item.get("icon")
                    )
                    for item in raw_topics
                ),
                articles=tuple(_stored_article(item) for item in raw_articles),
            )
        )
    except (DocumentError, AttributeError, KeyError, TypeError) as exc:
        raise DocumentStorageError("help index is malformed") from exc


def write_help_index(app_root: Path, index: HelpIndex) -> None:
    """Replace the stored help atomically; the caller holds the document lock."""

    validate_help_index(index)
    payload = {
        "version": HELP_INDEX_VERSION,
        "topics": [
            {"id": topic.id, "title": topic.title, "icon": topic.icon} for topic in index.topics
        ],
        "articles": [_article_record(article) for article in index.articles],
    }
    atomic_write(
        _help_path(app_root),
        (json.dumps(payload, ensure_ascii=False, indent=2) + "\n").encode("utf-8"),
    )
