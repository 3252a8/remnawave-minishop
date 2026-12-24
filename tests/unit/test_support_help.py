from __future__ import annotations

import asyncio
import json
from collections.abc import Callable, Coroutine
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, patch

import pytest
from aiohttp import web
from aiohttp.test_utils import make_mocked_request
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from bot.app.web.admin_api_impl import document_help as admin_help
from bot.app.web.admin_api_impl import documents as admin_documents
from bot.app.web.admin_api_impl import support as admin_support
from bot.app.web.webapp import support, support_help
from bot.app.web.webapp.payloads import CreateTicketPayload
from bot.app.web.webapp.support_help import MAX_SEARCH_TEXT_LENGTH, markdown_plain_text
from bot.middlewares.i18n import JsonI18n
from bot.services.email_templates import render_support_new_ticket_admin
from bot.services.notification_service import NotificationService
from bot.services.support_service import SupportService
from config.document_help import published_help_article
from config.document_help_file import HelpIndex
from config.documents import MAX_DOCUMENT_BYTES
from config.settings import Settings
from db.activity_models import SupportChangeClock
from db.dal import support_help_dal
from db.models import Base, SupportTicket, User
from tests.support.empty_database import empty_database
from tests.support.settings_stub import settings_stub

LOCALES = Path(__file__).resolve().parents[2] / "locales"
CONNECT = {"id": "connect", "title": "Connecting", "icon": "Plug"}
Handler = Callable[[Any], Coroutine[Any, Any, web.Response]]


class _Request:
    def __init__(
        self, body: dict[str, object] | None = None, slug: str = "", **app: object
    ) -> None:
        self._body = body or {}
        self.match_info = {"slug": slug}
        self.app = {
            "i18n": JsonI18n(str(LOCALES)),
            "async_session_factory": empty_database,
            **app,
        }

    async def json(self) -> dict[str, object]:
        return self._body


def _call(handler: Handler, *args: Any, **kwargs: Any) -> tuple[int, dict[str, Any]]:
    response = asyncio.run(handler(_Request(*args, **kwargs)))
    assert response.text is not None
    return response.status, json.loads(response.text)


@pytest.fixture
def root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    for module in (admin_help, admin_documents, admin_support, support, support_help):
        monkeypatch.setattr(module, "APP_ROOT", tmp_path)
    for module in (admin_help, admin_documents):
        monkeypatch.setattr(module, "_require_admin_user_id", lambda _: 1)
    return tmp_path


def _layout(*slugs: str, revision: str = HelpIndex().revision) -> dict[str, object]:
    return {"topics": [{**CONNECT, "articles": list(slugs)}], "revision": revision}


def _article(slug: str, **overrides: object) -> dict[str, object]:
    return {
        "title": f"About {slug}",
        "slug": slug,
        "markdown": "Lead **text**.\n\n1. Open [the shop](https://example.test/x).\n2. Wait.",
        "help": {"topic": "connect", "action": "install", "enabled": True},
        **overrides,
    }


def test_public_help_lists_only_what_customers_can_open(root: Path) -> None:
    assert _call(support_help.support_help_route) == (
        200,
        {"ok": True, "topics": [], "articles": []},
    )
    _call(admin_help.admin_help_layout_route, _layout())
    _call(admin_documents.admin_document_create_route, _article("install"))
    hidden = {"topic": "connect", "action": "none", "enabled": False}
    _call(admin_documents.admin_document_create_route, _article("draft", help=hidden))
    _call(admin_documents.admin_document_create_route, _article("terms", help=None))

    status, payload = _call(support_help.support_help_route)

    assert status == 200
    assert payload["topics"] == [CONNECT]
    assert payload["articles"] == [
        {
            "slug": "install",
            "title": "About install",
            "topic": "connect",
            "action": "install",
            "link": None,
            "text": "Lead text. Open the shop. Wait.",
        }
    ]


