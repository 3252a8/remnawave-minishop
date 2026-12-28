"""The report of a theme of the older format moved into the editor (``migrate.py``).

The registry keeps it with the new theme (``ThemeSource.migration``): the editor lists
what stayed in the moved sheet, in plain words, by the section it belongs to.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

# The kinds of what stays (migrate_css.LEFT_ORDER) and the package's script.
LeftCode = Literal[
    "script",
    "script_only",
    "background_image",
    "element_picture",
    "own_font",
    "gradient",
    "motion",
    "script_state",
    "rules",
    "unscoped",
]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class MigrationItem(_Strict):
    """What stays in the moved sheet, by kind and section of the editor."""

    code: LeftCode
    section: str = Field(max_length=32)
    count: int = 0
    # The rules it is about: the detail under the plain words.
    selectors: list[str] = Field(default_factory=list, max_length=12)
    # Files of the package an action of the owner can move (a picture into «Background»,
    # a font into a role of «Type»).
    files: list[str] = Field(default_factory=list, max_length=12)
    name: str = Field(default="", max_length=120)
    # The script's description, and whether an effect of «Background and effects» is like it.
    description: str = Field(default="", max_length=2000)
    similar_effect: bool = False


class MigrationReport(_Strict):
    """What the move did: the settings it gave, what stays and the counts."""

    moved: dict[str, int] = Field(default_factory=dict)
    # Settings the new theme got: the tokens of each scheme, the scheme, the font, the
    # screens' settings.
    settings: int = 0
    left: list[MigrationItem] = Field(default_factory=list)
    declarations: int = 0
    # Declarations that became settings (tokens, parameters) or went with the script.
    taken: int = 0
    # Values that stay but follow a setting now (`var(--accent)` instead of a colour).
    replaced: int = 0
    remaining: int = 0
