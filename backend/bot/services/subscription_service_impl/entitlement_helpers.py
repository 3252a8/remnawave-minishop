import logging
from datetime import UTC, datetime
from typing import Any, Literal

from sqlalchemy.ext.asyncio import AsyncSession

from bot.infra import events
from bot.infra.event_payloads import SubscriptionTariffChangedPayload
from bot.services.checkout_addons import CheckoutAddonGrants
from config.tariffs_config import Tariff, TariffsConfig
from db.dal import family_dal, subscription_dal, tariff_dal, user_dal
from db.models import Payment, Subscription
from db.transaction_events import defer_event_until_commit

from ._typing import SubscriptionServiceMixinContract
from .hwid_limits import family_devices_of
from .panel_identity import PanelUserCreateOptions

logger = logging.getLogger(__name__)


def defer_tariff_change(
    session: AsyncSession,
    user_id: int,
    subscription: Subscription,
    previous_tariff_key: str | None,
    tariff_key: str | None,
    trigger: Literal["activation", "extension", "switch"],
) -> None:
    if previous_tariff_key != tariff_key and events.has_subscribers(
        events.SUBSCRIPTION_TARIFF_CHANGED
    ):
        defer_event_until_commit(
            session,
            SubscriptionTariffChangedPayload(
                user_id=user_id,
                subscription_id=subscription.subscription_id,
                previous_tariff_key=previous_tariff_key,
                tariff_key=tariff_key,
                trigger=trigger,
            ),
        )


async def deactivate_replaced_panel_subscriptions(
    session: AsyncSession,
    user_id: int,
    previous_panel_user_uuid: str | None,
    panel_user_uuid: str,
) -> None:
    """Retain replaced profiles as history after confirming the new entitlement."""
    if previous_panel_user_uuid and previous_panel_user_uuid != panel_user_uuid:
        await subscription_dal.deactivate_other_active_subscriptions(
            session, previous_panel_user_uuid, None, user_id=user_id
        )


def subscription_is_trial(subscription: Any | None) -> bool:
    if subscription is None:
        return False
    provider = str(getattr(subscription, "provider", "") or "").strip().lower()
    status = str(getattr(subscription, "status_from_panel", "") or "").strip().upper()
    return provider == "trial" or status == "TRIAL"


def subscription_is_shared(subscription: Any | None) -> bool:
    """Access given by another customer: free, and replaced by the person's own purchase."""
    provider = str(getattr(subscription, "provider", "") or "").strip().lower()
    return provider == "family"


def yields_to_purchase(subscription: Any | None) -> bool:
    return subscription_is_trial(subscription) or subscription_is_shared(subscription)


def traffic_starts_afresh(previous: Subscription | None, panel_user_uuid: str) -> bool:
    """Whether the panel counter holds traffic of a trial or of somebody else's allowance."""
    return (
        yields_to_purchase(previous)
        and getattr(previous, "panel_user_uuid", panel_user_uuid) == panel_user_uuid
    )


def carried_premium_usage(subscription: Any | None) -> tuple[int, datetime | None]:
    """Premium traffic spent in the current period, with the start of that period."""
    if subscription_is_shared(subscription):
        # The row of a shared access holds the usage of its owner and everybody they share with.
        return 0, None
    used = int(getattr(subscription, "premium_used_bytes", 0) or 0)
    return max(0, used), getattr(subscription, "premium_period_start_at", None)


async def devices_given_away(
    session: AsyncSession, user_id: int, current: Subscription | None
) -> int:
    """Devices that a new payment of this customer must leave to other people."""
    if current is not None and not subscription_is_shared(current):
        return family_devices_of(current)
    # The subscription ended, or is somebody else's: the row does not show its own people.
    return await family_dal.given_devices(session, user_id)


def period_purchase_requires_tariff_switch(
    catalog: TariffsConfig, active: Subscription | None, target: Tariff
) -> bool:
    if target.billing_model != "period" or active is None or yields_to_purchase(active):
        return False
    active_key = str(getattr(active, "tariff_key", "") or "").strip()
    if not active_key:
        return False
    active_tariff = catalog.get(active_key)
    if active_tariff is not None and active_tariff.billing_model == "traffic":
        return False
    target_tariff = catalog.get(target.key) or target
    return (active_tariff.key if active_tariff else active_key) != target_tariff.key


def immutable_subscription_start(
    current_subscription: Any | None,
    *,
    now: datetime,
) -> datetime:
    """Preserve the first reliable start of an entitlement across renewals.

    ``end_date`` is the renewal boundary. Reusing that boundary as
    ``start_date`` destroys subscription history and can even put the start in
    the future when a customer renews early. Invalid future anchors are
    repaired to the current activation time.
    """

    current_start = getattr(current_subscription, "start_date", None)
    # Access shared by another customer is not the beginning of the buyer's own history.
    if not isinstance(current_start, datetime) or subscription_is_shared(current_subscription):
        return now
    if current_start.tzinfo is None:
        current_start = current_start.replace(tzinfo=UTC)
    else:
        current_start = current_start.astimezone(UTC)
    return current_start if current_start <= now else now


async def active_subscription_tariff_key(session: AsyncSession, user_id: int) -> str | None:
    user = await user_dal.get_user_by_id(session, user_id)
    active_sub = (
        await subscription_dal.get_active_subscription_by_user_id(
            session,
            user_id,
            user.panel_user_uuid,
        )
        if user and user.panel_user_uuid
        else None
    )
    return active_sub.tariff_key if active_sub else None


