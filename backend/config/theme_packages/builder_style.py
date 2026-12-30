"""The style of ``builder.json`` given by parameters.

Corners by roles, the border and the shadow (``style.shape``), the material of the
surfaces, the buttons, the bars of traffic, the icons and the type of buttons and
the menu. ``style_looks()`` turns them into settings of the shell
(``webapp_themes_style.py``), ``style_tokens()`` into tokens: the corners by roles
and the shadow, as custom properties the core's styles read.

The schema mirrors ``frontend/src/lib/theme/style.ts``;
``tests/contracts/test_theme_builder_schema.py`` compares.
"""

from __future__ import annotations

import re
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from config.webapp_themes_models import FontDisplay, FontUi
from config.webapp_themes_style import (
    FONT_FILE_URL,
    ICON_SOURCE,
    IconSetName,
    StyleBorderColor,
    StyleBorderStyle,
    StyleButtonFill,
    StyleFontButton,
    StyleFontMenu,
    StyleIconColor,
    StyleMaterial,
    StyleProgress,
)

BUILDER_RADIUS_LIMIT = 32
# A pill's corners: up to the limit, or this for round ends.
BUILDER_PILL_ROUND = 999
RADIUS_ROLES = ("card", "control", "button", "tile", "pill")
SHADOW_DEFAULTS: dict[str, Any] = {"x": 0, "y": 4, "blur": 16, "alpha": 25, "color": "dark"}
SHADOW_COLORS = {"dark": "#000000", "text": "var(--text)", "accent": "var(--accent)"}
SUB_EXPIRING_HOURS = (6, 12, 24, 48, 72, 168)
_HEX = re.compile(r"^#[0-9a-fA-F]{6}$")
# Custom properties of each role of corners (frontend/src/styles/base.css).
RADIUS_PROPERTIES: dict[str, tuple[str, ...]] = {
    "card": ("--radius-card", "--radius-dialog", "--theme-radius-card"),
    "control": ("--radius-control",),
    "button": ("--radius-button",),
    "tile": ("--radius-tile", "--theme-radius-tile"),
    "pill": ("--radius-pill",),
}


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class BuilderRadius(_Strict):
    card: int | None = Field(default=None, ge=0, le=BUILDER_RADIUS_LIMIT)
    control: int | None = Field(default=None, ge=0, le=BUILDER_RADIUS_LIMIT)
    # Buttons and pills: also BUILDER_PILL_ROUND for round ends.
    button: int | None = None
    tile: int | None = Field(default=None, ge=0, le=BUILDER_RADIUS_LIMIT)
    pill: int | None = None

    @field_validator("button", "pill")
    @classmethod
    def _pill(cls, value: int | None) -> int | None:
        if (
            value is not None
            and value != BUILDER_PILL_ROUND
            and not 0 <= value <= BUILDER_RADIUS_LIMIT
        ):
            raise ValueError(f"0…{BUILDER_RADIUS_LIMIT}, or {BUILDER_PILL_ROUND} for round ends")
        return value


class BuilderBorder(_Strict):
    width: int | None = Field(default=None, ge=0, le=4)
    color: StyleBorderColor | None = None
    style: StyleBorderStyle | None = None


class BuilderShadow(_Strict):
    x: int | None = Field(default=None, ge=-8, le=8)
    y: int | None = Field(default=None, ge=0, le=16)
    blur: int | None = Field(default=None, ge=0, le=40)
    alpha: int | None = Field(default=None, ge=0, le=100, multiple_of=5)
    # ``dark`` (black, the default), ``text`` and ``accent`` (they follow the scheme) or a
    # colour of its own ``#rrggbb``. The dark scheme draws every shadow lighter.
    color: str | None = None

    @field_validator("color")
    @classmethod
    def _color(cls, value: str | None) -> str | None:
        if value is not None and value not in SHADOW_COLORS and not _HEX.fullmatch(value):
            raise ValueError("dark, text, accent or #rrggbb")
        return value


class BuilderShape(_Strict):
    """Corners (pixels for every role at once or by roles), border, shadow."""

    radius: int | BuilderRadius | None = None
    border: BuilderBorder = Field(default_factory=BuilderBorder)
    shadow: BuilderShadow = Field(default_factory=BuilderShadow)

    @field_validator("radius")
    @classmethod
    def _radius(cls, value: int | BuilderRadius | None) -> int | BuilderRadius | None:
        if isinstance(value, int) and not 0 <= value <= BUILDER_RADIUS_LIMIT:
            raise ValueError(f"0…{BUILDER_RADIUS_LIMIT}")
        return value


