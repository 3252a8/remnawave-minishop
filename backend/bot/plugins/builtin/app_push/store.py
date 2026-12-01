"""Encrypted native App Push device storage and durable delivery queue."""

from __future__ import annotations

import hashlib
import logging
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from sqlalchemy import and_, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import sessionmaker

from config.settings_app_push import secret_text
from db.app_push_models import AppPushDelivery, AppPushDevice

from .locking import device_transaction
from .payload import (
    event_type_for,
    normalize_app_push_route,
    priority_for,
    push_tag_for,
    sanitize_app_push_content,
)

logger = logging.getLogger(__name__)

TOKEN_AAD = b"app_push_token_v1"
STORAGE_KEY_INFO = b"minishop app push storage v1"
NONCE_BYTES = 12
DEFAULT_MAX_ATTEMPTS = 6
LEASE_SECONDS = 60
CLAIM_BATCH_SIZE = 32

DELIVERY_QUEUED = "queued"
DELIVERY_RUNNING = "running"
DELIVERY_SENT = "sent"
DELIVERY_FAILED = "failed"
DELIVERY_SKIPPED = "skipped"

REGISTER_NEW = "created"
REGISTER_UPDATED = "updated"
REGISTER_REASSIGNED = "reassigned"

VALID_PLATFORMS = frozenset({"android", "ios", "macos", "windows", "linux"})
VALID_TRANSPORTS = frozenset({"fcm", "apns", "inbox"})
VALID_FLAVORS = frozenset({"", "play", "direct", "appstore", "desktop"})
DESKTOP_PLATFORMS = frozenset({"macos", "windows", "linux"})


class AppPushStorageError(RuntimeError):
    """Storage encryption is unavailable or a stored value cannot be read."""


@dataclass(frozen=True)
class DeviceRecord:
    id: str
    user_id: int
    platform: str
    transport: str
    token_hash: str
    hwid_token: str | None
    device_label: str
    app_version: str
    app_flavor: str
    locale: str
    created_at: datetime
    last_seen_at: datetime
    revoked_at: datetime | None


@dataclass(frozen=True)
class ClaimedAppDelivery:
    id: str
    kind: str
    user_id: int
    device_id: str
    occurrence_id: str | None
    broadcast_id: int | None
    broadcast_delivery_id: int | None
    category: str
    event_type: str
    title: str
    body: str
    route: str
    tag: str | None
    priority: str
    attempts: int
    max_attempts: int
    lease_token: str


@dataclass(frozen=True)
class CallbackCandidate:
    id: str
    broadcast_delivery_id: int
    state: str
    error_code: str


@dataclass(frozen=True)
class RevocationResult:
    found: bool
    device_id: str = ""
    broadcast_delivery_ids: tuple[int, ...] = ()


def token_hash(token: str) -> str:
    return hashlib.sha256(str(token or "").encode("utf-8")).hexdigest()


def _storage_key_material(settings: Any) -> bytes:
    for attr in ("APP_PUSH_STORAGE_KEY", "FCM_SERVICE_ACCOUNT_JSON", "WEBAPP_SESSION_SECRET"):
        raw = secret_text(getattr(settings, attr, None)).strip()
        if raw:
            return raw.encode("utf-8")
    raise AppPushStorageError("App Push storage key is unavailable")


def _storage_key(settings: Any) -> bytes:
    return HKDF(
        algorithm=hashes.SHA256(),
        length=32,
        salt=None,
        info=STORAGE_KEY_INFO,
    ).derive(_storage_key_material(settings))


def encrypt_token(settings: Any, token: str) -> bytes:
    nonce = secrets.token_bytes(NONCE_BYTES)
    ciphertext = AESGCM(_storage_key(settings)).encrypt(nonce, token.encode("utf-8"), TOKEN_AAD)
    return nonce + ciphertext


def decrypt_token(settings: Any, blob: bytes) -> str:
    raw = bytes(blob or b"")
    if len(raw) <= NONCE_BYTES:
        raise AppPushStorageError("App Push stored token is truncated")
    try:
        plaintext = AESGCM(_storage_key(settings)).decrypt(
            raw[:NONCE_BYTES],
            raw[NONCE_BYTES:],
            TOKEN_AAD,
        )
    except (InvalidTag, ValueError) as exc:
        raise AppPushStorageError("App Push stored token cannot be decrypted") from exc
    return plaintext.decode("utf-8")


