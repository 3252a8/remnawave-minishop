"""Contract pins for the built-in app_push plugin and split push preferences."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

from aiohttp import web
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from pydantic import SecretStr
from sqlalchemy import create_engine, inspect, text

from bot.app.web.admin_settings_manifest import get_field_by_key
from bot.app.web.route_contracts import USER_SECURITY, get_contracts
from bot.app.web.webapp.notification_preference_schemas import (
    NotificationPreferencesOut,
    NotificationPreferencesPatchBody,
)
from bot.plugins.builtin import BUILTIN_PLUGINS, AppPushPlugin
from bot.plugins.spec import PluginContext
from bot.services.user_notification_preferences import UserNotificationPreferences
from db.migrator import MIGRATIONS
from db.migrator.chain_0117_split_push_notification_preferences import (
    CHAIN_0117_SPLIT_PUSH_NOTIFICATION_PREFERENCES,
)
from db.migrator.chain_0118_broadcast_mobile_push_platform import (
    CHAIN_0118_BROADCAST_MOBILE_PUSH_PLATFORM,
)

REPO_ROOT = Path(__file__).resolve().parents[2]


def _fcm_service_account_json(project_id: str = "freeman-test") -> str:
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pem = private_key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    ).decode("ascii")
    return json.dumps(
        {
            "type": "service_account",
            "project_id": project_id,
            "client_email": f"push@{project_id}.iam.gserviceaccount.com",
            "private_key": pem,
            "token_uri": "https://oauth2.googleapis.com/token",
        }
    )


def test_builtin_loader_lists_app_push() -> None:
    names = [plugin.name for plugin in BUILTIN_PLUGINS]
    assert "app_push" in names
    assert names.count("app_push") == 1
    assert issubclass(AppPushPlugin, object)


def test_app_push_plugin_migration_prefix_and_idempotency() -> None:
    plugin = AppPushPlugin()
    migrations = plugin.migrations()
    assert [migration.id for migration in migrations] == ["app_push.0001_initial"]
    engine = create_engine("sqlite://")
    with engine.begin() as connection:
        for migration in migrations:
            migration.upgrade(connection)
            migration.upgrade(connection)
        tables = set(inspect(connection).get_table_names())
        device_columns = {
            column["name"] for column in inspect(connection).get_columns("ext_app_push_devices")
        }
        delivery_columns = {
            column["name"] for column in inspect(connection).get_columns("ext_app_push_deliveries")
        }
    assert "ext_app_push_devices" in tables
    assert "ext_app_push_deliveries" in tables
    assert {"platform", "transport", "token_hash", "token_ciphertext", "hwid_token"} <= (
        device_columns
    )
    assert {"category", "event_type", "route", "priority", "callback_reported_at"} <= (
        delivery_columns
    )


def test_core_migrations_split_push_preferences_and_broadcast_platform() -> None:
    migration_ids = [migration.id for migration in MIGRATIONS]
    assert "0117_split_push_notification_preferences" in migration_ids
    assert "0118_broadcast_mobile_push_platform" in migration_ids

    engine = create_engine("sqlite://")
    with engine.begin() as connection:
        connection.execute(
            text(
                "CREATE TABLE users ("
                "user_id INTEGER PRIMARY KEY, "
                "push_notifications_enabled BOOLEAN NOT NULL DEFAULT TRUE)"
            )
        )
        connection.execute(
            text("INSERT INTO users (user_id, push_notifications_enabled) VALUES (1, 1), (2, 0)")
        )
        connection.execute(text("CREATE TABLE admin_broadcasts (broadcast_id INTEGER PRIMARY KEY)"))

        for migration in (
            *CHAIN_0117_SPLIT_PUSH_NOTIFICATION_PREFERENCES,
            *CHAIN_0118_BROADCAST_MOBILE_PUSH_PLATFORM,
        ):
            migration.upgrade(connection)
            migration.upgrade(connection)

        rows = connection.execute(
            text(
                "SELECT user_id, system_notifications_push_enabled, "
                "marketing_notifications_push_enabled FROM users ORDER BY user_id"
            )
        ).all()
        broadcast_cols = {
            column["name"] for column in inspect(connection).get_columns("admin_broadcasts")
        }

    assert [(int(r[0]), bool(r[1]), bool(r[2])) for r in rows] == [
        (1, True, True),
        (2, False, False),
    ]
    assert "mobile_push_platform" in broadcast_cols


def test_app_push_web_routes_and_contracts_registered() -> None:
    plugin = AppPushPlugin()
    app = web.Application()
    plugin.setup_web(PluginContext(settings=SimpleNamespace()), app, scope="webapp")
    routes = {
        (route.method, route.resource.canonical)
        for route in app.router.routes()
        if route.resource is not None
    }
    assert ("GET", "/api/push/devices/status") in routes
    assert ("POST", "/api/push/devices/register") in routes
    assert ("POST", "/api/push/devices/unregister") in routes
    contracts = get_contracts()
    for handler in (
        "app_push_status_route",
        "app_push_register_route",
        "app_push_unregister_route",
    ):
        assert handler in contracts
        assert contracts[handler].security == USER_SECURITY


def test_split_push_preference_contract_and_legacy_fallback() -> None:
    current = UserNotificationPreferences(
        marketing_email=False,
        marketing_telegram=True,
        system_email=False,
        system_telegram=True,
        system_push=True,
        marketing_push=True,
    )
    marketing_off = NotificationPreferencesPatchBody(marketing_push=False).to_preferences(current)
    assert marketing_off.system_push is True
    assert marketing_off.marketing_push is False
    assert marketing_off.push_enabled is True

    legacy_off = NotificationPreferencesPatchBody(push=False).to_preferences(current)
    assert legacy_off.system_push is False
    assert legacy_off.marketing_push is False
    assert legacy_off.push_enabled is False

    mixed = NotificationPreferencesPatchBody(
        push=False,
        system_push=True,
    ).to_preferences(current)
    assert mixed.system_push is True
    assert mixed.marketing_push is False
    assert mixed.push_enabled is True

    out = NotificationPreferencesOut.from_user(
        SimpleNamespace(
            marketing_notifications_email_enabled=True,
            marketing_notifications_telegram_enabled=True,
            system_notifications_email_enabled=True,
            system_notifications_telegram_enabled=True,
            push_notifications_enabled=True,
            system_notifications_push_enabled=True,
            marketing_notifications_push_enabled=False,
        )
    )
    assert out.system_push is True
    assert out.marketing_push is False
    assert out.push is True
    assert out.push_notifications_enabled is True


def test_admin_manifest_exposes_app_push_and_locales() -> None:
    keys = (
        "APP_PUSH_ENABLED",
        "FCM_PROJECT_ID",
        "FCM_SERVICE_ACCOUNT_JSON",
        "APP_PUSH_STORAGE_KEY",
        "APP_PUSH_DELIVERY_TTL_SECONDS",
    )
    for key in keys:
        field = get_field_by_key(key)
        assert field is not None
        assert field.subsection == "app_push"
    sa_field = get_field_by_key("FCM_SERVICE_ACCOUNT_JSON")
    storage_field = get_field_by_key("APP_PUSH_STORAGE_KEY")
    ttl_field = get_field_by_key("APP_PUSH_DELIVERY_TTL_SECONDS")
    assert sa_field is not None and sa_field.secret is True and sa_field.allow_empty is True
    assert (
        storage_field is not None
        and storage_field.secret is True
        and storage_field.allow_empty is True
    )
    assert ttl_field is not None and ttl_field.min == 0 and ttl_field.max == 2419200

    for language in ("ru", "en"):
        messages = json.loads((REPO_ROOT / "locales" / f"{language}.json").read_text("utf-8"))
        assert "admin_settings_subsection_app_push" in messages
        assert "admin_broadcast_channel_mobile_push" in messages
        assert "admin_broadcast_channel_reason_app_push_disabled" in messages
        assert "admin_broadcast_channel_reason_app_push_not_configured" in messages
        for key in keys:
            prefix = f"admin_settings_field_{key.lower()}"
            assert f"{prefix}_label" in messages
            assert f"{prefix}_description" in messages


def test_app_push_settings_validates_fcm_service_account(tmp_path: Path) -> None:
    from config.settings import Settings

    sa_json = _fcm_service_account_json("demo-project")
    settings = Settings.model_construct(
        APP_PUSH_ENABLED=True,
        FCM_PROJECT_ID="",
        FCM_SERVICE_ACCOUNT_JSON=SecretStr(sa_json),
    )
    assert settings.app_push_fcm_configured is True
    assert settings.app_push_configured is True
    assert settings.app_push_transports == ("fcm",)

    sa_file = tmp_path / "fcm-sa.json"
    sa_file.write_text(sa_json, encoding="utf-8")
    file_settings = Settings.model_construct(
        APP_PUSH_ENABLED=True,
        FCM_PROJECT_ID="override-project",
        FCM_SERVICE_ACCOUNT_JSON=SecretStr(str(sa_file)),
    )
    assert file_settings.app_push_configured is True

    invalid_settings = Settings.model_construct(
        APP_PUSH_ENABLED=True,
        FCM_PROJECT_ID="demo-project",
        FCM_SERVICE_ACCOUNT_JSON=SecretStr('{"client_email": "x@y", "private_key": "bad"}'),
    )
    assert invalid_settings.app_push_configured is False

    disabled_settings = Settings.model_construct(
        APP_PUSH_ENABLED=False,
        FCM_PROJECT_ID="demo-project",
        FCM_SERVICE_ACCOUNT_JSON=SecretStr(sa_json),
    )
    assert disabled_settings.app_push_configured is False
    assert disabled_settings.app_push_transports == ()
