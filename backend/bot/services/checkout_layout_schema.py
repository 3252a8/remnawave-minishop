"""Shape of a checkout layout template; mirrors `frontend/src/lib/checkout/layout.ts`.

A template only changes how the purchase windows look. Stored and served data is
validated strictly (unknown keys, views and values are rejected at save time) so
the client's fail-open fallbacks are only a safety net for older clients.
"""

from __future__ import annotations

import re
from typing import Annotated, Literal, NamedTuple, Self

from pydantic import (
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    StrictInt,
    StringConstraints,
    model_validator,
)

CHECKOUT_LAYOUT_SCHEMA_VERSION = 1

CheckoutWindow = Literal["sheet", "center", "page"]
# `wide`: two columns, choices and payment side by side; `split`: what is bought over its
# picture and everything else beside it. A phone has no room for either.
CheckoutDesktopWindow = Literal["sheet", "center", "page", "wide", "split"]
# Behind the window: nothing, light in the colour of the selected tariff, a picture, or a
# lit stage with an object on it.
CheckoutBackdrop = Literal["none", "tariff", "picture", "object"]
# Corners of the window's parts, what holds its rows together, its colours, where the name
# and the numbers over a picture stand, the cells of a strip and the print of tariff names:
# the first value of each is how templates always looked.
CheckoutCorners = Literal["theme", "square"]
CheckoutEdges = Literal["cards", "lines"]
CheckoutPalette = Literal["theme", "paper", "studio"]
CheckoutLead = Literal["print", "plate"]
CheckoutTiles = Literal["plain", "glass"]
# How another tariff is chosen on a plate; missing: a strip with the names of all.
CheckoutSwitcher = Literal["neighbours", "names"]
CheckoutTitleFont = Literal["theme", "serif", "grotesque"]
CheckoutFlow = Literal["single", "steps"]
CheckoutMotion = Literal["smooth", "subtle", "none"]
CheckoutDensity = Literal["compact", "regular", "relaxed"]
# Telegram haptic feedback on choices and pay: none, a light tick or a firmer tap.
CheckoutHaptics = Literal["off", "light", "medium", "heavy"]
CheckoutPreselect = Literal["last_paid", "shortest", "best_per_month", "longest"]
CheckoutTextSize = Literal["s", "m", "l", "xl"]
CheckoutAlign = Literal["start", "center"]
CheckoutScenario = Literal[
    "first_purchase", "renewal", "tariff_change", "addon", "balance_topup", "gift"
]
CheckoutBlockType = Literal[
    "header",
    "description",
    "text",
    "tariffs",
    "limits",
    "periods",
    "compare",
    "strategy",
    "addons",
    "amount",
    "delivery",
    "promo",
    "balance",
    "methods",
    "summary",
    "divider",
]
# `locations` only keeps older templates loading: Core has no data to show for it.
TariffCardFact = Literal[
    "image",
    "description",
    "traffic",
    "devices",
    "locations",
    "premium",
    "from_price",
    "label",
    "corner",
]
# How a renewal shows the customer's own tariff: not at all, a line, a card or a poster.
CheckoutCurrentTariff = Literal["none", "row", "card", "poster"]

# Each block type and its views; the first view is the default.
CHECKOUT_BLOCK_VIEWS: dict[str, tuple[str, ...]] = {
    "header": ("bar", "hero", "center", "caption"),
    # The store's subscription description (SUBSCRIPTION_PURCHASE_DESCRIPTION_*): a
    # template only places it, the text and the switch belong to the store.
    "description": ("plain", "card"),
    "text": ("plain", "card"),
    "tariffs": ("carousel", "grid", "list", "tabs", "pair", "poster"),
    "limits": ("list", "inline", "hidden"),
    "periods": ("tiles", "list", "switch", "cards", "row", "featured", "strip"),
    "compare": ("table", "inline", "changes"),
    "strategy": ("cards", "list", "tiles", "strip"),
    "addons": ("sliders", "stepper", "cards", "strip"),
    "amount": ("field", "hero", "strip"),
    "delivery": ("row", "tiles", "strip"),
    "promo": ("field", "row", "hidden"),
    "balance": ("checkbox", "switch"),
    "methods": ("select", "row", "list", "grid", "tiles", "strip"),
    "summary": ("inline", "sticky", "bar"),
    "divider": ("line", "space"),
}
# Views that only work on the listed screens; the template's own list is purchase's.
CHECKOUT_SCREEN_ONLY_VIEWS: dict[str, dict[str, tuple[str, ...]]] = {
    "tariffs": {"pair": ("tariff_change",)},
    "addons": {"cards": ("addon",), "strip": ("addon",)},
}


