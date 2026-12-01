"""Plugin policies for the registration invite gate."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING, Literal

from sqlalchemy.ext.asyncio import AsyncSession

if TYPE_CHECKING:
    from bot.services.registration_invite_gate import RegistrationInviteCheck

InviteStage = Literal["preflight", "register"]


@dataclass(frozen=True, slots=True)
class InvitePolicyContext:
    session: AsyncSession
    raw_invite: str | None
    source: str
    stage: InviteStage
    current_user_id: int | None
    telegram_id: int | None
    email: str | None
    core_result: RegistrationInviteCheck


@dataclass(frozen=True, slots=True)
class InvitePolicyDecision:
    action: Literal["pass", "allow", "deny"] = "pass"
    inviter_user_id: int | None = None


InvitePolicy = Callable[[InvitePolicyContext], Awaitable[InvitePolicyDecision]]
_policies: list[InvitePolicy] = []


def register_invite_policy(policy: InvitePolicy) -> None:
    if policy not in _policies:
        _policies.append(policy)


def reset_invite_policies() -> None:
    _policies.clear()


def has_invite_policies() -> bool:
    return bool(_policies)


async def decide_invite(context: InvitePolicyContext) -> InvitePolicyDecision:
    decision = InvitePolicyDecision()
    for policy in tuple(_policies):
        candidate = await policy(context)
        if candidate.action == "deny":
            return candidate
        if candidate.action == "allow" and decision.action == "pass":
            decision = candidate
    return decision
