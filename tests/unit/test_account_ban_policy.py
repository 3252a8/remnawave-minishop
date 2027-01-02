import asyncio
from unittest.mock import AsyncMock, patch

import pytest

from bot.services import account_roles
from bot.services.account_roles import ROLE_ADMIN, ROLE_OWNER


@pytest.mark.parametrize(
    "actor,target,active_roles,others,via_api_token,allowed",
    [
        (1, 1, {(1, ROLE_OWNER)}, 2, False, False),
        (2, 50, {(2, ROLE_ADMIN)}, 0, False, True),
        (2, 50, {(2, ROLE_ADMIN)}, 0, True, True),
        (None, 50, set(), 0, False, True),
        (2, 3, {(2, ROLE_ADMIN), (3, ROLE_ADMIN)}, 1, False, False),
        (None, 3, {(3, ROLE_ADMIN)}, 1, False, False),
        (1, 3, {(1, ROLE_OWNER), (3, ROLE_ADMIN)}, 0, False, True),
        (1, 3, {(1, ROLE_OWNER), (3, ROLE_ADMIN)}, 1, True, False),
        (2, 1, {(2, ROLE_ADMIN), (1, ROLE_OWNER)}, 2, False, False),
        (1, 4, {(1, ROLE_OWNER), (4, ROLE_OWNER)}, 0, False, False),
        (1, 4, {(1, ROLE_OWNER), (4, ROLE_OWNER)}, 1, False, True),
        (1, 4, {(1, ROLE_OWNER), (4, ROLE_OWNER)}, 1, True, False),
    ],
)
def test_account_moderation_policy(
    actor: int | None,
    target: int,
    active_roles: set[tuple[int, str]],
    others: int,
    via_api_token: bool,
    allowed: bool,
) -> None:
    session = AsyncMock()
    session.scalar.return_value = others

    async def fake_has_role(_session: object, user_id: int, role: str) -> bool:
        return (user_id, role) in active_roles

    with patch.object(account_roles, "has_role", side_effect=fake_has_role):
        if via_api_token:
            result = asyncio.run(
                account_roles.can_moderate_account(session, actor, target, via_api_token=True)
            )
        else:
            result = asyncio.run(account_roles.can_ban_account(session, actor, target))
        assert result is allowed
    assert "pg_advisory_xact_lock" in str(session.execute.call_args.args[0])
