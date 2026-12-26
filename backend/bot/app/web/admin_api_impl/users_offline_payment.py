"""Record a payment made outside the shop for a user."""

from __future__ import annotations

from datetime import UTC, date, datetime
from typing import Literal
from uuid import UUID

from aiohttp import web
from pydantic import ConfigDict, Field

from bot.app.web.context import (
    get_bot,
    get_i18n,
    get_optional_subscription_service,
    get_session_factory,
    get_settings,
)
from bot.app.web.http_contracts import HttpBodyModel, HttpResponseModel
from bot.app.web.request_parsing import parse_body_or_400
from bot.app.web.route_contracts import RouteContract, ok_envelope_for, register_contract
from bot.infra import events
from bot.infra.event_payloads import PaymentSucceededPayload
from bot.infra.payment_events import build_payment_succeeded_payload
from bot.payment_providers.shared.common import make_translator
from bot.payment_providers.shared.success import resolve_user_language, send_success_message_to_user
from bot.payment_providers.shared.success_messages import append_transaction_id_note
from bot.services.offline_payments import (
    OFFLINE_PROVIDER,
    OfflinePaymentError,
    paid_at_for,
    record_offline_payment,
)
from config.tariffs_config import default_payment_currency_code_for_settings
from db.payment_identity import payment_transaction_id

from .auth import _require_admin_user_id
from .common import _error, _ok, _serialize_subscription
from .user_schemas import AdminSubscriptionOut
from .users_listing import _invalidate_after_admin_user_mutation, _resolve_admin_period_tariff_key


class AdminUserOfflinePaymentBody(HttpBodyModel):
    model_config = ConfigDict(extra="forbid")

    request_id: UUID
    amount: float = Field(
        strict=True, ge=0.01, le=10_000_000, multiple_of=0.01, allow_inf_nan=False
    )
    currency: str | None = Field(default=None, min_length=1, max_length=16)
    method: Literal["card", "cash", "other"]
    paid_on: date
    note: str = Field(default="", max_length=500)
    period_days: int | None = Field(
        default=None,
        strict=True,
        ge=1,
        le=3650,
        description=(
            "Days the payment bought: the subscription is extended by them. "
            "Leave out to mark the active subscription, granted without payment, as paid."
        ),
    )
    tariff_key: str | None = Field(default=None, max_length=128)
    notify_user: bool = Field(
        default=True, description="Send the usual payment message to the user after extending."
    )


class AdminUserOfflinePaymentOut(HttpResponseModel):
    payment_id: int
    transaction_id: str | None = None
    amount: float
    currency: str
    days: int
    extended: bool
    subscription: AdminSubscriptionOut | None = None


register_contract(
    "admin_user_offline_payment_route",
    RouteContract(
        request_model=AdminUserOfflinePaymentBody,
        response_schema=ok_envelope_for(AdminUserOfflinePaymentOut, key="offline_payment"),
        models=(AdminUserOfflinePaymentOut, AdminSubscriptionOut),
    ),
)


async def admin_user_offline_payment_route(request: web.Request) -> web.Response:
    actor_id = _require_admin_user_id(request)
    target_id = int(request.match_info["user_id"])
    body = await parse_body_or_400(request, AdminUserOfflinePaymentBody)
    settings = get_settings(request)
    now = datetime.now(UTC)
    if body.paid_on > now.date():
        return _error(400, "invalid_paid_on")
    tariff_key = None
    if body.period_days is not None and str(body.tariff_key or "").strip():
        tariff_key, tariff_error = _resolve_admin_period_tariff_key(settings, body.tariff_key)
        if tariff_error:
            return _error(400, tariff_error)
    subscription_service = get_optional_subscription_service(request)
    if subscription_service is None:
        return _error(503, "subscription_service_unavailable")

    currency = default_payment_currency_code_for_settings(settings)
    if body.currency is not None and body.currency != currency:
        return _error(409, "payment_currency_changed")
    async with get_session_factory(request)() as session:
        try:
            recorded = await record_offline_payment(
                session,
                subscription_service=subscription_service,
                actor_id=actor_id,
                user_id=target_id,
                amount=body.amount,
                currency=currency,
                method=body.method,
                paid_at=paid_at_for(body.paid_on, now),
                note=body.note.strip(),
                period_days=body.period_days,
                tariff_key=tariff_key,
                idempotency_key=f"admin-offline:{actor_id}:{body.request_id}",
                notify_user=body.notify_user,
            )
        except OfflinePaymentError as exc:
            await session.rollback()
            return _error(exc.status, exc.code)
        await session.commit()
        payment = recorded.payment
        end_date = getattr(recorded.subscription, "end_date", None)
        if recorded.extended and not recorded.replayed:
            await events.emit_model(
                PaymentSucceededPayload.model_validate(
                    build_payment_succeeded_payload(
                        user_id=target_id,
                        payment_db_id=int(payment.payment_id),
                        provider=OFFLINE_PROVIDER,
                        notification_provider=OFFLINE_PROVIDER,
                        amount=float(payment.amount),
                        currency=str(payment.currency),
                        sale_mode=str(payment.sale_mode or "subscription"),
                        tariff_key=payment.tariff_key,
                        months=None,
                        traffic_gb=None,
                        payment=payment,
                        activation=None,
                        end_date=end_date,
                        is_auto_renew=False,
                        renewal_subscription_id=None,
                    )
                )
            )
            if body.notify_user and end_date is not None:
                db_user, language = await resolve_user_language(
                    session, user_id=target_id, db_user=recorded.user, settings=settings
                )
                translator = make_translator(get_i18n(request), language)
                await send_success_message_to_user(
                    bot=get_bot(request),
                    user_id=target_id,
                    text=append_transaction_id_note(
                        translator(
                            "payment_successful_days_full",
                            days=recorded.days,
                            end_date=end_date.strftime("%Y-%m-%d"),
                        ),
                        translator,
                        payment_transaction_id(payment, user=db_user),
                    ),
                    language=language,
                    i18n=get_i18n(request),
                    settings=settings,
                    config_link_display=None,
                    connect_button_url=None,
                    log_prefix="admin_offline_payment",
                    user=db_user,
                    sale_mode=str(payment.sale_mode or "subscription"),
                )
        result = AdminUserOfflinePaymentOut(
            payment_id=int(payment.payment_id),
            transaction_id=payment_transaction_id(payment, user=recorded.user),
            amount=float(payment.amount),
            currency=str(payment.currency),
            days=recorded.days,
            extended=recorded.extended,
            subscription=(
                AdminSubscriptionOut.model_validate(_serialize_subscription(recorded.subscription))
                if recorded.subscription is not None
                else None
            ),
        )
    await _invalidate_after_admin_user_mutation(settings, target_id, include_devices=False)
    return _ok({"offline_payment": result.model_dump(mode="json")})
