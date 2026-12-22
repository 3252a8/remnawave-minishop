import asyncio
import logging
import os
import shutil
import subprocess
import tempfile
import time
from collections.abc import Iterable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path

from aiogram import Bot
from aiogram.exceptions import TelegramEntityTooLarge
from aiogram.types import FSInputFile
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.orm import sessionmaker

from bot.infra.redis import redis_lock
from bot.services.backup_archive import (
    BACKUP_APP_ID,
    BACKUP_FILENAME_PREFIX,
    BACKUP_FORMAT_VERSION,
    BACKUP_TARIFFS_CONFIG_MEMBER,
    attach_archive_integrity,
    backup_filename_timestamp,
    build_file_records,
    write_manifest,
    write_zip_from_directory,
)
from bot.services.backup_restore_db import applied_migration_ids
from bot.services.backup_telegram import needs_backup_parts, send_backup_parts
from bot.utils.app_version import resolve_app_version
from config.settings import Settings
from db.database_setup import DB_INIT_ADVISORY_LOCK_ID

logger = logging.getLogger(__name__)

COMPOSE_MARKER_FILES = {
    "compose.yaml",
    "compose.yml",
    "docker-compose.yaml",
    "docker-compose.yml",
}
DEFAULT_COMPOSE_EXCLUDED_DIRS = {
    ".git",
    ".pytest_cache",
    ".ruff_cache",
    "__pycache__",
    "backups",
    "node_modules",
    "postgres-data",
    "redis-data",
    "shop-data",
}
BACKUP_RUNTIME_SETTING_KEYS = {
    "BACKUP_ENABLED",
    "BACKUP_CHAT_ID",
    "BACKUP_THREAD_ID",
    "BACKUP_INTERVAL_SECONDS",
    "BACKUP_LOCAL_RETENTION",
    "BACKUP_POSTGRES_DUMP_ENABLED",
    "BACKUP_PG_DUMP_PATH",
    "BACKUP_PG_DUMP_TIMEOUT_SECONDS",
    "BACKUP_COMPOSE_ENABLED",
    "BACKUP_COMPOSE_SOURCE_DIR",
    "BACKUP_COMPOSE_EXCLUDE_DIRS",
}
TELEGRAM_DOCUMENT_CAPTION_LIMIT = 1024
TELEGRAM_WARNING_DETAIL_LIMIT = 6
TELEGRAM_WARNING_LINE_LIMIT = 220


@dataclass
class BackupResult:
    archive_path: Path
    started_at: datetime
    completed_at: datetime
    db_dump_included: bool
    compose_files_count: int
    size_bytes: int
    warnings: list[str] = field(default_factory=list)

    def to_payload(self) -> dict[str, object]:
        return {
            "archive_name": self.archive_path.name,
            "archive_path": str(self.archive_path),
            "started_at": self.started_at.isoformat(),
            "completed_at": self.completed_at.isoformat(),
            "db_dump_included": self.db_dump_included,
            "compose_files_count": self.compose_files_count,
            "size_bytes": self.size_bytes,
            "warnings": self.warnings,
        }


