"""Authenticated native App Push device routes."""

from __future__ import annotations

import logging
from datetime import datetime
from typing import Any

from aiohttp import web
from pydantic import Field, field_validator

from bot.app.web.context import get_session_factory, get_settings
from bot.app.web.http_contracts import HttpBodyModel, HttpResponseModel
from bot.app.web.request_parsing import parse_body_or_400
from bot.app.web.route_contracts import (
    BOOLEAN_SCHEMA,
    STRING_SCHEMA,
    RouteContract,
    ok_envelope_with,
    schema_ref,
)
from bot.app.web.webapp.common import _json_error, _require_user_id
from bot.app.web.webapp.contract_schemas import user_contract
from bot.app.web.webapp.rate_limits import check_request_limits, client_ip
from bot.app.web.webapp.response_helpers import json_response
from bot.services.user_notification_preferences import UserNotificationPreferences
from db.dal import user_dal

from .provider import app_push_configured, app_push_transports
from .store import (
    VALID_FLAVORS,
    VALID_PLATFORMS,
    VALID_TRANSPORTS,
    AppPushStore,
    token_hash,
)

logger = logging.getLogger(__name__)

MAX_DEVICE_BODY_BYTES = 16 * 1024
MAX_PUSH_TOKEN_LENGTH = 4096
_MAX_LABEL_LENGTH = 120


class AppPushPreferenceOut(HttpResponseModel):
    system_push: bool
    marketing_push: bool


class AppPushDeviceOut(HttpResponseModel):
    id: str
    platform: str
    transport: str
    hwid_token: str | None = None
    device_label: str
    app_version: str
    app_flavor: str
    locale: str
    current: bool
    created_at: datetime | None = None
    last_seen_at: datetime | None = None


class AppPushStatusOut(HttpResponseModel):
    configured: bool
    transports: list[str]
    preference: AppPushPreferenceOut
    devices: list[AppPushDeviceOut]
    current_device_id: str = ""


class AppPushRegisterBody(HttpBodyModel):
    token: str = Field(min_length=1, max_length=MAX_PUSH_TOKEN_LENGTH)
    platform: str = Field(default="android", max_length=16)
    transport: str = Field(default="fcm", max_length=16)
    hwid_token: str | None = Field(default=None, max_length=64)
    device_label: str = Field(default="", max_length=_MAX_LABEL_LENGTH)
    app_version: str = Field(default="", max_length=32)
    app_flavor: str = Field(default="", max_length=16)
    locale: str = Field(default="", max_length=16)

    @field_validator("token")
    @classmethod
    def _clean_token(cls, value: str) -> str:
        cleaned = str(value or "").strip()
        if not cleaned or any(ch.isspace() for ch in cleaned):
            raise ValueError("invalid_token")
        return cleaned

    @field_validator("platform")
    @classmethod
    def _clean_platform(cls, value: str) -> str:
        cleaned = str(value or "android").strip().lower()
        if cleaned not in VALID_PLATFORMS:
            raise ValueError("invalid_platform")
        return cleaned

    @field_validator("transport")
    @classmethod
    def _clean_transport(cls, value: str) -> str:
        cleaned = str(value or "fcm").strip().lower()
        if cleaned not in VALID_TRANSPORTS:
            raise ValueError("invalid_transport")
        return cleaned

    @field_validator("app_flavor")
    @classmethod
    def _clean_flavor(cls, value: str) -> str:
        cleaned = str(value or "").strip().lower()
        if cleaned not in VALID_FLAVORS:
            raise ValueError("invalid_app_flavor")
        return cleaned

    @field_validator("device_label")
    @classmethod
    def _bound_label(cls, value: str) -> str:
        return str(value or "").strip()[:_MAX_LABEL_LENGTH]


class AppPushUnregisterBody(HttpBodyModel):
    token: str | None = Field(default=None, max_length=MAX_PUSH_TOKEN_LENGTH)
    device_id: str | None = Field(default=None, max_length=64)


async def _load_user(request: web.Request, user_id: int) -> Any | None:
    async with get_session_factory(request)() as session:
        return await user_dal.get_user_by_id(session, user_id)


