import asyncio
import hashlib
import html
import json
import re
from collections.abc import Iterable
from pathlib import Path
from typing import Any
from urllib.parse import quote

from aiohttp import web

from bot.app.web.context import (
    get_settings,
)
from config.settings import Settings
from config.theme_packages.builder_art import builtin_name
from config.theme_packages.css import (
    CUSTOM_LAYER,
    LEGACY_LAYER,
    THEME_CSS_LAYERS_QUERY,
    layered_css,
    relocate_css,
    roles_rule,
    wrap_in_layer,
)
from config.theme_packages.models import PackageError
from config.theme_packages.registry import asset_path, css_layer
from config.webapp_theme_ink import BUILT_IN_THEMES, shop_accent_ink
from config.webapp_themes_config import (
    default_webapp_theme_asset_file,
    default_webapp_theme_css_files,
    effective_webapp_theme_accent,
    effective_webapp_theme_tokens,
    ensure_default_webapp_theme_descriptor_files,
    public_theme_payload,
    resolve_webapp_theme_selection,
    webapp_theme_in_color_scheme,
)
from config.webapp_themes_style import font_faces, icon_declarations

from .asset_paths import WEBAPP_FAVICON_PATH
from .assets_static import _gzip_body_cached, _request_accepts_encoding
from .constants import (
    WEBAPP_THEME_ASSET_CONTENT_TYPES,
    WEBAPP_THEME_ASSET_MAX_BYTES,
    WEBAPP_THEME_CSS_MAX_BYTES,
)

_TEXT_FILE_CACHE: dict[tuple[str, bool], tuple[int, int, str]] = {}
_BINARY_FILE_CACHE: dict[str, tuple[int, int, bytes]] = {}
_GZIP_BODY_CACHE: dict[str, bytes] = {}
# Served theme style sheets (relocated and wrapped in their cascade layer) by
# file, change time, size and layer: parsing a large sheet takes a while.
_THEME_CSS_CACHE: dict[tuple[str, int, int, str], str] = {}
_ASSET_NAME_CACHE: dict[tuple[str, str], tuple[float, str]] = {}
_I18N_PAYLOAD_CACHE: dict[tuple[int, str, tuple[tuple[str, int, int], ...]], dict[str, Any]] = {}
_ASSET_NAME_CACHE_TTL_SECONDS = 30.0
WEBAPP_HTML_CACHE_CONTROL = "no-store, no-cache, must-revalidate, max-age=0"
WEBAPP_LEGACY_ASSET_CACHE_CONTROL = "no-store, no-cache, must-revalidate, max-age=0"
_SVG_SANDBOX_CSP = "default-src 'none'; style-src 'unsafe-inline'; sandbox"
# Written by the Mini App (themePreferenceStorage.ts) with the scheme it rendered.
WEBAPP_THEME_SCHEME_COOKIE = "minishop_theme_scheme"


def _resolve_theme_file_path(theme_dir: str, rel_path: Path, *, not_found_text: str) -> Path:
    root = Path(theme_dir).expanduser().resolve()
    try:
        path, _key, _digest, _resource = asset_path(root, rel_path)
    except (PackageError, ValueError):
        raise web.HTTPNotFound(text=not_found_text) from None
    return path


def _load_theme_css_asset(theme_dir: str, rel_path: Path) -> tuple[str, str]:
    ensure_default_webapp_theme_descriptor_files(theme_dir)
    path = _resolve_theme_file_path(
        theme_dir,
        rel_path,
        not_found_text="theme_css_not_found",
    )
    try:
        stat = path.stat()
        if stat.st_size > WEBAPP_THEME_CSS_MAX_BYTES:
            raise web.HTTPNotFound(text="theme_css_too_large")
        root = Path(theme_dir).expanduser().resolve()
        _path, key, digest, resource = asset_path(root, rel_path)
        # The sheet is served in its cascade layer (core.base, or theme.custom
        # for theme_api 2); the kind keeps copies cached before the layers apart.
        layer = css_layer(root, digest, resource)
        cache_key = (f"{path}|{key}|{digest}|{resource}", stat.st_mtime_ns, stat.st_size, layer)
        cached = _THEME_CSS_CACHE.get(cache_key)
        if cached is None:
            text = path.read_text(encoding="utf-8")
            if digest:
                text = relocate_css(text, key, digest, resource)
            if layer == CUSTOM_LAYER:
                text = f"{roles_rule()}\n{text}"
            cached = wrap_in_layer(text, layer)
            if len(_THEME_CSS_CACHE) >= 32:
                _THEME_CSS_CACHE.clear()
            _THEME_CSS_CACHE[cache_key] = cached
        text = cached
        etag = _theme_asset_etag(
            "theme-css-layered",
            rel_path,
            stat_mtime_ns=stat.st_mtime_ns,
            size=stat.st_size,
        )
    except OSError:
        defaults = default_webapp_theme_css_files()
        text = defaults.get(rel_path.as_posix())
        if text is None:
            raise web.HTTPNotFound(text="theme_css_not_found") from None
        text = wrap_in_layer(text, LEGACY_LAYER)
        etag = _theme_asset_etag(
            "theme-css-layered",
            rel_path,
            body=text.encode("utf-8"),
        )
    return text, etag


