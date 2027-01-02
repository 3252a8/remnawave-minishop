import hashlib
import hmac
import json
import logging
from typing import TYPE_CHECKING, Any

from aiogram import Bot, F, Router, types
from aiohttp import web
from pydantic import Field, field_validator
from pydantic_settings import SettingsConfigDict
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import sessionmaker

from bot.middlewares.i18n import JsonI18n
from bot.services.checkout_promos import CheckoutPromoResult, checkout_promo_payment_fields
from bot.services.subscription_order_terms import freeze_subscription_terms
from bot.services.telegram_account import require_telegram_account_id
from config.subscription_periods import fixed_day_metadata

if TYPE_CHECKING:
    from bot.services.referral_service import ReferralService
    from bot.services.subscription_service_impl.core import SubscriptionService
else:
    ReferralService = object
    SubscriptionService = object

from bot.services.partner_checkout_balance import (
    PartnerCheckoutBalanceAllocation,
    PartnerCheckoutBalanceService,
)
from bot.services.partner_common import amount_to_minor
from config.settings import Settings
from config.tariffs_config import (
    default_currency_key_for_settings,
    default_payment_currency_code_for_settings,
)
from db.dal import payment_dal

from ..base import (
    BaseProviderService,
    PaymentProviderSpec,
    ProviderEnvConfig,
    ProviderManifestField,
    ProviderWebhookPayload,
    ServiceFactoryContext,
    WebAppPaymentContext,
    normalize_payment_currency_code,
    provider_env_file,
    provider_runtime_enabled,
)
from ..shared import (
    PaymentSuccessRequest,
    create_webapp_payment_record,
    describe_payment,
    finalize_successful_payment,
    finalize_webapp_link_payment,
    make_translator,
    mark_payment_failed_creation,
    notify_callback_parse_error,
    notify_service_unavailable,
    parse_payment_callback,
    payment_amount_and_currency_match,
    payment_failed,
    payment_record_amounts,
    payment_unavailable,
    payment_units_for_activation,
    quote_hwid_callback_parts,
    render_payment_link,
    sale_mode_base,
    sale_mode_is_traffic,
    sale_mode_tariff_key,
)
from ..shared.app_context import app_required
from ..shared.checkout_expiration import resolve_checkout_expiration
from .client import CryptoPayApiClient, CryptoPayApiError, CryptoPayInvoice, CryptoPayUpdate

logger = logging.getLogger(__name__)
_LOG = "cryptopay"
CRYPTOPAY_FIAT_CURRENCIES = (
    "USD",
    "EUR",
    "RUB",
    "BYN",
    "UAH",
    "GBP",
    "CNY",
    "KZT",
    "UZS",
    "GEL",
    "TRY",
    "AMD",
    "THB",
    "INR",
    "BRL",
    "IDR",
    "AZN",
    "AED",
    "PLN",
    "ILS",
)
CRYPTOPAY_CRYPTO_ASSETS = ("USDT", "TON", "BTC", "ETH", "LTC", "BNB", "TRX", "USDC")


def _cryptopay_supported_currencies(config: Any) -> tuple[str, ...]:
    currency_type = str(getattr(config, "CURRENCY_TYPE", "fiat") or "fiat").strip().lower()
    return CRYPTOPAY_CRYPTO_ASSETS if currency_type == "crypto" else CRYPTOPAY_FIAT_CURRENCIES


class CryptoPayConfig(ProviderEnvConfig):
    model_config = SettingsConfigDict(
        env_file=provider_env_file(),
        env_file_encoding="utf-8",
        env_prefix="CRYPTOPAY_",
        extra="ignore",
    )

    ENABLED: bool = Field(default=True)
    TOKEN: str | None = None
    NETWORK: str = Field(default="mainnet")
    CURRENCY_TYPE: str = Field(default="fiat")
    ASSET: str = Field(default="RUB")

    @field_validator("TOKEN", mode="before")
    @classmethod
    def _strip_optional(cls, v: Any) -> Any:
        if isinstance(v, str) and not v.strip():
            return None
        return v

    @property
    def webhook_path(self) -> str:
        return "/webhook/cryptopay"


