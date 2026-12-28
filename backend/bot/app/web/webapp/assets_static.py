import gzip
import hashlib
import re
import string
import time
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from aiohttp import web

from bot.app.web.context import (
    get_settings,
)
from config.checkout_art import (
    CHECKOUT_FIGURES,
    CHECKOUT_OBJECTS,
    CHECKOUT_PICTURES,
)
from config.settings import Settings
from config.theme_packages.builder_background import BACKGROUND_DESIGNS

from .asset_paths import APP_ROOT, ASSET_DIR
from .constants import ROBOTS_TX
from .response_helpers import json_response

_TEXT_FILE_CACHE: dict[tuple[str, bool], tuple[int, int, str]] = {}
_BINARY_FILE_CACHE: dict[str, tuple[int, int, bytes]] = {}
_GZIP_BODY_CACHE: dict[str, bytes] = {}
_ASSET_NAME_CACHE: dict[tuple[str, str], tuple[float, str]] = {}
_CHUNK_IMPORTS_CACHE: dict[str, tuple[list[str], list[str]]] = {}
# `import{a as b}from"./chunk.js"` and `import"./chunk.js"`; with a bracket, `import("./chunk.js")`.
_CHUNK_IMPORT = re.compile(
    r"""\b(?:from|import)\s*(\(?)\s*["']\./(subscription_webapp\.[A-Za-z0-9_.-]+\.js)["']"""
)
_I18N_PAYLOAD_CACHE: dict[tuple[int, str, tuple[tuple[str, int, int], ...]], dict[str, Any]] = {}
_ASSET_NAME_CACHE_TTL_SECONDS = 30.0
WEBAPP_HTML_CACHE_CONTROL = "no-store, no-cache, must-revalidate, max-age=0"
WEBAPP_LEGACY_ASSET_CACHE_CONTROL = "no-store, no-cache, must-revalidate, max-age=0"
PROVIDER_LOGO_MAX_BYTES = 128 * 1024
PROVIDER_LOGO_SOURCE_DIR = APP_ROOT / "frontend" / "public" / "provider-logos"
FLAG_FONT_FILENAME = "TwemojiCountryFlags.woff2"
FLAG_FONT_MAX_BYTES = 128 * 1024
FLAG_FONT_SOURCE_PATH = APP_ROOT / "frontend" / "public" / "fonts" / FLAG_FONT_FILENAME
CHECKOUT_FONT_FILENAMES = frozenset(
    {
        "Spectral.woff2",
        "Manrope-Latin.woff2",
        "Manrope-Cyrillic.woff2",
        "IBMPlexMono-SemiBold-Latin.woff2",
        "IBMPlexMono-SemiBold-Cyrillic.woff2",
    }
)
CHECKOUT_FONT_SOURCE_DIR = APP_ROOT / "frontend" / "public" / "fonts"
CHECKOUT_ART_SOURCE_DIR = APP_ROOT / "frontend" / "public" / "checkout-art"
CHECKOUT_ART_FILENAMES = frozenset(
    {"grain.webp"}
    | {f"{name}-{tone}.webp" for name in CHECKOUT_PICTURES for tone in ("light", "dark")}
)
# The same pictures drawn for a whole screen: the backgrounds of themes.
CHECKOUT_SCREEN_FILENAMES = CHECKOUT_ART_FILENAMES - {"grain.webp"}
# The forms of the background ``shapes`` of a theme and the garland of its effects.
BACKGROUND_SHAPE_FILENAMES = frozenset(
    [
        f"{name}-{tone}.webp"
        for name in BACKGROUND_DESIGNS["shapes"]
        if name != "figures"  # the glass of the media library has files of its own
        for tone in ("light", "dark")
    ]
    + [f"garland-{part}.webp" for part in ("wire", "even", "odd")]
)
CHECKOUT_GLASS_NAMES = frozenset({*CHECKOUT_FIGURES, *CHECKOUT_OBJECTS})
CHECKOUT_GLASS_TYPES = {"webp": "image/webp", "mp4": "video/mp4"}
CHECKOUT_GLASS_PART_CHARS = frozenset(string.ascii_lowercase + string.digits)
_PROVIDER_LOGO_NAME_CHARS = frozenset(string.ascii_letters + string.digits + "_-")
_PROVIDER_LOGO_NAME_MAX_LEN = 64


