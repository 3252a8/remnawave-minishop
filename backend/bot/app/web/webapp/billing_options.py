from aiohttp import web
from sqlalchemy.orm import sessionmaker

from bot.app.web.context import (
    get_session_factory,
    get_settings,
    get_subscription_service,
)
from bot.app.web.webapp.auth import _require_user_id
from bot.app.web.webapp.common import (
    _invalidate_webapp_user_caches,
    _json_error,
    _parse_model_payload,
)
from bot.app.web.webapp.payloads import (
    WebAppPaymentCreatePayload,
    WebAppPlansViewedPayload,
    WebAppTariffChangePayload,
)
from bot.services.balance_recurring import active_balance_recurrence
from bot.services.behavior_events import emit_plans_viewed
from bot.services.checkout_email import checkout_email_missing
from bot.services.device_topup_availability import resolve_device_topup_availability
from bot.services.family_traffic_pool import shown_traffic
from bot.services.subscription_days_quotes import attach_days_quotes
from bot.services.subscription_service_impl.core import SubscriptionService
from bot.services.subscription_service_impl.tariff_change_quote import (
    build_tariff_change_quote_snapshot,
)
from bot.utils.locale_defaults import tariff_premium_title
from config.settings import Settings
from config.tariffs_config import (
    default_payment_currency_code_for_settings,
    payment_currency_code,
)
from db.dal import subscription_dal, user_dal

from .billing_common import (
    _billing_datetime_text,
    _billing_iso_datetime,
    _shared_access_error,
    _subscription_is_shared,
)
from .billing_payments import _active_tribute_recurrence, _create_subscription_payment
from .common import (
    _coerce_int_or_none,
)
from .period_contracts import targets_for_client
from .response_helpers import json_response
from .serializers import (
    _serialize_tariff_change_target,
    _serialize_topup_packages,
    _traffic_percent,
)
from .serializers_billing_options import serialize_changed_tariff


async def plans_viewed_route(request: web.Request) -> web.Response:
    user_id = _require_user_id(request)
    settings: Settings = get_settings(request)
    payload = await _parse_model_payload(request, WebAppPlansViewedPayload)
    await emit_plans_viewed(
        settings,
        user_id=user_id,
        source="webapp",
        plans_count=payload.plans_count,
        tariff_key=payload.tariff_key,
    )
    return json_response({"ok": True})


async def tariff_topup_options_route(request: web.Request) -> web.Response:
    user_id = _require_user_id(request)
    settings: Settings = get_settings(request)
    config = settings.tariffs_config
    topup_kind = str(request.query.get("kind") or "all").strip().lower()
    if topup_kind not in {"all", "regular", "premium"}:
        return _json_error(400, "invalid_topup_kind", "Invalid topup kind")
    if not config:
        return _json_error(404, "tariffs_unavailable", "Tariffs are not configured")

    async_session_factory: sessionmaker = get_session_factory(request)
    async with async_session_factory() as session:
        db_user = await user_dal.get_user_by_id(session, user_id)
        if not db_user or db_user.is_banned:
            return _json_error(403, "access_denied", "Access denied")
        sub = await subscription_dal.get_active_subscription_by_user_id(
            session, user_id, db_user.panel_user_uuid
        )
        if not sub or not sub.tariff_key:
            return _json_error(
                400, "subscription_required", "Active tariff subscription is required"
            )
        if _subscription_is_shared(sub):
            return _shared_access_error()
        if active_balance_recurrence(sub):
            return _json_error(
                409,
                "balance_recurring_conflict",
                "Disable balance auto-renew before buying separate add-ons",
            )
        lang = db_user.language_code or settings.DEFAULT_LANGUAGE
        try:
            tariff = config.require_configured(sub.tariff_key)
        except KeyError:
            return _json_error(400, "invalid_plan", "Tariff is not available")
        plans = (
            _serialize_topup_packages(settings, tariff, config.topup_packages_for(tariff), lang)
            if topup_kind in {"all", "regular"}
            else []
        )
        premium_plans = (
            _serialize_topup_packages(
                settings,
                tariff,
                tariff.premium_topup_packages,
                lang,
                sale_mode="premium_topup",
                title_prefix=f"{tariff_premium_title(tariff, lang)} ",
            )
            if topup_kind in {"all", "premium"} and tariff.premium_squad_uuids
            else []
        )
        premium_bonus_bytes = int(getattr(sub, "premium_bonus_bytes", 0) or 0)
        premium_unlimited_override = bool(getattr(sub, "premium_unlimited_override", False))
        premium_traffic_limited = tariff.has_premium_squad_limit()
        premium_limit_bytes = (
            int(sub.premium_baseline_bytes or 0)
            + int(sub.premium_topup_balance_bytes or 0)
            + int(getattr(sub, "premium_topup_used_bytes", 0) or 0)
            + premium_bonus_bytes
        )
        premium_access = await get_subscription_service(request).premium_access_for_tariff(tariff)
        all_plans = plans + premium_plans
        await attach_days_quotes(session, get_subscription_service(request), sub, all_plans)
        await emit_plans_viewed(
            settings,
            user_id=user_id,
            source="webapp",
            plans_count=len(all_plans),
            tariff_key=tariff.key,
        )
        return json_response(
            {
                "ok": True,
                "tariff_key": tariff.key,
                "tariff_name": tariff.name(lang),
                "topup_kind": topup_kind,
                "premium_title": tariff_premium_title(tariff, lang),
                "traffic_percent": _traffic_percent(
                    *await shown_traffic(
                        session,
                        get_subscription_service(request),
                        sub,
                        sub.traffic_used_bytes,
                        sub.traffic_limit_bytes,
                    )
                ),
                "premium_traffic_percent": 0
                if premium_unlimited_override
                else _traffic_percent(
                    sub.premium_used_bytes,
                    premium_limit_bytes,
                ),
                "premium_limit_bytes": premium_limit_bytes,
                "premium_used_bytes": int(sub.premium_used_bytes or 0),
                "premium_baseline_bytes": int(sub.premium_baseline_bytes or 0),
                "premium_topup_balance_bytes": int(sub.premium_topup_balance_bytes or 0),
                "premium_topup_used_bytes": int(getattr(sub, "premium_topup_used_bytes", 0) or 0),
                "premium_bonus_bytes": premium_bonus_bytes,
                "premium_unlimited_override": premium_unlimited_override,
                "premium_traffic_limited": premium_traffic_limited,
                "premium_is_limited": bool(sub.premium_is_limited),
                "premium_squad_labels": premium_access.get("squad_labels") or [],
                "premium_node_labels": premium_access.get("node_labels") or [],
                "warning_levels": settings.tariff_traffic_warning_levels,
                "plans": all_plans,
            }
        )


