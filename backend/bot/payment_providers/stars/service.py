import asyncio
import contextlib
import logging
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any

from aiogram import Bot, F, Router, types
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, LabeledPrice
from aiohttp import web
from pydantic_settings import SettingsConfigDict
from sqlalchemy.ext.asyncio import AsyncSession

from bot.keyboards.inline.user_keyboards import payment_methods_back_callback
from bot.middlewares.i18n import JsonI18n
from bot.services.checkout_promos import CheckoutPromoResult, checkout_promo_payment_fields
from bot.services.subscription_order_terms import freeze_subscription_terms
from bot.services.telegram_account import require_telegram_account_id
from bot.utils.callback_answer import callback_message_or_none
from config.settings import Settings
from db.dal import payment_dal, payment_reconciliation_dal, user_dal

from ..base import (
    PaymentProviderSpec,
    ProviderEnvConfig,
    ProviderManifestField,
    ServiceFactoryContext,
    WebAppPaymentContext,
    normalize_payment_currency_code,
    provider_env_file,
)
from ..shared import (
    PAYMENT_STATUS_PENDING_FINALIZATION,
    PaymentSuccessRequest,
    create_webapp_payment_record,
    describe_payment,
    finalize_successful_payment,
    format_number_for_payload,
    make_translator,
    mark_payment_failed_creation,
    notify_callback_parse_error,
    notify_service_unavailable,
    parse_payment_callback,
    parse_positive_int_units,
    payment_failed,
    payment_record_amounts,
    payment_unavailable,
    payment_units_for_activation,
    quote_hwid_callback_parts,
    safe_callback_answer,
    sale_mode_base,
    sale_mode_tariff_key,
)
from ..shared.app_context import app_required

if TYPE_CHECKING:
    from bot.services.referral_service import ReferralService
    from bot.services.subscription_service_impl.core import SubscriptionService
else:
    ReferralService = object
    SubscriptionService = object

logger = logging.getLogger(__name__)

_INVOICE_TITLE_LIMIT = 32
_PRE_CHECKOUT_DB_TIMEOUT_SECONDS = 3
# Telegram never expires a Stars invoice, so the shop closes the ones that hold a code.
PROMO_INVOICE_TTL_SECONDS = 30 * 60


def _invoice_title(description: str) -> str:
    if len(description) <= _INVOICE_TITLE_LIMIT:
        return description
    return description[: _INVOICE_TITLE_LIMIT - 1].rstrip() + "…"


async def _mark_stars_invoice_failed_creation(session: AsyncSession, payment_id: int) -> None:
    try:
        await mark_payment_failed_creation(
            session,
            payment_id,
            failure_kind="provider_request_rejected",
        )
    except Exception:
        await session.rollback()
        logger.exception("Stars: failed to mark payment %s as failed_creation.", payment_id)


class StarsPresentation(ProviderEnvConfig):
    model_config = SettingsConfigDict(
        env_file=provider_env_file(),
        env_file_encoding="utf-8",
        env_prefix="PAYMENT_STARS_",
        extra="ignore",
    )

    WEBAPP_LABEL_RU: str | None = None
    WEBAPP_LABEL_EN: str | None = None
    WEBAPP_ICON: str | None = None
    TELEGRAM_LABEL_RU: str | None = None
    TELEGRAM_LABEL_EN: str | None = None
    TELEGRAM_EMOJI: str | None = None


