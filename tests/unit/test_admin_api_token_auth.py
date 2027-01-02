import json
import unittest
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, patch

from aiohttp import web

from bot.app.web.admin_api_impl import api_token_auth, users_suspension
from bot.app.web.admin_api_impl.auth import _require_admin_user_id, admin_auth_middleware
from bot.app.web.context import ADMIN_API_TOKEN
from bot.app.web.session import extract_authenticated_user_id
from bot.services import account_roles, subscription_suspension
from bot.services.admin_api_tokens import issue_token
from tests.support.settings_stub import settings_stub

ISSUED = issue_token()


class _Session:
    def __init__(self) -> None:
        self.commit = AsyncMock()


class _SessionFactory:
    def __init__(self) -> None:
        self.session = _Session()

    def __call__(self) -> "_SessionFactory":
        return self

    async def __aenter__(self) -> _Session:
        return self.session

    async def __aexit__(self, *exc_info: object) -> bool:
        return False


class _Request(dict):
    def __init__(self, *, method: str, path: str, secret: str | None) -> None:
        super().__init__()
        self.method = method
        self.path = path
        self.remote = "203.0.113.5"
        self.headers = {"Authorization": f"Bearer {secret}"} if secret else {}
        self.cookies: dict[str, str] = {}
        self.app = {
            "settings": settings_stub(WEBAPP_SESSION_SECRET="s" * 32),
            "async_session_factory": _SessionFactory(),
        }
        self.match_info = SimpleNamespace(
            route=SimpleNamespace(resource=SimpleNamespace(canonical=path))
        )


def _token(**overrides: Any) -> SimpleNamespace:
    values: dict[str, Any] = {
        "token_id": 7,
        "name": "Claude Code",
        "owner_user_id": 42,
        "scopes": ["*:read", "users:write"],
        "expires_at": datetime.now(UTC) + timedelta(days=30),
        "revoked_at": None,
        "last_used_at": None,
    }
    values.update(overrides)
    return SimpleNamespace(**values)


