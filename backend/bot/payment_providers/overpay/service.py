from __future__ import annotations

import base64
import binascii
import json
import logging
from collections.abc import Mapping
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any
from urllib.parse import quote

from aiogram import Bot, F, Router, types
from aiohttp import web
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import sessionmaker

from bot.middlewares.i18n import JsonI18n
from config.settings import Settings
from db.dal import payment_dal, user_billing_dal

from ..base import (
    PaymentProviderSpec,
    ServiceFactoryContext,
    WebAppPaymentContext,
    normalize_payment_currency_code,
    provider_runtime_enabled,
)
from ..shared import (
    CreatePaymentRequest,
    HttpClientMixin,
    LinkPaymentDescriptor,
    PaymentSuccessRequest,
    RecurringChargeContext,
    RecurringChargeResult,
    check_webhook_source_ip,
    complete_durable_recurring_charge,
    constant_time_compare,
    fail_durable_recurring_charge,
    finalize_successful_payment,
    first_value,
    lookup_payment_by_order_or_provider_id,
    notify_user_payment_failed,
    payment_units_for_activation,
    post_json_request,
    prepare_durable_recurring_charge,
    run_callback_payment,
    run_reuse_webapp_payment,
    run_webapp_payment,
    safe_callback_answer,
)
from ..shared.app_context import app_required
from .config import (
    OVERPAY_SUPPORTED_CURRENCIES,
    OverpayConfig,
    OverpayPresentation,
    overpay_amount_to_minor_units,
)
from .manifest import _CONFIG_MANIFEST, _PRESENTATION_MANIFEST

logger = logging.getLogger(__name__)

if TYPE_CHECKING:
    from bot.services.referral_service import ReferralService
    from bot.services.subscription_service_impl.core import SubscriptionService
else:
    ReferralService = object
    SubscriptionService = object

_LOG = "overpay"

# Overpay / BeGateway transaction and checkout status strings.
_SUCCESS_STATUSES = {"successful", "success"}
_FAILED_STATUSES = {"failed", "declined", "error", "expired", "canceled", "cancelled"}
_PENDING_STATUSES = {"incomplete", "pending", "processing"}
_RETRYABLE_HTTP_STATUSES = {408, 429}
_LOCAL_REJECTION_MESSAGES = {"service_not_configured", "unsupported_currency", "invalid_amount"}
_REVERSAL_TYPES = {"refund", "void", "chargeback"}


def _nested(source: Mapping[str, Any] | None, *path: str) -> Any:
    current: Any = source
    for key in path:
        if not isinstance(current, Mapping):
            return None
        current = current.get(key)
    return current


def _checkout_success(status: int, data: Any) -> bool:
    if status not in (200, 201):
        return False
    return bool(_nested(data, "checkout", "redirect_url"))


def _transaction_response_ok(status: int, data: Any) -> bool:
    return status in (200, 201) and isinstance((data or {}).get("transaction"), dict)


def _parse_http_status(value: Any) -> int | None:
    if isinstance(value, bool) or value is None:
        return None
    text = str(value).strip()
    return int(text) if text.isdigit() and 100 <= int(text) <= 599 else None


def _parse_iso_timestamp(value: Any) -> float | None:
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        parsed = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    return (parsed.replace(tzinfo=UTC) if parsed.tzinfo is None else parsed).timestamp()