async def tariff_change_options_route(request: web.Request) -> web.Response:
    user_id = _require_user_id(request)
    settings: Settings = get_settings(request)
    config = settings.tariffs_config
    if not config:
        return _json_error(404, "tariffs_unavailable", "Tariffs are not configured")

    async_session_factory: sessionmaker = get_session_factory(request)
    subscription_service: SubscriptionService = get_subscription_service(request)
    async with async_session_factory() as session:
        db_user = await user_dal.get_user_by_id(session, user_id)
        if not db_user or db_user.is_banned:
            return _json_error(403, "access_denied", "Access denied")
        sub = await subscription_dal.get_active_subscription_by_user_id(
            session, user_id, db_user.panel_user_uuid
        )
        if not sub or not sub.tariff_key:
            return _json_error(
                400, "subscription_required", "Active tariff subscription is required"
            )
        if _subscription_is_shared(sub):
            return _shared_access_error()
        if _active_tribute_recurrence(sub):
            return _json_error(
                409,
                "tribute_recurring_conflict",
                "Cancel the active Tribute subscription before changing the tariff",
            )
        lang = db_user.language_code or settings.DEFAULT_LANGUAGE
        try:
            current = config.require_configured(sub.tariff_key)
        except KeyError:
            return _json_error(400, "invalid_plan", "Tariff is not available")
        targets = []
        for tariff in config.enabled_tariffs:
            if tariff.key == current.key:
                continue
            options = await subscription_service.calculate_tariff_switch_options_with_hwid(
                session, sub, tariff
            )
            targets.append(_serialize_tariff_change_target(settings, config, tariff, options, lang))
        await emit_plans_viewed(
            settings,
            user_id=user_id,
            source="webapp",
            plans_count=len(targets),
            tariff_key=current.key,
        )
        return json_response(
            {
                "ok": True,
                # With its limits: the comparison shows both tariffs.
                "current": serialize_changed_tariff(settings, current, lang),
                "targets": targets_for_client(request, targets),
            }
        )


