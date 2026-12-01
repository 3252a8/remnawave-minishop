"""Native app push (FCM / future APNs / inbox) settings for the ``app_push`` plugin."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from pydantic import Field, SecretStr

_DEFAULT_FCM_TOKEN_URI = "https://oauth2.googleapis.com/token"


@dataclass(frozen=True)
class FcmServiceAccount:
    project_id: str
    client_email: str
    private_key_pem: str
    token_uri: str = _DEFAULT_FCM_TOKEN_URI


def secret_text(value: Any) -> str:
    if value is None:
        return ""
    getter = getattr(value, "get_secret_value", None)
    if callable(getter):
        return str(getter() or "")
    return str(value or "")


def load_fcm_service_account(
    raw_value: Any,
    *,
    project_id_override: str = "",
) -> FcmServiceAccount | None:
    """Parse an inline JSON string or file path into validated FCM credentials."""

    raw = secret_text(raw_value).strip()
    if not raw:
        return None
    content = raw
    if not raw.startswith("{"):
        path = Path(raw)
        if not path.is_file():
            return None
        try:
            content = path.read_text(encoding="utf-8")
        except OSError:
            return None
    try:
        decoded = json.loads(content)
    except json.JSONDecodeError:
        return None
    if not isinstance(decoded, dict):
        return None
    project_id = str(project_id_override or decoded.get("project_id") or "").strip()
    client_email = str(decoded.get("client_email") or "").strip()
    private_key_pem = str(decoded.get("private_key") or "").strip()
    token_uri = str(decoded.get("token_uri") or _DEFAULT_FCM_TOKEN_URI).strip()
    if not project_id or not client_email or not private_key_pem:
        return None
    if not token_uri.startswith("https://"):
        return None
    try:
        loaded_key = serialization.load_pem_private_key(
            private_key_pem.encode("utf-8"),
            password=None,
        )
    except (TypeError, ValueError):
        return None
    if not isinstance(loaded_key, rsa.RSAPrivateKey):
        return None
    return FcmServiceAccount(
        project_id=project_id,
        client_email=client_email,
        private_key_pem=private_key_pem,
        token_uri=token_uri,
    )


class AppPushSettings:
    APP_PUSH_ENABLED: bool = Field(
        default=False,
        description=(
            "Enable native mobile/desktop push delivery through the built-in app_push plugin "
            "(FCM HTTP v1 for Android and future APNs/inbox transports)."
        ),
    )
    FCM_PROJECT_ID: str = Field(
        default="",
        description="Firebase project ID used for FCM HTTP v1 API delivery.",
    )
    FCM_SERVICE_ACCOUNT_JSON: SecretStr | None = Field(
        default=None,
        description=(
            "Firebase service account JSON (inline string or server file path) for FCM HTTP v1 "
            "OAuth2 token minting. Stored as a secret and never exposed."
        ),
    )
    APP_PUSH_STORAGE_KEY: SecretStr | None = Field(
        default=None,
        description=(
            "Optional secret key used to derive AES-GCM encryption keys for stored push tokens. "
            "Falls back to deriving from FCM credentials or WEBAPP_SESSION_SECRET when empty."
        ),
    )
    APP_PUSH_DELIVERY_TTL_SECONDS: int = Field(
        default=86400,
        ge=0,
        le=2419200,
        description="Retention time for undelivered FCM messages in seconds (0 to 2419200).",
    )

    @property
    def app_push_fcm_configured(self) -> bool:
        """True when App Push is enabled with valid FCM HTTP v1 credentials."""

        if not self.APP_PUSH_ENABLED:
            return False
        return (
            load_fcm_service_account(
                self.FCM_SERVICE_ACCOUNT_JSON,
                project_id_override=str(self.FCM_PROJECT_ID or ""),
            )
            is not None
        )

    @property
    def app_push_configured(self) -> bool:
        """True when at least one native App Push transport is configured."""

        return self.app_push_fcm_configured

    @property
    def app_push_transports(self) -> tuple[str, ...]:
        """Active configured native push transports."""

        transports: list[str] = []
        if self.app_push_fcm_configured:
            transports.append("fcm")
        return tuple(transports)