class StarsService:
    def __init__(
        self,
        bot: Bot,
        settings: Settings,
        i18n: JsonI18n,
        subscription_service: SubscriptionService,
        referral_service: ReferralService,
    ):
        self.bot = bot
        self.settings = settings
        self.i18n = i18n
        self.subscription_service = subscription_service
        self.referral_service = referral_service

    async def create_invoice(
        self,
        session: AsyncSession,
        user_id: int,
        months: float,
        stars_price: int,
        description: str,
        chat_id: int,
        sale_mode: str = "subscription",
        hwid_quote: dict[str, Any] | None = None,
        entitlement_context_snapshot: str | None = None,
        checkout_promo: CheckoutPromoResult | None = None,
    ) -> int | None:
        amounts = payment_record_amounts(
            months=months,
            sale_mode=sale_mode,
            hwid_device_count=hwid_quote.get("device_count") if hwid_quote else None,
        )
        sale_base = sale_mode_base(sale_mode)
        payment_record_data = {
            "subscription_terms_snapshot": freeze_subscription_terms(self.settings, sale_mode),
            "user_id": user_id,
            "amount": float(stars_price),
            "currency": "XTR",
            "status": "pending_stars",
            "description": description,
            "subscription_duration_months": int(months) if sale_base == "subscription" else None,
            "provider": "telegram_stars",
            "sale_mode": sale_mode,
            "tariff_key": sale_mode_tariff_key(sale_mode),
            "purchased_gb": amounts.purchased_gb,
            "purchased_hwid_devices": amounts.purchased_hwid_devices,
            "hwid_valid_from": hwid_quote.get("valid_from") if hwid_quote else None,
            "hwid_valid_until": hwid_quote.get("valid_until") if hwid_quote else None,
            "hwid_pricing_period_days": hwid_quote.get("pricing_period_days")
            if hwid_quote
            else None,
            "hwid_pricing_period_months": hwid_quote.get("pricing_period_months")
            if hwid_quote
            else None,
            "hwid_proration_ratio": hwid_quote.get("proration_ratio") if hwid_quote else None,
            "hwid_full_price": hwid_quote.get("full_price") if hwid_quote else None,
            "hwid_traffic_bonus_bytes": hwid_quote.get("traffic_bonus_bytes")
            if hwid_quote
            else None,
            "entitlement_context_snapshot": entitlement_context_snapshot,
        }
        payment_record_data.update(checkout_promo_payment_fields(checkout_promo))
        try:
            db_payment_record = await payment_dal.create_payment_record(
                session, payment_record_data
            )
            await session.commit()
        except Exception:
            await session.rollback()
            logger.exception("Failed to create stars payment record")
            return None

        payment_id = int(db_payment_record.payment_id)
        payload = f"{payment_id}:{format_number_for_payload(months)}:{sale_mode}"
        prices = [LabeledPrice(label=description, amount=stars_price)]
        try:
            await self.bot.send_invoice(
                chat_id=chat_id,
                title=_invoice_title(description),
                description=description,
                payload=payload,
                # Required to be empty for Telegram Stars (XTR) per Telegram Bot API.
                provider_token="",
                currency="XTR",
                prices=prices,
            )
            return payment_id
        except Exception:
            await session.rollback()
            await _mark_stars_invoice_failed_creation(session, payment_id)
            logger.exception("Failed to send Telegram Stars invoice")
            return None

    async def expire_stale_promo_invoices(self, session: AsyncSession, *, limit: int = 100) -> int:
        """Cancel unpaid invoices whose activation code must become available again.

        ``handle_pre_checkout_query`` refuses a canceled invoice, so releasing the code
        cannot lead to a second discounted purchase.
        """
        payment_ids = await payment_reconciliation_dal.lock_stale_promo_invoices(
            session,
            provider=SPEC.provider_key,
            pending_status=SPEC.pending_status,
            older_than_seconds=PROMO_INVOICE_TTL_SECONDS,
            limit=limit,
        )
        canceled = 0
        for payment_id in payment_ids:
            try:
                async with session.begin_nested():
                    await payment_dal.update_payment_status_by_db_id(
                        session,
                        payment_id,
                        "canceled",
                        failure_kind="checkout_expired",
                        suppress_failure_notification=True,
                    )
                canceled += 1
            except Exception:
                logger.exception("Failed to cancel expired Stars invoice %s.", payment_id)
        await session.commit()
        if canceled:
            logger.info("Canceled %s expired Stars invoices holding a code.", canceled)
        return canceled

    async def process_successful_payment(
        self,
        session: AsyncSession,
        message: types.Message,
        payment_db_id: int,
        months: int,
        stars_amount: int,
        i18n_data: dict[str, Any],
        sale_mode: str = "subscription",
    ) -> None:
        payment = await payment_dal.get_payment_by_db_id(session, payment_db_id)
        if not payment:
            logger.error("Stars: payment %s not found.", payment_db_id)
            return
        if payment.status == "succeeded":
            logger.info("Stars: payment %s already succeeded.", payment_db_id)
            return
        successful_payment = message.successful_payment
        if successful_payment is None:
            logger.error(
                "Stars: successful payment payload is missing for payment %s.",
                payment_db_id,
            )
            return

        expected_amount = parse_positive_int_units(payment.amount)
        received_amount = parse_positive_int_units(successful_payment.total_amount)
        expected_currency = normalize_payment_currency_code(payment.currency, default="")
        received_currency = normalize_payment_currency_code(
            successful_payment.currency,
            default="",
        )
        if (
            expected_amount is None
            or received_amount is None
            or expected_amount != received_amount
            or not expected_currency
            or expected_currency != received_currency
        ):
            logger.warning(
                "Stars: amount or currency mismatch for payment %s (expected=%s %s, got=%s %s)",
                payment_db_id,
                payment.amount,
                payment.currency,
                successful_payment.total_amount,
                successful_payment.currency,
            )
            return

        try:
            claimed_payment = await payment_dal.claim_payment_finalization(
                session,
                payment_db_id,
                provider_payment_id=successful_payment.provider_payment_charge_id,
            )
        except Exception:
            await session.rollback()
            logger.exception("Failed to update stars payment record %s", payment_db_id)
            return

        if claimed_payment is None:
            return
        payment = claimed_payment

        target_user_id = payment.user_id
        if target_user_id is None and message.from_user is not None:
            target_user_id = await require_telegram_account_id(session, message.from_user.id)
        if target_user_id is None:
            logger.error("Stars: payment %s has no user id.", payment_db_id)
            await session.rollback()
            return

        resolved_sale_mode = payment.sale_mode or sale_mode
        payment_units = payment_units_for_activation(payment, resolved_sale_mode)
        await finalize_successful_payment(
            PaymentSuccessRequest(
                bot=self.bot,
                settings=self.settings,
                i18n=i18n_data.get("i18n_instance") or self.i18n,
                session=session,
                subscription_service=self.subscription_service,
                referral_service=self.referral_service,
                payment=payment,
                user_id=int(target_user_id),
                amount=float(payment.amount),
                currency=str(payment.currency),
                sale_mode=resolved_sale_mode,
                months=payment_units,
                traffic_amount=float(payment_units),
                provider_subscription="telegram_stars",
                provider_notification="stars",
                log_prefix="Stars",
            )
        )


