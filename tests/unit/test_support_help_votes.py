from __future__ import annotations

import asyncio
import json
from collections.abc import Awaitable, Callable
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from aiohttp import web
from aiohttp.test_utils import make_mocked_request
from sqlalchemy import event, func, select
from sqlalchemy.exc import OperationalError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from bot.app.web.admin_api_impl import document_help as admin_help
from bot.app.web.admin_api_impl import documents as admin_documents
from bot.app.web.webapp import support_help
from config.document_help import HelpTopicLayout, save_help_layout, set_help_article_enabled
from config.document_help_file import HelpArticle, HelpIndex, HelpTopic
from config.documents import DocumentMetadata, HelpPlacement, create_document
from db.activity_models import SupportHelpVote
from db.dal import support_help_dal
from db.dal.support_help_dal import HelpArticleCounts
from db.dal.user_delete_dal import delete_user_and_relations
from db.dal.user_merge_dal import merge_users
from db.models import Base, SupportTicket, User
from tests.support.settings_stub import settings_stub

Factory = async_sessionmaker[AsyncSession]
PLACE = {"topic": "connect", "action": "none", "enabled": True}


@pytest.fixture
def root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    for module in (admin_help, admin_documents, support_help):
        monkeypatch.setattr(module, "APP_ROOT", tmp_path)
    for module in (admin_help, admin_documents):
        monkeypatch.setattr(module, "_require_admin_user_id", lambda _: 1)
    save_help_layout(
        tmp_path,
        [HelpTopicLayout(HelpTopic("connect", "Connecting", "Plug"), ())],
        HelpIndex().revision,
    )
    for slug in ("install", "speed"):
        create_document(
            tmp_path,
            DocumentMetadata(title=slug.title(), slug=slug),
            "Text",
            placement=HelpPlacement(HelpArticle(slug=slug, topic="connect", enabled=True)),
        )
    return tmp_path


def _run(scenario: Callable[[Factory], Awaitable[None]]) -> None:
    async def run() -> None:
        engine = create_async_engine("sqlite+aiosqlite:///:memory:")

        @event.listens_for(engine.sync_engine, "connect")
        def _keep_foreign_keys(connection: Any, _: object) -> None:
            connection.execute("PRAGMA foreign_keys=ON")

        try:
            async with engine.begin() as connection:
                await connection.run_sync(Base.metadata.create_all)
            factory = async_sessionmaker(engine, expire_on_commit=False, autoflush=False)
            async with factory() as session:
                session.add_all(User(user_id=item, language_code="en") for item in (1, 2, 3))
                await session.commit()
            await scenario(factory)
        finally:
            await engine.dispose()

    asyncio.run(run())


async def _press(
    factory: Factory, slug: str, user_id: int | None, *, tickets: bool = True
) -> tuple[int, dict[str, Any]]:
    request = make_mocked_request("POST", "/api/support/help/helped")

    async def body(*_: object) -> support_help.HelpArticleHelpedPayload:
        return support_help.HelpArticleHelpedPayload(slug=slug)

    settings = settings_stub(SUPPORT_TICKETS_ENABLED=tickets)
    with pytest.MonkeyPatch.context() as patch:
        if user_id is not None:
            patch.setattr(support_help, "_require_user_id", lambda _: user_id)
        patch.setattr(support_help, "_parse_model_payload", body)
        patch.setattr(support_help, "get_session_factory", lambda _: factory)
        patch.setattr(support_help, "get_settings", lambda _: settings)
        response = await support_help.support_help_vote_route(request)
    assert response.text is not None
    return response.status, json.loads(response.text)


async def _admin(
    handler: Callable[[Any], Awaitable[web.Response]],
    factory: object,
    slug: str = "",
    body: dict[str, object] | None = None,
) -> dict[str, Any]:
    async def read() -> dict[str, object]:
        return body or {}

    request = SimpleNamespace(
        match_info={"slug": slug}, app={"async_session_factory": factory}, json=read
    )
    response = await handler(request)
    assert response.status == 200, response.text
    assert response.text is not None
    payload: dict[str, Any] = json.loads(response.text)
    return payload


async def _shown(factory: object) -> dict[str, tuple[int, int] | None]:
    payload = await _admin(admin_documents.admin_documents_list_route, factory)
    return {
        item["slug"]: (item["help"]["helped"], item["help"]["wrote"]) if item["help"] else None
        for item in payload["documents"]
    }


async def _votes(factory: Factory) -> set[tuple[str, int]]:
    async with factory() as session:
        rows = await session.execute(select(SupportHelpVote.slug, SupportHelpVote.user_id))
        return {(slug, user_id) for slug, user_id in rows.all()}


def _document(slug: str, help_place: dict[str, object] | None) -> dict[str, object]:
    return {"title": slug.title(), "slug": slug, "markdown": "Text", "help": help_place}