async def health_route(request: web.Request) -> web.Response:
    return json_response({"ok": True})


async def robots_txt_route(request: web.Request) -> web.Response:
    response = web.Response(text=ROBOTS_TX, content_type="text/plain")
    response.headers["Cache-Control"] = "public, max-age=3600"
    return response


async def provider_logo_asset_route(request: web.Request) -> web.Response:
    settings: Settings = get_settings(request)
    if not settings.WEBAPP_ENABLED:
        raise web.HTTPNotFound(text="webapp_disabled")

    filename = str(request.match_info.get("filename") or "")
    # Bounded, non-backtracking validation equivalent to r"[A-Za-z0-9_-]+\.png"
    # (also blocks path traversal); avoids running a regex over user input.
    stem = filename[:-4]
    if (
        len(filename) > _PROVIDER_LOGO_NAME_MAX_LEN
        or not filename.endswith(".png")
        or not stem
        or not _PROVIDER_LOGO_NAME_CHARS.issuperset(stem)
    ):
        raise web.HTTPNotFound(text="provider_logo_not_found")

    path = _provider_logo_asset_path(filename)
    try:
        body = _read_template_binary_cached(path)
    except OSError:
        raise web.HTTPNotFound(text="provider_logo_not_found") from None
    if not body or len(body) > PROVIDER_LOGO_MAX_BYTES:
        raise web.HTTPNotFound(text="provider_logo_not_found")

    response = web.Response(body=body, content_type="image/png")
    response.headers["Cache-Control"] = "public, max-age=86400"
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


def _provider_logo_asset_path(filename: str) -> Path:
    built_path = ASSET_DIR / "provider-logos" / filename
    if built_path.is_file():
        return built_path
    return PROVIDER_LOGO_SOURCE_DIR / filename


async def flag_font_asset_route(request: web.Request) -> web.Response:
    return _bundled_font_response(
        request, FLAG_FONT_FILENAME, FLAG_FONT_SOURCE_PATH, "flag_font_not_found"
    )


async def checkout_font_asset_route(request: web.Request) -> web.Response:
    """A font of purchase windows; only a template that asks for it loads it."""

    filename = str(request.match_info.get("filename") or "")
    if filename not in CHECKOUT_FONT_FILENAMES:
        raise web.HTTPNotFound(text="checkout_font_not_found")
    return _bundled_font_response(
        request, filename, CHECKOUT_FONT_SOURCE_DIR / filename, "checkout_font_not_found"
    )


def _bundled_font_response(
    request: web.Request, filename: str, source_path: Path, missing: str
) -> web.Response:
    settings: Settings = get_settings(request)
    if not settings.WEBAPP_ENABLED:
        raise web.HTTPNotFound(text="webapp_disabled")

    built_path = ASSET_DIR / "fonts" / filename
    path = built_path if built_path.is_file() else source_path
    try:
        body = _read_template_binary_cached(path)
    except OSError:
        raise web.HTTPNotFound(text=missing) from None
    if not body or len(body) > FLAG_FONT_MAX_BYTES:
        raise web.HTTPNotFound(text=missing)

    response = web.Response(body=body, content_type="font/woff2")
    response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


async def checkout_art_asset_route(request: web.Request) -> web.Response:
    """A built-in checkout picture; its address carries the version of the file."""

    settings: Settings = get_settings(request)
    filename = str(request.match_info.get("filename") or "")
    if not settings.WEBAPP_ENABLED or filename not in CHECKOUT_ART_FILENAMES:
        raise web.HTTPNotFound(text="checkout_art_not_found")
    return _checkout_art_response(filename, "image/webp")


async def checkout_screen_asset_route(request: web.Request) -> web.Response:
    """A built-in picture drawn for a whole screen, versioned in the same way."""

    settings: Settings = get_settings(request)
    filename = str(request.match_info.get("filename") or "")
    if not settings.WEBAPP_ENABLED or filename not in CHECKOUT_SCREEN_FILENAMES:
        raise web.HTTPNotFound(text="checkout_art_not_found")
    return _checkout_art_response(f"screen/{filename}", "image/webp")


