"""Give and end access that one customer shares with another."""

from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta

from sqlalchemy.ext.asyncio import AsyncSession

from bot.services.family_traffic_pool import TrafficPool, count_person, traffic_pool
from bot.services.subscription_order_terms import family_terms_snapshot, gift_tariff
from config.tariffs_config import Tariff
from db.dal import subscription_dal, user_dal
from db.models import Subscription
from db.tariff_squad_sync import (
    remember_subscription_tariff_managed_squad_uuids,
    subscription_tariff_managed_squad_uuids,
)

from . import entitlement_helpers
from ._typing import SubscriptionServiceMixinContract

logger = logging.getLogger(__name__)

# The panel refuses an expiry in the past and ends the access itself a moment later.
_PANEL_END_DELAY = timedelta(seconds=60)


class SubscriptionLifecycleFamilyMixin(SubscriptionServiceMixinContract):
    async def apply_family_access(
        self,
        session: AsyncSession,
        user_id: int,
        *,
        tariff: Tariff,
        end_at: datetime,
        pool: TrafficPool | None = None,
    ) -> Subscription | None:
        """Create the shared access or bring it to the owner's current terms.

        Regular traffic comes out of ``pool``; without one an earlier limit stays.

        Returns ``None`` without a confirmed panel update; the caller rolls back and the
        worker repeats the same absolute terms. The caller already locked the customer
        and checked that only a trial or earlier shared access is active.
        """
        user = await user_dal.get_user_by_id(session, user_id, with_suspension=True)
        if user is None or user.is_banned or getattr(user, "suspended_subscription_id", None):
            return None
        active = await subscription_dal.get_active_subscription_by_user_id_for_update(
            session, user_id
        )
        was_trial = entitlement_helpers.subscription_is_trial(active)
        # What the shop itself gave before, premium servers included: left in the panel after
        # the terms change, it would be taken for servers added by hand and kept for good.
        previous = active or await subscription_dal.get_latest_subscription_by_user_id(
            session, user_id
        )
        managed_before, _ = self._managed_panel_squad_uuids_for_subscription(previous)
        if frozen := gift_tariff(previous):
            managed_before = [*managed_before, *frozen.premium_squad_uuids]
        # The restricted servers of an own plan that ended are the shop's as well.
        grace_external = getattr(previous, "grace_external_squad_uuid", None)
        if grace_internal := getattr(previous, "grace_internal_squad_uuid", None):
            managed_before = [*managed_before, grace_internal]
        previous_tariff_key = active.tariff_key if active else None
        include_premium = not bool(
            active is not None and not was_trial and active.premium_is_limited
        )
        squads = self._panel_squads_for_tariff(tariff, include_premium=include_premium)
        strategy = self._period_tariff_traffic_strategy(tariff)
        previous_panel_user_uuid = user.panel_user_uuid
        create_options = entitlement_helpers.panel_user_create_options(
            end_at,
            pool.limit_for(0) if pool is not None else tariff.monthly_bytes,
            strategy,
            tariff.hwid_device_limit,
            squads,
            self.settings.parsed_user_external_squad_uuid,
            tariff.key,
            tariff=tariff,
            previous_subscription=active,
            include_premium=include_premium,
        )
        panel_uuid, panel_sub_uuid, _, _ = await self._get_or_create_panel_user_link_details(
            session, user_id, user, create_options=create_options
        )
        if not panel_uuid or not panel_sub_uuid:
            logger.error("Shared access has no panel profile for user %s", user_id)
            return None
        traffic_limit = self._shared_traffic_limit(pool, panel_uuid, active, tariff)
        now = datetime.now(UTC)
        if previous is not None:
            await self.deactivate_panel_managed_internal_overrides(
                session,
                user_id=user_id,
                panel_user_uuid=panel_uuid,
                managed_internal_squads=managed_before,
            )
        await entitlement_helpers.deactivate_replaced_panel_subscriptions(
            session, user_id, previous_panel_user_uuid, panel_uuid
        )
        await subscription_dal.deactivate_other_active_subscriptions(
            session, panel_uuid, panel_sub_uuid
        )
        continues = active is not None and not was_trial
        sub = await subscription_dal.upsert_subscription(
            session,
            {
                "user_id": user_id,
                "panel_user_uuid": panel_uuid,
                "panel_subscription_uuid": panel_sub_uuid,
                "end_date": end_at,
                "duration_months": 0,
                "duration_days": None,
                "period_semantics": None,
                "is_active": True,
                "status_from_panel": "ACTIVE_BONUS",
                "provider": "family",
                "promo_code_id": None,
                "auto_renew_enabled": False,
                "grace_until": None,
                "grace_applied_at": None,
                "grace_finished_at": None,
                "grace_internal_squad_uuid": None,
                "grace_external_squad_uuid": None,
                "skip_notifications": True,
                "suppress_early_expiry_notifications": True,
                "tariff_key": tariff.key,
                "gift_terms_snapshot": family_terms_snapshot(tariff),
                "traffic_limit_bytes": traffic_limit,
                "tier_baseline_bytes": tariff.monthly_bytes,
                "effective_monthly_price_rub": None,
                "hwid_device_limit": tariff.hwid_device_limit,
                "hwid_device_limit_is_override": False,
                "premium_baseline_bytes": tariff.premium_monthly_bytes,
                **(
                    {}
                    if continues
                    else {
                        "start_date": now,
                        "topup_balance_bytes": 0,
                        "regular_bonus_bytes": 0,
                        "regular_unlimited_override": False,
                        "premium_bonus_bytes": 0,
                        "premium_unlimited_override": False,
                        "premium_topup_balance_bytes": 0,
                        "premium_topup_used_bytes": 0,
                        "premium_used_bytes": 0,
                        "premium_is_limited": False,
                        "premium_period_start_at": None,
                        "period_start_at": None,
                        "is_throttled": False,
                        "extra_hwid_devices": 0,
                        "family_devices": 0,
                    }
                ),
            },
        )
        # A pass of the worker may hold a profile read before this change: these servers must
        # not look to it as added by hand. The pass itself forgets them, a second change does not.
        remember_subscription_tariff_managed_squad_uuids(
            sub,
            [*subscription_tariff_managed_squad_uuids(sub), *managed_before, *(squads or [])],
        )
        payload = self._build_panel_update_payload(
            panel_user_uuid=panel_uuid,
            expire_at=end_at,
            status="ACTIVE",
            traffic_limit_bytes=traffic_limit,
            traffic_limit_strategy=strategy,
            hwid_device_limit=tariff.hwid_device_limit,
            include_default_squads=False,
        )
        payload.update(
            await self.build_effective_panel_squad_fields(
                session,
                user_id=user_id,
                panel_user_uuid=panel_uuid,
                external_default_uuid=tariff.external_squad_uuid,
                previous_external_uuid=grace_external or sub.tariff_managed_external_uuid,
                managed_internal_squads=squads,
                subscription=sub,
                tariff=tariff,
                previous_tariff_key=previous_tariff_key,
                trigger="extension",
                include_premium=include_premium,
                created_squads=create_options.squad_resolution,
                override_detection_managed_internal_squads=(
                    list(dict.fromkeys([*managed_before, *(squads or [])]))
                    if previous is not None
                    else None
                ),
                include_internal_squads=True,
                source="family_access",
            )
        )
        self._take_panel_user_link_snapshot(panel_uuid)
        updated = await self.panel_service.update_user_details_on_panel(panel_uuid, payload)
        confirmed = await self._confirmed_panel_entitlement(
            panel_uuid, updated, payload, source="family_access"
        )
        if confirmed is None:
            return None
        if pool is not None:
            await count_person(session, sub, self._extract_lifetime_used_traffic(confirmed), pool)
        return sub

    def _shared_traffic_limit(
        self,
        pool: TrafficPool | None,
        panel_uuid: str,
        active: Subscription | None,
        tariff: Tariff,
    ) -> int:
        """Limit of the person's own profile, whose counter may not start from zero."""
        shared = entitlement_helpers.subscription_is_shared(active)
        if pool is None:
            kept = active.traffic_limit_bytes if active is not None and shared else None
            return tariff.monthly_bytes if kept is None else int(kept)
        profile = self._panel_user_link_snapshots.get(panel_uuid) or {}
        used, _, _ = self._extract_panel_traffic_details(profile)
        if used is None and active is not None and active.panel_user_uuid == panel_uuid:
            used = active.traffic_used_bytes
        return pool.limit_for(int(used or 0))

    async def end_family_access(self, session: AsyncSession, user_id: int) -> bool:
        """Stop shared access now. Any other subscription of the customer is left alone."""
        active = await subscription_dal.get_active_subscription_by_user_id_for_update(
            session, user_id
        )
        if active is None or active.provider != "family":
            return True
        end_at = datetime.now(UTC) + _PANEL_END_DELAY
        payload = self._build_panel_update_payload(
            panel_user_uuid=active.panel_user_uuid,
            expire_at=end_at,
            include_default_squads=False,
        )
        updated = await self.panel_service.update_user_details_on_panel(
            active.panel_user_uuid, payload
        )
        confirmed = await self._confirmed_panel_entitlement(
            active.panel_user_uuid, updated, payload, source="family_access_end"
        )
        if confirmed is None:
            return False
        if (pool := await traffic_pool(session, self, active)) is not None:
            lifetime = self._extract_lifetime_used_traffic(confirmed)
            await count_person(session, active, lifetime, pool)
        active.end_date = end_at
        active.is_active = False
        active.status_from_panel = "EXPIRED"
        await session.flush()
        return True
