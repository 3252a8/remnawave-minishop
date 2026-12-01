"""Lightweight FCM HTTP v1 sender using aiohttp and cryptography RS256 JWTs.

No ``firebase-admin`` SDK is required: service-account JWTs are signed directly
with ``cryptography`` and exchanged for OAuth2 bearer tokens cached in memory
until 5 minutes before expiry. Plaintext device tokens, private keys and OAuth
access tokens are never logged.
"""

from __future__ import annotations

import asyncio
import base64
import json
import logging
import time
from dataclasses import dataclass
from enum import StrEnum
from typing import Any
from urllib.parse import quote

import aiohttp
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa

from config.settings_app_push import FcmServiceAccount, load_fcm_service_account

logger = logging.getLogger(__name__)

FCM_TIMEOUT_SECONDS = 10.0
FCM_RESPONSE_BODY_LIMIT = 4096
FCM_OAUTH_SCOPE = "https://www.googleapis.com/auth/firebase.messaging"
FCM_TOKEN_REFRESH_MARGIN_SECONDS = 300
FCM_JWT_LIFETIME_SECONDS = 3600
_FCM_ENDPOINT_TEMPLATE = "https://fcm.googleapis.com/v1/projects/{project_id}/messages:send"


class AppPushDeliveryStatus(StrEnum):
    SENT = "sent"
    GONE = "gone"
    RETRY = "retry"
    TERMINAL = "terminal"


@dataclass(frozen=True)
class AppPushSendResult:
    status: AppPushDeliveryStatus
    error_code: str = ""

    @property
    def succeeded(self) -> bool:
        return self.status == AppPushDeliveryStatus.SENT


def _b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode("ascii").rstrip("=")


def build_service_account_jwt(
    account: FcmServiceAccount,
    *,
    now: int | None = None,
) -> str:
    """Create a signed RS256 OAuth2 assertion JWT for FCM HTTP v1."""

    issued_at = int(time.time()) if now is None else int(now)
    header = _b64url(
        json.dumps({"alg": "RS256", "typ": "JWT"}, separators=(",", ":")).encode("utf-8")
    )
    claims = _b64url(
        json.dumps(
            {
                "iss": account.client_email,
                "scope": FCM_OAUTH_SCOPE,
                "aud": account.token_uri,
                "iat": issued_at,
                "exp": issued_at + FCM_JWT_LIFETIME_SECONDS,
            },
            separators=(",", ":"),
        ).encode("utf-8")
    )
    signing_input = f"{header}.{claims}".encode("ascii")
    private_key = serialization.load_pem_private_key(
        account.private_key_pem.encode("utf-8"),
        password=None,
    )
    if not isinstance(private_key, rsa.RSAPrivateKey):
        raise ValueError("FCM service account private key must be an RSA key")
    signature = private_key.sign(signing_input, padding.PKCS1v15(), hashes.SHA256())
    return f"{header}.{claims}.{_b64url(signature)}"


def _parse_fcm_error_codes(raw_body: bytes) -> tuple[str, str]:
    """Extract stable ``(status_or_code, fcm_error_code)`` from an FCM error JSON."""

    if not raw_body:
        return "", ""
    try:
        decoded = json.loads(raw_body.decode("utf-8", errors="replace"))
    except json.JSONDecodeError:
        return "", ""
    if not isinstance(decoded, dict):
        return "", ""
    error = decoded.get("error")
    if not isinstance(error, dict):
        return "", ""
    status = str(error.get("status") or "").strip().upper()
    message = str(error.get("message") or "").strip().lower()
    fcm_code = ""
    details = error.get("details")
    if isinstance(details, list):
        for item in details:
            if isinstance(item, dict) and item.get("errorCode"):
                fcm_code = str(item.get("errorCode") or "").strip().upper()
                break
    if not fcm_code and "registration token" in message:
        fcm_code = "INVALID_REGISTRATION_TOKEN"
    return status, fcm_code