class AdminApiTokenAuthTests(unittest.IsolatedAsyncioTestCase):
    async def _run(
        self,
        request: _Request,
        *,
        token: SimpleNamespace | None,
        is_admin: bool = True,
        handler_status: int = 200,
        handler: Any = None,
    ) -> tuple[web.StreamResponse, AsyncMock, dict[str, AsyncMock]]:
        handler = handler or AsyncMock(
            return_value=web.json_response({"ok": True}, status=handler_status)
        )
        mocks = {
            "get_token_by_hash": AsyncMock(return_value=token),
            "touch_last_used": AsyncMock(),
            "get_user_by_id": AsyncMock(
                return_value=SimpleNamespace(
                    user_id=42, telegram_id=999, is_banned=False, username="boss", first_name="B"
                )
            ),
            "is_admin": AsyncMock(return_value=is_admin),
            "create_message_log": AsyncMock(),
        }
        with (
            patch.object(
                api_token_auth.admin_api_token_dal, "get_token_by_hash", mocks["get_token_by_hash"]
            ),
            patch.object(
                api_token_auth.admin_api_token_dal, "touch_last_used", mocks["touch_last_used"]
            ),
            patch.object(api_token_auth.user_dal, "get_user_by_id", mocks["get_user_by_id"]),
            patch.object(api_token_auth, "is_admin", mocks["is_admin"]),
            patch.object(
                api_token_auth.message_log_dal, "create_message_log", mocks["create_message_log"]
            ),
            patch.object(api_token_auth, "token_client_ip", return_value="203.0.113.5"),
        ):
            response = await admin_auth_middleware(request, handler)
        return response, handler, mocks

    async def test_scoped_token_acts_as_its_owner(self):
        request = _Request(method="GET", path="/api/admin/payments", secret=ISSUED.secret)
        response, handler, mocks = await self._run(request, token=_token())

        self.assertEqual(response.status, 200)
        handler.assert_awaited_once_with(request)
        self.assertTrue(request["admin_authorized"])
        self.assertEqual(request["admin_telegram_id"], 999)
        self.assertEqual(extract_authenticated_user_id(request), 42)
        self.assertEqual(_require_admin_user_id(request), 42)
        self.assertEqual(request[ADMIN_API_TOKEN].token_id, 7)
        mocks["get_token_by_hash"].assert_awaited_once()
        self.assertEqual(mocks["get_token_by_hash"].await_args.args[1], ISSUED.token_hash)
        mocks["touch_last_used"].assert_awaited_once()
        mocks["create_message_log"].assert_not_awaited()

    async def test_successful_write_is_audited_with_the_token_name(self):
        request = _Request(method="POST", path="/api/admin/users/5/extend", secret=ISSUED.secret)
        request.headers["X-Minishop-Via"] = api_token_auth.MCP_VIA_VALUE
        response, _, mocks = await self._run(request, token=_token())

        self.assertEqual(response.status, 200)
        mocks["create_message_log"].assert_awaited_once()
        entry = mocks["create_message_log"].await_args.args[1]
        self.assertEqual(entry["event_type"], "admin_api_token:write")
        self.assertEqual(entry["user_id"], 42)
        self.assertTrue(entry["is_admin_event"])
        self.assertIn('api token #7 "Claude Code" via MCP', entry["content"])

    async def test_failed_write_is_not_audited(self):
        request = _Request(method="POST", path="/api/admin/users/5/extend", secret=ISSUED.secret)
        _, _, mocks = await self._run(request, token=_token(), handler_status=400)
        mocks["create_message_log"].assert_not_awaited()

    async def test_missing_scope_is_403_naming_the_scope(self):
        request = _Request(method="POST", path="/api/admin/promos", secret=ISSUED.secret)
        response, handler, _ = await self._run(request, token=_token())

        self.assertEqual(response.status, 403)
        assert isinstance(response, web.Response)
        assert response.text is not None
        body = json.loads(response.text)
        self.assertEqual(body["error"], "insufficient_scope")
        self.assertEqual(body["required_scope"], "promos:write")
        self.assertIn('error="insufficient_scope"', response.headers["WWW-Authenticate"])
        handler.assert_not_awaited()

    async def test_plugin_generation_check_also_applies_to_tokens(self):
        request = _Request(method="GET", path="/api/admin/users", secret=ISSUED.secret)
        request.headers["X-Minishop-Plugin-Generation"] = "stale"
        with (
            patch("bot.app.web.admin_api_impl.auth.read_state", return_value={"generation": 2}),
            self.assertRaises(web.HTTPConflict),
        ):
            await self._run(request, token=_token())

    async def test_plugin_sections_use_the_matched_route_and_explicit_writes(self):
        path = "/api/admin/sample/jobs/5"
        request = _Request(method="POST", path=path, secret=ISSUED.secret)
        route = "/api/admin/sample/jobs/{id}"
        request.match_info.route.resource.canonical = route
        request.app[api_token_auth.EXTERNAL_ADMIN_ROUTES] = {("POST", route)}
        request.headers["X-Minishop-Via"] = "mcp"
        for scopes in (["*"], ["sample.other:write"], ["sample.jobs:read"]):
            response, handler, _ = await self._run(request, token=_token(scopes=scopes))
            self.assertEqual(response.status, 403)
            self.assertEqual(json.loads(response.text)["required_scope"], "sample.jobs:write")
            handler.assert_not_awaited()
        response, _, mocks = await self._run(request, token=_token(scopes=["sample.jobs:write"]))
        self.assertEqual(response.status, 200)
        self.assertNotIn("via MCP", mocks["create_message_log"].await_args.args[1]["content"])

    async def test_roles_and_token_management_are_closed_even_to_full_tokens(self):
        for path in ("/api/admin/roles", "/api/admin/api-tokens", "/api/admin/mcp/other"):
            with self.subTest(path=path):
                request = _Request(method="GET", path=path, secret=ISSUED.secret)
                response, handler, _ = await self._run(request, token=_token(scopes=["*"]))
                self.assertEqual(response.status, 403)
                self.assertEqual(json.loads(response.text)["error"], "api_token_forbidden_area")
                handler.assert_not_awaited()

    async def test_mcp_endpoint_is_open_to_any_valid_token(self):
        request = _Request(method="POST", path="/api/admin/mcp", secret=ISSUED.secret)
        response, handler, mocks = await self._run(request, token=_token(scopes=["payments:read"]))
        self.assertEqual(response.status, 200)
        handler.assert_awaited_once()
        mocks["create_message_log"].assert_not_awaited()

    async def test_unknown_revoked_and_expired_tokens_are_401(self):
        now = datetime.now(UTC)
        for label, token in (
            ("unknown", None),
            ("revoked", _token(revoked_at=now)),
            ("expired", _token(expires_at=now - timedelta(seconds=1))),
        ):
            with self.subTest(label):
                request = _Request(method="GET", path="/api/admin/users", secret=ISSUED.secret)
                response, handler, _ = await self._run(request, token=token)
                self.assertEqual(response.status, 401)
                self.assertIn("invalid_token", response.headers["WWW-Authenticate"])
                handler.assert_not_awaited()
                self.assertNotIn(ADMIN_API_TOKEN, request)

    async def test_malformed_token_is_rejected_before_any_lookup(self):
        request = _Request(method="GET", path="/api/admin/users", secret="msk_short")
        response, _, mocks = await self._run(request, token=_token())
        self.assertEqual(response.status, 401)
        mocks["get_token_by_hash"].assert_not_awaited()

    async def test_token_of_a_former_admin_stops_working(self):
        request = _Request(method="GET", path="/api/admin/users", secret=ISSUED.secret)
        response, handler, _ = await self._run(request, token=_token(), is_admin=False)
        self.assertEqual(response.status, 403)
        handler.assert_not_awaited()

    async def test_tokens_do_not_authenticate_customer_routes(self):
        request = _Request(method="GET", path="/api/me", secret=ISSUED.secret)
        response, handler, mocks = await self._run(request, token=_token())
        self.assertEqual(response.status, 200)
        handler.assert_awaited_once()
        mocks["get_token_by_hash"].assert_not_awaited()
        self.assertIsNone(extract_authenticated_user_id(request))

    async def test_subscription_suspension_enforces_role_hierarchy_and_token_boundary(self):
        factory = _SessionFactory()
        factory.session.execute = AsyncMock()
        factory.session.scalar = AsyncMock(return_value=1)
        err_cls = subscription_suspension.SubscriptionOperationError
        ss = subscription_suspension

        async def run_suspend(
            actor: int, target: int, suspended: bool, roles: set[tuple[int, str]]
        ):
            with (
                patch.object(ss, "acquire_subscription_background_sync_lock", AsyncMock()),
                patch.object(
                    account_roles,
                    "has_role",
                    AsyncMock(side_effect=lambda _s, u, r: (u, r) in roles),
                ),
                patch.object(ss, "lock_subscription", AsyncMock(side_effect=err_cls("not_found"))),
            ):
                await ss.set_subscription_suspended(
                    factory,
                    settings_stub(),
                    SimpleNamespace(),
                    target=target,
                    subscription_id=1,
                    suspended=suspended,
                    actor=actor,
                )

        admin_roles = {(2, account_roles.ROLE_ADMIN), (3, account_roles.ROLE_ADMIN)}
        for suspended in (True, False):
            with self.assertRaisesRegex(err_cls, "forbidden"):
                await run_suspend(2, 3, suspended, admin_roles)

        class _MatchInfo(dict):
            route = SimpleNamespace(
                resource=SimpleNamespace(
                    canonical="/api/admin/users/{user_id}/subscription-suspension"
                )
            )

        for target, roles, suspended, expected_status in (
            (3, {(42, account_roles.ROLE_OWNER), (3, account_roles.ROLE_ADMIN)}, True, 403),
            (3, {(42, account_roles.ROLE_OWNER), (3, account_roles.ROLE_ADMIN)}, False, 403),
            (50, {(42, account_roles.ROLE_OWNER)}, True, 404),
        ):
            req = _Request(
                method="POST",
                path=f"/api/admin/users/{target}/subscription-suspension",
                secret=ISSUED.secret,
            )
            req.app["async_session_factory"] = factory
            req.match_info = _MatchInfo(user_id=str(target))
            body = users_suspension.SubscriptionSuspensionBody(
                subscription_id=1, suspended=suspended
            )
            with (
                patch.object(users_suspension, "parse_body_or_400", AsyncMock(return_value=body)),
                patch.object(
                    users_suspension, "user_panel_service", return_value=SimpleNamespace()
                ),
                patch.object(ss, "acquire_subscription_background_sync_lock", AsyncMock()),
                patch.object(
                    account_roles,
                    "has_role",
                    AsyncMock(side_effect=lambda _s, u, r, m=roles: (u, r) in m),
                ),
                patch.object(ss, "lock_subscription", AsyncMock(side_effect=err_cls("not_found"))),
            ):
                resp, _, _ = await self._run(
                    req,
                    token=_token(),
                    handler=users_suspension.admin_user_subscription_suspension_route,
                )
            self.assertEqual(resp.status, expected_status)


if __name__ == "__main__":
    unittest.main()