async def _bounded_body(request: web.Request) -> None:
    length = request.content_length
    if length is not None and length > MAX_DEVICE_BODY_BYTES:
        raise web.HTTPRequestEntityTooLarge(
            max_size=MAX_DEVICE_BODY_BYTES,
            actual_size=length,
            text='{"ok": false, "error": "payload_too_large"}',
            content_type="application/json",
        )


async def _rate_limited(request: web.Request, user_id: int, action: str) -> web.Response | None:
    return await check_request_limits(
        request,
        (
            (f"app-push:{action}:user:{int(user_id)}", 30),
            (f"app-push:{action}:ip:{client_ip(request)}", 120),
        ),
        window_seconds=60,
    )


async def _report_pending_broadcast_callbacks(
    request: web.Request,
    settings: Any,
    *,
    has_candidates: bool = True,
) -> None:
    if not has_candidates:
        return
    from .callbacks import report_pending_broadcast_callbacks

    try:
        await report_pending_broadcast_callbacks(settings, get_session_factory(request))
    except Exception:
        logger.exception("Failed to flush App Push broadcast callback outbox.")


async def _status_payload(
    request: web.Request,
    *,
    user_id: int,
    user: Any,
    token: str = "",
    device_id: str = "",
    token_digest: str = "",
) -> AppPushStatusOut:
    settings = get_settings(request)
    configured = app_push_configured(settings)
    transports = list(app_push_transports(settings))
    store = AppPushStore(settings, get_session_factory(request))
    rows = await store.list_devices(user_id)
    target_hash = token_hash(token) if token else str(token_digest or "").strip().lower()
    target_id = str(device_id or "").strip()
    current_id = ""
    if target_id:
        current_id = next((row.id for row in rows if row.id == target_id), "")
    if not current_id and target_hash:
        current_id = next((row.id for row in rows if row.token_hash == target_hash), "")
    prefs = UserNotificationPreferences.from_user(user)
    return AppPushStatusOut(
        configured=configured,
        transports=transports,
        preference=AppPushPreferenceOut(
            system_push=prefs.system_push,
            marketing_push=prefs.marketing_push,
        ),
        devices=[
            AppPushDeviceOut(
                id=row.id,
                platform=row.platform,
                transport=row.transport,
                hwid_token=row.hwid_token,
                device_label=row.device_label,
                app_version=row.app_version,
                app_flavor=row.app_flavor,
                locale=row.locale,
                current=bool(current_id and row.id == current_id),
                created_at=row.created_at,
                last_seen_at=row.last_seen_at,
            )
            for row in rows
        ],
        current_device_id=current_id,
    )


async def app_push_status_route(request: web.Request) -> web.Response:
    user_id = _require_user_id(request)
    limited = await _rate_limited(request, user_id, "status")
    if limited is not None:
        return limited
    user = await _load_user(request, user_id)
    if user is None or user.is_banned:
        return _json_error(403, "access_denied", "Access denied")
    status = await _status_payload(
        request,
        user_id=user_id,
        user=user,
        device_id=str(request.query.get("device_id") or ""),
        token_digest=str(request.query.get("token_hash") or ""),
    )
    return json_response({"ok": True, **status.model_dump(mode="json")})


async def app_push_register_route(request: web.Request) -> web.Response:
    user_id = _require_user_id(request)
    limited = await _rate_limited(request, user_id, "register")
    if limited is not None:
        return limited
    await _bounded_body(request)
    settings = get_settings(request)
    if not app_push_configured(settings):
        return _json_error(503, "app_push_not_configured", "App Push is not available")
    body = await parse_body_or_400(
        request.clone(client_max_size=MAX_DEVICE_BODY_BYTES),
        AppPushRegisterBody,
    )
    if body.transport not in app_push_transports(settings):
        return _json_error(
            503,
            "app_push_transport_unavailable",
            "Requested push transport is not configured",
        )
    user = await _load_user(request, user_id)
    if user is None or user.is_banned:
        return _json_error(403, "access_denied", "Access denied")

    store = AppPushStore(settings, get_session_factory(request))
    try:
        record, outcome, skipped_broadcasts = await store.upsert_device(
            user_id=user_id,
            token=body.token,
            platform=body.platform,
            transport=body.transport,
            hwid_token=body.hwid_token,
            device_label=body.device_label,
            app_version=body.app_version,
            app_flavor=body.app_flavor,
            locale=body.locale,
        )
    except ValueError:
        return _json_error(400, "invalid_device_registration", "Invalid push device registration")
    except Exception:
        logger.exception("Failed to store App Push device for user %s.", user_id)
        return _json_error(500, "app_push_storage_error", "Could not store push device")

    await _report_pending_broadcast_callbacks(
        request,
        settings,
        has_candidates=bool(skipped_broadcasts),
    )
    status = await _status_payload(
        request,
        user_id=user_id,
        user=user,
        device_id=record.id,
    )
    return json_response(
        {
            "ok": True,
            "device_id": record.id,
            "outcome": outcome,
            **status.model_dump(mode="json"),
        }
    )


