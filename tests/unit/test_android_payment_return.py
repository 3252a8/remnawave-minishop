import asyncio
import json
from pathlib import Path
from unittest.mock import AsyncMock

import pytest
from aiohttp import web
from aiohttp.test_utils import make_mocked_request

from bot.app.web import subscription_webapp
from bot.app.web.context import set_core_context
from bot.app.web.webapp.payloads import WebAppPaymentCreatePayload
from bot.app.web.webapp.payment_return import (
    ANDROID_APP_RETURN_TARGET,
    ANDROID_ASSETLINKS_PATH,
    PAYMENT_RETURN_PATH,
    android_assetlinks_route,
    parse_sha256_cert_fingerprints,
    payment_return_route,
    resolve_payment_return_url,
)
from bot.payment_providers.platega.config import PlategaConfig
from bot.payment_providers.platega.service import PlategaService
from bot.payment_providers.shared.return_url import (
    current_return_url_override,
    payment_return_url_override,
    resolve_return_url,
)
from bot.payment_providers.yookassa.config import YooKassaConfig
from bot.payment_providers.yookassa.service import YooKassaService
from tests.support.settings_stub import settings_stub

REPO_ROOT = Path(__file__).resolve().parents[2]


def test_parse_sha256_cert_fingerprints_normalizes_formats():
    colon = (
        "aa:bb:cc:dd:ee:ff:00:11:22:33:44:55:66:77:88:99:"
        "aa:bb:cc:dd:ee:ff:00:11:22:33:44:55:66:77:88:99"
    )
    compact = "11223344556677889900aabbccddeeff11223344556677889900aabbccddeeff"
    parsed = parse_sha256_cert_fingerprints(f"  {colon} , {compact}\ninvalid-token\n{colon} ")
    assert parsed == [
        colon.upper(),
        (
            "11:22:33:44:55:66:77:88:99:00:AA:BB:CC:DD:EE:FF:"
            "11:22:33:44:55:66:77:88:99:00:AA:BB:CC:DD:EE:FF"
        ),
    ]


def test_resolve_payment_return_url_only_allows_known_target():
    settings = settings_stub(SUBSCRIPTION_MINI_APP_URL="https://app.lookmaimanengineer.cc/plans")
    request = make_mocked_request("POST", "/api/payments")
    assert (
        resolve_payment_return_url(request, settings, ANDROID_APP_RETURN_TARGET)
        == "https://app.lookmaimanengineer.cc/payment-return?target=android_app"
    )
    assert resolve_payment_return_url(request, settings, None) is None
    assert resolve_payment_return_url(request, settings, "https://evil.example/steal") is None


def test_payload_accepts_android_app_return_target():
    payload = WebAppPaymentCreatePayload.model_validate(
        {"method": "yookassa", "months": 1, "return_target": "android_app"}
    )
    assert payload.return_target == "android_app"
    default_payload = WebAppPaymentCreatePayload.model_validate({"method": "yookassa", "months": 1})
    assert default_payload.return_target is None


def test_return_url_override_is_scoped_and_applies_to_providers():
    assert current_return_url_override() is None
    assert resolve_return_url("https://t.me/mybot") == "https://t.me/mybot"

    yookassa = YooKassaService(
        shop_id="123",
        secret_key="secret",
        configured_return_url="https://t.me/mybot",
        bot_username_for_default_return="mybot",
        settings_obj=settings_stub(),
        config=YooKassaConfig(SHOP_ID="123", SECRET_KEY="secret", RETURN_URL="https://t.me/mybot"),
    )
    platega = PlategaService(
        settings=settings_stub(),
        config=PlategaConfig(MERCHANT_ID="m", SECRET="s", RETURN_URL="https://t.me/mybot"),
        default_return_url="mybot",
        bot=None,
        i18n=None,
        async_session_factory=AsyncMock(),
        subscription_service=None,
        referral_service=None,
    )

    assert yookassa.return_url == "https://t.me/mybot"
    assert platega.return_url == "https://t.me/mybot"
    assert platega.failed_url == "https://t.me/mybot"

    override = "https://app.lookmaimanengineer.cc/payment-return?target=android_app"
    with payment_return_url_override(override):
        assert yookassa.return_url == override
        assert platega.return_url == override
        assert platega.failed_url == override

    assert yookassa.return_url == "https://t.me/mybot"
    assert platega.return_url == "https://t.me/mybot"
    assert current_return_url_override() is None