router = Router(name="user_subscription_payments_stars_router")


@router.callback_query(F.data.startswith("pay_stars:"))
async def pay_stars_callback_handler(
    callback: types.CallbackQuery,
    settings: Settings,
    i18n_data: dict[str, Any],
    session: AsyncSession,
    stars_service: StarsService,
) -> None:
    current_lang = i18n_data.get("current_language", settings.DEFAULT_LANGUAGE)
    i18n: JsonI18n | None = i18n_data.get("i18n_instance")
    translator = make_translator(i18n, current_lang)

    if not i18n or not callback.message:
        await notify_callback_parse_error(callback, translator)
        return

    account_user_id = await require_telegram_account_id(session, callback.from_user.id)
    if not SPEC.is_available_to_user(
        settings,
        user_id=account_user_id,
        require_configured=False,
    ):
        await notify_service_unavailable(callback, translator)
        return

    parts = parse_payment_callback(callback.data or "")
    if not parts:
        await notify_callback_parse_error(callback, translator)
        return
    parts, hwid_quote = await quote_hwid_callback_parts(
        session=session,
        user_id=account_user_id,
        parts=parts,
        subscription_service=stars_service.subscription_service,
        currency="stars",
        settings=settings,
        provider_spec=SPEC,
    )
    if not parts:
        await notify_callback_parse_error(callback, translator)
        return

    # ``parts.price`` for the Stars callback is the integer Stars price.
    stars_price = int(parts.price)
    payment_description = describe_payment(translator, parts)

    payment_db_id = await stars_service.create_invoice(
        session=session,
        user_id=account_user_id,
        chat_id=callback.from_user.id,
        months=parts.months,
        stars_price=stars_price,
        description=payment_description,
        sale_mode=parts.sale_mode,
        hwid_quote=hwid_quote,
        entitlement_context_snapshot=parts.entitlement_context_snapshot,
        checkout_promo=getattr(parts, "checkout_promo", None),
    )

    if payment_db_id:
        sale_base = parts.sale_base
        text_key = (
            "payment_invoice_sent_message_traffic"
            if sale_base in {"traffic", "traffic_package", "topup", "premium_topup"}
            else "payment_invoice_sent_message"
        )
        markup = InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(
                        text=translator("back_to_payment_methods_button"),
                        callback_data=payment_methods_back_callback(
                            parts.human_value, parts.sale_mode, parts.price
                        ),
                    )
                ]
            ]
        )
        try:
            message = callback_message_or_none(callback)
            if message is None:
                await safe_callback_answer(callback)
                return
            await message.edit_text(
                translator(
                    text_key,
                    months=int(parts.months),
                    traffic_gb=parts.human_value,
                ),
                reply_markup=markup,
            )
        except Exception:
            logger.warning("Stars payment: failed to show invoice info message")
        await safe_callback_answer(callback)
        return

    await safe_callback_answer(callback, translator("error_payment_gateway"), show_alert=True)


