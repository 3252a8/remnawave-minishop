import asyncio
import os
from datetime import UTC, datetime
from uuid import uuid4

import pytest
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from bot.services.marketing_audiences import AudienceFilters, matching_users
from bot.services.user_selection import user_filter_predicates
from db.activity_models import AdAttribution, AdCampaign
from db.audience_snapshot import AudienceSnapshot
from db.base import Base
from db.dal.audience_snapshot_dal import audience_history, record_audience
from db.dal.user_sources import active_source_counts
from db.migrator.chain_0160_audience_sources import _upgrade, backfill_audience_sources
from db.models import Payment, Subscription, User
from db.partner_models import PartnerClient, PartnerProfile


def at(day: int) -> datetime:
    return datetime(2025, 10, day, 12, tzinfo=UTC)


def subscription(user_id: int, start: int, end: int, provider: str | None = "test"):
    return Subscription(
        subscription_id=user_id,
        user_id=user_id,
        panel_user_uuid=str(user_id),
        start_date=at(start),
        end_date=at(end),
        provider=provider,
        is_active=True,
        duration_months=1,
    )


async def _seed(session: AsyncSession) -> None:
    # 1 invites; 2 is invited; 3 is invited and later a partner's client; 4 came from an ad
    # on the 5th; 5 is invited and from an ad; 6 came on their own; 7 is banned; 8 came on
    # their own, and a year's purchase without a snapshot outlasts their expired subscription.
    session.add(User(user_id=1))
    await session.flush()
    session.add_all(
        User(user_id=uid, is_banned=uid == 7, referred_by_id=1 if uid in {2, 3, 5} else None)
        for uid in range(2, 9)
    )
    await session.flush()
    session.add_all(
        [
            subscription(2, 1, 28),
            subscription(3, 2, 28),
            subscription(4, 3, 28),
            subscription(5, 1, 28, provider="trial"),
            subscription(6, 1, 28, provider=None),
            subscription(7, 1, 28),
            Subscription(
                subscription_id=8,
                user_id=8,
                panel_user_uuid="8",
                start_date=at(5),
                end_date=at(7),
                provider="tribute",
                is_active=False,
                status_from_panel="EXPIRED",
                duration_months=12,
            ),
        ]
    )
    session.add(
        Payment(
            payment_id=8,
            user_id=8,
            status="succeeded",
            provider="tribute",
            currency="RUB",
            amount=10,
            subscription_duration_months=12,
            created_at=at(5),
            fulfilled_at=at(5),
        )
    )
    session.add(
        PartnerProfile(
            partner_id=1, user_id=1, partner_code="partner-one", display_label_snapshot="One"
        )
    )
    session.add(AdCampaign(ad_campaign_id=1, source="channel", start_param="ad1"))
    await session.flush()
    session.add(
        PartnerClient(
            partner_id=1,
            client_user_id=3,
            public_client_id="client-3",
            public_label_snapshot="Three",
            source="referral_import",
            attributed_at=at(6),
        )
    )
    session.add_all(
        [
            AdAttribution(user_id=4, ad_campaign_id=1, first_start_at=at(5)),
            AdAttribution(user_id=5, ad_campaign_id=1, first_start_at=at(1)),
        ]
    )
    await session.flush()


