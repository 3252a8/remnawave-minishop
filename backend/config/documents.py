"""Versioned file storage for public Markdown documents."""

from __future__ import annotations

import hashlib
import json
import logging
import re
from contextlib import suppress
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from typing import Literal

from .document_help_file import (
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
    DocumentStorageError,
    DocumentTextRequiredError,
    normalize_document_slug,
)
from .document_storage import assert_storage_directories as _assert_storage_directories
from .document_storage import atomic_write as _atomic_write
from .document_storage import bodies_dir as _bodies_dir
from .document_storage import documents_root as _documents_root
from .document_storage import locked_storage as _locked_storage

logger = logging.getLogger(__name__)

MAX_DOCUMENT_BYTES = 512 * 1024
MAX_DOCUMENT_TITLE_LENGTH = 160
MAX_DOCUMENT_GROUP_TITLE_LENGTH = 120
DOCUMENTS_INDEX_VERSION = 1
DOCUMENTS_INDEX_NAME = "index.json"
DocumentRole = Literal["none", "privacy_policy", "user_agreement"]
DOCUMENT_ROLES = frozenset({"none", "privacy_policy", "user_agreement"})
DOCUMENT_RESERVED_ROOTS = frozenset(
    {
        "admin",
        "api",
        "auth",
        "checkout",
        "devices",
        "family",
        "extensions",
        "docs",
        "fonts",
        "health",
        "home",
        "install",
        "invite",
        "login",
        "open-app",
        "partner",
        "plans",
        "s",
        "settings",
        "status",
        "support",
        "trial",
        "unsubscribe",
        "webapp-favicon",
        "webapp-logo",
        "webapp-looks",
        "webapp-theme-assets",
        "webapp-theme-css",
        "webapp-uploaded-logo",
    }
)


@dataclass(frozen=True)
class DocumentMetadata:
    title: str
    slug: str
    role: DocumentRole = "none"
    show_in_settings: bool = False
    show_in_sidebar: bool = False
    group_title: str | None = None
    sort_order: int = 0


@dataclass(frozen=True)
class Document(DocumentMetadata):
    markdown: str = ""


@dataclass(frozen=True)
class HelpPlacement:
    """What to do with a document's place in the help; ``article=None`` takes it out."""

    article: HelpArticle | None
    # The topic to create for the article; the article gets the id it ends up with.
    new_topic: HelpTopic | None = None


def document_public_path(slug: object) -> str:
    """Return the public URL path, preserving reserved application roots."""

    normalized_slug = normalize_document_slug(slug)
    prefix = "/docs/" if normalized_slug.split("/", 1)[0] in DOCUMENT_RESERVED_ROOTS else "/"
    return f"{prefix}{normalized_slug}"


def _normalize_title(value: object) -> str:
    title = str(value or "").strip()
    if not title or len(title) > MAX_DOCUMENT_TITLE_LENGTH:
        raise DocumentError("document title is invalid")
    return title


def _normalize_role(value: object) -> DocumentRole:
    role = str(value or "none").strip()
    if role == "none":
        return "none"
    if role == "privacy_policy":
        return "privacy_policy"
    if role == "user_agreement":
        return "user_agreement"
    raise DocumentError("document role is invalid")


def _normalize_group_title(value: object) -> str | None:
    if value is None:
        return None
    title = str(value).strip()
    if not title:
        return None
    if len(title) > MAX_DOCUMENT_GROUP_TITLE_LENGTH:
        raise DocumentError("document group title is invalid")
    return title


def _normalize_markdown(value: object) -> str:
    markdown = str(value)
    try:
        size = len(markdown.encode("utf-8"))
    except UnicodeError as exc:
        raise DocumentError("document markdown must be UTF-8") from exc
    if size > MAX_DOCUMENT_BYTES:
        raise DocumentError("document markdown is too large")
    return markdown