class BackupWorker:
    SETTINGS_REFRESH_SECONDS = 60

    def __init__(
        self, settings: Settings, bot: Bot | None, session_factory: sessionmaker | None = None
    ) -> None:
        self.settings = settings
        self.bot = bot
        self.session_factory = session_factory

    async def run(self) -> None:
        while True:
            await self._refresh_settings()
            if not self.settings.BACKUP_ENABLED:
                await asyncio.sleep(self.SETTINGS_REFRESH_SECONDS)
                continue

            interval = self._interval_seconds()
            delay_seconds = self._seconds_until_next_slot(interval)
            if delay_seconds > 0:
                should_run = await self._sleep_until_next_slot(delay_seconds, interval)
                if not should_run:
                    continue

            await self._refresh_settings()
            if not self.settings.BACKUP_ENABLED:
                continue

            try:
                ttl_seconds = max(
                    60,
                    int(getattr(self.settings, "BACKUP_LOCK_TTL_SECONDS", 7200) or 7200),
                )
                async with redis_lock(
                    self.settings,
                    "backup-worker",
                    ttl_seconds=ttl_seconds,
                ) as acquired:
                    if acquired:
                        started = time.monotonic()
                        result = await self.create_and_send_backup()
                        logger.info(
                            "metric worker_tick_duration_seconds=%.3f worker=backup size_bytes=%s",
                            time.monotonic() - started,
                            result.size_bytes,
                        )
                    else:
                        logger.info(
                            "Backup worker tick skipped because another worker holds the lock"
                        )
            except Exception as exc:
                logger.exception("Backup worker tick failed")
                await self._notify_failure(exc)

    async def create_and_send_backup(
        self, *, backup_type: str = "scheduled", tolerate_delivery_failure: bool = False
    ) -> BackupResult:
        result = await self.create_backup(backup_type=backup_type)
        try:
            await self.send_backup(result)
        except Exception:
            if not tolerate_delivery_failure:
                raise
            from bot.middlewares.i18n import get_i18n_instance

            logger.exception("Backup created but Telegram delivery failed")
            result.warnings.append(
                get_i18n_instance().gettext(
                    self.settings.DEFAULT_LANGUAGE, "backup_created_delivery_failed"
                )
            )
        finally:
            self.prune_old_backups()
        return result

    async def create_backup(
        self,
        *,
        backup_type: str = "scheduled",
        force_database: bool = False,
    ) -> BackupResult:
        started_at = datetime.now(UTC)
        stamp = backup_filename_timestamp()
        archive_name = f"{BACKUP_FILENAME_PREFIX}{stamp}.zip"
        backup_dir, archive_path = await asyncio.to_thread(
            self._prepare_backup_paths,
            archive_name,
        )

        with tempfile.TemporaryDirectory(
            prefix=f"{BACKUP_FILENAME_PREFIX}{stamp}-",
            dir=backup_dir,
        ) as tmp:
            staging_dir = Path(tmp) / "contents"
            staging_dir.mkdir()
            warnings: list[str] = []
            db_dump_included = False
            tariffs_config_included = False
            compose_files_count = 0
            database_metadata: dict[str, object] = {}

            if force_database or self.settings.BACKUP_POSTGRES_DUMP_ENABLED:
                dump_dir = staging_dir / "database"
                dump_dir.mkdir(parents=True, exist_ok=True)
                dump_path = dump_dir / f"{self.settings.POSTGRES_DB}.dump"
                database_metadata = await self._dump_database(
                    dump_path, scheduled=backup_type == "scheduled"
                )
                db_dump_included = True
                tariffs_config_included = self._stage_tariffs_config(staging_dir, warnings)

            if self.settings.BACKUP_COMPOSE_ENABLED:
                compose_files_count = self._stage_compose_source(staging_dir / "compose", warnings)

            from config.theme_packages.backup import snapshot_themes

            themes_included = await asyncio.to_thread(
                snapshot_themes,
                Path(self.settings.WEBAPP_THEMES_DIR),
                staging_dir / "config/themes",
            )
            from bot.plugins.package_backup import snapshot_packages
            from bot.plugins.packages import package_root

            plugin_packages_included = await asyncio.to_thread(
                snapshot_packages,
                package_root(),
                staging_dir / "config/plugin-store",
                reference_image_package=backup_type == "scheduled",
            )
            completed_at = datetime.now(UTC)
            from bot.plugins.extensions.backups import snapshot_extensions
            from bot.services.panel_identity_match import panel_origin_url

            extension_snapshot = await asyncio.to_thread(snapshot_extensions, staging_dir)
            manifest = {
                "extensions": extension_snapshot,
                "app": BACKUP_APP_ID,
                "format_version": BACKUP_FORMAT_VERSION,
                "type": str(backup_type or "scheduled"),
                "minishop_version": resolve_app_version(),
                "database_metadata": database_metadata,
                "panel_origin_url": panel_origin_url(self.settings.PANEL_API_URL),
                "created_at": completed_at.isoformat(),
                "created_at_local": completed_at.astimezone().isoformat(),
                "postgres": {
                    "host": self.settings.POSTGRES_HOST,
                    "port": self.settings.POSTGRES_PORT,
                    "database": self.settings.POSTGRES_DB,
                    "user": self.settings.POSTGRES_USER,
                    "dump_format": "pg_dump custom",
                    "included": db_dump_included,
                },
                "compose": {
                    "source_dir": self.settings.BACKUP_COMPOSE_SOURCE_DIR,
                    "included": compose_files_count > 0,
                    "files_count": compose_files_count,
                },
                "tariffs_config": {
                    "source_path": self.settings.TARIFFS_CONFIG_PATH,
                    "archive_path": BACKUP_TARIFFS_CONFIG_MEMBER,
                    "included": tariffs_config_included,
                },
                "themes": {"included": themes_included, "archive_path": "config/themes"},
                "plugin_packages": {
                    "included": plugin_packages_included,
                    "archive_path": "config/plugin-store",
                },
                "warnings": warnings,
            }
            tmp_archive = Path(tmp) / "archive.zip"

            def pack() -> None:
                attach_archive_integrity(manifest, file_records=build_file_records(staging_dir))
                write_manifest(staging_dir, manifest)
                write_zip_from_directory(staging_dir, tmp_archive)

            # Join the writer before releasing its temporary files, also on cancellation.
            with ThreadPoolExecutor(max_workers=1) as executor:
                await asyncio.get_running_loop().run_in_executor(executor, pack)
            archive_path = self._unique_archive_path(archive_path)
            tmp_archive.replace(archive_path)

        if self.session_factory is not None:
            from bot.plugins.extensions.backups import queue_uploads
            from bot.plugins.spec import PluginContext

            await queue_uploads(
                PluginContext(settings=self.settings, session_factory=self.session_factory),
                archive_path,
            )
        return BackupResult(
            archive_path=archive_path,
            started_at=started_at,
            completed_at=completed_at,
            db_dump_included=db_dump_included,
            compose_files_count=compose_files_count,
            size_bytes=archive_path.stat().st_size,
            warnings=warnings,
        )

    def _unique_archive_path(self, archive_path: Path) -> Path:
        if not archive_path.exists():
            return archive_path
        for index in range(2, 1000):
            candidate = archive_path.with_name(f"{archive_path.stem}-{index}{archive_path.suffix}")
            if not candidate.exists():
                return candidate
        raise RuntimeError("Could not allocate a unique backup archive filename")

    def _prepare_backup_paths(self, archive_name: str) -> tuple[Path, Path]:
        backup_dir = Path(self.settings.BACKUP_DIR).expanduser()
        backup_dir.mkdir(parents=True, exist_ok=True)
        archive_path = self._unique_archive_path(backup_dir / archive_name)
        return backup_dir, archive_path

    async def _dump_database(self, dump_path: Path, *, scheduled: bool) -> dict[str, object]:
        engine = create_async_engine(self.settings.DATABASE_URL, isolation_level="REPEATABLE READ")
        try:
            async with engine.connect() as connection:
                await connection.execute(
                    text("SELECT pg_advisory_lock_shared(:key)"),
                    {"key": DB_INIT_ADVISORY_LOCK_ID},
                )
                await connection.commit()
                try:
                    async with connection.begin():
                        # Start the snapshot only after any concurrent migration has finished.
                        snapshot = str(await connection.scalar(text("SELECT pg_export_snapshot()")))
                        revisions = sorted(await connection.run_sync(applied_migration_ids))
                        server_version = str(await connection.scalar(text("SHOW server_version")))
                        await asyncio.to_thread(
                            self._run_pg_dump, dump_path, snapshot, scheduled=scheduled
                        )
                        return {"migration_ids": revisions, "postgres_version": server_version}
                finally:
                    await connection.execute(
                        text("SELECT pg_advisory_unlock_shared(:key)"),
                        {"key": DB_INIT_ADVISORY_LOCK_ID},
                    )
        finally:
            await engine.dispose()

    def _run_pg_dump(self, dump_path: Path, snapshot: str, *, scheduled: bool) -> None:
        pg_dump_path = str(self.settings.BACKUP_PG_DUMP_PATH or "pg_dump")
        if shutil.which(pg_dump_path) is None and Path(pg_dump_path).name == pg_dump_path:
            raise RuntimeError(
                "pg_dump executable was not found. Rebuild the worker image with "
                "PostgreSQL client tools."
            )

        env = os.environ.copy()
        env["PGPASSWORD"] = self.settings.POSTGRES_PASSWORD
        command = [
            pg_dump_path,
            "-h",
            self.settings.POSTGRES_HOST,
            "-p",
            str(self.settings.POSTGRES_PORT),
            "-U",
            self.settings.POSTGRES_USER,
            "-d",
            self.settings.POSTGRES_DB,
            "--format=custom",
            f"--snapshot={snapshot}",
            "--no-owner",
            "--no-privileges",
            "--file",
            str(dump_path),
        ]
        if scheduled:
            # Keep the table, constraints and all user records. Only the cached
            # Telegram images can be fetched again after a restore.
            command.append("--exclude-table-data=public.user_telegram_avatars")
        timeout = max(30, int(self.settings.BACKUP_PG_DUMP_TIMEOUT_SECONDS or 1800))
        result = subprocess.run(
            command,
            check=False,
            capture_output=True,
            env=env,
            text=True,
            timeout=timeout,
        )
        if result.returncode != 0:
            stderr = (result.stderr or result.stdout or "").strip()
            raise RuntimeError(f"pg_dump failed with exit code {result.returncode}: {stderr[:500]}")

    def _stage_compose_source(self, target_dir: Path, warnings: list[str]) -> int:
        source_raw = (self.settings.BACKUP_COMPOSE_SOURCE_DIR or "").strip()
        if not source_raw:
            warnings.append(
                "Compose source directory is not configured. Set "
                "BACKUP_COMPOSE_SOURCE_DIR or mount the compose folder into the backup container."
            )
            return 0

        source_dir = Path(source_raw).expanduser()
        if not source_dir.exists() or not source_dir.is_dir():
            warnings.append(
                "If manual backup includes compose but scheduled backup does not, recreate "
                "the worker service with the compose-source mount. Compose source directory "
                f"is unavailable in this container: {source_dir}"
            )
            return 0

        if not any((source_dir / marker).is_file() for marker in COMPOSE_MARKER_FILES):
            warnings.append(
                "Check that COMPOSE_BACKUP_SOURCE points to the folder with docker-compose.yml. "
                f"Compose source directory has no compose file marker: {source_dir}"
            )

        excluded_dirs = self._compose_excluded_dirs()
        from bot.plugins.packages import package_root

        package_roots = (
            Path(self.settings.WEBAPP_THEMES_DIR).expanduser().resolve(),
            package_root().resolve(),
        )
        files_count = 0
        target_dir.mkdir(parents=True, exist_ok=True)

        for path in source_dir.rglob("*"):
            relative = path.relative_to(source_dir)
            if any(part in excluded_dirs for part in relative.parts):
                continue
            if path.is_dir() or path.is_symlink():
                continue
            if any(path.resolve().is_relative_to(root) for root in package_roots):
                continue
            if path.name.startswith(f"{BACKUP_FILENAME_PREFIX}") and path.suffix == ".zip":
                continue
            destination = target_dir / relative
            destination.parent.mkdir(parents=True, exist_ok=True)
            try:
                shutil.copy2(path, destination)
                files_count += 1
            except OSError as exc:
                warnings.append(f"Skipped compose file {relative.as_posix()}: {exc}")

        return files_count

    def _stage_tariffs_config(self, staging_dir: Path, warnings: list[str]) -> bool:
        source_raw = str(self.settings.TARIFFS_CONFIG_PATH or "").strip()
        if not source_raw:
            return False

        source_path = Path(source_raw).expanduser()
        if not source_path.is_file():
            return False

        destination = staging_dir.joinpath(*BACKUP_TARIFFS_CONFIG_MEMBER.split("/"))
        destination.parent.mkdir(parents=True, exist_ok=True)
        try:
            shutil.copy2(source_path, destination)
        except OSError as exc:
            warnings.append(f"Skipped tariffs config {source_path}: {exc}")
            return False
        return True

    def _compose_excluded_dirs(self) -> set[str]:
        configured = self._split_csv(self.settings.BACKUP_COMPOSE_EXCLUDE_DIRS)
        # Dedicated snapshots already preserve installed themes and selected plugins. Keep restore's
        # shared exclusions unchanged so older compose-only snapshots remain usable.
        return DEFAULT_COMPOSE_EXCLUDED_DIRS | {"plugin-store", "themes"} | set(configured)

    @staticmethod
    def _split_csv(value: str | None) -> list[str]:
        if not value:
            return []
        return [item.strip() for item in value.split(",") if item.strip()]

    async def send_backup(self, result: BackupResult) -> None:
        if self.bot is None:
            logger.info("Backup archive retained locally at %s", result.archive_path)
            return
        chat_id = self._target_chat_id()
        if chat_id is None:
            logger.warning(
                "Backup archive created at %s but BACKUP_CHAT_ID/LOG_CHAT_ID is not configured",
                result.archive_path,
            )
            return

        part_bytes: int | None = None
        if not needs_backup_parts(result.archive_path):
            try:
                await self.bot.send_document(
                    chat_id=chat_id,
                    document=FSInputFile(result.archive_path),
                    caption=self._caption(result),
                    message_thread_id=self._target_thread_id(),
                    request_timeout=180,
                )
                return
            except TelegramEntityTooLarge:
                logger.warning("Telegram rejected backup ZIP; sending checksummed parts")
                part_bytes = max(1, result.archive_path.stat().st_size // 2)
        await send_backup_parts(
            self.bot,
            result.archive_path,
            chat_id=chat_id,
            thread_id=self._target_thread_id(),
            caption=self._caption(result),
            language=self.settings.DEFAULT_LANGUAGE,
            part_bytes=part_bytes,
        )

    def prune_old_backups(self) -> None:
        retention = int(getattr(self.settings, "BACKUP_LOCAL_RETENTION", 3) or 0)
        if retention <= 0:
            return

        backup_dir = Path(self.settings.BACKUP_DIR).expanduser()
        archives = sorted(
            backup_dir.glob(f"{BACKUP_FILENAME_PREFIX}*.zip"),
            key=lambda path: path.stat().st_mtime,
            reverse=True,
        )
        for archive in archives[retention:]:
            try:
                archive.unlink()
            except OSError:
                logger.exception("Failed to delete old backup archive %s", archive)

    def _target_chat_id(self) -> int | None:
        value = self.settings.BACKUP_CHAT_ID or self.settings.LOG_CHAT_ID
        return int(value) if value is not None else None

    def _target_thread_id(self) -> int | None:
        value = self.settings.BACKUP_THREAD_ID or self.settings.LOG_THREAD_ID
        return int(value) if value is not None else None

    def _caption(self, result: BackupResult) -> str:
        completed_at = result.completed_at.astimezone()
        lines = [
            "Remnawave Minishop backup",
            f"Created: {completed_at.strftime('%Y-%m-%d %H:%M:%S %Z')}",
            f"Database dump: {'yes' if result.db_dump_included else 'no'}",
            f"Compose files: {result.compose_files_count}",
            f"Archive size: {self._human_size(result.size_bytes)}",
        ]
        if result.warnings:
            lines.append(f"Warnings ({len(result.warnings)}):")
            for index, warning in enumerate(
                result.warnings[:TELEGRAM_WARNING_DETAIL_LIMIT],
                start=1,
            ):
                lines.append(f"{index}. {self._caption_warning(warning)}")
            hidden_count = len(result.warnings) - TELEGRAM_WARNING_DETAIL_LIMIT
            if hidden_count > 0:
                lines.append(f"... and {hidden_count} more warning(s)")
        return self._fit_caption(lines)

    @staticmethod
    def _caption_warning(warning: str) -> str:
        text = " ".join(str(warning or "").split())
        if len(text) <= TELEGRAM_WARNING_LINE_LIMIT:
            return text
        return f"{text[: TELEGRAM_WARNING_LINE_LIMIT - 1].rstrip()}..."

    @staticmethod
    def _fit_caption(lines: list[str]) -> str:
        caption = "\n".join(lines)
        if len(caption) <= TELEGRAM_DOCUMENT_CAPTION_LIMIT:
            return caption
        suffix = "\n... caption truncated"
        return f"{caption[: TELEGRAM_DOCUMENT_CAPTION_LIMIT - len(suffix)].rstrip()}{suffix}"

    @staticmethod
    def _human_size(size_bytes: int) -> str:
        units: Iterable[str] = ("B", "KB", "MB", "GB")
        size = float(size_bytes)
        unit = "B"
        for unit in units:
            if size < 1024 or unit == "GB":
                break
            size /= 1024
        if unit == "B":
            return f"{int(size)} {unit}"
        return f"{size:.1f} {unit}"

    async def refresh_settings(self) -> None:
        await self._refresh_settings()

    async def _refresh_settings(self) -> None:
        if self.session_factory is None:
            return
        try:
            from bot.services.settings_override_service import refresh_overrides_from_db

            await refresh_overrides_from_db(
                self.settings,
                self.session_factory,
                keys=BACKUP_RUNTIME_SETTING_KEYS,
            )
        except Exception:
            logger.exception("Failed to refresh backup settings from DB")

    def _interval_seconds(self) -> int:
        try:
            interval = int(self.settings.BACKUP_INTERVAL_SECONDS or 0)
        except (TypeError, ValueError):
            interval = 0
        return max(60, interval)

    def _seconds_until_next_slot(self, interval_seconds: int) -> float:
        now = datetime.now().astimezone()
        if interval_seconds <= 0:
            return 0.0
        if interval_seconds <= 24 * 60 * 60:
            midnight = now.replace(hour=0, minute=0, second=0, microsecond=0)
            elapsed = (now - midnight).total_seconds()
            remainder = elapsed % interval_seconds
        else:
            remainder = time.time() % interval_seconds
        if remainder < 0.5:
            return 0.0
        return max(0.0, interval_seconds - remainder)

    async def _sleep_until_next_slot(self, delay_seconds: float, interval_seconds: int) -> bool:
        deadline = datetime.now(UTC) + timedelta(seconds=delay_seconds)
        while True:
            remaining = (deadline - datetime.now(UTC)).total_seconds()
            if remaining <= 0:
                return True
            await asyncio.sleep(min(remaining, self.SETTINGS_REFRESH_SECONDS))
            await self._refresh_settings()
            if not self.settings.BACKUP_ENABLED:
                return False
            if self._interval_seconds() != interval_seconds:
                return False

    async def _notify_failure(self, exc: Exception) -> None:
        if self.bot is None:
            return
        chat_id = self._target_chat_id()
        if chat_id is None:
            return
        try:
            await self.bot.send_message(
                chat_id=chat_id,
                text=(
                    f"Remnawave Minishop backup failed: {type(exc).__name__}. Check worker logs."
                ),
                message_thread_id=self._target_thread_id(),
            )
        except Exception:
            logger.exception("Failed to send backup failure notification")