class ScreenOwnBlocks(NamedTuple):
    blocks: tuple[str, ...]
    before: tuple[str, ...]


# Blocks only one screen draws, the last of them required there. A list without that one
# (saved before the block existed) gets the missing ones, in their default views, before
# the first of the `before` blocks; a screen that follows purchase gets them in the Mini App.
CHECKOUT_SCREEN_OWN_BLOCKS: dict[str, ScreenOwnBlocks] = {
    "tariff_change": ScreenOwnBlocks(("compare", "strategy"), ("methods", "summary")),
    # Right after the header, above everything else the screen shows.
    "balance_topup": ScreenOwnBlocks(("amount",), ("text", "methods", "summary", "divider")),
    # Above the add-ons: their rows share one card with the promo code and the balance.
    "gift": ScreenOwnBlocks(("delivery",), ("addons", "promo", "balance", "methods", "summary")),
}
# Without these blocks a payment cannot be made: `strategy` in a tariff change, `amount` in a
# balance top-up, `delivery` in a gift, the rest wherever the screen has them.
REQUIRED_CHECKOUT_BLOCKS: tuple[str, ...] = (
    "header",
    "tariffs",
    "periods",
    "strategy",
    "amount",
    "delivery",
    "methods",
    "summary",
)
# Added where they are missing, so no list is ever rejected for them.
ADDED_CHECKOUT_BLOCKS: frozenset[str] = frozenset(
    own.blocks[-1] for own in CHECKOUT_SCREEN_OWN_BLOCKS.values()
)
REQUIRED_BASE_BLOCKS: tuple[str, ...] = tuple(
    block for block in REQUIRED_CHECKOUT_BLOCKS if block not in ADDED_CHECKOUT_BLOCKS
)
# The blocks each screen can show, in their default order (CHECKOUT_SCENARIO_BLOCKS in
# layout.ts). A screen's window draws nothing else.
_CHOICE_BLOCKS: tuple[str, ...] = ("text", "tariffs", "limits", "periods")
_PAYMENT_BLOCKS: tuple[str, ...] = ("promo", "balance", "methods", "summary", "divider")
_PURCHASE_BLOCKS: tuple[str, ...] = (
    "header",
    "description",
    *_CHOICE_BLOCKS,
    "addons",
    *_PAYMENT_BLOCKS,
)
CHECKOUT_SCENARIO_BLOCKS: dict[str, tuple[str, ...]] = {
    "first_purchase": _PURCHASE_BLOCKS,
    "renewal": _PURCHASE_BLOCKS,
    "tariff_change": (
        "header",
        "text",
        "tariffs",
        "compare",
        "strategy",
        "methods",
        "summary",
        "divider",
    ),
    "addon": ("header", "text", "addons", *_PAYMENT_BLOCKS),
    "balance_topup": ("header", "amount", "text", "methods", "summary", "divider"),
    "gift": ("header", *_CHOICE_BLOCKS, "delivery", "addons", *_PAYMENT_BLOCKS),
}
# Blocks a screen cannot be paid without (`requiredBlocksFor` in resolve.ts). A screen's
# own block list must keep them, except the ones added when missing.
SCENARIO_REQUIRED_BLOCKS: dict[str, tuple[str, ...]] = {
    "first_purchase": ("header", "tariffs", "periods", "methods", "summary"),
    "renewal": ("header", "tariffs", "periods", "methods", "summary"),
    "tariff_change": ("header", "tariffs", "strategy", "methods", "summary"),
    "addon": ("header", "addons", "methods", "summary"),
    "balance_topup": ("header", "amount", "methods", "summary"),
    "gift": ("header", "tariffs", "periods", "delivery", "methods", "summary"),
}
REPEATABLE_BLOCKS = frozenset({"text", "divider"})
CHECKOUT_LAYOUT_ASSET_PATH = "/api/checkout-layouts/assets"
# Plain groups: the pattern goes to the published API, and JavaScript has no `(?P<name>`.
CHECKOUT_LAYOUT_ASSET_URL = re.compile(
    r"/api/checkout-layouts/assets/([0-9a-f]{64})\.(png|jpg|webp|svg)"
)
# The pictures of the set, drawn by `frontend/scripts/checkout-art` and served by the Mini
# App itself; a template keeps one as `builtin:<name>`. Their order is the one tariffs
# without a picture take them in (CHECKOUT_PICTURES in layout.ts).
CHECKOUT_PICTURES: tuple[str, ...] = (
    "sphere",
    "wave",
    "ribbon",
    "horizon",
    "eclipse",
    "sun",
    "swirl",
    "petals",
    "smoke",
    "fold",
    "orbits",
    "blocks",
)
# Glass figures (in the order tariffs on a stage take them) and the objects of whole
# screens, drawn by `frontend/scripts/checkout-glass`; named the same way.
CHECKOUT_FIGURES: tuple[str, ...] = (
    "crystal",
    "spark",
    "globe",
    "cube",
    "crown",
    "shield",
    "planet",
    "rocket",
    "cloud",
    "heart",
    "star",
    "atom",
    "leaf",
    "prism",
    "bolt",
    "infinity",
    "lock",
    "flame",
    "gamepad",
    "cup",
    "server",
    "play",
    "key",
    "tunnel",
    "check",
    "people",
    "home",
    "hourglass",
    "nodes",
    "pin",
    "plane",
    "mask",
    "power",
    "music",
    "eye",
    "hex",
    "arrows",
    "router",
    "chip",
    "signal1",
    "signal2",
    "signal3",
    "signal",
    "bars1",
    "bars2",
    "bars3",
    "bars4",
    "bars",
)
CHECKOUT_OBJECTS: tuple[str, ...] = ("ring", "phones", "coin", "gift")
BUILTIN_PICTURES: tuple[str, ...] = (*CHECKOUT_PICTURES, *CHECKOUT_FIGURES, *CHECKOUT_OBJECTS)
CHECKOUT_PICTURE_PREFIX = "builtin:"
LAYOUT_KEY_PATTERN = r"^[a-z0-9][a-z0-9_-]{0,39}$"
MAX_BLOCKS = 30
MAX_TARIFFS = 60
MAX_LANGUAGES = 24


