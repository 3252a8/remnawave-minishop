"""Temporarily stop a single entitlement while keeping the shop account accessible."""

from aiohttp import web
from pydantic import Field, StrictBool

from bot.app.web.context import get_session_factory, get_settings
from bot.app.web.http_contracts import HttpBodyModel
from bot.app.web.request_parsing import parse_body_or_400
from bot.app.web.route_contracts import (
    RouteContract,
    ok_envelope_with,
    register_contract,
    schema_ref,
)
from bot.services.subscription_suspension import (
    SubscriptionOperationError,
    set_subscription_suspended,
)

from .auth import _require_admin_user_id
from .common import _error, _ok, _serialize_subscription
from .subscription_promo_codes import (
    SubscriptionPromoInfo,
    is_promo_subscription_provider,
    resolve_subscription_promo_code,
)
from .user_panel_account import user_panel_service
from .user_schemas import AdminSubscriptionOut


class SubscriptionSuspensionBody(HttpBodyModel):
    subscription_id: int = Field(strict=True, gt=0)
    suspended: StrictBool


register_contract(
    "admin_user_subscription_suspension_route",
    RouteContract(
        request_model=SubscriptionSuspensionBody,
        models=(AdminSubscriptionOut,),
        response_schema=ok_envelope_with({"subscription": schema_ref(AdminSubscriptionOut)}),
    ),
)


async def admin_user_subscription_suspension_route(request: web.Request) -> web.Response:
    actor = _require_admin_user_id(request)
    target = int(request.match_info["user_id"])
    body = await parse_body_or_400(request, SubscriptionSuspensionBody)
    panel = user_panel_service(request)
    if panel is None:
        return _error(503, "panel_service_unavailable")

    try:
        sub = await set_subscription_suspended(
            get_session_factory(request),
            get_settings(request),
            panel,
            actor=actor,
            target=target,
            subscription_id=body.subscription_id,
            suspended=body.suspended,
        )
    except SubscriptionOperationError as exc:
        status = {"forbidden": 403, "not_found": 404, "panel_status_update_failed": 502}
        return _error(status.get(exc.code, 409), exc.code)
    promo: SubscriptionPromoInfo | None = None
    if is_promo_subscription_provider(sub):
        async_session_factory = get_session_factory(request)
        async with async_session_factory() as session:
            promo = await resolve_subscription_promo_code(session, sub)
    return _ok(
        {
            "subscription": (
                _serialize_subscription(
                    sub,
                    promo_code_id=promo.promo_code_id,
                    promo_code=promo.promo_code,
                )
                if promo is not None
                else _serialize_subscription(sub)
            )
        }
    )