def _as_utc(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=UTC)


def normalize_platform(value: str) -> str:
    cleaned = str(value or "").strip().lower()
    if cleaned not in VALID_PLATFORMS:
        raise ValueError(f"Unsupported app push platform: {value!r}")
    return cleaned


def normalize_transport(value: str) -> str:
    cleaned = str(value or "").strip().lower()
    if cleaned not in VALID_TRANSPORTS:
        raise ValueError(f"Unsupported app push transport: {value!r}")
    return cleaned


def normalize_flavor(value: str | None) -> str:
    cleaned = str(value or "").strip().lower()
    if cleaned not in VALID_FLAVORS:
        raise ValueError(f"Unsupported app push flavor: {value!r}")
    return cleaned


class AppPushStore:
    """Owns all persisted App Push device and delivery queue state."""

    def __init__(self, settings: Any, session_factory: sessionmaker) -> None:
        self.settings = settings
        self.session_factory = session_factory

    def encrypt_token(self, token: str) -> bytes:
        return encrypt_token(self.settings, token)

    def decrypt_token(self, blob: bytes) -> str:
        return decrypt_token(self.settings, blob)

    async def _skip_device_deliveries(
        self,
        session: AsyncSession,
        device_id: str,
        reason: str,
        *,
        now: datetime,
        exclude_delivery_id: str = "",
    ) -> tuple[int, ...]:
        conditions = [
            AppPushDelivery.device_id == device_id,
            AppPushDelivery.state.in_((DELIVERY_QUEUED, DELIVERY_RUNNING)),
        ]
        if exclude_delivery_id:
            conditions.append(AppPushDelivery.id != exclude_delivery_id)
        broadcast_ids = tuple(
            int(value)
            for value in (
                await session.execute(
                    select(AppPushDelivery.broadcast_delivery_id).where(
                        *conditions,
                        AppPushDelivery.kind == "broadcast",
                        AppPushDelivery.broadcast_delivery_id.is_not(None),
                    )
                )
            )
            .scalars()
            .all()
            if value is not None
        )
        await session.execute(
            update(AppPushDelivery)
            .where(*conditions)
            .values(
                state=DELIVERY_SKIPPED,
                error_code=reason[:64],
                lease_token=None,
                lease_until=None,
                updated_at=now,
            )
        )
        return broadcast_ids

    async def upsert_device(
        self,
        *,
        user_id: int,
        token: str,
        platform: str = "android",
        transport: str = "fcm",
        hwid_token: str | None = None,
        device_label: str = "",
        app_version: str = "",
        app_flavor: str = "",
        locale: str = "",
        now: datetime | None = None,
    ) -> tuple[DeviceRecord, str, tuple[int, ...]]:
        moment = now or datetime.now(UTC)
        cleaned_token = str(token or "").strip()
        if not cleaned_token:
            raise ValueError("Push token is required")
        normalized_platform = normalize_platform(platform)
        normalized_transport = normalize_transport(transport)
        normalized_flavor = normalize_flavor(app_flavor)
        digest = token_hash(cleaned_token)
        hwid_value = str(hwid_token or "").strip()[:64] or None
        label_value = str(device_label or "").strip()[:120]
        version_value = str(app_version or "").strip()[:32]
        locale_value = str(locale or "").strip()[:16]

        token_lock = f"token:{digest}"
        async with device_transaction(self.session_factory, token_lock) as guard:
            session = guard.session
            row_id = await session.scalar(
                select(AppPushDevice.id).where(AppPushDevice.token_hash == digest)
            )
            existing: AppPushDevice | None = None
            if row_id is not None:
                await guard.acquire(str(row_id))
                existing = (
                    await session.execute(
                        select(AppPushDevice)
                        .where(AppPushDevice.id == str(row_id))
                        .with_for_update()
                    )
                ).scalar_one_or_none()

            skipped_broadcasts: tuple[int, ...] = ()
            if existing is None:
                record = AppPushDevice(
                    id=secrets.token_hex(16),
                    user_id=int(user_id),
                    platform=normalized_platform,
                    transport=normalized_transport,
                    token_hash=digest,
                    token_ciphertext=self.encrypt_token(cleaned_token),
                    hwid_token=hwid_value,
                    device_label=label_value,
                    app_version=version_value,
                    app_flavor=normalized_flavor,
                    locale=locale_value,
                    created_at=moment,
                    last_seen_at=moment,
                )
                session.add(record)
                outcome = REGISTER_NEW
            else:
                reassigned = int(existing.user_id) != int(user_id)
                if reassigned:
                    skipped_broadcasts = await self._skip_device_deliveries(
                        session,
                        str(existing.id),
                        "account_reassigned",
                        now=moment,
                    )
                    outcome = REGISTER_REASSIGNED
                else:
                    outcome = REGISTER_UPDATED
                existing.user_id = int(user_id)
                existing.platform = normalized_platform
                existing.transport = normalized_transport
                existing.token_ciphertext = self.encrypt_token(cleaned_token)
                if reassigned:
                    # Never carry previous-account metadata across an account switch.
                    existing.hwid_token = hwid_value
                    existing.device_label = label_value
                    existing.app_version = version_value
                    existing.app_flavor = normalized_flavor
                    existing.locale = locale_value
                else:
                    if hwid_value is not None:
                        existing.hwid_token = hwid_value
                    if label_value:
                        existing.device_label = label_value
                    if version_value:
                        existing.app_version = version_value
                    if normalized_flavor:
                        existing.app_flavor = normalized_flavor
                    if locale_value:
                        existing.locale = locale_value
                existing.revoked_at = None
                existing.last_seen_at = moment
                record = existing
            await session.flush()
            stored = self._device_record(record)
        return stored, outcome, skipped_broadcasts

    @staticmethod
    def _device_record(record: AppPushDevice) -> DeviceRecord:
        return DeviceRecord(
            id=str(record.id),
            user_id=int(record.user_id),
            platform=str(record.platform or "android"),
            transport=str(record.transport or "fcm"),
            token_hash=str(record.token_hash),
            hwid_token=str(record.hwid_token) if record.hwid_token else None,
            device_label=str(record.device_label or ""),
            app_version=str(record.app_version or ""),
            app_flavor=str(record.app_flavor or ""),
            locale=str(record.locale or ""),
            created_at=_as_utc(record.created_at),
            last_seen_at=_as_utc(record.last_seen_at),
            revoked_at=_as_utc(record.revoked_at) if record.revoked_at else None,
        )

    async def list_active_devices(
        self,
        user_id: int,
        *,
        transports: tuple[str, ...] | None = None,
    ) -> tuple[AppPushDevice, ...]:
        async with self.session_factory() as session:
            stmt = select(AppPushDevice).where(
                AppPushDevice.user_id == int(user_id),
                AppPushDevice.revoked_at.is_(None),
            )
            if transports:
                stmt = stmt.where(AppPushDevice.transport.in_(tuple(transports)))
            rows = (await session.execute(stmt.order_by(AppPushDevice.created_at.asc()))).scalars()
            return tuple(rows.all())

    async def list_devices(self, user_id: int) -> tuple[DeviceRecord, ...]:
        rows = await self.list_active_devices(user_id)
        return tuple(self._device_record(row) for row in rows)

    async def find_device_by_id(self, device_id: str) -> AppPushDevice | None:
        async with self.session_factory() as session:
            return (
                await session.execute(
                    select(AppPushDevice).where(AppPushDevice.id == str(device_id or "").strip())
                )
            ).scalar_one_or_none()

    async def revoke_device(
        self,
        *,
        user_id: int,
        token: str = "",
        device_id: str = "",
        now: datetime | None = None,
    ) -> RevocationResult:
        moment = now or datetime.now(UTC)
        async with self.session_factory() as session:
            stmt = select(AppPushDevice).where(AppPushDevice.user_id == int(user_id))
            if device_id:
                stmt = stmt.where(AppPushDevice.id == str(device_id).strip())
            elif token:
                stmt = stmt.where(AppPushDevice.token_hash == token_hash(token))
            else:
                return RevocationResult(False)
            found_id = await session.scalar(stmt.with_only_columns(AppPushDevice.id))
        if found_id is None:
            return RevocationResult(False)
        async with device_transaction(self.session_factory, str(found_id)) as guard:
            session = guard.session
            record = await session.get(AppPushDevice, found_id)
            if record is None or int(record.user_id) != int(user_id):
                return RevocationResult(False)
            record.revoked_at = moment
            skipped = await self._skip_device_deliveries(
                session,
                str(record.id),
                "revoked",
                now=moment,
            )
            return RevocationResult(
                True,
                device_id=str(record.id),
                broadcast_delivery_ids=skipped,
            )

    async def revoke_device_id(
        self,
        device_id: str,
        *,
        reason: str,
        now: datetime | None = None,
        exclude_delivery_id: str = "",
        session: AsyncSession | None = None,
    ) -> tuple[bool, tuple[int, ...]]:
        moment = now or datetime.now(UTC)
        if session is None:
            async with device_transaction(self.session_factory, device_id) as guard:
                return await self.revoke_device_id(
                    device_id,
                    reason=reason,
                    now=moment,
                    exclude_delivery_id=exclude_delivery_id,
                    session=guard.session,
                )
        record = (
            await session.execute(
                select(AppPushDevice).where(AppPushDevice.id == str(device_id)).with_for_update()
            )
        ).scalar_one_or_none()
        if record is None:
            return False, ()
        record.revoked_at = moment
        skipped = await self._skip_device_deliveries(
            session,
            str(record.id),
            reason,
            now=moment,
            exclude_delivery_id=exclude_delivery_id,
        )
        return True, skipped

    async def enqueue_notification(
        self,
        *,
        user_id: int,
        device_id: str,
        occurrence_id: str,
        category: str,
        event_type: str,
        title: str,
        body: str,
        route: str,
        tag: str | None,
        priority: str | None = None,
        now: datetime | None = None,
    ) -> bool:
        moment = now or datetime.now(UTC)
        resolved_event = event_type_for(occurrence_id, event_type)
        resolved_priority = priority or priority_for(category, resolved_event)
        async with self.session_factory() as session:
            existing = (
                await session.execute(
                    select(AppPushDelivery.id).where(
                        AppPushDelivery.occurrence_id == str(occurrence_id),
                        AppPushDelivery.device_id == str(device_id),
                    )
                )
            ).scalar_one_or_none()
            if existing is not None:
                return False
            session.add(
                AppPushDelivery(
                    id=secrets.token_hex(16),
                    kind="notification",
                    user_id=int(user_id),
                    device_id=str(device_id),
                    occurrence_id=str(occurrence_id)[:128],
                    category=str(category or "subscriptions")[:32],
                    event_type=resolved_event[:64],
                    title=str(title)[:160],
                    body=str(body)[:300],
                    route=str(route)[:512],
                    tag=(str(tag)[:64] if tag else None),
                    priority=resolved_priority[:16],
                    state=DELIVERY_QUEUED,
                    attempts=0,
                    max_attempts=DEFAULT_MAX_ATTEMPTS,
                    next_attempt_at=moment,
                    created_at=moment,
                    updated_at=moment,
                )
            )
            try:
                await session.commit()
            except IntegrityError:
                await session.rollback()
                return False
        return True

    async def enqueue_broadcast_push(
        self,
        *,
        broadcast_id: int,
        broadcast_delivery_id: int,
        user_id: int,
        device_id: str,
        title: str,
        body: str,
        route: str,
        now: datetime | None = None,
    ) -> bool:
        moment = now or datetime.now(UTC)
        safe_title, safe_body = sanitize_app_push_content(
            title,
            body,
            fallback_title=str(getattr(self.settings, "WEBAPP_TITLE", "") or ""),
        )
        safe_route = normalize_app_push_route(route, self.settings)
        occurrence_id = f"broadcast:{int(broadcast_id)}"
        async with self.session_factory() as session:
            existing = (
                await session.execute(
                    select(AppPushDelivery.id).where(
                        AppPushDelivery.broadcast_delivery_id == int(broadcast_delivery_id)
                    )
                )
            ).scalar_one_or_none()
            if existing is not None:
                return False
            session.add(
                AppPushDelivery(
                    id=secrets.token_hex(16),
                    kind="broadcast",
                    user_id=int(user_id),
                    device_id=str(device_id),
                    occurrence_id=occurrence_id,
                    broadcast_id=int(broadcast_id),
                    broadcast_delivery_id=int(broadcast_delivery_id),
                    category="marketing",
                    event_type="broadcast",
                    title=safe_title,
                    body=safe_body,
                    route=safe_route,
                    tag=push_tag_for(occurrence_id),
                    priority="normal",
                    state=DELIVERY_QUEUED,
                    attempts=0,
                    max_attempts=DEFAULT_MAX_ATTEMPTS,
                    next_attempt_at=moment,
                    created_at=moment,
                    updated_at=moment,
                )
            )
            try:
                await session.commit()
            except IntegrityError:
                await session.rollback()
                return False
        return True

    async def record_broadcast_failure(
        self,
        *,
        broadcast_id: int,
        broadcast_delivery_id: int,
        user_id: int,
        error_code: str = "enqueue_failed",
        now: datetime | None = None,
    ) -> bool:
        moment = now or datetime.now(UTC)
        async with self.session_factory() as session:
            existing = (
                await session.execute(
                    select(AppPushDelivery.id).where(
                        AppPushDelivery.broadcast_delivery_id == int(broadcast_delivery_id)
                    )
                )
            ).scalar_one_or_none()
            if existing is not None:
                return False
            session.add(
                AppPushDelivery(
                    id=secrets.token_hex(16),
                    kind="broadcast",
                    user_id=int(user_id),
                    device_id="",
                    broadcast_id=int(broadcast_id),
                    broadcast_delivery_id=int(broadcast_delivery_id),
                    category="marketing",
                    event_type="broadcast",
                    title="",
                    body="",
                    route="/",
                    tag=None,
                    priority="normal",
                    state=DELIVERY_FAILED,
                    attempts=0,
                    max_attempts=0,
                    next_attempt_at=moment,
                    error_code=str(error_code)[:64],
                    created_at=moment,
                    updated_at=moment,
                )
            )
            try:
                await session.commit()
            except IntegrityError:
                await session.rollback()
                return False
        return True

    async def claim_due_deliveries(
        self,
        *,
        now: datetime | None = None,
        batch_size: int = CLAIM_BATCH_SIZE,
    ) -> tuple[ClaimedAppDelivery, ...]:
        moment = now or datetime.now(UTC)
        lease_until = moment + timedelta(seconds=LEASE_SECONDS)
        async with self.session_factory() as session, session.begin():
            stmt = (
                select(AppPushDelivery)
                .where(
                    or_(
                        and_(
                            AppPushDelivery.state == DELIVERY_QUEUED,
                            AppPushDelivery.next_attempt_at <= moment,
                        ),
                        and_(
                            AppPushDelivery.state == DELIVERY_RUNNING,
                            or_(
                                AppPushDelivery.lease_until.is_(None),
                                AppPushDelivery.lease_until <= moment,
                            ),
                        ),
                    )
                )
                .order_by(
                    AppPushDelivery.next_attempt_at.asc(),
                    AppPushDelivery.created_at.asc(),
                )
                .limit(max(1, int(batch_size)))
            )
            if session.bind is not None and session.bind.dialect.name == "postgresql":
                stmt = stmt.with_for_update(skip_locked=True)
            rows = list((await session.execute(stmt)).scalars().all())
            claimed: list[ClaimedAppDelivery] = []
            for row in rows:
                token = secrets.token_hex(16)
                row.state = DELIVERY_RUNNING
                row.attempts = int(row.attempts or 0) + 1
                row.lease_token = token
                row.lease_until = lease_until
                row.updated_at = moment
                claimed.append(
                    ClaimedAppDelivery(
                        id=str(row.id),
                        kind=str(row.kind),
                        user_id=int(row.user_id),
                        device_id=str(row.device_id),
                        occurrence_id=str(row.occurrence_id) if row.occurrence_id else None,
                        broadcast_id=int(row.broadcast_id) if row.broadcast_id else None,
                        broadcast_delivery_id=(
                            int(row.broadcast_delivery_id)
                            if row.broadcast_delivery_id is not None
                            else None
                        ),
                        category=str(row.category or "subscriptions"),
                        event_type=str(row.event_type or ""),
                        title=str(row.title or ""),
                        body=str(row.body or ""),
                        route=str(row.route or "/"),
                        tag=str(row.tag) if row.tag else None,
                        priority=str(row.priority or "normal"),
                        attempts=int(row.attempts),
                        max_attempts=int(row.max_attempts or DEFAULT_MAX_ATTEMPTS),
                        lease_token=token,
                    )
                )
        return tuple(claimed)

    async def list_unreported_broadcast_callbacks(
        self,
        *,
        limit: int = CLAIM_BATCH_SIZE,
    ) -> tuple[CallbackCandidate, ...]:
        async with self.session_factory() as session:
            rows = (
                await session.execute(
                    select(
                        AppPushDelivery.id,
                        AppPushDelivery.broadcast_delivery_id,
                        AppPushDelivery.state,
                        AppPushDelivery.error_code,
                    )
                    .where(
                        AppPushDelivery.kind == "broadcast",
                        AppPushDelivery.broadcast_delivery_id.is_not(None),
                        AppPushDelivery.callback_reported_at.is_(None),
                        AppPushDelivery.state.in_(
                            (DELIVERY_SENT, DELIVERY_FAILED, DELIVERY_SKIPPED)
                        ),
                    )
                    .order_by(AppPushDelivery.updated_at.asc())
                    .limit(max(1, int(limit)))
                )
            ).all()
        return tuple(
            CallbackCandidate(
                id=str(row.id),
                broadcast_delivery_id=int(row.broadcast_delivery_id),
                state=str(row.state),
                error_code=str(row.error_code or ""),
            )
            for row in rows
            if row.broadcast_delivery_id is not None
        )

    async def mark_callback_reported(
        self,
        delivery_id: str,
        *,
        now: datetime | None = None,
    ) -> None:
        moment = now or datetime.now(UTC)
        async with self.session_factory() as session, session.begin():
            await session.execute(
                update(AppPushDelivery)
                .where(AppPushDelivery.id == str(delivery_id))
                .values(callback_reported_at=moment, updated_at=moment)
            )

    async def mark_failed(
        self,
        delivery_id: str,
        lease_token: str,
        reason: str,
        *,
        now: datetime | None = None,
    ) -> bool:
        moment = now or datetime.now(UTC)
        async with self.session_factory() as session, session.begin():
            result = await session.execute(
                update(AppPushDelivery)
                .where(
                    AppPushDelivery.id == str(delivery_id),
                    AppPushDelivery.lease_token == lease_token,
                )
                .values(
                    state=DELIVERY_FAILED,
                    error_code=str(reason)[:64],
                    lease_token=None,
                    lease_until=None,
                    updated_at=moment,
                )
            )
            return bool(result.rowcount)

    async def mark_skipped(
        self,
        delivery_id: str,
        lease_token: str,
        reason: str,
        *,
        now: datetime | None = None,
    ) -> bool:
        moment = now or datetime.now(UTC)
        async with self.session_factory() as session, session.begin():
            result = await session.execute(
                update(AppPushDelivery)
                .where(
                    AppPushDelivery.id == str(delivery_id),
                    AppPushDelivery.lease_token == lease_token,
                )
                .values(
                    state=DELIVERY_SKIPPED,
                    error_code=str(reason)[:64],
                    lease_token=None,
                    lease_until=None,
                    updated_at=moment,
                )
            )
            return bool(result.rowcount)

    async def reschedule(
        self,
        delivery_id: str,
        lease_token: str,
        *,
        attempts: int,
        now: datetime | None = None,
    ) -> bool:
        moment = now or datetime.now(UTC)
        delay_seconds = min(2 ** max(1, int(attempts)), 60 * 60)
        async with self.session_factory() as session, session.begin():
            result = await session.execute(
                update(AppPushDelivery)
                .where(
                    AppPushDelivery.id == str(delivery_id),
                    AppPushDelivery.lease_token == lease_token,
                )
                .values(
                    state=DELIVERY_QUEUED,
                    next_attempt_at=moment + timedelta(seconds=delay_seconds),
                    lease_token=None,
                    lease_until=None,
                    updated_at=moment,
                )
            )
            return bool(result.rowcount)


__all__ = [
    "CLAIM_BATCH_SIZE",
    "DEFAULT_MAX_ATTEMPTS",
    "DELIVERY_FAILED",
    "DELIVERY_QUEUED",
    "DELIVERY_RUNNING",
    "DELIVERY_SENT",
    "DELIVERY_SKIPPED",
    "DESKTOP_PLATFORMS",
    "LEASE_SECONDS",
    "REGISTER_NEW",
    "REGISTER_REASSIGNED",
    "REGISTER_UPDATED",
    "VALID_FLAVORS",
    "VALID_PLATFORMS",
    "VALID_TRANSPORTS",
    "AppPushStorageError",
    "AppPushStore",
    "CallbackCandidate",
    "ClaimedAppDelivery",
    "DeviceRecord",
    "RevocationResult",
    "decrypt_token",
    "encrypt_token",
    "normalize_flavor",
    "normalize_platform",
    "normalize_transport",
    "token_hash",
]
