import logging
import time
from collections.abc import Callable
from datetime import datetime
from typing import TYPE_CHECKING, Any

from aiogram import Bot
from aiogram.types import InlineKeyboardMarkup
from aiogram.utils.text_decorations import html_decoration as hd
from sqlalchemy.ext.asyncio import AsyncSession

from bot.middlewares.i18n import JsonI18n
from bot.services.family_premium_pool import PremiumPeriod, only_reads, owner_premium_allowance
from bot.services.message_audit import (
    log_user_message_delivery as log_user_message_delivery,
)
from bot.services.panel_api_service import PanelApiService
from bot.services.subscription_service_impl.core import SubscriptionService
from bot.services.traffic_topup_accounting import consume_topup_overflow
from bot.utils.date_utils import month_start
from bot.utils.traffic_reset import previous_traffic_reset, traffic_period_starts_match
from config.settings import Settings
from config.tariffs_config import Tariff
from db.dal import tariff_dal, user_panel_squad_override_dal
from db.models import Subscription
from db.tariff_squad_sync import (
    remember_subscription_tariff_managed_squads,
    tariff_squad_override_detection_uuids,
)

from .tariff_worker_premium_batches import (
    PremiumSquadMutationPlan,
    TariffSquadMutationPlan,
    TariffWorkerPremiumBatchMixin,
)
from .tariff_worker_premium_usage import TariffWorkerPremiumUsageMixin
from .tariff_worker_premium_warnings import (
    TariffWorkerPremiumWarningMixin,
    _PremiumTariff,
)
from .tariff_worker_shared import (
    PREMIUM_WARNING_DEPLETED_LEVEL,
    PREMIUM_WARNING_LEVEL_OFFSET,
    TARIFF_WORKER_SQUAD_CONFIRMATION_CACHE_TTL_SECONDS,
    fmt_bytes,
    resolve_flexible_limit_baseline,
)
from .tariff_worker_squads import (
    internal_squad_uuid_set,
    log_premium_squad_panel_patch,
    panel_active_squad_uuid_set,
    usable_fast_squads,
)

logger = logging.getLogger(__name__)


def _external_matches(payload: dict, snapshot: dict | None) -> bool:
    if "externalSquadUuid" not in payload:
        return True
    if not snapshot or "externalSquadUuid" not in snapshot:
        return False
    return (snapshot["externalSquadUuid"] or None) == (payload["externalSquadUuid"] or None)


