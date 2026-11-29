"""Per-request payment return URL override scoped to an async checkout task."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar

_PAYMENT_RETURN_URL_OVERRIDE: ContextVar[str | None] = ContextVar(
    "payment_return_url_override",
    default=None,
)


def current_return_url_override() -> str | None:
    """Return the active per-request payment return URL override, if any."""
    return _PAYMENT_RETURN_URL_OVERRIDE.get()


def resolve_return_url(fallback: str) -> str:
    """Return the active per-request return URL override, or ``fallback``."""
    override = _PAYMENT_RETURN_URL_OVERRIDE.get()
    return override if override else fallback


@contextmanager
def payment_return_url_override(url: str | None) -> Iterator[None]:
    """Temporarily override provider return/success/fail URLs for one checkout call."""
    normalized = str(url or "").strip() or None
    token = _PAYMENT_RETURN_URL_OVERRIDE.set(normalized)
    try:
        yield
    finally:
        _PAYMENT_RETURN_URL_OVERRIDE.reset(token)
