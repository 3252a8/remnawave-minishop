"""Platform-neutral App Push payload contract, route sanitization and guards."""

from __future__ import annotations

import hashlib
import posixpath
import re
from datetime import UTC, datetime
from typing import Any
from urllib.parse import parse_qsl, unquote, urlsplit, urlunsplit

PUSH_PAYLOAD_VERSION = "1"
PUSH_TITLE_MAX_LENGTH = 120
PUSH_BODY_MAX_LENGTH = 200
PUSH_TAG_LENGTH = 32
PUSH_ROUTE_MAX_LENGTH = 512

_ALLOWED_ROUTE_PREFIXES = (
    "/trial",
    "/invite",
    "/partner",
    "/devices",
    "/support",
    "/settings",
    "/notifications",
    "/security",
    "/status",
    "/install",
    "/extensions",
    "/payments",
    "/billing",
    "/plans",
    "/servers",
    "/update",
)
_SENSITIVE_QUERY_PARTS = ("token", "access_token", "secret", "code", "session", "password")
_CREDENTIAL_MARKERS = (
    "authorization:",
    "bearer ",
    "access_token",
    "token=",
    "password",
    "secret=",
    "vless://",
    "vmess://",
    "trojan://",
    "ss://",
    "hysteria://",
    "hysteria2://",
    "tuic://",
)
_SHARE_PATH_RE = re.compile(r"(?:^|[\s/])s/[a-z0-9_-]{4,}", re.IGNORECASE)
_WHITESPACE_RE = re.compile(r"\s+")
_HIGH_PRIORITY_CATEGORIES = frozenset({"support", "payments", "device_limit", "limits"})
_HIGH_PRIORITY_EVENT_PREFIXES = (
    "support_",
    "direct_admin",
    "payment_",
    "device_limit",
    "torrent_",
    "security",
    "account_security",
    "account_merged",
    "subscription_reissued",
)


def _compact(value: Any, limit: int) -> str:
    text = _WHITESPACE_RE.sub(" ", str(value or "")).strip()
    if limit > 0 and len(text) > limit:
        text = text[: max(0, limit - 1)].rstrip() + "…"
    return text


def sanitize_app_push_content(title: Any, body: Any, *, fallback_title: str) -> tuple[str, str]:
    safe_title = _compact(title, PUSH_TITLE_MAX_LENGTH) or _compact(
        fallback_title, PUSH_TITLE_MAX_LENGTH
    )
    return safe_title, _compact(body, PUSH_BODY_MAX_LENGTH)


def push_tag_for(occurrence_id: str) -> str:
    return hashlib.sha256(str(occurrence_id or "").encode("utf-8")).hexdigest()[:PUSH_TAG_LENGTH]


def event_type_for(occurrence_id: str, explicit_event_type: str = "") -> str:
    cleaned = str(explicit_event_type or "").strip().lower()
    if cleaned:
        return re.sub(r"[^a-z0-9_]+", "_", cleaned).strip("_")[:64]
    prefix = str(occurrence_id or "").strip().split(":", 1)[0].lower()
    normalized = re.sub(r"[^a-z0-9_]+", "_", prefix.replace("-", "_")).strip("_")
    return normalized[:64] or "notification"


def priority_for(category: str, event_type: str = "") -> str:
    normalized_category = str(category or "").strip().lower()
    normalized_event = str(event_type or "").strip().lower()
    if normalized_category in _HIGH_PRIORITY_CATEGORIES:
        return "high"
    if any(normalized_event.startswith(prefix) for prefix in _HIGH_PRIORITY_EVENT_PREFIXES):
        return "high"
    return "normal"


def _origin_for(settings: Any) -> str:
    raw = str(getattr(settings, "SUBSCRIPTION_MINI_APP_URL", "") or "").strip()
    if not raw:
        return ""
    try:
        parsed = urlsplit(raw)
    except ValueError:
        return ""
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        return ""
    return f"{parsed.scheme}://{parsed.netloc}".lower()


def _path_allowed(path: str) -> bool:
    normalized = path or "/"
    if normalized == "/":
        return True
    return any(
        normalized == prefix or normalized.startswith(prefix + "/")
        for prefix in _ALLOWED_ROUTE_PREFIXES
    )


def _query_safe(query: str) -> bool:
    for key, _value in parse_qsl(query, keep_blank_values=True):
        lowered = key.lower()
        if any(part in lowered for part in _SENSITIVE_QUERY_PARTS):
            return False
    return True