def test_android_assetlinks_route_serves_valid_json_or_404():
    app = web.Application()
    fingerprint = (
        "AA:BB:CC:DD:EE:FF:00:11:22:33:44:55:66:77:88:99:"
        "AA:BB:CC:DD:EE:FF:00:11:22:33:44:55:66:77:88:99"
    )
    set_core_context(
        app,
        bot=None,
        dp={},
        settings=settings_stub(
            ANDROID_APP_LINK_PACKAGE_NAME="com.freemanvpn.android",
            ANDROID_APP_LINK_SHA256_CERT_FINGERPRINTS=fingerprint,
        ),
        async_session_factory=AsyncMock(),
    )
    request = make_mocked_request("GET", ANDROID_ASSETLINKS_PATH, app=app)
    response = asyncio.run(android_assetlinks_route(request))
    assert response.status == 200
    assert response.content_type == "application/json"
    body = json.loads(response.text or "[]")
    assert body == [
        {
            "relation": ["delegate_permission/common.handle_all_urls"],
            "target": {
                "namespace": "android_app",
                "package_name": "com.freemanvpn.android",
                "sha256_cert_fingerprints": [fingerprint],
            },
        }
    ]

    app_empty = web.Application()
    set_core_context(
        app_empty,
        bot=None,
        dp={},
        settings=settings_stub(ANDROID_APP_LINK_SHA256_CERT_FINGERPRINTS=""),
        async_session_factory=AsyncMock(),
    )
    with pytest.raises(web.HTTPNotFound):
        asyncio.run(
            android_assetlinks_route(
                make_mocked_request("GET", ANDROID_ASSETLINKS_PATH, app=app_empty)
            )
        )


def test_payment_return_route_renders_localized_android_intent_fallback():
    app = web.Application()
    set_core_context(
        app,
        bot=None,
        dp={},
        settings=settings_stub(
            WEBAPP_ENABLED=True,
            DEFAULT_LANGUAGE="ru",
            ANDROID_APP_LINK_PACKAGE_NAME="com.freemanvpn.android",
        ),
        async_session_factory=AsyncMock(),
    )
    request = make_mocked_request("GET", f"{PAYMENT_RETURN_PATH}?target=android_app", app=app)
    request._state["csp_nonce"] = "test-nonce-123"
    response = asyncio.run(payment_return_route(request))
    assert response.status == 200
    assert response.content_type == "text/html"
    assert response.headers["Cache-Control"] == "no-store"
    html_text = response.text or ""
    assert 'nonce="test-nonce-123"' in html_text
    expected_intent = (
        "intent://payment-return#Intent;scheme=freemanvpn;package=com.freemanvpn.android;end"
    )
    assert expected_intent in html_text
    assert "freemanvpn://payment-return" in html_text


def test_routes_and_nginx_register_payment_return_and_assetlinks():
    app = web.Application()
    subscription_webapp.setup_subscription_webapp_routes(app)
    routes = {
        (route.method, route.resource.canonical): route.handler.__name__
        for route in app.router.routes()
        if route.method != "HEAD" and route.resource is not None
    }
    assert routes[("GET", PAYMENT_RETURN_PATH)] == "payment_return_route"
    assert routes[("GET", ANDROID_ASSETLINKS_PATH)] == "android_assetlinks_route"

    nginx_conf = (REPO_ROOT / "deploy/docker/frontend/nginx.conf").read_text(encoding="utf-8")
    assert "location = /payment-return {" in nginx_conf
    assert "location = /.well-known/assetlinks.json {" in nginx_conf
