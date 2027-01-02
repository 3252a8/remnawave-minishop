from __future__ import annotations

import asyncio
import json
import unittest
from types import SimpleNamespace
from typing import cast
from unittest.mock import AsyncMock, patch

import pytest
from aiohttp import web
from sqlalchemy.ext.asyncio import AsyncSession

from bot.app.web.webapp import application as webapp_app
from bot.app.web.webapp_auth import create_webapp_session_token
from bot.services.partner_common import PartnerError
from bot.services.partner_program_service import PartnerProgramService
from bot.services.partner_withdrawal_service import PartnerWithdrawalService
from config.settings import Settings
from config.settings_models import PartnerSettings
from db.dal import partner_dal as partner_dal_module


class _AsyncSessionFactory:
    def __call__(self):
        return self

    async def __aenter__(self):
        return SimpleNamespace()

    async def __aexit__(self, *_args):
        return False


class _Request(SimpleNamespace):
    pass


class WebAppBannedAccessTests(unittest.IsolatedAsyncioTestCase):
    async def test_webapp_banned_user_middleware_enforces_ban_and_allowlist(self) -> None:
        settings = SimpleNamespace(
            WEBAPP_SESSION_SECRET="secret-key-for-tests-only-1234567890",
            BOT_TOKEN="1234567890:AA_test_token_value",
            WEBAPP_SESSION_TTL_SECONDS=3600,
        )
        token = create_webapp_session_token(cast(Settings, settings), 42)
        app = {"settings": settings, "async_session_factory": _AsyncSessionFactory()}
        banned = SimpleNamespace(user_id=42, is_banned=True)
        active = SimpleNamespace(user_id=42, is_banned=False)
        cookies = {"rw_webapp_session": token}

        for path in (
            "/api/partner/withdrawals",
            "/api/partner/withdrawals/7/cancel",
            "/api/partner/applications",
            "/api/account/passkeys/register",
            "/api/account/passkeys/delete",
            "/api/gifts",
            "/api/support/tickets",
            "/api/me",
        ):
            req = _Request(path=path, app=app, headers={}, cookies=cookies)
            handler = AsyncMock(return_value=web.json_response({"ok": True}))
            with patch.object(
                webapp_app.user_dal, "get_user_by_id", AsyncMock(return_value=banned)
            ):
                resp = await webapp_app.webapp_banned_user_middleware(
                    cast(web.Request, req), handler
                )
            self.assertEqual(resp.status, 403)
            assert isinstance(resp, web.Response) and resp.text is not None
            self.assertEqual(json.loads(resp.text)["error"], "access_denied")
            handler.assert_not_awaited()

        for path, req_cookies, user in (
            ("/api/auth/logout", cookies, banned),
            ("/api/bootstrap", cookies, banned),
            ("/api/notification-preferences/unsubscribe", cookies, banned),
            ("/api/gifts/preview", {}, banned),
            ("/api/partner/withdrawals", cookies, active),
        ):
            req = _Request(path=path, app=app, headers={}, cookies=req_cookies)
            handler = AsyncMock(return_value=web.json_response({"ok": True}))
            with patch.object(webapp_app.user_dal, "get_user_by_id", AsyncMock(return_value=user)):
                resp = await webapp_app.webapp_banned_user_middleware(
                    cast(web.Request, req), handler
                )
            self.assertEqual(resp.status, 200)
            handler.assert_awaited_once_with(req)


def test_banned_user_blocked_from_partner_withdrawals_and_applications(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    banned = AsyncMock(return_value=SimpleNamespace(user_id=42, is_banned=True))
    monkeypatch.setattr("bot.services.partner_withdrawal_service.user_dal.get_user_by_id", banned)
    monkeypatch.setattr("bot.services.partner_program_service.user_dal.get_user_by_id", banned)
    create_wd, get_wd, create_app = AsyncMock(), AsyncMock(), AsyncMock()
    monkeypatch.setattr(partner_dal_module, "create_withdrawal", create_wd)
    monkeypatch.setattr(partner_dal_module, "get_withdrawal_by_id", get_wd)
    monkeypatch.setattr(partner_dal_module, "create_application", create_app)

    session = cast(AsyncSession, AsyncMock())
    wd_settings = SimpleNamespace(partner_settings=PartnerSettings(enabled=True))
    wd_service = PartnerWithdrawalService(cast(Settings, wd_settings))
    prog_service = PartnerProgramService(
        cast(Settings, SimpleNamespace(partner_settings=PartnerSettings(enabled=True)))
    )
    reqs = {"card_number": "4111 1111 1111 1111"}
    for coro in (
        wd_service.create_request(
            session,
            user_id=42,
            method_id="card",
            amount_minor=10_000,
            currency="RUB",
            requisites=reqs,
            network=None,
            idempotency_key="banned-create",
        ),
        wd_service.cancel_request(session, user_id=42, withdrawal_id=9),
        prog_service.submit_application(session, user_id=42, message="Join partner program please"),
    ):
        with pytest.raises(PartnerError, match="access_denied") as exc:
            asyncio.run(coro)
        assert exc.value.status == 403
    assert not (create_wd.await_count or get_wd.await_count or create_app.await_count)
