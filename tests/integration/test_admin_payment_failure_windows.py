"""The payment transition creates one aggregate even when customer alerts are suppressed."""

import asyncio
import os
import uuid

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from db.migrator.chain_0133_admin_payment_failure_log import CHAIN_0133_ADMIN_PAYMENT_FAILURE_LOG


@pytest.mark.skipif(
    not os.getenv("CORE_PERFORMANCE_TEST_DATABASE_URL"), reason="PostgreSQL required"
)
def test_failed_transitions_are_deduplicated_and_user_expiries_excluded():
    async def run():
        engine = create_async_engine(os.environ["CORE_PERFORMANCE_TEST_DATABASE_URL"])
        try:
            async with engine.connect() as conn:
                schema = "failure_window_" + uuid.uuid4().hex
                await conn.execute(text(f'CREATE SCHEMA "{schema}"'))
                await conn.execute(text(f'SET LOCAL search_path TO "{schema}"'))
                await conn.execute(
                    text("""CREATE TABLE payments (
                    payment_id int, provider text, status text, failure_kind text,
                    failure_http_status int, failure_provider_code text,
                    provider_cancellation_party text, provider_cancellation_reason text
                )""")
                )
                await conn.run_sync(CHAIN_0133_ADMIN_PAYMENT_FAILURE_LOG[0].upgrade)
                await conn.execute(
                    text("""INSERT INTO payments VALUES
                    (1,'demo','pending',NULL,503,'<code>',NULL,NULL),
                    (2,'demo','failed','checkout_expired',NULL,NULL,NULL,NULL),
                    (3,'demo','failed',NULL,NULL,NULL,'user',NULL),
                    (4,'demo','failed_creation','provider_request_rejected',403,NULL,NULL,NULL)""")
                )
                for status in ("failed", "failed", "succeeded"):
                    await conn.execute(
                        text("UPDATE payments SET status=:status WHERE payment_id=1"),
                        {"status": status},
                    )
                row = (
                    await conn.execute(
                        text("SELECT failures,reason FROM admin_payment_failure_windows")
                    )
                ).one()
                assert tuple(row) == (2, "<code>")
                await conn.rollback()
        finally:
            await engine.dispose()

    asyncio.run(run())
