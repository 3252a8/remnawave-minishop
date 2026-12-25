import contextlib
from collections.abc import Callable, Hashable, Sequence

from aiogram import F, types
from sqlalchemy.ext.asyncio import AsyncSession

from bot.infra.promo_policies import (
    PromoCheckoutSuggestionContext,
    resolve_promo_checkout_suggestions,
)
from bot.keyboards.inline.user_keyboards import (
    BOT_MENU_CONTEXT,
    PROMO_DISABLED_TOKEN,
    PROMO_ID_TOKEN_PREFIX,
    callback_context_from_back_callback,
    callback_suffix_for_checkout,
    get_back_to_main_menu_markup,
    get_payment_method_keyboard,
    get_subscription_options_keyboard,
    get_tariff_catalog_keyboard,
    promo_id_token,
    sale_mode_with_callback_context,
    sale_mode_with_token,
    subscription_options_callback,
)
from bot.keyboards.inline.user_keyboards_context import (
    SUBSCRIPTION_CATALOG_ORIGIN,
    TARIFF_SWITCH_ORIGIN,
    TELEGRAM_SUBSCRIPTION_CHECKOUT,
    payment_options_back_callback,
    subscription_menu_back_callback,
    subscription_status_callback,
)
from bot.middlewares.i18n import JsonI18n
from bot.payment_providers.shared.entitlement_context import purchase_fits_active_subscription
from bot.services.behavior_events import emit_plans_viewed
from bot.services.checkout_promos import (
    CheckoutPromoResult,
    resolve_best_checkout_promo,
    resolve_checkout_promo,
)
from bot.services.partner_checkout_promos import partner_promo_exhausted
from bot.services.subscription_service_impl.core import SubscriptionService
from bot.services.subscription_service_impl.entitlement_helpers import (
    period_purchase_requires_tariff_switch,
)
from bot.services.telegram_account import require_telegram_account_id
from bot.utils.callback_answer import (
    callback_data,
    callback_message,
)
from config.settings import Settings
from config.subscription_periods import tariff_period_key, with_period_days
from config.tariffs_config import (
    Tariff,
    default_currency_key_for_settings,
    default_payment_currency_code_for_settings,
)
from db.dal import subscription_dal

from .core_common import (
    _assigned_tariff_key,
    _tariff_purchase_markup,
    _tariff_purchase_text,
    _with_subscription_purchase_description,
    router,
)


def _tariff_visible_plan_count(tariff: Tariff, settings: Settings) -> int:
    if getattr(tariff, "billing_model", "") == "period":
        default_currency = default_currency_key_for_settings(settings)
        count = 0
        for months in getattr(tariff, "enabled_periods", []) or []:
            if tariff.period_price(months, default_currency) or tariff.period_price(
                months, "stars"
            ):
                count += 1
        return count or len(getattr(tariff, "enabled_periods", []) or [])
    packages = getattr(tariff, "traffic_packages", None)
    if not packages:
        return 0
    default_currency = default_currency_key_for_settings(settings)
    gb_values = {float(package.gb) for package in packages.for_currency(default_currency)}
    gb_values.update(float(package.gb) for package in packages.for_currency("stars"))
    return len(gb_values)


def _checkout_tokens(event: types.Message | types.CallbackQuery) -> tuple[str, ...]:
    if not isinstance(event, types.CallbackQuery):
        return ()
    return tuple(part for part in callback_data(event).split(":")[2:] if part)


def _promo_enabled_for_event(event: types.Message | types.CallbackQuery) -> bool:
    return PROMO_DISABLED_TOKEN not in _checkout_tokens(event)


def _tariff_toggle_callback(
    tariff_key: str, context: str | None, *, enable: bool, origin_suffix: str
) -> str:
    suffix = callback_suffix_for_checkout(context, promo_enabled=enable)
    return f"tariff:select:{tariff_key}{suffix}{origin_suffix}"


