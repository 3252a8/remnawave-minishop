"""Shared file-system primitives of the public document storage.

Documents and the help built from them live in one directory and change under one
lock, so a rename or a deletion can never leave the two out of step.
"""

from __future__ import annotations

import errno
import os
import re
import sys
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager, suppress
from pathlib import Path
from tempfile import NamedTemporaryFile

MAX_DOCUMENT_SLUG_LENGTH = 256
DOCUMENTS_BODIES_DIR_NAME = "bodies"
_SLUG_SEGMENT = r"[a-z0-9][a-z0-9-]{0,63}"
_SLUG_RE = re.compile(rf"^{_SLUG_SEGMENT}(?:/{_SLUG_SEGMENT})*$")
_DOCUMENTS_LOCK = threading.RLock()


class DocumentError(ValueError):
    """Base error for document storage operations."""


class DocumentNotFoundError(DocumentError):
    """Raised when a requested document does not exist."""


class DocumentConflictError(DocumentError):
    """Raised when a slug or singleton legal role is already used."""


class DocumentTextRequiredError(DocumentError):
    """Raised when an article without a text is to be shown to customers."""


class DocumentStorageError(DocumentError):
    """Raised when persisted document data is malformed or cannot be written."""


def normalize_document_slug(value: object) -> str:
    slug = str(value or "").strip().lower().lstrip("/")
    if len(slug) > MAX_DOCUMENT_SLUG_LENGTH or not _SLUG_RE.fullmatch(slug):
        raise DocumentError("document slug is invalid")
    return slug


def documents_root(app_root: Path) -> Path:
    return app_root / "data" / "docs"


def bodies_dir(app_root: Path) -> Path:
    return documents_root(app_root) / DOCUMENTS_BODIES_DIR_NAME


def assert_storage_directories(app_root: Path) -> None:
    root = documents_root(app_root)
    bodies = bodies_dir(app_root)
    for path in (root, bodies):
        if path.is_symlink() or (path.exists() and not path.is_dir()):
            raise DocumentStorageError("document storage has an unsafe directory")


@contextmanager
def locked_storage(app_root: Path) -> Iterator[None]:
    """Serialize metadata changes across threads and backend worker processes."""

    with _DOCUMENTS_LOCK:
        lock_path = documents_root(app_root) / ".lock"
        try:
            assert_storage_directories(app_root)
            lock_path.parent.mkdir(parents=True, exist_ok=True)
            with lock_path.open("a+b") as lock_file:
                if sys.platform == "win32":
                    import msvcrt

                    lock_file.seek(0, os.SEEK_END)
                    if lock_file.tell() == 0:
                        lock_file.write(b"\0")
                        lock_file.flush()
                    while True:
                        lock_file.seek(0)
                        try:
                            msvcrt.locking(lock_file.fileno(), msvcrt.LK_NBLCK, 1)
                            break
                        except OSError as exc:
                            if exc.errno != errno.EACCES:
                                raise
                            time.sleep(0.05)
                else:
                    import fcntl

                    fcntl.flock(lock_file.fileno(), fcntl.LOCK_EX)
                try:
                    yield
                finally:
                    if sys.platform == "win32":
                        import msvcrt

                        lock_file.seek(0)
                        msvcrt.locking(lock_file.fileno(), msvcrt.LK_UNLCK, 1)
                    else:
                        import fcntl

                        fcntl.flock(lock_file.fileno(), fcntl.LOCK_UN)
        except OSError as exc:
            raise DocumentStorageError("could not lock document storage") from exc


def atomic_write(path: Path, body: bytes) -> None:
    temporary_path: Path | None = None
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with NamedTemporaryFile(
            mode="wb", dir=path.parent, prefix=f".{path.name}.", suffix=".tmp", delete=False
        ) as temporary:
            temporary.write(body)
            temporary.flush()
            os.fsync(temporary.fileno())
            temporary_path = Path(temporary.name)
        os.replace(temporary_path, path)
        temporary_path = None
    except OSError as exc:
        raise DocumentStorageError("could not write document storage") from exc
    finally:
        if temporary_path is not None:
            with suppress(OSError):
                temporary_path.unlink(missing_ok=True)
