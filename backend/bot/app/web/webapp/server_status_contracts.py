from bot.app.web.route_contracts import USER_SECURITY, RouteContract, ok_envelope_for
from bot.services.banner_appearance import MaintenanceAppearance
from bot.services.server_status import ServerStatus


class CabinetServerStatus(ServerStatus):
    maintenance_appearance: MaintenanceAppearance


SERVER_STATUS_ROUTE_CONTRACTS: dict[str, RouteContract] = {
    "server_status_route": RouteContract(
        response_schema=ok_envelope_for(CabinetServerStatus),
        models=(ServerStatus, CabinetServerStatus),
        security=USER_SECURITY,
    )
}