def language_code(value: object) -> object:
    """A code as the store's locales write it: `pt_BR` is `pt-br`."""

    return value.strip().lower().replace("_", "-") if isinstance(value, str) else value


# The codes the locales take (`is_valid_locale_language_code`), LANGUAGE_CODE in resolve.ts.
LanguageCode = Annotated[
    str,
    BeforeValidator(language_code),
    StringConstraints(pattern=r"^[a-z][a-z0-9]*(?:-[a-z0-9]+)*$", min_length=2, max_length=16),
]
LayoutKey = Annotated[str, StringConstraints(pattern=LAYOUT_KEY_PATTERN)]
TariffKey = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,63}$")]
NameText = Annotated[str, StringConstraints(strip_whitespace=True, max_length=60)]
LabelText = Annotated[str, StringConstraints(strip_whitespace=True, max_length=40)]
BodyText = Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)]
Corner = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2)]
AccentColor = Annotated[str, StringConstraints(to_lower=True, pattern=r"^#[0-9a-fA-F]{6}$")]


def known_picture(value: object) -> object:
    """Drop a picture name this version does not have: the tariff's automatic one is shown."""

    if isinstance(value, str) and value.startswith(CHECKOUT_PICTURE_PREFIX):
        return value if value.removeprefix(CHECKOUT_PICTURE_PREFIX) in BUILTIN_PICTURES else None
    return value


