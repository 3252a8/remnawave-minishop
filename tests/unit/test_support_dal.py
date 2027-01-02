import asyncio
from datetime import UTC, datetime
from typing import Any

from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from db.activity_models import SupportChangeClock
from db.dal import support_dal
from db.models import Base, SupportTicket, User


def test_support_dal_status_groups_are_future_close_ready():
    assert "closed" in support_dal.CLOSED_STATUSES
    assert "resolved" in support_dal.CLOSED_STATUSES
    assert "awaiting_admin" in support_dal.ACTIVE_STATUSES


def test_support_dal_all_status_filter_means_no_filter():
    assert support_dal._status_condition("all") is None
    assert support_dal._status_condition("any") is None


def test_create_admin_tickets_sets_unread_markers_and_clears_on_user_read():
    async def run() -> None:
        engine = create_async_engine("sqlite+aiosqlite:///:memory:")
        try:
            async with engine.begin() as connection:
                await connection.run_sync(Base.metadata.create_all)
            factory = async_sessionmaker(engine, expire_on_commit=False, autoflush=False)
            async with factory() as session:
                session.add_all([User(user_id=1), User(user_id=2), User(user_id=99)])
                session.add(SupportChangeClock(id=1, cursor=10))
                await session.flush()

                created = await support_dal.create_admin_tickets(
                    session,
                    99,
                    [
                        support_dal.AdminTicketDraft(
                            user_id=1,
                            subject="Maintenance notice",
                            category="technical",
                            priority="high",
                            body="Hello user 1",
                            body_format="html",
                        ),
                        support_dal.AdminTicketDraft(
                            user_id=2,
                            subject="Maintenance notice",
                            category="technical",
                            priority="high",
                            body="Hello user 2",
                            body_format="html",
                        ),
                    ],
                )
                await session.commit()

                assert len(created) == 2
                first_ticket, first_message = created[0]
                second_ticket, second_message = created[1]
                assert first_ticket.status == "awaiting_user"
                assert first_ticket.unread_user_count == 1
                assert first_ticket.unread_admin_count == 0
                assert first_ticket.last_message_role == "admin"
                assert first_ticket.assigned_admin_id == 99
                assert first_ticket.revision == 1
                assert first_ticket.change_cursor == 11
                assert second_ticket.change_cursor == 12
                assert first_message.author_role == "admin"
                assert first_message.author_user_id == 99
                assert first_message.read_by_user_at is None
                assert first_message.read_by_admin_at is not None
                assert second_message.body == "Hello user 2"

                assert await support_dal.count_user_unread(session, 1) == 1
                assert await support_dal.count_user_unread(session, 2) == 1
                user_tickets = await support_dal.list_user_tickets(
                    session, 1, limit=10, offset=0, status_filter="active"
                )
                assert [int(t.ticket_id) for t in user_tickets] == [int(first_ticket.ticket_id)]

                await support_dal.mark_read(session, int(first_ticket.ticket_id), "user")
                await session.commit()

                assert await support_dal.count_user_unread(session, 1) == 0
                assert await support_dal.count_user_unread(session, 2) == 1
                reloaded_ticket, reloaded_messages = await support_dal.get_ticket(
                    session, int(first_ticket.ticket_id)
                )
                assert reloaded_ticket is not None
                assert reloaded_ticket.unread_user_count == 0
                assert reloaded_messages[0].read_by_user_at is not None

                reply = await support_dal.add_message(
                    session, int(first_ticket.ticket_id), "user", 1, "Thanks!"
                )
                await session.commit()
                assert reply is not None
                reloaded_ticket, _ = await support_dal.get_ticket(
                    session, int(first_ticket.ticket_id)
                )
                assert reloaded_ticket is not None
                assert reloaded_ticket.status == "awaiting_admin"
                assert reloaded_ticket.unread_admin_count == 1
        finally:
            await engine.dispose()

    asyncio.run(run())