def test_public_help_reports_a_broken_store(root: Path) -> None:
    (root / "data" / "docs").mkdir(parents=True)
    (root / "data" / "docs" / "help.json").write_text("{", encoding="utf-8")
    assert _call(support_help.support_help_route) == (
        503,
        {"ok": False, "error": "help_unavailable"},
    )
    status, payload = _call(admin_documents.admin_documents_list_route)
    assert (status, payload["documents"], payload["help_topics"]) == (200, [], [])


def test_search_text_drops_markup_and_is_cut_at_a_word() -> None:
    text = markdown_plain_text(
        "# Title\n\n> Quote with `code` and snake_case\n\n"
        "- ![Alt](https://example.test/a.png) item\n\n| A | B |\n| --- | --- |\n| one | two |\n\n"
        "```sh\nrun it\n```"
    )
    assert text == "Title Quote with code and snake_case Alt item A B one two run it"
    long = markdown_plain_text("word " * 2000)
    assert len(long) <= MAX_SEARCH_TEXT_LENGTH
    assert long.endswith("word")


def test_hostile_text_is_cleaned_without_reading_it_again_and_again() -> None:
    # Text a pattern would read again from every start if it could run past its line.
    for piece in ("\n", "[", "[a](", "![", "[a](b\n", "_", "a_", ">\n", "- \n", "|", " ", "#"):
        repeated = "word " + piece * (MAX_DOCUMENT_BYTES // len(piece)) + "a"
        assert markdown_plain_text(repeated).startswith("word")
    for pattern in (support_help._LINE_MARK_RE, support_help._FENCE_RE):
        found = pattern.search("\n \n\n```\n") or pattern.search("\n \n\n- one")
        assert found is not None
        assert "\n" not in found[0]
    label = support_help._LINK_RE.search("[ [ [words](https://example.test)")
    assert label is not None and label[1] == "words"


def test_admin_manages_the_layout_the_switch_and_the_starters(root: Path) -> None:
    assert _call(admin_help.admin_help_layout_route, _layout())[1]["help_topics"] == [CONNECT]
    created = _call(admin_documents.admin_document_create_route, _article("install"))[1]
    assert created["help"] == {
        "topic": "connect",
        "action": "install",
        "link": None,
        "enabled": True,
        "position": 0,
        "helped": 0,
        "wrote": 0,
    }

    cache = {"ts": 42.0, "data": {"cached": True}}
    switched = _call(
        admin_help.admin_help_article_switch_route,
        {"slug": "install", "enabled": False},
        webapp_settings_cache=cache,
    )
    assert switched == (200, {"ok": True, "slug": "install", "enabled": False})
    assert cache == {"ts": 0.0, "data": {}}

    status, payload = _call(admin_help.admin_help_layout_route, _layout("install"))
    assert (status, payload["error"]) == (409, "help_changed")
    revision = _call(admin_documents.admin_documents_list_route)[1]["help_revision"]
    status, payload = _call(
        admin_help.admin_help_layout_route, _layout("install", revision=revision)
    )
    assert (status, payload["help_revision"]) == (200, revision)
    status, payload = _call(
        admin_help.admin_help_article_switch_route, {"slug": "missing", "enabled": True}
    )
    assert (status, payload["error"]) == (404, "document_not_found")

    status, payload = _call(admin_help.admin_help_starters_route, {"language": "ru"})
    assert (status, payload["added"]) == (200, 8)
    assert len(payload["documents"]) == 9
    assert payload["help_topics"][0] == CONNECT
    assert _call(admin_help.admin_help_starters_route, {"language": "ru"})[1]["added"] == 0


@pytest.mark.parametrize(
    "topic",
    [
        {**CONNECT, "id": "Bad id"},
        {**CONNECT, "title": ""},
        {**CONNECT, "title": "x" * 81},
        {**CONNECT, "icon": "<svg>"},
    ],
)
def test_admin_layout_rejects_malformed_topics(root: Path, topic: dict[str, object]) -> None:
    with pytest.raises(web.HTTPBadRequest):
        _call(admin_help.admin_help_layout_route, {"topics": [topic], "revision": ""})
    duplicate = {"topics": [CONNECT, CONNECT], "revision": HelpIndex().revision}
    assert _call(admin_help.admin_help_layout_route, duplicate)[0] == 400


def test_own_link_reaches_the_customer_only_when_it_is_safe(root: Path) -> None:
    _call(admin_help.admin_help_layout_route, _layout())
    link = {"label": "Our channel", "url": "https://t.me/shop"}
    place = {"topic": "connect", "action": "link", "enabled": True}

    created = _call(
        admin_documents.admin_document_create_route, _article("news", help={**place, "link": link})
    )
    assert created[1]["help"]["link"] == link
    assert _call(support_help.support_help_route)[1]["articles"][0]["link"] == link

    for bad in (
        None,
        {"label": "X", "url": "javascript:alert(1)"},
        {"label": " ", "url": "t.me/x"},
    ):
        status, payload = _call(
            admin_documents.admin_document_update_route,
            _article("news", help={**place, "link": bad}),
            "news",
        )
        assert (status, payload["error"]) == (400, "help_link_invalid")
    status, payload = _call(
        admin_documents.admin_document_create_route, _article("empty", markdown=" ")
    )
    assert (status, payload["error"]) == (400, "help_text_required")


def test_new_topic_comes_with_the_article(root: Path) -> None:
    place = {"topic": "routers", "new_topic": {"title": " Routers ", "icon": "Router"}}
    body = _article("setup", help={**place, "enabled": True})
    status, payload = _call(admin_documents.admin_document_create_route, body)
    assert (status, payload["help"]["topic"]) == (200, "routers")
    again = _call(admin_documents.admin_document_create_route, body)
    assert (again[0], again[1]["error"]) == (409, "document_conflict")
    listed = _call(admin_documents.admin_documents_list_route)[1]
    assert listed["help_topics"] == [{"id": "routers", "title": "Routers", "icon": "Router"}]


def test_document_is_saved_while_the_help_cannot_be_read(root: Path) -> None:
    plain = _article("terms", help=None)
    _call(admin_documents.admin_document_create_route, plain)
    (root / "data" / "docs" / "help.json").write_text('{"version": 2}', encoding="utf-8")
    status, payload = _call(
        admin_documents.admin_document_update_route, {**plain, "title": "Rules"}, "terms"
    )
    assert (status, payload["title"], payload["help"]) == (200, "Rules", None)
    listed = _call(admin_documents.admin_documents_list_route)[1]
    assert listed["help_revision"] == ""
    status, payload = _call(admin_documents.admin_document_create_route, _article("install"))
    assert (status, payload["error"]) == (500, "document_storage_failed")


def test_document_saved_by_a_client_without_the_help_keeps_its_place(root: Path) -> None:
    _call(admin_help.admin_help_layout_route, _layout())
    _call(admin_documents.admin_document_create_route, _article("install"))
    plain = {key: value for key, value in _article("install").items() if key != "help"}

    kept = _call(admin_documents.admin_document_update_route, plain, "install")[1]
    assert kept["help"]["topic"] == "connect"
    removed = _call(admin_documents.admin_document_update_route, {**plain, "help": None}, "install")
    assert removed[1]["help"] is None
    with pytest.raises(web.HTTPBadRequest):
        _call(
            admin_documents.admin_document_create_route,
            _article("other", help={"topic": "connect", "action": "teleport"}),
        )


def test_create_ticket_links_only_an_article_of_the_help(root: Path) -> None:
    _call(admin_help.admin_help_layout_route, _layout())
    _call(admin_documents.admin_document_create_route, _article("install"))
    service = SimpleNamespace(create_ticket=AsyncMock(side_effect=support.TicketForbidden()))

    def create(slug: str | None) -> Any:
        payload = CreateTicketPayload(subject="Help", body="Question", help_article=slug)
        with (
            patch.object(support, "_require_user_id", return_value=42),
            patch.object(
                support, "parse_body_with_images_or_400", AsyncMock(return_value=(payload, None))
            ),
            patch.object(support, "prepare_support_message_images", AsyncMock(return_value=[])),
            patch.object(support, "get_support_service", return_value=service),
        ):
            request = make_mocked_request("POST", "/api/support/tickets")
            asyncio.run(support.support_create_ticket_route(request))
        return service.create_ticket.call_args.kwargs["help_article"]

    assert create("install").slug == "install"
    assert create("missing") is None
    assert create("../../etc") is None
    assert create(None) is None
    # The customer's question matters more than the help.
    (root / "data" / "docs" / "help.json").write_text("{", encoding="utf-8")
    assert create("install") is None


def test_ticket_keeps_the_article_through_a_rename(root: Path) -> None:
    _call(admin_help.admin_help_layout_route, _layout())
    _call(admin_documents.admin_document_create_route, _article("install"))

    async def scenario() -> None:
        engine = create_async_engine("sqlite+aiosqlite:///:memory:")
        try:
            async with engine.begin() as connection:
                await connection.run_sync(Base.metadata.create_all)
            factory = async_sessionmaker(engine, expire_on_commit=False, autoflush=False)
            async with factory() as session:
                session.add(User(user_id=1, language_code="en"))
                session.add(SupportChangeClock(id=1, cursor=0))
                await session.commit()
            service = SupportService(
                factory, settings_stub(SUPPORT_TICKETS_ENABLED=True), None, None
            )
            notify = AsyncMock()
            service.notification_service.notify_new_support_ticket = notify
            service.build_user_snapshot = AsyncMock(return_value={})
            ticket = await service.create_ticket(
                1,
                "Help",
                "other",
                "normal",
                "Question",
                help_article=published_help_article(root, "install"),
            )
            assert ticket.help_article == "install"
            assert notify.call_args.kwargs["help_article_title"] == "About install"
            assert admin_support._help_article_payload(ticket) == {
                "slug": "install",
                "title": "About install",
            }

            response = await admin_documents.admin_document_update_route(
                _Request(_article("setup"), "install", async_session_factory=factory)
            )
            assert response.status == 200
            async with factory() as session:
                stored = await session.get(SupportTicket, ticket.ticket_id)
                assert stored is not None
                assert stored.help_article == "setup"
                assert admin_support._help_article_payload(stored)["title"] == "About setup"
                await support_help_dal.rename_help_article(session, "setup", "gone")
                await session.refresh(stored)
                assert admin_support._help_article_payload(stored) is None
        finally:
            await engine.dispose()

    asyncio.run(scenario())


def test_new_ticket_notifications_name_the_article() -> None:
    settings = Settings(
        _env_file=None,
        BOT_TOKEN="123456:test",
        POSTGRES_USER="app_user",
        POSTGRES_PASSWORD="app_password",
        SUBSCRIPTION_MINI_APP_URL="",
        DEFAULT_LANGUAGE="en",
    )
    i18n = JsonI18n(str(LOCALES), default="en")
    service = NotificationService(None, settings, i18n)
    service._send_admin_support_telegram = AsyncMock()
    ticket = SimpleNamespace(ticket_id=7, priority="normal", category="other", subject="Help <me>")
    user = SimpleNamespace(
        user_id=1, telegram_id=1, username="u", first_name="U", last_name=None, email=None
    )

    for title, expected in ((None, 0), ("Sites & apps", 1)):
        asyncio.run(
            service.notify_new_support_ticket(ticket, user, "Text", {}, help_article_title=title)
        )
        message = service._send_admin_support_telegram.call_args.args[0]
        assert message.count("Came from the article:</b> Sites &amp; apps\n") == expected
        assert "Help &lt;me&gt;" in message

    content = render_support_new_ticket_admin(
        settings,
        i18n,
        "ru",
        ticket_id=11,
        user_display="user@example.com",
        subject="Не работает",
        body_preview="Текст",
        snapshot_rows=[],
        ticket_url=None,
        help_article_title="Нет сайтов",
    )
    assert "Пришли из статьи: Нет сайтов" in content.text