async def _pre_checkout_error_key(
    session: AsyncSession,
    payment_id: int,
    query: types.PreCheckoutQuery,
) -> str | None:
    """Return a locale error key when a Stars invoice must not be charged."""

    payment = await payment_dal.get_payment_by_db_id_for_update(session, payment_id)
    if payment is None or payment.provider != SPEC.provider_key:
        return None

    status = str(payment.status or "").strip().lower()
    if status != SPEC.pending_status:
        if status in {"succeeded", PAYMENT_STATUS_PENDING_FINALIZATION}:
            return "payment_stars_invoice_already_paid"
        return "payment_stars_invoice_expired"

    expected_amount = parse_positive_int_units(payment.amount)
    received_amount = parse_positive_int_units(query.total_amount)
    expected_currency = normalize_payment_currency_code(payment.currency, default="")
    received_currency = str(query.currency or "").strip().upper()
    if (
        expected_amount is None
        or received_amount is None
        or expected_amount != received_amount
        or expected_currency != "XTR"
        or received_currency != "XTR"
    ):
        logger.warning(
            "Stars: pre_checkout amount or currency mismatch for payment %s "
            "(expected=%s %s, got=%s %s)",
            payment_id,
            payment.amount,
            payment.currency,
            query.total_amount,
            query.currency,
        )
        return "payment_stars_invoice_expired"

    from_user = getattr(query, "from_user", None)
    telegram_user_id = getattr(from_user, "id", None)
    if payment.user_id is None or telegram_user_id is None:
        logger.warning(
            "Stars: pre_checkout missing payer identity for payment %s "
            "(payment_user_id=%s, telegram_user_id=%s)",
            payment_id,
            payment.user_id,
            telegram_user_id,
        )
        return "payment_stars_invoice_wrong_user"

    payer = await user_dal.get_user_by_telegram_id(session, int(telegram_user_id))
    if payer is None or int(payer.user_id) != int(payment.user_id):
        logger.warning(
            "Stars: pre_checkout payer mismatch for payment %s "
            "(expected_user_id=%s, telegram_user_id=%s, resolved_user_id=%s)",
            payment_id,
            payment.user_id,
            telegram_user_id,
            payer.user_id if payer is not None else None,
        )
        return "payment_stars_invoice_wrong_user"

    if payment.promo_code_id is not None:
        # The charge follows within seconds: do not expire the invoice meanwhile.
        payment.updated_at = datetime.now(UTC)
    return None