def _load_theme_binary_asset(
    theme_dir: str,
    rel_path: Path,
    content_type: str,
) -> tuple[bytes, str, str]:
    ensure_default_webapp_theme_descriptor_files(theme_dir)
    path = _resolve_theme_file_path(
        theme_dir,
        rel_path,
        not_found_text="theme_asset_not_found",
    )
    try:
        stat = path.stat()
        if stat.st_size > WEBAPP_THEME_ASSET_MAX_BYTES:
            raise web.HTTPNotFound(text="theme_asset_too_large")
        body = path.read_bytes()
        etag = _theme_asset_etag(
            "theme-asset",
            rel_path,
            stat_mtime_ns=stat.st_mtime_ns,
            size=stat.st_size,
        )
    except OSError:
        fallback = default_webapp_theme_asset_file(rel_path)
        if fallback is None:
            raise web.HTTPNotFound(text="theme_asset_not_found") from None
        body, fallback_suffix = fallback
        content_type = WEBAPP_THEME_ASSET_CONTENT_TYPES.get(fallback_suffix, content_type)
        etag = _theme_asset_etag("theme-asset", rel_path, body=body)

    if not body or len(body) > WEBAPP_THEME_ASSET_MAX_BYTES:
        raise web.HTTPNotFound(text="theme_asset_not_found")
    return body, content_type, etag


def _safe_theme_css_relative_path(raw_path: str) -> Path | None:
    return _safe_theme_relative_path(raw_path, allowed_suffixes={".css"}, max_length=400)


def _safe_theme_asset_relative_path(raw_path: str) -> Path | None:
    return _safe_theme_relative_path(
        raw_path,
        allowed_suffixes=set(WEBAPP_THEME_ASSET_CONTENT_TYPES),
        max_length=400,
    )