def _select_tracking_transaction(
    transactions: list[Any], payment_db_id: int
) -> dict[str, Any] | None:
    expected = str(payment_db_id)
    payments: list[tuple[int, dict[str, Any]]] = []
    for idx, item in enumerate(transactions):
        if not isinstance(item, dict) or str(item.get("tracking_id") or "").strip() != expected:
            continue
        tx_type = str(item.get("type") or "").strip().lower()
        tx_status = str(item.get("status") or "").strip().lower()
        if tx_type in _REVERSAL_TYPES and tx_status in _SUCCESS_STATUSES:
            return None
        if not tx_type or tx_type == "payment":
            payments.append((idx, item))
    for statuses, ts_fields in (
        (_SUCCESS_STATUSES, ("paid_at", "created_at", "updated_at")),
        (_PENDING_STATUSES, ("created_at", "updated_at")),
        (_FAILED_STATUSES, ("created_at", "updated_at")),
    ):
        bucket = [e for e in payments if str(e[1].get("status") or "").strip().lower() in statuses]
        if bucket:
            return max(
                bucket,
                key=lambda e: next(
                    (
                        (1, ts, e[0])
                        for f in ts_fields
                        if (ts := _parse_iso_timestamp(e[1].get(f))) is not None
                    ),
                    (0, 0.0, e[0]),
                ),
            )[1]
    return None