def test_count_recent_tickets_for_user_excludes_admin_initiated_tickets():
    async def run() -> None:
        engine = create_async_engine("sqlite+aiosqlite:///:memory:")
        try:
            async with engine.begin() as connection:
                await connection.run_sync(Base.metadata.create_all)
            factory = async_sessionmaker(engine, expire_on_commit=False, autoflush=False)
            async with factory() as session:
                session.add_all([User(user_id=1), User(user_id=99)])
                session.add(SupportChangeClock(id=1, cursor=0))
                await session.flush()

                admin_created = await support_dal.create_admin_tickets(
                    session,
                    99,
                    [
                        support_dal.AdminTicketDraft(
                            user_id=1,
                            subject="Admin notice",
                            category="other",
                            priority="normal",
                            body="From admin",
                        )
                    ],
                )
                admin_ticket_id = int(admin_created[0][0].ticket_id)
                # User replying to an admin-created ticket still must not count as user-initiated.
                await support_dal.add_message(session, admin_ticket_id, "user", 1, "User reply")
                await session.commit()

                assert await support_dal.count_recent_tickets_for_user(session, 1, 3600) == 0

                user_ticket = await support_dal.create_ticket(
                    session, 1, "User issue", "other", "normal", "Help please"
                )
                await support_dal.add_message(
                    session, int(user_ticket.ticket_id), "admin", 99, "Admin reply"
                )
                await support_dal.add_message(
                    session, int(user_ticket.ticket_id), "user", 1, "Follow-up"
                )
                await session.commit()

                assert await support_dal.count_recent_tickets_for_user(session, 1, 3600) == 1
        finally:
            await engine.dispose()

    asyncio.run(run())


def test_admin_stats_count_unread_messages_by_status():
    async def run() -> dict[str, Any]:
        engine = create_async_engine("sqlite+aiosqlite:///:memory:")
        try:
            async with engine.begin() as connection:
                await connection.run_sync(Base.metadata.create_all)
            factory = async_sessionmaker(engine, expire_on_commit=False)
            async with factory() as session:
                session.add(User(user_id=1))
                session.add_all(
                    SupportTicket(
                        user_id=1,
                        subject="Question",
                        category="other",
                        priority="normal",
                        status=status,
                        unread_admin_count=unread,
                    )
                    for status, unread in (
                        ("awaiting_admin", 2),
                        ("awaiting_admin", 1),
                        ("awaiting_user", 0),
                        ("closed", 1),
                    )
                )
                await session.flush()
                stats: dict[str, Any] = await support_dal.admin_stats(session)
                return stats
        finally:
            await engine.dispose()

    stats = asyncio.run(run())

    assert (stats["active"], stats["closed"], stats["total"]) == (3, 1, 4)
    assert stats["unread_by_status"] == {"awaiting_admin": 3, "closed": 1}
    assert stats["total_unread_admin"] == 4


def test_add_message_internal_note_preserves_last_message_metadata():
    async def run() -> None:
        engine = create_async_engine("sqlite+aiosqlite:///:memory:")
        try:
            async with engine.begin() as connection:
                await connection.run_sync(Base.metadata.create_all)
            factory = async_sessionmaker(engine, expire_on_commit=False, autoflush=False)
            async with factory() as session:
                session.add_all([User(user_id=1), User(user_id=99)])
                session.add(SupportChangeClock(id=1, cursor=0))
                await session.flush()

                earlier = datetime(2026, 1, 1, 12, 0, 0, tzinfo=UTC)
                ticket = await support_dal.create_ticket(
                    session, 1, "Issue", "other", "normal", "User message"
                )
                ticket_id = int(ticket.ticket_id)
                ticket.last_message_at = earlier
                ticket.updated_at = earlier
                await session.commit()
                session.expire_all()

                before, _ = await support_dal.get_ticket(session, ticket_id)
                assert before is not None
                initial_last_at, initial_updated_at = before.last_message_at, before.updated_at
                initial_rev, initial_cursor = int(before.revision), int(before.change_cursor)

                note = await support_dal.add_message(
                    session, ticket_id, "admin", 99, "Note", is_internal_note=True
                )
                await session.commit()
                assert note is not None
                session.expire_all()

                after_note, _ = await support_dal.get_ticket(session, ticket_id)
                assert after_note is not None
                assert after_note.last_message_at == initial_last_at
                assert after_note.last_message_role == "user"
                assert after_note.status == "awaiting_admin"
                assert after_note.unread_user_count == 0
                assert after_note.revision == initial_rev + 1
                assert after_note.change_cursor == initial_cursor + 1
                assert after_note.updated_at is not None and initial_updated_at is not None
                assert after_note.updated_at > initial_updated_at

                reply = await support_dal.add_message(
                    session, ticket_id, "admin", 99, "Reply", is_internal_note=False
                )
                await session.commit()
                assert reply is not None
                session.expire_all()

                after_reply, _ = await support_dal.get_ticket(session, ticket_id)
                assert after_reply is not None
                assert after_reply.last_message_role == "admin"
                assert after_reply.last_message_at != initial_last_at
                assert after_reply.status == "awaiting_user" and after_reply.unread_user_count == 1
        finally:
            await engine.dispose()

    asyncio.run(run())