@router.pre_checkout_query()
async def handle_pre_checkout_query(
    query: types.PreCheckoutQuery,
    settings: Settings,
    i18n_data: dict[str, Any],
    session: AsyncSession,
) -> None:
    error_key: str | None = None
    verification_failed = False
    try:
        payment_id = int(query.invoice_payload.split(":", 1)[0])
    except ValueError:
        pass  # The payload belongs to another invoice handler.
    else:
        try:
            # Telegram expects an answer within 10 seconds, including any lock wait.
            async with asyncio.timeout(_PRE_CHECKOUT_DB_TIMEOUT_SECONDS):
                error_key = await _pre_checkout_error_key(session, payment_id, query)
                await session.commit()
        except Exception:
            verification_failed = True
            error_key = "error_payment_gateway"
            logger.exception("Stars: failed to check the invoice before payment")

    with contextlib.suppress(Exception):
        if error_key is None:
            await query.answer(ok=True)
        else:
            translator = make_translator(
                i18n_data.get("i18n_instance"),
                i18n_data.get("current_language", settings.DEFAULT_LANGUAGE),
            )
            await query.answer(ok=False, error_message=translator(error_key))
    if verification_failed:
        await session.rollback()


@router.message(F.successful_payment)
async def handle_successful_stars_payment(
    message: types.Message,
    settings: Settings,
    i18n_data: dict[str, Any],
    session: AsyncSession,
    stars_service: StarsService,
) -> None:
    payload = (
        message.successful_payment.invoice_payload if message and message.successful_payment else ""
    )
    try:
        parts = (payload or "").split(":")
        payment_db_id = int(parts[0])
        months = int(float(parts[1])) if len(parts) > 1 else 0
        sale_mode = parts[2] if len(parts) > 2 else "subscription"
    except Exception:
        return

    stars_amount = int(message.successful_payment.total_amount) if message.successful_payment else 0
    await stars_service.process_successful_payment(
        session=session,
        message=message,
        payment_db_id=payment_db_id,
        months=months,
        stars_amount=stars_amount,
        i18n_data=i18n_data,
        sale_mode=sale_mode,
    )


def create_service(ctx: ServiceFactoryContext) -> StarsService:
    return StarsService(
        ctx.bot,
        ctx.settings,
        ctx.i18n,
        ctx.subscription_service,
        ctx.referral_service,
    )


async def create_webapp_payment(ctx: WebAppPaymentContext) -> web.Response:
    if ctx.stars_price is None:
        return payment_unavailable()
    bot = app_required(ctx.request, "bot", Bot)
    payment_id: int | None = None
    try:
        amounts = payment_record_amounts(
            months=ctx.months,
            sale_mode=ctx.sale_mode,
            traffic_gb=ctx.traffic_gb,
            hwid_device_count=ctx.hwid_device_count,
        )
        payment = await create_webapp_payment_record(
            ctx,
            amount=float(ctx.stars_price),
            currency="XTR",
            status="pending_stars",
            provider="telegram_stars",
        )
        payment_id = int(payment.payment_id)
        payload_units = amounts.purchased_gb if amounts.traffic_sale else ctx.months
        payload = f"{payment_id}:{format_number_for_payload(payload_units)}:{ctx.sale_mode}"
        title = _invoice_title(ctx.description)
        prices = [LabeledPrice(label=ctx.description, amount=ctx.stars_price)]
        create_invoice_link = getattr(bot, "create_invoice_link", None)
        if callable(create_invoice_link):
            invoice_url = await create_invoice_link(
                title=title,
                description=ctx.description,
                payload=payload,
                # Required to be empty for Telegram Stars (XTR) per Telegram Bot API.
                provider_token="",
                currency="XTR",
                prices=prices,
            )
            if not invoice_url:
                raise RuntimeError("Telegram returned an empty Stars invoice link")
            return web.json_response(
                {
                    "ok": True,
                    "action": "open_invoice",
                    "payment_url": invoice_url,
                    "payment_id": payment_id,
                }
            )

        await bot.send_invoice(
            chat_id=ctx.user_id,
            title=title,
            description=ctx.description,
            payload=payload,
            provider_token="",
            currency="XTR",
            prices=prices,
        )
        return web.json_response(
            {
                "ok": True,
                "action": "invoice_sent",
                "payment_id": payment_id,
            }
        )
    except Exception:
        await ctx.session.rollback()
        if payment_id is not None:
            await _mark_stars_invoice_failed_creation(ctx.session, payment_id)
        logger.exception("Stars WebApp payment failed")
        return payment_failed("Failed to create invoice")