class OverpayService(HttpClientMixin):
    """Client for the Overpay checkout (payment token) and gateway APIs.

    Outgoing requests authenticate with HTTP Basic auth: the Shop ID is the
    username and the Secret Key is the password. The hosted checkout returns a
    ``redirect_url`` the user is sent to. Notifications arrive as JSON POSTs
    authenticated with the same HTTP Basic credentials; saved-card auto-renew
    charges reuse the ``credit_card.token`` returned for recurring contracts.
    """

    def __init__(
        self,
        *,
        bot: Bot,
        settings: Settings,
        config: OverpayConfig,
        i18n: JsonI18n,
        async_session_factory: sessionmaker,
        subscription_service: SubscriptionService,
        referral_service: ReferralService,
        default_return_url: str,
    ) -> None:
        self.bot = bot
        self.settings = settings
        self.config = config
        self.i18n = i18n
        self.async_session_factory = async_session_factory
        self.subscription_service = subscription_service
        self.referral_service = referral_service
        self._default_return_url = default_return_url

        self._init_http_client(total_timeout=lambda: self.settings.PAYMENT_REQUEST_TIMEOUT_SECONDS)
        if not self.configured:
            logger.warning(
                "OverpayService initialized but not fully configured. Payments disabled."
            )

    @property
    def configured(self) -> bool:
        return bool(provider_runtime_enabled(self.config) and self.shop_id and self.secret_key)

    @property
    def checkout_base_url(self) -> str:
        return (self.config.CHECKOUT_URL or "https://checkout.overpay.io").rstrip("/")

    @property
    def gateway_base_url(self) -> str:
        return (self.config.GATEWAY_URL or "https://gateway.overpay.io").rstrip("/")

    @property
    def shop_id(self) -> str:
        return (self.config.SHOP_ID or "").strip()

    @property
    def secret_key(self) -> str:
        return (self.config.SECRET_KEY or "").strip()

    @property
    def return_url(self) -> str:
        return self.config.RETURN_URL or f"https://t.me/{self._default_return_url}"

    @property
    def recurring_active(self) -> bool:
        """Saved-token charges are available only when explicitly enabled."""
        return bool(self.configured and self.config.RECURRING_ENABLED)

    def _basic_auth_token(self) -> str:
        return base64.b64encode(f"{self.shop_id}:{self.secret_key}".encode()).decode("ascii")

    def _auth_headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Basic {self._basic_auth_token()}",
            "Content-Type": "application/json",
            "Accept": "application/json",
            "X-API-Version": "2",
        }

    def _notification_url(self) -> str | None:
        return self.config.full_webhook_url(getattr(self.settings, "WEBHOOK_BASE_URL", None))

    def _checkout_settings(self, language: str | None) -> dict[str, Any]:
        settings_block: dict[str, Any] = {}
        notification_url = self._notification_url()
        if notification_url:
            settings_block["notification_url"] = notification_url
        if self.config.SUCCESS_URL or self.return_url:
            settings_block["success_url"] = self.config.SUCCESS_URL or self.return_url
        if self.config.DECLINE_URL:
            settings_block["decline_url"] = self.config.DECLINE_URL
        if self.config.FAIL_URL:
            settings_block["fail_url"] = self.config.FAIL_URL
        if self.config.RETURN_URL or self.return_url:
            settings_block["return_url"] = self.config.RETURN_URL or self.return_url
        resolved_language = self.config.LANGUAGE or (
            str(language).strip().lower().split("-", 1)[0].split("_", 1)[0] if language else None
        )
        if resolved_language:
            settings_block["language"] = resolved_language
        return settings_block

    async def create_checkout(
        self,
        *,
        payment_db_id: int,
        amount: float,
        currency: str | None,
        description: str,
        language: str | None = None,
    ) -> tuple[bool, dict[str, Any]]:
        if not self.configured:
            logger.error("OverpayService is not configured. Cannot create checkout.")
            return False, {"message": "service_not_configured"}

        currency_code = normalize_payment_currency_code(
            currency or self.settings.DEFAULT_CURRENCY_SYMBOL or "RUB"
        )
        if currency_code not in OVERPAY_SUPPORTED_CURRENCIES:
            return False, {
                "message": "unsupported_currency",
                "currency": currency_code,
                "supported_currencies": list(OVERPAY_SUPPORTED_CURRENCIES),
            }
        try:
            minor_amount = overpay_amount_to_minor_units(amount, currency_code)
        except ValueError as exc:
            return False, {"message": str(exc)}

        checkout: dict[str, Any] = {
            "transaction_type": "payment",
            "test": bool(self.config.TEST_MODE),
            "order": {
                "amount": minor_amount,
                "currency": currency_code,
                "description": (description or "Payment")[:255],
                "tracking_id": str(payment_db_id),
            },
        }
        settings_block = self._checkout_settings(language)
        if settings_block:
            checkout["settings"] = settings_block
        if self.recurring_active:
            checkout["additional_data"] = {"contract": ["recurring"]}

        session = await self._get_session()
        success, data = await post_json_request(
            session,
            f"{self.checkout_base_url}/ctp/api/checkouts",
            body={"checkout": checkout},
            headers=self._auth_headers(),
            log_prefix="Overpay create_checkout",
            is_success=_checkout_success,
        )
        if not success:
            return False, data
        inner = data.get("checkout")
        return True, inner if isinstance(inner, dict) else data

    async def charge_token(
        self,
        *,
        payment_db_id: int,
        token: str,
        amount: float,
        currency: str | None,
        description: str,
        customer_email: str | None = None,
        request_id: str | None = None,
    ) -> tuple[bool, dict[str, Any]]:
        if not self.configured:
            logger.error("OverpayService is not configured. Cannot charge token.")
            return False, {"message": "service_not_configured"}

        currency_code = normalize_payment_currency_code(
            currency or self.settings.DEFAULT_CURRENCY_SYMBOL or "RUB"
        )
        if currency_code not in OVERPAY_SUPPORTED_CURRENCIES:
            return False, {
                "message": "unsupported_currency",
                "currency": currency_code,
                "supported_currencies": list(OVERPAY_SUPPORTED_CURRENCIES),
            }
        try:
            minor_amount = overpay_amount_to_minor_units(amount, currency_code)
        except ValueError as exc:
            return False, {"message": str(exc)}

        request_body: dict[str, Any] = {
            "amount": minor_amount,
            "currency": currency_code,
            "description": (description or "Payment")[:255],
            "tracking_id": str(payment_db_id),
            "test": bool(self.config.TEST_MODE),
            "credit_card": {"token": token},
            "additional_data": {"contract": ["recurring"]},
        }
        notification_url = self._notification_url()
        if notification_url:
            request_body["notification_url"] = notification_url
        if customer_email:
            request_body["customer"] = {"email": customer_email}

        session = await self._get_session()
        headers = self._auth_headers()
        if request_id:
            headers["RequestID"] = str(request_id)
        success, data = await post_json_request(
            session,
            f"{self.gateway_base_url}/transactions/payments",
            body={"request": request_body},
            headers=headers,
            log_prefix="Overpay token charge",
            is_success=_transaction_response_ok,
        )
        if not success:
            return False, data
        transaction = data.get("transaction")
        return True, transaction if isinstance(transaction, dict) else data

    async def get_transaction_by_tracking_id(
        self,
        payment_db_id: int,
    ) -> tuple[bool, dict[str, Any]]:
        """Read the latest transaction for a durable merchant tracking id."""
        if not self.configured:
            return False, {"message": "service_not_configured"}
        session = await self._get_session()
        try:
            async with session.get(
                f"{self.gateway_base_url}/v2/transactions/tracking_id/"
                f"{quote(str(payment_db_id), safe='')}",
                headers=self._auth_headers(),
            ) as response:
                response_text = await response.text()
                data = json.loads(response_text) if response_text else {}
                if response.status != 200 or not isinstance(data, dict):
                    return False, {"status": response.status, "message": data}
        except Exception as exc:
            logger.exception("Overpay transaction lookup failed")
            return False, {"message": str(exc)}
        transaction = data.get("transaction")
        if isinstance(transaction, dict):
            tx_type = str(transaction.get("type") or "").strip().lower()
            if tx_type and tx_type != "payment":
                return False, data
            return True, transaction
        transactions = data.get("transactions")
        if isinstance(transactions, list):
            selected = _select_tracking_transaction(transactions, payment_db_id)
            if selected is not None:
                return True, selected
        return False, data

    async def charge_saved_payment_method(
        self, context: RecurringChargeContext
    ) -> RecurringChargeResult:
        """Charge a stored Overpay card token for auto-renew."""
        if not self.recurring_active:
            return RecurringChargeResult.failed("recurring_inactive")
        token = str(getattr(context.saved_method, "provider_payment_method_id", "") or "").strip()
        if not token:
            return RecurringChargeResult.failed("missing_saved_method")

        max_replays = max(0, int(getattr(self.settings, "AUTO_RENEW_MAX_TRANSPORT_REPLAYS", 4)))
        preparation = await prepare_durable_recurring_charge(
            context,
            provider="overpay",
            saved_method_id=token,
            pending_status="pending_overpay",
            max_transport_replays=max_replays,
            lease_seconds=int(self.settings.PAYMENT_REQUEST_TIMEOUT_SECONDS) + 30,
        )
        if preparation.result is not None:
            return preparation.result
        dispatch = preparation.dispatch
        if dispatch is None:
            return RecurringChargeResult.failed("local_dispatch_missing")

        try:
            success, transaction = await self.charge_token(
                payment_db_id=dispatch.payment_id,
                token=token,
                amount=float(context.amount),
                currency=context.currency,
                description=context.description,
                request_id=dispatch.request_id,
            )
        except Exception as exc:
            logger.exception("Overpay auto-renew token charge crashed")
            return await fail_durable_recurring_charge(
                context,
                dispatch,
                message=str(exc),
                uncertain=True,
                retry_enabled=bool(getattr(self.settings, "AUTO_RENEW_RETRY_ENABLED", False)),
                max_transport_replays=max_replays,
            )

        retry_enabled = bool(getattr(self.settings, "AUTO_RENEW_RETRY_ENABLED", False))
        if success:
            provider_payment_id = first_value(transaction, "uid", "id")
            status = str(first_value(transaction, "status") or "").lower() or None
            charge_declined = status in _FAILED_STATUSES
            if provider_payment_id and not charge_declined:
                return await complete_durable_recurring_charge(
                    context,
                    dispatch,
                    provider_payment_id=str(provider_payment_id),
                    pending_status="pending_overpay",
                    provider_status=status,
                )
            http_status: int | None = None
            uncertain = not charge_declined
            provider_code = status
            message = first_value(transaction, "message") or str(transaction)
        else:
            http_status = _parse_http_status(transaction.get("status"))
            raw_payload = transaction.get("message")
            payload = raw_payload if isinstance(raw_payload, dict) else {}
            raw_inner_tx = payload.get("transaction")
            inner_tx = raw_inner_tx if isinstance(raw_inner_tx, dict) else {}
            tx_status = str(first_value(inner_tx, "status") or "").lower() or None
            charge_declined = tx_status in _FAILED_STATUSES
            local_rejection = transaction.get("source") == "local_outbound_policy" or (
                isinstance(raw_payload, str) and raw_payload in _LOCAL_REJECTION_MESSAGES
            )
            uncertain = (
                not local_rejection
                and not charge_declined
                and (
                    http_status is None
                    or http_status in _RETRYABLE_HTTP_STATUSES
                    or http_status >= 500
                    or (http_status in {200, 201} and raw_payload == "invalid_json")
                )
            )
            provider_code = tx_status or first_value(payload, "code", "error_code")
            message = (
                first_value(inner_tx, "message")
                or first_value(payload, "message", "error")
                or (raw_payload if isinstance(raw_payload, str) and raw_payload else None)
                or str(transaction)
            )
        return await fail_durable_recurring_charge(
            context,
            dispatch,
            message=message,
            uncertain=uncertain,
            retry_enabled=retry_enabled,
            max_transport_replays=max_replays,
            http_status=http_status,
            provider_code=provider_code,
        )

    async def try_reuse_pending_payment(self, payment: Any) -> str | None:
        """Return the existing checkout URL when the local payment is still pending.

        A paid checkout would already have flipped the payment to ``succeeded``
        via the webhook (so it would not be selected as a reusable pending
        record). Reusing the stored link avoids spawning a duplicate checkout on
        re-clicks.
        """
        payment_url = str(getattr(payment, "provider_payment_url", None) or "").strip()
        return payment_url or None

    def verify_webhook_auth(self, request: web.Request) -> bool:
        """Verify the HTTP Basic credentials Overpay sends with every webhook."""
        header = str(request.headers.get("Authorization") or "").strip()
        scheme, _, value = header.partition(" ")
        if scheme.lower() != "basic" or not value.strip():
            logger.warning("Overpay webhook: missing or non-Basic Authorization header.")
            return False
        if not self.secret_key:
            logger.error("Overpay webhook: no secret key configured.")
            return False
        try:
            decoded = base64.b64decode(value.strip(), validate=True).decode("utf-8")
        except (binascii.Error, ValueError, UnicodeDecodeError):
            logger.warning("Overpay webhook: malformed Basic Authorization header.")
            return False
        expected = f"{self.shop_id}:{self.secret_key}"
        return constant_time_compare(decoded, expected)

    def _amount_matches_payment(self, webhook_amount: Any, payment: Any) -> bool:
        if webhook_amount is None or str(webhook_amount).strip() == "":
            return False
        try:
            expected_minor = overpay_amount_to_minor_units(payment.amount, payment.currency)
        except ValueError:
            return False
        try:
            received_minor = int(str(webhook_amount).strip())
        except (TypeError, ValueError):
            return False
        return received_minor >= expected_minor

    def _currency_matches_payment(self, webhook_currency: Any, payment: Any) -> bool:
        if webhook_currency is None or str(webhook_currency).strip() == "":
            return False
        expected_currency = normalize_payment_currency_code(payment.currency, default="")
        received_currency = normalize_payment_currency_code(webhook_currency, default="")
        return bool(expected_currency and expected_currency == received_currency)

    async def _persist_recurring_payment_method(
        self,
        session: AsyncSession,
        *,
        payment: Any,
        credit_card: Mapping[str, Any] | None,
    ) -> None:
        if not self.recurring_active or not credit_card:
            return
        token = str(credit_card.get("token") or "").strip()
        if not token:
            return
        user_id = getattr(payment, "user_id", None)
        if user_id is None:
            return
        card_last4 = first_value(credit_card, "last_4", "last_4d", "last4")
        card_network = first_value(credit_card, "brand", "stamp") or "Card"
        try:
            await user_billing_dal.upsert_user_payment_method(
                session,
                user_id=int(user_id),
                provider_payment_method_id=token,
                provider="overpay",
                card_last4=card_last4,
                card_network=card_network,
                set_default=True,
            )
        except Exception:
            logger.exception(
                "Overpay webhook: failed to persist saved payment token for user %s",
                user_id,
            )

    async def _parse_webhook_payload(self, request: web.Request) -> dict[str, Any]:
        raw_body = await request.read()
        try:
            payload = json.loads(raw_body.decode("utf-8")) if raw_body else {}
        except (json.JSONDecodeError, UnicodeDecodeError):
            return {}
        return payload if isinstance(payload, dict) else {}

    async def webhook_route(self, request: web.Request) -> web.Response:
        if not self.configured:
            return web.Response(status=503, text="overpay_disabled")

        trusted = self.config.trusted_ips_list
        ip_check = check_webhook_source_ip(
            request,
            trusted_ips=trusted,
            trusted_proxies=self.settings.trusted_proxies,
            allow_empty=True,
        )
        if not ip_check.allowed:
            logger.warning(
                "Overpay webhook denied from unauthorized IP source "
                "(client_ip=%s remote=%s x_forwarded_for=%s).",
                ip_check.client_ip,
                request.remote,
                request.headers.get("X-Forwarded-For"),
            )
            return web.Response(status=403, text="forbidden")

        if self.config.VERIFY_WEBHOOK_SIGNATURE and not self.verify_webhook_auth(request):
            logger.error("Overpay webhook: invalid authentication.")
            return web.Response(status=403, text="invalid_auth")

        payload = await self._parse_webhook_payload(request)
        inner = payload.get("transaction") or payload.get("checkout") or payload
        if not isinstance(inner, dict):
            inner = payload

        order_raw = inner.get("order")
        order: Mapping[str, Any] = order_raw if isinstance(order_raw, Mapping) else {}
        tracking_id = first_value(inner, "tracking_id") or first_value(order, "tracking_id")
        provider_payment_id = first_value(inner, "uid", "id")
        status = (
            str(
                first_value(inner, "status")
                or first_value(order, "status")
                or _nested(inner, "gateway_response", "payment", "status")
                or ""
            )
            .strip()
            .lower()
        )
        webhook_amount = inner.get("amount")
        if webhook_amount is None:
            webhook_amount = order.get("amount")
        webhook_currency = inner.get("currency")
        if webhook_currency is None:
            webhook_currency = order.get("currency")
        credit_card = inner.get("credit_card") or inner.get("card")

        if not tracking_id and not provider_payment_id:
            logger.error("Overpay webhook: missing identifiers: %s", payload)
            return web.Response(status=400, text="missing_fields")
        if not status:
            logger.warning("Overpay webhook: missing status for tracking_id=%s", tracking_id)
            return web.Response(text="status_ignored")

        async with self.async_session_factory() as session:
            payment = await lookup_payment_by_order_or_provider_id(
                session,
                providers="overpay",
                order_id_raw=tracking_id,
                provider_payment_id=provider_payment_id,
            )
            if not payment:
                logger.error(
                    "Overpay webhook: payment not found (tracking_id=%s, provider_id=%s)",
                    tracking_id,
                    provider_payment_id,
                )
                return web.Response(status=404, text="payment_not_found")

            resolved_provider_id = provider_payment_id or str(payment.payment_id)
            sale_mode = payment.sale_mode or (
                "traffic" if self.settings.traffic_sale_mode else "subscription"
            )
            payment_months = payment_units_for_activation(payment, sale_mode)

            if status in _SUCCESS_STATUSES:
                if payment.status == "succeeded":
                    logger.info(
                        "Overpay webhook: payment %s already succeeded.", payment.payment_id
                    )
                    return web.Response(text="OK")

                if not self._amount_matches_payment(webhook_amount, payment):
                    logger.error(
                        "Overpay webhook: amount mismatch for payment %s "
                        "(expected=%s, received=%s)",
                        payment.payment_id,
                        payment.amount,
                        webhook_amount,
                    )
                    return web.Response(status=400, text="amount_mismatch")

                if not self._currency_matches_payment(webhook_currency, payment):
                    logger.error(
                        "Overpay webhook: currency mismatch for payment %s "
                        "(expected=%s, received=%s)",
                        payment.payment_id,
                        payment.currency,
                        webhook_currency,
                    )
                    return web.Response(status=400, text="currency_mismatch")

                try:
                    payment = await payment_dal.claim_payment_finalization(
                        session,
                        payment.payment_id,
                        provider_payment_id=resolved_provider_id,
                    )
                    if payment is None:
                        return web.Response(text="OK")
                    await self._persist_recurring_payment_method(
                        session,
                        payment=payment,
                        credit_card=credit_card if isinstance(credit_card, Mapping) else None,
                    )
                except Exception:
                    await session.rollback()
                    logger.exception(
                        "Overpay webhook: failed to mark payment %s as succeeded.",
                        resolved_provider_id,
                    )
                    return web.Response(status=500, text="processing_error")

                outcome = await finalize_successful_payment(
                    PaymentSuccessRequest(
                        bot=self.bot,
                        settings=self.settings,
                        i18n=self.i18n,
                        session=session,
                        subscription_service=self.subscription_service,
                        referral_service=self.referral_service,
                        payment=payment,
                        user_id=payment.user_id,
                        amount=float(payment.amount),
                        currency=payment.currency,
                        sale_mode=sale_mode,
                        months=payment_months,
                        traffic_amount=float(payment_months),
                        provider_subscription="overpay",
                        provider_notification="overpay",
                        db_user=payment.user,
                        log_prefix="Overpay webhook",
                    )
                )
                if outcome is None:
                    return web.Response(status=500, text="processing_error")
                return web.Response(text="OK")

            if status in _FAILED_STATUSES:
                try:
                    (
                        updated_payment,
                        _transitioned,
                    ) = await payment_dal.transition_provider_payment_to_terminal(
                        session,
                        payment.payment_id,
                        resolved_provider_id,
                        "failed",
                        failure_kind="provider_payment_failed",
                        failure_provider_code=status,
                    )
                    if updated_payment is not None:
                        payment = updated_payment
                    await session.commit()
                except Exception:
                    await session.rollback()
                    logger.exception(
                        "Overpay webhook: failed to mark payment %s as failed.",
                        resolved_provider_id,
                    )
                    return web.Response(status=500, text="processing_error")
                await notify_user_payment_failed(
                    bot=self.bot,
                    settings=self.settings,
                    i18n=self.i18n,
                    session=session,
                    payment=payment,
                )
                return web.Response(text="OK")

            if status in _PENDING_STATUSES:
                try:
                    await payment_dal.update_provider_payment_and_status(
                        session,
                        payment.payment_id,
                        resolved_provider_id,
                        "pending_overpay",
                    )
                    await session.commit()
                except Exception:
                    await session.rollback()
                    logger.exception(
                        "Overpay webhook: failed to update pending status for %s.",
                        resolved_provider_id,
                    )
                return web.Response(text="OK")

            logger.warning(
                "Overpay webhook: unhandled status '%s' for payment %s",
                status,
                resolved_provider_id,
            )
            return web.Response(text="status_ignored")


