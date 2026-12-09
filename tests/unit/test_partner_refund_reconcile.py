from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock, MagicMock

from sqlalchemy.dialects import postgresql

from db.dal import partner_dal


def test_commission_reconciler_also_selects_reversed_payments() -> None:
    result = MagicMock()
    result.scalars.return_value.all.return_value = []
    session = MagicMock()
    session.execute = AsyncMock(return_value=result)

    asyncio.run(partner_dal.list_refunded_payments_with_active_commission(session, limit=10))

    statement = session.execute.await_args.args[0]
    sql = str(
        statement.compile(dialect=postgresql.dialect(), compile_kwargs={"literal_binds": True})
    )
    assert "'refunded'" in sql
    assert "'reversed'" in sql