async def app_push_unregister_route(request: web.Request) -> web.Response:
    user_id = _require_user_id(request)
    limited = await _rate_limited(request, user_id, "unregister")
    if limited is not None:
        return limited
    await _bounded_body(request)
    body = await parse_body_or_400(
        request.clone(client_max_size=MAX_DEVICE_BODY_BYTES),
        AppPushUnregisterBody,
    )
    token = str(body.token or "").strip()
    device_id = str(body.device_id or "").strip()
    if not token and not device_id:
        return _json_error(
            400,
            "device_required",
            "Push token or device id is required",
        )
    user = await _load_user(request, user_id)
    if user is None or user.is_banned:
        return _json_error(403, "access_denied", "Access denied")

    settings = get_settings(request)
    store = AppPushStore(settings, get_session_factory(request))
    revoked = await store.revoke_device(
        user_id=user_id,
        token=token,
        device_id=device_id,
    )
    await _report_pending_broadcast_callbacks(
        request,
        settings,
        has_candidates=bool(revoked.broadcast_delivery_ids),
    )
    status = await _status_payload(request, user_id=user_id, user=user)
    return json_response(
        {
            "ok": True,
            "revoked": revoked.found,
            **status.model_dump(mode="json"),
        }
    )


_APP_PUSH_DEVICE_SCHEMA = schema_ref(AppPushDeviceOut)
_APP_PUSH_PREFERENCE_SCHEMA = schema_ref(AppPushPreferenceOut)
_APP_PUSH_STATUS_FIELDS: dict[str, Any] = {
    "configured": BOOLEAN_SCHEMA,
    "transports": {"type": "array", "items": STRING_SCHEMA},
    "preference": _APP_PUSH_PREFERENCE_SCHEMA,
    "devices": {"type": "array", "items": _APP_PUSH_DEVICE_SCHEMA},
    "current_device_id": STRING_SCHEMA,
}

APP_PUSH_ROUTE_CONTRACTS: dict[str, RouteContract] = {
    "app_push_status_route": user_contract(
        response_schema=ok_envelope_with(_APP_PUSH_STATUS_FIELDS),
        models=(AppPushDeviceOut, AppPushPreferenceOut),
    ),
    "app_push_register_route": user_contract(
        request_model=AppPushRegisterBody,
        response_schema=ok_envelope_with(
            {
                "device_id": STRING_SCHEMA,
                "outcome": STRING_SCHEMA,
                **_APP_PUSH_STATUS_FIELDS,
            }
        ),
        models=(AppPushDeviceOut, AppPushPreferenceOut),
    ),
    "app_push_unregister_route": user_contract(
        request_model=AppPushUnregisterBody,
        response_schema=ok_envelope_with(
            {
                "revoked": BOOLEAN_SCHEMA,
                **_APP_PUSH_STATUS_FIELDS,
            }
        ),
        models=(AppPushDeviceOut, AppPushPreferenceOut),
    ),
}


def register_app_push_contracts() -> None:
    from bot.app.web.route_contracts import register_contract

    for handler_name, contract in APP_PUSH_ROUTE_CONTRACTS.items():
        register_contract(handler_name, contract)


__all__ = [
    "APP_PUSH_ROUTE_CONTRACTS",
    "AppPushDeviceOut",
    "AppPushPreferenceOut",
    "AppPushRegisterBody",
    "AppPushStatusOut",
    "AppPushUnregisterBody",
    "app_push_register_route",
    "app_push_status_route",
    "app_push_unregister_route",
    "register_app_push_contracts",
]
