import io
from pathlib import Path
from unittest.mock import patch

from PIL import Image

from bot.app.web.admin_api_impl import payment_icons
from bot.payment_providers.icon_assets import payment_icon_url


def test_normalized_logo_and_immutable_asset(tmp_path: Path):
    image = io.BytesIO()
    Image.new("RGB", (600, 60)).save(image, format="WEBP")
    with patch.object(payment_icons, "ICON_DIR", tmp_path):
        path = payment_icons._store_icon(image.getvalue(), "mark.webp", set())
        assert payment_icons._store_icon(image.getvalue(), "mark.webp", {path}) == path
    assert payment_icon_url(path, None) == path
    with Image.open(tmp_path / path.split("/")[-1]) as result:
        assert result.size == (512, 51)
        assert result.format == "PNG"


def test_provider_mark_only_for_supported_provider():
    assert (
        payment_icon_url("provider-logo", "/provider-logos/stripe.png")
        == "/provider-logos/stripe.png"
    )
    assert payment_icon_url("provider-logo", "/custom.svg") is None
    assert payment_icon_url("CreditCard", None) is None


def test_inert_svg_and_invalid_bytes():
    import pytest

    svg = b'<svg xmlns="http://www.w3.org/2000/svg"><circle cx="2" cy="2" r="2"/></svg>'
    assert payment_icons._normalized_icon(svg, "mark.svg") == (svg, "svg")
    with pytest.raises(ValueError):
        payment_icons._normalized_icon(b"invalid", "mark.png")