async def tariff_change_route(request: web.Request) -> web.Response:
    user_id = _require_user_id(request)
    change_payload = await _parse_model_payload(request, WebAppTariffChangePayload)
    mode = str(change_payload.mode or "").strip()
    if mode not in {"recalc_days", "convert_days_to_gb"}:
        return _json_error(400, "invalid_change_mode", "This tariff change requires payment")

    settings: Settings = get_settings(request)
    if not settings.tariffs_config:
        return _json_error(404, "tariffs_unavailable", "Tariffs are not configured")
    async_session_factory: sessionmaker = get_session_factory(request)
    subscription_service: SubscriptionService = get_subscription_service(request)
    async with async_session_factory() as session:
        db_user = await user_dal.get_user_by_id(session, user_id)
        if not db_user or db_user.is_banned:
            return _json_error(403, "access_denied", "Access denied")
        sub = await subscription_dal.get_active_subscription_by_user_id(
            session,
            user_id,
            db_user.panel_user_uuid,
        )
        if _subscription_is_shared(sub):
            return _shared_access_error()
        if _active_tribute_recurrence(sub):
            return _json_error(
                409,
                "tribute_recurring_conflict",
                "Cancel the active Tribute subscription before changing the tariff",
            )
        result = await subscription_service.switch_tariff_without_payment(
            session,
            user_id,
            str(change_payload.tariff_key),
            mode,
        )
        if not result:
            grants_no_traffic = False
            if mode == "convert_days_to_gb" and sub is not None:
                target = settings.tariffs_config.get(str(change_payload.tariff_key))
                grants_no_traffic = (
                    target is not None
                    and await subscription_service.conversion_grants_no_traffic(
                        session, sub, target
                    )
                )
            await session.rollback()
            if grants_no_traffic:
                return _json_error(
                    409,
                    "tariff_change_grants_no_traffic",
                    "The rest of the subscription is worth less than 1 GB on this tariff",
                )
            return _json_error(400, "change_failed", "Tariff change failed")
        await session.commit()

    await _invalidate_webapp_user_caches(settings, user_id, include_devices=True)
    return json_response({"ok": True, **result})


async def tariff_change_payment_route(request: web.Request) -> web.Response:
    user_id = _require_user_id(request)
    payment_payload = await _parse_model_payload(request, WebAppPaymentCreatePayload)
    method = str(payment_payload.method or "").strip().lower()
    tariff_key = str(payment_payload.tariff_key or "").strip()
    settings: Settings = get_settings(request)
    config = settings.tariffs_config
    default_currency_code = default_payment_currency_code_for_settings(settings)
    if not config:
        return _json_error(404, "tariffs_unavailable", "Tariffs are not configured")
    if not tariff_key:
        return _json_error(400, "invalid_plan", "Tariff is not selected")

    async_session_factory: sessionmaker = get_session_factory(request)
    subscription_service: SubscriptionService = get_subscription_service(request)
    async with async_session_factory() as session:
        db_user = await user_dal.get_user_by_id(session, user_id)
        if not db_user or db_user.is_banned:
            return _json_error(403, "access_denied", "Access denied")
        if await checkout_email_missing(session, settings, db_user):
            return _json_error(
                403, "checkout_email_required", "Verify your account email to continue"
            )
        sub = await subscription_dal.get_active_subscription_by_user_id(
            session, user_id, db_user.panel_user_uuid
        )
        if not sub or not sub.tariff_key:
            return _json_error(
                400, "subscription_required", "Active tariff subscription is required"
            )
        if _subscription_is_shared(sub):
            return _shared_access_error()
        if _active_tribute_recurrence(sub):
            return _json_error(
                409,
                "tribute_recurring_conflict",
                "Cancel the active Tribute subscription before changing the tariff",
            )
        try:
            target = config.require(tariff_key)
            source = config.require_configured(sub.tariff_key)
        except KeyError:
            return _json_error(400, "invalid_plan", "Tariff is not available")
        options = await subscription_service.calculate_tariff_switch_options_with_hwid(
            session, sub, target
        )
        price = float(options.get("paid_diff_rub") or 0)
        if price <= 0:
            return _json_error(
                400, "payment_not_required", "Payment is not required for this tariff change"
            )
        quote_snapshot = build_tariff_change_quote_snapshot(
            source_tariff_key=source.key,
            target_tariff_key=target.key,
            required_amount=price,
            currency=default_currency_code,
            convertible_hwid_purchase_ids=options.get("convertible_hwid_purchase_ids") or (),
        )
        from bot.services.account_roles import is_admin as account_is_admin

        is_admin = await account_is_admin(session, user_id)
        return await _create_subscription_payment(
            request=request,
            session=session,
            user_id=user_id,
            method=method,
            months=1,
            price=price,
            stars_price=None,
            currency=default_currency_code,
            lang=db_user.language_code or settings.DEFAULT_LANGUAGE,
            sale_mode=f"tariff_upgrade@{target.key}",
            is_admin=is_admin,
            tariff_change_quote_snapshot=quote_snapshot,
            balance_source=payment_payload.balance_source,
            use_partner_balance=bool(payment_payload.use_partner_balance),
            payer_email=(str(payment_payload.payer_email) if payment_payload.payer_email else None),
            payer_phone=payment_payload.payer_phone,
        )