def _repeatedly_unquote(value: str) -> str | None:
    current = value
    for _attempt in range(5):
        decoded = unquote(current)
        if decoded == current:
            return current
        current = decoded
    return None


def _canonical_path(path: str) -> str | None:
    if not path.startswith("/") or "\\" in path or "\x00" in path:
        return None
    canonical = posixpath.normpath(path)
    if not canonical.startswith("/") or canonical.startswith("//"):
        return None
    if canonical == "/.":
        return "/"
    return canonical


def normalize_app_push_route(raw: Any, settings: Any) -> str:
    """Return a safe app route path (e.g. ``/support/15``) or ``/``."""

    value = str(raw or "").strip()
    if not value:
        return "/"
    decoded = _repeatedly_unquote(value)
    if decoded is None or "\\" in decoded or "\x00" in decoded:
        return "/"
    if decoded.startswith(("//", "/\\")):
        return "/"

    if decoded.startswith("/"):
        try:
            parsed = urlsplit(decoded)
        except ValueError:
            return "/"
        if parsed.scheme or parsed.netloc:
            return "/"
        path = parsed.path or "/"
        query = parsed.query
    else:
        try:
            parsed = urlsplit(decoded)
        except ValueError:
            return "/"
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            return "/"
        origin = _origin_for(settings)
        if not origin:
            return "/"
        request_origin = f"{parsed.scheme}://{parsed.netloc}".lower()
        if request_origin != origin:
            return "/"
        path = parsed.path or "/"
        query = parsed.query

    canonical = _canonical_path(path)
    if canonical is None:
        return "/"
    if canonical == "/s" or canonical.startswith("/s/"):
        return "/"
    if not _path_allowed(canonical):
        return "/"
    if query and not _query_safe(query):
        return "/"
    normalized = urlunsplit(("", "", canonical, query, ""))
    return normalized if len(normalized) <= PUSH_ROUTE_MAX_LENGTH else "/"


def build_fcm_data_payload(
    delivery: Any,
    *,
    sent_at: datetime | int | None = None,
) -> dict[str, str]:
    """Build the platform-neutral FCM ``data``-only payload contract (v1)."""

    if isinstance(sent_at, datetime):
        moment = sent_at if sent_at.tzinfo else sent_at.replace(tzinfo=UTC)
        sent_epoch = int(moment.timestamp())
    elif isinstance(sent_at, int):
        sent_epoch = sent_at
    else:
        sent_epoch = int(datetime.now(UTC).timestamp())

    occurrence_id = str(getattr(delivery, "occurrence_id", "") or "").strip()
    if not occurrence_id and getattr(delivery, "broadcast_id", None) is not None:
        occurrence_id = f"broadcast:{int(delivery.broadcast_id)}"
    if not occurrence_id:
        occurrence_id = str(getattr(delivery, "id", "") or "notification")

    category = str(getattr(delivery, "category", "") or "subscriptions").strip().lower()
    event_type = event_type_for(
        occurrence_id,
        str(getattr(delivery, "event_type", "") or ""),
    )
    tag = str(getattr(delivery, "tag", "") or "").strip() or push_tag_for(occurrence_id)

    return {
        "v": PUSH_PAYLOAD_VERSION,
        "occurrence_id": occurrence_id[:128],
        "category": category[:32],
        "event_type": event_type[:64],
        "user_id": str(int(getattr(delivery, "user_id", 0) or 0)),
        "title": _compact(getattr(delivery, "title", ""), PUSH_TITLE_MAX_LENGTH),
        "body": _compact(getattr(delivery, "body", ""), PUSH_BODY_MAX_LENGTH),
        "route": str(getattr(delivery, "route", "") or "/"),
        "tag": tag[:64],
        "sent_at": str(sent_epoch),
    }


def payload_varies_without_credentials(payload: dict[str, Any]) -> bool:
    """Guard against lock-screen credential or subscription-link leakage."""

    text = " ".join(str(value) for value in payload.values())
    lowered = text.lower()
    if any(marker in lowered for marker in _CREDENTIAL_MARKERS):
        return False
    return _SHARE_PATH_RE.search(text) is None


__all__ = [
    "PUSH_BODY_MAX_LENGTH",
    "PUSH_PAYLOAD_VERSION",
    "PUSH_ROUTE_MAX_LENGTH",
    "PUSH_TAG_LENGTH",
    "PUSH_TITLE_MAX_LENGTH",
    "build_fcm_data_payload",
    "event_type_for",
    "normalize_app_push_route",
    "payload_varies_without_credentials",
    "priority_for",
    "push_tag_for",
    "sanitize_app_push_content",
]