class CryptoPayPresentation(ProviderEnvConfig):
    model_config = SettingsConfigDict(
        env_file=provider_env_file(),
        env_file_encoding="utf-8",
        env_prefix="PAYMENT_CRYPTOPAY_",
        extra="ignore",
    )

    WEBAPP_LABEL_RU: str | None = None
    WEBAPP_LABEL_EN: str | None = None
    WEBAPP_ICON: str | None = None
    TELEGRAM_LABEL_RU: str | None = None
    TELEGRAM_LABEL_EN: str | None = None
    TELEGRAM_EMOJI: str | None = None


class CryptoPayService(BaseProviderService):
    provider_key = "cryptopay"
    disabled_response_text = "cryptopay_disabled"

    def __init__(
        self,
        bot: Bot,
        settings: Settings,
        config: CryptoPayConfig,
        i18n: JsonI18n,
        async_session_factory: sessionmaker,
        subscription_service: SubscriptionService,
        referral_service: ReferralService,
    ) -> None:
        self.bot = bot
        self.settings = settings
        self.config = config
        self.i18n = i18n
        self.async_session_factory = async_session_factory
        self.subscription_service = subscription_service
        self.referral_service = referral_service
        self._client: CryptoPayApiClient | None = None
        self._client_token: str | None = None
        self._client_network: str | None = None
        self._invoice_lookup_authorization_blocked = False
        if not self.config.TOKEN:
            logger.warning("CryptoPay token not provided. CryptoPay disabled")

    @property
    def token(self) -> str | None:
        return self.config.TOKEN

    @property
    def configured(self) -> bool:
        return bool(provider_runtime_enabled(self.config) and self.config.TOKEN)

    @property
    def webhook_available(self) -> bool:
        return self.configured

    @property
    def client(self) -> CryptoPayApiClient | None:
        # Recreate the API client whenever the admin changes the token / network
        # at runtime — otherwise we'd keep talking to the old account.
        token = self.config.TOKEN
        network = self.config.NETWORK
        if not token:
            return None
        if self._client is None or token != self._client_token or network != self._client_network:
            client = CryptoPayApiClient(
                token=token,
                network=str(network),
                total_timeout=lambda: float(
                    getattr(self.settings, "PAYMENT_REQUEST_TIMEOUT_SECONDS", 20.0)
                ),
            )
            self._client = client
            self._client_token = token
            self._client_network = network
            self._invoice_lookup_authorization_blocked = False
        return self._client

    async def close(self) -> None:
        client = self._client
        self._client = None
        if client:
            try:
                await client.close()
                logger.info("CryptoPay HTTP client session closed.")
            except Exception as e:
                logger.warning("Failed to close CryptoPay client: %s", e)

    async def create_invoice(
        self,
        session: AsyncSession,
        user_id: int,
        months: float,
        amount: float,
        description: str,
        sale_mode: str = "subscription",
        url_kind: str = "bot",
        hwid_quote: dict[str, Any] | None = None,
        hwid_device_count: int | None = None,
        currency: str | None = None,
        entitlement_context_snapshot: str | None = None,
        checkout_promo: CheckoutPromoResult | None = None,
        checkout_total_amount: float | None = None,
        partner_balance_partner_id: int | None = None,
        partner_balance_amount_minor: int | None = None,
        partner_balance_currency_scale: int | None = None,
    ) -> str | None:
        client = self.client
        if not self.configured or not client:
            logger.error("CryptoPayService not configured")
            return None

        currency_code = normalize_payment_currency_code(currency or self.config.ASSET)
        currency_type = str(self.config.CURRENCY_TYPE or "fiat").strip().lower()
        supported = _cryptopay_supported_currencies(self.config)
        if currency_code not in supported:
            logger.error(
                "CryptoPay currency %s is not supported for currency_type=%s",
                currency_code,
                currency_type,
            )
            return None

        sale_base = sale_mode_base(sale_mode)
        if hwid_device_count is None and hwid_quote:
            hwid_device_count = hwid_quote.get("device_count")
        amounts = payment_record_amounts(
            months=months,
            sale_mode=sale_mode,
            hwid_device_count=hwid_device_count,
        )
        payment_record_data = {
            "subscription_terms_snapshot": freeze_subscription_terms(self.settings, sale_mode),
            "user_id": user_id,
            "amount": float(amount),
            "currency": currency_code,
            "status": "pending_cryptopay",
            "description": description,
            "subscription_duration_months": (int(months) if sale_base == "subscription" else None),
            "provider": "cryptopay",
            "sale_mode": sale_mode,
            "tariff_key": sale_mode_tariff_key(sale_mode),
            "purchased_gb": amounts.purchased_gb,
            "purchased_hwid_devices": amounts.purchased_hwid_devices,
            "hwid_valid_from": hwid_quote.get("valid_from") if hwid_quote else None,
            "hwid_valid_until": hwid_quote.get("valid_until") if hwid_quote else None,
            "hwid_pricing_period_days": hwid_quote.get("pricing_period_days")
            if hwid_quote
            else None,
            "hwid_pricing_period_months": (
                hwid_quote.get("pricing_period_months") if hwid_quote else None
            ),
            "hwid_proration_ratio": hwid_quote.get("proration_ratio") if hwid_quote else None,
            "hwid_full_price": hwid_quote.get("full_price") if hwid_quote else None,
            "hwid_traffic_bonus_bytes": (
                hwid_quote.get("traffic_bonus_bytes") if hwid_quote else None
            ),
            "entitlement_context_snapshot": entitlement_context_snapshot,
            "checkout_total_amount": checkout_total_amount,
            "partner_balance_amount_minor": partner_balance_amount_minor,
            "partner_balance_currency_scale": partner_balance_currency_scale,
        }
        payment_record_data.update(checkout_promo_payment_fields(checkout_promo))
        try:
            payment_record = await payment_dal.create_payment_record(
                session,
                payment_record_data,
            )
            if partner_balance_amount_minor:
                if (
                    checkout_total_amount is None
                    or partner_balance_partner_id is None
                    or partner_balance_currency_scale is None
                ):
                    raise ValueError("Incomplete partner balance allocation")
                await PartnerCheckoutBalanceService.reserve(
                    session,
                    payment_id=int(payment_record.payment_id),
                    allocation=PartnerCheckoutBalanceAllocation(
                        partner_id=partner_balance_partner_id,
                        currency=currency_code,
                        currency_scale=partner_balance_currency_scale,
                        checkout_total_minor=amount_to_minor(
                            checkout_total_amount,
                            scale=partner_balance_currency_scale,
                        ),
                        applied_minor=partner_balance_amount_minor,
                    ),
                )
            await session.commit()
        except Exception:
            await session.rollback()
            logger.exception("Failed to create cryptopay payment record for user %s.", user_id)
            return None

        payload = json.dumps(
            {
                "user_id": str(user_id),
                "subscription_months": str(months),
                **fixed_day_metadata(sale_mode),
                "payment_db_id": str(payment_record.payment_id),
                "sale_mode": sale_mode,
                "traffic_gb": str(months) if sale_mode_is_traffic(sale_mode) else None,
                "hwid_devices": amounts.purchased_hwid_devices,
            }
        )
        try:
            invoice = await client.create_invoice(
                amount=amount,
                currency_type=currency_type,
                fiat=currency_code if currency_type == "fiat" else None,
                asset=currency_code if currency_type == "crypto" else None,
                description=description,
                payload=payload,
            )
            invoice_url = (
                (
                    getattr(invoice, "web_app_invoice_url", None)
                    or getattr(invoice, "mini_app_invoice_url", None)
                    or invoice.bot_invoice_url
                )
                if url_kind == "web"
                else invoice.bot_invoice_url
            )
            if not invoice_url:
                raise ValueError("CryptoPay invoice response has no payment URL")
            try:
                await payment_dal.update_provider_payment_and_status(
                    session,
                    payment_record.payment_id,
                    str(invoice.invoice_id),
                    "pending_cryptopay",
                    provider_payment_url=str(invoice_url),
                    checkout_expires_at=resolve_checkout_expiration(
                        {"expiration_date": getattr(invoice, "expiration_date", None)}
                    ),
                )
                await session.commit()
            except Exception:
                await session.rollback()
                logger.exception(
                    "Failed to update cryptopay payment record %s.",
                    payment_record.payment_id,
                )
                try:
                    await payment_dal.update_payment_status_by_db_id(
                        session,
                        int(payment_record.payment_id),
                        "failed_creation",
                    )
                    await session.commit()
                except Exception:
                    await session.rollback()
                    logger.exception(
                        "Failed to release CryptoPay checkout %s after persistence error.",
                        payment_record.payment_id,
                    )
                return None
            return str(invoice_url)
        except Exception:
            logger.exception("CryptoPay invoice creation failed.")
            try:
                await payment_dal.update_payment_status_by_db_id(
                    session,
                    int(payment_record.payment_id),
                    "failed_creation",
                )
                await session.commit()
            except Exception:
                await session.rollback()
                logger.exception(
                    "Failed to release CryptoPay checkout %s after invoice creation error.",
                    payment_record.payment_id,
                )
            return None

    async def get_invoice(self, invoice_id: str) -> CryptoPayInvoice | None:
        client = self.client
        if not self.configured or client is None:
            return None
        if getattr(self, "_invoice_lookup_authorization_blocked", False):
            return None
        try:
            invoices = await client.get_invoices(invoice_ids=str(invoice_id))
        except CryptoPayApiError as exc:
            if exc.is_unauthorized:
                self._invoice_lookup_authorization_blocked = True
                logger.error(
                    "CryptoPay invoice reconciliation suspended: the API rejected the "
                    "configured credentials for network=%s. Update CRYPTOPAY_TOKEN or "
                    "CRYPTOPAY_NETWORK to resume polling.",
                    self.config.NETWORK,
                )
                return None
            logger.warning("CryptoPay invoice lookup failed for %s: %s", invoice_id, exc)
            return None
        except Exception:
            logger.exception("CryptoPay invoice lookup failed: invoice_id=%s", invoice_id)
            return None
        expected = str(invoice_id)
        return next(
            (invoice for invoice in invoices if str(invoice.invoice_id) == expected),
            None,
        )

    async def _invoice_paid_handler(
        self, update: CryptoPayUpdate, app: web.Application
    ) -> web.Response | None:
        from bot.app.web.context import (
            get_app_bot,
            get_app_i18n,
            get_app_required_referral_service,
            get_app_required_subscription_service,
            get_app_session_factory,
            get_app_settings,
        )

        invoice = update.payload
        if not invoice.payload:
            logger.warning("CryptoPay webhook without payload")
            return None
        try:
            meta = json.loads(invoice.payload)
            user_id = int(meta["user_id"])
            payment_db_id = int(meta["payment_db_id"])
            sale_mode = meta.get("sale_mode") or (
                "traffic" if self.settings.traffic_sale_mode else "subscription"
            )
        except Exception:
            logger.exception("Failed to parse CryptoPay payload.")
            return None

        async_session_factory: sessionmaker = get_app_session_factory(app)
        bot: Bot = get_app_bot(app)
        settings: Settings = get_app_settings(app)
        i18n: JsonI18n | None = get_app_i18n(app)
        subscription_service: SubscriptionService = get_app_required_subscription_service(app)
        referral_service: ReferralService = get_app_required_referral_service(app)

        async with async_session_factory() as session:
            payment = await payment_dal.get_payment_by_db_id(session, payment_db_id)
            if not payment:
                logger.error("CryptoPay webhook: payment %s not found.", payment_db_id)
                return None
            if str(getattr(payment, "provider", None) or "").strip().lower() != "cryptopay":
                logger.error(
                    "CryptoPay webhook: payment %s belongs to provider %s, not cryptopay.",
                    payment_db_id,
                    getattr(payment, "provider", None),
                )
                return None
            if payment.status in {"succeeded", "refunded", "reversed", "activation_failed"}:
                logger.info("CryptoPay webhook: payment %s already processed.", payment_db_id)
                return None
            if payment.user_id != user_id:
                logger.error(
                    "CryptoPay webhook: payment %s belongs to user %s, not metadata user %s.",
                    payment_db_id,
                    payment.user_id,
                    user_id,
                )
                return None
            stored_provider_id = str(getattr(payment, "provider_payment_id", None) or "").strip()
            invoice_id = str(invoice.invoice_id)
            if stored_provider_id and stored_provider_id != invoice_id:
                logger.error(
                    "CryptoPay webhook: payment %s is bound to invoice %s, not %s.",
                    payment_db_id,
                    stored_provider_id,
                    invoice_id,
                )
                return None

            currency_type = (
                str(getattr(invoice, "currency_type", None) or "").strip().lower()
                or str(self.config.CURRENCY_TYPE or "").strip().lower()
                or "fiat"
            )
            invoice_currency = (
                invoice.asset
                if currency_type == "crypto"
                else invoice.fiat
                if currency_type == "fiat"
                else None
            )
            if not payment_amount_and_currency_match(
                expected_amount=payment.amount,
                expected_currency=payment.currency,
                received_amount=invoice.amount,
                received_currency=invoice_currency,
                # CryptoPay receives the amount exactly as it was sent to
                # createInvoice; unlike fiat-only rails, it is not normalized
                # to cents before the invoice is created.
                places=None,
                allow_overpayment=True,
            ):
                logger.error(
                    "CryptoPay webhook: payment details mismatch for payment %s "
                    "(expected=%s %s, received=%s %s, currency_type=%s)",
                    payment_db_id,
                    payment.amount,
                    payment.currency,
                    invoice.amount,
                    invoice_currency,
                    currency_type,
                )
                return None

            try:
                payment = await payment_dal.claim_payment_finalization(
                    session,
                    payment_db_id,
                    provider_payment_id=str(invoice.invoice_id),
                )
                if payment is None:
                    return None
            except Exception:
                await session.rollback()
                logger.exception(
                    "Failed to mark CryptoPay invoice %s as succeeded.",
                    payment_db_id,
                )
                return web.Response(status=500, text="processing_error")

            resolved_sale_mode = getattr(payment, "sale_mode", None) or sale_mode
            payment_units = payment_units_for_activation(payment, resolved_sale_mode)
            outcome = await finalize_successful_payment(
                PaymentSuccessRequest(
                    bot=bot,
                    settings=settings,
                    i18n=i18n,
                    session=session,
                    subscription_service=subscription_service,
                    referral_service=referral_service,
                    payment=payment,
                    user_id=payment.user_id,
                    amount=float(payment.amount),
                    currency=payment.currency,
                    sale_mode=resolved_sale_mode,
                    months=payment_units,
                    traffic_amount=float(payment_units),
                    provider_subscription="cryptopay",
                    provider_notification="crypto_pay",
                    log_prefix="CryptoPay webhook",
                )
            )
            if outcome is None:
                # A rejected entitlement is recorded separately after rollback.
                # Re-delivery must not claim that terminal decision again.
                current = await payment_dal.get_payment_by_db_id(session, payment_db_id, fresh=True)
                if current is None or current.status not in {
                    "activation_failed",
                    "succeeded",
                    "refunded",
                    "reversed",
                    "pending_review",
                }:
                    return web.Response(status=500, text="processing_error")
            return None

    def _validate_webhook_signature(self, raw_body: bytes, signature: str) -> bool:
        if not self.token:
            return False

        expected_signature = hmac.new(
            hashlib.sha256(self.token.encode("utf-8")).digest(),
            raw_body,
            hashlib.sha256,
        ).hexdigest()
        if not hmac.compare_digest(expected_signature, signature or ""):
            logger.error("CryptoPay signature mismatch")
            return False
        return True

    async def parse_payload(self, request: web.Request) -> ProviderWebhookPayload:
        raw_body = await request.read()
        signature = request.headers.get("crypto-pay-api-signature", "")
        return ProviderWebhookPayload(raw_body=raw_body, signature=signature)

    def verify_signature(self, payload: ProviderWebhookPayload) -> bool:
        return self._validate_webhook_signature(payload.raw_body, payload.signature)

    async def handle_verified_webhook(
        self,
        request: web.Request,
        payload: ProviderWebhookPayload,
    ) -> web.Response:
        if not self.configured:
            return web.Response(status=503, text=self.disabled_response_text)
        try:
            update = CryptoPayUpdate.from_raw(payload.raw_body)
        except ValueError:
            logger.exception("CryptoPay webhook: failed to parse update.")
            return web.Response(status=400, text="bad_request")
        if update.update_type != "invoice_paid":
            logger.info("CryptoPay webhook: ignored update type %s.", update.update_type)
            return web.Response(text="Status OK!")
        response = await self._invoice_paid_handler(update, request.app)
        if isinstance(response, web.Response):
            return response
        return web.Response(text="Status OK!")


