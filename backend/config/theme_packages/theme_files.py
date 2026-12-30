"""Files a theme refers to outside its package, carried in its ZIP.

A theme made in the editor names files of the shop's media library by their
address: pictures (the background, the hero, the blocks), fonts by role and the icons of the
menu. Such a file lives in
the shop's database, not in the theme's package, so a ZIP of the theme carries a
copy: ``<theme>/<folder>/<sha256>.<ext>`` (``media/…`` for pictures). Installing the
ZIP in another shop puts the copies into that shop's store under the same sha256,
so the addresses the theme names stay right.

A kind of file says where the theme names it, how its address reads and which folder
of the package holds it (``ThemeFileKind``, ``register_kind``); the stores that keep
the files are the API layer's (``bot/app/web/admin_api_impl/theme_files.py``). This
module only reads the theme and the package: it touches no database.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from pathlib import Path

from config.checkout_art import CHECKOUT_LAYOUT_ASSET_PATH

from .builder import ThemeBuilder
from .builder_home import home_hero
from .builder_style import FONT_LOOKS, BuilderFontFile
from .paths import confined


@dataclass(frozen=True)
class ThemeFileKind:
    """A kind of file a theme names by an address and its ZIP carries in a folder."""

    name: str
    # The folder of the package that holds the copies.
    folder: str
    # The address the theme names a file by: groups ``sha256`` and ``ext``.
    address: re.Pattern[str]
    extensions: frozenset[str]
    # The addresses a theme's settings name.
    collect: Callable[[ThemeBuilder], Iterable[str | None]]


@dataclass(frozen=True)
class ThemeFile:
    kind: str
    sha256: str
    ext: str

    def package_name(self, folder: str) -> str:
        return f"{folder}/{self.sha256}.{self.ext}"


_KINDS: dict[str, ThemeFileKind] = {}


def register_kind(kind: ThemeFileKind) -> None:
    """Adds a kind of file (a later stage registers fonts); a name is registered once."""
    if kind.name in _KINDS and _KINDS[kind.name] != kind:
        raise ValueError(f"theme file kind {kind.name} is registered already")
    _KINDS[kind.name] = kind


def kinds() -> tuple[ThemeFileKind, ...]:
    return tuple(_KINDS.values())


def _media(builder: ThemeBuilder) -> Iterable[str | None]:
    media = builder.style.background.media
    cabinet = builder.screens.cabinet
    hero = home_hero(cabinet.home.blocks)
    yield from (media.dark, media.light, media.phone, hero.picture)
    yield from hero.frames.model_dump().values()
    # The pictures of the blocks, on every screen and in a computer's own list too.
    for screen in (
        cabinet.home,
        cabinet.devices,
        cabinet.bonuses,
        cabinet.settings,
        cabinet.support,
    ):
        for arrangement in (screen, screen.desktop):
            for block in arrangement.blocks if arrangement is not None else ():
                if block.picture is not None:
                    yield block.picture.source


MEDIA_KIND = ThemeFileKind(
    name="media",
    folder="media",
    address=re.compile(
        "^"
        + re.escape(CHECKOUT_LAYOUT_ASSET_PATH)
        + r"/(?P<sha256>[0-9a-f]{64})\.(?P<ext>png|jpg|webp|svg)$"
    ),
    extensions=frozenset({"png", "jpg", "webp", "svg"}),
    collect=_media,
)
register_kind(MEDIA_KIND)


def _fonts(builder: ThemeBuilder) -> Iterable[str | None]:
    """The fonts of the theme's own by role (``style.type.<role>.file``)."""
    for role, _look in FONT_LOOKS:
        font = getattr(builder.style.type, role)
        if isinstance(font, BuilderFontFile):
            yield font.file


def _icons(builder: ThemeBuilder) -> Iterable[str | None]:
    """The icons of the menu's items of the theme's own (``style.icons.set``). A glass figure
    (``builtin:<name>``) reads as no address, so it is no file."""
    yield from builder.style.icons.set.values()


FONTS_KIND = ThemeFileKind(
    name="fonts",
    folder="fonts",
    address=re.compile(
        "^"
        + re.escape(CHECKOUT_LAYOUT_ASSET_PATH)
        + r"/(?P<sha256>[0-9a-f]{64})\.(?P<ext>woff2|woff|ttf|otf)$"
    ),
    extensions=frozenset({"woff2", "woff", "ttf", "otf"}),
    collect=_fonts,
)
ICONS_KIND = ThemeFileKind(
    name="icons",
    folder="icons",
    address=re.compile(
        "^"
        + re.escape(CHECKOUT_LAYOUT_ASSET_PATH)
        + r"/(?P<sha256>[0-9a-f]{64})\.(?P<ext>svg|png|webp)$"
    ),
    extensions=frozenset({"svg", "png", "webp"}),
    collect=_icons,
)
register_kind(FONTS_KIND)
register_kind(ICONS_KIND)


def referenced_files(builder: ThemeBuilder) -> list[ThemeFile]:
    """Every file of every kind the settings name, once."""
    out: list[ThemeFile] = []
    for kind in kinds():
        for address in kind.collect(builder):
            match = kind.address.fullmatch(address or "")
            if not match:
                continue
            item = ThemeFile(kind.name, match["sha256"], match["ext"])
            if item not in out:
                out.append(item)
    return out


def packaged_files(folder: Path) -> list[tuple[ThemeFile, Path]]:
    """The copies a theme's package holds, by kind: ``<folder>/<sha256>.<ext>``."""
    out: list[tuple[ThemeFile, Path]] = []
    name = re.compile(r"^(?P<sha256>[0-9a-f]{64})\.(?P<ext>[a-z0-9]{1,8})$")
    for kind in kinds():
        root = confined(folder, kind.folder)
        if not root.is_dir():
            continue
        for path in sorted(root.iterdir()):
            match = name.match(path.name)
            if path.is_file() and match and match["ext"] in kind.extensions:
                out.append((ThemeFile(kind.name, match["sha256"], match["ext"]), path))
    return out


def kind_folder(kind: str) -> str:
    return _KINDS[kind].folder
