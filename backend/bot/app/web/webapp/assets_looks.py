"""Style sheets of the looks the core draws (theme contract 2).

A theme built from settings (``builder.json``) chooses looks: ``surface: win95``,
``density: compact``. The shell carries the choice as attributes, and the core's
rules for a look are gated by them. The large looks are style sheets of their
own, loaded only by the shops whose theme uses them, so nobody else downloads
them. Windows 95 and ASCII are the style sheets of the built-in themes
(``themes/<key>/style.css``), served here with the theme's class read as the look's
attribute, so any theme can choose them, in the cascade layer ``core.base`` (they
keep the cascade they had as themes). The views of the home screen's subscription
(``home_view``) are sheets too, ``home-<view>.css``, made by the build from the view's styles
and those of the parts of the checkout window it draws with
(``frontend/scripts/home-view-sheets.mjs``) and served in ``core.looks``.
``frontend/src/lib/theme/looks.ts`` lists the same names
(``THEME_LOOK_STYLE_SHEETS``); the theme contract carries them.

The first frame of the Mini App gets the attributes on ``<html>`` and the
style sheets as ``<link>``, next to the theme's tokens.
"""

from __future__ import annotations

import hashlib
import html
import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from aiohttp import web

from bot.app.web.context import get_settings
from config.settings import Settings
from config.theme_packages.builder_effects import day_in
from config.theme_packages.css import wrap_in_layer
from config.webapp_themes_store import DEFAULT_THEMES_SOURCE_DIR

from .asset_paths import APP_ROOT, ASSET_DIR
from .assets_static import _gzip_body_cached, _request_accepts_encoding

# The legacy looks keep the cascade they had as themes of theme_api 1 (core.base);
# frontend/scripts/css-layers.mjs LOOK_SHEETS_LAYER is the same.
LOOKS_LAYER = "core.base"
HOME_VIEW_SHEETS_LAYER = "core.looks"
HOME_VIEW_STYLE_SHEETS = (
    "line",
    "ticket",
    "ring",
    "plate",
    "stage",
    "poster",
    "scale",
    "compact",
)
LOOK_STYLE_SHEETS = (
    "win95",
    "ascii",
    "home-line",
    "home-ticket",
    "home-ring",
    "home-plate",
    "home-stage",
    "home-poster",
    "home-scale",
    "home-compact",
    "effect-fall",
)
# The effects of themes (``effect-<id>``, frontend/src/styles/effects): new looks, in core.looks.
EFFECT_SHEET_PREFIX = "effect-"
LOOKS_ROUTE = "/webapp-looks"
LOOKS_BUILT_DIR = ASSET_DIR / "looks"
# The built-in themes whose style sheets are looks (THEME_SHEETS of look-sheets.mjs).
LOOK_THEMES = {"win95": "windows95", "ascii": "ascii"}
EFFECTS_SOURCE_DIR = APP_ROOT / "frontend" / "src" / "styles" / "effects"

# Served text by file, change time and size: wrapping parses the sheet.
_LOOK_CSS_CACHE: dict[str, tuple[int, int, str, str]] = {}


def _look_layer(name: str) -> str:
    return (
        HOME_VIEW_SHEETS_LAYER if name.startswith(("home-", EFFECT_SHEET_PREFIX)) else LOOKS_LAYER
    )


def _look_source(name: str) -> Path | None:
    if name not in LOOK_STYLE_SHEETS:
        return None
    # The home views are made by the build: there is no source to serve as it is.
    if name.startswith("home-"):
        places = [LOOKS_BUILT_DIR / f"{name}.css"]
    elif name.startswith(EFFECT_SHEET_PREFIX):
        source = EFFECTS_SOURCE_DIR / f"{name.removeprefix(EFFECT_SHEET_PREFIX)}.css"
        places = [LOOKS_BUILT_DIR / f"{name}.css", source]
    else:
        places = [DEFAULT_THEMES_SOURCE_DIR / LOOK_THEMES[name] / "style.css"]
    return next((path for path in places if path.is_file()), None)


def _as_look(css: str, name: str) -> str:
    """A built-in theme's sheet read as the look: its class is the look's attribute."""
    theme = re.escape(LOOK_THEMES[name])
    return re.sub(rf"\.theme-key-{theme}(?![\w-])", f'[data-look-surface="{name}"]', css)


def look_style_sheet(name: str) -> tuple[str, str] | None:
    """The served text of a look's style sheet and its version, or ``None``."""
    path = _look_source(name)
    if path is None:
        return None
    try:
        stat = path.stat()
        cached = _LOOK_CSS_CACHE.get(name)
        if cached and cached[0] == stat.st_mtime_ns and cached[1] == stat.st_size:
            return cached[2], cached[3]
        css = path.read_text(encoding="utf-8")
        text = wrap_in_layer(_as_look(css, name) if name in LOOK_THEMES else css, _look_layer(name))
    except OSError:
        return None
    version = hashlib.sha256(text.encode("utf-8")).hexdigest()[:12]
    _LOOK_CSS_CACHE[name] = (stat.st_mtime_ns, stat.st_size, text, version)
    return text, version


def look_style_sheets_version() -> str:
    """One version for every look sheet: a new build is a new address in the Mini App."""
    versions = [item[1] for name in LOOK_STYLE_SHEETS if (item := look_style_sheet(name))]
    return hashlib.sha256("|".join(versions).encode("utf-8")).hexdigest()[:12] if versions else ""