async def _with_checkout_promo_notice(
    text: str,
    get_text: Callable[..., str],
    *,
    promo_available: bool,
    promo_enabled: bool,
    session: AsyncSession,
    settings: Settings,
    user_id: int,
) -> str:
    if not promo_available:
        if await partner_promo_exhausted(
            session, user_id, enabled=settings.PARTNER_PROGRAM_ENABLED
        ):
            return f"{text}\n\n{get_text('checkout_partner_promo_exhausted')}"
        return text
    key = "checkout_promo_applied_notice" if promo_enabled else "checkout_promo_available_notice"
    return f"{text}\n\n{get_text(key)}"


async def _promo_candidates(
    session: AsyncSession, *, user_id: int, settings: Settings
) -> tuple[str, ...]:
    return await resolve_promo_checkout_suggestions(
        PromoCheckoutSuggestionContext(
            session=session,
            user_id=user_id,
            sale_mode_base="subscription",
            partner_program_enabled=bool(settings.PARTNER_PROGRAM_ENABLED),
        )
    )


async def _period_promo_quotes[QuoteKey: Hashable](
    session: AsyncSession,
    settings: Settings,
    *,
    user_id: int,
    candidates: tuple[str, ...],
    plans: Sequence[tuple[QuoteKey, str, int, float]],
) -> dict[QuoteKey, CheckoutPromoResult]:
    quotes: dict[QuoteKey, CheckoutPromoResult] = {}
    for key, sale_mode, months, price in plans:
        quote = await resolve_best_checkout_promo(
            candidates,
            session=session,
            settings=settings,
            user_id=user_id,
            sale_mode=sale_mode,
            payment_units=months,
            base_amount=price,
        )
        if quote is not None:
            quotes[key] = quote
    return quotes


async def _resolve_period_promo(
    session: AsyncSession,
    settings: Settings,
    *,
    user_id: int,
    sale_mode: str,
    months: int,
    price: float,
    stars_price: int | None,
    requested_promo_code_id: int | None = None,
) -> tuple[CheckoutPromoResult | None, CheckoutPromoResult | None]:
    fiat_quote: CheckoutPromoResult | None = None
    if requested_promo_code_id is not None:
        fiat_quote, _ = await resolve_checkout_promo(
            session=session,
            settings=settings,
            user_id=user_id,
            promo_code_id=requested_promo_code_id,
            sale_mode=sale_mode,
            payment_units=months,
            traffic_gb=None,
            method="telegram",
            base_amount=price,
            base_stars=stars_price,
        )
    if fiat_quote is not None and (
        fiat_quote.discount_amount <= 0 or fiat_quote.effective_amount <= 0
    ):
        fiat_quote = None
    if fiat_quote is None:
        candidates = await _promo_candidates(session, user_id=user_id, settings=settings)
        fiat_quote = await resolve_best_checkout_promo(
            candidates,
            session=session,
            settings=settings,
            user_id=user_id,
            sale_mode=sale_mode,
            payment_units=months,
            base_amount=price,
            base_stars=stars_price,
        )
    if fiat_quote is None or stars_price is None:
        return fiat_quote, None
    stars_quote, _ = await resolve_checkout_promo(
        session=session,
        settings=settings,
        user_id=user_id,
        promo_code_id=fiat_quote.promo_code_id,
        sale_mode=sale_mode,
        payment_units=months,
        traffic_gb=None,
        method="stars",
        base_amount=price,
        base_stars=stars_price,
    )
    if stars_quote is not None and (
        stars_quote.discount_amount <= 0
        or stars_quote.effective_stars is None
        or stars_quote.effective_stars <= 0
    ):
        stars_quote = None
    return fiat_quote, stars_quote


async def _emit_subscription_options_viewed(
    event: types.Message | types.CallbackQuery,
    settings: Settings,
    *,
    plans_count: int,
    tariff_key: str | None = None,
) -> None:
    from_user = getattr(event, "from_user", None)
    user_id = getattr(from_user, "id", None)
    if user_id is None:
        return
    await emit_plans_viewed(
        settings,
        user_id=int(user_id),
        source="bot",
        plans_count=plans_count,
        tariff_key=tariff_key,
    )