@pytest.mark.skipif(
    not os.getenv("CORE_PERFORMANCE_TEST_DATABASE_URL"), reason="PostgreSQL required"
)
def test_source_audience_is_estimated_once_and_then_observed():
    async def exercise() -> None:
        engine = create_async_engine(os.environ["CORE_PERFORMANCE_TEST_DATABASE_URL"])
        try:
            async with engine.connect() as conn:
                schema = "sources_" + uuid4().hex
                await conn.execute(text(f'CREATE SCHEMA "{schema}"'))
                await conn.execute(text(f'SET LOCAL search_path TO "{schema}"'))
                await conn.run_sync(Base.metadata.create_all)
                async with AsyncSession(conn, expire_on_commit=False) as session:
                    await _seed(session)
                    session.add_all(
                        AudienceSnapshot(
                            day=at(day).date(),
                            observed_at=at(day),
                            total=0,
                            paid=0,
                            trial=0,
                            free=0,
                        )
                        for day in (2, 4, 5, 6, 8, 9)
                    )
                    await session.flush()
                    for _ in range(2):
                        await conn.run_sync(backfill_audience_sources, at(9))
                    session.expire_all()
                    history = {
                        str(row["date"])[-2:]: row for row in await audience_history(session)
                    }
                    assert {day: row["sources"] for day, row in history.items()} == {
                        # The partner and the ad count from their own day; invitations always.
                        "02": {"invited": 3, "self": 1},
                        "04": {"invited": 3, "self": 2},
                        "05": {"ad": 1, "invited": 3, "self": 2},
                        "06": {"ad": 1, "invited": 2, "partner": 1, "self": 2},
                        # The purchase claims a year, the subscription ended on the 7th.
                        "08": {"ad": 1, "invited": 2, "partner": 1, "self": 1},
                        "09": None,
                    }
                    assert history["06"]["sources_restored"] is True

                    await record_audience(session, at(10))
                    session.expire_all()
                    observed = {
                        str(row["date"])[-2:]: row for row in await audience_history(session)
                    }["10"]
                    assert observed["sources"] == {"ad": 1, "invited": 2, "partner": 1, "self": 1}
                    assert observed["sources_restored"] is False
                    assert observed["total"] == sum(observed["sources"].values())
                    assert await active_source_counts(session, at(10)) == observed["sources"]
        finally:
            await engine.dispose()

    asyncio.run(exercise())


@pytest.mark.skipif(
    not os.getenv("CORE_PERFORMANCE_TEST_DATABASE_URL"), reason="PostgreSQL required"
)
def test_users_list_filters_by_source():
    async def exercise() -> None:
        engine = create_async_engine(os.environ["CORE_PERFORMANCE_TEST_DATABASE_URL"])
        try:
            async with engine.connect() as conn:
                schema = "sources_" + uuid4().hex
                await conn.execute(text(f'CREATE SCHEMA "{schema}"'))
                await conn.execute(text(f'SET LOCAL search_path TO "{schema}"'))
                await conn.run_sync(Base.metadata.create_all)
                async with AsyncSession(conn, expire_on_commit=False) as session:
                    await _seed(session)
                    matches = {}
                    for source in ("partner", "invited", "ad", "self"):
                        predicates = await user_filter_predicates(
                            {"source": source}, sessions=None, panel=None
                        )
                        rows = await session.scalars(
                            select(User.user_id).where(*predicates).order_by(User.user_id)
                        )
                        matches[source] = list(rows)
                    # The inviter, who has no subscription, came on their own too.
                    assert matches == {
                        "partner": [3],
                        "invited": [2, 5],
                        "ad": [4],
                        "self": [1, 6, 7, 8],
                    }
                    with pytest.raises(ValueError):
                        await user_filter_predicates({"source": "friend"}, None, None)
                    for source, expected in matches.items():
                        filters = AudienceFilters.model_validate({"source": source})
                        members = await matching_users(
                            async_sessionmaker(conn), None, None, filters
                        )
                        assert sorted(members) == expected
        finally:
            await engine.dispose()

    asyncio.run(exercise())


@pytest.mark.skipif(
    not os.getenv("CORE_PERFORMANCE_TEST_DATABASE_URL"), reason="PostgreSQL required"
)
def test_migration_adds_columns_to_recorded_snapshots():
    async def exercise() -> None:
        engine = create_async_engine(os.environ["CORE_PERFORMANCE_TEST_DATABASE_URL"])
        try:
            async with engine.connect() as conn:
                schema = "sources_" + uuid4().hex
                await conn.execute(text(f'CREATE SCHEMA "{schema}"'))
                await conn.execute(text(f'SET LOCAL search_path TO "{schema}"'))
                await conn.run_sync(Base.metadata.create_all)
                for column in ("sources", "sources_restored"):
                    await conn.execute(
                        text(f"ALTER TABLE admin_audience_snapshots DROP COLUMN {column}")
                    )
                await conn.execute(
                    text("""
                        INSERT INTO admin_audience_snapshots
                            (day, observed_at, total, paid, trial, free)
                        VALUES ('2025-10-02', '2025-10-02 12:00+00', 3, 2, 1, 0)
                    """)
                )
                for _ in range(2):
                    await conn.run_sync(_upgrade)
                row = (
                    await conn.execute(
                        text("""
                            SELECT total, sources, sources_restored FROM admin_audience_snapshots
                        """)
                    )
                ).one()
                assert tuple(row) == (3, {}, True)
        finally:
            await engine.dispose()

    asyncio.run(exercise())
