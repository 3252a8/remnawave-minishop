import asyncio
import os
from uuid import uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import create_async_engine

from db.migrator.engine import Migration, run_migration_chains


def _create(connection: Connection) -> None:
    connection.execute(text("CREATE TABLE streamed (id INTEGER PRIMARY KEY)"))
    connection.execute(text("INSERT INTO streamed (id) SELECT generate_series(1, 3)"))


def _stream(connection: Connection) -> None:
    rows = connection.execute(
        text("SELECT id FROM streamed ORDER BY id"), execution_options={"yield_per": 1}
    )
    assert [row.id for row in rows] == [1, 2, 3]


def _alter(connection: Connection) -> None:
    connection.execute(text("ALTER TABLE streamed ADD COLUMN IF NOT EXISTS note TEXT"))


def test_a_streamed_table_can_be_altered_later_in_the_same_run() -> None:
    asyncio.run(_streamed_table_can_be_altered())


async def _streamed_table_can_be_altered() -> None:
    database = os.environ.get("CORE_PERFORMANCE_TEST_DATABASE_URL", "")
    if not database:
        pytest.skip("CORE_PERFORMANCE_TEST_DATABASE_URL is not set")

    schema = f"migration_engine_test_{uuid4().hex}"
    admin = create_async_engine(database)
    engine = create_async_engine(
        database, connect_args={"server_settings": {"search_path": schema}}
    )
    chain = [
        Migration("test.0001_create", "Create a table", _create),
        Migration("test.0002_stream", "Stream its rows", _stream),
        Migration("test.0003_alter", "Alter it afterwards", _alter),
    ]
    try:
        async with admin.begin() as connection:
            await connection.execute(text(f"CREATE SCHEMA {schema}"))
        async with engine.begin() as connection:
            await connection.run_sync(run_migration_chains, {"test": chain})
            applied = (
                await connection.execute(text("SELECT id FROM schema_migrations ORDER BY id"))
            ).scalars()
            assert list(applied) == [migration.id for migration in chain]
            columns = (
                await connection.execute(
                    text(
                        "SELECT column_name FROM information_schema.columns "
                        "WHERE table_schema = :schema AND table_name = 'streamed' "
                        "ORDER BY ordinal_position"
                    ),
                    {"schema": schema},
                )
            ).scalars()
            assert list(columns) == ["id", "note"]
    finally:
        await engine.dispose()
        async with admin.begin() as connection:
            await connection.execute(text(f"DROP SCHEMA IF EXISTS {schema} CASCADE"))
        await admin.dispose()
