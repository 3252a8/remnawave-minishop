"""File-backed loading, writing and default seeding of Web App theme descriptors.

Split out of ``webapp_themes_config`` (which re-exports this surface).
"""

from __future__ import annotations

import contextlib
import json
import logging
import re
import time
import uuid
from pathlib import Path
from typing import Any

from .theme_packages.builder import (
    BUILDER_FILENAME,
    ThemeBuilder,
    read_builder,
)
from .theme_packages.builder_entry import short_descriptor, theme_entry
from .theme_packages.models import PackageError, Registry
from .theme_packages.paths import registry_lock
from .theme_packages.registry import (
    check_generation,
    effective_theme,
    legacy_preferences,
    read_registry,
    save_preferences,
    write_registry,
)
from .webapp_themes_models import (
    DEFAULT_THEME_KEYS,
    WebappTheme,
    WebappThemesConfig,
    _config_with_synced_default_flags,
    _safe_theme_key,
)

logger = logging.getLogger(__name__)

THEME_DESCRIPTOR_FILENAME = "theme.json"
DEFAULT_THEMES_SOURCE_DIR = Path(__file__).resolve().parents[1] / "bot" / "app" / "web" / "themes"


def _theme_builder(folder: Path) -> ThemeBuilder | None:
    """The ``builder.json`` next to a descriptor; a broken one is ignored with a warning."""
    try:
        return read_builder(folder)
    except (OSError, ValueError) as exc:
        logger.warning("Ignoring theme settings %s: %s", folder / BUILDER_FILENAME, exc)
        return None


def _with_builder(folder: Path, raw: Any) -> Any:
    """A descriptor with its folder's ``builder.json`` compiled in, if there is one."""
    builder = _theme_builder(folder) if isinstance(raw, dict) else None
    return theme_entry(raw, builder) if builder is not None else raw


def _theme_dir_path(theme_dir: str | Path, key: str) -> Path:
    safe_key = _safe_theme_key(key)
    if not safe_key:
        raise ValueError(f"invalid theme key: {key!r}")
    return Path(theme_dir).expanduser() / safe_key


def _theme_file_path(theme_dir: str | Path, key: str) -> Path:
    return _theme_dir_path(theme_dir, key) / THEME_DESCRIPTOR_FILENAME


def default_webapp_theme_css_files() -> dict[str, str]:
    """Read default theme CSS from repository files."""
    out: dict[str, str] = {}
    for key in DEFAULT_THEME_KEYS:
        source_dir = DEFAULT_THEMES_SOURCE_DIR / key
        for source_path in sorted(source_dir.rglob("*.css")):
            rel_path = Path(key) / source_path.relative_to(source_dir)
            try:
                content = source_path.read_text(encoding="utf-8")
            except OSError as exc:
                logger.warning(
                    "Default webapp theme CSS source file is missing: %s (%s)",
                    source_path,
                    exc,
                )
                continue
            out[rel_path.as_posix()] = content if content.endswith("\n") else f"{content}\n"
    return out


def default_webapp_theme_asset_file(rel_path: str | Path) -> tuple[bytes, str] | None:
    """Read a default theme asset from the repository theme folder."""
    relative = Path(rel_path)
    if relative.is_absolute() or len(relative.parts) < 2 or ".." in relative.parts:
        return None
    source_path = (DEFAULT_THEMES_SOURCE_DIR / relative).resolve()
    try:
        source_path.relative_to(DEFAULT_THEMES_SOURCE_DIR.resolve())
    except ValueError:
        return None
    try:
        return source_path.read_bytes(), source_path.suffix.lower()
    except OSError:
        return None