_BUILTIN_PICTURE = rf"{CHECKOUT_PICTURE_PREFIX}(?:{'|'.join(BUILTIN_PICTURES)})"
_PICTURE = rf"^(?:{CHECKOUT_LAYOUT_ASSET_URL.pattern}|{_BUILTIN_PICTURE})$"
_SCREEN_PICTURE = rf"^(?:tariff|{CHECKOUT_LAYOUT_ASSET_URL.pattern}|{_BUILTIN_PICTURE})$"
TariffPicture = Annotated[
    Annotated[str, StringConstraints(pattern=_PICTURE)] | None, BeforeValidator(known_picture)
]
ScreenPicture = Annotated[
    Annotated[str, StringConstraints(pattern=_SCREEN_PICTURE)] | None,
    BeforeValidator(known_picture),
]


def known_object_motion(value: object) -> object:
    """A motion this version does not have: the picture stands still."""

    return value if value is None or value in ("still", "float") else "still"


# An own picture on a stage: it stands still, or sways and floats a little.
CheckoutObjectMotion = Annotated[Literal["still", "float"], BeforeValidator(known_object_motion)]
BadgeMonths = Annotated[StrictInt, Field(ge=1, le=120)]

LocalizedName = Annotated[dict[LanguageCode, NameText], Field(max_length=MAX_LANGUAGES)]
LocalizedLabel = Annotated[dict[LanguageCode, LabelText], Field(max_length=MAX_LANGUAGES)]
LocalizedBody = Annotated[dict[LanguageCode, BodyText], Field(max_length=MAX_LANGUAGES)]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class CheckoutBlock(_Strict):
    type: CheckoutBlockType
    view: str | None = None
    text: LocalizedBody | None = None
    label: LocalizedLabel | None = None
    badge: Literal["auto", "none"] | BadgeMonths | None = None
    per_month: bool | None = None
    show: list[TariffCardFact] | None = Field(default=None, max_length=9)
    image_overflow: bool | None = None
    # tariffs (carousel, grid): the limits as two big numbers.
    figures: bool | None = None
    # tariffs, on a renewal only.
    current: CheckoutCurrentTariff | None = None
    # tariffs, on a gift only.
    ribbon: bool | None = None
    # tariffs (poster on a plate): neighbours on both sides, or names that turn in a row.
    switcher: CheckoutSwitcher | None = None
    # tariffs (poster) and addons (with `result`): bars compare the tariffs or count devices.
    scale: bool | None = None
    # addons (sliders): the amounts are open right away.
    expanded: bool | None = None
    # addons, on an add-on purchase only: what the limit becomes.
    result: bool | None = None

    @model_validator(mode="after")
    def _known_view(self) -> Self:
        views = CHECKOUT_BLOCK_VIEWS[self.type]
        if self.view is not None and self.view not in views:
            raise ValueError(f"unknown view {self.view!r} for block {self.type!r}")
        if self.show is not None and len(set(self.show)) != len(self.show):
            raise ValueError("tariff card facts must be unique")
        return self


class CheckoutTariffAppearance(_Strict):
    image: TariffPicture = None
    accent: AccentColor | None = None
    label: LocalizedLabel | None = None
    corner: Corner | None = None


class CheckoutWindowOverride(_Strict):
    phone: CheckoutWindow | None = None
    desktop: CheckoutDesktopWindow | None = None


class CheckoutWindowSpec(_Strict):
    phone: CheckoutWindow
    desktop: CheckoutDesktopWindow


class CheckoutTypography(_Strict):
    title: CheckoutTextSize
    price: CheckoutTextSize
    card_align: CheckoutAlign
    # Templates saved before it existed kept the theme's print.
    title_font: CheckoutTitleFont = "theme"


class CheckoutTypographyOverride(_Strict):
    title: CheckoutTextSize | None = None
    price: CheckoutTextSize | None = None
    card_align: CheckoutAlign | None = None
    title_font: CheckoutTitleFont | None = None


