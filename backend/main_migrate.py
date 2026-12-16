import asyncio
import logging
import sys
from contextlib import suppress
from time import perf_counter
from typing import Any

from dotenv import load_dotenv
from startup_banner import print_startup_banner

from app_logging import configure_logging
from bot.plugins.packages import (
    PluginPackageError,
    bootstrap_image_package,
    mark_generation,
    package_root,
    read_state,
)
from bot.plugins.shipped import is_bundled
from config.settings import get_settings
from db.database_setup import init_db, init_db_connection

logger = logging.getLogger(__name__)


def _image_builds(state: dict[str, Any]) -> dict[str, str]:
    """Digests of enabled packages that only their own image can start."""
    return {
        plugin_id: entry["digest"]
        for plugin_id, entry in state["installations"].items()
        if entry["enabled"] and is_bundled(plugin_id, entry)
    }


async def main() -> None:
    # A one-shot migrate container has no plugin launcher. Select the package
    # shipped in its image before plugin migration discovery reads the store.
    root = package_root()
    started = perf_counter()
    previous = _image_builds(read_state(root))
    bootstrap_image_package(root, "backend")
    logger.info("Startup: migration package prepared in %.2fs", perf_counter() - started)
    state = read_state(root)
    generation = state["generation"]
    settings = get_settings()
    session_factory = init_db_connection(settings)
    started = perf_counter()
    try:
        await init_db(settings, session_factory)
    except Exception:
        if _image_builds(state) != previous:
            # This image selected its own build while the previous image still
            # runs. Record the failure so that image selects its own build again.
            with suppress(PluginPackageError):
                mark_generation(root, generation, prepared=False, error="plugin_migration_failed")
        raise
    logger.info(
        "Startup: migration database initialization finished in %.2fs", perf_counter() - started
    )
    mark_generation(root, generation, prepared=True)


if __name__ == "__main__":
    load_dotenv()
    print_startup_banner("migrate")
    configure_logging()
    try:
        asyncio.run(main())
    except Exception as exc:
        logger.critical("Migration failed: %s", exc, exc_info=True)
        sys.exit(1)