async def display_subscription_options(
    event: types.Message | types.CallbackQuery,
    i18n_data: dict,
    settings: Settings,
    session: AsyncSession,
    back_callback: str = "main_action:back_to_main",
) -> None:
    current_lang = i18n_data.get("current_language", settings.DEFAULT_LANGUAGE)
    i18n: JsonI18n | None = i18n_data.get("i18n_instance")

    get_text = lambda key, **kwargs: i18n.gettext(current_lang, key, **kwargs) if i18n else key

    if not i18n:
        err_msg = "Language service error."
        if isinstance(event, types.CallbackQuery):
            with contextlib.suppress(Exception):
                await event.answer(err_msg, show_alert=True)
        elif isinstance(event, types.Message):
            await event.answer(err_msg)
        return

    currency_symbol_val = settings.DEFAULT_CURRENCY_SYMBOL
    tariffs_config = settings.tariffs_config
    promo_enabled = _promo_enabled_for_event(event)
    callback_context = callback_context_from_back_callback(back_callback)
    from_subscription = back_callback == subscription_status_callback(callback_context)
    origin_suffix = f":{SUBSCRIPTION_CATALOG_ORIGIN}" if from_subscription else ""
    promo_toggle = subscription_options_callback(
        callback_context, promo_enabled=not promo_enabled, from_subscription=from_subscription
    )
    from_user = event.from_user
    if from_user is None:
        return
    user_id = await require_telegram_account_id(session, from_user.id)
    if tariffs_config:
        assigned_tariff_key = await _assigned_tariff_key(session, user_id)
        available_tariffs = tariffs_config.available_tariffs_for_user(assigned_tariff_key)
        candidates = await _promo_candidates(session, user_id=user_id, settings=settings)
        default_currency = default_currency_key_for_settings(settings)
        promo_plans = [
            (
                (tariff.key, int(months)),
                f"subscription@{tariff.key}",
                int(months),
                float(price),
            )
            for tariff in available_tariffs
            if tariff.billing_model == "period"
            for months in tariff.enabled_periods
            if (price := tariff.period_price(months, default_currency)) is not None
            and float(price) > 0
        ]
        all_promo_quotes = await _period_promo_quotes(
            session,
            settings,
            user_id=user_id,
            candidates=candidates,
            plans=promo_plans,
        )
        promo_available = bool(all_promo_quotes)
        if len(available_tariffs) == 1:
            tariff = available_tariffs[0]
            tariff_promo_quotes = {
                months: quote
                for (tariff_key, months), quote in all_promo_quotes.items()
                if tariff_key == tariff.key
            }
            plans_count = _tariff_visible_plan_count(tariff, settings)
            viewed_tariff_key = tariff.key
            text_content = _tariff_purchase_text(
                tariff,
                current_lang,
                i18n,
                settings,
                has_multiple_tariffs=False,
            )
            text_content = _with_subscription_purchase_description(
                text_content,
                settings,
                current_lang,
                include=tariff.billing_model == "period",
            )
            reply_markup = _tariff_purchase_markup(
                tariff,
                current_lang,
                i18n,
                settings,
                back_callback=back_callback,
                callback_context=callback_context,
                promo_quotes=tariff_promo_quotes,
                promo_available=bool(tariff_promo_quotes),
                promo_enabled=promo_enabled,
                promo_toggle_callback=promo_toggle,
                origin_suffix=origin_suffix,
            )
        else:
            text_content = get_text("select_subscription_period")
            text_content = _with_subscription_purchase_description(
                text_content,
                settings,
                current_lang,
                include=any(tariff.billing_model == "period" for tariff in available_tariffs),
            )
            reply_markup = get_tariff_catalog_keyboard(
                available_tariffs,
                current_lang,
                i18n,
                settings=settings,
                back_callback=back_callback,
                callback_context=callback_context,
                promo_available=promo_available,
                promo_enabled=promo_enabled,
                promo_toggle_callback=promo_toggle,
                origin_suffix=origin_suffix,
            )
            plans_count = len(available_tariffs)
            viewed_tariff_key = None
        text_content = await _with_checkout_promo_notice(
            text_content,
            get_text,
            promo_available=promo_available,
            promo_enabled=promo_enabled,
            session=session,
            settings=settings,
            user_id=user_id,
        )
        await _emit_subscription_options_viewed(
            event,
            settings,
            plans_count=plans_count,
            tariff_key=viewed_tariff_key,
        )
        if isinstance(event, types.CallbackQuery):
            target_message_obj = callback_message(event)
            try:
                await target_message_obj.edit_text(text_content, reply_markup=reply_markup)
            except Exception:
                await target_message_obj.answer(text_content, reply_markup=reply_markup)
            await event.answer()
        else:
            await event.answer(text_content, reply_markup=reply_markup)
        return

    traffic_packages = settings.traffic_packages or {}
    stars_traffic_packages = settings.stars_traffic_packages or {}
    traffic_mode = bool(settings.traffic_sale_mode or stars_traffic_packages)

    if traffic_mode:
        if traffic_packages:
            options = traffic_packages
        elif stars_traffic_packages:
            options = stars_traffic_packages
            currency_symbol_val = "⭐"
        else:
            options = {}
    else:
        options = settings.subscription_options

    if options:
        text_content = (
            get_text("select_traffic_package")
            if traffic_mode
            else get_text("select_subscription_period")
        )
        text_content = _with_subscription_purchase_description(
            text_content,
            settings,
            current_lang,
            include=not traffic_mode,
        )
        legacy_promo_quotes: dict[object, CheckoutPromoResult] = {}
        if not traffic_mode:
            candidates = await _promo_candidates(session, user_id=user_id, settings=settings)
            legacy_promo_quotes = await _period_promo_quotes(
                session,
                settings,
                user_id=user_id,
                candidates=candidates,
                plans=[
                    (months, "subscription", int(months), float(price))
                    for months, price in options.items()
                    if price is not None and float(price) > 0
                ],
            )
        promo_available = bool(legacy_promo_quotes)
        reply_markup = get_subscription_options_keyboard(
            options,
            currency_symbol_val,
            current_lang,
            i18n,
            traffic_mode=traffic_mode,
            back_callback=back_callback,
            callback_context=callback_context_from_back_callback(back_callback),
            promo_quotes=legacy_promo_quotes,
            promo_available=promo_available,
            promo_enabled=promo_enabled,
            promo_toggle_callback=promo_toggle,
            origin_suffix=origin_suffix,
        )
        text_content = await _with_checkout_promo_notice(
            text_content,
            get_text,
            promo_available=promo_available,
            promo_enabled=promo_enabled,
            session=session,
            settings=settings,
            user_id=user_id,
        )
    else:
        text_content = get_text("no_subscription_options_available")
        reply_markup = get_back_to_main_menu_markup(
            current_lang,
            i18n,
            callback_data=back_callback,
        )

    await _emit_subscription_options_viewed(event, settings, plans_count=len(options))

    if isinstance(event, types.CallbackQuery):
        target_message_obj = callback_message(event)
        try:
            await target_message_obj.edit_text(text_content, reply_markup=reply_markup)
        except Exception:
            await target_message_obj.answer(text_content, reply_markup=reply_markup)
        with contextlib.suppress(Exception):
            await event.answer()
    else:
        await event.answer(text_content, reply_markup=reply_markup)