def panel_user_create_options(
    expire_at: datetime,
    traffic_limit_bytes: int,
    traffic_limit_strategy: str,
    hwid_device_limit: int | None,
    squad_uuids: list[str] | None,
    external_squad_uuid: str | None,
    tag: str | None = None,
    *,
    is_trial: bool = False,
    tariff: Tariff | None = None,
    previous_subscription: Subscription | None = None,
    include_premium: bool = True,
) -> PanelUserCreateOptions:
    return PanelUserCreateOptions(
        default_expire_days=1,
        expire_at=expire_at,
        default_traffic_limit_bytes=traffic_limit_bytes,
        default_traffic_limit_strategy=traffic_limit_strategy,
        hwid_device_limit=hwid_device_limit,
        specific_squad_uuids=tuple(squad_uuids or ()),
        external_squad_uuid=external_squad_uuid,
        tag=tag,
        is_trial=is_trial,
        tariff=tariff,
        previous_subscription=previous_subscription,
        include_premium=include_premium,
    )


def bonus_provider_for_reason(reason: str) -> str:
    if "referral" in reason:
        return "referral"
    if "promo" in reason:
        return "promo"
    if "admin" in reason:
        return "admin"
    return "bonus"


def promo_code_id_for_provider(provider: str | None, promo_code_id: int | None) -> int | None:
    if str(provider or "").strip().lower() == "promo" and promo_code_id:
        return int(promo_code_id)
    return None


async def record_tariff_change_best_effort(
    session: AsyncSession,
    payload: dict[str, Any],
    *,
    user_id: int,
) -> None:
    try:
        savepoint = await session.begin_nested()
        try:
            await tariff_dal.create_tariff_change(session, payload)
        except Exception:
            await savepoint.rollback()
            raise
        else:
            await savepoint.commit()
    except Exception:
        logger.exception(
            "Failed to record tariff change audit for user %s; entitlement is kept.",
            user_id,
        )


async def record_traffic_topup_best_effort(
    session: AsyncSession,
    *,
    subscription_id: int,
    payment_id: int | None,
    purchased_bytes: int,
    kind: str,
) -> None:
    try:
        savepoint = await session.begin_nested()
        try:
            await tariff_dal.create_traffic_topup(
                session,
                subscription_id=subscription_id,
                payment_id=payment_id,
                purchased_bytes=purchased_bytes,
                kind=kind,
            )
        except Exception:
            await savepoint.rollback()
            raise
        else:
            await savepoint.commit()
    except Exception:
        logger.exception(
            "Failed to record %s audit for subscription %s; entitlement is kept.",
            kind,
            subscription_id,
        )


def checkout_context_matches(
    service: SubscriptionServiceMixinContract,
    checkout_grants: CheckoutAddonGrants,
    current_active_sub: Subscription | None,
    current_active_is_trial: bool,
    tariff: Tariff | None,
    payment: Payment | None,
    payment_db_id: int | None,
    allow_subscription_end_change: bool,
    *,
    catalog: TariffsConfig | None,
) -> bool:
    replaced_id = None
    if subscription_is_shared(current_active_sub):
        # The purchase replaces access shared by somebody else, whatever happened to it. Its
        # row may be the trial for which this invoice was made.
        assert current_active_sub is not None
        replaced_id = int(current_active_sub.subscription_id)
        current_active_sub = None
    if checkout_grants.active_context_present and (
        replaced_id is None or replaced_id != checkout_grants.active_subscription_id
    ):
        from bot.payment_providers.shared.entitlement_context import (
            preflight_payment_entitlement,
        )

        current_subscription_id = (
            int(current_active_sub.subscription_id) if current_active_sub is not None else None
        )
        current_end_at = service._as_aware_utc(
            getattr(current_active_sub, "end_date", None) if current_active_sub else None
        )
        if current_subscription_id != checkout_grants.active_subscription_id or (
            current_end_at != checkout_grants.active_end_at
            and not (
                allow_subscription_end_change
                and preflight_payment_entitlement(
                    payment, current_active_sub, allow_subscription_end_change=True
                ).allowed
            )
        ):
            logger.error(
                "Checkout quote became stale for payment %s: subscription=%s/%s end=%s/%s",
                payment_db_id,
                checkout_grants.active_subscription_id,
                current_subscription_id,
                checkout_grants.active_end_at,
                current_end_at,
            )
            return False
    if (
        catalog
        and tariff
        and not getattr(payment, "is_auto_renew", False)
        and period_purchase_requires_tariff_switch(catalog, current_active_sub, tariff)
    ):
        logger.warning(
            "Subscription payment %s requires a tariff switch before activation",
            payment_db_id,
        )
        return False
    if checkout_grants.has_addons and current_active_sub and tariff and not current_active_is_trial:
        active_key = str(getattr(current_active_sub, "tariff_key", "") or "").strip()
        active_tariff = (
            tariff
            if active_key == tariff.key
            else (service._resolve_tariff(active_key) if active_key else None)
        )
        if active_tariff is None or active_tariff.key != tariff.key:
            logger.error(
                "Subscription checkout cannot switch tariff for payment %s: %s -> %s",
                payment_db_id,
                active_key,
                tariff.key,
            )
            return False
    return True