def classify_fcm_response(status_code: int, raw_body: bytes) -> AppPushSendResult:
    if 200 <= status_code < 300:
        return AppPushSendResult(AppPushDeliveryStatus.SENT)

    rpc_status, fcm_code = _parse_fcm_error_codes(raw_body)
    if status_code == 404 or fcm_code == "UNREGISTERED" or rpc_status == "NOT_FOUND":
        return AppPushSendResult(AppPushDeliveryStatus.GONE, "token_unregistered")
    if fcm_code == "SENDER_ID_MISMATCH":
        return AppPushSendResult(AppPushDeliveryStatus.GONE, "token_sender_mismatch")
    if status_code == 400 and (
        fcm_code in {"INVALID_ARGUMENT", "INVALID_REGISTRATION_TOKEN"}
        or (rpc_status == "INVALID_ARGUMENT" and b"token" in raw_body.lower())
    ):
        return AppPushSendResult(AppPushDeliveryStatus.GONE, "token_invalid")
    if status_code in {401, 403}:
        return AppPushSendResult(AppPushDeliveryStatus.TERMINAL, f"http_{status_code}")
    if status_code == 429 or 500 <= status_code < 600:
        return AppPushSendResult(AppPushDeliveryStatus.RETRY, f"http_{status_code}")
    return AppPushSendResult(AppPushDeliveryStatus.TERMINAL, f"http_{status_code}")


class _OAuthTokenError(RuntimeError):
    def __init__(self, status: AppPushDeliveryStatus, error_code: str) -> None:
        super().__init__(error_code)
        self.status = status
        self.error_code = error_code


