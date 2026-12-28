"""The purchase templates of a theme's package (`checkout/<name>.json`), read without a store.

The installation of a theme (`checkout_layout_theme.py`) and the author's command
(`python -m config.theme_packages validate`) check them here, so both name the same file and
the same reason.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, NamedTuple

from pydantic import ValidationError

from bot.services.appearance_assets import (
    CheckoutAsset,
    CheckoutAssetError,
    prepare_checkout_asset,
)
from bot.services.checkout_layout_schema import CheckoutLayoutDraft
from bot.services.checkout_layouts import (
    CheckoutLayoutError,
    error_from_validation,
    is_builtin,
    resolve_layout,
)

TEMPLATES_FOLDER = "checkout"
MAX_THEME_LAYOUTS = 20
_PICTURE_FILE = re.compile(r"^checkout/[A-Za-z0-9_.-]{1,80}\.(?:png|jpe?g|webp|svg)$")
_KEY = re.compile(r"[^a-z0-9_-]+")


class RefusedTemplateFile(NamedTuple):
    """A file of `checkout/` the shop does not take, and why."""

    file: str
    reason: str


class ThemeTemplate(NamedTuple):
    # Keep the original file stem for updates. Several names can produce the same key.
    stem: str
    key: str
    draft: CheckoutLayoutDraft
    pictures: list[CheckoutAsset]


class ThemeTemplates(NamedTuple):
    templates: list[ThemeTemplate]
    refused: list[RefusedTemplateFile]


def read_theme_templates(folder: Path) -> ThemeTemplates:
    """The templates of a package that can be installed and the files that cannot.

    A picture that is missing or not taken leaves its place in the template empty.
    """

    out = ThemeTemplates([], [])
    source = folder / TEMPLATES_FOLDER
    files = sorted(source.glob("*.json")) if source.is_dir() else []
    for path in files[MAX_THEME_LAYOUTS:]:
        reason = f"a theme brings at most {MAX_THEME_LAYOUTS} templates"
        out.refused.append(RefusedTemplateFile(_name(path), reason))
    for path in files[:MAX_THEME_LAYOUTS]:
        key = _KEY.sub("-", path.stem.lower()).strip("-")[:40] or "theme"
        pictures: dict[str, CheckoutAsset | None] = {}
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(raw, dict):
                raise CheckoutLayoutError("", "a template is a JSON object")
            data = _with_pictures(folder, raw, pictures, out.refused)
            draft = CheckoutLayoutDraft.model_validate(data)
            if draft.based_on is not None and not is_builtin(draft.based_on):
                raise CheckoutLayoutError(
                    "based_on", f"no such built-in template: {draft.based_on}"
                )
            resolve_layout(draft, key=key)
        except (OSError, ValueError) as exc:
            out.refused.append(RefusedTemplateFile(_name(path), _reason(exc)))
            continue
        kept = [asset for asset in pictures.values() if asset is not None]
        out.templates.append(ThemeTemplate(path.stem, key, draft, kept))
    return out


def _name(path: Path) -> str:
    return f"{TEMPLATES_FOLDER}/{path.name}"


def _reason(exc: Exception) -> str:
    if isinstance(exc, ValidationError):
        exc = error_from_validation(exc)
    if isinstance(exc, CheckoutLayoutError):
        return f"{exc.path}: {exc.message}" if exc.path else exc.message
    if isinstance(exc, json.JSONDecodeError):
        return f"not valid JSON: line {exc.lineno}, column {exc.colno}: {exc.msg}"
    if isinstance(exc, UnicodeError):
        return "not a UTF-8 text"
    return str(exc)[:300]


def _with_pictures(
    folder: Path,
    value: Any,
    pictures: dict[str, CheckoutAsset | None],
    refused: list[RefusedTemplateFile],
) -> Any:
    """The template with the pictures of the package named by their address in the shop."""

    if isinstance(value, dict):
        return {key: _with_pictures(folder, item, pictures, refused) for key, item in value.items()}
    if isinstance(value, list):
        return [_with_pictures(folder, item, pictures, refused) for item in value]
    if not isinstance(value, str) or not _PICTURE_FILE.fullmatch(value):
        return value
    if value not in pictures:
        try:
            pictures[value] = prepare_checkout_asset(
                (folder / value).read_bytes(), filename=Path(value).name
            )
        except CheckoutAssetError as exc:
            pictures[value] = None
            refused.append(RefusedTemplateFile(value, str(exc) or exc.code))
        except OSError:
            pictures[value] = None
            refused.append(RefusedTemplateFile(value, "no such picture in the package"))
    asset = pictures[value]
    return asset.url if asset else None
