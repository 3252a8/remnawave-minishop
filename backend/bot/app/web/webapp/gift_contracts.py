from bot.app.web.route_contracts import (
    GENERIC_OK_RESPONSE,
    RouteContract,
    ok_envelope_for,
    ok_envelope_with,
)

from .contract_schemas import (
    NULLABLE_STRING_SCHEMA,
    PLAN_LIST_SCHEMA,
    public_contract,
    user_contract,
)
from .gifts import GiftPreviewBody, GiftPreviewView, GiftTokenBody, GiftView

GIFT_ROUTE_CONTRACTS: dict[str, RouteContract] = {
    "gift_options_route": user_contract(
        response_schema=ok_envelope_with(
            {
                "plans": PLAN_LIST_SCHEMA,
                "email_available": {"type": "boolean"},
                "enabled": {"type": "boolean"},
                "sender_name": NULLABLE_STRING_SCHEMA,
            }
        )
    ),
    "gifts_route": user_contract(
        response_schema=ok_envelope_with(
            {
                "gifts": {"type": "array", "items": {"$ref": "#/components/schemas/GiftView"}},
                "enabled": {"type": "boolean"},
            }
        ),
        models=(GiftView,),
    ),
    "gift_preview_route": public_contract(
        request_model=GiftPreviewBody,
        response_schema=ok_envelope_for(GiftPreviewView, key="gift"),
        models=(GiftPreviewView,),
    ),
    "gift_claim_route": user_contract(
        request_model=GiftTokenBody, response_schema=GENERIC_OK_RESPONSE
    ),
}