async def overpay_webhook_route(request: web.Request) -> web.Response:
    service: OverpayService = app_required(request, "overpay_service", OverpayService)
    return await service.webhook_route(request)


router = Router(name="user_subscription_payments_overpay_router")


@router.callback_query(F.data.startswith("pay_overpay:"))
async def pay_overpay_callback_handler(
    callback: types.CallbackQuery,
    settings: Settings,
    i18n_data: dict[str, Any],
    overpay_service: OverpayService,
    session: AsyncSession,
) -> None:
    await run_callback_payment(
        _DESCRIPTOR,
        callback,
        settings,
        i18n_data,
        overpay_service,
        session,
    )


def create_service(ctx: ServiceFactoryContext) -> OverpayService:
    bundle = ctx.config_for("overpay_service")
    config = (
        bundle.config if bundle and isinstance(bundle.config, OverpayConfig) else OverpayConfig()
    )
    return OverpayService(
        bot=ctx.bot,
        settings=ctx.settings,
        config=config,
        i18n=ctx.i18n,
        async_session_factory=ctx.async_session_factory,
        subscription_service=ctx.subscription_service,
        referral_service=ctx.referral_service,
        default_return_url=ctx.bot_username_for_default_return,
    )


async def create_webapp_payment(ctx: WebAppPaymentContext) -> web.Response:
    return await run_webapp_payment(_DESCRIPTOR, ctx)