class BuilderMaterial(_Strict):
    kind: StyleMaterial | None = None
    blur: int | None = Field(default=None, ge=0, le=32, multiple_of=4)
    # Per cent of the surface's own colour in the glass.
    fill: int | None = Field(default=None, ge=10, le=90, multiple_of=5)


class BuilderButtons(_Strict):
    fill: StyleButtonFill | None = None
    # The buttons' shadow: «card» the cards' own, a shadow of their own, or none (unset).
    shadow: Literal["card"] | BuilderShadow | None = None
    height: int | None = Field(default=None, ge=34, le=64, multiple_of=2)
    caps: bool | None = None


class BuilderThresholds(_Strict):
    # Traffic is «low» from this share used, per cent.
    low: int | None = Field(default=None, ge=50, le=95, multiple_of=5)
    # The subscription is «expiring» this many hours before its end.
    expiring: Literal[6, 12, 24, 48, 72, 168] | None = None


class BuilderProgress(_Strict):
    kind: StyleProgress | None = None
    height: int | None = Field(default=None, ge=4, le=20)
    thresholds: BuilderThresholds = Field(default_factory=BuilderThresholds)


class BuilderFontFile(_Strict):
    """A font of the theme's own for a role: a file of the media library."""

    file: str

    @field_validator("file")
    @classmethod
    def _address(cls, value: str) -> str:
        if not FONT_FILE_URL.fullmatch(value):
            raise ValueError("a font of the media library (woff2, woff, ttf, otf)")
        return value


class BuilderIcons(_Strict):
    # The width of the lines, 1…3 in steps of 0.2.
    stroke: float | None = Field(default=None, ge=1, le=3)
    # The icons of buttons, rows and cards; the menu's are «Navigation»'s.
    size: int | None = Field(default=None, ge=14, le=28)
    # Icons of the menu's items of the theme's own, by item: pictures of the media library
    # or glass figures and objects of the screens (``builtin:<name>``).
    set: dict[IconSetName, str] = Field(default_factory=dict)
    # The colour of the pictures of the library: the item's (unset) or their own. The
    # glass is always in its own.
    color: StyleIconColor | None = None

    @field_validator("set")
    @classmethod
    def _pictures(cls, value: dict[str, str]) -> dict[str, str]:
        for name, url in value.items():
            if not ICON_SOURCE.fullmatch(url):
                raise ValueError(
                    f"{name}: a picture of the media library (svg, png, webp) or a glass figure"
                )
        return value

    @field_validator("stroke")
    @classmethod
    def _stroke(cls, value: float | None) -> float | None:
        if value is not None and abs(value * 5 - round(value * 5)) > 1e-6:
            raise ValueError("a step of 0.2")
        return value


class BuilderType(_Strict):
    """Type by roles: the interface, headings and names, buttons, the menu."""

    ui: FontUi | BuilderFontFile | None = None
    display: FontDisplay | BuilderFontFile | None = None
    buttons: StyleFontButton | BuilderFontFile | None = None
    menu: StyleFontMenu | BuilderFontFile | None = None
    # Headings in capitals.
    caps: bool | None = None


def _scale(value: float) -> str:
    return str(round(value * 10) / 10).removesuffix(".0")


def _radius_of(shape: BuilderShape, role: str) -> int | None:
    # Format 1 (one number) is the --radius token, which every role follows already.
    if shape.radius is None or isinstance(shape.radius, int):
        return None
    value = getattr(shape.radius, role)
    return value if isinstance(value, int) else None


def _shadow_set(shadow: BuilderShadow) -> bool:
    return bool(shadow.model_dump(exclude_none=True))


