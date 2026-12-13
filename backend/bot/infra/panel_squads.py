"""Plugin resolution of managed internal squads before panel writes."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING, Literal

from sqlalchemy.ext.asyncio import AsyncSession

if TYPE_CHECKING:
    from config.tariffs_config import Tariff
    from db.models import Subscription

PanelSquadTrigger = Literal["create", "activation", "extension", "switch", "sync"]


@dataclass(frozen=True, slots=True)
class PanelSquadResolutionContext:
    session: AsyncSession
    user_id: int
    panel_user_uuid: str | None
    subscription: Subscription | None
    tariff: Tariff | None
    previous_tariff_key: str | None
    managed_internal_squads: tuple[str, ...]
    trigger: PanelSquadTrigger
    include_premium: bool


@dataclass(frozen=True, slots=True)
class PanelSquadResolution:
    managed_internal_squads: tuple[str, ...] | None = None
    extra_internal_squads: tuple[str, ...] = ()
    removed_internal_squads: tuple[str, ...] = ()

    def effective_squads(self, baseline: tuple[str, ...]) -> tuple[str, ...]:
        managed = baseline if self.managed_internal_squads is None else self.managed_internal_squads
        removed = set(self.removed_internal_squads)
        return tuple(
            dict.fromkeys(
                squad for squad in (*managed, *self.extra_internal_squads) if squad not in removed
            )
        )


PanelSquadResolver = Callable[[PanelSquadResolutionContext], Awaitable[PanelSquadResolution | None]]
_resolvers: list[PanelSquadResolver] = []


def register_panel_squads_resolver(resolver: PanelSquadResolver) -> None:
    if resolver not in _resolvers:
        _resolvers.append(resolver)


def reset_panel_squads_resolvers() -> None:
    _resolvers.clear()


def has_panel_squads_resolvers() -> bool:
    return bool(_resolvers)


async def resolve_panel_squads(
    context: PanelSquadResolutionContext,
    *,
    initial: PanelSquadResolution | None = None,
) -> PanelSquadResolution | None:
    baseline = context.managed_internal_squads
    result = initial
    for resolver in tuple(_resolvers):
        managed = baseline if result is None else result.effective_squads(baseline)
        decision = await resolver(replace(context, managed_internal_squads=managed))
        if decision is None or decision == PanelSquadResolution():
            continue
        if result is None:
            result = decision
        elif decision.managed_internal_squads is None:
            result = PanelSquadResolution(
                result.managed_internal_squads,
                (*result.extra_internal_squads, *decision.extra_internal_squads),
                (*result.removed_internal_squads, *decision.removed_internal_squads),
            )
        else:
            result = replace(
                decision,
                removed_internal_squads=(
                    *result.removed_internal_squads,
                    *decision.removed_internal_squads,
                ),
            )
    return result
