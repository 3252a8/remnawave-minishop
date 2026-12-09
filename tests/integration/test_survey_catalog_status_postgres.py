import asyncio
import os
from datetime import UTC, datetime
from uuid import uuid4

import pytest
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from db.base import Base
from db.broadcast_models import AdminBroadcast
from db.dal import survey_dal
from db.models import User
from db.survey_models import Survey, SurveyRecipient


def _survey(key: str, **values: object) -> Survey:
    fields: dict[str, object] = {
        "request_key": key,
        "question": key,
        "options": ["Yes", "No"],
        "targets": [],
        "audience_targets": None,
        "mode": "none",
        "benefit": {},
        **values,
    }
    return Survey(**fields)


@pytest.mark.skipif(
    not os.getenv("CORE_PERFORMANCE_TEST_DATABASE_URL"), reason="PostgreSQL required"
)
def test_catalog_status_filter_matches_editable_rule():
    async def exercise() -> None:
        engine = create_async_engine(os.environ["CORE_PERFORMANCE_TEST_DATABASE_URL"])
        try:
            async with engine.connect() as conn:
                schema = "survey_status_" + uuid4().hex
                await conn.execute(text(f'CREATE SCHEMA "{schema}"'))
                await conn.execute(text(f'SET LOCAL search_path TO "{schema}"'))
                await conn.run_sync(Base.metadata.create_all)
                async with AsyncSession(conn, expire_on_commit=False) as session:
                    session.add(User(user_id=1))
                    surveys = {
                        "draft": _survey("draft"),
                        "everyone": _survey("everyone", audience_targets=[]),
                        "segment": _survey("segment", targets=["active"]),
                        "answered": _survey("answered"),
                        "attached": _survey("attached"),
                        "closed": _survey("closed", closed=True, audience_targets=[]),
                    }
                    session.add_all(surveys.values())
                    await session.flush()
                    session.add(SurveyRecipient(survey_id=surveys["answered"].id, user_id=1))
                    session.add(
                        AdminBroadcast(
                            survey_id=surveys["attached"].id, scheduled_at=datetime.now(UTC)
                        )
                    )
                    await session.flush()

                    async def keys(status: survey_dal.SurveyStatus) -> set[str]:
                        rows = await session.scalars(
                            select(Survey.request_key).where(survey_dal.status_condition(status))
                        )
                        return set(rows)

                    assert await keys("draft") == {"draft"}
                    assert await keys("closed") == {"closed"}
                    assert await keys("active") == {"everyone", "segment", "answered", "attached"}
                    assert await survey_dal.status_counts(session) == {
                        "all": 6,
                        "active": 4,
                        "draft": 1,
                        "closed": 1,
                    }
                await conn.rollback()
        finally:
            await engine.dispose()

    asyncio.run(exercise())
