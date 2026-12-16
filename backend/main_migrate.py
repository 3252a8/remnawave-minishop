import asyncio
import logging
import sys
from contextlib import suppress
from time import perf_counter

from dotenv import load_dotenv
from startup_banner import print_startup_banner

from app_logging import configure_logging
from bot.plugins.image_selection import image_selection, replaced_selection
from bot.plugins.packages import (
    PluginPackageError,
    bootstrap_image_package,
    mark_generation,
    package_root,
    read_state,
)
from config.settings import get_settings
from db.database_setup import init_db, init_db_connection

logger = logging.getLogger(__name__)


async def main() -> None:
    # A one-shot migrate container has no plugin launcher. Select the package
    # shipped in its image before plugin migration discovery reads the store.
    root = package_root()
    started = perf_counter()
    previous = image_selection(read_state(root))
    state = None
    try:
        bootstrap_image_package(root, "backend")
        logger.info("Startup: migration package prepared in %.2fs", perf_counter() - started)
        state = read_state(root)
        generation = state["generation"]
        settings = get_settings()
        session_factory = init_db_connection(settings)
        started = perf_counter()
        await init_db(settings, session_factory)
    except Exception:
        # Bootstrap may select the built-in before the other package fails.
        # Once captured, keep the exact generation even if the store moves on.
        with suppress(PluginPackageError, OSError):
            selected = state if state is not None else read_state(root)
            if replaced_selection(previous, selected):
                mark_generation(
                    root, selected["generation"], prepared=False, error="plugin_migration_failed"
                )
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