async def device_topup_options_route(request: web.Request) -> web.Response:
    user_id = _require_user_id(request)
    settings: Settings = get_settings(request)
    config = settings.tariffs_config
    if not settings.MY_DEVICES_SECTION_ENABLED:
        return _json_error(404, "devices_disabled", "Devices section is disabled")
    if not config:
        return _json_error(404, "tariffs_unavailable", "Tariffs are not configured")

    async_session_factory: sessionmaker = get_session_factory(request)
    subscription_service: SubscriptionService = get_subscription_service(request)
    async with async_session_factory() as session:
        db_user = await user_dal.get_user_by_id(session, user_id)
        if not db_user or db_user.is_banned:
            return _json_error(403, "access_denied", "Access denied")
        sub = await subscription_dal.get_active_subscription_by_user_id(
            session, user_id, db_user.panel_user_uuid
        )
        if active_balance_recurrence(sub):
            return _json_error(
                409,
                "balance_recurring_conflict",
                "Disable balance auto-renew before buying separate add-ons",
            )
        lang = db_user.language_code or settings.DEFAULT_LANGUAGE
        active = await subscription_service.get_active_subscription_details(session, user_id)
        availability = resolve_device_topup_availability(
            settings,
            subscription_active=bool(sub and active and not _subscription_is_shared(sub)),
            tariff_key=sub.tariff_key if sub else None,
            max_devices=active.get("max_devices") if active else None,
        )
        tariff = availability.tariff
        if not availability.allowed or tariff is None:
            return _json_error(
                400,
                availability.error_code,
                "Device top-up is not available",
            )
        extra_hwid_valid_until = active.get("extra_hwid_devices_valid_until") if active else None
        extra_hwid_valid_until_text = (
            active.get("extra_hwid_devices_valid_until_text") if active else None
        ) or _billing_datetime_text(extra_hwid_valid_until)
        default_currency = availability.default_currency
        default_currency_code = payment_currency_code(default_currency)
        currency_counts = set(availability.default_currency_counts)
        stars_counts = set(availability.stars_counts)
        plans = []
        for count in sorted(currency_counts | stars_counts):
            currency_quote = (
                await subscription_service.quote_hwid_device_topup(
                    session,
                    user_id=user_id,
                    device_count=count,
                    tariff_key=tariff.key,
                    renewal=False,
                    currency=default_currency,
                )
                if count in currency_counts
                else None
            )
            stars_quote = (
                await subscription_service.quote_hwid_device_topup(
                    session,
                    user_id=user_id,
                    device_count=count,
                    tariff_key=tariff.key,
                    renewal=False,
                    currency="stars",
                )
                if count in stars_counts
                else None
            )
            if not currency_quote and not stars_quote:
                continue
            quote = currency_quote or stars_quote
            assert quote is not None
            valid_from = quote.get("valid_from")
            valid_until = quote.get("valid_until")
            plan = {
                "id": f"{tariff.key}:hwid:{count}",
                "tariff_key": tariff.key,
                "tariff_name": tariff.name(lang),
                "billing_model": tariff.billing_model,
                "sale_mode": "hwid_devices",
                "renewal": False,
                "months": count,
                "device_count": count,
                "price": float(currency_quote.get("price") if currency_quote else 0),
                "currency": default_currency_code,
                "title": f"+{count}",
                "subtitle": tariff.name(lang),
                "valid_from": _billing_iso_datetime(valid_from),
                "valid_from_text": _billing_datetime_text(valid_from),
                "valid_until": _billing_iso_datetime(valid_until),
                "valid_until_text": _billing_datetime_text(valid_until),
                "proration_ratio": float(quote.get("proration_ratio") or 0),
                "traffic_bonus_gb": float(quote.get("traffic_bonus_gb") or 0),
            }
            if stars_quote and int(stars_quote.get("price") or 0) > 0:
                plan["stars_price"] = int(stars_quote["price"])
            plans.append(plan)
        if sub is not None:
            await attach_days_quotes(session, subscription_service, sub, plans)
        await emit_plans_viewed(
            settings,
            user_id=user_id,
            source="webapp",
            plans_count=len(plans),
            tariff_key=tariff.key,
        )
        return json_response(
            {
                "ok": True,
                "tariff_key": tariff.key,
                "tariff_name": tariff.name(lang),
                "current_limit": _coerce_int_or_none(active.get("max_devices")) if active else None,
                "extra_hwid_devices": int(active.get("extra_hwid_devices") or 0)
                if active
                else int(sub.extra_hwid_devices or 0),
                "extra_hwid_devices_valid_until": _billing_iso_datetime(extra_hwid_valid_until),
                "extra_hwid_devices_valid_until_text": extra_hwid_valid_until_text,
                "renewal_available": False,
                "renewal_recommended_count": 0,
                "plans": plans,
            }
        )