async def cryptopay_webhook_route(request: web.Request) -> web.Response:
    service: CryptoPayService = app_required(request, "cryptopay_service", CryptoPayService)
    return await service.webhook_route(request)


router = Router(name="user_subscription_payments_crypto_router")


@router.callback_query(F.data.startswith("pay_crypto:"))
async def pay_crypto_callback_handler(
    callback: types.CallbackQuery,
    settings: Settings,
    i18n_data: dict[str, Any],
    session: AsyncSession,
    cryptopay_service: CryptoPayService,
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

    if not cryptopay_service or not getattr(cryptopay_service, "configured", False):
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
        subscription_service=cryptopay_service.subscription_service,
        currency=default_currency_key_for_settings(settings),
        settings=settings,
        provider_spec=SPEC,
    )
    if not parts:
        await notify_callback_parse_error(callback, translator)
        return

    payment_description = describe_payment(translator, parts)
    invoice_url = await cryptopay_service.create_invoice(
        session=session,
        user_id=account_user_id,
        months=parts.months,
        amount=parts.price,
        description=payment_description,
        sale_mode=parts.sale_mode,
        hwid_quote=hwid_quote,
        currency=default_payment_currency_code_for_settings(settings),
        entitlement_context_snapshot=parts.entitlement_context_snapshot,
        checkout_promo=getattr(parts, "checkout_promo", None),
    )

    if invoice_url:
        await render_payment_link(
            callback,
            translator=translator,
            current_lang=current_lang,
            i18n=i18n,
            parts=parts,
            payment_url=invoice_url,
            log_prefix=_LOG,
        )
        return

    from ..shared import safe_callback_answer

    await safe_callback_answer(callback, translator("error_payment_gateway"), show_alert=True)


