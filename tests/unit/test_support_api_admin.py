import asyncio
import json
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock

import pytest
from aiohttp import StreamReader, web
from aiohttp.base_protocol import BaseProtocol
from aiohttp.test_utils import make_mocked_request
from pydantic import ValidationError
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from bot.app.web.admin_api_impl import support as admin_support
from bot.app.web.admin_api_impl.support import (
    AdminTicketCreatePayload,
    AdminTicketPatchPayload,
    AdminTicketReplyPayload,
    admin_support_ticket_create_route,
)
from bot.app.web.context import BOT_USERNAME, I18N, SESSION_FACTORY, SETTINGS, SUPPORT_SERVICE
from bot.services.audience_segmentation import AudienceNotFoundError, AudienceUnavailableError
from bot.services.support_message_buttons import decode_support_buttons
from bot.services.support_service import SupportService
from db.activity_models import SupportChangeClock
from db.dal import support_dal
from db.models import Base, User
from db.partner_models import PartnerProfile
from tests.support.settings_stub import settings_stub


def test_admin_patch_payload_accepts_closed_status_and_urgent_priority():
    payload = AdminTicketPatchPayload.model_validate(
        {"status": "closed", "priority": "urgent", "category": "billing"}
    )

    assert payload.status == "closed"
    assert payload.priority == "urgent"


def test_admin_reply_payload_supports_internal_note():
    payload = AdminTicketReplyPayload.model_validate({"body": " note ", "is_internal_note": True})

    assert payload.body == "note"
    assert payload.is_internal_note is True
    assert payload.body_format == "text"
    assert payload.buttons == []


def test_admin_reply_payload_accepts_markup_and_buttons():
    payload = AdminTicketReplyPayload.model_validate(
        {
            "body": "<b>hi</b>",
            "body_format": "html",
            "buttons": [{"kind": "promo_webapp", "label": "Take it", "promo_code": "SAVE"}],
        }
    )

    assert payload.body_format == "html"
    assert payload.buttons[0].promo_code == "SAVE"


def test_admin_reply_payload_rejects_an_unknown_body_format():
    with pytest.raises(ValidationError):
        AdminTicketReplyPayload.model_validate({"body": "hi", "body_format": "markdown"})


def test_admin_reply_payload_caps_the_number_of_buttons():
    with pytest.raises(ValidationError):
        AdminTicketReplyPayload.model_validate(
            {
                "body": "hi",
                "buttons": [
                    {"kind": "url", "label": str(index), "url": "https://x.dev"}
                    for index in range(5)
                ],
            }
        )


def test_admin_create_payload_validates_subject_targets_and_user_ids():
    payload = AdminTicketCreatePayload.model_validate(
        {
            "user_ids": [101],
            "targets": [" active "],
            "subject": " Account notice ",
            "category": "account",
            "priority": "high",
            "body": " <b>Hello</b> ",
            "body_format": "html",
        }
    )

    assert payload.user_ids == [101]
    assert payload.targets == ["active"]
    assert payload.subject == "Account notice"
    assert payload.body == "<b>Hello</b>"
    assert payload.priority == "high"

    with pytest.raises(ValidationError):
        AdminTicketCreatePayload.model_validate({"user_ids": [1], "subject": "   ", "body": "Hi"})

    bounds = AdminTicketCreatePayload.model_validate(
        {"user_ids": [-(1 << 63), (1 << 63) - 1], "subject": "Bounds", "body": "Hi"}
    )
    assert bounds.user_ids == [-(1 << 63), (1 << 63) - 1]
    for bad_uid in (True, False, 1 << 63, -(1 << 63) - 1):
        with pytest.raises(ValidationError):
            AdminTicketCreatePayload.model_validate(
                {"user_ids": [bad_uid], "subject": "Bounds", "body": "Hi"}
            )


def _json_request(app: web.Application, body: dict[str, Any]) -> web.Request:
    raw = json.dumps(body).encode("utf-8")
    loop = asyncio.get_running_loop()
    reader = StreamReader(BaseProtocol(loop), limit=2**16, loop=loop)
    reader.feed_data(raw)
    reader.feed_eof()
    return make_mocked_request(
        "POST",
        "/api/admin/support/tickets",
        headers={"Content-Type": "application/json"},
        payload=reader,
        app=app,
    )


