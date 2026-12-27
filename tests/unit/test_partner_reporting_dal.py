from __future__ import annotations

import asyncio
from datetime import UTC, date, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from sqlalchemy import create_engine
from sqlalchemy.dialects import postgresql
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Session

from db import partner_models as pm
from db.base import Base
from db.dal import partner_profile_reporting_dal, partner_reporting_dal
from db.partner_models import PartnerApplication, PartnerWithdrawal


@pytest.mark.parametrize(
    ("sort", "sql_fragment"),
    [
        ("user_asc", "display_label_snapshot"),
        ("status_desc", "partner_profiles.status"),
        ("rate_desc", "commission_bps"),
        ("clients_desc", "clients_count"),
        ("gross_desc", "gross_minor"),
        ("earned_desc", "earned_minor"),
        ("available_desc", "available_minor"),
        ("", "clients_count"),
    ],
)
def test_partner_list_sorting_compiles_for_postgres(sort: str, sql_fragment: str) -> None:
    count_result = MagicMock()
    count_result.scalar_one.return_value = 0
    rows_result = MagicMock()
    rows_result.scalars.return_value.all.return_value = []
    session = AsyncMock(spec=AsyncSession)
    session.execute.side_effect = [count_result, rows_result]

    profiles, total = asyncio.run(
        partner_reporting_dal.list_profiles(
            session,
            status=None,
            search=None,
            currency="RUB",
            sort=sort,
            limit=25,
            offset=0,
        )
    )

    assert profiles == []
    assert total == 0
    assert session.execute.await_count == 2
    list_call = session.execute.await_args_list[1]
    statement = list_call.args[0]
    compiled = str(statement.compile(dialect=postgresql.dialect()))
    assert "ORDER BY" in compiled
    assert sql_fragment in compiled


def test_partner_overview_all_time_has_no_date_cutoff() -> None:
    commission_result = MagicMock()
    commission_result.all.return_value = [
        SimpleNamespace(day=date(2023, 5, 4), gross=1000, commission=100),
    ]
    payout_result = MagicMock()
    payout_result.all.return_value = [
        SimpleNamespace(day=date(2024, 6, 5), paid=75),
    ]
    session = AsyncMock(spec=AsyncSession)
    session.execute.side_effect = [commission_result, payout_result]

    series = asyncio.run(partner_reporting_dal.overview_series(session, currency="RUB", since=None))

    assert series == [
        {
            "date": "2023-05-04",
            "gross_minor": 1000,
            "commission_minor": 100,
            "paid_minor": 0,
        },
        {
            "date": "2024-06-05",
            "gross_minor": 0,
            "commission_minor": 0,
            "paid_minor": 75,
        },
    ]
    commission_sql = str(
        session.execute.await_args_list[0].args[0].compile(dialect=postgresql.dialect())
    )
    payout_sql = str(
        session.execute.await_args_list[1].args[0].compile(dialect=postgresql.dialect())
    )
    assert "partner_commissions.created_at >=" not in commission_sql
    assert "partner_withdrawals.paid_at >=" not in payout_sql


def test_workspace_counts_filter_open_withdrawals_by_currency() -> None:
    engine = create_engine("sqlite://")
    Base.metadata.create_all(
        engine, tables=[PartnerApplication.__table__, PartnerWithdrawal.__table__]
    )
    with Session(engine) as db:
        session = AsyncMock(spec=AsyncSession)
        session.execute.side_effect = db.execute
        db.add(PartnerApplication(display_label_snapshot="Reviewed", message="", status="approved"))
        db.flush()
        assert asyncio.run(partner_reporting_dal.workspace_counts(session, currency="USD")) == {
            "pending_applications": 0,
            "has_applications": True,
            "open_withdrawals": 0,
        }
        db.add_all(
            PartnerApplication(display_label_snapshot="Applicant", message="", status="pending")
            for _ in range(7)
        )
        for index, (status, currency) in enumerate(
            [
                ("processing", "RUB"),
                ("requested", "RUB"),
                ("paid", "RUB"),
                ("requested", "USD"),
            ]
        ):
            db.add(
                PartnerWithdrawal(
                    partner_id=1,
                    method_id_snapshot="test",
                    method_type_snapshot="manual",
                    method_snapshot_json="{}",
                    debit_amount_minor=1,
                    debit_currency=currency,
                    currency_scale=2,
                    requisites_key_id="test",
                    masked_requisites="",
                    client_idempotency_key=str(index),
                    status=status,
                )
            )
        db.flush()
        assert asyncio.run(partner_reporting_dal.workspace_counts(session, currency="rub")) == {
            "pending_applications": 7,
            "has_applications": True,
            "open_withdrawals": 2,
        }


def test_reversed_commissions_are_excluded_not_double_subtracted() -> None:
    engine = create_engine("sqlite://")
    tables = [
        pm.PartnerProfile.__table__,
        pm.PartnerClient.__table__,
        pm.PartnerCommission.__table__,
        pm.PartnerLedgerEntry.__table__,
        pm.PartnerWithdrawal.__table__,
    ]
    Base.metadata.create_all(engine, tables=tables)
    day1, day2 = datetime(2026, 1, 1, tzinfo=UTC), datetime(2026, 1, 2, tzinfo=UTC)
    common = {"currency": "RUB", "currency_scale": 2, "commission_bps_snapshot": 1000}
    with Session(engine) as db:
        db.add_all(
            pm.PartnerProfile(partner_id=i, partner_code=f"c{i}", display_label_snapshot=f"P{i}")
            for i in (1, 2, 3, 4)
        )
        db.add_all(
            pm.PartnerCommission(
                commission_id=cid,
                partner_id=pid,
                partner_client_id=pid,
                gross_amount_minor=gross,
                commission_amount_minor=comm,
                status=status,
                source_paid_at=ts,
                available_at=ts,
                created_at=ts,
                **common,
            )
            for cid, pid, gross, comm, status, ts in [
                (1, 4, 10000, 1000, "reversed", day1),
                (2, 2, 10000, 1000, "available", day2),
                (3, 2, 10000, 1000, "reversed", day2),
                (4, 2, 5000, 500, "excluded", day2),
                (5, 3, 5000, 500, "pending", day2),
            ]
        )
        db.flush()
        session = AsyncMock(spec=AsyncSession)
        session.execute.side_effect = db.execute

        async def run() -> None:
            profiles, total = await partner_reporting_dal.list_profiles(
                session,
                status=None,
                search=None,
                currency="RUB",
                sort="earned_desc",
                limit=10,
                offset=0,
            )
            assert total == 4 and [p.partner_id for p in profiles] == [2, 3, 4, 1]
            overview = await partner_reporting_dal.overview_metrics(session, currency="RUB")
            assert overview["gross_minor"] == 35000
            assert overview["commissions_minor"] == 1500
            assert overview["pending_minor"] == 500
            series = await partner_reporting_dal.overview_series(
                session, currency="RUB", since=None
            )
            assert [(p["date"], p["gross_minor"], p["commission_minor"]) for p in series] == [
                ("2026-01-01", 10000, 0),
                ("2026-01-02", 25000, 1500),
            ]
            by_id = await partner_profile_reporting_dal.currency_metrics_by_ids(
                session, [1, 2, 3, 4], "RUB"
            )
            assert by_id[2] == {"payments_count": 2, "gross_minor": 20000, "earned_minor": 1000}
            assert by_id[4] == {"payments_count": 1, "gross_minor": 10000, "earned_minor": 0}

        asyncio.run(run())
    engine.dispose()
