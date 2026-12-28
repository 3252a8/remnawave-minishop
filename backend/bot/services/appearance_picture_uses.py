"""Where an uploaded picture of the media library stands besides the purchase templates.

A theme names a picture by its address (``builder.json``, its own sheet); the theme's
package keeps no copy of it, so a picture deleted from the library is gone from the
theme. Its current revision and its draft hold the picture back; an older revision
does not, it is only named: a rollback to it would show an empty place. A tariff's look
(``appearance.picture``) holds it back too: it is changed in «Tariffs». So does a payment
button whose icon it is: that is chosen in the settings of the payment system.

The files are searched as text, as templates are: a theme this version cannot read
still names its pictures.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

from bot.payment_providers import iter_provider_specs, resolve_provider_presentation
from config.checkout_art import CHECKOUT_LAYOUT_ASSET_URL
from config.tariffs_config import TariffsConfig
from config.theme_packages.builder import BUILDER_FILENAME
from config.theme_packages.builder_revisions import DRAFTS_DIR
from config.theme_packages.models import PackageError
from config.theme_packages.paths import confined
from config.theme_packages.registry import read_registry

logger = logging.getLogger(__name__)

ThemePlace = Literal["current", "draft", "revision"]
# What keeps a picture: a revision customers may see now, or the editor's draft.
BLOCKING_PLACES: frozenset[ThemePlace] = frozenset({"current", "draft"})


@dataclass(frozen=True)
class ThemeUse:
    key: str
    names: dict[str, str] = field(hash=False)
    place: ThemePlace


@dataclass(frozen=True)
class TariffUse:
    key: str
    names: dict[str, str] = field(hash=False)


@dataclass(frozen=True)
class PaymentUse:
    key: str
    names: dict[str, str] = field(hash=False)


def _named(path: Path) -> set[str]:
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return set()
    return {match[1] for match in CHECKOUT_LAYOUT_ASSET_URL.finditer(text)}


def _draft_names(path: Path) -> dict[str, str]:
    """The name a draft gives its theme: the one it will have once saved."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, ValueError):
        return {}
    builder = data.get("builder") if isinstance(data, dict) else None
    name = builder.get("name") if isinstance(builder, dict) else None
    return {"ru": name, "en": name} if isinstance(name, str) and name.strip() else {}


def _package_files(folder: Path) -> list[Path]:
    """The theme's settings and its own sheets: where a theme names a picture."""
    if not folder.is_dir():
        return []
    return [folder / BUILDER_FILENAME, *sorted(folder.glob("*.css"))]


def theme_uses(root: Path, *, strict: bool = False) -> dict[str, list[ThemeUse]]:
    """The themes that name each picture, by its SHA-256, and where they name it.

    A registry that cannot be read names nothing for the list; ``strict`` (a deletion)
    raises its ``PackageError`` instead: what themes keep is not known then.
    """

    found: dict[str, list[ThemeUse]] = {}

    def add(paths: list[Path], use: ThemeUse) -> None:
        for sha256 in set().union(*(_named(path) for path in paths)) if paths else set():
            uses = found.setdefault(sha256, [])
            if use not in uses:
                uses.append(use)

    if not root.is_dir():
        return found
    try:
        state = read_registry(root)
    except PackageError:
        logger.warning("Theme registry unreadable; pictures are not checked against themes")
        if strict:
            raise
        return found
    names: dict[str, dict[str, str]] = {}
    for key, entry in state.entries.items():
        names[key] = dict(entry.original.names)
        add(
            _package_files(confined(root, f"_packages/{entry.digest}")),
            ThemeUse(key, names[key], "current"),
        )
        for version in entry.history:
            if version.digest != entry.digest:
                add(
                    _package_files(confined(root, f"_packages/{version.digest}")),
                    ThemeUse(key, names[key], "revision"),
                )
    drafts = confined(root, DRAFTS_DIR)
    for path in sorted(drafts.glob("*.json")) if drafts.is_dir() else []:
        add([path], ThemeUse(path.stem, names.get(path.stem) or _draft_names(path), "draft"))
    return found


def tariff_uses(tariffs: TariffsConfig | None) -> dict[str, list[TariffUse]]:
    """The tariffs whose look (``appearance.picture``) is each uploaded picture, by SHA-256."""

    found: dict[str, list[TariffUse]] = {}
    for tariff in tariffs.tariffs if tariffs else []:
        picture = tariff.appearance.picture if tariff.appearance else None
        match = CHECKOUT_LAYOUT_ASSET_URL.fullmatch(picture or "")
        if match:
            found.setdefault(match[1], []).append(TariffUse(tariff.key, dict(tariff.names)))
    return found


def payment_uses(settings: Any) -> dict[str, list[PaymentUse]]:
    """The payment buttons whose icon is each uploaded picture, by SHA-256.

    A button switched off now keeps its icon: it shows again once the button does.
    """

    found: dict[str, list[PaymentUse]] = {}
    for spec in iter_provider_specs():
        shown = {
            language: resolve_provider_presentation(spec, settings, language=language)
            for language in ("ru", "en")
        }
        match = CHECKOUT_LAYOUT_ASSET_URL.fullmatch(shown["en"].webapp_icon_url or "")
        if match:
            names = {language: button.webapp_label for language, button in shown.items()}
            found.setdefault(match[1], []).append(PaymentUse(spec.id, names))
    return found
