"""Nobody shares a subscription in the unit tests.

Their sessions are fakes prepared for the queries of one function and cannot answer the short
questions about shared access that many functions ask first. What happens when somebody does
share is tested on real PostgreSQL (``tests/integration/test_family_access_*``).
"""

from collections.abc import Iterator
from unittest.mock import AsyncMock, patch

import pytest


@pytest.fixture(autouse=True)
def nobody_shares() -> Iterator[None]:
    with (
        patch("db.dal.family_dal.holds_access", AsyncMock(return_value=False)),
        patch("db.dal.family_dal.anybody_shares", AsyncMock(return_value=False)),
        patch("db.dal.family_dal.ended_access", AsyncMock(return_value=None)),
        patch("db.dal.family_dal.given_devices", AsyncMock(return_value=0)),
        patch("db.dal.family_dal.premium_sharing_people", AsyncMock(return_value=set())),
        patch("bot.services.family_access_merge.lock", AsyncMock(return_value=set())),
    ):
        yield