def create_service(ctx: ServiceFactoryContext) -> CryptoPayService:
    bundle = ctx.config_for("cryptopay_service")
    config = (
        bundle.config
        if bundle and isinstance(bundle.config, CryptoPayConfig)
        else CryptoPayConfig()
    )
    return CryptoPayService(
        bot=ctx.bot,
        settings=ctx.settings,
        config=config,
        i18n=ctx.i18n,
        async_session_factory=ctx.async_session_factory,
        subscription_service=ctx.subscription_service,
        referral_service=ctx.referral_service,
    )


async def create_webapp_payment(ctx: WebAppPaymentContext) -> web.Response:
    service: CryptoPayService = app_required(ctx.request, "cryptopay_service", CryptoPayService)
    if not service or not service.configured or (client := service.client) is None:
        return payment_unavailable()

    currency_code = normalize_payment_currency_code(ctx.currency or service.config.ASSET)
    currency_type = str(service.config.CURRENCY_TYPE or "fiat").strip().lower()
    if currency_code not in _cryptopay_supported_currencies(service.config):
        logger.error(
            "CryptoPay currency %s is not supported for currency_type=%s",
            currency_code,
            currency_type,
        )
        return payment_failed()

    payment = None
    invoice: CryptoPayInvoice | None = None
    provider_response: Any = None
    api_success = False
    try:
        amounts = payment_record_amounts(
            months=ctx.months,
            sale_mode=ctx.sale_mode,
            traffic_gb=ctx.traffic_gb,
            hwid_device_count=ctx.hwid_device_count,
        )
        payment = await create_webapp_payment_record(
            ctx,
            amount=ctx.price,
            currency=currency_code,
            status="pending_cryptopay",
            provider="cryptopay",
        )
        traffic_units = ctx.traffic_gb if ctx.traffic_gb is not None else ctx.months
        payload = json.dumps(
            {
                "user_id": str(ctx.user_id),
                "subscription_months": str(ctx.months),
                **fixed_day_metadata(ctx.sale_mode),
                "payment_db_id": str(payment.payment_id),
                "sale_mode": ctx.sale_mode,
                "traffic_gb": str(traffic_units) if sale_mode_is_traffic(ctx.sale_mode) else None,
                "hwid_devices": amounts.purchased_hwid_devices,
            }
        )
        try:
            invoice = await client.create_invoice(
                amount=ctx.price,
                currency_type=currency_type,
                fiat=currency_code if currency_type == "fiat" else None,
                asset=currency_code if currency_type == "crypto" else None,
                description=ctx.description,
                payload=payload,
            )
            api_success, provider_response = True, invoice
        except CryptoPayApiError as exc:
            logger.warning("CryptoPay WebApp invoice rejected for %s: %s", payment.payment_id, exc)
            provider_response = {
                "status": exc.status_code,
                "error": exc.error_name or exc.error_code or str(exc),
            }
    except Exception:
        await ctx.session.rollback()
        if payment is not None:
            try:
                await mark_payment_failed_creation(
                    ctx.session, int(payment.payment_id), failure_kind="local_creation_exception"
                )
            except Exception:
                await ctx.session.rollback()
                logger.exception(
                    "CryptoPay failed to release checkout after error for payment %s",
                    payment.payment_id,
                )
        logger.exception("CryptoPay WebApp payment failed")
        return payment_failed()

    raw_url = (
        getattr(invoice, "web_app_invoice_url", None)
        or getattr(invoice, "mini_app_invoice_url", None)
        or getattr(invoice, "bot_invoice_url", None)
    )
    raw_id = getattr(invoice, "invoice_id", None) if invoice is not None else None
    return await finalize_webapp_link_payment(
        session=ctx.session,
        payment=payment,
        api_success=api_success,
        payment_url=str(raw_url) if raw_url else None,
        provider_payment_id=str(raw_id) if raw_id is not None and str(raw_id).strip() else None,
        provider_response=provider_response,
        checkout_expires_at=(
            resolve_checkout_expiration(
                {"expiration_date": getattr(invoice, "expiration_date", None)}
            )
            if invoice is not None
            else None
        ),
        new_status="pending_cryptopay",
        log_prefix="CryptoPay",
    )