async def background_shape_asset_route(request: web.Request) -> web.Response:
    """A rendered form of the background ``shapes``; the style sheet names its version."""

    settings: Settings = get_settings(request)
    filename = str(request.match_info.get("filename") or "")
    if not settings.WEBAPP_ENABLED or filename not in BACKGROUND_SHAPE_FILENAMES:
        raise web.HTTPNotFound(text="checkout_art_not_found")
    return _checkout_art_response(f"shapes/{filename}", "image/webp")


async def checkout_glass_asset_route(request: web.Request) -> web.Response:
    """A still picture or a clip of a built-in glass object, versioned in the same way."""

    settings: Settings = get_settings(request)
    filename = str(request.match_info.get("filename") or "")
    if not settings.WEBAPP_ENABLED or len(filename) > 80:
        raise web.HTTPNotFound(text="checkout_art_not_found")
    stem, _, extension = filename.rpartition(".")
    name, _, variants = stem.partition("-")
    content_type = CHECKOUT_GLASS_TYPES.get(extension)
    if (
        not content_type
        or name not in CHECKOUT_GLASS_NAMES
        or not all(
            part and CHECKOUT_GLASS_PART_CHARS.issuperset(part) for part in variants.split("-")
        )
    ):
        raise web.HTTPNotFound(text="checkout_art_not_found")
    return _checkout_art_response(f"glass/{filename}", content_type)


def _checkout_art_response(filename: str, content_type: str) -> web.Response:
    built_path = ASSET_DIR / "checkout-art" / filename
    path = built_path if built_path.is_file() else CHECKOUT_ART_SOURCE_DIR / filename
    try:
        body = _read_template_binary_cached(path)
    except OSError:
        raise web.HTTPNotFound(text="checkout_art_not_found") from None

    response = web.Response(body=body, content_type=content_type)
    response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


async def css_asset_route(request: web.Request) -> web.Response:
    return await _css_asset_route(request, base_name="subscription_webapp")


async def admin_css_asset_route(request: web.Request) -> web.Response:
    return await _css_asset_route(request, base_name="subscription_webapp_admin")


async def _css_asset_route(request: web.Request, *, base_name: str) -> web.Response:
    asset_hash = request.match_info.get("asset_hash")
    filename = f"{base_name}.{asset_hash}.css" if asset_hash else f"{base_name}.css"
    response = await _serve_template_asset(
        request,
        filename,
        "text/css",
        allow_precompressed=bool(asset_hash),
    )
    response.headers["Cache-Control"] = (
        "public, max-age=31536000, immutable" if asset_hash else WEBAPP_LEGACY_ASSET_CACHE_CONTROL
    )
    return response


async def js_asset_route(request: web.Request) -> web.Response:
    return await _js_asset_route(request, base_name="subscription_webapp")


async def admin_js_asset_route(request: web.Request) -> web.Response:
    return await _js_asset_route(request, base_name="subscription_webapp_admin")


async def js_chunk_asset_route(request: web.Request) -> web.Response:
    return await _js_chunk_asset_route(request, base_name="subscription_webapp")


async def admin_js_chunk_asset_route(request: web.Request) -> web.Response:
    return await _js_chunk_asset_route(request, base_name="subscription_webapp_admin")


async def _js_chunk_asset_route(request: web.Request, *, base_name: str) -> web.Response:
    """Serve one code-split chunk of a bundle.

    The name is rebuilt from the matched parts rather than taken whole, so a
    request can only ever address a file inside the templates directory that
    the bundler itself produced.
    """

    chunk_name = request.match_info.get("chunk_name", "")
    asset_hash = request.match_info.get("asset_hash", "")
    filename = f"{base_name}.{chunk_name}.{asset_hash}.js"
    response = await _serve_template_asset(
        request,
        filename,
        "application/javascript",
        allow_precompressed=True,
    )
    response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
    return response