def style_looks(
    shape: BuilderShape,
    material: BuilderMaterial,
    buttons: BuilderButtons,
    progress: BuilderProgress,
    icons: BuilderIcons,
    type_: BuilderType,
) -> dict[str, str]:
    """The settings of the shell the parameters give (names of ``looks``)."""
    out: dict[str, str] = {}
    if isinstance(shape.radius, BuilderRadius) and shape.radius.model_dump(exclude_none=True):
        out["radius"] = "roles"
    if material.kind:
        out["material"] = material.kind
    if shape.border.width is not None:
        out["border_width"] = "own"
    if shape.border.color:
        out["border_color"] = shape.border.color
    if shape.border.style:
        out["border_style"] = shape.border.style
    if _shadow_set(shape.shadow):
        out["shadow"] = "own"
    if buttons.fill:
        out["button_fill"] = buttons.fill
    if buttons.shadow == "card":
        out["button_shadow"] = "card"
    elif isinstance(buttons.shadow, BuilderShadow) and _shadow_set(buttons.shadow):
        out["button_shadow"] = "own"
    if buttons.height is not None:
        out["button_height"] = "own"
    if buttons.caps is not None:
        out["button_caps"] = "caps" if buttons.caps else "written"
    if _radius_of(shape, "button") is not None:
        out["button_shape"] = "rounded"
    if progress.kind:
        out["progress"] = progress.kind
    if progress.height is not None:
        out["progress_height"] = "own"
    if progress.thresholds.low is not None:
        out["traffic_low"] = _scale(progress.thresholds.low)
    if progress.thresholds.expiring is not None:
        out["sub_expiring"] = str(progress.thresholds.expiring)
    if icons.stroke is not None:
        out["icon_stroke"] = "own"
    if icons.size is not None:
        out["icon_size"] = "own"
    if type_.caps is not None:
        out["heading_caps"] = "caps" if type_.caps else "written"
    for role, look in FONT_LOOKS:
        font = getattr(type_, role)
        if font:
            out[look] = "file" if isinstance(font, BuilderFontFile) else font
    if icons.set:
        out["icon_set"] = "own"
    if icons.color:
        out["icon_color"] = icons.color
    return out


# Each role of type and the setting of the shell it is (``looks``).
FONT_LOOKS = (
    ("ui", "font_ui"),
    ("display", "font_display"),
    ("buttons", "font_button"),
    ("menu", "font_menu"),
)


def style_files(icons: BuilderIcons, type_: BuilderType) -> dict[str, Any]:
    """The theme's own files as fields of the entry: ``font_files``, ``icon_files``."""
    out: dict[str, Any] = {}
    fonts = {
        role: font.file
        for role, _look in FONT_LOOKS
        if isinstance(font := getattr(type_, role), BuilderFontFile)
    }
    if fonts:
        out["font_files"] = fonts
    if icons.set:
        out["icon_files"] = dict(icons.set)
    return out


def shadow_value(shadow: BuilderShadow) -> str:
    """The shadow as a value of ``box-shadow`` (``style.ts`` ``shadowValue``)."""
    given = shadow.model_dump(exclude_none=True)
    x, y, blur, alpha, color = (
        given.get(name, SHADOW_DEFAULTS[name]) for name in ("x", "y", "blur", "alpha", "color")
    )
    base = SHADOW_COLORS.get(color, color)
    share = f"calc({alpha}% * var(--theme-shadow-strength, 1))"
    return f"{x}px {y}px {blur}px color-mix(in srgb, {base} {share}, transparent)"


def _offsets(shadow: BuilderShadow, prefix: str) -> dict[str, str]:
    """How far a shadow reaches past its element: a button with one keeps the room."""
    given = shadow.model_dump(exclude_none=True)
    return {
        f"{prefix}-{axis}": f"{given.get(axis, SHADOW_DEFAULTS[axis])}px" for axis in ("x", "y")
    }


def style_tokens(
    shape: BuilderShape,
    material: BuilderMaterial,
    buttons: BuilderButtons,
    progress: BuilderProgress,
    icons: BuilderIcons,
) -> dict[str, str]:
    """The tokens the parameters give: the corners by roles, the shadows and the numbers."""
    out: dict[str, str] = {}
    if isinstance(shape.radius, int):
        out["radius"] = f"{shape.radius}px"
    elif shape.radius is not None:
        for role in RADIUS_ROLES:
            value = getattr(shape.radius, role)
            if isinstance(value, int):
                for prop in RADIUS_PROPERTIES[role]:
                    out[prop] = f"{value}px"
    if _shadow_set(shape.shadow):
        out["--theme-shadow"] = shadow_value(shape.shadow)
        out.update(_offsets(shape.shadow, "--theme-shadow"))
    numbers = (
        ("--theme-border-width", shape.border.width, "px"),
        ("--material-blur", material.blur, "px"),
        ("--material-fill", material.fill, "%"),
        ("--theme-button-height", buttons.height, "px"),
        ("--theme-progress-height", progress.height, "px"),
        ("--theme-icon-stroke", icons.stroke, ""),
        ("--theme-icon-size", icons.size, "px"),
    )
    out.update(
        {name: f"{_scale(value)}{unit}" for name, value, unit in numbers if value is not None}
    )
    own = buttons.shadow
    if isinstance(own, BuilderShadow) and _shadow_set(own):
        out["--theme-button-shadow"] = shadow_value(own)
        out.update(_offsets(own, "--theme-button-shadow"))
    return out
