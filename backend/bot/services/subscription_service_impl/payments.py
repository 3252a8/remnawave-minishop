import logging
from datetime import UTC, datetime
from typing import Any, ClassVar

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from bot.services.email_auth_service import EmailAuthService
from bot.services.email_templates import render_payment_success
from bot.services.user_notification_policy import (
    UserNotificationCategory,
    email_recipient,
    user_notification_delivery_plan,
)
from bot.services.user_notification_preferences import add_user_email_preferences_footer
from bot.utils.display_datetime import display_expiry
from config.tariffs_config import default_payment_currency_code_for_settings
from db.dal import payment_dal, subscription_dal, user_billing_dal, user_dal
from db.models import Payment, User
from db.payment_identity import compute_payment_transaction_id, payment_transaction_id

from ._typing import SubscriptionServiceMixinContract

logger = logging.getLogger(__name__)


class PaymentContextMixin(SubscriptionServiceMixinContract):
    async def _payment_auto_renew_enabled(
        self,
        session: AsyncSession,
        *,
        user_id: int,
        provider: str | None,
        payment: Any,
    ) -> bool:
        """Resolve the customer's consent after activating a subscription order."""
        auto_renew_should_enable = False
        try:
            from bot.payment_providers import provider_supports_recurring
            from bot.payment_providers.shared import service_supports_recurring

            provider_key = str(provider or "").strip().lower()
            from bot.payment_providers.shared.recurring import BALANCE_RECURRING_PROVIDERS

            recurring_service_for = getattr(self, "recurring_service_for", None)
            recurring_service = (
                recurring_service_for(provider_key) if callable(recurring_service_for) else None
            )
            if provider_supports_recurring(provider_key) and service_supports_recurring(
                recurring_service
            ):
                if provider_key in BALANCE_RECURRING_PROVIDERS:
                    auto_renew_should_enable = bool(
                        payment is not None
                        and (
                            getattr(payment, "balance_auto_renew", False)
                            or getattr(payment, "is_auto_renew", False)
                        )
                    )
                else:
                    auto_renew_should_enable = await user_billing_dal.user_has_saved_payment_method(
                        session, user_id, provider=provider_key
                    )
        except Exception:
            logger.exception("Failed to evaluate auto-renew availability for user %s", user_id)

        return auto_renew_should_enable

    # Human-readable provider names rendered in payment-success emails.
    # Keys are the lowercased value persisted in ``subscriptions.provider``
    # (see the call sites in lifecycle.py / traffic.py); missing keys produce
    # no row in the email rather than raising.
    _PROVIDER_LABELS: ClassVar[dict[str, str]] = {
        "yookassa": "YooKassa",
        "freekassa": "FreeKassa",
        "platega": "Platega",
        "severpay": "SeverPay",
        "wata": "Wata",
        "lava": "LAVA",
        "pally": "Pally",
        "oxapay": "OxaPay",
        "cryptopay": "Crypto Pay",
        "paykilla": "PayKilla",
        "payhot": "PayHot",
        "cloudpayments": "CloudPayments",
        "telegram_stars": "Telegram Stars",
    }

    async def _record_payment_context(
        self,
        session: AsyncSession,
        payment_db_id: int,
        *,
        sale_mode: str,
        tariff_key: str | None,
        purchased_gb: float | None = None,
        purchased_hwid_devices: int | None = None,
        hwid_valid_from: datetime | None = None,
        hwid_valid_until: datetime | None = None,
        hwid_pricing_period_months: int | None = None,
        hwid_proration_ratio: float | None = None,
        hwid_full_price: float | None = None,
        hwid_traffic_bonus_bytes: int | None = None,
    ) -> Payment | None:
        payment = await payment_dal.get_payment_by_db_id(session, payment_db_id)
        if not payment:
            return None
        payment.sale_mode = sale_mode
        payment.tariff_key = tariff_key
        payment.purchased_gb = purchased_gb
        if purchased_hwid_devices is not None:
            payment.purchased_hwid_devices = purchased_hwid_devices
        if hwid_valid_from is not None:
            payment.hwid_valid_from = hwid_valid_from
        if hwid_valid_until is not None:
            payment.hwid_valid_until = hwid_valid_until
        if hwid_pricing_period_months is not None:
            payment.hwid_pricing_period_months = hwid_pricing_period_months
        if hwid_proration_ratio is not None:
            payment.hwid_proration_ratio = hwid_proration_ratio
        if hwid_full_price is not None:
            payment.hwid_full_price = hwid_full_price
        if hwid_traffic_bonus_bytes is not None:
            payment.hwid_traffic_bonus_bytes = max(0, int(hwid_traffic_bonus_bytes))
        await session.flush()
        return payment

    async def get_user_language(self, session: AsyncSession, user_id: int) -> str:
        user_record = await user_dal.get_user_by_id(session, user_id)
        return str(
            user_record.language_code
            if user_record and user_record.language_code
            else self.settings.DEFAULT_LANGUAGE
        )

    async def has_had_any_subscription(self, session: AsyncSession, user_id: int) -> bool:
        return bool(await subscription_dal.has_any_subscription_for_user(session, user_id))

    async def has_trial_blocking_subscription(self, session: AsyncSession, user_id: int) -> bool:
        return bool(
            await subscription_dal.has_trial_blocking_subscription_for_user(session, user_id)
        )

    async def has_active_subscription(self, session: AsyncSession, user_id: int) -> bool:
        """Return True if user currently has an active subscription (end_date in future)."""
        try:
            user_record = await user_dal.get_user_by_id(session, user_id)
            if not user_record or not user_record.panel_user_uuid:
                return False
            active_sub = await subscription_dal.get_active_subscription_by_user_id(
                session, user_id, user_record.panel_user_uuid
            )
            if not active_sub or not active_sub.end_date:
                return False
            from datetime import datetime

            return bool(active_sub.is_active and active_sub.end_date > datetime.now(UTC))
        except Exception:
            return False

    async def _send_payment_success_email(
        self,
        *,
        db_user: User,
        sale_mode: str,
        months: int,
        traffic_gb: float | None = None,
        payment_amount: float,
        end_date: datetime | None,
        provider: str,
        duration_days: int | None = None,
        payment_db_id: int | None = None,
        payment: Any = None,
        transaction_id: str | None = None,
        session: AsyncSession | None = None,
    ) -> None:
        """Best-effort branded email confirming the payment. No-op if SMTP or
        the user's email aren't set. Failures are logged and swallowed so the
        payment flow is never blocked by mail delivery."""
        if not getattr(
            self.settings,
            "smtp_delivery_configured",
            getattr(self.settings, "email_auth_configured", False),
        ):
            return
        recipient = email_recipient(self.settings, db_user) if db_user else ""
        if not recipient:
            return
        if provider == "gift":
            return
        normalized_sale_mode = str(sale_mode or "").strip().lower()
        if normalized_sale_mode in {"traffic", "traffic_package", "topup", "premium_topup"}:
            category = UserNotificationCategory.TRAFFIC
        elif normalized_sale_mode in {"hwid_device", "hwid_devices", "hwid_devices_renewal"}:
            category = UserNotificationCategory.DEVICES
        else:
            category = UserNotificationCategory.PAYMENTS
        plan = user_notification_delivery_plan(
            self.settings,
            category,
            db_user,
        )
        if not plan.email:
            return

        end_date_text = display_expiry(
            end_date, self.settings, db_user.language_code or self.settings.DEFAULT_LANGUAGE
        )
        try:
            from bot.payment_providers import provider_label_map

            provider_label = provider_label_map(
                self.settings,
                db_user.language_code or self.settings.DEFAULT_LANGUAGE,
            ).get((provider or "").lower())
        except Exception:
            provider_label = self._PROVIDER_LABELS.get((provider or "").lower())
        dashboard_url = (self.settings.SUBSCRIPTION_MINI_APP_URL or "").strip() or None
        i18n = getattr(self, "i18n", None)
        resolved_tx_id = (
            str(transaction_id or "").strip()
            or payment_transaction_id(payment, user=db_user)
            or None
        )
        if not resolved_tx_id and payment_db_id is not None and session is not None:
            scalar = getattr(session, "scalar", None)
            if callable(scalar):
                stored_tx = await session.scalar(
                    select(Payment.transaction_id).where(Payment.payment_id == int(payment_db_id))
                )
                if isinstance(stored_tx, str) and stored_tx.strip():
                    resolved_tx_id = stored_tx.strip()
        if not resolved_tx_id and payment_db_id is not None:
            raw_ms = getattr(db_user, "minishop_id", None)
            if isinstance(raw_ms, str) and raw_ms.strip():
                resolved_tx_id = compute_payment_transaction_id(int(payment_db_id), raw_ms.strip())

        try:
            content = render_payment_success(
                self.settings,
                language_code=db_user.language_code or self.settings.DEFAULT_LANGUAGE,
                sale_mode=sale_mode,
                months=int(months or 0),
                duration_days=duration_days,
                traffic_gb=traffic_gb,
                amount=float(payment_amount or 0),
                currency=default_payment_currency_code_for_settings(self.settings),
                end_date_text=end_date_text,
                dashboard_url=dashboard_url,
                provider_label=provider_label,
                i18n=i18n,
                transaction_id=resolved_tx_id,
            )
            content = add_user_email_preferences_footer(
                content,
                settings=self.settings,
                i18n=i18n,
                user=db_user,
                email=recipient,
                language_code=db_user.language_code,
            )
            email_service = EmailAuthService(self.settings, i18n)
            await email_service.send_rendered_email(email=recipient, content=content)
        except Exception:
            logger.exception("Failed to send payment success email to user %s", db_user.user_id)

    async def update_last_notification_sent(
        self, session: AsyncSession, user_id: int, subscription_end_date: datetime
    ) -> None:
        sub_to_update = await subscription_dal.find_subscription_for_notification_update(
            session, user_id, subscription_end_date
        )
        if sub_to_update:
            await subscription_dal.update_subscription_notification_time(
                session, sub_to_update.subscription_id, datetime.now(UTC)
            )
            logger.info(
                "Updated last_notification_sent for user %s, sub_id %s",
                user_id,
                sub_to_update.subscription_id,
            )
        else:
            logger.warning(
                "Could not find subscription for user %s ending at %s to update notification time.",
                user_id,
                subscription_end_date.isoformat(),
            )
