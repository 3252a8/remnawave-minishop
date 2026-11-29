"""Android App Link verification and post-payment return handoff routes."""

from __future__ import annotations

import html
import json
import re
from urllib.parse import urlsplit

from aiohttp import web

from bot.app.web.context import get_i18n, get_settings
from config.settings import Settings

from .auth_common import _public_webapp_base_url
from .common import _normalize_language

PAYMENT_RETURN_PATH = "/payment-return"
ANDROID_ASSETLINKS_PATH = "/.well-known/assetlinks.json"
ANDROID_APP_RETURN_TARGET = "android_app"
ANDROID_DEFAULT_PACKAGE_NAME = "com.freemanvpn.android"
ANDROID_PAYMENT_RETURN_SCHEME = "freemanvpn"
ANDROID_PAYMENT_RETURN_HOST = "payment-return"

_PACKAGE_NAME_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_]*(?:\.[A-Za-z][A-Za-z0-9_]*)+$")
_SHA256_FINGERPRINT_RE = re.compile(r"^(?:[0-9A-Fa-f]{2}:){31}[0-9A-Fa-f]{2}$")
_SHA256_HEX_RE = re.compile(r"^[0-9A-Fa-f]{64}$")

_PAYMENT_RETURN_I18N_KEYS: dict[str, str] = {
    "title": "wa_payment_return_title",
    "hint": "wa_payment_return_hint",
    "manualHint": "wa_payment_return_manual_hint",
    "button": "wa_payment_return_button",
    "closeHint": "wa_payment_return_close_hint",
}

_PAYMENT_RETURN_I18N_FALLBACKS: dict[str, str] = {
    "wa_payment_return_title": "Returning to app",
    "wa_payment_return_hint": "Opening the VPN app to check your payment status...",
    "wa_payment_return_manual_hint": (
        "If the app did not open automatically, tap the button below."
    ),
    "wa_payment_return_button": "Return to app",
    "wa_payment_return_close_hint": "You can also close this tab to return to the app.",
}


def normalize_android_package_name(raw: str | None) -> str:
    candidate = str(raw or "").strip()
    if candidate and _PACKAGE_NAME_RE.fullmatch(candidate):
        return candidate
    return ANDROID_DEFAULT_PACKAGE_NAME


def parse_sha256_cert_fingerprints(raw: str | None) -> list[str]:
    """Parse comma/newline/whitespace-separated SHA-256 cert fingerprints."""
    text = str(raw or "").strip()
    if not text:
        return []
    result: list[str] = []
    seen: set[str] = set()
    for token in re.split(r"[\s,;]+", text):
        cleaned = token.strip()
        if not cleaned:
            continue
        if _SHA256_FINGERPRINT_RE.fullmatch(cleaned):
            normalized = cleaned.upper()
        elif _SHA256_HEX_RE.fullmatch(cleaned):
            upper = cleaned.upper()
            normalized = ":".join(upper[i : i + 2] for i in range(0, 64, 2))
        else:
            continue
        if normalized not in seen:
            seen.add(normalized)
            result.append(normalized)
    return result


def resolve_payment_return_url(
    request: web.Request,
    settings: Settings,
    return_target: str | None,
) -> str | None:
    """Resolve an allowlisted HTTPS return URL for native-app checkouts.

    Only explicitly allowlisted targets (currently ``android_app``) resolve to
    an override URL on this backend's own origin; arbitrary client URLs are
    never accepted.
    """
    if str(return_target or "").strip().lower() != ANDROID_APP_RETURN_TARGET:
        return None
    base_url = _public_webapp_base_url(settings, request).strip().rstrip("/")
    parsed = urlsplit(base_url)
    if parsed.scheme not in {"https", "http"} or not parsed.netloc:
        return None
    if parsed.username or parsed.password:
        return None
    return (
        f"{parsed.scheme}://{parsed.netloc}{PAYMENT_RETURN_PATH}?target={ANDROID_APP_RETURN_TARGET}"
    )


def _payment_return_i18n_payload(request: web.Request, lang: str) -> dict[str, str]:
    i18n_instance: object | None = get_i18n(request)
    gettext = getattr(i18n_instance, "gettext", None)
    payload: dict[str, str] = {}
    for payload_key, i18n_key in _PAYMENT_RETURN_I18N_KEYS.items():
        fallback = _PAYMENT_RETURN_I18N_FALLBACKS[i18n_key]
        value = ""
        if callable(gettext):
            try:
                value = str(gettext(lang, i18n_key) or "")
            except Exception:
                value = ""
        payload[payload_key] = value if value and value != i18n_key else fallback
    return payload


def _request_language(request: web.Request, settings: Settings) -> str:
    query = getattr(request, "query", {}) or {}
    explicit = str(query.get("lang") or "").strip()
    if explicit:
        return _normalize_language(explicit)
    accept = str(request.headers.get("Accept-Language") or "").strip().lower()
    if accept.startswith("ru"):
        return "ru"
    if accept.startswith("en"):
        return "en"
    return _normalize_language(getattr(settings, "DEFAULT_LANGUAGE", "ru"))


