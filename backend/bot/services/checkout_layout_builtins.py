"""Built-in checkout layout templates; the backend is their source of truth.

Built-in names are English only: an empty translation means "use the
interface translation", so the admin panel names built-ins by key through
its own locale strings.
"""

from __future__ import annotations

from typing import Any

from bot.services.checkout_layout_schema import CHECKOUT_LAYOUT_SCHEMA_VERSION, CheckoutLayout

CLASSIC_KEY = "classic"

_CARD_FACTS = ["description", "traffic", "devices", "from_price"]
_LABELED_FACTS = [*_CARD_FACTS, "label"]


def _base(key: str, name: str) -> dict[str, Any]:
    return {
        "schema_version": CHECKOUT_LAYOUT_SCHEMA_VERSION,
        "key": key,
        "name": {"en": name},
        "based_on": None,
        "window": {"phone": "center", "desktop": "center"},
        "backdrop": "none",
        "flow": "single",
        "skip_single_choice": True,
        "preselect": "last_paid",
        "motion": "smooth",
        "animate_values": True,
        "density": "regular",
        "haptics": "off",
        "typography": {"title": "m", "price": "m", "card_align": "start"},
        "tariffs": {},
        "scenarios": {},
    }


# Mirrors DEFAULT_CHECKOUT_BLOCKS in layout.ts: today's checkout, block for block, and silent
# like it (the others tick lightly on choices and pay).
_CLASSIC: dict[str, Any] = {
    **_base(CLASSIC_KEY, "Classic"),
    "blocks": [
        {"type": "header", "view": "bar"},
        {"type": "description", "view": "plain"},
        {"type": "tariffs", "view": "list", "show": _CARD_FACTS},
        {"type": "limits", "view": "list"},
        {"type": "periods", "view": "tiles", "badge": "none", "per_month": True},
        {"type": "addons", "view": "sliders"},
        {"type": "methods", "view": "select"},
        {"type": "promo", "view": "field"},
        {"type": "balance", "view": "checkbox"},
        {"type": "summary", "view": "inline"},
    ],
}

# One question per step in a bottom sheet; every step is a tappable list, with the total
# always next to the button.
_STEPS: dict[str, Any] = {
    **_base("steps", "Step by step"),
    "haptics": "light",
    "window": {"phone": "sheet", "desktop": "center"},
    "flow": "steps",
    "blocks": [
        {"type": "header", "view": "bar"},
        {"type": "tariffs", "view": "list", "show": _LABELED_FACTS, "current": "row"},
        {"type": "description", "view": "plain"},
        {"type": "limits", "view": "list"},
        {"type": "periods", "view": "list", "badge": "auto", "per_month": True},
        {"type": "addons", "view": "sliders", "result": True},
        {"type": "promo", "view": "field"},
        {"type": "balance", "view": "checkbox"},
        {"type": "methods", "view": "list"},
        {"type": "summary", "view": "bar"},
    ],
    "scenarios": {
        "tariff_change": {
            "blocks": [
                {"type": "header", "view": "bar"},
                {"type": "tariffs", "view": "list", "show": _LABELED_FACTS},
                {"type": "compare", "view": "changes"},
                {"type": "strategy", "view": "cards"},
                {"type": "methods", "view": "list"},
                {"type": "summary", "view": "bar"},
            ]
        }
    },
}

# Everything on one airy sheet: tabs, a period switch and compact rows.
_COMPACT: dict[str, Any] = {
    **_base("compact", "Compact"),
    "haptics": "light",
    "window": {"phone": "sheet", "desktop": "center"},
    "typography": {"title": "m", "price": "l", "card_align": "start"},
    "blocks": [
        {"type": "header", "view": "bar"},
        # Tabs draw no pictures; the line of the current tariff on a renewal does.
        {
            "type": "tariffs",
            "view": "tabs",
            "show": ["image", *_LABELED_FACTS],
            "current": "row",
        },
        {"type": "limits", "view": "inline"},
        {"type": "periods", "view": "switch", "badge": "auto", "per_month": True},
        {"type": "addons", "view": "stepper", "result": True},
        {"type": "promo", "view": "row"},
        {"type": "balance", "view": "switch"},
        {"type": "methods", "view": "row"},
        {"type": "description", "view": "plain"},
        {"type": "summary", "view": "sticky"},
    ],
    "scenarios": {
        "tariff_change": {
            "blocks": [
                {"type": "header", "view": "bar"},
                {"type": "tariffs", "view": "tabs", "show": _LABELED_FACTS},
                {"type": "compare", "view": "changes"},
                {"type": "strategy", "view": "tiles"},
                {"type": "methods", "view": "row"},
                {"type": "summary", "view": "sticky"},
            ]
        }
    },
}

