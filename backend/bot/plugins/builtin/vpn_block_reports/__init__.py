"""Built-in automatic VPN block diagnostic reporting plugin.

Registers:
- ``POST /api/diagnostics/vpn-blocks`` (user-authenticated ingestion)
- ``GET /api/admin/diagnostics/vpn-blocks`` (admin filtered listing)
- ``GET /api/admin/diagnostics/vpn-blocks/summary`` (admin server x operator breakdown)
- Append-only plugin migration ``vpn_block_reports.0001_initial``
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from aiohttp import web

from bot.plugins.spec import (
    WEB_SCOPE_WEBAPP,
    Plugin,
    PluginContext,
)

if TYPE_CHECKING:
    from db.migrator import Migration


class VpnBlockReportsPlugin(Plugin):
    name = "vpn_block_reports"
    version = "1.0.0"
    plugin_api_min_version = 1
    plugin_api_max_version = 1

    def setup_web(self, ctx: PluginContext, app: web.Application, *, scope: str) -> None:
        if scope != WEB_SCOPE_WEBAPP:
            return
        from .routes import (
            admin_vpn_block_reports_list_route,
            admin_vpn_block_reports_summary_route,
            register_vpn_block_reports_contracts,
            vpn_block_report_create_route,
        )

        app.router.add_post("/api/diagnostics/vpn-blocks", vpn_block_report_create_route)
        app.router.add_get("/api/admin/diagnostics/vpn-blocks", admin_vpn_block_reports_list_route)
        app.router.add_get(
            "/api/admin/diagnostics/vpn-blocks/summary",
            admin_vpn_block_reports_summary_route,
        )
        register_vpn_block_reports_contracts()

    def migrations(self) -> list[Migration]:
        from .migrations import VPN_BLOCK_REPORTS_MIGRATIONS

        return list(VPN_BLOCK_REPORTS_MIGRATIONS)


__all__ = ["VpnBlockReportsPlugin"]
