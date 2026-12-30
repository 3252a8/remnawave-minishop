"""Settings of the style given by parameters (theme contract 2).

The material of the surfaces, the borders and shadows, the buttons, the bars of
traffic, the icons, the type of buttons and the menu, and the thresholds of the
shell's states: attributes of the shell, as the other shell settings of
``webapp_themes_models.py``. The values mirror ``frontend/src/lib/theme/styleSettings.ts``;
``contract/theme-contract.json`` carries them and
``tests/contracts/test_theme_builder_schema.py`` compares.
"""

from __future__ import annotations

import re
from typing import Any, Literal

from pydantic import BaseModel

from config.checkout_art import (
    CHECKOUT_FIGURES,
    CHECKOUT_LAYOUT_ASSET_PATH,
    CHECKOUT_OBJECTS,
    CHECKOUT_PICTURE_PREFIX,
)

# A number the theme gives is a token; the setting says it has one of its own.
OwnNumber = Literal["core", "own"]
StyleRadius = Literal["core", "roles"]
StyleMaterial = Literal["solid", "glass", "crystal", "tint", "outline"]
StyleBorderColor = Literal["border", "text", "accent"]
StyleBorderStyle = Literal["line", "corners"]
StyleShadow = Literal["core", "own"]
StyleButtonFill = Literal["gradient", "flat", "soft", "outline", "raised"]
StyleButtonShadow = Literal["none", "card", "own"]
StyleButtonCaps = Literal["written", "caps"]
StyleButtonShape = Literal["rounded"]
StyleProgress = Literal["solid", "glow", "segments", "dashes", "blocks"]
StyleTrafficLow = Literal["50", "55", "60", "65", "70", "75", "80", "85", "90", "95"]
StyleSubExpiring = Literal["6", "12", "24", "48", "72", "168"]
StyleIconSet = Literal["core", "own"]
StyleIconColor = Literal["item", "own"]
StyleHeadingCaps = Literal["written", "caps"]
StyleFontButton = Literal[
    "ui", "mono", "serif", "inter", "onest", "manrope", "nunito", "unbounded", "plex", "file"
]
StyleFontMenu = Literal[
    "ui", "mono", "serif", "inter", "onest", "manrope", "nunito", "unbounded", "plex", "file"
]


# The theme's fonts by roles besides the core's own stacks (styleSettings.ts THEME_FONTS).
THEME_FONT_IDS = ("inter", "onest", "manrope", "nunito", "unbounded", "plex")

# In the order of the contract, after the shell settings of webapp_themes_models.py.
STYLE_FIELDS = (
    "radius",
    "material",
    "border_width",
    "border_color",
    "border_style",
    "shadow",
    "button_fill",
    "button_shadow",
    "button_height",
    "button_caps",
    "button_shape",
    "progress",
    "progress_height",
    "traffic_low",
    "sub_expiring",
    "icon_stroke",
    "icon_set",
    "icon_color",
    "icon_size",
    "heading_caps",
    "font_button",
    "font_menu",
)


class ThemeStyleLooks(BaseModel):
    """The style settings of a theme entry's ``looks`` (``ThemeLooks`` takes them in)."""

    radius: StyleRadius | None = None
    material: StyleMaterial | None = None
    border_width: OwnNumber | None = None
    border_color: StyleBorderColor | None = None
    border_style: StyleBorderStyle | None = None
    shadow: StyleShadow | None = None
    button_fill: StyleButtonFill | None = None
    button_shadow: StyleButtonShadow | None = None
    button_height: OwnNumber | None = None
    button_caps: StyleButtonCaps | None = None
    button_shape: StyleButtonShape | None = None
    progress: StyleProgress | None = None
    progress_height: OwnNumber | None = None
    traffic_low: StyleTrafficLow | None = None
    sub_expiring: StyleSubExpiring | None = None
    icon_stroke: OwnNumber | None = None
    icon_set: StyleIconSet | None = None
    icon_color: StyleIconColor | None = None
    icon_size: OwnNumber | None = None
    heading_caps: StyleHeadingCaps | None = None
    font_button: StyleFontButton | None = None
    font_menu: StyleFontMenu | None = None