async def android_assetlinks_route(request: web.Request) -> web.Response:
    """Serve Android Digital Asset Links for App Link verification."""
    settings: Settings = get_settings(request)
    fingerprints = parse_sha256_cert_fingerprints(
        getattr(settings, "ANDROID_APP_LINK_SHA256_CERT_FINGERPRINTS", "")
    )
    if not fingerprints:
        raise web.HTTPNotFound(text="assetlinks_not_configured")
    package_name = normalize_android_package_name(
        getattr(settings, "ANDROID_APP_LINK_PACKAGE_NAME", ANDROID_DEFAULT_PACKAGE_NAME)
    )
    payload = [
        {
            "relation": ["delegate_permission/common.handle_all_urls"],
            "target": {
                "namespace": "android_app",
                "package_name": package_name,
                "sha256_cert_fingerprints": fingerprints,
            },
        }
    ]
    response = web.Response(
        text=json.dumps(payload, separators=(",", ":")),
        content_type="application/json",
        charset="utf-8",
    )
    response.headers["Cache-Control"] = "public, max-age=300"
    return response


async def payment_return_route(request: web.Request) -> web.Response:
    """Fallback HTML page that switches back to the Android VPN app after checkout.

    When Android App Links are verified via ``/.well-known/assetlinks.json``,
    Android intercepts ``https://<host>/payment-return`` directly before this
    page finishes rendering. When App Links are unverified or a browser/bank
    in-app webview loads this URL anyway, the page invokes the app's Android
    intent URI and displays a one-tap button back to ``CheckoutActivity``.
    """
    settings: Settings = get_settings(request)
    if not settings.WEBAPP_ENABLED:
        raise web.HTTPNotFound(text="webapp_disabled")

    nonce = html.escape(str(request.get("csp_nonce", "")), quote=True)
    lang = _request_language(request, settings)
    messages = _payment_return_i18n_payload(request, lang)
    package_name = normalize_android_package_name(
        getattr(settings, "ANDROID_APP_LINK_PACKAGE_NAME", ANDROID_DEFAULT_PACKAGE_NAME)
    )
    intent_url = (
        f"intent://{ANDROID_PAYMENT_RETURN_HOST}"
        f"#Intent;scheme={ANDROID_PAYMENT_RETURN_SCHEME};package={package_name};end"
    )
    scheme_url = f"{ANDROID_PAYMENT_RETURN_SCHEME}://{ANDROID_PAYMENT_RETURN_HOST}"

    title_html = html.escape(messages["title"], quote=False)
    hint_html = html.escape(messages["hint"], quote=False)
    manual_hint_json = json.dumps(messages["manualHint"], ensure_ascii=False).replace("</", "<\\/")
    button_html = html.escape(messages["button"], quote=False)
    close_hint_html = html.escape(messages["closeHint"], quote=False)
    intent_url_attr = html.escape(intent_url, quote=True)
    intent_url_json = json.dumps(intent_url).replace("</", "<\\/")
    scheme_url_json = json.dumps(scheme_url).replace("</", "<\\/")

    html_text = f"""<!doctype html>
<html lang="{html.escape(lang, quote=True)}">
  <head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <meta name="referrer" content="no-referrer">
    <link rel="icon" href="data:," sizes="any">
    <title>{title_html}</title>
    <style nonce="{nonce}">
      :root {{
        color-scheme: dark;
        --bg: #191a1c;
        --card: #222428;
        --accent: #ff6b1e;
        --accent-contrast: #191a1c;
        --text: #f5f5f7;
        --muted: #a1a7b3;
        font-family:
          Inter, ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI",
          sans-serif;
        background: var(--bg);
        color: var(--text);
      }}
      body {{
        min-height: 100dvh;
        margin: 0;
        display: grid;
        place-items: center;
        padding: 24px;
        box-sizing: border-box;
      }}
      main {{
        width: min(100%, 400px);
        background: var(--card);
        border-radius: 16px;
        padding: 28px 22px;
        box-sizing: border-box;
        display: grid;
        gap: 14px;
        text-align: center;
      }}
      h1 {{
        margin: 0;
        font-size: 22px;
        line-height: 1.25;
      }}
      p {{
        margin: 0;
        color: var(--muted);
        font-size: 15px;
        line-height: 1.5;
      }}
      .button {{
        display: inline-flex;
        min-height: 48px;
        align-items: center;
        justify-content: center;
        border-radius: 12px;
        background: var(--accent);
        color: var(--accent-contrast);
        padding: 0 20px;
        font: inherit;
        font-weight: 700;
        text-decoration: none;
        margin-top: 6px;
      }}
      .sub {{
        font-size: 13px;
      }}
    </style>
  </head>
  <body>
    <main>
      <h1>{title_html}</h1>
      <p id="status">{hint_html}</p>
      <a id="open-app" class="button" href="{intent_url_attr}" rel="noreferrer">{button_html}</a>
      <p class="sub">{close_hint_html}</p>
    </main>
    <script nonce="{nonce}">
      (() => {{
        const intentUrl = {intent_url_json};
        const schemeUrl = {scheme_url_json};
        const manualHint = {manual_hint_json};
        const statusEl = document.getElementById("status");
        const openLink = document.getElementById("open-app");
        const isAndroid = /Android/i.test(navigator.userAgent || "");
        const target = isAndroid ? intentUrl : schemeUrl;
        if (openLink) openLink.href = target;
        let leftPage = false;
        window.addEventListener("pagehide", () => {{ leftPage = true; }});
        document.addEventListener("visibilitychange", () => {{
          if (document.hidden) leftPage = true;
        }});
        window.setTimeout(() => {{
          window.location.href = target;
          window.setTimeout(() => {{
            if (!leftPage && statusEl) statusEl.textContent = manualHint;
          }}, 1200);
        }}, 80);
      }})();
    </script>
  </body>
</html>
"""
    response = web.Response(text=html_text, content_type="text/html", charset="utf-8")
    response.headers["Cache-Control"] = "no-store"
    return response
