from __future__ import annotations

import asyncio
import json
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from typing import cast
from unittest.mock import AsyncMock, MagicMock

import pytest
from aiohttp import web
from sqlalchemy import create_engine
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Session

from bot.app.web.admin_api_impl import payments
from db.base import Base
from db.models import Payment, User, UserTelegramAvatar

TABLES = [User.__table__, Payment.__table__, UserTelegramAvatar.__table__]


@pytest.mark.parametrize(
    ("search", "expected_total"),
    [
        ("@alice", 3),
        ("alice@example.test", 3),
        ("Alice Example", 3),
        ("42", 3),
        ("123456", 3),
        ("-7", 1),
        ("--7", 0),
        ("---42", 0),
        ("#99", 1),
        ("", 5),
        ("%", 0),
        ("_", 0),
        ("\u00b2", 0),
        ("99999999999999999999999999", 0),
        ("missing", 0),
        ("review", 3),
        ("review:alice", 1),
    ],
)
def test_payments_search_filters_total_before_pagination(
    monkeypatch, search: str, expected_total: int
) -> None:
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine, tables=TABLES)
    with Session(engine) as session:
        session.add_all(
            [
                User(
                    user_id=42,
                    telegram_id=123456,
                    username="Alice",
                    first_name="Alice",
                    last_name="Example",
                    email="alice@example.test",
                ),
                User(user_id=-7, email="web@example.test"),
            ]
        )
        session.add_all(
            [
                Payment(payment_id=i, user_id=owner, amount=100, currency="RUB", status="succeeded")
                for i, owner in [(1, 42), (2, 42), (3, 42), (4, -7), (5, 99)]
            ]
        )
        review = search.startswith("review")
        if review:
            search = search.partition(":")[2]
            for key, state, age in [
                (1, "failed", 0),
                (2, "sending", 1),
                (3, "sent", 11),
                (4, "sending", 11),
                (5, "pending", 11),
            ]:
                payment = session.get(Payment, key)
                assert payment
                payment.lknpd_receipt_status = state
                payment.lknpd_receipt_at = datetime.now(UTC) - timedelta(minutes=age)
        session.commit()
        async_session = AsyncMock(spec=AsyncSession)
        async_session.execute.side_effect = session.execute
        async_session.scalars.side_effect = session.scalars
        context = AsyncMock()
        context.__aenter__.return_value = async_session
        monkeypatch.setattr(
            payments, "get_session_factory", lambda _: MagicMock(return_value=context)
        )
        monkeypatch.setattr(payments, "_require_admin_user_id", lambda _: 1)
        request = cast(
            web.Request,
            SimpleNamespace(
                query={
                    "receipt": "review" if review else "",
                    "search": search,
                    "page_size": "2",
                    "page": "0",
                }
            ),
        )
        response = asyncio.run(payments.admin_payments_list_route(request))
        payload = json.loads(response.text or "{}")
        assert payload["ok"] is True
        assert payload["total"] == expected_total
        assert len(payload["payments"]) == min(2, expected_total)
    engine.dispose()


@pytest.mark.parametrize(
    ("search", "expected_ids"),
    [
        ("dff9989138c117398e042b3938a6ce94c632e0eec12f042a8d67f947c8b49071", [42]),
        ("DFF9989138C117398E042B3938A6CE94C632E0EEC12F042A8D67F947C8B49071", [42]),
        ("dff99891", [42]),
        ("DFF99891", [42]),
        ("dff9989", []),
        ("42", [42]),
    ],
)
def test_payments_search_matches_full_and_prefix_transaction_id(
    monkeypatch, search: str, expected_ids: list[int]
) -> None:
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine, tables=TABLES)
    try:
        with Session(engine) as session:
            session.add_all(
                [
                    User(user_id=42, username="alice"),
                    User(user_id=99, username="bob"),
                ]
            )
            session.add_all(
                [
                    Payment(
                        payment_id=42,
                        transaction_id=(
                            "dff9989138c117398e042b3938a6ce94c632e0eec12f042a8d67f947c8b49071"
                        ),
                        user_id=42,
                        amount=100,
                        currency="RUB",
                        status="succeeded",
                    ),
                    Payment(
                        payment_id=99,
                        transaction_id=(
                            "aaaa424238c117398e042b3938a6ce94c632e0eec12f042a8d67f947c8b49071"
                        ),
                        user_id=99,
                        amount=200,
                        currency="RUB",
                        status="succeeded",
                    ),
                ]
            )
            session.commit()
            async_session = AsyncMock(spec=AsyncSession)
            async_session.execute.side_effect = session.execute
            async_session.scalars.side_effect = session.scalars
            context = AsyncMock()
            context.__aenter__.return_value = async_session
            monkeypatch.setattr(
                payments, "get_session_factory", lambda _: MagicMock(return_value=context)
            )
            monkeypatch.setattr(payments, "_require_admin_user_id", lambda _: 1)
            request = cast(
                web.Request,
                SimpleNamespace(
                    query={
                        "search": search,
                        "page_size": "25",
                        "page": "0",
                    }
                ),
            )
            response = asyncio.run(payments.admin_payments_list_route(request))
            payload = json.loads(response.text or "{}")
            assert payload["ok"] is True
            assert [item["payment_id"] for item in payload["payments"]] == expected_ids
    finally:
        engine.dispose()
