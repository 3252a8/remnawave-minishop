"""Built-in plugins bundled with the application.

These exercise the same extension API as externally installed plugins and
serve as reference implementations. They are always active regardless of
``PLUGINS_ENABLED``, which only gates entry-point discovery.
"""

from .app_push import AppPushPlugin
from .ga4funnel import Ga4FunnelPlugin
from .guide_media import GuideMediaPlugin
from .lknpd import LknpdPlugin
from .telemetry import TelemetryPlugin
from .vpn_block_reports import VpnBlockReportsPlugin
from .web_push import WebPushPlugin

#: Plugin classes instantiated by the loader, in activation order.
BUILTIN_PLUGINS = (
    TelemetryPlugin,
    LknpdPlugin,
    Ga4FunnelPlugin,
    GuideMediaPlugin,
    WebPushPlugin,
    AppPushPlugin,
    VpnBlockReportsPlugin,
)

__all__ = [
    "BUILTIN_PLUGINS",
    "AppPushPlugin",
    "Ga4FunnelPlugin",
    "GuideMediaPlugin",
    "LknpdPlugin",
    "TelemetryPlugin",
    "VpnBlockReportsPlugin",
    "WebPushPlugin",
]