class TariffWorkerPremiumMixin(
    TariffWorkerPremiumWarningMixin,
    TariffWorkerPremiumUsageMixin,
    TariffWorkerPremiumBatchMixin,
):
    settings: Settings
    panel_service: PanelApiService
    subscription_service: SubscriptionService
    bot: Bot | None
    i18n: JsonI18n | None
    _premium_squad_match_cache: dict[tuple[str, tuple[str, ...]], float]

    if TYPE_CHECKING:
        PREMIUM_RESET_NOTICE_LEVEL: int

        async def _user_lang(self, session: AsyncSession, user_id: int) -> str: ...
        def _period_tariff_traffic_strategy(self, tariff: Any | None = None) -> str: ...
        def _premium_traffic_strategy_for_subscription(
            self,
            sub: Any | None,
            *,
            panel_user_data: dict[str, Any] | None = None,
            tariff: Any | None = None,
        ) -> str: ...
        def _usage_placeholders(self, used_bytes: int, limit_bytes: int) -> dict: ...
        def _traffic_next_reset_note(
            self,
            translate: Callable[..., str],
            *,
            kind: str,
            period_start_at: datetime | None,
            reset_available_bytes: int,
            user_lang: str,
            next_reset_at: datetime | None = None,
            traffic_strategy: str | None = None,
        ) -> str: ...
        def _panel_next_traffic_reset_at(
            self,
            panel_user_data: dict[str, Any] | None,
            *,
            now: datetime | None = None,
            fallback_strategy: str | None = None,
        ) -> datetime | None: ...
        def _next_traffic_reset_after(
            self,
            period_start_at: datetime | None,
            strategy: str,
            *,
            now: datetime | None = None,
        ) -> datetime | None: ...
        def _traffic_topup_markup(
            self, user_lang: str, kind: str
        ) -> InlineKeyboardMarkup | None: ...
        async def _send_traffic_warning_email(
            self,
            session: AsyncSession,
            *,
            user_id: int,
            subject_key: str,
            message_text: str,
            kind: str,
            warning_key: str,
            audit_content: str,
        ) -> bool: ...
        def _traffic_notice_channels_available(self) -> bool: ...
        def _traffic_reset_notice_is_reassuring(
            self, used_bytes: int, limit_bytes: int
        ) -> bool: ...
        async def _send_traffic_reset_notice(
            self,
            session: AsyncSession,
            *,
            sub: Subscription,
            subject_key: str,
            message_text: str,
            kind: str,
            warning_key: str,
            audit_content: str,
        ) -> None: ...
        async def _sync_premium_connection_state(
            self,
            sub: Subscription,
            *,
            should_limit: bool,
            newly_limited: bool,
            node_uuids: list[str],
            start_date: str,
            end_date: str,
            panel_username: str | None,
        ) -> None: ...

    async def _sync_premium_squad_limit(
        self,
        session: AsyncSession,
        sub: Subscription,
        tariff: _PremiumTariff,
        now: datetime,
        *,
        panel_username: str | None = None,
        panel_user_dict: dict[str, Any] | None = None,
        panel_view: str = "unknown",
        fast_snapshot: bool = False,
    ) -> None:
        if not getattr(tariff, "premium_squad_uuids", None):
            if (
                any(
                    int(value or 0) > 0
                    for value in (
                        sub.premium_baseline_bytes,
                        sub.premium_topup_balance_bytes,
                        sub.premium_used_bytes,
                    )
                )
                or sub.premium_is_limited
            ):
                sub.premium_baseline_bytes = 0
                sub.premium_topup_balance_bytes = 0
                sub.premium_used_bytes = 0
                sub.premium_is_limited = False
            await self._sync_tariff_squads_without_premium(
                session,
                sub,
                tariff,
                panel_user_dict=panel_user_dict,
                panel_view=panel_view,
            )
            return

        configured_unlimited = getattr(tariff, "premium_unlimited", None)
        tariff_has_premium_limit = (
            not bool(configured_unlimited)
            if configured_unlimited is not None
            else bool(
                int(getattr(tariff, "premium_monthly_bytes", 0) or 0) > 0
                or getattr(tariff, "premium_topup_packages", None)
            )
        )
        regular_panel_user_dict = (
            panel_user_dict
            if str(getattr(tariff, "billing_model", "") or "").lower() == "period"
            else None
        )
        premium_period_start = self.subscription_service._premium_accounting_period_start(
            sub,
            now,
            panel_user_data=regular_panel_user_dict,
            tariff=tariff,
        )
        effective_strategy = self._premium_traffic_strategy_for_subscription(
            sub,
            panel_user_data=regular_panel_user_dict,
            tariff=tariff,
        )
        is_trial_premium_tariff = bool(getattr(tariff, "key", "") == "trial")
        previous_premium_period_start = getattr(sub, "premium_period_start_at", None)
        same_period = self._same_premium_period(
            previous_premium_period_start,
            premium_period_start,
            traffic_strategy=effective_strategy,
        )
        if (
            effective_strategy == "NO_RESET"
            and previous_premium_period_start is not None
            and premium_period_start != month_start(now)
        ):
            same_period = True
        flexible_limits = await tariff_dal.get_active_flexible_traffic_limits(
            session,
            subscription_id=sub.subscription_id,
            at=now,
        )
        configured_premium_baseline = flexible_limits.get("premium_traffic")
        premium_baseline = await resolve_flexible_limit_baseline(
            session,
            subscription_id=sub.subscription_id,
            kind="premium_traffic",
            at=now,
            active_baseline=configured_premium_baseline,
            stored_baseline=getattr(sub, "premium_baseline_bytes", None),
            default_baseline=int(tariff.premium_monthly_bytes or 0),
            preserve_without_history=False,
        )
        premium_topup_balance = int(sub.premium_topup_balance_bytes or 0)
        premium_topup_used = (
            int(getattr(sub, "premium_topup_used_bytes", 0) or 0) if same_period else 0
        )
        premium_topup_balance = await self._repair_premium_topup_balance_from_ledger(
            session,
            sub,
            premium_period_start,
            premium_topup_balance,
            premium_topup_used,
        )
        # Admin-side overrides for free gifted premium traffic.
        premium_unlimited_override = bool(getattr(sub, "premium_unlimited_override", False))
        premium_bonus = max(0, int(getattr(sub, "premium_bonus_bytes", 0) or 0))
        premium_limit = (
            premium_baseline + premium_topup_balance + premium_topup_used + premium_bonus
        )
        start_date = premium_period_start.date().isoformat()
        end_date = now.date().isoformat()
        unmetered_premium_access = not tariff_has_premium_limit
        if unmetered_premium_access:
            node_uuids: list[str] = []
            premium_used = max(0, int(getattr(sub, "premium_used_bytes", 0) or 0))
        else:
            node_uuids = await self._premium_node_uuids_for_tariff(tariff)
            if not node_uuids:
                logger.warning("Premium squads for tariff %s have no accessible nodes", tariff.key)
                return

            fresh = await self._premium_usage_with_people(
                session,
                sub,
                node_uuids,
                PremiumPeriod.of(
                    premium_period_start,
                    now,
                    previous_premium_period_start if same_period else None,
                ),
                panel_username=panel_username,
            )
            if fresh is None:
                return
            fresh_premium_used, counted_from = fresh
            premium_used = self._premium_usage_with_partial_stats_floor(
                sub,
                fresh_premium_used,
                node_uuids,
                counted_from,
                end_date,
                same_period=same_period,
            )

        shared_allowance = await owner_premium_allowance(session, sub)
        if shared_allowance is not None:
            premium_baseline = premium_limit = shared_allowance.limit_bytes
            premium_used = shared_allowance.used_bytes
            premium_unlimited_override = shared_allowance.unlimited
            premium_topup_balance = premium_topup_used = premium_bonus = 0
        # The owner hears about the shared allowance; a trial has nothing to top up.
        quiet = is_trial_premium_tariff or shared_allowance is not None

        premium_next_reset_at = self._panel_next_traffic_reset_at(
            regular_panel_user_dict
            if self.subscription_service._premium_traffic_strategy_inherits_regular(
                sub,
                tariff=tariff,
            )
            else None,
            now=now,
            fallback_strategy=effective_strategy,
        ) or self._next_traffic_reset_after(
            premium_period_start,
            effective_strategy,
            now=now,
        )

        if not premium_unlimited_override and not unmetered_premium_access:
            consumption = consume_topup_overflow(
                balance_bytes=premium_topup_balance,
                used_bytes=premium_topup_used,
                traffic_used_bytes=int(premium_used),
                allowance_bytes=premium_baseline + premium_bonus,
            )
            if consumption.consumed_bytes > 0:
                premium_topup_balance = consumption.balance_bytes
                premium_topup_used = consumption.used_bytes
                premium_limit = (
                    premium_baseline + premium_topup_balance + premium_topup_used + premium_bonus
                )

        should_limit = (
            False
            if premium_unlimited_override or unmetered_premium_access
            else premium_used >= premium_limit
        )
        access_state_changed = bool(sub.premium_is_limited) != should_limit
        # Override discovery can persist changes. Confirm transitions, resets, possible
        # usage leaks and manual assignments before doing any of that work.
        if fast_snapshot and (
            access_state_changed
            or not same_period
            or (should_limit and premium_used > int(sub.premium_used_bytes or 0))
            or (
                isinstance(session, AsyncSession)
                and await user_panel_squad_override_dal.get_active_overrides(
                    session, user_id=int(sub.user_id), panel_user_uuid=sub.panel_user_uuid
                )
            )
        ):
            full = await self._get_full_panel_user_for_squad_confirmation(
                sub.panel_user_uuid, fresh=True
            )
            return await self._sync_confirmed_premium_user(session, sub, tariff, now, full)
        managed_squads = self.subscription_service._panel_squads_for_tariff(
            tariff,
            include_premium=not should_limit,
        )
        override_detection_managed_squads = tariff_squad_override_detection_uuids(sub, tariff)
        await self.subscription_service.deactivate_panel_managed_internal_overrides(
            session,
            user_id=int(sub.user_id),
            panel_user_uuid=sub.panel_user_uuid,
            managed_internal_squads=override_detection_managed_squads,
        )
        effective_payload = {
            "uuid": sub.panel_user_uuid,
            **(
                await self.subscription_service.build_effective_panel_squad_fields(
                    session,
                    user_id=int(sub.user_id),
                    panel_user_uuid=sub.panel_user_uuid,
                    external_default_uuid=getattr(tariff, "external_squad_uuid", None),
                    previous_external_uuid=getattr(sub, "tariff_managed_external_uuid", None),
                    managed_internal_squads=managed_squads,
                    override_detection_managed_internal_squads=(override_detection_managed_squads),
                    panel_user_snapshot=panel_user_dict,
                    discover_panel_overrides=True,
                    fetch_panel_snapshot=False,
                    include_internal_squads=True,
                    source="premium_squad_limit",
                    subscription=sub,
                    tariff=tariff if isinstance(tariff, Tariff) else None,
                    include_premium=not should_limit,
                )
            ),
        }
        desired_set = internal_squad_uuid_set(effective_payload.get("activeInternalSquads"))
        squad_match_cache_key = self._premium_squad_match_cache_key(
            sub.panel_user_uuid,
            desired_set,
        )
        panel_needs_update = access_state_changed
        panel_squads_confirmed = False
        panel_user_for_report = panel_user_dict
        panel_view_for_report = panel_view
        panel_update_reasons: list[str] = []
        if access_state_changed:
            panel_update_reasons.append(
                "premium_access_limited" if should_limit else "premium_access_restored"
            )

        current_known, current_set = panel_active_squad_uuid_set(panel_user_dict)
        if current_known:
            current_mismatch = desired_set != current_set or not _external_matches(
                effective_payload, panel_user_dict
            )
            if not current_mismatch:
                panel_needs_update = False
                panel_squads_confirmed = True
            elif panel_view == "list":
                if (
                    not fast_snapshot
                    and _external_matches(effective_payload, panel_user_dict)
                    and self._premium_squad_match_cache_is_fresh(squad_match_cache_key)
                ):
                    panel_needs_update = False
                    panel_squads_confirmed = True
                else:
                    full_panel_user = await self._get_full_panel_user_for_squad_confirmation(
                        sub.panel_user_uuid,
                        fresh=fast_snapshot,
                    )
                    full_known, full_set = panel_active_squad_uuid_set(full_panel_user)
                    if fast_snapshot:
                        return await self._sync_confirmed_premium_user(
                            session, sub, tariff, now, full_panel_user
                        )
                    if full_known:
                        panel_user_for_report = full_panel_user
                        panel_view_for_report = "full_fetch"
                        effective_payload = {
                            "uuid": sub.panel_user_uuid,
                            **(
                                await self.subscription_service.build_effective_panel_squad_fields(
                                    session,
                                    user_id=int(sub.user_id),
                                    panel_user_uuid=sub.panel_user_uuid,
                                    external_default_uuid=getattr(
                                        tariff, "external_squad_uuid", None
                                    ),
                                    previous_external_uuid=getattr(
                                        sub, "tariff_managed_external_uuid", None
                                    ),
                                    managed_internal_squads=managed_squads,
                                    override_detection_managed_internal_squads=(
                                        override_detection_managed_squads
                                    ),
                                    panel_user_snapshot=full_panel_user,
                                    discover_panel_overrides=True,
                                    fetch_panel_snapshot=False,
                                    include_internal_squads=True,
                                    source="premium_squad_limit",
                                    subscription=sub,
                                    tariff=tariff if isinstance(tariff, Tariff) else None,
                                    include_premium=not should_limit,
                                )
                            ),
                        }
                        desired_set = internal_squad_uuid_set(
                            effective_payload.get("activeInternalSquads")
                        )
                        squad_match_cache_key = self._premium_squad_match_cache_key(
                            sub.panel_user_uuid,
                            desired_set,
                        )
                        if desired_set != full_set or not _external_matches(
                            effective_payload, full_panel_user
                        ):
                            panel_needs_update = True
                            panel_update_reasons.append("activeInternalSquads_mismatch")
                        else:
                            self._remember_premium_squad_match(squad_match_cache_key)
                            panel_needs_update = False
                            panel_squads_confirmed = True
                    elif not access_state_changed:
                        panel_needs_update = False
            else:
                panel_needs_update = True
                panel_update_reasons.append("activeInternalSquads_mismatch")
        if (
            not panel_needs_update
            and current_known
            and desired_set == current_set
            and panel_view != "list"
        ):
            self._remember_premium_squad_match(squad_match_cache_key)
        sub.premium_baseline_bytes = premium_baseline
        sub.premium_topup_balance_bytes = premium_topup_balance
        sub.premium_topup_used_bytes = premium_topup_used
        sub.premium_used_bytes = int(premium_used)
        sub.premium_is_limited = bool(should_limit)
        start_moved = same_period and previous_premium_period_start != premium_period_start
        if not (start_moved and only_reads(session)):
            # A start that has moved is stored together with the numbers of the people.
            sub.premium_period_start_at = premium_period_start
        if not premium_unlimited_override and not unmetered_premium_access and not quiet:
            await self._maybe_warn_premium_squad_limit(
                session,
                sub,
                tariff,
                premium_used,
                premium_limit,
                premium_period_start,
                next_reset_at=premium_next_reset_at,
                traffic_strategy=effective_strategy,
            )
        if not panel_needs_update:
            if panel_squads_confirmed:
                remember_subscription_tariff_managed_squads(sub, tariff)
            if not premium_unlimited_override and not unmetered_premium_access and not quiet:
                await self._maybe_send_premium_reset_notice(
                    session,
                    sub,
                    tariff,
                    used=int(premium_used),
                    limit=int(premium_limit),
                    period_start_at=premium_period_start,
                    previous_period_start=previous_premium_period_start,
                    traffic_strategy=effective_strategy,
                )
            # The panel already carries the desired squads, so a subscription that
            # still burns premium traffic here is holding live sessions.
            await self._sync_premium_connection_state(
                sub,
                should_limit=should_limit,
                newly_limited=access_state_changed and should_limit,
                node_uuids=node_uuids,
                start_date=start_date,
                end_date=end_date,
                panel_username=panel_username,
            )
            return

        log_premium_squad_panel_patch(
            sub=sub,
            panel_uuid=sub.panel_user_uuid,
            update_payload=effective_payload,
            current_panel_user=panel_user_for_report,
            reasons=panel_update_reasons or ["premium_squad_sync"],
            panel_view=panel_view_for_report,
        )
        mutation_plan = PremiumSquadMutationPlan(
            sub=sub,
            tariff=tariff,
            desired_squads=tuple(sorted(desired_set)),
            effective_payload=effective_payload,
            squad_match_cache_key=squad_match_cache_key,
            should_limit=should_limit,
            newly_limited=access_state_changed and should_limit,
            node_uuids=list(node_uuids),
            start_date=start_date,
            end_date=end_date,
            panel_username=panel_username,
            send_reset_notice=bool(
                not premium_unlimited_override and not unmetered_premium_access and not quiet
            ),
            premium_used=int(premium_used),
            premium_limit=int(premium_limit),
            premium_period_start=premium_period_start,
            previous_period_start=previous_premium_period_start,
            traffic_strategy=effective_strategy,
        )
        if _external_matches(
            effective_payload, panel_user_for_report
        ) and self._queue_premium_squad_mutation(mutation_plan):
            return
        updated_panel_user = await self.panel_service.update_user_details_on_panel(
            sub.panel_user_uuid,
            effective_payload,
            log_response=False,
        )
        if updated_panel_user and not updated_panel_user.get("error"):
            await self._complete_premium_squad_mutation(session, mutation_plan)

    async def _sync_tariff_squads_without_premium(
        self,
        session: AsyncSession,
        sub: Subscription,
        tariff: _PremiumTariff,
        *,
        panel_user_dict: dict[str, Any] | None,
        panel_view: str,
    ) -> None:
        managed_squads = self.subscription_service._panel_squads_for_tariff(
            tariff,
            include_premium=False,
        )
        override_detection_managed_squads = tariff_squad_override_detection_uuids(sub, tariff)
        await self.subscription_service.deactivate_panel_managed_internal_overrides(
            session,
            user_id=int(sub.user_id),
            panel_user_uuid=sub.panel_user_uuid,
            managed_internal_squads=override_detection_managed_squads,
        )
        effective_payload = {
            "uuid": sub.panel_user_uuid,
            **(
                await self.subscription_service.build_effective_panel_squad_fields(
                    session,
                    user_id=int(sub.user_id),
                    panel_user_uuid=sub.panel_user_uuid,
                    external_default_uuid=getattr(tariff, "external_squad_uuid", None),
                    previous_external_uuid=getattr(sub, "tariff_managed_external_uuid", None),
                    managed_internal_squads=managed_squads,
                    override_detection_managed_internal_squads=(override_detection_managed_squads),
                    panel_user_snapshot=panel_user_dict,
                    discover_panel_overrides=True,
                    fetch_panel_snapshot=False,
                    include_internal_squads=True,
                    source="tariff_squad_sync",
                    subscription=sub,
                    tariff=tariff if isinstance(tariff, Tariff) else None,
                    include_premium=False,
                )
            ),
        }
        desired_set = internal_squad_uuid_set(effective_payload.get("activeInternalSquads"))
        squad_match_cache_key = self._premium_squad_match_cache_key(
            sub.panel_user_uuid,
            desired_set,
        )
        current_known, current_set = panel_active_squad_uuid_set(panel_user_dict)
        panel_user_for_report = panel_user_dict
        panel_view_for_report = panel_view
        if (
            current_known
            and desired_set == current_set
            and _external_matches(effective_payload, panel_user_dict)
        ):
            self._remember_premium_squad_match(squad_match_cache_key)
            remember_subscription_tariff_managed_squads(sub, tariff)
            return
        if current_known and panel_view == "list":
            if _external_matches(
                effective_payload, panel_user_dict
            ) and self._premium_squad_match_cache_is_fresh(squad_match_cache_key):
                remember_subscription_tariff_managed_squads(sub, tariff)
                return
            full_panel_user = await self._get_full_panel_user_for_squad_confirmation(
                sub.panel_user_uuid
            )
            full_known, full_set = panel_active_squad_uuid_set(full_panel_user)
            if not full_known:
                return
            panel_user_for_report = full_panel_user
            panel_view_for_report = "full_fetch"
            effective_payload = {
                "uuid": sub.panel_user_uuid,
                **(
                    await self.subscription_service.build_effective_panel_squad_fields(
                        session,
                        user_id=int(sub.user_id),
                        panel_user_uuid=sub.panel_user_uuid,
                        external_default_uuid=getattr(tariff, "external_squad_uuid", None),
                        previous_external_uuid=getattr(sub, "tariff_managed_external_uuid", None),
                        managed_internal_squads=managed_squads,
                        override_detection_managed_internal_squads=(
                            override_detection_managed_squads
                        ),
                        panel_user_snapshot=full_panel_user,
                        discover_panel_overrides=True,
                        fetch_panel_snapshot=False,
                        include_internal_squads=True,
                        source="tariff_squad_sync",
                        subscription=sub,
                        tariff=tariff if isinstance(tariff, Tariff) else None,
                        include_premium=False,
                    )
                ),
            }
            desired_set = internal_squad_uuid_set(effective_payload.get("activeInternalSquads"))
            squad_match_cache_key = self._premium_squad_match_cache_key(
                sub.panel_user_uuid,
                desired_set,
            )
            if desired_set == full_set and _external_matches(effective_payload, full_panel_user):
                self._remember_premium_squad_match(squad_match_cache_key)
                remember_subscription_tariff_managed_squads(sub, tariff)
                return
        elif not current_known:
            return

        log_premium_squad_panel_patch(
            sub=sub,
            panel_uuid=sub.panel_user_uuid,
            update_payload=effective_payload,
            current_panel_user=panel_user_for_report,
            reasons=["activeInternalSquads_mismatch"],
            panel_view=panel_view_for_report,
            source="tariff_squad_sync",
        )
        mutation_plan = TariffSquadMutationPlan(
            sub=sub,
            tariff=tariff,
            desired_squads=tuple(sorted(desired_set)),
            effective_payload=effective_payload,
            squad_match_cache_key=squad_match_cache_key,
        )
        if _external_matches(
            effective_payload, panel_user_for_report
        ) and self._queue_premium_squad_mutation(mutation_plan):
            return
        updated_panel_user = await self.panel_service.update_user_details_on_panel(
            sub.panel_user_uuid,
            effective_payload,
            log_response=False,
        )
        if updated_panel_user and not updated_panel_user.get("error"):
            await self._complete_premium_squad_mutation(session, mutation_plan)

    async def _maybe_send_premium_reset_notice(
        self,
        session: AsyncSession,
        sub: Subscription,
        tariff: _PremiumTariff,
        *,
        used: int,
        limit: int,
        period_start_at: datetime,
        previous_period_start: datetime | None,
        traffic_strategy: str,
    ) -> None:
        if traffic_strategy == "NO_RESET":
            return
        if not self._traffic_notice_channels_available():
            return
        if not self._traffic_reset_notice_is_reassuring(used, limit):
            return

        expected_previous_period = previous_traffic_reset(
            period_start_at,
            traffic_strategy,
        )
        if expected_previous_period is None:
            return
        if not self._same_premium_period(
            previous_period_start,
            expected_previous_period,
            traffic_strategy=traffic_strategy,
        ):
            return
        was_warned_previous_period = await tariff_dal.has_warning_level_between(
            session,
            subscription_id=sub.subscription_id,
            period_start_at=expected_previous_period,
            min_level=PREMIUM_WARNING_LEVEL_OFFSET,
            max_level=PREMIUM_WARNING_DEPLETED_LEVEL,
        )
        if not was_warned_previous_period:
            return
        warned_current_period = await tariff_dal.has_warning_level_between(
            session,
            subscription_id=sub.subscription_id,
            period_start_at=period_start_at,
            min_level=PREMIUM_WARNING_LEVEL_OFFSET,
            max_level=PREMIUM_WARNING_DEPLETED_LEVEL,
        )
        if warned_current_period:
            return
        reset_notice = await tariff_dal.get_warning(
            session,
            subscription_id=sub.subscription_id,
            period_start_at=period_start_at,
            level=self.PREMIUM_RESET_NOTICE_LEVEL,
        )
        if reset_notice:
            return
        await tariff_dal.create_warning(
            session,
            subscription_id=sub.subscription_id,
            period_start_at=period_start_at,
            level=self.PREMIUM_RESET_NOTICE_LEVEL,
            traffic_limit_bytes=None,
        )

        user_lang = await self._user_lang(session, sub.user_id)
        _ = (
            (lambda k, **kw: self.i18n.gettext(user_lang, k, **kw))
            if self.i18n
            else (lambda k, **kw: k)
        )
        servers = await self._premium_servers_text(tariff, _)
        usage = self._usage_placeholders(used, limit)
        text = _(
            "traffic_reset_premium_notification",
            tariff_name=hd.quote(str(tariff.name(user_lang))),
            servers=servers,
            **usage,
        )
        warning_key = "traffic_reset_premium"
        audit_content = (
            f"kind=premium warning_key={warning_key} used_bytes={int(used)} "
            f"limit_bytes={int(limit)} period_start={period_start_at.isoformat()}"
        )
        await self._send_traffic_reset_notice(
            session,
            sub=sub,
            subject_key="email_traffic_reset_premium_subject",
            message_text=text,
            kind="premium",
            warning_key=warning_key,
            audit_content=audit_content,
        )

    async def _premium_servers_text(self, tariff: _PremiumTariff, translate: Any) -> str:
        access = await self.subscription_service.premium_access_for_tariff(tariff)
        labels = access.get("node_labels") or access.get("squad_labels") or []
        if not labels:
            return translate("traffic_warning_premium_generic_servers")
        visible = [hd.quote(str(x)) for x in labels[:8]]
        servers = "\n".join(f"• {label}" for label in visible)
        if len(labels) > len(visible):
            more = len(labels) - len(visible)
            servers += "\n" + translate("traffic_warning_premium_servers_more", count=more)
        return servers

    async def _sync_confirmed_premium_user(
        self,
        session: AsyncSession,
        sub: Subscription,
        tariff: Any,
        now: datetime,
        full_panel_user: dict[str, Any] | None,
    ) -> None:
        if (
            not full_panel_user
            or not usable_fast_squads(full_panel_user, sub.panel_user_uuid)
            or "externalSquadUuid" not in full_panel_user
        ):
            return
        # A point read can have a different reset anchor, username or manual squads.
        # Run the ordinary path exactly once, with no fast snapshot flag.
        await self._sync_premium_squad_limit(
            session,
            sub,
            tariff,
            now,
            panel_username=full_panel_user.get("username"),
            panel_user_dict=full_panel_user,
            panel_view="full_fetch",
        )

    async def _get_full_panel_user_for_squad_confirmation(
        self,
        panel_user_uuid: str,
        *,
        fresh: bool = False,
    ) -> dict[str, Any] | None:
        try:
            if fresh:
                return await self.panel_service.get_user_by_uuid(
                    panel_user_uuid, log_response=False, use_cache=False
                )
            panel_user = await self.panel_service.get_user_by_uuid(
                panel_user_uuid,
                log_response=False,
            )
            return panel_user if isinstance(panel_user, dict) else None
        except Exception:
            logger.exception(
                "TariffTrafficWorker: failed to confirm panel squads for user %s",
                panel_user_uuid,
            )
            return None

    def _same_premium_period(
        self,
        value: datetime | None,
        premium_period_start: datetime,
        *,
        traffic_strategy: str | None = None,
    ) -> bool:
        if value is None:
            return False
        try:
            return traffic_period_starts_match(
                value,
                premium_period_start,
                traffic_strategy or self._period_tariff_traffic_strategy(),
            )
        except Exception:
            return False

    async def _repair_premium_topup_balance_from_ledger(
        self,
        session: AsyncSession,
        sub: Subscription,
        premium_period_start: datetime,
        premium_topup_balance: int,
        premium_topup_used: int,
    ) -> int:
        ledger_total = await self._premium_topup_ledger_total(
            session,
            int(getattr(sub, "subscription_id", 0) or 0),
            premium_period_start,
        )
        if ledger_total is None:
            return premium_topup_balance

        tracked_total = max(0, int(premium_topup_balance or 0)) + max(
            0,
            int(premium_topup_used or 0),
        )
        if ledger_total <= tracked_total:
            return premium_topup_balance

        repaired_bytes = ledger_total - tracked_total
        logger.warning(
            "Premium top-up balance repaired from ledger for user %s subscription %s: "
            "tracked=%s ledger=%s repaired=%s",
            getattr(sub, "user_id", None),
            getattr(sub, "subscription_id", None),
            tracked_total,
            ledger_total,
            repaired_bytes,
        )
        return premium_topup_balance + repaired_bytes

    async def _premium_topup_ledger_total(
        self,
        session: AsyncSession,
        subscription_id: int,
        premium_period_start: datetime,
    ) -> int | None:
        if not subscription_id or not isinstance(session, AsyncSession):
            return None
        try:
            total = await tariff_dal.sum_traffic_topups(
                session,
                subscription_id=subscription_id,
                kinds=["premium_topup", "admin_premium_topup", "promo_premium_topup"],
                created_at_gte=premium_period_start,
            )
            return int(total) if total is not None else None
        except Exception:
            logger.exception(
                "TariffTrafficWorker: failed to read premium top-up ledger for subscription %s",
                subscription_id,
            )
            return None

    @staticmethod
    def _premium_squad_match_cache_key(
        panel_user_uuid: str,
        desired_set: set[str],
    ) -> tuple[str, tuple[str, ...]]:
        return str(panel_user_uuid), tuple(sorted(desired_set))

    def _premium_squad_match_cache_is_fresh(self, cache_key: tuple[str, tuple[str, ...]]) -> bool:
        cached_at = self._premium_squad_match_cache.get(cache_key)
        if not cached_at:
            return False
        return (
            time.monotonic() - float(cached_at) < TARIFF_WORKER_SQUAD_CONFIRMATION_CACHE_TTL_SECONDS
        )

    def _remember_premium_squad_match(self, cache_key: tuple[str, tuple[str, ...]]) -> None:
        self._premium_squad_match_cache[cache_key] = time.monotonic()

    @staticmethod
    def _premium_next_period_available_bytes(sub: Subscription, tariff: _PremiumTariff) -> int:
        baseline = int(
            getattr(sub, "premium_baseline_bytes", 0)
            or getattr(tariff, "premium_monthly_bytes", 0)
            or 0
        )
        topup_balance = int(getattr(sub, "premium_topup_balance_bytes", 0) or 0)
        bonus = int(getattr(sub, "premium_bonus_bytes", 0) or 0)
        return max(0, baseline) + max(0, topup_balance) + max(0, bonus)

    _fmt_bytes = staticmethod(fmt_bytes)