async def _js_asset_route(request: web.Request, *, base_name: str) -> web.Response:
    asset_hash = request.match_info.get("asset_hash")
    filename = f"{base_name}.min.{asset_hash}.js" if asset_hash else f"{base_name}.js"
    response = await _serve_template_asset(
        request,
        filename,
        "application/javascript",
        allow_precompressed=bool(asset_hash),
        strip_dev_mock=not asset_hash,
    )
    response.headers["Cache-Control"] = (
        "public, max-age=31536000, immutable" if asset_hash else WEBAPP_LEGACY_ASSET_CACHE_CONTROL
    )
    return response


WEBAPP_BOOTSTRAP_I18N_PREFIXES = ("wa_",)
WEBAPP_BOOTSTRAP_I18N_KEYS = {"menu_support_button"}
WEBAPP_I18N_SCOPES = {"webapp", "admin"}
APP_DEEPLINK_I18N_KEYS = {
    "paymentTitle": "wa_payment_launch_title",
    "paymentButton": "wa_payment_launch_button",
    "paymentDestination": "wa_payment_launch_destination",
    "paymentExternalBrowserHint": "wa_payment_launch_external_browser_hint",
    "title": "wa_app_launch_title",
    "hint": "wa_app_launch_opening_hint",
    "manualHint": "wa_app_launch_hint",
    "externalBrowserHint": "wa_app_launch_external_browser_hint",
    "button": "wa_app_launch_button",
    "copyButton": "wa_app_launch_copy_button",
    "copiedHint": "wa_app_launch_copied_hint",
    "retryButton": "wa_app_launch_retry_button",
    "doneTitle": "wa_app_launch_done_title",
    "doneHint": "wa_app_launch_done_hint",
    "closeButton": "wa_app_launch_close_button",
    "unavailableTitle": "wa_app_launch_unavailable_title",
    "unavailableHint": "wa_app_launch_unavailable_hint",
}
APP_DEEPLINK_I18N_FALLBACKS = {
    "wa_payment_launch_title": "Payment page",
    "wa_payment_launch_button": "Continue to payment",
    "wa_payment_launch_destination": "Payment provider: {host}",
    "wa_payment_launch_external_browser_hint": (
        "Use Telegram’s menu to open this page in your browser."
    ),
    "wa_app_launch_title": "Opening app",
    "wa_app_launch_opening_hint": "Opening the app on this device...",
    "wa_app_launch_hint": "If the app did not open automatically, tap the button below.",
    "wa_app_launch_external_browser_hint": (
        "Open this page in your browser if Telegram cannot launch the app."
    ),
    "wa_app_launch_button": "Open app",
    "wa_app_launch_copy_button": "Copy subscription link",
    "wa_app_launch_copied_hint": "Subscription link copied.",
    "wa_app_launch_retry_button": "Open again",
    "wa_app_launch_done_title": "Settings added",
    "wa_app_launch_done_hint": "If the app opened, you can close this window.",
    "wa_app_launch_close_button": "Close window",
    "wa_app_launch_unavailable_title": "App link unavailable",
    "wa_app_launch_unavailable_hint": "Return to Telegram and try again.",
}


async def _serve_template_asset(
    request: web.Request,
    filename: str,
    content_type: str,
    *,
    allow_precompressed: bool = False,
    strip_dev_mock: bool = False,
) -> web.Response:
    settings: Settings = get_settings(request)
    if not settings.WEBAPP_ENABLED:
        raise web.HTTPNotFound(text="webapp_disabled")

    path = ASSET_DIR / filename
    if allow_precompressed:
        compressed = _precompressed_template_asset_response(request, path, content_type)
        if compressed is not None:
            return compressed

    text = _read_template_text_cached(path, strip_dev_mock=strip_dev_mock)
    return web.Response(text=text, content_type=content_type, charset="utf-8")


def _precompressed_template_asset_response(
    request: web.Request,
    path: Path,
    content_type: str,
) -> web.Response | None:
    for encoding, suffix in (("br", ".br"), ("gzip", ".gz")):
        if not _request_accepts_encoding(request, encoding):
            continue
        compressed_path = path.with_name(f"{path.name}{suffix}")
        try:
            body = _read_template_binary_cached(compressed_path)
        except OSError:
            continue
        response = web.Response(body=body, content_type=content_type)
        response.headers["Content-Encoding"] = encoding
        response.headers["Vary"] = "Accept-Encoding"
        return response
    return None