async def reuse_webapp_payment(ctx: WebAppPaymentContext, payment: Any) -> str | None:
    return await run_reuse_webapp_payment(_DESCRIPTOR, ctx, payment)


async def _create_payment(
    service: OverpayService,
    request: CreatePaymentRequest,
) -> tuple[bool, dict]:
    return await service.create_checkout(
        payment_db_id=request.payment.payment_id,
        amount=request.amount,
        currency=request.currency,
        description=request.description,
        language=request.language,
    )


async def _reuse_payment(service: OverpayService, payment: Any) -> str | None:
    return await service.try_reuse_pending_payment(payment)


def _extract_payment_url(response_data: dict) -> str | None:
    return first_value(response_data, "redirect_url")


def _extract_provider_id(response_data: dict) -> str | None:
    return first_value(response_data, "token")


SPEC = PaymentProviderSpec(
    id="overpay",
    payment_group="fiat",
    provider_key="overpay",
    label="Overpay",
    webapp_label="Overpay",
    webapp_labels={"ru": "Overpay", "en": "Overpay"},
    webapp_icon="CreditCard",
    logo_url="/provider-logos/overpay.png",
    telegram_labels={"ru": "Overpay", "en": "Overpay"},
    telegram_emoji="💳",
    pending_status="pending_overpay",
    enabled=lambda config: bool(getattr(config, "ENABLED", False)),
    service_key="overpay_service",
    callback_prefix="pay_overpay",
    router=router,
    create_service=create_service,
    webhook_path=lambda source: "/webhook/overpay",
    webhook_route=overpay_webhook_route,
    create_webapp_payment=create_webapp_payment,
    reuse_webapp_payment=reuse_webapp_payment,
    config_class=OverpayConfig,
    presentation_class=OverpayPresentation,
    manifest_fields=_CONFIG_MANIFEST + _PRESENTATION_MANIFEST,
    supports_recurring=True,
    supported_currencies=OVERPAY_SUPPORTED_CURRENCIES,
    currency_support_note=(
        "Overpay checkouts accept USD, EUR, RUB, GBP and other currencies "
        "depending on your shop configuration."
    ),
    info_url="https://overpay.io/",
    currency_support_url="https://docs.overpay.io/en/",
)

_DESCRIPTOR: LinkPaymentDescriptor[OverpayService] = LinkPaymentDescriptor(
    spec=SPEC,
    provider_key="overpay",
    pending_status="pending_overpay",
    display_name="Overpay",
    log_prefix=_LOG,
    service_app_key="overpay_service",
    service_type=OverpayService,
    create=_create_payment,
    reuse=_reuse_payment,
    extract_url=_extract_payment_url,
    extract_provider_id=_extract_provider_id,
    callback_before_create=safe_callback_answer,
    callback_reuse_answer=True,
)