# A full screen lit in the tariff's colour, two columns on a desktop: a tariff card carousel
# with pictures above the cards, the best period as a wide card and everything else in tiles.
_SHOWCASE_TARIFFS: dict[str, Any] = {
    "type": "tariffs",
    "view": "carousel",
    "show": ["image", *_LABELED_FACTS],
    "image_overflow": True,
    "figures": True,
    "current": "card",
    "ribbon": True,
}
_SHOWCASE_PERIODS: dict[str, Any] = {
    "type": "periods",
    "view": "featured",
    "badge": "auto",
    "per_month": True,
}
_SHOWCASE: dict[str, Any] = {
    **_base("showcase", "Showcase"),
    "haptics": "light",
    "window": {"phone": "page", "desktop": "wide"},
    "backdrop": "tariff",
    "typography": {"title": "l", "price": "l", "card_align": "center"},
    "blocks": [
        {"type": "header", "view": "center"},
        _SHOWCASE_TARIFFS,
        {"type": "limits", "view": "hidden"},
        _SHOWCASE_PERIODS,
        {"type": "addons", "view": "stepper", "result": True},
        {"type": "methods", "view": "tiles"},
        {"type": "promo", "view": "row"},
        {"type": "balance", "view": "switch"},
        {"type": "description", "view": "plain"},
        {"type": "summary", "view": "bar"},
    ],
    "scenarios": {
        "tariff_change": {
            "blocks": [
                {"type": "header", "view": "center"},
                {
                    "type": "tariffs",
                    "view": "pair",
                    "show": ["image", "description", "traffic", "devices"],
                    "image_overflow": True,
                },
                {"type": "compare", "view": "changes"},
                {"type": "strategy", "view": "tiles"},
                {"type": "methods", "view": "tiles"},
                {"type": "summary", "view": "bar"},
            ]
        },
        "addon": {
            "blocks": [
                {"type": "header", "view": "center"},
                {"type": "addons", "view": "cards", "result": True},
                {"type": "methods", "view": "tiles"},
                {"type": "promo", "view": "row"},
                {"type": "balance", "view": "switch"},
                {"type": "summary", "view": "bar"},
            ]
        },
        "balance_topup": {
            "blocks": [
                {"type": "header", "view": "center"},
                {"type": "amount", "view": "hero"},
                {"type": "methods", "view": "tiles"},
                {"type": "summary", "view": "bar"},
            ]
        },
        "gift": {
            "blocks": [
                {"type": "header", "view": "center"},
                _SHOWCASE_TARIFFS,
                {"type": "limits", "view": "hidden"},
                _SHOWCASE_PERIODS,
                {"type": "delivery", "view": "tiles"},
                {"type": "addons", "view": "stepper"},
                {"type": "methods", "view": "tiles"},
                {"type": "promo", "view": "row"},
                {"type": "balance", "view": "switch"},
                {"type": "summary", "view": "bar"},
            ]
        },
    },
}

# A poster: the tariff's picture over the whole screen, its name in a serif print, and
# everything else in strips of thin lines without cards or rounded corners.
_POSTER_TARIFFS: dict[str, Any] = {
    "type": "tariffs",
    "view": "poster",
    "show": ["image", "description", "traffic", "devices", "premium", "label", "corner"],
    "figures": True,
    "current": "poster",
}
_POSTER_PERIODS: dict[str, Any] = {
    "type": "periods",
    "view": "strip",
    "badge": "none",
    "per_month": False,
}
_POSTER_PAYMENT: list[dict[str, Any]] = [
    {"type": "methods", "view": "strip"},
    {"type": "promo", "view": "row"},
    {"type": "balance", "view": "switch"},
]
_POSTER_PAY: dict[str, Any] = {"type": "summary", "view": "sticky"}
_POSTER: dict[str, Any] = {
    **_base("poster", "Poster"),
    "haptics": "light",
    "window": {"phone": "page", "desktop": "split"},
    "backdrop": "picture",
    "surface": {"corners": "square", "edges": "lines", "palette": "paper"},
    "typography": {"title": "l", "price": "m", "card_align": "start", "title_font": "serif"},
    "blocks": [
        {"type": "header", "view": "caption"},
        _POSTER_TARIFFS,
        {"type": "limits", "view": "hidden"},
        _POSTER_PERIODS,
        {"type": "addons", "view": "stepper"},
        *_POSTER_PAYMENT,
        {"type": "description", "view": "plain"},
        _POSTER_PAY,
    ],
    "scenarios": {
        "renewal": {"picture": "builtin:blocks"},
        "tariff_change": {
            "blocks": [
                {"type": "header", "view": "caption"},
                {**_POSTER_TARIFFS, "show": ["image", "label", "corner"]},
                {"type": "compare", "view": "changes"},
                {"type": "strategy", "view": "strip"},
                {"type": "methods", "view": "strip"},
                _POSTER_PAY,
            ]
        },
        "addon": {
            "picture": "builtin:orbits",
            "blocks": [
                {"type": "header", "view": "caption"},
                {"type": "addons", "view": "strip", "result": True},
                *_POSTER_PAYMENT,
                _POSTER_PAY,
            ],
        },
        "balance_topup": {
            "picture": "builtin:sun",
            "blocks": [
                {"type": "header", "view": "caption"},
                {"type": "amount", "view": "strip"},
                {"type": "methods", "view": "strip"},
                _POSTER_PAY,
            ],
        },
        "gift": {
            "blocks": [
                {"type": "header", "view": "caption"},
                {
                    **_POSTER_TARIFFS,
                    "figures": False,
                    "show": ["image", "traffic", "devices", "label", "corner"],
                },
                {"type": "limits", "view": "hidden"},
                _POSTER_PERIODS,
                {"type": "delivery", "view": "strip"},
                {"type": "addons", "view": "stepper"},
                *_POSTER_PAYMENT,
                _POSTER_PAY,
            ]
        },
    },
}

