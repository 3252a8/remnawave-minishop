import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from urllib.parse import parse_qs, urlsplit

import pytest
from aiohttp import web
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from bot.app.web.webapp import auth_oauth
from bot.app.web.webapp.auth_common import _telegram_oauth_redirect_url
from bot.app.web.webapp_auth import create_webapp_session_token, verify_webapp_session_token
from bot.infra import events
from bot.infra.event_payloads import AccountTelegramLinkedPayload
from db.base import Base
from db.models import User
from db.reward_models import LoginRewardMethod, RewardGrant


def _settings() -> SimpleNamespace:
    return SimpleNamespace(
        TELEGRAM_ENABLED=True,
        TELEGRAM_LOGIN_ENABLED=True,
        BOT_TOKEN="42:secret",
        TELEGRAM_OAUTH_CLIENT_ID=42,
        TELEGRAM_OAUTH_CLIENT_SECRET="client-secret",
        TELEGRAM_OAUTH_REQUEST_ACCESS="write",
        WEBAPP_LOGIN_TOKEN_TTL_SECONDS=600,
        WEBAPP_SESSION_SECRET="session-secret",
        WEBAPP_SESSION_TTL_SECONDS=3600,
        WEBAPP_AUTH_MAX_AGE_SECONDS=3600,
        SUBSCRIPTION_MINI_APP_URL="https://app.example.test/",
    )


def _request(settings: SimpleNamespace, *, user_id: int = -100) -> SimpleNamespace:
    return SimpleNamespace(
        app={"settings": settings},
        query={"purpose": "link"},
        headers={},
        cookies={"rw_webapp_session": create_webapp_session_token(settings, user_id)},
    )


@pytest.mark.parametrize("failure", ["not_configured", "disabled"])
def test_link_start_failure_returns_to_security(failure: str) -> None:
    settings = _settings()
    if failure == "disabled":
        settings.TELEGRAM_LOGIN_ENABLED = False
    else:
        settings.TELEGRAM_OAUTH_CLIENT_SECRET = None
    with pytest.raises(web.HTTPFound) as raised:
        asyncio.run(auth_oauth.telegram_oauth_start_route(_request(settings)))
    assert raised.value.location == f"/settings/security?telegram_auth={failure}"


@pytest.mark.parametrize(
    ("previous_telegram_id", "banned"),
    [(None, False), (42, False), (None, True)],
)
def test_link_callback_round_trips_signed_state_and_keeps_email_account(
    previous_telegram_id: int | None, banned: bool
) -> None:
    settings = _settings()
    request = _request(settings)
    with pytest.raises(web.HTTPFound) as started:
        asyncio.run(auth_oauth.telegram_oauth_start_route(request))
    query = parse_qs(urlsplit(str(started.value.location)).query)
    request.cookies["rw_tg_oauth_state"] = started.value.cookies["rw_tg_oauth_state"].value
    request.query = {"state": query["state"][0], "code": "authorization-code"}
    user = User(
        user_id=-100,
        email="alice@example.test",
        telegram_id=previous_telegram_id,
        language_code="en",
        is_banned=banned,
    )

    settings.LINK_REWARD_TELEGRAM_ENABLED = True
    settings.LINK_REWARD_REQUIRES_PAID_SUBSCRIPTION = True
    settings.LINK_REWARD_TELEGRAM_DAYS = 1
    settings.LINK_REWARD_TELEGRAM_REGULAR_GB = settings.LINK_REWARD_TELEGRAM_PREMIUM_GB = 0

    async def callback_with_history():
        engine = create_async_engine("sqlite+aiosqlite:///:memory:")
        sessions = async_sessionmaker(engine, expire_on_commit=False)
        try:
            async with engine.begin() as conn:
                await conn.run_sync(Base.metadata.create_all)
            async with sessions.begin() as session:
                session.add(user)
            with (
                patch.object(auth_oauth, "get_session_factory", return_value=sessions),
                pytest.raises(web.HTTPFound) as redirect,
            ):
                await auth_oauth.telegram_oauth_callback_route(request)
            async with sessions() as session:
                assert await session.scalar(
                    select(func.count()).select_from(LoginRewardMethod)
                ) == int(not banned)
                reward = (await session.scalars(select(RewardGrant))).one_or_none()
                if not banned and previous_telegram_id is None:
                    assert reward is not None
                    assert reward.status == "awaiting_payment"
                else:
                    assert reward is None
            return redirect.value, reward.id if reward else None
        finally:
            await engine.dispose()

    with (
        patch.object(
            auth_oauth, "_exchange_telegram_oauth_code", AsyncMock(return_value={"id_token": "jwt"})
        ),
        patch.object(
            auth_oauth, "validate_telegram_oauth_id_token", AsyncMock(return_value={"id": 42})
        ) as validate,
        patch.object(events, "emit_model", AsyncMock()) as emit,
        patch.object(
            auth_oauth, "_grant_deferred_referral_welcome_bonus_after_telegram_link", AsyncMock()
        ),
        patch.object(auth_oauth, "_invalidate_webapp_user_caches", AsyncMock()),
        patch.object(auth_oauth, "_probe_telegram_notifications_for_user_id", AsyncMock()),
    ):
        finished, reward_grant_id = asyncio.run(callback_with_history())
    if banned:
        assert finished.location == "/settings/security?telegram_auth=banned"
        emit.assert_not_awaited()
        return

    assert finished.location == "/settings/security?telegram_auth=success"
    emit.assert_awaited_once_with(
        AccountTelegramLinkedPayload(
            user_id=-100,
            telegram_id=42,
            first_link=previous_telegram_id is None,
            reward_grant_id=reward_grant_id,
            email="alice@example.test",
        )
    )
    assert validate.await_args is not None
    assert validate.await_args.kwargs["expected_nonce"] == query["nonce"][0]
    token = finished.cookies["rw_webapp_session"].value
    assert verify_webapp_session_token(settings, token) == -100
    assert finished.cookies["rw_tg_oauth_state"]["max-age"] == "0"