def _safe_theme_relative_path(
    raw_path: str,
    *,
    allowed_suffixes: set[str],
    max_length: int,
) -> Path | None:
    value = str(raw_path or "").replace("\\", "/").strip().lstrip("/")
    if not value or len(value) > max_length or "\x00" in value:
        return None
    parts = [part for part in value.split("/") if part]
    if len(parts) < 2 or any(part in {".", ".."} for part in parts):
        return None
    if any(not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", part) for part in parts):
        return None
    rel_path = Path(*parts)
    if rel_path.suffix.lower() not in allowed_suffixes:
        return None
    return rel_path


async def theme_css_asset_route(request: web.Request) -> web.Response:
    settings: Settings = get_settings(request)
    if not settings.WEBAPP_ENABLED:
        raise web.HTTPNotFound(text="webapp_disabled")

    rel_path = _safe_theme_css_relative_path(request.match_info.get("path") or "")
    if rel_path is None:
        raise web.HTTPNotFound(text="theme_css_not_found")

    query = getattr(request, "query", {}) or {}
    cache_control = "public, max-age=31536000, immutable" if query.get("v") else "no-cache"
    text, etag = await asyncio.to_thread(
        _load_theme_css_asset,
        settings.WEBAPP_THEMES_DIR,
        rel_path,
    )
    if _request_etag_matches(request, etag):
        return _not_modified_response(
            cache_control=cache_control,
            etag=etag,
            vary="Accept-Encoding",
        )

    return _theme_text_response(
        request,
        text,
        content_type="text/css",
        cache_control=cache_control,
        etag=etag,
    )


async def theme_asset_route(request: web.Request) -> web.Response:
    settings: Settings = get_settings(request)
    if not settings.WEBAPP_ENABLED:
        raise web.HTTPNotFound(text="webapp_disabled")

    rel_path = _safe_theme_asset_relative_path(request.match_info.get("path") or "")
    if rel_path is None:
        raise web.HTTPNotFound(text="theme_asset_not_found")

    suffix = rel_path.suffix.lower()
    content_type = WEBAPP_THEME_ASSET_CONTENT_TYPES.get(suffix)
    if not content_type:
        raise web.HTTPNotFound(text="theme_asset_not_found")

    query = getattr(request, "query", {})
    cache_control = (
        "public, max-age=31536000, immutable" if query.get("v") else "public, max-age=3600"
    )

    body, content_type, etag = await asyncio.to_thread(
        _load_theme_binary_asset,
        settings.WEBAPP_THEMES_DIR,
        rel_path,
        content_type,
    )
    if _request_etag_matches(request, etag):
        response = _not_modified_response(cache_control=cache_control, etag=etag)
        if content_type == "image/svg+xml":
            response.headers["Content-Security-Policy"] = _SVG_SANDBOX_CSP
            response.headers["X-Content-Type-Options"] = "nosniff"
        return response

    response = web.Response(body=body, content_type=content_type)
    response.headers["Cache-Control"] = cache_control
    response.headers["ETag"] = etag
    if content_type == "image/svg+xml":
        response.headers["Content-Security-Policy"] = _SVG_SANDBOX_CSP
        response.headers["X-Content-Type-Options"] = "nosniff"
    return response


def _request_etag_matches(request: web.Request, etag: str) -> bool:
    headers = getattr(request, "headers", {}) or {}
    value = str(headers.get("If-None-Match", ""))
    if not value:
        return False
    if value.strip() == "*":
        return True

    expected = _normalize_etag_for_compare(etag)
    return any(_normalize_etag_for_compare(part.strip()) == expected for part in value.split(","))


def _normalize_etag_for_compare(value: str) -> str:
    text = str(value or "").strip()
    if text.lower().startswith("w/"):
        text = text[2:].strip()
    return text


def _theme_asset_etag(
    kind: str,
    rel_path: Path,
    *,
    stat_mtime_ns: int = 0,
    size: int = 0,
    body: bytes = b"",
) -> str:
    if body:
        digest = hashlib.sha256(
            b"\0".join(
                [
                    kind.encode("utf-8"),
                    rel_path.as_posix().encode("utf-8"),
                    body,
                ]
            )
        ).hexdigest()[:16]
    else:
        raw = f"{kind}:{rel_path.as_posix()}:{int(stat_mtime_ns)}:{int(size)}"
        digest = hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]
    return f'W/"{digest}"'


def _not_modified_response(
    *,
    cache_control: str,
    etag: str,
    vary: str | None = None,
) -> web.Response:
    response = web.Response(status=304)
    response.headers["Cache-Control"] = cache_control
    response.headers["ETag"] = etag
    if vary:
        response.headers["Vary"] = vary
    return response


def _theme_text_response(
    request: web.Request,
    text: str,
    *,
    content_type: str,
    cache_control: str,
    etag: str,
) -> web.Response:
    body = text.encode("utf-8")
    if _request_accepts_encoding(request, "gzip"):
        response = web.Response(
            body=_gzip_body_cached(etag, body),
            content_type=content_type,
            charset="utf-8",
        )
        response.headers["Content-Encoding"] = "gzip"
        response.headers["Vary"] = "Accept-Encoding"
    else:
        response = web.Response(text=text, content_type=content_type, charset="utf-8")
    response.headers["Cache-Control"] = cache_control
    response.headers["ETag"] = etag
    return response


