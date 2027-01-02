from bot.app.web.route_contracts import (
    GENERIC_OK_RESPONSE,
    RouteContract,
    ok_envelope_for,
    ok_envelope_with,
)

from .contract_schemas import user_contract
from .family import (
    FamilyAccessView,
    FamilyCloseBody,
    FamilyInvitationView,
    FamilyInviteBody,
    FamilyKeepBody,
    FamilyMemberBody,
    FamilyMemberView,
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
                "plan": _nullable("FamilyPlanView"),
                "members": {
                    "type": "array",
                    "items": {"$ref": "#/components/schemas/FamilyMemberView"},
                },
                "access": _nullable("FamilyAccessView"),
            }
        ),
        models=(FamilyPlanView, FamilyMemberView, FamilyAccessView),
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
    "family_keep_route": user_contract(
        request_model=FamilyKeepBody, response_schema=GENERIC_OK_RESPONSE
    ),
    "family_leave_route": user_contract(response_schema=GENERIC_OK_RESPONSE),
    "family_invitation_route": user_contract(
        request_model=FamilyTokenBody,
        response_schema=ok_envelope_for(FamilyInvitationView, key="invitation"),
        models=(FamilyInvitationView,),
    ),
    "family_accept_route": user_contract(
        request_model=FamilyTokenBody, response_schema=GENERIC_OK_RESPONSE
    ),
}