@router.callback_query(F.data.startswith("main_action:subscribe"))
async def reshow_subscription_options_callback(
    callback: types.CallbackQuery, i18n_data: dict, settings: Settings, session: AsyncSession
) -> None:
    await display_subscription_options(callback, i18n_data, settings, session)


@router.callback_query(F.data.startswith("tariff:select:"))
async def select_tariff_callback(
    callback: types.CallbackQuery, i18n_data: dict, settings: Settings, session: AsyncSession
) -> None:
    account_user_id = await require_telegram_account_id(session, callback.from_user.id)
    current_lang = i18n_data.get("current_language", settings.DEFAULT_LANGUAGE)
    i18n: JsonI18n = i18n_data.get("i18n_instance")
    get_text = lambda key, **kw: i18n.gettext(current_lang, key, **kw)
    config = settings.tariffs_config
    if not config or not callback.message:
        await callback.answer(get_text("error_occurred_try_again"), show_alert=True)
        return
    parts = callback_data(callback).split(":")
    tariff_key = parts[2] if len(parts) > 2 else ""
    callback_tokens = [part for part in parts[3:] if part]
    callback_context = BOT_MENU_CONTEXT if BOT_MENU_CONTEXT in callback_tokens else None
    promo_enabled = PROMO_DISABLED_TOKEN not in callback_tokens
    try:
        assigned_tariff_key = await _assigned_tariff_key(session, account_user_id)
        available_tariffs = config.available_tariffs_for_user(assigned_tariff_key)
        tariff = config.require_for_user(tariff_key, assigned_tariff_key)
    except Exception:
        await callback.answer(get_text("error_try_again"), show_alert=True)
        return
    active_subscription = await subscription_dal.get_active_subscription_by_user_id(
        session, account_user_id
    )
    if tariff.billing_model == "period" and period_purchase_requires_tariff_switch(
        config, active_subscription, tariff
    ):
        await callback.answer(get_text("wa_tariff_switch_required"), show_alert=True)
        return
    if tariff.billing_model == "traffic" and not purchase_fits_active_subscription(
        f"traffic_package@{tariff.key}", active_subscription
    ):
        await callback.answer(get_text("wa_purchase_subscription_mismatch"), show_alert=True)
        return
    default_currency = default_currency_key_for_settings(settings)
    candidates = await _promo_candidates(session, user_id=account_user_id, settings=settings)
    promo_quotes = await _period_promo_quotes(
        session,
        settings,
        user_id=account_user_id,
        candidates=candidates,
        plans=[
            (
                int(months),
                f"subscription@{tariff.key}",
                int(months),
                float(price),
            )
            for months in tariff.enabled_periods
            if tariff.billing_model == "period"
            if (price := tariff.period_price(months, default_currency)) is not None
            and float(price) > 0
        ],
    )
    promo_available = bool(promo_quotes)
    from_subscription = SUBSCRIPTION_CATALOG_ORIGIN in callback_tokens
    origin_suffix = f":{SUBSCRIPTION_CATALOG_ORIGIN}" if from_subscription else ""
    if len(available_tariffs) > 1:
        back_callback = subscription_options_callback(
            callback_context, promo_enabled=promo_enabled, from_subscription=from_subscription
        )
    elif from_subscription:
        back_callback = subscription_status_callback(callback_context)
    else:
        back_callback = subscription_menu_back_callback(callback_context)
    markup = _tariff_purchase_markup(
        tariff,
        current_lang,
        i18n,
        settings,
        back_callback=back_callback,
        callback_context=callback_context,
        promo_quotes=promo_quotes,
        promo_available=promo_available,
        promo_enabled=promo_enabled,
        promo_toggle_callback=_tariff_toggle_callback(
            tariff.key,
            callback_context,
            enable=not promo_enabled,
            origin_suffix=origin_suffix,
        ),
        origin_suffix=origin_suffix,
    )
    text = _tariff_purchase_text(
        tariff,
        current_lang,
        i18n,
        settings,
        has_multiple_tariffs=len(available_tariffs) > 1,
    )
    text = _with_subscription_purchase_description(
        text,
        settings,
        current_lang,
        include=tariff.billing_model == "period",
    )
    text = await _with_checkout_promo_notice(
        text,
        get_text,
        promo_available=promo_available,
        promo_enabled=promo_enabled,
        session=session,
        settings=settings,
        user_id=account_user_id,
    )
    await callback_message(callback).edit_text(text, reply_markup=markup)
    await callback.answer()


