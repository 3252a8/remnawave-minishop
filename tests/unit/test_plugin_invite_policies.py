import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from bot.infra.invite_policies import (
    InvitePolicyContext,
    InvitePolicyDecision,
    InviteStage,
    register_invite_policy,
    reset_invite_policies,
)
from bot.services.registration_invite_gate import evaluate_registration_invite
from tests.support.settings_stub import settings_stub


@asynccontextmanager
async def invite_session() -> AsyncIterator[AsyncSession]:
    engine = create_async_engine("sqlite+aiosqlite://")
    try:
        async with AsyncSession(engine) as session:
            await session.execute(text("CREATE TABLE tokens (token TEXT PRIMARY KEY)"))
            await session.execute(text("INSERT INTO tokens VALUES ('inv_example')"))
            yield session
    finally:
        reset_invite_policies()
        await engine.dispose()


async def _single_use_invite(context: InvitePolicyContext) -> InvitePolicyDecision:
    if context.raw_invite != "inv_example":
        return InvitePolicyDecision()
    query = (
        "SELECT token FROM tokens WHERE token = :token"
        if context.stage == "preflight"
        else "DELETE FROM tokens WHERE token = :token RETURNING token"
    )
    result = await context.session.scalar(text(query), {"token": context.raw_invite})
    return InvitePolicyDecision("allow" if result else "deny")


def test_preflight_leaves_the_token_available_for_registration():
    asyncio.run(_preflight_leaves_the_token_available_for_registration())


async def _preflight_leaves_the_token_available_for_registration():
    settings = settings_stub(REGISTRATION_INVITE_ONLY_ENABLED=True, REFERRAL_PROGRAM_ENABLED=False)
    register_invite_policy(_single_use_invite)
    stages: tuple[InviteStage, ...] = ("preflight", "preflight", "register")
    async with invite_session() as session:
        for stage in stages:
            check = await evaluate_registration_invite(
                session, "inv_example", settings=settings, current_user_id=None, stage=stage
            )
            assert check.allowed
        replay = await evaluate_registration_invite(
            session, "inv_example", settings=settings, current_user_id=None, stage="register"
        )
        assert replay.requires_invite


def test_policy_denial_rolls_back_an_earlier_token_consumption():
    asyncio.run(_policy_denial_rolls_back_an_earlier_token_consumption())


async def _policy_denial_rolls_back_an_earlier_token_consumption():
    settings = settings_stub(REGISTRATION_INVITE_ONLY_ENABLED=False, REFERRAL_PROGRAM_ENABLED=False)

    async def veto(context: InvitePolicyContext) -> InvitePolicyDecision:
        assert context.telegram_id == 42
        assert context.core_result.allowed
        return InvitePolicyDecision("deny")

    register_invite_policy(_single_use_invite)
    register_invite_policy(veto)
    async with invite_session() as session:
        denied = await evaluate_registration_invite(
            session,
            "inv_example",
            settings=settings,
            current_user_id=None,
            stage="register",
            telegram_id=42,
        )
        assert denied.requires_invite
        assert await session.scalar(text("SELECT token FROM tokens")) == "inv_example"
