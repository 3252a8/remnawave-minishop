"""What the core without the theme editor accepts in its registry. Frozen: do not extend.

That core reads ``current.json`` strictly (one value it does not know, and the whole shop
answers 500) and refuses packages of any theme contract but the first. The models here are
its models as they were (dev aa7ee0671); ``registry_files.py`` keeps from it every version
of a theme they do not accept. A field added to ``models.py`` is unknown here, so a theme
that sets it is hidden from the older core by itself.

``tests/fixtures/older_core`` has the older core's own code: the tests compare the two.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from .models import InstalledVersion

OLDER_THEME_API: Literal[1] = 1


class _Frozen(BaseModel):
    model_config = ConfigDict(extra="forbid")


class _Author(_Frozen):
    name: str = Field(max_length=120)


class _Compatibility(_Frozen):
    theme_api: Literal[1] = OLDER_THEME_API


class _Effects(_Frozen):
    api_version: Literal[1] = 1
    runtime: Literal["trusted-dom"] = "trusted-dom"
    entry: str = Field(min_length=1, max_length=180)
    styles: list[str] = Field(default_factory=list, max_length=8)
    assets: list[str] = Field(default_factory=list, max_length=32)
    targets: list[Literal["shell.background", "home.header.surface", "home.card.surface"]] = Field(
        min_length=1, max_length=3
    )
    description: dict[str, str] = Field(default_factory=dict, max_length=12)


class _Metadata(_Frozen):
    # The rules of the older core about the texts and the version are the same today.
    schema_version: Literal[1, 2] = 1
    version: str = Field(default="", max_length=64)
    description: dict[str, str] = Field(default_factory=dict, max_length=12)
    author: _Author | None = None
    license: str = Field(default="", max_length=120)
    homepage: str = Field(default="", max_length=500)
    preview: str = Field(default="", max_length=180)
    compatibility: _Compatibility = Field(default_factory=_Compatibility)
    effects: _Effects | None = None


class _Source(_Frozen):
    kind: Literal["archive", "github", "gitlab"] = "archive"
    label: str = Field(default="", max_length=500)
    url: str = Field(default="", max_length=500)
    ref: str = Field(default="", max_length=200)
    commit: str = Field(default="", max_length=64)
    subdir: str = Field(default="", max_length=180)


class _Version(_Frozen):
    digest: str
    metadata: _Metadata = Field(default_factory=_Metadata)
    source: _Source = Field(default_factory=_Source)
    installed_at: float
    # The descriptor of a theme is read leniently there: what is unknown is dropped.
    original: dict[str, object]
    effects_digest: str = ""


def older_core_reads(version: InstalledVersion) -> bool:
    """Whether the older core can hold this version of a theme in its registry."""
    data = version.model_dump(
        mode="json",
        exclude_defaults=True,
        # What the registry says of the installed theme and not of this version.
        exclude={"overrides", "history", "adopted_digest", "preview_override"},
    )
    try:
        _Version.model_validate(data)
    except ValidationError:
        return False
    return True