_INITIAL_THEME_TOKEN_CSS_MAP = {
    "accent": "--accent",
    "bg": "--bg",
    "panel": "--panel",
    "panel_2": "--panel-2",
    "panel_3": "--panel-3",
    "border": "--border",
    "border_strong": "--border-strong",
    "text": "--text",
    "muted": "--muted",
    "dim": "--dim",
    "separator": "--separator",
    "danger": "--danger",
    "danger_text": "--danger-text",
    "danger_soft": "--danger-soft",
    "danger_border": "--danger-border",
    "success": "--success",
    "success_text": "--success-text",
    "success_soft": "--success-soft",
    "success_border": "--success-border",
    "warning": "--warning",
    "warning_text": "--warning-text",
    "warning_soft": "--warning-soft",
    "warning_border": "--warning-border",
    "info": "--info",
    "info_text": "--info-text",
    "info_soft": "--info-soft",
    "info_border": "--info-border",
    "blue": "--blue",
    "radius": "--radius",
    "accent_contrast": "--accent-contrast",
    "surface_sheen": "--surface-sheen",
    "surface_sheen_soft": "--surface-sheen-soft",
    "surface_hover": "--surface-hover",
    "surface_muted": "--surface-muted",
    "surface_subtle": "--surface-subtle",
    "surface_subtle_border": "--surface-subtle-border",
    "overlay_scrim": "--overlay-scrim",
    "nav_bg": "--nav-bg",
    "rail_bg": "--rail-bg",
    "shadow_soft": "--shadow-soft",
    "shadow_strong": "--shadow-strong",
    "shadow_popover": "--shadow-popover",
    "inset_highlight": "--inset-highlight",
    "font_sans": "--font-sans",
    "font_logo": "--font-logo",
    "font_mono": "--font-mono",
    "home_logo_width_mobile": "--home-logo-width-mobile",
    "home_logo_width_desktop": "--home-logo-width-desktop",
    "home_logo_scale": "--home-logo-scale",
    "home_logo_scale_desktop": "--home-logo-scale-desktop",
    "home_logo_scale_mobile": "--home-logo-scale-mobile",
    "admin_bg": "--admin-bg",
    "admin_surface": "--admin-surface",
    "admin_surface_2": "--admin-surface-2",
    "admin_elev": "--admin-elev",
    "admin_border": "--admin-border",
    "admin_border_strong": "--admin-border-strong",
    "admin_text": "--admin-text",
    "admin_muted": "--admin-muted",
    "admin_dim": "--admin-dim",
    "admin_chart_stroke": "--admin-chart-stroke",
    "admin_chart_fill": "--admin-chart-fill",
}


def theme_css_names(tokens: Iterable[str]) -> list[str]:
    """The variables tokens are written as on the shell."""
    names = _INITIAL_THEME_TOKEN_CSS_MAP
    return [names[token] for token in tokens if token in names]


_INITIAL_THEME_LOGO_SCALE_TOKENS = {
    "home_logo_width_mobile",
    "home_logo_width_desktop",
    "home_logo_scale",
    "home_logo_scale_desktop",
    "home_logo_scale_mobile",
}

# Tokens whose value is plain text that must reach CSS as a quoted string, so
# ``content: var(--separator)`` keeps working. An empty string is meaningful:
# it removes the rendered separator.
_INITIAL_THEME_STRING_TOKENS = {"separator"}
_CONTROL_CHARACTER_PATTERN = re.compile(r"[\x00-\x1f\x7f]")


def _theme_css_href_for_html(theme: Any, field: str = "css_file") -> str:
    css_file = str(getattr(theme, field, "") or "").strip()
    key = str(getattr(theme, "key", "") or "").strip()
    if not css_file or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", key):
        return ""
    parts = [part for part in css_file.replace("\\", "/").split("/") if part]
    if any(part in {".", ".."} for part in parts):
        return ""
    themed_path = "/".join([key, *parts])
    encoded = "/".join(quote(part, safe="") for part in themed_path.split("/"))
    href = f"/webapp-theme-css/{encoded}" if encoded else ""
    try:
        version = int(getattr(theme, "assets_version", 0) or 0)
    except (TypeError, ValueError):
        version = 0
    if not href:
        return ""
    # Same address as themeCssHref() in the Mini App (themeStyle.ts).
    if version > 0:
        return f"{href}?v={quote(str(version), safe='')}&{THEME_CSS_LAYERS_QUERY}"
    return f"{href}?{THEME_CSS_LAYERS_QUERY}"


def _initial_theme_for_request(
    request: web.Request, catalog: Any, *, user_theme_mode: bool = False
) -> Any:
    """The theme of the first frame, before the bundle runs.

    The customer's light/dark choice lives in the browser, so the Mini App
    leaves the scheme it rendered in a cookie; without it a customer whose mode
    differs from the administrator's default saw the wrong variant first.
    """
    theme = resolve_webapp_theme_selection(catalog, None)
    if theme is None or not user_theme_mode:
        return theme
    cookies = getattr(request, "cookies", None) or {}
    return webapp_theme_in_color_scheme(theme, cookies.get(WEBAPP_THEME_SCHEME_COOKIE))


