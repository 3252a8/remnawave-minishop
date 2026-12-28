"""The shop's look moves into themes on the first start of a core with the editor.

The move itself is ``config.theme_packages.settings_move``; this runs it with the
shop's settings, names the new themes in the shop's language and keeps the setting
of the active theme in step with the catalogue (the admin panel's save does the same).
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable
from pathlib import Path

from sqlalchemy.orm import sessionmaker

from bot.services.builder_common.keys import unique_key
from bot.services.settings_override_service import update_overrides
from config.settings import Settings
from config.theme_packages.builder_revisions import KEY_LIMIT
from config.theme_packages.models import BUILTINS, PackageError
from config.theme_packages.settings_move import MoveResult, ShopLook, move_shop_settings
from config.webapp_themes_models import WebappTheme

logger = logging.getLogger(__name__)

# The name of a theme made of a built-in one, from the built-in's name.
Translate = Callable[[str], str]


def _make_key(base: str, used: Callable[[str], bool]) -> str | None:
    key: str | None = unique_key(
        [f"{base}-own"], used, reserved=BUILTINS, limit=KEY_LIMIT, fallback="theme"
    )
    return key


def run_settings_move(settings: Settings, translate: Translate) -> MoveResult | None:
    """The move with the shop's settings; ``None`` when it was done before."""
    root = Path(settings.WEBAPP_THEMES_DIR).expanduser()
    language = (settings.DEFAULT_LANGUAGE or "en").split("-")[0]
    shop = ShopLook(
        primary_accent=settings.WEBAPP_PRIMARY_COLOR or "#00fe7a",
        compact_home=bool(settings.WEBAPP_COMPACT_HOME_ENABLED),
        bonus_list_open=not settings.WEBAPP_REFERRAL_BONUS_LIST_COLLAPSIBLE,
        default_theme=settings.WEBAPP_DEFAULT_THEME,
    )

    def name_for(theme: WebappTheme) -> str:
        return translate(theme.names.get(language) or theme.names.get("en") or theme.key)

    return move_shop_settings(root, shop, name_for, _make_key)


async def move_settings_into_themes(
    settings: Settings, session_factory: sessionmaker, translate: Translate
) -> MoveResult | None:
    """Runs the move once at start; a failure is logged and tried at the next start."""
    try:
        result = await asyncio.to_thread(run_settings_move, settings, translate)
    except (OSError, PackageError):
        logger.warning("The shop's look could not move into themes yet", exc_info=True)
        return None
    except Exception:
        # A theme the move cannot take must not keep the whole shop from starting.
        logger.exception("The shop's look could not move into themes")
        return None
    if result is None:
        return None
    if result.moved or result.revised or result.overridden:
        logger.info(
            "The shop's look moved into themes: built-ins %s, revised %s, overridden %s",
            result.moved,
            result.revised,
            result.overridden,
        )
    for key, names in result.evened.items():
        logger.warning(
            "Theme %s: %s are the theme's now, as its opening scheme had them", key, names
        )
    for key, reason in result.kept.items():
        logger.warning("Theme %s kept the shop's changes where they were: %s", key, reason)
    if result.active:
        saved = await update_overrides(
            settings,
            session_factory,
            updates={"WEBAPP_DEFAULT_THEME": result.active},
            deletes=[],
        )
        if not saved.get("ok"):
            logger.error("The active theme %s was not saved: %s", result.active, saved)
    return result
