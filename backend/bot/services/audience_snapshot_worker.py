import asyncio
import logging
from datetime import UTC, datetime

from bot.plugins.spec import PluginContext
from db.dal.audience_snapshot_dal import record_audience

logger = logging.getLogger(__name__)


async def run_audience_snapshots(ctx: PluginContext) -> None:
    while True:
        try:
            async with ctx.require_session_factory()() as session, session.begin():
                await record_audience(session, datetime.now(UTC))
        except Exception:
            logger.exception("Could not record daily active subscription audience")
        await asyncio.sleep(300)