@router.callback_query(F.data.startswith("tariff:period:"))
async def select_tariff_period_callback(
    callback: types.CallbackQuery,
    i18n_data: dict,
    settings: Settings,
    session: AsyncSession,
    subscription_service: SubscriptionService,
) -> None:
    account_user_id = await require_telegram_account_id(session, callback.from_user.id)
    current_lang = i18n_data.get("current_language", settings.DEFAULT_LANGUAGE)
    i18n: JsonI18n = i18n_data.get("i18n_instance")
    get_text = lambda key, **kw: i18n.gettext(current_lang, key, **kw)
    config = settings.tariffs_config
    if not config or not callback.message:
        await callback.answer(get_text("error_occurred_try_again"), show_alert=True)
        return
    parts = callback_data(callback).split(":")
    if len(parts) < 4:
        await callback.answer(get_text("error_try_again"), show_alert=True)
        return
    tariff_key, months_raw = parts[2], parts[3]
    callback_tokens = [part for part in parts[4:] if part]
    callback_context = BOT_MENU_CONTEXT if BOT_MENU_CONTEXT in callback_tokens else None
    renew_hwid_devices = "no_hwid" not in callback_tokens
    promo_enabled = PROMO_DISABLED_TOKEN not in callback_tokens
    requested_promo_code_id = next(
        (
            int(token.removeprefix(PROMO_ID_TOKEN_PREFIX))
            for token in callback_tokens
            if token.startswith(PROMO_ID_TOKEN_PREFIX)
            and token.removeprefix(PROMO_ID_TOKEN_PREFIX).isdigit()
        ),
        None,
    )
    try:
        assigned_tariff_key = await _assigned_tariff_key(session, account_user_id)
        tariff = config.require_for_user(tariff_key, assigned_tariff_key)
        months = (
            tariff_period_key(tariff, duration_days=int(months_raw[1:]))
            if months_raw.startswith("d")
            else tariff_period_key(tariff, months=int(months_raw))
        )
    except (ValueError, KeyError):
        await callback.answer(get_text("error_try_again"), show_alert=True)
        return
    if period_purchase_requires_tariff_switch(
        config,
        await subscription_dal.get_active_subscription_by_user_id(session, account_user_id),
        tariff,
    ):
        await callback.answer(get_text("wa_tariff_switch_required"), show_alert=True)
        return
    default_currency = default_currency_key_for_settings(settings)
    currency_code = default_payment_currency_code_for_settings(settings)
    price_rub = tariff.period_price(months, default_currency)
    stars_price = tariff.period_price(months, "stars")
    if price_rub is None:
        await callback.answer(get_text("error_try_again"), show_alert=True)
        return
    sale_mode = sale_mode_with_callback_context(
        with_period_days(f"subscription@{tariff.key}", tariff.period_duration_days(months)),
        callback_context,
    )
    if TARIFF_SWITCH_ORIGIN in callback_tokens:
        sale_mode = sale_mode_with_token(sale_mode, TARIFF_SWITCH_ORIGIN)
    elif SUBSCRIPTION_CATALOG_ORIGIN in callback_tokens:
        sale_mode = sale_mode_with_token(sale_mode, SUBSCRIPTION_CATALOG_ORIGIN)
    promo_quote: CheckoutPromoResult | None = None
    stars_promo_quote: CheckoutPromoResult | None = None
    if promo_enabled:
        promo_quote, stars_promo_quote = await _resolve_period_promo(
            session,
            settings,
            user_id=account_user_id,
            sale_mode=sale_mode,
            months=months,
            price=float(price_rub),
            stars_price=int(stars_price) if stars_price else None,
            requested_promo_code_id=requested_promo_code_id,
        )
    if promo_quote is not None:
        sale_mode = sale_mode_with_token(sale_mode, promo_id_token(promo_quote.promo_code_id))
    elif not promo_enabled:
        sale_mode = sale_mode_with_token(sale_mode, PROMO_DISABLED_TOKEN)
    hwid_renewal_quote = await subscription_service.quote_hwid_device_renewal_for_subscription(
        session,
        user_id=account_user_id,
        target_tariff_key=tariff.key,
        months=months,
        currency=default_currency,
    )
    hwid_renewal_stars_quote = (
        await subscription_service.quote_hwid_device_renewal_for_subscription(
            session,
            user_id=account_user_id,
            target_tariff_key=tariff.key,
            months=months,
            currency="stars",
        )
    )
    markup = get_payment_method_keyboard(
        months,
        price_rub,
        int(stars_price) if stars_price else None,
        currency_code,
        current_lang,
        i18n,
        settings,
        sale_mode=sale_mode,
        back_callback=payment_options_back_callback(sale_mode),
        user_id=account_user_id,
        hwid_renewal_quote=hwid_renewal_quote,
        hwid_renewal_stars_quote=hwid_renewal_stars_quote,
        hwid_renewal_selected=bool(renew_hwid_devices),
        checkout_promo=promo_quote,
        checkout_stars_promo=stars_promo_quote,
    )
    payment_text = await _with_checkout_promo_notice(
        get_text("choose_payment_method"),
        get_text,
        promo_available=promo_quote is not None,
        promo_enabled=promo_quote is not None,
        session=session,
        settings=settings,
        user_id=account_user_id,
    )
    await callback_message(callback).edit_text(payment_text, reply_markup=markup)
    await callback.answer()