def default_webapp_theme_descriptors() -> dict[str, dict[str, Any]]:
    """Read default theme descriptors from repository files."""
    out: dict[str, dict[str, Any]] = {}
    for key in DEFAULT_THEME_KEYS:
        source_path = DEFAULT_THEMES_SOURCE_DIR / key / THEME_DESCRIPTOR_FILENAME
        try:
            raw = json.loads(source_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            logger.warning(
                "Default webapp theme descriptor is missing or invalid: %s (%s)",
                source_path,
                exc,
            )
            continue
        if not isinstance(raw, dict):
            continue
        safe_key = _safe_theme_key(str(raw.get("key") or source_path.parent.name))
        if safe_key:
            raw = _with_builder(source_path.parent, raw)
            raw["key"] = safe_key
            out[safe_key] = raw
    return out


def _theme_from_descriptor(path: Path, raw: Any) -> WebappTheme | None:
    if not isinstance(raw, dict):
        logger.warning("Ignoring theme descriptor %s: expected JSON object", path)
        return None
    data = dict(raw)
    data["key"] = data.get("key") or (
        path.parent.name if path.name == THEME_DESCRIPTOR_FILENAME else path.stem
    )
    safe_key = _safe_theme_key(str(data["key"]))
    if not safe_key:
        logger.warning("Ignoring theme descriptor %s: invalid theme key %r", path, data["key"])
        return None
    data["key"] = safe_key
    try:
        return WebappTheme.model_validate(data)
    except ValueError as exc:
        logger.warning("Ignoring theme descriptor %s: %s", path, exc)
        return None


def load_webapp_theme_file(path: str | Path) -> WebappTheme | None:
    theme_path = Path(path).expanduser()
    try:
        raw = json.loads(theme_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning("Failed to load webapp theme descriptor from %s: %s", theme_path, exc)
        return None
    return _theme_from_descriptor(theme_path, _with_builder(theme_path.parent, raw))


_CSS_COLOR_VALUE = re.compile(
    r"^(?:#[0-9a-f]{3,8}|(?:rgb|hsl|hwb|lab|lch|oklab|oklch|color)\(|var\(--|transparent$)",
    re.IGNORECASE,
)
_CSS_VARIABLE = re.compile(r"(?P<key>--[a-z][a-z0-9-]*)\s*:\s*(?P<value>[^;{}]+);", re.IGNORECASE)


def _theme_css_variables_by_variant(
    theme_root: Path, theme: WebappTheme
) -> dict[str, dict[str, str]]:
    """Return CSS variable maps for every declared theme variant."""
    if not theme.css_file:
        return {}
    css_relative = Path(theme.css_file)
    if len(css_relative.parts) >= 3 and css_relative.parts[0] == "revisions":
        css_path = theme_root / "_packages" / css_relative.parts[1] / Path(*css_relative.parts[2:])
    else:
        css_path = theme_root / theme.key / css_relative
    try:
        css = css_path.read_text(encoding="utf-8")
    except OSError:
        return {}

    def variables_for(selector: str) -> dict[str, str]:
        variables: dict[str, str] = {}
        for block in re.finditer(selector, css, re.IGNORECASE | re.DOTALL):
            for declaration in _CSS_VARIABLE.finditer(block.group("body")):
                key = declaration.group("key")
                value = declaration.group("value").strip()
                if _CSS_COLOR_VALUE.match(value):
                    variables[key] = value
        return variables

    base = variables_for(rf"\.theme-key-{re.escape(theme.key)}\s*\{{(?P<body>[^}}]*)\}}")
    variants = set(theme.variants)
    active_variant = theme.active_variant or theme.tokens.color_scheme
    if active_variant in {"dark", "light"}:
        variants.add(active_variant)
    return {
        variant: {
            **base,
            **variables_for(
                rf"\.theme-key-{re.escape(theme.key)}\.theme-variant-{variant}\s*\{{(?P<body>[^}}]*)\}}"
            ),
        }
        for variant in ("dark", "light")
        if variant in variants
    }


def _theme_css_variables(theme_root: Path, theme: WebappTheme) -> dict[str, str]:
    """Return color variables from the theme CSS for the currently active variant."""
    variables_by_variant = _theme_css_variables_by_variant(theme_root, theme)
    active_variant = theme.active_variant or theme.tokens.color_scheme
    if active_variant in variables_by_variant:
        return variables_by_variant[active_variant]
    return next(iter(variables_by_variant.values()), {})


def load_webapp_theme_dir(theme_dir: str | Path) -> list[WebappTheme]:
    root = Path(theme_dir).expanduser()
    if not root.exists():
        return []
    themes_by_key: dict[str, WebappTheme] = {}
    for path in sorted(root.glob(f"*/{THEME_DESCRIPTOR_FILENAME}")):
        if path.parent.name.startswith("_"):
            continue
        theme = load_webapp_theme_file(path)
        if theme is None:
            continue
        if theme.key in themes_by_key:
            logger.warning("Ignoring duplicate webapp theme key %s from %s", theme.key, path)
            continue
        variables_by_variant = _theme_css_variables_by_variant(root, theme)
        themes_by_key[theme.key] = theme.model_copy(
            update={
                "css_variables": _theme_css_variables(root, theme),
                "css_variables_by_variant": variables_by_variant,
            }
        )
    state = read_registry(root)
    for key, saved in state.preferences.items():
        if current := themes_by_key.get(key):
            themes_by_key[key] = legacy_preferences(current, saved, state.preference_bases.get(key))
    for key in state.removed:
        themes_by_key.pop(key, None)
    for key, entry in state.entries.items():
        theme = effective_theme(key, entry)
        variables_by_variant = _theme_css_variables_by_variant(root, theme)
        themes_by_key[key] = theme.model_copy(
            update={
                "css_variables": _theme_css_variables(root, theme),
                "css_variables_by_variant": variables_by_variant,
            }
        )
    return list(themes_by_key.values())


def _write_webapp_theme_file(path: Path, theme: WebappTheme) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    data = theme.model_dump(
        mode="json",
        exclude_none=True,
        exclude={"css_variables", "css_variables_by_variant"},
    )
    # A theme built from settings keeps them in builder.json: write only what differs.
    if (builder := _theme_builder(path.parent)) is not None:
        data = short_descriptor(data, builder)
    payload = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
    tmp_path = path.with_name(f".{path.name}.{uuid.uuid4().hex}.tmp")
    try:
        tmp_path.write_text(payload, encoding="utf-8")
        for attempt in range(5):
            try:
                tmp_path.replace(path)
                break
            except PermissionError:
                if attempt == 4:
                    raise
                time.sleep(0.02 * (attempt + 1))
    finally:
        if tmp_path.exists():
            with contextlib.suppress(OSError):
                tmp_path.unlink()


def _copy_default_theme_assets(key: str, target_dir: Path, *, overwrite: bool = False) -> None:
    source_dir = DEFAULT_THEMES_SOURCE_DIR / key
    if not source_dir.exists():
        return
    for source_path in sorted(source_dir.rglob("*")):
        if not source_path.is_file() or source_path.name == THEME_DESCRIPTOR_FILENAME:
            continue
        rel_path = source_path.relative_to(source_dir)
        # A built-in theme built from settings is drawn by a look of the core: its sheet
        # is that look (assets_looks.py), the shop's copy of the theme needs none.
        if rel_path == Path("style.css") and (source_dir / BUILDER_FILENAME).is_file():
            continue
        target_path = target_dir / rel_path
        if target_path.exists() and not overwrite:
            continue
        try:
            target_path.parent.mkdir(parents=True, exist_ok=True)
            target_path.write_bytes(source_path.read_bytes())
        except OSError as exc:
            logger.warning("Could not create default webapp theme asset %s: %s", target_path, exc)


def _builtin_theme_assets_need_refresh(key: str, target_dir: Path) -> bool:
    # Only the built-in themes that ship a stylesheet can have an outdated one.
    # Dark has none, so a missing style.css made every catalog read rewrite its
    # descriptor and previews.
    if key not in {"ascii", "windows95"}:
        return False

    # Since theme contract 2 both are built from settings (builder.json) and the
    # core draws their looks: the copy is outdated while it has the old style sheet.
    if (DEFAULT_THEMES_SOURCE_DIR / key / BUILDER_FILENAME).is_file():
        return not (target_dir / BUILDER_FILENAME).is_file() or (target_dir / "style.css").exists()

    style_path = target_dir / "style.css"
    try:
        style = style_path.read_text(encoding="utf-8")
    except OSError:
        return True
    if key == "ascii":
        return (
            ".theme-key-ascii" not in style
            or "ascii-spin" not in style
            or "ascii-skeleton-scan" not in style
            or "terminal-sweep" not in style
            or ".status-card .auto-renew-row" not in style
            or "Console-style tables" not in style
            or "New webapp surfaces: support, purchase info, password login" not in style
            or "Install guide theme surfaces" not in style
            or "Admin controls: range sliders and sortable rows" not in style
            or "Admin health config alerts" not in style
        )
    if key != "windows95":
        return False
    required_icons = (
        "arrow-right.png",
        "dashboard.png",
        "megaphone.png",
        "paintbrush.png",
        "sliders.png",
        "sparkles.png",
        "tag.png",
    )
    return (
        "lucide-house" not in style
        or "lucide-earth" not in style
        or "lucide-circle-check" not in style
        or "border-radius: 0 !important" not in style
        or "::-webkit-slider-thumb" not in style
        or "icons/qr.png" not in style
        or "harbor-night.png" not in style
        or "lucide-life-buoy" not in style
        or "lucide-qr-code" not in style
        or "New webapp surfaces: support, purchase info, password login" not in style
        or "Install guide theme surfaces" not in style
        or "Admin controls: range sliders and sortable rows" not in style
        or "Admin health config alerts" not in style
        or any(not (target_dir / "icons" / icon).exists() for icon in required_icons)
    )


def _remove_replaced_style_sheet(target_dir: Path) -> None:
    """Delete the copied ``style.css`` of a built-in theme the core draws as a look."""
    with contextlib.suppress(OSError):
        (target_dir / "style.css").unlink(missing_ok=True)


def ensure_default_webapp_theme_descriptor_files(theme_dir: str | Path | None) -> None:
    """Seed source-controlled default theme folders into the mounted data directory."""
    if not theme_dir:
        return
    root = Path(theme_dir).expanduser()
    try:
        root.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        logger.warning("Could not create webapp themes directory at %s: %s", root, exc)
        return

    existing_themes = load_webapp_theme_dir(root)
    existing_has_default = any(theme.default for theme in existing_themes)
    existing_by_key = {theme.key: theme for theme in existing_themes}
    for key, descriptor in default_webapp_theme_descriptors().items():
        theme_dir_path = _theme_dir_path(root, key)
        path = _theme_file_path(root, key)
        existing = existing_by_key.get(key)
        source_assets_version = int(descriptor.get("assets_version") or 1)
        should_sync_assets = (
            existing is not None
            and key in DEFAULT_THEME_KEYS
            and (
                int(existing.assets_version or 0) < source_assets_version
                or _builtin_theme_assets_need_refresh(key, theme_dir_path)
            )
        )
        if not path.exists():
            # Files first: a theme built from settings writes its descriptor next to
            # builder.json, without the values it gives.
            _copy_default_theme_assets(key, theme_dir_path)
            seed_descriptor = dict(descriptor)
            if existing_has_default:
                seed_descriptor["default"] = False
            theme = _theme_from_descriptor(path, seed_descriptor)
            if theme is not None:
                try:
                    _write_webapp_theme_file(path, theme)
                except OSError as exc:
                    logger.warning(
                        "Could not create default webapp theme descriptor %s: %s",
                        path,
                        exc,
                    )
        elif should_sync_assets and existing is not None:
            data = existing.model_dump(mode="json", exclude_none=True)
            data["assets_version"] = source_assets_version
            if descriptor.get("css_file"):
                data["css_file"] = descriptor["css_file"]
            elif (DEFAULT_THEMES_SOURCE_DIR / key / BUILDER_FILENAME).is_file():
                # The built-in's style sheet was replaced by looks the core draws.
                data.pop("css_file", None)
                _remove_replaced_style_sheet(theme_dir_path)
            try:
                theme = WebappTheme.model_validate(data)
                _write_webapp_theme_file(path, theme)
            except (OSError, ValueError) as exc:
                logger.warning("Could not update default webapp theme descriptor %s: %s", path, exc)
        _copy_default_theme_assets(key, theme_dir_path, overwrite=should_sync_assets)


def write_webapp_theme_dir(
    theme_dir: str | Path,
    config: WebappThemesConfig,
    *,
    delete_missing: bool = False,
    expected_generation: int | None = None,
) -> None:
    """Write one theme.json descriptor per theme into WEBAPP_THEMES_DIR/<key>."""
    root = Path(theme_dir).expanduser()
    root.mkdir(parents=True, exist_ok=True)
    normalized = _config_with_synced_default_flags(config)
    with registry_lock(root):
        state = read_registry(root)
        check_generation(state, expected_generation)
        if in_registry(state):
            if not set(state.entries).issubset({theme.key for theme in normalized.themes}):
                raise PackageError("managed_theme_removal_requires_library", status=409)
            save_preferences(root, state, normalized)
            return
        _write_legacy_theme_dir(root, normalized, delete_missing=delete_missing)
        state.preferences.clear()
        state.preference_bases.clear()
        write_registry(root, state)


def in_registry(state: Registry) -> bool:
    """Whether the shop's choices are kept in the registry and not in the folders' files:
    a shop with installed packages, or with the owner's own colours over a server folder
    (written into its theme.json they would replace the author's)."""
    return bool(state.entries or state.preferences)


def _write_legacy_theme_dir(
    root: Path, normalized: WebappThemesConfig, *, delete_missing: bool
) -> None:
    keep_paths = set()
    for theme in normalized.themes:
        path = _theme_file_path(root, theme.key)
        _write_webapp_theme_file(path, theme)
        keep_paths.add(path.resolve())

    if not delete_missing:
        return
    for path in root.glob(f"*/{THEME_DESCRIPTOR_FILENAME}"):
        if path.parent.name.startswith("_") or path.resolve() in keep_paths:
            continue
        try:
            path.unlink()
            if not any(path.parent.iterdir()):
                path.parent.rmdir()
        except OSError as exc:
            logger.warning("Could not delete removed webapp theme descriptor %s: %s", path, exc)