_PRESENTATION_MANIFEST = tuple(
    ProviderManifestField(
        key=key,
        type=type_,
        label=label,
        description=description,
        placeholder=placeholder,
        subsection="Telegram Stars",
        target="presentation",
        attr=attr,
    )
    for key, type_, label, description, placeholder, attr in (
        (
            "PAYMENT_STARS_WEBAPP_LABEL_RU",
            "string",
            "WebApp button text (RU)",
            "Custom Russian text shown in the Web App payment method button.",
            "",
            "WEBAPP_LABEL_RU",
        ),
        (
            "PAYMENT_STARS_WEBAPP_LABEL_EN",
            "string",
            "WebApp button text (EN)",
            "Custom English text shown in the Web App payment method button.",
            "",
            "WEBAPP_LABEL_EN",
        ),
        (
            "PAYMENT_STARS_WEBAPP_ICON",
            "icon",
            "WebApp button icon",
            "Lucide icon name rendered inside the Web App payment method button.",
            "Sparkles",
            "WEBAPP_ICON",
        ),
        (
            "PAYMENT_STARS_TELEGRAM_LABEL_RU",
            "string",
            "Telegram button text (RU)",
            "Custom Russian text shown in Telegram bot payment buttons.",
            "",
            "TELEGRAM_LABEL_RU",
        ),
        (
            "PAYMENT_STARS_TELEGRAM_LABEL_EN",
            "string",
            "Telegram button text (EN)",
            "Custom English text shown in Telegram bot payment buttons.",
            "",
            "TELEGRAM_LABEL_EN",
        ),
        (
            "PAYMENT_STARS_TELEGRAM_EMOJI",
            "string",
            "Telegram button emoji",
            "Emoji prepended to the Telegram bot payment button when customized.",
            "🌟",
            "TELEGRAM_EMOJI",
        ),
    )
)


SPEC = PaymentProviderSpec(
    id="stars",
    payment_group="stars",
    provider_key="telegram_stars",
    label="Telegram Stars",
    webapp_label="Telegram Stars",
    webapp_labels={"ru": "Telegram Stars", "en": "Telegram Stars"},
    webapp_icon="Sparkles",
    info_url="https://telegram.org/",
    logo_url="/provider-logos/telegram-stars.png",
    telegram_labels={"ru": "Telegram Stars", "en": "Telegram Stars"},
    pending_status="pending_stars",
    # Stars toggles stay on global Settings because stars_subscription_options
    # reads them together with STARS_PRICE_* fields.
    enabled=lambda settings: bool(settings.STARS_ENABLED),
    service_key="stars_service",
    callback_prefix="pay_stars",
    router=router,
    create_service=create_service,
    create_webapp_payment=create_webapp_payment,
    requires_configured_service=False,
    price_source="stars",
    emoji="⭐",
    telegram_emoji="⭐",
    presentation_class=StarsPresentation,
    manifest_fields=_PRESENTATION_MANIFEST,
    supported_currencies=("XTR",),
    currency_support_note="Telegram Stars use Telegram's XTR currency and separate Stars prices.",
)