_PRESENTATION_MANIFEST = tuple(
    ProviderManifestField(
        key=key,
        type=type_,
        label=label,
        description=description,
        placeholder=placeholder,
        subsection="CryptoPay",
        target="presentation",
        attr=attr,
    )
    for key, type_, label, description, placeholder, attr in (
        (
            "PAYMENT_CRYPTOPAY_WEBAPP_LABEL_RU",
            "string",
            "WebApp button text (RU)",
            "Custom Russian text shown in the Web App payment method button.",
            "",
            "WEBAPP_LABEL_RU",
        ),
        (
            "PAYMENT_CRYPTOPAY_WEBAPP_LABEL_EN",
            "string",
            "WebApp button text (EN)",
            "Custom English text shown in the Web App payment method button.",
            "",
            "WEBAPP_LABEL_EN",
        ),
        (
            "PAYMENT_CRYPTOPAY_WEBAPP_ICON",
            "icon",
            "WebApp button icon",
            "Lucide icon name rendered inside the Web App payment method button.",
            "Bitcoin",
            "WEBAPP_ICON",
        ),
        (
            "PAYMENT_CRYPTOPAY_TELEGRAM_LABEL_RU",
            "string",
            "Telegram button text (RU)",
            "Custom Russian text shown in Telegram bot payment buttons.",
            "",
            "TELEGRAM_LABEL_RU",
        ),
        (
            "PAYMENT_CRYPTOPAY_TELEGRAM_LABEL_EN",
            "string",
            "Telegram button text (EN)",
            "Custom English text shown in Telegram bot payment buttons.",
            "",
            "TELEGRAM_LABEL_EN",
        ),
        (
            "PAYMENT_CRYPTOPAY_TELEGRAM_EMOJI",
            "string",
            "Telegram button emoji",
            "Emoji prepended to the Telegram bot payment button when customized.",
            "₿",
            "TELEGRAM_EMOJI",
        ),
    )
)

