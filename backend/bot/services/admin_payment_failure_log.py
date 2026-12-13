"""Deliver completed ten-minute windows independently of checkout and customer messages."""

import asyncio
import logging
from datetime import UTC, datetime, timedelta
from html import escape

from sqlalchemy import text

from bot.plugins.spec import PluginContext

logger = logging.getLogger(__name__)


async def deliver_window(ctx: PluginContext) -> None:
    now = datetime.now(UTC)
    boundary = now.replace(minute=now.minute - now.minute % 10, second=0, microsecond=0)
    async with ctx.require_session_factory()() as session, session.begin():
        if not ctx.settings.LOG_PAYMENT_FAILURES or not ctx.settings.LOG_CHAT_ID or not ctx.bot:
            await session.execute(text("DELETE FROM admin_payment_failure_windows"))
            return
        # Stale outages should not fill the chat on worker restart.
        await session.execute(
            text("DELETE FROM admin_payment_failure_windows WHERE window_start < :cutoff"),
            {"cutoff": boundary - timedelta(hours=1)},
        )
        row = (
            (
                await session.execute(
                    text("""
            SELECT provider, window_start, failures, payment_id, reason
            FROM admin_payment_failure_windows WHERE window_start < :boundary
            ORDER BY window_start, provider LIMIT 1 FOR UPDATE SKIP LOCKED
        """),
                    {"boundary": boundary},
                )
            )
            .mappings()
            .first()
        )
        if row is None:
            return
        message = ctx.require_i18n().gettext(
            ctx.settings.DEFAULT_LANGUAGE,
            "log_payment_failure_window",
            provider=escape(str(row["provider"])),
            count=row["failures"],
            payment_id=row["payment_id"],
            reason=escape(str(row["reason"])[:128]),
            start=row["window_start"].astimezone(UTC).strftime("%H:%M"),
        )
        await ctx.bot.send_message(
            ctx.settings.LOG_CHAT_ID,
            message,
            parse_mode="HTML",
            message_thread_id=ctx.settings.LOG_PAYMENTS_THREAD_ID or ctx.settings.LOG_THREAD_ID,
        )
        await session.execute(
            text(
                "DELETE FROM admin_payment_failure_windows "
                "WHERE provider=:provider AND window_start=:start"
            ),
            {"provider": row["provider"], "start": row["window_start"]},
        )


async def run_admin_payment_failure_log(ctx: PluginContext) -> None:
    while True:
        try:
            await deliver_window(ctx)
        except Exception:
            logger.exception("Could not deliver the admin payment failure summary")
        await asyncio.sleep(15)