def look_style_sheet_href(name: str) -> str:
    """Same address as ``lookStyleSheetHref()`` of the Mini App (``looks.ts``)."""
    version = look_style_sheets_version()
    return f"{LOOKS_ROUTE}/{name}.css" + (f"?v={version}" if version else "")


def theme_look_attributes(theme: Any) -> dict[str, str]:
    """The shell attributes of a theme entry: none for a theme without settings.

    With them the attributes of the effect drawn now, as far as the server knows it:
    always or today between its days (UTC). An effect of a plugin's event waits for
    the plugin's signal in the Mini App.
    """
    looks = getattr(theme, "looks", None)
    attributes = looks.attributes() if looks is not None else {}
    return {**attributes, **initial_effect_attributes(theme)}


def initial_effect_attributes(theme: Any, now: datetime | None = None) -> dict[str, str]:
    today = (now or datetime.now(UTC)).strftime("%m-%d")
    for effect in getattr(theme, "effects", None) or []:
        if effect.when == "dates":
            if not (effect.start and effect.end and day_in(today, effect.start, effect.end)):
                continue
        elif effect.when != "always":
            continue
        shape = effect.shape if effect.shape and effect.shape != "event" else "snow"
        return {
            "data-effect-fall": shape,
            "data-effect-fall-amount": effect.amount or "few",
            "data-effect-fall-layer": effect.layer or "behind",
        }
    return {}


def theme_look_style_sheets(theme: Any) -> list[str]:
    attributes = theme_look_attributes(theme)
    chosen = {
        f"home-{value}" if attribute == "data-home-view" else value
        for attribute, value in attributes.items()
    }
    # «Compact» of a shop that does not arrange its blocks is the core's own summary.
    layout = getattr(theme, "layout", None)
    if not getattr(getattr(layout, "home", None), "order", None):
        chosen.discard("home-compact")
    if "data-effect-fall" in attributes:
        chosen.add("effect-fall")
    if hero_sheet := hero_sheet_view(theme):
        chosen.add(f"home-{hero_sheet}")
    return [name for name in LOOK_STYLE_SHEETS if name in chosen]


# The home view whose sheet draws a hero (its parts and its own rules); ``HERO_VIEW_SHEETS``
# of ``hero.ts``.
HERO_VIEW_SHEETS = {"glass": "stage", "picture": "poster", "own": "poster"}


def hero_sheet_view(theme: Any) -> str:
    """The home view a theme's hero needs the sheet of, or "" without a hero."""
    layout = getattr(theme, "layout", None)
    home = getattr(layout, "home", None)
    hero = getattr(home, "hero", None)
    return HERO_VIEW_SHEETS.get(hero.view, "") if hero is not None else ""


def theme_home_views(theme: Any) -> list[str]:
    """The views of the home screen whose code the theme's first frame waits for."""
    return [
        name.removeprefix("home-")
        for name in theme_look_style_sheets(theme)
        if name.startswith("home-")
    ]


def initial_looks_head_markup(theme: Any) -> str:
    """``<link>`` of the look sheets a theme needs, for the first frame."""
    return "\n".join(
        f'<link rel="stylesheet" href="{html.escape(look_style_sheet_href(name), quote=True)}" '
        f'data-initial-look-css="{name}">'
        for name in theme_look_style_sheets(theme)
    )


def with_initial_look_attributes(page: str, theme: Any) -> str:
    """``<html>`` of the page with the theme's look attributes, for the first frame."""
    attributes = theme_look_attributes(theme)
    if not attributes:
        return page
    rendered = "".join(
        f' {name}="{html.escape(value, quote=True)}"' for name, value in attributes.items()
    )
    start = page.find("<html")
    if start < 0:
        return page
    end = start + len("<html")
    return page[:end] + rendered + page[end:]


async def look_css_route(request: web.Request) -> web.Response:
    settings: Settings = get_settings(request)
    if not settings.WEBAPP_ENABLED:
        raise web.HTTPNotFound(text="webapp_disabled")
    served = look_style_sheet(str(request.match_info.get("name") or ""))
    if served is None:
        raise web.HTTPNotFound(text="look_css_not_found")
    text, version = served
    etag = f'W/"look-{version}"'
    query = getattr(request, "query", {}) or {}
    # The Mini App asks with the version of all the sheets (``look_style_sheet_href``); the
    # sheet's own version is the same promise: either names this text and nothing else.
    asked = query.get("v")
    cache_control = (
        "public, max-age=31536000, immutable"
        if asked and asked in (version, look_style_sheets_version())
        else "no-cache"
    )
    if request.headers.get("If-None-Match", "") == etag:
        response = web.Response(status=304)
    else:
        body = text.encode("utf-8")
        if _request_accepts_encoding(request, "gzip"):
            response = web.Response(
                body=_gzip_body_cached(etag, body), content_type="text/css", charset="utf-8"
            )
            response.headers["Content-Encoding"] = "gzip"
            response.headers["Vary"] = "Accept-Encoding"
        else:
            response = web.Response(text=text, content_type="text/css", charset="utf-8")
    response.headers["Cache-Control"] = cache_control
    response.headers["ETag"] = etag
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response