def normalize_document_metadata(
    *,
    title: object,
    slug: object,
    role: object = "none",
    show_in_settings: object = False,
    show_in_sidebar: object = False,
    group_title: object = None,
    sort_order: object = 0,
) -> DocumentMetadata:
    """Validate one document metadata record."""

    if isinstance(sort_order, bool) or not isinstance(sort_order, (int, str)):
        raise DocumentError("document sort order is invalid")
    try:
        normalized_sort_order = int(sort_order)
    except (TypeError, ValueError) as exc:
        raise DocumentError("document sort order is invalid") from exc
    if not -100_000 <= normalized_sort_order <= 100_000:
        raise DocumentError("document sort order is invalid")
    if not isinstance(show_in_settings, bool) or not isinstance(show_in_sidebar, bool):
        raise DocumentError("document visibility is invalid")
    return DocumentMetadata(
        title=_normalize_title(title),
        slug=normalize_document_slug(slug),
        role=_normalize_role(role),
        show_in_settings=show_in_settings,
        show_in_sidebar=show_in_sidebar,
        group_title=_normalize_group_title(group_title),
        sort_order=normalized_sort_order,
    )


def _index_path(app_root: Path) -> Path:
    return _documents_root(app_root) / DOCUMENTS_INDEX_NAME


def _body_name(slug: str, markdown: str) -> str:
    slug_digest = hashlib.sha256(slug.encode("utf-8")).hexdigest()[:20]
    digest = hashlib.sha256(markdown.encode("utf-8")).hexdigest()[:20]
    return f"{slug_digest}-{digest}.md"


def _legacy_body_name(slug: str, markdown: str) -> str:
    digest = hashlib.sha256(markdown.encode("utf-8")).hexdigest()[:20]
    return f"{slug}-{digest}.md"


def _body_path(app_root: Path, body_name: str) -> Path:
    if not re.fullmatch(r"(?:[a-f0-9]{20}|[a-z0-9][a-z0-9-]{0,63})-[a-f0-9]{20}\.md", body_name):
        raise DocumentStorageError("document body reference is invalid")
    _assert_storage_directories(app_root)
    path = _bodies_dir(app_root) / body_name
    return path


def _record(metadata: DocumentMetadata, body_name: str) -> dict[str, object]:
    return {**asdict(metadata), "body": body_name}