def test_a_customer_counts_once_and_only_for_a_shown_article(root: Path) -> None:
    async def scenario(factory: Factory) -> None:
        for user_id in (1, 1, 2):
            assert await _press(factory, "install", user_id) == (200, {"ok": True})
        assert await _press(factory, "INSTALL", 2) == (200, {"ok": True})
        set_help_article_enabled(root, "speed", False)
        for slug in ("speed", "missing", "../../etc"):
            status, payload = await _press(factory, slug, 1)
            assert (status, payload["error"]) == (404, "not_found")
        assert await _votes(factory) == {("install", 1), ("install", 2)}

    _run(scenario)


def test_only_a_customer_who_can_use_support_is_counted(root: Path) -> None:
    async def scenario(factory: Factory) -> None:
        async with factory() as session:
            banned = await session.get(User, 3)
            assert banned is not None
            banned.is_banned = True
            await session.commit()
        for user_id, tickets in ((3, True), (404, True), (1, False)):
            status, payload = await _press(factory, "install", user_id, tickets=tickets)
            assert (status, payload["error"]) == (403, "ticket_forbidden")
        with pytest.MonkeyPatch.context() as patch:
            patch.setattr(
                "bot.app.web.webapp.common._extract_authenticated_user_id", lambda _: None
            )
            with pytest.raises(web.HTTPUnauthorized):
                await _press(factory, "install", None)
        assert await _votes(factory) == set()

    _run(scenario)


def test_the_list_counts_customers_with_one_query_for_each_number(root: Path) -> None:
    async def scenario(factory: Factory) -> None:
        async with factory() as session:
            for user_id, slug in ((1, "speed"), (1, "speed"), (2, "speed"), (3, None)):
                session.add(SupportTicket(user_id=user_id, subject="Help", help_article=slug))
            await session.commit()
        await _press(factory, "install", 1)
        queries: list[str] = []
        engine = factory.kw["bind"].sync_engine
        event.listen(
            engine, "before_cursor_execute", lambda _c, _u, query, *_: queries.append(query)
        )

        assert await _shown(factory) == {"install": (1, 0), "speed": (0, 2)}
        assert len(queries) == 2

    _run(scenario)


def test_answers_that_cannot_be_read_do_not_hide_the_documents(root: Path) -> None:
    def broken() -> AsyncSession:
        raise OperationalError("SELECT", {}, Exception("down"))

    assert asyncio.run(_shown(broken)) == {"install": (0, 0), "speed": (0, 0)}


def test_answers_follow_the_article_and_leave_with_it(root: Path) -> None:
    async def scenario(factory: Factory) -> None:
        for user_id in (1, 2):
            await _press(factory, "install", user_id)
        async with factory() as session:
            session.add(SupportTicket(user_id=3, subject="Help", help_article="install"))
            # Left behind by an article an older release has deleted.
            session.add(SupportHelpVote(slug="setup", user_id=1))
            await session.commit()

        renamed = await _admin(
            admin_documents.admin_document_update_route,
            factory,
            "install",
            _document("setup", PLACE),
        )
        assert (renamed["help"]["helped"], renamed["help"]["wrote"]) == (2, 1)
        same = await _admin(
            admin_documents.admin_document_update_route, factory, "SETUP", _document("setup", PLACE)
        )
        assert (same["help"]["helped"], same["help"]["wrote"]) == (2, 1)

        # Out of the help, to another address there, and back.
        for slug, new_slug in (("setup", "setup"), ("setup", "guide")):
            await _admin(
                admin_documents.admin_document_update_route,
                factory,
                slug,
                _document(new_slug, None),
            )
        assert (await _shown(factory))["guide"] is None
        await _admin(
            admin_documents.admin_document_update_route, factory, "guide", _document("guide", PLACE)
        )
        assert (await _shown(factory))["guide"] == (2, 1)

        await _press(factory, "speed", 1)
        await _admin(admin_documents.admin_document_delete_route, factory, "guide")
        assert await _votes(factory) == {("speed", 1)}
        # Another article at the same address starts from nothing.
        async with factory() as session:
            assert set(await support_help_dal.help_article_counts(session)) == {"speed"}

    _run(scenario)


def test_merged_accounts_count_as_one_customer_and_deleted_ones_do_not(root: Path) -> None:
    async def scenario(factory: Factory) -> None:
        for slug, user_id in (("install", 1), ("install", 2), ("speed", 1), ("speed", 3)):
            await _press(factory, slug, user_id)
        async with factory() as session:
            for user_id in (1, 2):
                session.add(SupportTicket(user_id=user_id, subject="Help", help_article="speed"))
            await session.commit()
        async with factory() as session:
            await merge_users(session, source_user_id=1, target_user_id=2, reason="email_link")
            await session.commit()
        assert await _votes(factory) == {("install", 2), ("speed", 2), ("speed", 3)}
        async with factory() as session:
            assert await support_help_dal.help_article_counts(session) == {
                "install": HelpArticleCounts(helped=1),
                "speed": HelpArticleCounts(helped=2, wrote=1),
            }
            assert await delete_user_and_relations(session, 2)
            await session.commit()
            assert await session.scalar(select(func.count()).select_from(SupportHelpVote)) == 1

    _run(scenario)
