import asyncio
import logging
import sys
from time import perf_counter

from dotenv import load_dotenv
from startup_banner import print_startup_banner

from app_logging import configure_logging
from bot.plugins.packages import (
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
    bootstrap_image_package(root, "backend")
    logger.info("Startup: migration package prepared in %.2fs", perf_counter() - started)
    generation = read_state(root)["generation"]
    settings = get_settings()
    session_factory = init_db_connection(settings)
    started = perf_counter()
    await init_db(settings, session_factory)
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