@router.callback_query(F.data.startswith("tariff:package:"))
async def select_tariff_package_callback(
    callback: types.CallbackQuery, i18n_data: dict, settings: Settings, session: AsyncSession
) -> None:
    account_user_id = await require_telegram_account_id(session, callback.from_user.id)
    current_lang = i18n_data.get("current_language", settings.DEFAULT_LANGUAGE)
    i18n: JsonI18n = i18n_data.get("i18n_instance")
    get_text = lambda key, **kw: i18n.gettext(current_lang, key, **kw)
    config = settings.tariffs_config
    if not config or not callback.message:
        await callback.answer(get_text("error_occurred_try_again"), show_alert=True)
        return
    parts = callback_data(callback).split(":")
    if len(parts) < 4:
        await callback.answer(get_text("error_try_again"), show_alert=True)
        return
    tariff_key, gb_raw = parts[2], parts[3]
    callback_tokens = parts[4:]
    callback_context = BOT_MENU_CONTEXT if BOT_MENU_CONTEXT in callback_tokens else None
    try:
        assigned_tariff_key = await _assigned_tariff_key(session, account_user_id)
        tariff = config.require_for_user(tariff_key, assigned_tariff_key)
        gb = float(gb_raw)
    except (KeyError, ValueError):
        await callback.answer(get_text("error_try_again"), show_alert=True)
        return
    default_currency = default_currency_key_for_settings(settings)
    currency_code = default_payment_currency_code_for_settings(settings)
    packages = (
        tariff.traffic_packages.for_currency(default_currency)
        if tariff.billing_model == "traffic"
        else (
            config.topup_packages_for(tariff).for_currency(default_currency)
            if config.topup_packages_for(tariff)
            else []
        )
    )
    package = next((pkg for pkg in packages if float(pkg.gb) == gb), None)
    if not package:
        await callback.answer(get_text("error_try_again"), show_alert=True)
        return
    sale_mode = (
        f"{'traffic_package' if tariff.billing_model == 'traffic' else 'topup'}@{tariff.key}"
    )
    if not purchase_fits_active_subscription(
        sale_mode,
        await subscription_dal.get_active_subscription_by_user_id(session, account_user_id),
    ):
        await callback.answer(get_text("wa_purchase_subscription_mismatch"), show_alert=True)
        return
    sale_mode = sale_mode_with_callback_context(sale_mode, callback_context)
    if TARIFF_SWITCH_ORIGIN in callback_tokens:
        sale_mode = sale_mode_with_token(sale_mode, TARIFF_SWITCH_ORIGIN)
    elif SUBSCRIPTION_CATALOG_ORIGIN in callback_tokens:
        sale_mode = sale_mode_with_token(sale_mode, SUBSCRIPTION_CATALOG_ORIGIN)
    elif tariff.billing_model != "traffic":
        sale_mode = sale_mode_with_token(sale_mode, TELEGRAM_SUBSCRIPTION_CHECKOUT)
    markup = get_payment_method_keyboard(
        gb,
        package.price,
        None,
        currency_code,
        current_lang,
        i18n,
        settings,
        sale_mode=sale_mode,
        back_callback=payment_options_back_callback(sale_mode),
        user_id=account_user_id,
    )
    await callback_message(callback).edit_text(
        get_text("choose_payment_method_traffic"), reply_markup=markup
    )
    await callback.answer()