@pytest.mark.parametrize("state_failure", ["missing", "tampered", "mismatch"])
def test_invalid_state_returns_to_authenticated_security_without_linking(
    state_failure: str,
) -> None:
    settings = _settings()
    request = _request(settings)
    with pytest.raises(web.HTTPFound) as started:
        asyncio.run(auth_oauth.telegram_oauth_start_route(request))
    query = parse_qs(urlsplit(str(started.value.location)).query)
    cookie = started.value.cookies["rw_tg_oauth_state"].value
    if state_failure != "missing":
        request.cookies["rw_tg_oauth_state"] = cookie + (
            "tampered" if state_failure == "tampered" else ""
        )
    request.query = {
        "state": query["state"][0] + ("x" if state_failure == "mismatch" else ""),
        "code": "code",
    }
    with (
        patch.object(auth_oauth, "_exchange_telegram_oauth_code", AsyncMock()) as exchange,
        patch.object(auth_oauth, "_link_telegram_to_user", AsyncMock()) as link,
        pytest.raises(web.HTTPFound) as raised,
    ):
        asyncio.run(auth_oauth.telegram_oauth_callback_route(request))
    assert raised.value.location == "/settings/security?telegram_auth=invalid_state"
    exchange.assert_not_awaited()
    link.assert_not_awaited()


def test_security_redirect_allowlist_rejects_external_urls() -> None:
    assert _telegram_oauth_redirect_url("/settings/security", status="success") == (
        "/settings/security?telegram_auth=success"
    )
    assert _telegram_oauth_redirect_url("//other.test/settings/security") == "/"
    assert _telegram_oauth_redirect_url("/settings/security/../../other") == "/"


@pytest.mark.parametrize(
    "path",
    [
        "https://other.test/",
        "//[invalid",
        "https:/other.test/",
        "//other.test/",
        "/\\other.test/",
        "\\\\other.test/",
        "/%2fother.test/",
        "/checkout/" + "a" * 32 + "/../..//other.test/",
    ],
)
def test_telegram_redirect_rejects_browser_url_variants(path: str) -> None:
    assert _telegram_oauth_redirect_url(path, status="disabled") == "/?telegram_auth=disabled"


def test_telegram_redirect_preserves_checkout_and_encodes_status() -> None:
    path = "/checkout/" + "ab" * 16
    location = urlsplit(_telegram_oauth_redirect_url(path, status="error&next=//other.test/#x"))
    assert location.path == path
    assert not location.scheme and not location.netloc and not location.fragment
    assert parse_qs(location.query) == {"telegram_auth": ["error&next=//other.test/#x"]}


@pytest.mark.parametrize("failure", ["disabled", "not_configured"])
@pytest.mark.parametrize("access_code", ["ab" * 16, "//other.test", "/\\other.test"])
def test_login_start_failure_keeps_redirect_on_shop(failure: str, access_code: str) -> None:
    settings = _settings()
    if failure == "disabled":
        settings.TELEGRAM_LOGIN_ENABLED = False
    else:
        settings.TELEGRAM_OAUTH_CLIENT_SECRET = None
    request = _request(settings)
    request.query = {"purpose": "login", "tariff_access": access_code}
    with pytest.raises(web.HTTPFound) as raised:
        asyncio.run(auth_oauth.telegram_oauth_start_route(request))
    location = urlsplit(str(raised.value.location))
    assert not location.scheme and not location.netloc
    assert location.path == (f"/checkout/{access_code}" if access_code == "ab" * 16 else "/")
    assert parse_qs(location.query) == {"telegram_auth": [failure]}