def _request_accepts_encoding(request: web.Request, encoding: str) -> bool:
    headers = getattr(request, "headers", {}) or {}
    value = str(headers.get("Accept-Encoding", ""))
    if not value:
        return False

    expected = encoding.lower()
    for part in value.split(","):
        token, *params = part.strip().split(";")
        token = token.strip().lower()
        if token not in {expected, "*"}:
            continue
        for param in params:
            param = param.strip().lower()
            if not param.startswith("q="):
                continue
            try:
                if float(param[2:].strip()) <= 0:
                    return False
            except ValueError:
                return False
        return True
    return False


def _gzip_body_cached(cache_key: str, body: bytes) -> bytes:
    cached = _GZIP_BODY_CACHE.get(cache_key)
    if cached is not None:
        return cached

    compressed = gzip.compress(body, compresslevel=9, mtime=0)
    _GZIP_BODY_CACHE[cache_key] = compressed
    if len(_GZIP_BODY_CACHE) > 24:
        _GZIP_BODY_CACHE.clear()
        _GZIP_BODY_CACHE[cache_key] = compressed
    return compressed


def _read_template_binary_cached(path: Path) -> bytes:
    stat = path.stat()
    key = str(path.resolve())
    cached = _BINARY_FILE_CACHE.get(key)
    if cached and cached[0] == stat.st_mtime_ns and cached[1] == stat.st_size:
        return cached[2]

    body = path.read_bytes()
    _BINARY_FILE_CACHE[key] = (stat.st_mtime_ns, stat.st_size, body)
    if len(_BINARY_FILE_CACHE) > 24:
        _BINARY_FILE_CACHE.clear()
        _BINARY_FILE_CACHE[key] = (stat.st_mtime_ns, stat.st_size, body)
    return body


def _read_template_text_cached(path: Path, *, strip_dev_mock: bool = False) -> str:
    stat = path.stat()
    key = (str(path.resolve()), strip_dev_mock)
    cached = _TEXT_FILE_CACHE.get(key)
    if cached and cached[0] == stat.st_mtime_ns and cached[1] == stat.st_size:
        return cached[2]

    text = path.read_text(encoding="utf-8")
    if strip_dev_mock:
        text = _strip_marked_block(
            text,
            "/* WEBAPP_DEV_MOCK_START */",
            "/* WEBAPP_DEV_MOCK_END */",
        )
    _TEXT_FILE_CACHE[key] = (stat.st_mtime_ns, stat.st_size, text)
    if len(_TEXT_FILE_CACHE) > 24:
        _TEXT_FILE_CACHE.clear()
        _TEXT_FILE_CACHE[key] = (stat.st_mtime_ns, stat.st_size, text)
    return text


def _resolve_webapp_js_asset_name() -> str:
    return _resolve_hashed_js_asset_name(
        kind="js",
        base_name="subscription_webapp",
    )


def _webapp_chunk_imports(asset_name: str) -> tuple[list[str], list[str]]:
    """The files a file of the Mini App imports at its start and those it opens later.

    A file's name changes with its content, so the answer is kept by name.
    """
    cached = _CHUNK_IMPORTS_CACHE.get(asset_name)
    if cached is not None:
        return cached
    try:
        source = (ASSET_DIR / asset_name.partition("?")[0]).read_text(encoding="utf-8")
    except OSError:
        return [], []
    if len(_CHUNK_IMPORTS_CACHE) >= 256:
        _CHUNK_IMPORTS_CACHE.clear()
    found = _CHUNK_IMPORT.findall(source)
    imports = [name for later, name in found if not later], [name for later, name in found if later]
    _CHUNK_IMPORTS_CACHE[asset_name] = imports
    return imports


def _webapp_startup_chunk_names(js_asset_name: str, home_views: Iterable[str] = ()) -> list[str]:
    """The files the first screen needs besides the main bundle, with all they import.

    The browser learns of an import only from the file it has downloaded, one round trip
    late for every step, unless the shell names them. ``home_views`` are the views of the
    home screen the theme chose: the shell stays hidden until their code is there.
    """
    views = tuple(f"subscription_webapp.Home{view.capitalize()}View." for view in home_views)
    names = [js_asset_name]
    for name in names:
        # The list grows while it is read: what a file imports is read in its turn.
        now, later = _webapp_chunk_imports(name)
        wanted = [*now, *(chunk for chunk in later if chunk.startswith(views))]
        names.extend(chunk for chunk in dict.fromkeys(wanted) if chunk not in names)
    return names[1:]