def _initial_theme_tokens(theme: Any, primary_color: str) -> dict[str, Any]:
    if theme is None:
        return {}

    try:
        tokens = effective_webapp_theme_tokens(theme, primary_color)
        return tokens.model_dump(mode="json", exclude_none=True)
    except Exception:
        payload = public_theme_payload(theme, primary_color)
        tokens_payload = payload.get("tokens") if isinstance(payload, dict) else {}
        return tokens_payload if isinstance(tokens_payload, dict) else {}


def _initial_theme_declarations(tokens: dict[str, Any]) -> list[str]:
    declarations = []
    for token_key, css_name in _INITIAL_THEME_TOKEN_CSS_MAP.items():
        if token_key in _INITIAL_THEME_STRING_TOKENS:
            value = tokens.get(token_key)
            if isinstance(value, str) and not _CONTROL_CHARACTER_PATTERN.search(value):
                declarations.append(f"{css_name}:{json.dumps(value, ensure_ascii=False)}")
            continue
        if token_key in _INITIAL_THEME_LOGO_SCALE_TOKENS:
            try:
                scale = float(tokens.get(token_key) or 0)
            except (TypeError, ValueError):
                continue
            if scale > 0:
                declarations.append(f"{css_name}:{scale / 100:g}")
            continue
        value = str(tokens.get(token_key) or "").strip()
        if value:
            declarations.append(f"{css_name}:{value}")
    for token_key, value in tokens.items():
        if token_key.startswith("--") and value not in {None, ""}:
            declarations.append(f"{token_key}:{value}")
    return declarations


def _shop_accent_ink(theme: Any, tokens: dict[str, Any], primary_color: str) -> list[str]:
    """The text over the shop's main colour in a theme built from settings, as ``shopInk()``
    of ``themeStyle.ts`` gives it: not in the built-in themes or the ones without settings
    (a shop's «Compact home» is a mark on them). The owner's own choice of that text stays."""
    looks = getattr(theme, "looks", None)
    own = looks.model_dump(exclude_none=True) if looks is not None else {}
    if getattr(theme, "use_primary_accent", True) is False:
        return []
    if getattr(theme, "key", "") in BUILT_IN_THEMES:
        return []
    if not set(own) - {"home_view"}:
        return []
    if tokens.get("--theme-button-text"):
        return []
    ink = shop_accent_ink(tokens.get("accent") or primary_color, tokens.get("accent_contrast"))
    return [f"--accent-contrast:{ink}"] if ink else []


def _initial_theme_head_markup(request: web.Request, theme: Any, primary_color: str) -> str:
    if theme is None:
        return ""

    tokens = _initial_theme_tokens(theme, primary_color)
    if not tokens.get("accent") and primary_color and not _sheet_gives_accent(theme):
        # A scheme without an accent of its own has the shop's (themeEntryToInlineStyle).
        tokens = {**tokens, "accent": primary_color}
    declarations = (
        _initial_theme_declarations(tokens)
        + _shop_accent_ink(theme, tokens, primary_color)
        + background_media_declarations(theme)
        + icon_declarations(getattr(theme, "icon_files", None))
    )

    scheme = "light" if tokens.get("color_scheme") == "light" else "dark"
    bg = str(tokens.get("bg") or "").strip()
    css_rules = [f"html{{color-scheme:{scheme};}}"]
    if bg:
        css_rules.append(f"body{{background-color:{bg};}}")
    if declarations:
        css_rules.append(f".app-shell,.app-boot-fallback{{{';'.join(declarations)}}}")
    # The theme's own fonts by role, declared before the first frame needs them.
    css_rules.append(font_faces(getattr(theme, "font_files", None)))

    nonce = html.escape(str(request.get("csp_nonce", "")), quote=True)
    style_tag = (
        f'<style id="webapp-initial-theme" nonce="{nonce}">'
        + _inline_style_text(layered_css("".join(css_rules)))
        + "</style>"
    )
    # The theme's sheet, and the one a theme of the older format brought (core.base).
    links = [
        f'<link rel="stylesheet" href="{html.escape(href, quote=True)}" '
        f'data-initial-theme-css="{html.escape(str(theme.key), quote=True)}">'
        for href in (
            _theme_css_href_for_html(theme, "base_css_file"),
            _theme_css_href_for_html(theme),
        )
        if href
    ]
    return "\n".join([*links, style_tag])