def _read_records(app_root: Path) -> list[tuple[DocumentMetadata, str]]:
    _assert_storage_directories(app_root)
    index_path = _index_path(app_root)
    if index_path.is_symlink() or (index_path.exists() and not index_path.is_file()):
        raise DocumentStorageError("document index is unsafe")
    if not index_path.exists():
        return []
    try:
        raw = json.loads(index_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise DocumentStorageError("document index is unreadable") from exc
    if not isinstance(raw, dict) or raw.get("version") != DOCUMENTS_INDEX_VERSION:
        raise DocumentStorageError("document index has an unsupported version")
    raw_records = raw.get("documents")
    if not isinstance(raw_records, list):
        raise DocumentStorageError("document index is malformed")
    records: list[tuple[DocumentMetadata, str]] = []
    slugs: set[str] = set()
    roles: set[str] = set()
    for raw_record in raw_records:
        if not isinstance(raw_record, dict):
            raise DocumentStorageError("document index is malformed")
        try:
            metadata = normalize_document_metadata(
                title=raw_record.get("title"),
                slug=raw_record.get("slug"),
                role=raw_record.get("role", "none"),
                show_in_settings=raw_record.get("show_in_settings", False),
                show_in_sidebar=raw_record.get("show_in_sidebar", False),
                group_title=raw_record.get("group_title"),
                sort_order=raw_record.get("sort_order", 0),
            )
            body_name = str(raw_record["body"])
            if _body_path(app_root, body_name).is_symlink():
                raise DocumentStorageError("document body is unsafe")
        except (DocumentError, KeyError) as exc:
            raise DocumentStorageError("document index is malformed") from exc
        if metadata.slug in slugs or (metadata.role != "none" and metadata.role in roles):
            raise DocumentStorageError("document index contains duplicate records")
        slugs.add(metadata.slug)
        if metadata.role != "none":
            roles.add(metadata.role)
        records.append((metadata, body_name))
    return records


def _legacy_imported_roles(app_root: Path) -> set[str]:
    """Remember claimed roles even after their document is removed or reassigned."""

    records = _read_records(app_root)
    roles: set[str] = {metadata.role for metadata, _ in records if metadata.role != "none"}
    if not _index_path(app_root).exists():
        return roles
    try:
        raw = json.loads(_index_path(app_root).read_text(encoding="utf-8"))
        imported = raw.get("legacy_imported_roles", [])
        if not isinstance(imported, list) or any(
            role not in {"privacy_policy", "user_agreement"} for role in imported
        ):
            raise DocumentStorageError("document import history is malformed")
        return roles | set(imported)
    except (OSError, UnicodeError, json.JSONDecodeError, TypeError) as exc:
        raise DocumentStorageError("document import history is unreadable") from exc


def legacy_document_imported(app_root: Path, role: DocumentRole) -> bool:
    """Whether a legal role has already been handed over to managed documents."""

    with _locked_storage(app_root):
        return role in _legacy_imported_roles(app_root)


def _write_records(app_root: Path, records: list[tuple[DocumentMetadata, str]]) -> None:
    _assert_storage_directories(app_root)
    if _index_path(app_root).is_symlink():
        raise DocumentStorageError("document index is unsafe")
    payload = {
        "version": DOCUMENTS_INDEX_VERSION,
        "documents": [_record(metadata, body_name) for metadata, body_name in records],
        "legacy_imported_roles": sorted(
            _legacy_imported_roles(app_root)
            | {metadata.role for metadata, _ in records if metadata.role != "none"}
        ),
    }
    body = (json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode(
        "utf-8"
    )
    _atomic_write(_index_path(app_root), body)


def _article_placement(
    metadata: DocumentMetadata, placement: HelpPlacement | None, markdown: str
) -> HelpPlacement | None:
    """Keep legal pages out of help, including when a legacy editor assigns a role."""

    article = placement.article if placement else None
    if metadata.role != "none":
        if article is not None:
            raise DocumentError("a legal document cannot be a help article")
        return HelpPlacement(article=None)
    if article is not None and article.enabled and not markdown.strip():
        raise DocumentTextRequiredError("a shown article needs a text")
    return placement


def _changed_help(
    app_root: Path,
    records: list[tuple[DocumentMetadata, str]],
    *,
    previous_slug: str | None,
    slug: str | None,
    placement: HelpPlacement | None,
) -> HelpIndex | None:
    """Return the help after a document change, or ``None`` when it stays as it is.

    A help index that cannot be read stops only putting an article in: documents are
    edited, renamed, taken out and deleted without it, as they were before it existed.
    """

    try:
        current = read_help_index(app_root)
    except DocumentStorageError:
        if placement is not None and placement.article is not None:
            raise
        logger.exception("The help index cannot be read; a document is changed without it.")
        return None
    # A document that takes the address of one an older release has deleted is another
    # document: it must not find itself in the help.
    known = {metadata.slug for metadata, _ in records} - {slug}
    if previous_slug is not None:
        known.add(previous_slug)
    changed = current.only(known)
    if placement is not None and placement.article is not None:
        article = placement.article
        if placement.new_topic is not None:
            changed, topic_id = changed.with_topic(placement.new_topic)
            article = replace(article, topic=topic_id)
        changed = changed.with_article(article, previous_slug=previous_slug)
    elif previous_slug is not None:
        if slug is None or placement is not None:
            changed = changed.without(previous_slug)
        else:
            changed = changed.renamed(previous_slug, slug)
    return None if changed == current else changed


def _write_records_with_help(
    app_root: Path,
    records: list[tuple[DocumentMetadata, str]],
    help_index: HelpIndex | None,
) -> None:
    """Write both indexes so that a failure leaves neither of them changed."""

    if help_index is None:
        _write_records(app_root, records)
        return
    previous = read_help_index(app_root)
    write_help_index(app_root, help_index)
    try:
        _write_records(app_root, records)
    except DocumentError:
        with suppress(DocumentError):
            write_help_index(app_root, previous)
        raise


def _read_markdown(app_root: Path, slug: str, body_name: str) -> str | None:
    try:
        path = _body_path(app_root, body_name)
        if path.is_symlink():
            raise DocumentStorageError("document body is unsafe")
        if not path.is_file() or path.stat().st_size > MAX_DOCUMENT_BYTES:
            return None
        markdown = _normalize_markdown(path.read_text(encoding="utf-8"))
        if body_name not in {_body_name(slug, markdown), _legacy_body_name(slug, markdown)}:
            return None
        return markdown
    except DocumentStorageError:
        raise
    except (OSError, UnicodeError, DocumentError):
        return None


def _ordered(documents: list[Document]) -> list[Document]:
    return sorted(
        documents,
        key=lambda document: (document.sort_order, document.title.casefold(), document.slug),
    )


def _write_new_body(app_root: Path, metadata: DocumentMetadata, markdown: str) -> str:
    body_name = _body_name(metadata.slug, markdown)
    _atomic_write(_body_path(app_root, body_name), markdown.encode("utf-8"))
    return body_name


def _remove_body(app_root: Path, body_name: str) -> None:
    with suppress(OSError, DocumentStorageError):
        _body_path(app_root, body_name).unlink(missing_ok=True)


def _legacy_slug(preferred: str, occupied_slugs: set[str]) -> str:
    if preferred not in occupied_slugs:
        return preferred
    candidate = f"{preferred}-legacy"
    suffix = 2
    while candidate in occupied_slugs:
        candidate = f"{preferred}-legacy-{suffix}"
        suffix += 1
    return candidate


def _read_legacy_markdown(legacy_path: Path) -> str | None:
    parent = legacy_path.parent
    if parent.is_symlink() or not parent.is_dir() or legacy_path.is_symlink():
        return None
    try:
        if not legacy_path.is_file():
            return None
        return _normalize_markdown(legacy_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, DocumentError):
        return None


def _bootstrap_legacy_documents(app_root: Path) -> None:
    """Import each old legal role once, preserving subsequent administrator edits."""

    records = _read_records(app_root)
    occupied_roles = _legacy_imported_roles(app_root)
    occupied_slugs = {metadata.slug for metadata, _ in records}
    imports: tuple[tuple[DocumentRole, str, str, int, Path], ...] = (
        (
            "privacy_policy",
            "privacy-policy",
            "Privacy policy",
            10,
            app_root / "data" / "legal" / "policy.md",
        ),
        (
            "user_agreement",
            "user-agreement",
            "User agreement",
            20,
            app_root / "data" / "legal" / "terms.md",
        ),
    )
    for role, slug, title, sort_order, legacy_path in imports:
        if role in occupied_roles:
            continue
        markdown = _read_legacy_markdown(legacy_path)
        if markdown is None or not markdown.strip():
            continue
        metadata = normalize_document_metadata(
            title=title,
            slug=_legacy_slug(slug, occupied_slugs),
            role=role,
            show_in_settings=True,
            show_in_sidebar=True,
            sort_order=sort_order,
        )
        body_name = _write_new_body(app_root, metadata, markdown)
        try:
            _write_records(app_root, [*records, (metadata, body_name)])
        except DocumentError:
            _remove_body(app_root, body_name)
            raise
        records.append((metadata, body_name))
        occupied_roles.add(role)
        occupied_slugs.add(metadata.slug)


def bootstrap_legacy_documents(app_root: Path) -> None:
    """Import each old legal role once, preserving subsequent administrator edits."""

    with _locked_storage(app_root):
        _bootstrap_legacy_documents(app_root)


def read_document_metadata(app_root: Path) -> list[DocumentMetadata]:
    """List what the index names, for a caller that already holds the storage lock."""

    return [metadata for metadata, _ in _read_records(app_root)]


def read_documents(
    app_root: Path, *, bootstrap_legacy: bool = True, slugs: set[str] | None = None
) -> list[Document]:
    """List documents for a caller that already holds the storage lock."""

    if bootstrap_legacy:
        _bootstrap_legacy_documents(app_root)
    documents = [
        Document(**asdict(metadata), markdown=markdown)
        for metadata, body_name in _read_records(app_root)
        if slugs is None or metadata.slug in slugs
        if (markdown := _read_markdown(app_root, metadata.slug, body_name)) is not None
    ]
    return _ordered(documents)


def list_documents(app_root: Path, *, bootstrap_legacy: bool = True) -> list[Document]:
    """Return every indexed document whose separately stored body validates."""

    with _locked_storage(app_root):
        return read_documents(app_root, bootstrap_legacy=bootstrap_legacy)


def get_document(app_root: Path, slug: object, *, bootstrap_legacy: bool = True) -> Document | None:
    normalized_slug = normalize_document_slug(slug)
    with _locked_storage(app_root):
        matches = read_documents(
            app_root, bootstrap_legacy=bootstrap_legacy, slugs={normalized_slug}
        )
    return matches[0] if matches else None


def get_document_by_role(
    app_root: Path, role: str, *, bootstrap_legacy: bool = True
) -> Document | None:
    normalized_role = _normalize_role(role)
    if normalized_role == "none":
        return None
    return next(
        (
            document
            for document in list_documents(app_root, bootstrap_legacy=bootstrap_legacy)
            if document.role == normalized_role
        ),
        None,
    )


def create_document(
    app_root: Path,
    metadata: DocumentMetadata,
    markdown: object,
    *,
    placement: HelpPlacement | None = None,
) -> Document:
    with _locked_storage(app_root):
        body = _normalize_markdown(markdown)
        placement = _article_placement(metadata, placement, body)
        records = _read_records(app_root)
        if any(item.slug == metadata.slug for item, _ in records) or (
            metadata.role != "none" and any(item.role == metadata.role for item, _ in records)
        ):
            raise DocumentConflictError("document slug or role already exists")
        body_name = _write_new_body(app_root, metadata, body)
        records = [*records, (metadata, body_name)]
        try:
            changed_help = _changed_help(
                app_root,
                records,
                previous_slug=None,
                slug=metadata.slug,
                placement=placement,
            )
            _write_records_with_help(app_root, records, changed_help)
        except DocumentError:
            _remove_body(app_root, body_name)
            raise
        return Document(**asdict(metadata), markdown=body)


def add_documents(
    app_root: Path,
    additions: list[tuple[DocumentMetadata, str]],
    help_index: HelpIndex,
) -> None:
    """Add several documents and the help that names them; the caller holds the lock."""

    records = _read_records(app_root)
    bodies: list[str] = []
    try:
        for metadata, markdown in additions:
            body_name = _write_new_body(app_root, metadata, _normalize_markdown(markdown))
            bodies.append(body_name)
            records.append((metadata, body_name))
        _write_records_with_help(app_root, records, help_index)
    except DocumentError:
        for body_name in bodies:
            _remove_body(app_root, body_name)
        raise


def update_document(
    app_root: Path,
    slug: object,
    metadata: DocumentMetadata,
    markdown: object,
    *,
    placement: HelpPlacement | None = None,
) -> Document:
    with _locked_storage(app_root):
        normalized_slug = normalize_document_slug(slug)
        body = _normalize_markdown(markdown)
        placement = _article_placement(metadata, placement, body)
        records = _read_records(app_root)
        previous = next(
            ((item, body_name) for item, body_name in records if item.slug == normalized_slug),
            None,
        )
        if previous is None:
            raise DocumentNotFoundError("document does not exist")
        if any(item.slug == metadata.slug and item.slug != normalized_slug for item, _ in records):
            raise DocumentConflictError("document slug already exists")
        if metadata.role != "none" and any(
            item.slug != normalized_slug and item.role == metadata.role for item, _ in records
        ):
            raise DocumentConflictError("document role already exists")
        new_body_name = _write_new_body(app_root, metadata, body)
        replaced = [
            (metadata, new_body_name) if item.slug == normalized_slug else (item, body_name)
            for item, body_name in records
        ]
        try:
            changed_help = _changed_help(
                app_root,
                replaced,
                previous_slug=normalized_slug,
                slug=metadata.slug,
                placement=placement,
            )
            _write_records_with_help(app_root, replaced, changed_help)
        except DocumentError:
            if new_body_name != previous[1]:
                _remove_body(app_root, new_body_name)
            raise
        if previous[1] != new_body_name:
            with suppress(OSError):
                _body_path(app_root, previous[1]).unlink(missing_ok=True)
        return Document(**asdict(metadata), markdown=body)


def delete_document(app_root: Path, slug: object) -> None:
    with _locked_storage(app_root):
        normalized_slug = normalize_document_slug(slug)
        records = _read_records(app_root)
        removed = [(item, name) for item, name in records if item.slug == normalized_slug]
        if not removed:
            raise DocumentNotFoundError("document does not exist")
        remaining = [(item, name) for item, name in records if item.slug != normalized_slug]
        changed_help = _changed_help(
            app_root, remaining, previous_slug=normalized_slug, slug=None, placement=None
        )
        _write_records_with_help(app_root, remaining, changed_help)
        with suppress(OSError):
            _body_path(app_root, removed[0][1]).unlink(missing_ok=True)