# A glass object on a lit stage: the tariff's figure or the screen's own thing, a plate with
# its name and numbers under it, and choices in glass tiles.
_PRISM_TARIFFS: dict[str, Any] = {
    "type": "tariffs",
    "view": "poster",
    "show": ["image", "description", "traffic", "devices", "label", "corner"],
    "figures": True,
    "current": "poster",
    "switcher": "neighbours",
    "scale": True,
}
_PRISM_PAYMENT: list[dict[str, Any]] = [
    {"type": "methods", "view": "strip"},
    {"type": "promo", "view": "row"},
    {"type": "balance", "view": "switch"},
]
_PRISM_PERIODS: dict[str, Any] = {
    "type": "periods",
    "view": "strip",
    "badge": "none",
    "per_month": False,
}
_PRISM_PAY: dict[str, Any] = {"type": "summary", "view": "sticky"}
_PRISM: dict[str, Any] = {
    **_base("prism", "Prism"),
    "haptics": "light",
    "window": {"phone": "page", "desktop": "split"},
    "backdrop": "object",
    "surface": {
        "corners": "theme",
        "edges": "lines",
        "palette": "studio",
        "lead": "plate",
        "tiles": "glass",
    },
    "typography": {"title": "l", "price": "m", "card_align": "start", "title_font": "grotesque"},
    "blocks": [
        {"type": "header", "view": "caption"},
        _PRISM_TARIFFS,
        {"type": "limits", "view": "hidden"},
        _PRISM_PERIODS,
        {"type": "addons", "view": "stepper"},
        *_PRISM_PAYMENT,
        {"type": "description", "view": "plain"},
        _PRISM_PAY,
    ],
    "scenarios": {
        "renewal": {"picture": "builtin:ring"},
        "tariff_change": {
            "blocks": [
                {"type": "header", "view": "caption"},
                {**_PRISM_TARIFFS, "show": ["image", "label", "corner"], "scale": False},
                {"type": "compare", "view": "changes"},
                {"type": "strategy", "view": "strip"},
                {"type": "methods", "view": "strip"},
                _PRISM_PAY,
            ]
        },
        "addon": {
            "picture": "builtin:phones",
            "blocks": [
                {"type": "header", "view": "caption"},
                {"type": "addons", "view": "strip", "result": True, "scale": True},
                *_PRISM_PAYMENT,
                _PRISM_PAY,
            ],
        },
        "balance_topup": {
            "picture": "builtin:coin",
            "blocks": [
                {"type": "header", "view": "caption"},
                {"type": "amount", "view": "strip"},
                {"type": "methods", "view": "strip"},
                _PRISM_PAY,
            ],
        },
        "gift": {
            "picture": "builtin:gift",
            "blocks": [
                {"type": "header", "view": "caption"},
                {
                    **_PRISM_TARIFFS,
                    "figures": False,
                    "scale": False,
                    "show": ["image", "traffic", "devices", "label", "corner"],
                },
                {"type": "limits", "view": "hidden"},
                _PRISM_PERIODS,
                {"type": "delivery", "view": "strip"},
                {"type": "addons", "view": "stepper"},
                *_PRISM_PAYMENT,
                _PRISM_PAY,
            ],
        },
    },
}

BUILTIN_LAYOUT_ORDER: tuple[str, ...] = (
    CLASSIC_KEY,
    "steps",
    "compact",
    "showcase",
    "poster",
    "prism",
)
BUILTIN_LAYOUT_DATA: dict[str, dict[str, Any]] = {
    CLASSIC_KEY: _CLASSIC,
    "steps": _STEPS,
    "compact": _COMPACT,
    "showcase": _SHOWCASE,
    "poster": _POSTER,
    "prism": _PRISM,
}
BUILTIN_LAYOUTS: dict[str, CheckoutLayout] = {
    key: CheckoutLayout.model_validate(data) for key, data in BUILTIN_LAYOUT_DATA.items()
}