def background_media_declarations(theme: Any) -> list[str]:
    """The background's pictures of the media library (``--bg-media-*``) for the first frame."""
    media = getattr(theme, "background_media", None)
    if media is None:
        return []
    # The model admits only addresses of the media library and built-in names: nothing to
    # escape. A built-in picture's file depends on the scheme's tone and its version, which
    # the Mini App knows (`themeArtView.ts`): it sets that one itself.
    return [
        f'--bg-media-{name}:url("{value}")'
        for name in ("dark", "light", "phone")
        if (value := getattr(media, name, None)) and not builtin_name(value)
    ]


def _inline_style_text(css: str) -> str:
    # HTML consumes a closing style tag even inside a CSS quoted string/comment.
    # CSS escapes keep the token's meaning without exposing literal HTML delimiters.
    return css.replace("<", "\\3c ").replace(">", "\\3e ")


def _sheet_gives_accent(theme: Any) -> bool:
    """A theme that opted out of the shop's colour and has a sheet with its own accent: its
    CSS, or the look of Windows 95 or ASCII. As ``themeStyle.ts`` decides in the Mini App."""
    if getattr(theme, "use_primary_accent", True) is not False:
        return False
    surface = getattr(getattr(theme, "looks", None), "surface", None)
    return bool(getattr(theme, "css_file", None)) or surface in {"win95", "ascii"}


def _app_deeplink_theme_head_markup(
    request: web.Request,
    theme: Any,
    catalog: Any,
    primary_color: str,
) -> str:
    tokens = _initial_theme_tokens(theme, primary_color)
    declarations = (
        _initial_theme_declarations(tokens)
        + _shop_accent_ink(theme, tokens, primary_color)
        + background_media_declarations(theme)
        + icon_declarations(getattr(theme, "icon_files", None))
    )
    try:
        accent = effective_webapp_theme_accent(
            catalog,
            primary_color,
            theme_key=str(getattr(theme, "key", "") or "") or None,
        )
    except Exception:
        accent = str(primary_color or "#00fe7a").strip() or "#00fe7a"
    if (
        accent
        and not _sheet_gives_accent(theme)
        and not any(item.startswith("--accent:") for item in declarations)
    ):
        declarations.insert(0, f"--accent:{accent}")
    if not declarations:
        return ""

    scheme = "light" if tokens.get("color_scheme") == "light" else "dark"
    nonce = html.escape(str(request.get("csp_nonce", "")), quote=True)
    return (
        f'<style id="webapp-initial-theme" nonce="{nonce}">'
        + _inline_style_text(
            layered_css(
                f"html{{color-scheme:{scheme};}}:root{{{';'.join(declarations)}}}"
                + font_faces(getattr(theme, "font_files", None))
            )
        )
        + "</style>"
    )


def _favicon_head_markup(favicon_url: str) -> str:
    href = str(favicon_url or "").strip()
    if not href:
        return ""

    escaped_href = html.escape(href, quote=True)
    match = re.fullmatch(
        rf"{re.escape(WEBAPP_FAVICON_PATH)}/([0-9a-f]{{16}})/icon-(?:16|32|48|180|192|512)\.png",
        href,
    )
    if not match:
        rel = "apple-touch-icon" if href.endswith(".png") else "icon"
        return (
            f'<link id="app-favicon" rel="icon" href="{escaped_href}" sizes="any">\n'
            f'<link rel="{rel}" href="{escaped_href}">'
        )

    digest = match.group(1)
    base = f"{WEBAPP_FAVICON_PATH}/{digest}"
    return "\n".join(
        [
            (
                f'<link id="app-favicon" rel="icon" type="image/png" sizes="32x32" '
                f'href="{base}/icon-32.png">'
            ),
            f'<link rel="icon" type="image/x-icon" sizes="any" href="{base}/favicon.ico">',
            f'<link rel="icon" type="image/png" sizes="16x16" href="{base}/icon-16.png">',
            f'<link rel="icon" type="image/png" sizes="192x192" href="{base}/icon-192.png">',
            f'<link rel="apple-touch-icon" sizes="180x180" href="{base}/apple-touch-icon.png">',
        ]
    )
