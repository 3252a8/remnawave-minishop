"""Filters, totals and avatars of the admin payments list and the activity journal."""

from __future__ import annotations

import asyncio
import json
from collections.abc import Iterator
from datetime import UTC, datetime
from types import ModuleType, SimpleNamespace
from typing import Any, cast
from unittest.mock import AsyncMock, MagicMock

import pytest
from aiohttp import web
from sqlalchemy import create_engine
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Session

from bot.app.web.admin_api_impl import logs, payments
from db.base import Base
from db.models import MessageLog, Payment, User, UserTelegramAvatar

ALICE, BOB = 42, 43


@pytest.fixture
def session() -> Iterator[Session]:
    engine = create_engine("sqlite://")
    tables = [model.__table__ for model in (User, UserTelegramAvatar, Payment, MessageLog)]
    Base.metadata.create_all(engine, tables=tables)
    with Session(engine) as db:
        db.add_all(
            [
                User(user_id=ALICE, telegram_id=123456789, username="alice", first_name="Alice"),
                User(user_id=BOB, email="bob@example.test"),
                UserTelegramAvatar(
                    user_id=ALICE,
                    content_type="image/jpeg",
                    image_bytes=b"x",
                    size_bytes=1,
                    updated_at=datetime(2026, 1, 1, tzinfo=UTC),
                ),
            ]
        )
        db.commit()
        yield db
    engine.dispose()


def _get(
    monkeypatch: pytest.MonkeyPatch, session: Session, module: ModuleType, query: dict[str, str]
) -> tuple[int, dict[str, Any]]:
    async_session = AsyncMock(spec=AsyncSession)
    async_session.execute.side_effect = session.execute
    async_session.scalars.side_effect = session.scalars
    context = AsyncMock()
    context.__aenter__.return_value = async_session
    monkeypatch.setattr(module, "get_session_factory", lambda _: MagicMock(return_value=context))
    monkeypatch.setattr(module, "_require_admin_user_id", lambda _: 1)
    monkeypatch.setattr(logs, "journal_rewards", AsyncMock(return_value={}))
    route = payments.admin_payments_list_route if module is payments else logs.admin_logs_route
    request = cast(web.Request, SimpleNamespace(query=query))
    response = asyncio.run(route(request))
    return response.status, json.loads(response.text or "{}")


PAYMENTS = [
    # id, user, status, provider, currency, amount, day
    (1, ALICE, "succeeded", "wata", "RUB", 100.10, 1),
    (2, ALICE, "succeeded_pending_review", "wata", "RUB", 200.20, 2),
    (3, BOB, "PENDING", "wata", "RUB", 50.0, 3),
    (4, BOB, "waiting_for_capture", "yookassa", "RUB", 60.0, 4),
    (5, BOB, "canceled", "yookassa", "RUB", 70.0, 5),
    (6, BOB, "reversed", "yookassa", "RUB", 80.0, 6),
    (7, BOB, "failed_creation", "yookassa", "RUB", 90.0, 7),
    (8, BOB, "creation_unknown", "yookassa", "RUB", 5.0, 8),
    (9, ALICE, "succeeded", "stars", "XTR", 250.0, 9),
]


@pytest.fixture
def paid(session: Session) -> Session:
    session.add_all(
        [
            Payment(
                payment_id=key,
                user_id=user,
                status=status,
                provider=provider,
                currency=currency,
                amount=amount,
                created_at=datetime(2026, 3, day, tzinfo=UTC),
            )
            for key, user, status, provider, currency, amount, day in PAYMENTS
        ]
    )
    session.commit()
    return session


@pytest.mark.parametrize(
    ("query", "ids", "amounts"),
    [
        # Without a status only the money that was actually paid is added up.
        ({}, [9, 8, 7, 6, 5, 4, 3, 2, 1], {"RUB": 300.3, "XTR": 250.0}),
        ({"status": "paid"}, [9, 2, 1], {"RUB": 300.3, "XTR": 250.0}),
        ({"status": "pending"}, [4, 3], {"RUB": 110.0}),
        ({"status": "canceled"}, [5], {"RUB": 70.0}),
        ({"status": "refunded"}, [6], {"RUB": 80.0}),
        ({"status": "failed"}, [8, 7], {"RUB": 95.0}),
        ({"provider": "wata"}, [3, 2, 1], {"RUB": 300.3}),
        ({"provider": "wata", "status": "paid", "search": "alice"}, [2, 1], {"RUB": 300.3}),
        (
            {"start": "2026-03-02T00:00:00+00:00", "end": "2026-03-05T00:00:00+00:00"},
            [4, 3, 2],
            {"RUB": 200.2},
        ),
    ],
)
def test_payment_filters_select_rows_and_totals(
    monkeypatch: pytest.MonkeyPatch,
    paid: Session,
    query: dict[str, str],
    ids: list[int],
    amounts: dict[str, float],
) -> None:
    status, payload = _get(monkeypatch, paid, payments, query)
    assert status == 200
    assert [row["payment_id"] for row in payload["payments"]] == ids
    assert payload["total"] == len(ids)
    assert payload["amounts"] == amounts
    # The filter always offers every provider, not only the ones on the page.
    assert payload["providers"] == ["stars", "wata", "yookassa"]


