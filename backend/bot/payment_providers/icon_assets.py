"""Operator-selected payment images; extension methods use the same rules.

A button's own picture is one of the media library (``CHECKOUT_LAYOUT_ASSET_URL``). Shops that
chose one before it moved there keep its former address (``PAYMENT_ICON_PATH``).
"""

import re

from config.checkout_art import CHECKOUT_LAYOUT_ASSET_URL

PAYMENT_ICON_PATH = "/webapp-uploaded-logo/payments"
PAYMENT_ICON_FILENAME = re.compile(r"icon-[a-f0-9]{32}\.(?:png|svg)")
PROVIDER_MARKS = frozenset({"/provider-logos/stripe.png", "/provider-logos/yookassa.png"})


def payment_icon_url(value: str | None, provider_logo: str | None) -> str | None:
    if not value:
        return None
    if value == "provider-logo":
        return provider_logo if provider_logo in PROVIDER_MARKS else None
    if CHECKOUT_LAYOUT_ASSET_URL.fullmatch(value):
        return value
    base, _, name = value.rpartition("/")
    return value if base == PAYMENT_ICON_PATH and PAYMENT_ICON_FILENAME.fullmatch(name) else None
