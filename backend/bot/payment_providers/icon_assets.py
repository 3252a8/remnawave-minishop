"""Local, operator-selected payment images; extension methods use the same rules."""

import re

PAYMENT_ICON_PATH = "/webapp-uploaded-logo/payments"
PAYMENT_ICON_FILENAME = re.compile(r"icon-[a-f0-9]{32}\.(?:png|svg)")
PROVIDER_MARKS = frozenset({"/provider-logos/stripe.png", "/provider-logos/yookassa.png"})


def payment_icon_url(value: str | None, provider_logo: str | None) -> str | None:
    if not value:
        return None
    if value == "provider-logo":
        return provider_logo if provider_logo in PROVIDER_MARKS else None
    base, _, name = value.rpartition("/")
    return value if base == PAYMENT_ICON_PATH and PAYMENT_ICON_FILENAME.fullmatch(name) else None