class CheckoutSurface(_Strict):
    corners: CheckoutCorners = "theme"
    edges: CheckoutEdges = "cards"
    palette: CheckoutPalette = "theme"
    lead: CheckoutLead = "print"
    tiles: CheckoutTiles = "plain"
    object_motion: CheckoutObjectMotion = "still"


class CheckoutSurfaceOverride(_Strict):
    corners: CheckoutCorners | None = None
    edges: CheckoutEdges | None = None
    palette: CheckoutPalette | None = None
    lead: CheckoutLead | None = None
    tiles: CheckoutTiles | None = None
    object_motion: CheckoutObjectMotion | None = None


class CheckoutScenarioOverride(_Strict):
    """One screen's own settings; a missing field takes the template's (first purchase) value."""

    blocks: list[CheckoutBlock] | None = Field(default=None, min_length=1, max_length=MAX_BLOCKS)
    hide: list[CheckoutBlockType] | None = Field(default=None, max_length=len(CHECKOUT_BLOCK_VIEWS))
    window: CheckoutWindowOverride | None = None
    backdrop: CheckoutBackdrop | None = None
    picture: ScreenPicture = None
    surface: CheckoutSurfaceOverride | None = None
    flow: CheckoutFlow | None = None
    skip_single_choice: bool | None = None
    preselect: CheckoutPreselect | None = None
    motion: CheckoutMotion | None = None
    animate_values: bool | None = None
    density: CheckoutDensity | None = None
    haptics: CheckoutHaptics | None = None
    typography: CheckoutTypographyOverride | None = None


class CheckoutLayout(_Strict):
    """A complete template, as served to the Mini App and the admin editor."""

    schema_version: Literal[1] = 1
    key: LayoutKey
    name: LocalizedName
    based_on: LayoutKey | None = None
    window: CheckoutWindowSpec
    # Templates saved before it existed had no light behind the window.
    backdrop: CheckoutBackdrop = "none"
    # What the `picture` and `object` backdrops show; missing: the selected tariff's own picture.
    picture: ScreenPicture = None
    surface: CheckoutSurface = Field(default_factory=CheckoutSurface)
    flow: CheckoutFlow
    skip_single_choice: bool
    preselect: CheckoutPreselect
    motion: CheckoutMotion
    # Prices and limits roll to a new value; `motion: none` switches it off too.
    # Templates saved before it existed always rolled them.
    animate_values: bool = True
    density: CheckoutDensity
    # Templates saved before haptics existed stay silent.
    haptics: CheckoutHaptics = "off"
    typography: CheckoutTypography
    tariffs: Annotated[dict[TariffKey, CheckoutTariffAppearance], Field(max_length=MAX_TARIFFS)]
    blocks: list[CheckoutBlock] = Field(min_length=1, max_length=MAX_BLOCKS)
    scenarios: dict[CheckoutScenario, CheckoutScenarioOverride]


class CheckoutLayoutDraft(_Strict):
    """A template as written or imported; missing fields come from `based_on`."""

    schema_version: Literal[1] | None = None
    key: LayoutKey | None = None
    name: LocalizedName | None = None
    based_on: LayoutKey | None = None
    window: CheckoutWindowOverride | None = None
    backdrop: CheckoutBackdrop | None = None
    picture: ScreenPicture = None
    surface: CheckoutSurfaceOverride | None = None
    flow: CheckoutFlow | None = None
    skip_single_choice: bool | None = None
    preselect: CheckoutPreselect | None = None
    motion: CheckoutMotion | None = None
    animate_values: bool | None = None
    density: CheckoutDensity | None = None
    haptics: CheckoutHaptics | None = None
    typography: CheckoutTypographyOverride | None = None
    tariffs: (
        Annotated[dict[TariffKey, CheckoutTariffAppearance], Field(max_length=MAX_TARIFFS)] | None
    ) = None
    blocks: list[CheckoutBlock] | None = Field(default=None, min_length=1, max_length=MAX_BLOCKS)
    scenarios: dict[CheckoutScenario, CheckoutScenarioOverride] | None = None
