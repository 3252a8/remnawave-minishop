from __future__ import annotations

import logging
import math
from datetime import UTC, datetime
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from bot.services.balance_recurring import active_balance_recurrence
from bot.services.subscription_order_terms import gift_tariff
from bot.utils.date_utils import add_months
from config.subscription_periods import (
    add_period_days,
    days_to_legacy_months,
    legacy_months_to_days,
)
from config.tariffs_config import Tariff
from db.dal import payment_dal, subscription_dal, tariff_dal, user_dal
from db.models import Subscription

from ._typing import SubscriptionServiceMixinContract
from .hwid_limits import family_devices_of, resolve_hwid_base_limit
from .profile import ProfileSubscription

logger = logging.getLogger(__name__)


class HwidDeviceMixin(SubscriptionServiceMixinContract):
    @staticmethod
    def _as_aware_utc(value: datetime | None) -> datetime | None:
        if value is None:
            return None
        if value.tzinfo is None:
            return value.replace(tzinfo=UTC)
        return value

    async def _active_hwid_extra_devices_for_sub(
        self,
        session: AsyncSession,
        sub: Subscription,
        *,
        at: datetime | None = None,
    ) -> int:
        try:
            active_devices = await tariff_dal.sum_active_hwid_devices(
                session,
                subscription_id=sub.subscription_id,
                at=at or datetime.now(UTC),
            )
            return int(active_devices)
        except Exception:
            logger.exception(
                "Failed to recalculate active HWID devices for subscription %s",
                getattr(sub, "subscription_id", None),
            )
            return int(getattr(sub, "extra_hwid_devices", 0) or 0)

    async def sync_hwid_device_limit_to_panel(
        self,
        session: AsyncSession,
        user_id: int,
    ) -> int | None:
        """Push the current local HWID device limit override to the panel."""
        db_user = await user_dal.get_user_by_id(session, user_id)
        if not db_user or not db_user.panel_user_uuid:
            return None
        sub = await subscription_dal.get_active_subscription_by_user_id(
            session, user_id, db_user.panel_user_uuid
        )
        if not sub:
            return None

        tariff = (
            (gift_tariff(sub) or self._resolve_tariff(sub.tariff_key)) if sub.tariff_key else None
        )
        base_hwid_limit = resolve_hwid_base_limit(
            sub.hwid_device_limit,
            self._base_hwid_limit_for_subscription(sub, tariff),
            is_override=bool(getattr(sub, "hwid_device_limit_is_override", False)),
        )
        if sub.hwid_device_limit != base_hwid_limit:
            sub.hwid_device_limit = base_hwid_limit
        extra_hwid_devices = await self._active_hwid_extra_devices_for_sub(session, sub)
        sub.extra_hwid_devices = extra_hwid_devices
        effective_hwid_limit = self._effective_hwid_limit(
            base_hwid_limit, extra_hwid_devices, family_devices_of(sub)
        )
        if effective_hwid_limit is None:
            return None

        panel_payload = self._build_panel_update_payload(
            panel_user_uuid=db_user.panel_user_uuid,
            expire_at=sub.end_date,
            status="ACTIVE",
            hwid_device_limit=effective_hwid_limit,
            include_default_squads=False,
        )
        panel_payload.update(self._panel_identity_payload_for_user(db_user))
        try:
            updated_panel = await self.panel_service.update_user_details_on_panel(
                db_user.panel_user_uuid, panel_payload
            )
        except Exception:
            logger.exception("sync_hwid_device_limit_to_panel failed for user %s", user_id)
            return None
        confirmed_panel_user = await self._confirmed_panel_entitlement(
            db_user.panel_user_uuid,
            updated_panel,
            panel_payload,
            source="sync_hwid_device_limit",
        )
        if confirmed_panel_user is None:
            logger.warning(
                "sync_hwid_device_limit_to_panel verification failed for user %s. Response: %s",
                user_id,
                updated_panel,
            )
            return None
        return int(effective_hwid_limit)

    def _hwid_device_traffic_bonus_gb_setting(self) -> float:
        """Return the deprecated per-device bonus used only for legacy purchases."""
        try:
            value = float(getattr(self.settings, "HWID_DEVICE_TRAFFIC_BONUS_GB", 0) or 0)
        except (TypeError, ValueError):
            return 0.0
        return value if value > 0 else 0.0

    def _hwid_device_traffic_bonus_bytes(self, active_devices: int) -> int:
        """Compute the deprecated fallback for purchases created before bonus snapshots."""
        per_device_gb = self._hwid_device_traffic_bonus_gb_setting()
        if per_device_gb <= 0 or active_devices <= 0:
            return 0
        return self.gb_to_bytes(per_device_gb * active_devices)

    def _hwid_traffic_bonus_bytes_from_summary(self, summary: dict[str, Any]) -> int:
        snapshotted = max(0, int(summary.get("traffic_bonus_bytes") or 0))
        legacy_devices = max(0, int(summary.get("legacy_active_devices") or 0))
        return snapshotted + self._hwid_device_traffic_bonus_bytes(legacy_devices)

    async def _hwid_device_traffic_bonus_bytes_for_sub(
        self,
        session: AsyncSession,
        sub: Subscription,
        *,
        active_devices: int | None = None,
    ) -> int:
        if sub is None:
            return 0
        try:
            summary = await tariff_dal.get_hwid_device_entitlement_summary(
                session,
                subscription_id=sub.subscription_id,
                at=datetime.now(UTC),
            )
        except (TypeError, ValueError):
            logger.warning(
                "Malformed HWID entitlement summary for subscription %s; "
                "using the legacy device-count fallback",
                sub.subscription_id,
                exc_info=True,
            )
            return self._hwid_device_traffic_bonus_bytes(int(active_devices or 0))
        return self._hwid_traffic_bonus_bytes_from_summary(summary)

    def _hwid_package_traffic_bonus_bytes(self, package: Any | None) -> int:
        if package is None:
            return 0
        try:
            bonus_gb = float(getattr(package, "traffic_bonus_gb", 0) or 0)
        except (TypeError, ValueError):
            return 0
        if not math.isfinite(bonus_gb) or bonus_gb <= 0:
            return 0
        return self.gb_to_bytes(bonus_gb)

    async def _hwid_topup_validity_window(
        self,
        session: AsyncSession,
        sub: Subscription,
        *,
        renewal: bool,
        now: datetime,
        ends_by: datetime | None = None,
    ) -> tuple[datetime, datetime, dict[str, Any]] | None:
        valid_until = self._as_aware_utc(getattr(sub, "end_date", None))
        if valid_until and ends_by is not None:
            valid_until = min(valid_until, ends_by)
        if not valid_until or valid_until <= now:
            return None

        summary = await tariff_dal.get_hwid_device_entitlement_summary(
            session,
            subscription_id=sub.subscription_id,
            at=now,
        )
        valid_from = now
        if renewal:
            active_until = self._as_aware_utc(summary.get("active_until"))
            if active_until and now < active_until < valid_until:
                valid_from = active_until
            elif active_until and active_until >= valid_until:
                return None
        return valid_from, valid_until, summary

    @staticmethod
    def _round_hwid_price(value: float, *, currency: str) -> float:
        if value <= 0:
            return 0.0
        if currency == "stars":
            return float(math.ceil(value))
        return math.ceil(float(value) * 100) / 100

    @staticmethod
    def _find_hwid_package(tariff: Tariff, device_count: int, currency: str) -> Any | None:
        package_set = tariff.hwid_device_packages
        if not package_set:
            return None
        packages = package_set.for_currency(currency)
        return next((pkg for pkg in packages if int(pkg.count) == int(device_count)), None)

    @staticmethod
    def _quote_hwid_full_period_package_price(
        tariff: Tariff,
        *,
        device_count: int,
        period_months: int,
        currency: str,
    ) -> dict[str, Any] | None:
        package_set = tariff.hwid_device_packages
        if not package_set:
            return None
        try:
            target_count = int(device_count)
            months = max(1, int(period_months))
        except (TypeError, ValueError):
            return None
        if target_count <= 0:
            return None

        packages = [
            package
            for package in package_set.for_currency(currency)
            if int(getattr(package, "count", 0) or 0) > 0
        ]
        if not packages:
            return None

        best: dict[int, tuple[float, list[Any]]] = {0: (0.0, [])}
        for count in range(1, target_count + 1):
            best_for_count: tuple[float, list[Any]] | None = None
            for package in packages:
                package_count = int(package.count)
                previous = best.get(count - package_count)
                if previous is None:
                    continue
                price = previous[0] + float(package.price_for_period(months))
                selected = [*previous[1], package]
                selected_bonus = sum(
                    float(getattr(item, "traffic_bonus_gb", 0) or 0) for item in selected
                )
                current_bonus = (
                    sum(
                        float(getattr(item, "traffic_bonus_gb", 0) or 0)
                        for item in best_for_count[1]
                    )
                    if best_for_count is not None
                    else 0.0
                )
                if (
                    best_for_count is None
                    or price < best_for_count[0]
                    or (
                        math.isclose(price, best_for_count[0])
                        and (len(selected), -selected_bonus)
                        < (len(best_for_count[1]), -current_bonus)
                    )
                ):
                    best_for_count = (price, selected)
            if best_for_count is not None:
                best[count] = best_for_count

        resolved = best.get(target_count)
        if resolved is None:
            return None
        full_price, selected_packages = resolved
        rounded_price = HwidDeviceMixin._round_hwid_price(full_price, currency=currency)
        if currency == "stars":
            rounded_price = float(math.ceil(rounded_price))
        traffic_bonus_gb = sum(
            float(getattr(package, "traffic_bonus_gb", 0) or 0) for package in selected_packages
        )
        return {
            "price": rounded_price,
            "full_price": float(full_price),
            "pricing_period_months": days_to_legacy_months(tariff.period_duration_days(months)),
            "pricing_period_days": tariff.period_duration_days(months),
            "proration_ratio": 1.0,
            "currency": currency,
            "package_counts": [int(package.count) for package in selected_packages],
            "traffic_bonus_gb": traffic_bonus_gb,
            "traffic_bonus_bytes": int(traffic_bonus_gb * (1024**3)),
        }

    def _quote_hwid_package_price(
        self,
        *,
        sub: Subscription,
        package: Any,
        valid_from: datetime,
        valid_until: datetime,
        now: datetime,
        currency: str,
    ) -> dict[str, Any]:
        period_months = max(1, int(getattr(sub, "duration_months", None) or 1))
        period_days = int(
            getattr(sub, "duration_days", None) or legacy_months_to_days(period_months)
        )
        price_key = (
            period_days if getattr(package, "period_unit", "month") == "day" else period_months
        )
        full_price = float(package.price_for_period(price_key))
        fixed = getattr(sub, "period_semantics", None) == "fixed_days"
        basis_seconds = float((period_days if fixed else period_months * 30) * 86400)
        billable_start = max(now, valid_from)
        billable_seconds = max(0.0, (valid_until - billable_start).total_seconds())
        ratio = self._hwid_proration_ratio(
            billable_start=billable_start,
            valid_until=valid_until,
            period_months=period_months,
            basis_seconds=basis_seconds,
        )
        if fixed:
            ratio = billable_seconds / basis_seconds
        raw_price = full_price * ratio
        price = self._round_hwid_price(raw_price, currency=currency)
        min_price = getattr(package, "min_price", None)
        if raw_price > 0 and min_price is not None:
            price = max(price, self._round_hwid_price(float(min_price), currency=currency))
        if currency == "stars":
            price = float(math.ceil(price))

        traffic_bonus_bytes = self._hwid_package_traffic_bonus_bytes(package)
        return {
            "price": price,
            "full_price": full_price,
            "pricing_period_months": days_to_legacy_months(period_days),
            "pricing_period_days": period_days,
            "proration_ratio": ratio,
            "valid_from": valid_from,
            "valid_until": valid_until,
            "billable_seconds": billable_seconds,
            "period_seconds": basis_seconds,
            "currency": currency,
            "traffic_bonus_gb": round(traffic_bonus_bytes / float(1024**3), 9),
            "traffic_bonus_bytes": traffic_bonus_bytes,
        }

    @staticmethod
    def _hwid_proration_ratio(
        *,
        billable_start: datetime,
        valid_until: datetime,
        period_months: int,
        basis_seconds: float,
    ) -> float:
        if valid_until <= billable_start:
            return 0.0

        month_span = max(
            0,
            (valid_until.year - billable_start.year) * 12
            + valid_until.month
            - billable_start.month,
        )
        completed_periods = month_span // period_months
        completed_until = billable_start
        while completed_periods > 0:
            try:
                completed_until = add_months(
                    billable_start,
                    completed_periods * period_months,
                )
            except (OverflowError, ValueError):
                completed_periods -= 1
                continue
            if completed_until <= valid_until:
                break
            completed_periods -= 1
        if completed_periods == 0:
            completed_until = billable_start

        remainder_seconds = max(0.0, (valid_until - completed_until).total_seconds())
        remainder_ratio = min(1.0, remainder_seconds / basis_seconds)
        return float(completed_periods) + remainder_ratio

    async def quote_hwid_device_topup(
        self,
        session: AsyncSession,
        *,
        user_id: int,
        device_count: int,
        tariff_key: str | None = None,
        renewal: bool = False,
        currency: str = "rub",
        now: datetime | None = None,
        ends_by: datetime | None = None,
    ) -> dict[str, Any] | None:
        """Price devices until the subscription end, or until ``ends_by`` if earlier."""
        if not self.settings.MY_DEVICES_SECTION_ENABLED:
            logger.info(
                "Skipping HWID top-up quote for user %s because the devices section is disabled",
                user_id,
            )
            return None
        try:
            purchased_devices = int(device_count)
        except (TypeError, ValueError):
            return None
        if purchased_devices <= 0:
            return None

        db_user = await user_dal.get_user_by_id(session, user_id)
        if not db_user or not db_user.panel_user_uuid:
            return None
        sub = await subscription_dal.get_active_subscription_by_user_id(
            session, user_id, db_user.panel_user_uuid
        )
        if not sub or active_balance_recurrence(sub):
            return None

        if not sub.tariff_key:
            return None
        try:
            active_tariff = gift_tariff(sub) or self._resolve_tariff(sub.tariff_key)
            requested_tariff = self._resolve_tariff(tariff_key) if tariff_key else active_tariff
        except (KeyError, ValueError):
            return None
        if active_tariff.key != requested_tariff.key:
            logger.warning(
                "Skipping stale HWID top-up quote for user %s: active tariff=%s, requested=%s",
                user_id,
                active_tariff.key,
                requested_tariff.key,
            )
            return None
        tariff = active_tariff
        if not tariff or tariff.billing_model != "period":
            return None
        base_hwid_limit = resolve_hwid_base_limit(
            sub.hwid_device_limit,
            self._base_hwid_limit_for_subscription(sub, tariff),
            is_override=bool(getattr(sub, "hwid_device_limit_is_override", False)),
        )
        if base_hwid_limit in (None, 0):
            return None

        package = self._find_hwid_package(tariff, purchased_devices, currency)
        if not package:
            return None

        now = now or datetime.now(UTC)
        window = await self._hwid_topup_validity_window(
            session,
            sub,
            renewal=renewal,
            now=now,
            ends_by=ends_by,
        )
        if not window:
            return None
        valid_from, valid_until, entitlement_summary = window
        quote = self._quote_hwid_package_price(
            sub=sub,
            package=package,
            valid_from=valid_from,
            valid_until=valid_until,
            now=now,
            currency=currency,
        )
        quote.update(
            {
                "subscription_id": sub.subscription_id,
                "tariff_key": tariff.key,
                "device_count": purchased_devices,
                "renewal": renewal,
                "active_extra_devices": int(entitlement_summary.get("active_devices") or 0),
                "active_until": entitlement_summary.get("active_until"),
            }
        )
        return quote

    async def quote_hwid_device_renewal_for_subscription(
        self,
        session: AsyncSession,
        *,
        user_id: int,
        target_tariff_key: str,
        months: int,
        currency: str = "rub",
        now: datetime | None = None,
        profile: ProfileSubscription | None = None,
    ) -> dict[str, Any] | None:
        if not self.settings.MY_DEVICES_SECTION_ENABLED:
            logger.info(
                "Skipping HWID renewal quote for user %s because the devices section is disabled",
                user_id,
            )
            return None
        try:
            period_months = int(months)
        except (TypeError, ValueError):
            return None
        if period_months <= 0:
            return None

        from db.dal.tariff_read_batch import current_tariff_read_batch

        batch = current_tariff_read_batch(session)
        if profile is not None:
            if profile.user.user_id != user_id:
                raise ValueError("A renewal preview must belong to the requested account")
            sub = profile.active
            now = profile.at
        elif batch and batch.renewal_subscriptions is not None:
            sub = batch.renewal_subscriptions.get(user_id)
        else:
            db_user = await user_dal.get_user_by_id(session, user_id)
            if not db_user or not db_user.panel_user_uuid:
                return None
            sub = await subscription_dal.get_active_subscription_by_user_id(
                session, user_id, db_user.panel_user_uuid
            )
        if not sub or not sub.end_date:
            return None

        now = now or datetime.now(UTC)
        subscription_end = self._as_aware_utc(sub.end_date)
        if not subscription_end or subscription_end <= now:
            return None

        try:
            tariff = self._resolve_tariff(target_tariff_key)
        except Exception:
            return None
        if not tariff or tariff.billing_model != "period":
            return None
        if period_months not in tariff.enabled_periods:
            try:
                period_months = (
                    legacy_months_to_days(period_months)
                    if tariff.period_unit == "day"
                    else period_months
                )
            except ValueError:
                return None
        base_hwid_limit = self._base_hwid_limit_for_tariff(tariff)
        if base_hwid_limit in (None, 0):
            return None

        entitlement_summary = (
            await profile.hwid_summary(session)
            if profile is not None
            else await tariff_dal.get_hwid_device_entitlement_summary(
                session, subscription_id=sub.subscription_id, at=now
            )
        )
        active_devices = int(entitlement_summary.get("active_devices") or 0)
        if active_devices <= 0:
            return None

        price_quote = self._quote_hwid_full_period_package_price(
            tariff,
            device_count=active_devices,
            period_months=period_months,
            currency=currency,
        )
        if not price_quote:
            return None

        valid_from = subscription_end
        valid_until = add_period_days(valid_from, tariff.period_duration_days(period_months))
        price_quote.update(
            {
                "subscription_id": sub.subscription_id,
                "tariff_key": tariff.key,
                "device_count": active_devices,
                "renewal": True,
                "valid_from": valid_from,
                "valid_until": valid_until,
                "active_until": entitlement_summary.get("active_until"),
            }
        )
        return price_quote

    async def activate_hwid_device_topup(
        self,
        session: AsyncSession,
        user_id: int,
        device_count: int,
        payment_amount: float,
        payment_db_id: int,
        provider: str = "yookassa",
        tariff_key: str | None = None,
        renewal: bool = False,
        *,
        notify: bool = True,
    ) -> dict[str, Any] | None:
        try:
            purchased_devices = int(device_count)
        except (TypeError, ValueError):
            purchased_devices = 0
        if purchased_devices <= 0:
            logger.error("HWID device top-up requires positive device count for user %s", user_id)
            return None

        db_user = await user_dal.get_user_by_id(session, user_id)
        if not db_user or not db_user.panel_user_uuid:
            return None
        sub = await subscription_dal.get_active_subscription_by_user_id(
            session, user_id, db_user.panel_user_uuid
        )
        if not sub:
            return None

        tariff = None
        if self._tariffs_config():
            tariff = self._resolve_tariff(tariff_key or sub.tariff_key)
            if tariff.billing_model != "period":
                logger.info(
                    "Skipping HWID top-up for user %s because tariff %s is %s",
                    user_id,
                    tariff.key,
                    tariff.billing_model,
                )
                return None
            packages = (
                [
                    package
                    for currency_packages in tariff.hwid_device_packages.root.values()
                    for package in currency_packages
                ]
                if tariff.hwid_device_packages
                else []
            )
            if packages and not any(pkg.count == purchased_devices for pkg in packages):
                logger.error(
                    "HWID device package %s is not available for tariff %s",
                    purchased_devices,
                    tariff.key,
                )
                return None

        base_hwid_limit = resolve_hwid_base_limit(
            sub.hwid_device_limit,
            self._base_hwid_limit_for_subscription(sub, tariff),
            is_override=bool(getattr(sub, "hwid_device_limit_is_override", False)),
        )
        if base_hwid_limit in (None, 0):
            logger.info(
                "Skipping HWID top-up for user %s because current limit is unlimited", user_id
            )
            return {
                "subscription_id": sub.subscription_id,
                "end_date": sub.end_date,
                "is_active": True,
                "panel_user_uuid": db_user.panel_user_uuid,
                "panel_short_uuid": getattr(sub, "panel_subscription_uuid", None),
                "hwid_device_limit": 0,
                "extra_hwid_devices": int(sub.extra_hwid_devices or 0),
                "purchased_hwid_devices": 0,
            }

        now = datetime.now(UTC)
        payment = await payment_dal.get_payment_by_db_id(session, payment_db_id)
        entitlement_summary = await tariff_dal.get_hwid_device_entitlement_summary(
            session,
            subscription_id=sub.subscription_id,
            at=now,
        )
        valid_from = self._as_aware_utc(getattr(payment, "hwid_valid_from", None))
        valid_until = self._as_aware_utc(getattr(payment, "hwid_valid_until", None))
        if valid_from and valid_until:
            if valid_until <= now or valid_from >= valid_until:
                logger.error(
                    "Frozen HWID quote is no longer valid for user %s "
                    "(payment_id=%s, valid_from=%s, valid_until=%s)",
                    user_id,
                    payment_db_id,
                    valid_from,
                    valid_until,
                )
                return None
        else:
            window = await self._hwid_topup_validity_window(
                session,
                sub,
                renewal=renewal,
                now=now,
            )
            if window:
                valid_from, valid_until, entitlement_summary = window
        if not valid_from or not valid_until:
            logger.error(
                "HWID top-up has no valid subscription window for user %s "
                "(subscription_id=%s, renewal=%s)",
                user_id,
                sub.subscription_id,
                renewal,
            )
            return None

        active_extra_devices = int(entitlement_summary.get("active_devices") or 0)
        starts_now = valid_from <= now < valid_until
        new_extra_devices = active_extra_devices + (purchased_devices if starts_now else 0)
        effective_hwid_limit = self._effective_hwid_limit(
            base_hwid_limit, new_extra_devices, family_devices_of(sub)
        )
        frozen_traffic_bonus_bytes = getattr(payment, "hwid_traffic_bonus_bytes", None)
        if frozen_traffic_bonus_bytes is None:
            purchase_traffic_bonus_snapshot = None
            purchased_traffic_bonus_bytes = self._hwid_device_traffic_bonus_bytes(purchased_devices)
        else:
            purchased_traffic_bonus_bytes = max(0, int(frozen_traffic_bonus_bytes or 0))
            purchase_traffic_bonus_snapshot = purchased_traffic_bonus_bytes
        traffic_bonus_bytes = self._hwid_traffic_bonus_bytes_from_summary(entitlement_summary)
        if starts_now:
            traffic_bonus_bytes += purchased_traffic_bonus_bytes
        subscription_updates: dict[str, Any] = {
            "hwid_device_limit": base_hwid_limit,
            "extra_hwid_devices": new_extra_devices,
            "tariff_key": tariff.key if tariff else sub.tariff_key,
        }
        traffic_limit_for_panel = self._compute_main_traffic_limit_bytes(
            tier_baseline_bytes=int(
                getattr(sub, "tier_baseline_bytes", 0)
                or (tariff.monthly_bytes if tariff else 0)
                or 0
            ),
            topup_balance_bytes=self._nonnegative_bytes(getattr(sub, "topup_balance_bytes", 0)),
            regular_bonus_bytes=int(getattr(sub, "regular_bonus_bytes", 0) or 0),
            regular_unlimited_override=bool(getattr(sub, "regular_unlimited_override", False)),
            traffic_used_bytes=int(getattr(sub, "traffic_used_bytes", 0) or 0),
            hwid_device_bonus_bytes=traffic_bonus_bytes,
        )
        subscription_updates["traffic_limit_bytes"] = traffic_limit_for_panel
        await self._record_payment_context(
            session,
            payment_db_id,
            sale_mode="hwid_devices_renewal" if renewal else "hwid_devices",
            tariff_key=tariff.key if tariff else sub.tariff_key,
            purchased_hwid_devices=purchased_devices,
            hwid_valid_from=valid_from,
            hwid_valid_until=valid_until,
            hwid_pricing_period_months=getattr(payment, "hwid_pricing_period_months", None),
            hwid_proration_ratio=getattr(payment, "hwid_proration_ratio", None),
            hwid_full_price=getattr(payment, "hwid_full_price", None),
            hwid_traffic_bonus_bytes=purchase_traffic_bonus_snapshot,
        )
        updated_sub = await subscription_dal.update_subscription(
            session,
            sub.subscription_id,
            subscription_updates,
        )
        if not updated_sub:
            return None

        await tariff_dal.create_hwid_device_purchase(
            session,
            subscription_id=updated_sub.subscription_id,
            payment_id=payment_db_id,
            purchased_devices=purchased_devices,
            traffic_bonus_bytes=purchase_traffic_bonus_snapshot,
            valid_from=valid_from,
            valid_until=valid_until,
        )

        panel_payload = self._build_panel_update_payload(
            panel_user_uuid=db_user.panel_user_uuid,
            expire_at=updated_sub.end_date,
            status="ACTIVE",
            traffic_limit_bytes=traffic_limit_for_panel,
            hwid_device_limit=effective_hwid_limit,
            include_default_squads=False,
        )
        panel_payload.update(self._panel_identity_payload_for_user(db_user))
        updated_panel = await self.panel_service.update_user_details_on_panel(
            db_user.panel_user_uuid,
            panel_payload,
        )
        confirmed_panel_user = await self._confirmed_panel_entitlement(
            db_user.panel_user_uuid,
            updated_panel,
            panel_payload,
            source="hwid_device_topup",
        )
        if confirmed_panel_user is None:
            logger.warning(
                "Panel user HWID limit verification failed for user %s. Response: %s",
                user_id,
                updated_panel,
            )
            return None

        final_subscription_url = confirmed_panel_user.get("subscriptionUrl")
        final_panel_short_uuid = confirmed_panel_user.get(
            "shortUuid", getattr(updated_sub, "panel_subscription_uuid", None)
        )
        if notify:
            await self._send_payment_success_email(
                db_user=db_user,
                sale_mode="hwid_devices_renewal" if renewal else "hwid_devices",
                months=purchased_devices,
                traffic_gb=None,
                payment_amount=payment_amount,
                end_date=valid_until,
                provider=provider,
                payment_db_id=payment_db_id,
                session=session,
            )
        return {
            "subscription_id": updated_sub.subscription_id,
            "end_date": updated_sub.end_date,
            "is_active": True,
            "panel_user_uuid": db_user.panel_user_uuid,
            "panel_short_uuid": final_panel_short_uuid,
            "subscription_url": final_subscription_url,
            "hwid_device_limit": effective_hwid_limit,
            "extra_hwid_devices": new_extra_devices,
            "purchased_hwid_devices": purchased_devices,
            "tariff_key": tariff.key if tariff else sub.tariff_key,
            "hwid_devices_valid_from": valid_from,
            "hwid_devices_valid_until": valid_until,
            "hwid_devices_renewal": renewal,
            "hwid_traffic_bonus_bytes": traffic_bonus_bytes,
        }