def test_admin_create_ticket_route_single_user_and_group(monkeypatch):
    async def run() -> None:
        engine = create_async_engine("sqlite+aiosqlite:///:memory:")
        try:
            async with engine.begin() as connection:
                await connection.run_sync(Base.metadata.create_all)
            factory = async_sessionmaker(engine, expire_on_commit=False, autoflush=False)
            async with factory() as session:
                session.add_all(
                    [
                        User(user_id=1, first_name="Alice", username="alice", language_code="ru"),
                        User(user_id=2, first_name="Bob", username="bob", language_code="en"),
                        User(user_id=99, first_name="Admin"),
                    ]
                )
                session.add(SupportChangeClock(id=1, cursor=0))
                await session.commit()

            settings = settings_stub(SUBSCRIPTION_MINI_APP_URL="https://app.example.com")
            service = SupportService(factory, settings, None, None)
            notified: list[tuple[int, str]] = []

            async def fake_notify(ticket: Any, message: Any, user: Any) -> None:
                notified.append((int(user.user_id), str(message.body)))

            service.notification_service = SimpleNamespace(
                notify_support_admin_new_ticket=AsyncMock(side_effect=fake_notify)
            )
            scheduled: list[Any] = []
            service._schedule_notification = lambda coro, *_args: scheduled.append(coro)

            class FakeAudienceService:
                async def resolve_targets(self, targets: list[str]) -> list[int]:
                    if targets == ["active"]:
                        return [1, 2]
                    if targets == ["empty"]:
                        return []
                    if targets == ["locked"]:
                        raise AudienceUnavailableError("locked")
                    raise AudienceNotFoundError(targets[0])

            app = web.Application()
            app[SESSION_FACTORY] = factory
            app[SETTINGS] = settings
            app[SUPPORT_SERVICE] = service
            app[I18N] = None
            app[BOT_USERNAME] = "demo_bot"

            monkeypatch.setattr(admin_support, "_require_admin_user_id", lambda _req: 99)
            monkeypatch.setattr(
                admin_support, "_resolve_audience_service", lambda _req: FakeAudienceService()
            )

            app[SETTINGS] = settings_stub(SUPPORT_TICKETS_ENABLED=False)
            disabled = await admin_support_ticket_create_route(
                _json_request(app, {"targets": ["active"], "subject": "Hello", "body": "Hello"})
            )
            assert disabled.status == 403
            assert json.loads(disabled.text or "{}")["error"] == "support_tickets_disabled"
            assert not scheduled
            app[SETTINGS] = settings

            # Single user
            single_resp = await admin_support_ticket_create_route(
                _json_request(
                    app,
                    {
                        "user_ids": [1],
                        "subject": "Personal outreach",
                        "category": "account",
                        "priority": "normal",
                        "body": "Hello {first_name}!",
                        "body_format": "html",
                    },
                )
            )
            assert single_resp.status == 200
            single_data = json.loads(single_resp.text or "{}")
            assert single_data["ok"] is True
            assert single_data["created_count"] == 1
            assert single_data["ticket"]["user"]["username"] == "alice"
            assert single_data["ticket"]["status"] == "awaiting_user"
            assert single_data["ticket"]["unread_user_count"] == 1
            assert len(single_data["ticket_ids"]) == 1

            # Group with overlapping explicit user_id (deduplicated to 2)
            group_resp = await admin_support_ticket_create_route(
                _json_request(
                    app,
                    {
                        "user_ids": [1],
                        "targets": ["active"],
                        "subject": "Group notice",
                        "category": "technical",
                        "priority": "urgent",
                        "body": "Hi {first_name}",
                        "body_format": "html",
                        "buttons": [
                            {"kind": "url", "label": "Status", "url": "https://status.example.com"}
                        ],
                    },
                )
            )
            assert group_resp.status == 200
            group_data = json.loads(group_resp.text or "{}")
            assert group_data["ok"] is True
            assert group_data["created_count"] == 2
            assert group_data["ticket"] is None
            assert len(group_data["ticket_ids"]) == 2

            for coro in scheduled:
                await coro
            scheduled.clear()
            assert notified == [(1, "Hello Alice!"), (1, "Hi Alice"), (2, "Hi Bob")]

            # Validation errors
            validation_cases: list[tuple[dict[str, Any], int, str]] = [
                ({"subject": "X", "body": "Hi"}, 400, "recipients_required"),
                ({"user_ids": [404], "subject": "X", "body": "Hi"}, 404, "user_not_found"),
                ({"targets": ["unknown"], "subject": "X", "body": "Hi"}, 400, "invalid_audience"),
                (
                    {"targets": ["locked"], "subject": "X", "body": "Hi"},
                    403,
                    "audience_unavailable",
                ),
                ({"targets": ["empty"], "subject": "X", "body": "Hi"}, 400, "no_recipients"),
                ({"user_ids": [1], "subject": "X", "body": "   "}, 400, "empty_text"),
                (
                    {"user_ids": [1], "subject": "X", "body": "Hi {bad_code}"},
                    400,
                    "unknown_shortcode",
                ),
                (
                    {
                        "user_ids": [1],
                        "subject": "X",
                        "body": "<script>alert(1)</script>",
                        "body_format": "html",
                    },
                    400,
                    "invalid_telegram_html",
                ),
            ]
            for payload, expected_status, expected_error in validation_cases:
                resp = await admin_support_ticket_create_route(_json_request(app, payload))
                assert resp.status == expected_status
                err = json.loads(resp.text or "{}")
                assert err["error"] == expected_error
        finally:
            for coro in scheduled:
                coro.close()
            await engine.dispose()

    asyncio.run(run())