_CONFIG_MANIFEST = (
    ProviderManifestField(
        "CRYPTOPAY_ENABLED", "bool", "Enabled", subsection="CryptoPay", attr="ENABLED"
    ),
    ProviderManifestField(
        "CRYPTOPAY_TOKEN", "string", "Token", subsection="CryptoPay", secret=True, attr="TOKEN"
    ),
    ProviderManifestField(
        "CRYPTOPAY_NETWORK",
        "string",
        "Network",
        placeholder="mainnet",
        subsection="CryptoPay",
        attr="NETWORK",
    ),
    ProviderManifestField(
        "CRYPTOPAY_CURRENCY_TYPE",
        "string",
        "Currency type",
        description="fiat or crypto.",
        placeholder="fiat",
        subsection="CryptoPay",
        attr="CURRENCY_TYPE",
    ),
    ProviderManifestField(
        "CRYPTOPAY_ASSET",
        "string",
        "Asset",
        placeholder="RUB",
        subsection="CryptoPay",
        attr="ASSET",
    ),
)


SPEC = PaymentProviderSpec(
    id="cryptopay",
    payment_group="crypto",
    provider_key="cryptopay",
    label="CryptoPay",
    webapp_label="CryptoPay",
    webapp_labels={"ru": "CryptoPay", "en": "CryptoPay"},
    webapp_icon="Bitcoin",
    logo_url="/provider-logos/cryptopay.png",
    telegram_labels={"ru": "CryptoBot", "en": "CryptoBot"},
    pending_status="pending_cryptopay",
    enabled=lambda config: bool(getattr(config, "ENABLED", False)),
    service_key="cryptopay_service",
    callback_prefix="pay_crypto",
    router=router,
    create_service=create_service,
    webhook_path=lambda source: "/webhook/cryptopay",
    webhook_route=cryptopay_webhook_route,
    create_webapp_payment=create_webapp_payment,
    emoji="₿",
    telegram_emoji="₿",
    config_class=CryptoPayConfig,
    presentation_class=CryptoPayPresentation,
    manifest_fields=_CONFIG_MANIFEST + _PRESENTATION_MANIFEST,
    supported_currencies_resolver=_cryptopay_supported_currencies,
    currency_support_note=(
        "Crypto Pay supports different sets for fiat invoices and crypto invoices; "
        "CURRENCY_TYPE selects which set is active."
    ),
    info_url="https://crypt.bot/",
    currency_support_url="https://help.crypt.bot/crypto-pay-api/",
)