def test_payment_rows_carry_the_payer_with_an_avatar(
    monkeypatch: pytest.MonkeyPatch, paid: Session
) -> None:
    _, payload = _get(monkeypatch, paid, payments, {})
    people = {row["user_id"]: row["user"] for row in payload["payments"]}
    assert people[ALICE]["first_name"] == "Alice"
    assert people[ALICE]["avatar_url"].startswith(f"/api/admin/users/{ALICE}/avatar?v=")
    assert people[BOB]["email"] == "bob@example.test"
    assert people[BOB]["avatar_url"] is None


@pytest.mark.parametrize(
    "query",
    [
        {"status": "unknown"},
        {"start": "2026-03-02"},
        {"start": "2026-03-02T00:00:00+00:00", "end": "2026-03-02T00:00:00+00:00"},
    ],
)
def test_payment_filters_reject_invalid_values(
    monkeypatch: pytest.MonkeyPatch, paid: Session, query: dict[str, str]
) -> None:
    status, payload = _get(monkeypatch, paid, payments, query)
    assert (status, payload["error"]) == (400, "invalid_payment_filter")


LOGS = [
    # id, author, target, event, by an admin
    (1, ALICE, None, "command:/start", False),
    (2, ALICE, None, "webapp:payment_create", False),
    (3, None, BOB, "email_login_code_sent", False),
    (4, ALICE, BOB, "admin_extend_subscription_webapp", True),
    (5, BOB, None, "webapp:support_ticket_create", False),
    (6, ALICE, None, "callback:admin_action", True),
    (7, BOB, None, "plugin:sample:sample.done", False),
    (8, BOB, BOB, "payment_succeeded", False),
]


@pytest.mark.parametrize(
    ("query", "ids"),
    [
        ({}, [8, 7, 6, 5, 4, 3, 2, 1]),
        ({"group": "bot"}, [6, 1]),
        ({"group": "cabinet"}, [5, 2]),
        ({"group": "payments"}, [8, 2]),
        ({"group": "messages"}, [3]),
        ({"group": "support"}, [5]),
        ({"group": "admin"}, [6, 4]),
        ({"group": "plugins"}, [7]),
        ({"search": "@alice"}, [6, 4, 2, 1]),
        ({"search": "bob@example"}, [8, 7, 5, 4, 3]),
        ({"search": "123456789"}, [6, 4, 2, 1]),
        ({"search": "nobody"}, []),
        ({"search": "alice", "group": "admin"}, [6, 4]),
        ({"user_id": str(BOB), "group": "payments"}, [8]),
    ],
)
def test_log_filters(
    monkeypatch: pytest.MonkeyPatch, session: Session, query: dict[str, str], ids: list[int]
) -> None:
    session.add_all(
        [
            MessageLog(
                log_id=key,
                user_id=author,
                target_user_id=target,
                event_type=event,
                is_admin_event=admin,
                timestamp=datetime(2026, 3, key, tzinfo=UTC),
            )
            for key, author, target, event, admin in LOGS
        ]
    )
    session.commit()
    status, payload = _get(monkeypatch, session, logs, query)
    assert status == 200
    assert [row["log_id"] for row in payload["logs"]] == ids
    assert payload["total"] == len(ids)
    for row in payload["logs"]:
        for side in ("user", "target_user"):
            person = row[side]
            assert (person and person["user_id"]) == row[f"{side}_id"]
            if person:
                assert bool(person["avatar_url"]) is (person["user_id"] == ALICE)


def test_log_group_must_be_known(monkeypatch: pytest.MonkeyPatch, session: Session) -> None:
    status, payload = _get(monkeypatch, session, logs, {"group": "nope"})
    assert (status, payload["error"]) == (400, "invalid_log_group")
