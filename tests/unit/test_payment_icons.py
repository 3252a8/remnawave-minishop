"""A payment button's own icon: a picture of the media library, or one uploaded before it."""

import asyncio
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest
from aiohttp import web

from bot.app.web.admin_api_impl import payment_icons
from bot.payment_providers import resolve_provider_presentation
from bot.payment_providers.icon_assets import payment_icon_url
from bot.payment_providers.registry import get_provider_spec

PICTURE = f"/api/checkout-layouts/assets/{'a' * 64}.webp"
FORMER = f"/webapp-uploaded-logo/payments/icon-{'b' * 32}.png"


@pytest.mark.parametrize("value", [PICTURE, FORMER])
def test_a_picture_of_the_shop_is_an_icon(value: str) -> None:
    assert payment_icon_url(value, None) == value


@pytest.mark.parametrize(
    "value",
    [
        "CreditCard",
        "",
        None,
        "https://example.com/icon.png",
        f"https://example.com{PICTURE}",
        f"{PICTURE}?x=1",
        PICTURE.replace("webp", "woff2"),
        "builtin:orbit",
        "/webapp-uploaded-logo/payments/../logo.png",
    ],
)
def test_nothing_else_is_shown_as_a_picture(value: str | None) -> None:
    assert payment_icon_url(value, None) is None


def test_provider_mark_only_for_supported_provider() -> None:
    mark = "/provider-logos/stripe.png"
    assert payment_icon_url("provider-logo", mark) == mark
    assert payment_icon_url("provider-logo", "/custom.svg") is None


def test_a_button_shows_the_picture_and_keeps_its_icon_for_older_apps() -> None:
    spec = get_provider_spec("stars")
    assert spec is not None
    settings = SimpleNamespace(PAYMENT_STARS_WEBAPP_ICON=PICTURE, DEFAULT_LANGUAGE="ru")
    shown = resolve_provider_presentation(spec, settings)
    assert shown.webapp_icon_url == PICTURE
    assert shown.webapp_icon == spec.webapp_icon


def test_a_former_icon_is_still_served(tmp_path: Path) -> None:
    name = FORMER.rpartition("/")[2]
    (tmp_path / name).write_bytes(b"png")
    request = MagicMock()

    def served(filename: str) -> web.StreamResponse:
        request.match_info = {"filename": filename}
        with patch.object(payment_icons, "ICON_DIR", tmp_path):
            answer: web.StreamResponse = asyncio.run(
                payment_icons.payment_icon_asset_route(request)
            )
        return answer

    response = served(name)
    assert response.content_type == "image/png"
    assert "immutable" in response.headers["Cache-Control"]
    for missing in (f"icon-{'c' * 32}.png", "../secret.png"):
        with pytest.raises(web.HTTPNotFound):
            served(missing)