# The theme's own files of the media library (``checkout_art``), named by ``builder.json``:
# fonts by role (``style.type.<role>.file``) and the icons of the menu's items
# (``style.icons.set``). The entry carries them as ``font_files`` and ``icon_files``.
FONT_FILE_URL = re.compile(
    "^" + re.escape(CHECKOUT_LAYOUT_ASSET_PATH) + r"/[0-9a-f]{64}\.(woff2|woff|ttf|otf)$"
)
ICON_FILE_URL = re.compile(
    "^" + re.escape(CHECKOUT_LAYOUT_ASSET_PATH) + r"/[0-9a-f]{64}\.(svg|png|webp)$"
)
# A glass figure or an object of the screens stands for an icon too, ``builtin:<name>``:
# every shop has them, so it is no file of the theme.
_GLASS_NAMES = "|".join((*CHECKOUT_FIGURES, *CHECKOUT_OBJECTS))
ICON_SOURCE = re.compile(
    rf"{ICON_FILE_URL.pattern}|^{re.escape(CHECKOUT_PICTURE_PREFIX)}(?:{_GLASS_NAMES})$"
)
FONT_ROLES = ("ui", "display", "buttons", "menu")
ICON_SET_NAMES = ("home", "invite", "partner", "devices", "support", "settings")
IconSetName = Literal["home", "invite", "partner", "devices", "support", "settings"]


def _kept(value: Any, pattern: re.Pattern[str], names: tuple[str, ...]) -> dict[str, str] | None:
    if not isinstance(value, dict):
        return None
    kept = {
        name: url
        for name, url in value.items()
        if name in names and isinstance(url, str) and pattern.fullmatch(url)
    }
    return kept or None


def lenient_font_files(value: Any) -> dict[str, str] | None:
    """The fonts of an entry, leniently: unknown roles and addresses are dropped."""
    return _kept(value, FONT_FILE_URL, FONT_ROLES)


def lenient_icon_files(value: Any) -> dict[str, str] | None:
    """The own icons of an entry, leniently: unknown items, addresses and names are dropped."""
    return _kept(value, ICON_SOURCE, ICON_SET_NAMES)


# The family a font file of a role is declared under (``styleSettings.ts``
# THEME_FONT_FILE_FAMILIES): ``theme-style.css`` names it for ``data-font-<role>="file"``.
FONT_FILE_FAMILIES = {
    "ui": "Minishop Theme UI",
    "display": "Minishop Theme Display",
    "buttons": "Minishop Theme Buttons",
    "menu": "Minishop Theme Menu",
}
_FONT_FORMATS = {"woff2": "woff2", "woff": "woff", "ttf": "truetype", "otf": "opentype"}


def font_faces(files: dict[str, str] | None) -> str:
    """``@font-face`` of the theme's fonts by role; the addresses are checked already."""
    out = []
    for role, url in (files or {}).items():
        family = FONT_FILE_FAMILIES.get(role)
        if family and FONT_FILE_URL.fullmatch(url):
            kind = _FONT_FORMATS[url.rsplit(".", 1)[1]]
            out.append(
                f'@font-face{{font-family:"{family}";src:url("{url}") format("{kind}");'
                "font-display:swap}"
            )
    return "".join(out)


def icon_declarations(files: dict[str, str] | None) -> list[str]:
    """The pictures of the own icons of the menu (``--icon-<item>``, ``--icon-<item>-on``).

    A glass figure (``builtin:<name>``) is left out: the Mini App knows the version of its
    file and sets it before it draws the menu (``themeIconStyle`` of ``style.ts``).
    """
    out: list[str] = []
    for name, url in (files or {}).items():
        if name in ICON_SET_NAMES and ICON_FILE_URL.fullmatch(url):
            out += [f'--icon-{name}:url("{url}")', f"--icon-{name}-on:1"]
    return out