class FcmHttpV1Sender:
    """Async FCM HTTP v1 sender with cached OAuth2 access tokens."""

    def __init__(
        self,
        settings: Any,
        *,
        http_session: aiohttp.ClientSession | None = None,
        timeout_seconds: float = FCM_TIMEOUT_SECONDS,
    ) -> None:
        self.settings = settings
        self._http_session = http_session
        self._owns_session = http_session is None
        self._timeout_seconds = timeout_seconds
        self._access_token: str = ""
        self._token_expires_at: float = 0.0
        self._token_account_key: str = ""
        self._token_lock = asyncio.Lock()

    def _session(self) -> aiohttp.ClientSession:
        if self._http_session is None:
            self._http_session = aiohttp.ClientSession(
                timeout=aiohttp.ClientTimeout(total=self._timeout_seconds),
                trust_env=False,
            )
        return self._http_session

    async def close(self) -> None:
        if self._http_session is not None and self._owns_session:
            await self._http_session.close()
        self._http_session = None

    def _load_account(self) -> FcmServiceAccount | None:
        return load_fcm_service_account(
            getattr(self.settings, "FCM_SERVICE_ACCOUNT_JSON", None),
            project_id_override=str(getattr(self.settings, "FCM_PROJECT_ID", "") or ""),
        )

    def _invalidate_access_token(self) -> None:
        self._access_token = ""
        self._token_expires_at = 0.0

    async def _get_access_token(
        self,
        account: FcmServiceAccount,
        *,
        force_refresh: bool = False,
    ) -> str | None:
        account_key = f"{account.project_id}:{account.client_email}"
        now = time.monotonic()
        if (
            not force_refresh
            and self._access_token
            and self._token_account_key == account_key
            and now < self._token_expires_at - FCM_TOKEN_REFRESH_MARGIN_SECONDS
        ):
            return self._access_token

        async with self._token_lock:
            now = time.monotonic()
            if (
                not force_refresh
                and self._access_token
                and self._token_account_key == account_key
                and now < self._token_expires_at - FCM_TOKEN_REFRESH_MARGIN_SECONDS
            ):
                return self._access_token

            assertion = build_service_account_jwt(account)
            async with self._session().post(
                account.token_uri,
                data={
                    "grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer",
                    "assertion": assertion,
                },
                allow_redirects=False,
                timeout=aiohttp.ClientTimeout(total=self._timeout_seconds),
            ) as response:
                raw_body = await response.content.read(FCM_RESPONSE_BODY_LIMIT)
                if response.status < 200 or response.status >= 300:
                    logger.warning(
                        "FCM OAuth2 token exchange failed with status %s.", response.status
                    )
                    if response.status == 429 or 500 <= response.status < 600:
                        raise _OAuthTokenError(
                            AppPushDeliveryStatus.RETRY, f"oauth_http_{response.status}"
                        )
                    raise _OAuthTokenError(
                        AppPushDeliveryStatus.TERMINAL, f"oauth_http_{response.status}"
                    )
                try:
                    decoded = json.loads(raw_body.decode("utf-8"))
                except (UnicodeDecodeError, json.JSONDecodeError):
                    return None
                access_token = str(decoded.get("access_token") or "").strip()
                expires_in = int(decoded.get("expires_in") or 3600)
                if not access_token:
                    return None
                self._access_token = access_token
                self._token_expires_at = time.monotonic() + max(60, expires_in)
                self._token_account_key = account_key
                return access_token

    async def send(
        self,
        *,
        token: str,
        data: dict[str, str],
        priority: str = "normal",
        collapse_key: str | None = None,
        ttl_seconds: int | None = None,
    ) -> AppPushSendResult:
        account = self._load_account()
        if account is None:
            return AppPushSendResult(AppPushDeliveryStatus.TERMINAL, "configuration_invalid")

        ttl = (
            int(getattr(self.settings, "APP_PUSH_DELIVERY_TTL_SECONDS", 86400) or 0)
            if ttl_seconds is None
            else int(ttl_seconds)
        )
        clamped_ttl = max(0, min(2419200, ttl))
        android_block: dict[str, Any] = {
            "priority": "high" if str(priority).lower() == "high" else "normal",
            "ttl": f"{clamped_ttl}s",
        }
        if collapse_key:
            android_block["collapse_key"] = str(collapse_key)[:64]

        body = {
            "message": {
                "token": str(token),
                "android": android_block,
                "data": {str(k): str(v) for k, v in data.items()},
            }
        }
        endpoint = _FCM_ENDPOINT_TEMPLATE.format(project_id=quote(account.project_id, safe=""))

        for attempt in range(2):
            try:
                access_token = await self._get_access_token(
                    account,
                    force_refresh=(attempt == 1),
                )
            except asyncio.CancelledError:
                raise
            except _OAuthTokenError as exc:
                self._invalidate_access_token()
                return AppPushSendResult(exc.status, exc.error_code)
            except (TimeoutError, aiohttp.ClientError, OSError):
                return AppPushSendResult(AppPushDeliveryStatus.RETRY, "oauth_network_error")
            except ValueError:
                return AppPushSendResult(AppPushDeliveryStatus.TERMINAL, "configuration_invalid")
            if not access_token:
                if attempt == 0:
                    self._invalidate_access_token()
                    continue
                return AppPushSendResult(AppPushDeliveryStatus.TERMINAL, "oauth_failed")

            headers = {
                "Authorization": f"Bearer {access_token}",
                "Content-Type": "application/json; charset=utf-8",
            }
            try:
                async with self._session().post(
                    endpoint,
                    json=body,
                    headers=headers,
                    allow_redirects=False,
                    timeout=aiohttp.ClientTimeout(total=self._timeout_seconds),
                ) as response:
                    raw_body = await response.content.read(FCM_RESPONSE_BODY_LIMIT)
                    classified = classify_fcm_response(response.status, raw_body)
                    if (
                        response.status in {401, 403}
                        and classified.status != AppPushDeliveryStatus.GONE
                        and attempt == 0
                    ):
                        self._invalidate_access_token()
                        continue
                    return classified
            except asyncio.CancelledError:
                raise
            except (TimeoutError, aiohttp.ClientError, OSError):
                return AppPushSendResult(AppPushDeliveryStatus.RETRY, "network_error")

        return AppPushSendResult(AppPushDeliveryStatus.TERMINAL, "oauth_failed")


__all__ = [
    "FCM_OAUTH_SCOPE",
    "FCM_RESPONSE_BODY_LIMIT",
    "FCM_TIMEOUT_SECONDS",
    "AppPushDeliveryStatus",
    "AppPushSendResult",
    "FcmHttpV1Sender",
    "build_service_account_jwt",
    "classify_fcm_response",
]
