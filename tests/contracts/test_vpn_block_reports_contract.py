"""Contract pins for the built-in vpn_block_reports plugin."""

from __future__ import annotations

from types import SimpleNamespace

from aiohttp import web
from sqlalchemy import create_engine, inspect

from bot.app.web.route_contracts import ADMIN_SECURITY, USER_SECURITY, get_contracts
from bot.plugins.builtin import BUILTIN_PLUGINS, VpnBlockReportsPlugin
from bot.plugins.spec import PluginContext


def test_builtin_loader_lists_vpn_block_reports() -> None:
    names = [plugin.name for plugin in BUILTIN_PLUGINS]
    assert "vpn_block_reports" in names
    assert names.count("vpn_block_reports") == 1


def test_vpn_block_reports_migration_prefix_idempotency_and_privacy_columns() -> None:
    plugin = VpnBlockReportsPlugin()
    migrations = plugin.migrations()
    assert [migration.id for migration in migrations] == ["vpn_block_reports.0001_initial"]

    engine = create_engine("sqlite://")
    with engine.begin() as connection:
        for migration in migrations:
            migration.upgrade(connection)
            migration.upgrade(connection)
        tables = set(inspect(connection).get_table_names())
        columns = {
            column["name"] for column in inspect(connection).get_columns("ext_vpn_block_reports")
        }

    assert "ext_vpn_block_reports" in tables
    assert {
        "user_id",
        "server_name",
        "server_address",
        "server_port",
        "server_protocol",
        "server_transport",
        "server_security",
        "server_sni",
        "network_transport",
        "operator_name",
        "mcc_mnc",
        "client_asn",
        "client_isp",
        "client_country",
        "client_region",
        "client_city",
        "failure_stage",
        "failure_reason",
        "direct_probe_ok",
    } <= columns
    # Privacy pin: raw caller IP must never have a column in the database.
    assert "client_ip" not in columns
    assert "ip_address" not in columns
    assert "raw_ip" not in columns


def test_vpn_block_reports_web_routes_and_contracts_registered() -> None:
    plugin = VpnBlockReportsPlugin()
    app = web.Application()
    plugin.setup_web(PluginContext(settings=SimpleNamespace()), app, scope="webapp")
    routes = {
        (route.method, route.resource.canonical)
        for route in app.router.routes()
        if route.resource is not None
    }
    assert ("POST", "/api/diagnostics/vpn-blocks") in routes
    assert ("GET", "/api/admin/diagnostics/vpn-blocks") in routes
    assert ("GET", "/api/admin/diagnostics/vpn-blocks/summary") in routes

    contracts = get_contracts()
    assert contracts["vpn_block_report_create_route"].security == USER_SECURITY
    assert contracts["admin_vpn_block_reports_list_route"].security == ADMIN_SECURITY
    assert contracts["admin_vpn_block_reports_summary_route"].security == ADMIN_SECURITY
