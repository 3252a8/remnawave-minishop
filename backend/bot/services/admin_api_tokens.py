"""Scoped API tokens that let administrators connect agents to the admin API.

A token is a long-lived bearer credential (``msk_…``) issued by an administrator.
Only its SHA-256 digest is stored. Each token carries scopes that mirror the
admin API's own path areas (``/api/admin/<area>/…``): ``<area>:read`` covers
GET requests, ``<area>:write`` covers every other method and implies read.

Two wildcards exist: ``*`` (every area, read and write) and ``*:read`` (every
area, read only). Wildcards never reach the high-risk permissions below; those
must be granted by name. Some areas are never reachable with a token at all,
because they would let a leaked token create access that outlives revoking it.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import hmac
import re
import secrets
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Literal

TOKEN_PREFIX = "msk_"
_TOKEN_BYTES = 32
_TOKEN_CHARS = (_TOKEN_BYTES * 8 + 5) // 6  # Unpadded URL-safe base64.
ADMIN_API_PATH_PREFIX = "/api/admin/"
MCP_AREA = "mcp"

Access = Literal["read", "write"]

READ_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})
WILDCARD_ALL = "*"
WILDCARD_READ = "*:read"

# Never reachable with a token, whatever its scopes: managing tokens or admin
# roles would let a leaked token mint access that survives its revocation.
DENIED_AREAS = frozenset({"api-tokens", "roles", MCP_AREA})

# Never covered by a wildcard; each must be granted by name.
HIGH_RISK_PERMISSIONS: frozenset[tuple[str, Access]] = frozenset(
    {
        ("appearance", "write"),
        ("backup-archives", "read"),
        ("backup-archives", "write"),
        ("backups", "write"),
        ("checkout-layouts", "write"),
        ("core-updates", "write"),
        ("partner-withdrawals", "write"),
        ("plugins", "write"),
        ("settings", "write"),
        ("themes", "write"),
    }
)

TOKEN_NAME_MAX_LENGTH = 64
MAX_SCOPES = 200
MAX_EXPIRY_DAYS = 3650
LAST_USED_TOUCH_INTERVAL = timedelta(minutes=1)

_SEGMENT = r"[a-z0-9][a-z0-9_-]{0,63}"
_AREA_RE = re.compile(_SEGMENT)
_SCOPE_RE = re.compile(rf"(?P<area>{_SEGMENT}(?:\.{_SEGMENT})?):(?P<access>read|write)")


@dataclass(frozen=True)
class AdminApiTokenContext:
    """What a request authenticated with an API token is allowed to do."""

    token_id: int
    name: str
    owner_user_id: int
    scopes: tuple[str, ...]
    expires_at: datetime | None

    def allows(self, area: str, access: Access) -> bool:
        return scope_allows(self.scopes, area, access)


@dataclass(frozen=True)
class IssuedToken:
    secret: str
    token_hash: str
    hint: str


class InvalidScopesError(ValueError):
    """Raised when requested scopes are malformed, empty or forbidden."""

    def __init__(self, code: str, scope: str | None = None) -> None:
        super().__init__(code if scope is None else f"{code}: {scope}")
        self.code = code
        self.scope = scope


def _serialize_token(random_id: bytes) -> str:
    """Canonical representation of the 256-bit ID, compatible with token_urlsafe(32)."""
    if len(random_id) != _TOKEN_BYTES:
        raise ValueError("invalid_api_token")
    return TOKEN_PREFIX + base64.urlsafe_b64encode(random_id).rstrip(b"=").decode("ascii")


def _parse_token(value: str) -> bytes:
    if len(value) != len(TOKEN_PREFIX) + _TOKEN_CHARS or not value.startswith(TOKEN_PREFIX):
        raise ValueError("invalid_api_token")
    try:
        random_id = base64.b64decode(
            value[len(TOKEN_PREFIX) :] + "=", altchars=b"-_", validate=True
        )
    except (ValueError, binascii.Error) as exc:
        raise ValueError("invalid_api_token") from exc
    # Reject alternate alphabets and nonzero padding bits before the database lookup.
    if _serialize_token(random_id) != value:
        raise ValueError("invalid_api_token")
    return random_id


def _token_index(random_id: bytes) -> str:
    """Preserve the indexed digest of the original, server-generated random ID."""
    return hashlib.sha256(_serialize_token(random_id).encode("ascii")).hexdigest()


def issue_token() -> IssuedToken:
    """Create a new random token; the secret is shown once and never stored."""
    random_id = secrets.token_bytes(_TOKEN_BYTES)
    secret = _serialize_token(random_id)
    return IssuedToken(secret=secret, token_hash=_token_index(random_id), hint=secret[-4:])


def hash_token(token: str) -> str:
    return _token_index(_parse_token(token))


def hashes_match(secret: str, token_hash: str) -> bool:
    try:
        return hmac.compare_digest(hash_token(secret), token_hash)
    except ValueError:
        return False


def looks_like_admin_api_token(value: str) -> bool:
    try:
        _parse_token(value)
    except ValueError:
        return False
    return True


def bearer_admin_api_token(authorization_header: str) -> str | None:
    """Return the raw token when the Authorization header carries an API token."""

    scheme, _, value = authorization_header.strip().partition(" ")
    if scheme.lower() != "bearer":
        return None
    value = value.strip()
    return value if value.startswith(TOKEN_PREFIX) else None


def access_for_method(method: str) -> Access:
    return "read" if method.upper() in READ_METHODS else "write"


def area_for_path(path: str, *, external: bool = False) -> str | None:
    """Return the admin area of ``/api/admin/<area>/…`` paths, else ``None``."""

    if not path.startswith(ADMIN_API_PATH_PREFIX):
        return None
    area, _, tail = path[len(ADMIN_API_PATH_PREFIX) :].partition("/")
    area = area.lower()
    if not _AREA_RE.fullmatch(area):
        return None
    if not external or area in DENIED_AREAS:
        return area
    # Only use a static segment from the registered route, never a request parameter.
    section = tail.partition("/")[0].lower()
    return f"{area}.{section if _AREA_RE.fullmatch(section) else 'root'}"


def is_high_risk(area: str, access: Access) -> bool:
    return (area, access) in HIGH_RISK_PERMISSIONS or (access == "write" and "." in area)


def scope_allows(scopes: Iterable[str], area: str, access: Access) -> bool:
    """Decide whether ``scopes`` reach ``access`` on ``area``."""

    if area in DENIED_AREAS:
        return False
    granted = set(scopes)
    if f"{area}:write" in granted:
        return True
    if access == "read" and f"{area}:read" in granted:
        return True
    if is_high_risk(area, access):
        return False
    if WILDCARD_ALL in granted:
        return True
    return access == "read" and WILDCARD_READ in granted


def normalize_scopes(raw_scopes: Iterable[str], known_areas: Iterable[str]) -> tuple[str, ...]:
    """Validate requested scopes and return them sorted and de-duplicated."""

    known = set(known_areas)
    normalized: set[str] = set()
    for raw in raw_scopes:
        scope = str(raw).strip().lower()
        if scope in {WILDCARD_ALL, WILDCARD_READ}:
            normalized.add(scope)
            continue
        match = _SCOPE_RE.fullmatch(scope)
        if match is None:
            raise InvalidScopesError("invalid_scope", scope)
        area = match.group("area")
        if area in DENIED_AREAS:
            raise InvalidScopesError("scope_not_grantable", scope)
        if area not in known:
            raise InvalidScopesError("unknown_scope_area", scope)
        normalized.add(scope)
    if not normalized:
        raise InvalidScopesError("scopes_required")
    if len(normalized) > MAX_SCOPES:
        raise InvalidScopesError("too_many_scopes")
    if WILDCARD_ALL in normalized:
        # Everything a wildcard reaches is already granted; keep only the
        # explicit high-risk grants that it does not cover.
        normalized = {
            scope for scope in normalized if scope == WILDCARD_ALL or _explicit_high_risk(scope)
        }
    elif WILDCARD_READ in normalized:
        normalized = {
            scope
            for scope in normalized
            if scope == WILDCARD_READ or scope.endswith(":write") or _explicit_high_risk(scope)
        }
    return tuple(sorted(normalized))


def _explicit_high_risk(scope: str) -> bool:
    match = _SCOPE_RE.fullmatch(scope)
    if match is None:
        return False
    area = match.group("area")
    if match.group("access") == "write":
        return is_high_risk(area, "write") or is_high_risk(area, "read")
    return is_high_risk(area, "read")


def normalize_name(raw_name: str) -> str:
    name = " ".join(str(raw_name).split())
    if not name:
        raise ValueError("token_name_required")
    if len(name) > TOKEN_NAME_MAX_LENGTH:
        raise ValueError("token_name_too_long")
    return name


def expiry_from_days(days: int | None, *, now: datetime | None = None) -> datetime | None:
    if days is None:
        return None
    if days < 1 or days > MAX_EXPIRY_DAYS:
        raise ValueError("invalid_expiry")
    return (now or datetime.now(UTC)) + timedelta(days=days)


def is_active(
    *,
    revoked_at: datetime | None,
    expires_at: datetime | None,
    now: datetime | None = None,
) -> bool:
    if revoked_at is not None:
        return False
    return expires_at is None or expires_at > (now or datetime.now(UTC))


def should_touch_last_used(last_used_at: datetime | None, *, now: datetime) -> bool:
    return last_used_at is None or now - last_used_at >= LAST_USED_TOUCH_INTERVAL