def test_admin_create_ticket_route_plain_text_shortcodes_int64_and_button_urls(monkeypatch):
    async def run() -> None:
        engine = create_async_engine("sqlite+aiosqlite:///:memory:")
        scheduled: list[Any] = []
        try:
            async with engine.begin() as connection:
                await connection.run_sync(Base.metadata.create_all)
            factory = async_sessionmaker(engine, expire_on_commit=False, autoflush=False)
            async with factory() as session:
                session.add_all(
                    [
                        User(user_id=1, first_name="Alice & <Bob>", username="alice"),
                        User(user_id=2, first_name="Bob", username="bob"),
                        User(user_id=99, first_name="Admin"),
                        PartnerProfile(
                            user_id=1,
                            partner_code="PART1",
                            display_label_snapshot="Alice",
                        ),
                    ]
                )
                session.add(SupportChangeClock(id=1, cursor=0))
                await session.commit()

            settings = settings_stub(SUBSCRIPTION_MINI_APP_URL="https://app.example.com")
            service = SupportService(factory, settings, None, None)
            service.notification_service = SimpleNamespace(
                notify_support_admin_new_ticket=AsyncMock()
            )
            service._schedule_notification = lambda coro, *_args: scheduled.append(coro)

            class FakeAudienceService:
                async def resolve_targets(self, targets: list[str]) -> list[int]:
                    if targets == ["all"]:
                        return [1, 2]
                    raise AudienceNotFoundError(targets[0])

            app = web.Application()
            app[SESSION_FACTORY] = factory
            app[SETTINGS] = settings
            app[SUPPORT_SERVICE] = service
            app[I18N] = None
            app[BOT_USERNAME] = "demo_bot"

            monkeypatch.setattr(admin_support, "_require_admin_user_id", lambda _req: 99)
            monkeypatch.setattr(
                admin_support, "_resolve_audience_service", lambda _req: FakeAudienceService()
            )

            # Plain-text body must not HTML-escape shortcode values.
            text_resp = await admin_support_ticket_create_route(
                _json_request(
                    app,
                    {
                        "user_ids": [1],
                        "subject": "Plain text",
                        "body": "Hello {first_name}!",
                        "body_format": "text",
                    },
                )
            )
            assert text_resp.status == 200
            text_ticket_id = json.loads(text_resp.text or "{}")["ticket_ids"][0]
            async with factory() as session:
                _, msgs = await support_dal.get_ticket(session, text_ticket_id)
                assert msgs[0].body == "Hello Alice & <Bob>!"
                assert msgs[0].body_format == "text"

            # Personalized button URLs validate up front and omit unresolvable per-user links.
            btn_resp = await admin_support_ticket_create_route(
                _json_request(
                    app,
                    {
                        "targets": ["all"],
                        "subject": "Links",
                        "body": "Check links",
                        "buttons": [
                            {"kind": "url", "label": "Partner", "url": "{partner_webapp_link}"},
                            {"kind": "url", "label": "Install", "url": "{install_link}"},
                            {
                                "kind": "url",
                                "label": "Profile",
                                "url": "https://example.com/u/{user_id}",
                            },
                        ],
                    },
                )
            )
            assert btn_resp.status == 200
            btn_data = json.loads(btn_resp.text or "{}")
            assert btn_data["created_count"] == 2
            async with factory() as session:
                _, user1_msgs = await support_dal.get_ticket(session, btn_data["ticket_ids"][0])
                _, user2_msgs = await support_dal.get_ticket(session, btn_data["ticket_ids"][1])
                user1_buttons = decode_support_buttons(user1_msgs[0].buttons)
                user2_buttons = decode_support_buttons(user2_msgs[0].buttons)
                assert [b.label for b in user1_buttons] == ["Partner", "Profile"]
                assert "PART1" in user1_buttons[0].url
                assert user1_buttons[1].url == "https://example.com/u/1"
                assert [(b.label, b.url) for b in user2_buttons] == [
                    ("Profile", "https://example.com/u/2")
                ]

            # Invalid button URL template with shortcode is still rejected.
            bad_btn_resp = await admin_support_ticket_create_route(
                _json_request(
                    app,
                    {
                        "user_ids": [1],
                        "subject": "Bad link",
                        "body": "Hi",
                        "buttons": [{"kind": "url", "label": "Bad", "url": "javascript:{user_id}"}],
                    },
                )
            )
            assert bad_btn_resp.status == 400
            assert json.loads(bad_btn_resp.text or "{}")["error"] == "button_url_invalid"

            # Strict non-bool signed 64-bit bounds for user_ids and user:<id> targets.
            for bad_uid in (True, 1 << 63, -(1 << 63) - 1):
                with pytest.raises(web.HTTPBadRequest) as exc_info:
                    await admin_support_ticket_create_route(
                        _json_request(app, {"user_ids": [bad_uid], "subject": "X", "body": "Hi"})
                    )
                assert exc_info.value.status == 400

            for bad_target in (
                f"user:{1 << 63}",
                f"user:{-(1 << 63) - 1}",
                "user:99999999999999999999",
                "user:true",
            ):
                bad_target_resp = await admin_support_ticket_create_route(
                    _json_request(app, {"targets": [bad_target], "subject": "X", "body": "Hi"})
                )
                assert bad_target_resp.status == 400
        finally:
            for coro in scheduled:
                coro.close()
            await engine.dispose()

    asyncio.run(run())