def _resolve_webapp_admin_js_asset_name() -> str:
    # The admin bundle is lazy-loaded from the already running Mini App. It now
    # ships content-hashed alongside the main bundle (same build, deterministic
    # hashes, served immutable), so iOS WebViews fetch fresh admin assets on every
    # deploy. The App.svelte loader falls back to the bare runtime build name if a
    # hashed asset ever 404s.
    return _resolve_hashed_js_asset_name(
        kind="admin-js",
        base_name="subscription_webapp_admin",
    )


def _resolve_hashed_js_asset_name(*, kind: str, base_name: str) -> str:
    cached = _get_cached_asset_name(kind)
    if cached:
        return cached
    minified_assets = []
    pattern = re.compile(rf"{re.escape(base_name)}\.min\.[0-9a-f]{{8}}\.js")
    for path in ASSET_DIR.glob(f"{base_name}.min.*.js"):
        if not pattern.fullmatch(path.name):
            continue
        try:
            minified_assets.append((path.stat().st_mtime, path.name))
        except OSError:
            continue
    if minified_assets:
        minified_assets.sort(reverse=True)
        return _set_cached_asset_name(kind, minified_assets[0][1])
    return _set_cached_asset_name(kind, _stable_asset_name_with_version(f"{base_name}.js"))


def _resolve_webapp_css_asset_name() -> str:
    return _resolve_hashed_css_asset_name(
        kind="css",
        base_name="subscription_webapp",
    )


def _resolve_webapp_admin_css_asset_name() -> str:
    # Content-hashed and immutable, same rationale as the admin JS bundle above.
    return _resolve_hashed_css_asset_name(
        kind="admin-css",
        base_name="subscription_webapp_admin",
    )


def _resolve_hashed_css_asset_name(*, kind: str, base_name: str) -> str:
    cached = _get_cached_asset_name(kind)
    if cached:
        return cached
    hashed_assets = []
    pattern = re.compile(rf"{re.escape(base_name)}\.[0-9a-f]{{8}}\.css")
    for path in ASSET_DIR.glob(f"{base_name}.*.css"):
        if not pattern.fullmatch(path.name):
            continue
        try:
            hashed_assets.append((path.stat().st_mtime, path.name))
        except OSError:
            continue
    if hashed_assets:
        hashed_assets.sort(reverse=True)
        return _set_cached_asset_name(kind, hashed_assets[0][1])
    return _set_cached_asset_name(kind, _stable_asset_name_with_version(f"{base_name}.css"))


def _stable_asset_name_with_version(filename: str) -> str:
    path = ASSET_DIR / filename
    try:
        stat = path.stat()
    except OSError:
        return filename

    raw_version = f"{filename}:{int(stat.st_mtime_ns)}:{int(stat.st_size)}"
    version = hashlib.sha256(raw_version.encode("utf-8")).hexdigest()[:8]
    return f"{filename}?v={version}"


def _get_cached_asset_name(kind: str) -> str | None:
    key = (str(ASSET_DIR.resolve()), kind)
    cached = _ASSET_NAME_CACHE.get(key)
    if not cached:
        return None
    cached_at, filename = cached
    if time.monotonic() - cached_at >= _ASSET_NAME_CACHE_TTL_SECONDS:
        return None
    return filename


def _set_cached_asset_name(kind: str, filename: str) -> str:
    key = (str(ASSET_DIR.resolve()), kind)
    _ASSET_NAME_CACHE[key] = (time.monotonic(), filename)
    return filename


def _strip_marked_block(html: str, start_marker: str, end_marker: str) -> str:
    start = html.find(start_marker)
    if start == -1:
        return html
    end = html.find(end_marker, start)
    if end == -1:
        return html[:start]
    return html[:start] + html[end + len(end_marker) :]
