"""Check pictures uploaded for checkout layouts; stored bytes are addressed by SHA-256."""

from __future__ import annotations

import hashlib
import io
from dataclasses import dataclass

from PIL import Image

from bot.services.checkout_layout_schema import CHECKOUT_LAYOUT_ASSET_PATH
from config.svg_icons import validated_svg

CHECKOUT_ASSET_MAX_BYTES = 300 * 1024
CHECKOUT_ASSET_MAX_PIXELS = 16_000_000
CHECKOUT_ASSET_CONTENT_TYPES: dict[str, str] = {
    "png": "image/png",
    "jpg": "image/jpeg",
    "webp": "image/webp",
    "svg": "image/svg+xml",
}
_PIL_FORMATS = {"png": "PNG", "jpg": "JPEG", "webp": "WEBP"}


class CheckoutAssetError(ValueError):
    """An upload that is not a supported picture; `code` is the API error code."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


@dataclass(frozen=True)
class CheckoutAsset:
    sha256: str
    extension: str
    content_type: str
    body: bytes

    @property
    def url(self) -> str:
        return asset_url(self.sha256, self.extension)


def asset_url(sha256: str, extension: str) -> str:
    return f"{CHECKOUT_LAYOUT_ASSET_PATH}/{sha256}.{extension}"


def extension_for(content_type: str) -> str | None:
    return next(
        (ext for ext, known in CHECKOUT_ASSET_CONTENT_TYPES.items() if known == content_type),
        None,
    )


def _detect_extension(body: bytes, content_type: str, filename: str) -> str | None:
    if body.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if body.startswith(b"\xff\xd8\xff"):
        return "jpg"
    if len(body) > 12 and body[:4] == b"RIFF" and body[8:12] == b"WEBP":
        return "webp"
    declared = content_type.split(";", 1)[0].strip().lower()
    head = body[:1024].lstrip().lower()
    looks_svg = head.startswith((b"<svg", b"<?xml")) and b"<svg" in head
    if looks_svg or (declared == "image/svg+xml" or filename.lower().endswith(".svg")):
        return "svg" if b"<svg" in body[:4096].lower() else None
    return None


def prepare_checkout_asset(
    body: bytes, content_type: str = "", filename: str = ""
) -> CheckoutAsset:
    """Validate an upload: PNG, JPEG, WebP or inert SVG up to 300 KB."""

    if not body:
        raise CheckoutAssetError("checkout_asset_invalid", "empty file")
    if len(body) > CHECKOUT_ASSET_MAX_BYTES:
        raise CheckoutAssetError("checkout_asset_too_large", "file is larger than 300 KB")
    extension = _detect_extension(body, content_type, filename)
    if extension is None:
        raise CheckoutAssetError("checkout_asset_unsupported", "use PNG, JPEG, WebP or SVG")
    if extension == "svg":
        try:
            body = validated_svg(body)
        except ValueError as exc:
            raise CheckoutAssetError("checkout_asset_invalid", str(exc)) from exc
    else:
        try:
            with Image.open(io.BytesIO(body), formats=(_PIL_FORMATS[extension],)) as image:
                if image.width * image.height > CHECKOUT_ASSET_MAX_PIXELS:
                    raise CheckoutAssetError("checkout_asset_invalid", "image is too large")
                image.verify()
        except CheckoutAssetError:
            raise
        except Exception as exc:
            # A damaged file breaks the decoders in many ways (SyntaxError, struct.error...).
            raise CheckoutAssetError("checkout_asset_invalid", "broken image") from exc
    return CheckoutAsset(
        sha256=hashlib.sha256(body).hexdigest(),
        extension=extension,
        content_type=CHECKOUT_ASSET_CONTENT_TYPES[extension],
        body=body,
    )
