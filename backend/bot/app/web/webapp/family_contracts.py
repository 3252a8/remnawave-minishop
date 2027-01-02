from bot.app.web.route_contracts import (
    BINARY_RESPONSE_SCHEMA,
    GENERIC_OK_RESPONSE,
    RouteContract,
    ok_envelope_for,
    ok_envelope_with,
)

from .contract_schemas import public_contract, user_contract
from .family import (
    FamilyAccessView,
    FamilyCloseBody,
    FamilyExcessView,
    FamilyInvitationView,
    FamilyInviteBody,
    FamilyMemberBody,
    FamilyMemberView,
    FamilyOfferView,
    FamilyPlanView,
    FamilyTokenBody,
)


def _nullable(name: str) -> dict[str, object]:
    return {"anyOf": [{"$ref": f"#/components/schemas/{name}"}, {"type": "null"}]}


FAMILY_ROUTE_CONTRACTS: dict[str, RouteContract] = {
    "family_route": user_contract(
        response_schema=ok_envelope_with(
            {
                "enabled": {"type": "boolean"},
                # The customer's own subscription works. Without a plan then: its tariff is gone.
                "active": {"type": "boolean"},
                "plan": _nullable("FamilyPlanView"),
                "offer": _nullable("FamilyOfferView"),
                "excess": _nullable("FamilyExcessView"),
                "members": {
                    "type": "array",
                    "items": {"$ref": "#/components/schemas/FamilyMemberView"},
                },
                "access": _nullable("FamilyAccessView"),
            }
        ),
        models=(
            FamilyPlanView,
            FamilyOfferView,
            FamilyExcessView,
            FamilyMemberView,
            FamilyAccessView,
        ),
    ),
    "family_invite_route": user_contract(
        request_model=FamilyInviteBody, response_schema=GENERIC_OK_RESPONSE
    ),
    "family_member_route": user_contract(
        request_model=FamilyMemberBody, response_schema=GENERIC_OK_RESPONSE
    ),
    "family_close_route": user_contract(
        request_model=FamilyCloseBody, response_schema=GENERIC_OK_RESPONSE
    ),
    "family_leave_route": user_contract(response_schema=GENERIC_OK_RESPONSE),
    "family_avatar_route": user_contract(
        response_schema=BINARY_RESPONSE_SCHEMA, response_content_type="image/jpeg"
    ),
    "family_invitation_route": public_contract(
        request_model=FamilyTokenBody,
        response_schema=ok_envelope_for(FamilyInvitationView, key="invitation"),
        models=(FamilyInvitationView,),
    ),
    "family_accept_route": user_contract(
        request_model=FamilyTokenBody, response_schema=GENERIC_OK_RESPONSE
    ),
}
