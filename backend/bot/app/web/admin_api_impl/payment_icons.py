"""Store verified local payment pictograms separately from replaceable brand marks."""

import asyncio
import hashlib
import io
import os
import tempfile
import time
from pathlib import Path

from aiohttp import web
from PIL import Image, ImageOps, UnidentifiedImageError

from bot.app.web.context import get_settings
from bot.app.web.route_contracts import (
    STRING_SCHEMA,
    RouteContract,
    ok_envelope_with,
    register_contract,
)
from bot.payment_providers.icon_assets import PAYMENT_ICON_FILENAME, PAYMENT_ICON_PATH
from bot.payment_providers.registry import iter_provider_specs, resolve_provider_presentation
from config.svg_icons import validated_svg

from .auth import _require_admin_user_id
from .common import _error, _ok
from .themes import (
    _IMAGE_MULTIPART_UPLOAD_SCHEMA,
    WEBAPP_UPLOADED_LOGO_DIR,
    _read_uploaded_logo_file,
)

ICON_DIR = WEBAPP_UPLOADED_LOGO_DIR.parent / "payment-icons"


def _normalized_icon(body: bytes, filename: str) -> tuple[bytes, str]:
    if not 0 < len(body) <= 2 * 1024 * 1024:
        raise ValueError("invalid image size")
    if filename.lower().endswith(".svg") or body.lstrip().startswith(b"<"):
        return validated_svg(body), "svg"
    try:
        with Image.open(io.BytesIO(body), formats=("PNG", "JPEG", "WEBP")) as image:
            if image.width * image.height > 8_000_000:
                raise ValueError("image exceeds pixel limit")
            clean = ImageOps.exif_transpose(image).convert("RGBA")
            clean.thumbnail((512, 512), Image.Resampling.LANCZOS)
            target = io.BytesIO()
            clean.save(target, format="PNG")
            return target.getvalue(), "png"
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as exc:
        raise ValueError("invalid image") from exc


def _store_icon(body: bytes, filename: str, keep: set[str]) -> str:
    clean, extension = _normalized_icon(body, filename)
    name = f"icon-{hashlib.sha256(clean).hexdigest()[:32]}.{extension}"
    ICON_DIR.mkdir(parents=True, exist_ok=True)
    cutoff = time.time() - 7 * 86400
    for path in ICON_DIR.iterdir():
        if (
            path.name != name
            and PAYMENT_ICON_FILENAME.fullmatch(path.name)
            and f"{PAYMENT_ICON_PATH}/{path.name}" not in keep
        ):
            try:
                if path.stat().st_mtime < cutoff:
                    path.unlink(missing_ok=True)
            except FileNotFoundError:
                pass
    with tempfile.NamedTemporaryFile(dir=ICON_DIR, delete=False) as handle:
        temp = Path(handle.name)
        try:
            handle.write(clean)
        except OSError:
            handle.close()
            temp.unlink(missing_ok=True)
            raise
    try:
        os.replace(temp, ICON_DIR / name)
    finally:
        temp.unlink(missing_ok=True)
    return f"{PAYMENT_ICON_PATH}/{name}"


async def admin_payment_icon_upload_route(request: web.Request) -> web.Response:
    _require_admin_user_id(request)
    if request.content_type != "multipart/form-data":
        return _error(400, "invalid_payment_icon")
    try:
        body, _, name = await _read_uploaded_logo_file(request)
        settings = get_settings(request)
        keep = {
            url
            for spec in iter_provider_specs()
            if (url := resolve_provider_presentation(spec, settings).webapp_icon_url)
        }
        url = await asyncio.to_thread(_store_icon, body, name, keep)
    except ValueError:
        return _error(400, "invalid_payment_icon")
    return _ok({"icon_url": url})


async def payment_icon_asset_route(request: web.Request) -> web.StreamResponse:
    name = request.match_info["filename"]
    if not PAYMENT_ICON_FILENAME.fullmatch(name) or not (ICON_DIR / name).is_file():
        raise web.HTTPNotFound()
    response = web.FileResponse(
        ICON_DIR / name,
        headers={
            "Cache-Control": "public, max-age=31536000, immutable",
            "X-Content-Type-Options": "nosniff",
            "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; sandbox",
        },
    )
    response.content_type = "image/svg+xml" if name.endswith(".svg") else "image/png"
    return response


def setup_payment_icon_routes(router: web.UrlDispatcher) -> None:
    router.add_post("/api/admin/appearance/payment-icon", admin_payment_icon_upload_route)
    router.add_get(PAYMENT_ICON_PATH + "/{filename}", payment_icon_asset_route)
    register_contract(
        "admin_payment_icon_upload_route",
        RouteContract(
            request_content={"multipart/form-data": _IMAGE_MULTIPART_UPLOAD_SCHEMA},
            response_schema=ok_envelope_with({"icon_url": STRING_SCHEMA}, required=["icon_url"]),
        ),
    )
